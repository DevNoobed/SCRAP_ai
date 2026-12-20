"""Turn a folder of text files into tokenized train/val binaries.

Usage:
    python -m tinygpt.prepare_data --input data/corpus --out data/tokens
    python -m tinygpt.prepare_data --input data/corpus --tokenizer word

Input can be:
  - a directory of .txt / .md files (searched recursively)
  - a single text file
  - a .jsonl file with one JSON object per line containing a "text" field
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from .tokenizer import TEXT_EXTS, CharTokenizer, WordTokenizer, load_tokenizer


def collect_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    files = [
        f
        for f in sorted(root.rglob("*"))
        if f.is_file() and f.suffix.lower() in TEXT_EXTS | {".jsonl"}
    ]
    return files


def read_corpus(root: Path) -> tuple[str, int]:
    files = collect_files(root)
    if not files:
        sys.exit(
            f"no text files found under {root}\n"
            f"put .txt/.md files (or .jsonl with a 'text' field) in that folder"
        )
    parts: list[str] = []
    for f in files:
        if f.suffix.lower() == ".jsonl":
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    t = obj.get("text") or obj.get("content") or obj.get("body")
                    if isinstance(t, str) and t.strip():
                        parts.append(t.strip())
        else:
            parts.append(f.read_text(encoding="utf-8", errors="replace"))
    if not parts:
        sys.exit(f"files under {root} contained no usable text")
    return "\n\n".join(parts), len(files)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, nargs="+",
                    help="one or more corpus files/directories")
    ap.add_argument("--out", default="data/tokens", help="output directory")
    ap.add_argument("--tokenizer", choices=["char", "word"], default="char")
    ap.add_argument("--min-freq", type=int, default=1,
                    help="word tokenizer: min occurrences to keep a word")
    ap.add_argument("--max-vocab", type=int, default=8000,
                    help="word tokenizer: vocabulary cap (incl. <unk>)")
    ap.add_argument("--val-frac", type=float, default=0.1)
    ap.add_argument("--fresh-tokenizer", action="store_true",
                    help="rebuild the vocabulary even if one already exists "
                         "(breaks checkpoint compatibility)")
    args = ap.parse_args()

    roots = [Path(p) for p in args.input]
    chunks, total_files = [], 0
    for root in roots:
        if not root.exists():
            print(f"warning: {root} does not exist — skipping")
            continue
        text, n_files = read_corpus(root)
        print(f"read {n_files} file(s), {len(text):,} characters from {root}")
        chunks.append(text)
        total_files += n_files
    if not chunks:
        sys.exit("none of the --input paths contained any text")
    text = "\n\n".join(chunks)

    # Reuse an existing vocabulary when possible so already-trained
    # checkpoints keep working: out-of-vocab characters are simply dropped
    # (or mapped to <unk>), and the model resumes instead of restarting.
    out_path = Path(args.out)
    old_meta_path = out_path / "meta.json"
    reuse = None
    if old_meta_path.exists() and not args.fresh_tokenizer:
        old = json.loads(old_meta_path.read_text())
        cand = old.get("tokenizer") or {}
        if cand.get("kind") == args.tokenizer:
            reuse = cand
            print(f"reusing existing {args.tokenizer} vocabulary "
                  f"({len(cand.get('vocab', []))} symbols) — checkpoints stay "
                  f"compatible (pass --fresh-tokenizer to rebuild it)")
        else:
            print(f"note: tokenizer kind changed to {args.tokenizer!r} — "
                  f"building a fresh vocabulary (existing checkpoints will restart)")

    if reuse is not None:
        tok = load_tokenizer(reuse)
    elif args.tokenizer == "char":
        tok = CharTokenizer.train(text)
    else:
        tok = WordTokenizer.train(text, min_freq=args.min_freq,
                                  max_vocab=args.max_vocab)
    if tok.vocab_size > 65535:
        sys.exit(f"vocab {tok.vocab_size} too large for uint16 storage")
    print(f"tokenizer: {tok.kind}, vocab size {tok.vocab_size}")

    encoded = tok.encode(text)
    ids = np.fromiter(encoded, dtype=np.uint16, count=len(encoded))
    n = len(ids)
    if n < 256:
        sys.exit("corpus is far too small (need at least a few hundred tokens)")

    # keep a validation slice that is at least 128 tokens when possible
    n_val = int(n * args.val_frac)
    n_val = max(n_val, min(128, n // 4))
    n_val = min(n_val, n // 2)
    train_ids, val_ids = ids[:-n_val], ids[-n_val:]
    if len(train_ids) < 128:
        sys.exit("not enough data left for training after the val split")

    out = out_path
    out.mkdir(parents=True, exist_ok=True)
    train_ids.tofile(out / "train.bin")
    val_ids.tofile(out / "val.bin")

    meta = {
        "tokenizer": tok.to_meta(),
        "vocab_size": tok.vocab_size,
        "num_tokens": int(n),
        "num_train": int(len(train_ids)),
        "num_val": int(len(val_ids)),
        "val_frac": args.val_frac,
        "source": ", ".join(str(r) for r in roots),
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2))

    print(f"wrote {out}/train.bin ({len(train_ids):,} tokens), "
          f"val.bin ({len(val_ids):,} tokens), meta.json")
    if len(train_ids) < 2000:
        print("note: corpus is small — expect the model to memorise more "
              "than generalise. Add more text for better results.")


if __name__ == "__main__":
    main()
