"""Train TinyGPT on pre-tokenized data (CPU-friendly).

Usage:
    python -m tinygpt.train --data data/tokens --out checkpoints/tiny

Run with --help for every knob. Resumes automatically from
<out>/latest.pt if a previous run was interrupted.
"""
from __future__ import annotations

import argparse
import json
import math
import signal
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch

from .model import ModelConfig, TinyGPT
from .tokenizer import load_tokenizer


# set by Ctrl+C / pkill so training can save and exit cleanly
_STOP_REQUESTED = False


def _request_stop(signum, frame):
    global _STOP_REQUESTED
    _STOP_REQUESTED = True
    print("\nstop signal received — will save at the end of this step...")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", default="data/tokens")
    p.add_argument("--out", default="checkpoints/tiny")
    # budget / hardware
    p.add_argument("--steps", type=int, default=2000)
    p.add_argument("--max-minutes", type=float, default=0,
                   help="stop cleanly after N minutes (0 = no limit)")
    p.add_argument("--threads", type=int, default=0,
                   help="torch CPU threads (0 = use all cores)")
    p.add_argument("--seed", type=int, default=1337)
    # model size
    p.add_argument("--block-size", type=int, default=128)
    p.add_argument("--n-layer", type=int, default=6)
    p.add_argument("--n-head", type=int, default=4)
    p.add_argument("--n-embd", type=int, default=256)
    p.add_argument("--dropout", type=float, default=0.1)
    # optimization
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--lr", type=float, default=5e-4)
    p.add_argument("--min-lr", type=float, default=5e-5)
    p.add_argument("--warmup", type=int, default=100)
    p.add_argument("--weight-decay", type=float, default=0.1)
    p.add_argument("--beta1", type=float, default=0.9)
    p.add_argument("--beta2", type=float, default=0.95)
    p.add_argument("--grad-clip", type=float, default=1.0)
    # logging / eval
    p.add_argument("--eval-interval", type=int, default=250)
    p.add_argument("--log-interval", type=int, default=50)
    p.add_argument("--eval-batches", type=int, default=40)
    p.add_argument("--no-resume", action="store_true",
                   help="ignore an existing checkpoint and start fresh")
    return p.parse_args()


def get_lr(step: int, args: argparse.Namespace) -> float:
    """Linear warmup then cosine decay from lr to min_lr over --steps."""
    if step < args.warmup:
        return args.lr * (step + 1) / max(1, args.warmup)
    span = max(1, args.steps - args.warmup)
    progress = min(1.0, (step - args.warmup) / span)
    coeff = 0.5 * (1 + math.cos(math.pi * progress))
    return args.min_lr + coeff * (args.lr - args.min_lr)


def configure_optim(model: TinyGPT, args: argparse.Namespace) -> torch.optim.AdamW:
    decay, no_decay = [], []
    for p in model.parameters():
        if not p.requires_grad:
            continue
        (decay if p.dim() >= 2 else no_decay).append(p)
    return torch.optim.AdamW(
        [
            {"params": decay, "weight_decay": args.weight_decay},
            {"params": no_decay, "weight_decay": 0.0},
        ],
        lr=args.lr,
        betas=(args.beta1, args.beta2),
    )


def get_batch(data: np.ndarray, block: int, batch: int,
              generator: torch.Generator | None = None):
    n = len(data) - block - 1
    idx = torch.randint(n, (batch,), generator=generator).tolist()
    x = np.stack([np.asarray(data[i : i + block], dtype=np.int64) for i in idx])
    y = np.stack([np.asarray(data[i + 1 : i + 1 + block], dtype=np.int64) for i in idx])
    return torch.from_numpy(x), torch.from_numpy(y)


@torch.no_grad()
def estimate_loss(model, data, block: int, batch: int, n_batches: int) -> float:
    model.eval()
    losses = []
    gen = torch.Generator().manual_seed(42)
    for _ in range(n_batches):
        X, Y = get_batch(data, block, batch, generator=gen)
        _, loss = model(X, Y)
        losses.append(loss.item())
    model.train()
    return float(np.mean(losses))


