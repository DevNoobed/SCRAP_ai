"""Generate text with a trained TinyGPT checkpoint.

Usage:
    python -m tinygpt.generate --prompt "Once upon a time"
    python -m tinygpt.generate --ckpt checkpoints/tiny/best.pt --tokens 400
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import torch

from .model import ModelConfig, TinyGPT
from .tokenizer import load_tokenizer


def pick_ckpt(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit)
        if not p.exists():
            sys.exit(f"checkpoint not found: {p}")
        return p
    best = Path("checkpoints/tiny/best.pt")
    latest = Path("checkpoints/tiny/latest.pt")
    if best.exists():
        return best
    if latest.exists():
        return latest
    sys.exit("no checkpoint found — train first with ./train.sh")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ckpt", default=None, help="path to .pt checkpoint")
    ap.add_argument("--prompt", default="The ")
    ap.add_argument("--tokens", type=int, default=300,
                    help="how many tokens to generate")
    ap.add_argument("--temperature", type=float, default=0.8,
                    help="<1 = safer/repetitive, >1 = wilder")
    ap.add_argument("--top-k", type=int, default=40,
                    help="only sample from the K most likely tokens (0 = off)")
    ap.add_argument("--threads", type=int, default=0)
    args = ap.parse_args()

    if args.threads > 0:
        torch.set_num_threads(args.threads)

    ckpt_path = pick_ckpt(args.ckpt)
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    cfg = ModelConfig(**ck["model_config"])
    model = TinyGPT(cfg)
    model.load_state_dict(ck["model"])
    model.eval()
    tok = load_tokenizer(ck["tokenizer"])

    ids = tok.encode(args.prompt)
    if not ids:
        sys.exit(f"prompt {args.prompt!r} shares no characters/words with the "
                 f"training data — try different wording")
    if len(ids) > cfg.block_size:
        print(f"(prompt longer than block {cfg.block_size}, using the last "
              f"{cfg.block_size} tokens)")
        ids = ids[-cfg.block_size:]

    idx = torch.tensor([ids], dtype=torch.long)
    out = model.generate(
        idx,
        args.tokens,
        temperature=args.temperature,
        top_k=args.top_k or None,
    )
    text = tok.decode(out[0].tolist())
    print(f"--- checkpoint: {ckpt_path} (step {ck.get('step', '?')}, "
          f"val {ck.get('best_val', float('nan')):.3f}) ---")
    print(text)


if __name__ == "__main__":
    main()
