from __future__ import annotations

import hashlib
import re
from pathlib import Path


_slug_re = re.compile(r"[^a-zA-Z0-9._-]+")


def slugify(text: str) -> str:
    text = text.strip().replace(" ", "_")
    text = _slug_re.sub("_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_") or "query"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