@torch.no_grad()
def make_sample(model, tok, data, block: int, n_tokens: int = 160):
    """Continue the first tokens of `data` so model output sits next to
    the real text it is trying to predict. Returns (text, seed_len)."""
    n_tokens = min(n_tokens, max(8, len(data) // 3))
    seed_len = min(64, max(8, len(data) // 4), block, len(data) - n_tokens - 1)
    seed_len = max(1, seed_len)
    context = np.asarray(data[:seed_len], dtype=np.int64)
    idx = torch.from_numpy(context)[None, :]
    out = model.generate(idx, n_tokens, temperature=0.8, top_k=40)
    return tok.decode(out[0].tolist()), seed_len


def save_checkpoint(path: Path, model, optimizer, step: int, best_val: float,
                    cfg: ModelConfig, tok_meta: dict, vocab_size: int) -> None:
    torch.save(
        {
            "model": model.state_dict(),
            "optimizer": optimizer.state_dict(),
            "step": step,
            "best_val": best_val,
            "model_config": asdict(cfg),
            "tokenizer": tok_meta,
            "vocab_size": vocab_size,
        },
        path,
    )


def main() -> None:
    args = parse_args()
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    if args.threads > 0:
        torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)

    data_dir = Path(args.data)
    meta_path = data_dir / "meta.json"
    if not meta_path.exists():
        sys.exit(f"{meta_path} not found — run prepare_data first "
                 f"(./train.sh does both)")
    meta = json.loads(meta_path.read_text())
    tok = load_tokenizer(meta["tokenizer"])
    vocab_size = meta["vocab_size"]

    train_data = np.memmap(data_dir / "train.bin", dtype=np.uint16, mode="r")
    val_data = np.memmap(data_dir / "val.bin", dtype=np.uint16, mode="r")

    # guard against a vocabulary that doesn't match the token files
    # (e.g. an interrupted prepare_data run) — otherwise the model dies
    # later with a cryptic embedding IndexError
    if len(train_data) == 0:
        sys.exit(f"{data_dir}/train.bin is empty — re-run prepare_data")
    max_id = int(train_data.max())
    if max_id >= vocab_size:
        sys.exit(
            f"data contains token id {max_id} but the vocabulary only has "
            f"{vocab_size} symbols — meta.json and the .bin files are out of "
            f"sync. Fix: .venv/bin/python -m tinygpt.prepare_data "
            f"--input data/starter data/corpus --out data/tokens"
        )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    latest, best = out / "latest.pt", out / "best.pt"

    start_step, best_val = 0, float("inf")
    resume_ok = not args.no_resume and (latest.exists() or best.exists())
    ck = None
    if resume_ok:
        # try latest, fall back to best (a kill mid-save can truncate latest)
        for candidate in (latest, best):
            if not candidate.exists():
                continue
            try:
                ck = torch.load(candidate, map_location="cpu", weights_only=False)
                if candidate != latest:
                    print(f"warning: {latest.name} unreadable — recovered from {candidate.name}")
                break
            except Exception as e:
                print(f"warning: could not load {candidate}: {e}")
                ck = None
        if ck is None:
            resume_ok = False
            print("warning: no usable checkpoint — starting fresh")
        elif ck.get("tokenizer") != meta["tokenizer"]:
            print("note: tokenizer/vocab changed since that checkpoint — "
                  "starting fresh instead of resuming")
            resume_ok = False
    if resume_ok:
        cfg = ModelConfig(**ck["model_config"])
        model = TinyGPT(cfg)
        model.load_state_dict(ck["model"])
        optimizer = configure_optim(model, args)
        optimizer.load_state_dict(ck["optimizer"])
        start_step = ck["step"]
        best_val = ck.get("best_val", float("inf"))
        print(f"resumed {latest} at step {start_step} "
              f"(model: {cfg.n_layer}L/{cfg.n_embd}d)")
    else:
        cfg = ModelConfig(
            vocab_size=vocab_size,
            block_size=args.block_size,
            n_layer=args.n_layer,
            n_head=args.n_head,
            n_embd=args.n_embd,
            dropout=args.dropout,
        )
        model = TinyGPT(cfg)
        optimizer = configure_optim(model, args)

    # validation must be big enough for a batch
    eval_data = val_data
    if len(eval_data) <= cfg.block_size + 1:
        print("warning: val split smaller than block — evaluating on train instead")
        eval_data = train_data
    if len(train_data) <= cfg.block_size + 1:
        sys.exit(f"train.bin ({len(train_data)} tokens) is smaller than "
                 f"block_size {cfg.block_size} — use more data or --block-size 64")

    n_params = model.num_params()
    print(f"model: {n_params / 1e6:.2f}M params | vocab {vocab_size} | "
          f"block {cfg.block_size} | layers {cfg.n_layer} | embd {cfg.n_embd}")
    print(f"data: {len(train_data):,} train tokens, {len(val_data):,} val tokens | "
          f"torch {torch.__version__} on {torch.get_num_threads()} thread(s)")
    print(f"training: {args.steps} steps, lr {args.lr} -> {args.min_lr}, "
          f"batch {args.batch_size}\n")

    model.train()
    t0 = time.time()
    last_log_t = t0
    tokens_since_log = 0
    tr_loss_ema = None
    step = start_step

    for step in range(start_step + 1, args.steps + 1):
        lr = get_lr(step - 1, args)
        for g in optimizer.param_groups:
            g["lr"] = lr

        X, Y = get_batch(train_data, cfg.block_size, args.batch_size)
        _, loss = model(X, Y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        if args.grad_clip > 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
        optimizer.step()

        if _STOP_REQUESTED:
            print(f"\nstop requested at step {step} — saving checkpoint...")
            save_checkpoint(latest, model, optimizer, step, best_val,
                            cfg, meta["tokenizer"], vocab_size)
            print(f"saved {latest} — resume anytime with ./train.sh")
            return

        tokens_since_log += X.numel()
        loss_val = loss.item()
        tr_loss_ema = loss_val if tr_loss_ema is None else 0.9 * tr_loss_ema + 0.1 * loss_val
        now = time.time()
        elapsed = now - t0

        if step % args.log_interval == 0 or step == args.steps:
            window = tokens_since_log / max(now - last_log_t, 1e-9)
            print(f"step {step:>5}/{args.steps} | train {tr_loss_ema:.3f} | "
                  f"lr {lr:.1e} | {window:,.0f} tok/s | {elapsed / 60:.1f} min")
            tokens_since_log = 0
            last_log_t = now

        if step % args.eval_interval == 0 or step == args.steps:
            val = estimate_loss(model, eval_data, cfg.block_size,
                                args.batch_size, args.eval_batches)
            improved = val < best_val
            if improved:
                best_val = val
            marker = " (new best)" if improved else ""
            print(f"  val loss {val:.3f}{marker} | ppl {math.exp(min(val, 20)):.1f}")

            sample, seed_len = make_sample(model, tok, eval_data, cfg.block_size)
            real = tok.decode(
                np.asarray(eval_data[seed_len: seed_len + 160],
                           dtype=np.int64).tolist()
            )
            print(f"  --- model writes ---\n{sample}\n  --- real text ---\n{real}\n")

            save_checkpoint(latest, model, optimizer, step, best_val,
                            cfg, meta["tokenizer"], vocab_size)
            if improved:
                save_checkpoint(best, model, optimizer, step, best_val,
                                cfg, meta["tokenizer"], vocab_size)

        if args.max_minutes and elapsed > args.max_minutes * 60:
            print(f"time limit ({args.max_minutes} min) reached — saving and stopping")
            save_checkpoint(latest, model, optimizer, step, best_val,
                            cfg, meta["tokenizer"], vocab_size)
            break

    total = time.time() - t0
    print(f"\ndone: {min(step, args.steps)} steps in {total / 60:.1f} min | "
          f"best val {best_val:.3f}")
    print(f"checkpoints: {latest} and {best}")
    print("chat with it:  .venv/bin/python -m tinygpt.generate --prompt \"your words\"")


if __name__ == "__main__":
    main()
