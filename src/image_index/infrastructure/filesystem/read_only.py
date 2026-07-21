from pathlib import Path


class LocalReadOnlyImageSource:
    """A deliberately narrow filesystem adapter with no mutation methods."""

    def read_bytes(self, path: Path) -> bytes:
        with path.open("rb") as handle:
            return handle.read()

    def read_range(self, path: Path, offset: int, length: int) -> bytes:
        with path.open("rb") as handle:
            handle.seek(max(0, offset))
            return handle.read(max(0, length))

    def stat_size(self, path: Path) -> int:
        return path.stat().st_size
