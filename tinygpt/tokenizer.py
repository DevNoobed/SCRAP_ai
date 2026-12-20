"""Tokenizers for TinyGPT.

Two kinds:
  - char: one token per character. Zero lossy-ness, tiny vocabulary,
    fast steps. Best default for small/medium corpora.
  - word: one token per word/punctuation mark, rare words become <unk>.
    Better "reads like English" results once you have a big corpus
    (several MB+).
"""
from __future__ import annotations

import re
from collections import Counter

UNK = "<unk>"
_WORD_RE = re.compile(r"\w+|[^\w\s]|\s")
# prose + the source-code extensions the starter corpus / scraper produce
TEXT_EXTS = {
    ".txt", ".md", ".text",
    ".py", ".js", ".mjs", ".lua", ".luau", ".ts", ".tsx",
    ".html", ".htm", ".css",
}


class CharTokenizer:
    kind = "char"

    def __init__(self, vocab: list[str]):
        if not vocab:
            raise ValueError("character vocabulary is empty")
        self.vocab = list(vocab)
        self.stoi = {ch: i for i, ch in enumerate(self.vocab)}

    @classmethod
    def train(cls, text: str) -> "CharTokenizer":
        return cls(sorted(set(text)))

    @property
    def vocab_size(self) -> int:
        return len(self.vocab)

    def encode(self, s: str) -> list[int]:
        # silently drop characters the model has never seen (e.g. fancy
        # unicode in a prompt) instead of crashing
        return [self.stoi[c] for c in s if c in self.stoi]

    def decode(self, ids) -> str:
        return "".join(self.vocab[i] for i in ids)

    def to_meta(self) -> dict:
        return {"kind": self.kind, "vocab": self.vocab}


class WordTokenizer:
    kind = "word"

    def __init__(self, vocab: list[str]):
        if not vocab or vocab[0] != UNK:
            raise ValueError("word vocabulary must start with <unk>")
        self.vocab = list(vocab)
        self.stoi = {w: i for i, w in enumerate(self.vocab)}
        self.unk_id = 0

    @classmethod
    def train(cls, text: str, min_freq: int = 1, max_vocab: int = 8000) -> "WordTokenizer":
        counts = Counter(_WORD_RE.findall(text))
        words = [w for w, c in counts.most_common() if c >= min_freq]
        words = words[: max(0, max_vocab - 1)]
        return cls([UNK] + words)

    @property
    def vocab_size(self) -> int:
        return len(self.vocab)

    def encode(self, s: str) -> list[int]:
        return [self.stoi.get(t, self.unk_id) for t in _WORD_RE.findall(s)]

    def decode(self, ids) -> str:
        return "".join(
            " " if i == self.unk_id else self.vocab[i] for i in ids
        )

    def to_meta(self) -> dict:
        return {"kind": self.kind, "vocab": self.vocab}


def load_tokenizer(meta: dict):
    kind = meta.get("kind")
    if kind == "char":
        return CharTokenizer(meta["vocab"])
    if kind == "word":
        return WordTokenizer(meta["vocab"])
    raise ValueError(f"unknown tokenizer kind: {kind!r}")
