from __future__ import annotations

import hashlib
from pathlib import Path


def quick_fingerprint(path: Path, sample_bytes: int) -> str:
    size = path.stat().st_size
    digest = hashlib.blake2b(digest_size=32)
    digest.update(size.to_bytes(16, "big"))
    with path.open("rb") as handle:
        offsets = {0, max(0, size // 2 - sample_bytes // 2), max(0, size - sample_bytes)}
        for offset in sorted(offsets):
            handle.seek(offset)
            digest.update(offset.to_bytes(16, "big"))
            digest.update(handle.read(sample_bytes))
    return digest.hexdigest()


def full_content_hash(path: Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()
