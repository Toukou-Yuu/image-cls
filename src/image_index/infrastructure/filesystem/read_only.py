from pathlib import Path


class LocalReadOnlyImageSource:
    """A deliberately narrow filesystem adapter with no mutation methods."""

    def read_bytes(self, path: Path) -> bytes:
        with path.open("rb") as handle:
            return handle.read()

    def stat_size(self, path: Path) -> int:
        return path.stat().st_size
