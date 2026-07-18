from __future__ import annotations

import hashlib
from pathlib import Path

from image_index.infrastructure.filesystem import LocalReadOnlyImageSource


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_read_only_adapter_does_not_modify_file(tmp_path: Path) -> None:
    image = tmp_path / "sample.png"
    image.write_bytes(b"not-a-real-image-but-stable")
    before = (image.name, image.stat().st_mtime_ns, digest(image))

    source = LocalReadOnlyImageSource()
    assert source.stat_size(image) == len(source.read_bytes(image))

    after = (image.name, image.stat().st_mtime_ns, digest(image))
    assert after == before
    assert not hasattr(source, "delete")
    assert not hasattr(source, "rename")
