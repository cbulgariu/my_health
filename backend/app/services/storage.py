"""Where uploaded files live on disk.

Services talk to the small `FileStorage` interface, never to the filesystem directly.
Later (cloud deployment) we can add an object-storage class with the same three methods
and nothing else has to change. That's the only reason this abstraction exists.
"""

from collections.abc import Iterable
from pathlib import Path
from typing import BinaryIO, Protocol

from app.config import settings


class FileStorage(Protocol):
    def save(self, key: str, chunks: Iterable[bytes]) -> None: ...
    def open(self, key: str) -> BinaryIO: ...
    def delete(self, key: str) -> None: ...


class LocalFileStorage:
    """Stores each file as one file inside a single directory (the `uploads` volume)."""

    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Path-traversal defence: whatever the key is, the final path must stay inside root.
        # Our keys are generated UUIDs, so this should never trigger; it protects future bugs.
        path = (self.root / key).resolve()
        if path.parent != self.root:
            raise ValueError("Invalid storage key")
        return path

    def save(self, key: str, chunks: Iterable[bytes]) -> None:
        """Write chunks to disk. `chunks` may raise (e.g. file too big): then remove the partial file."""
        path = self._path(key)
        try:
            with open(path, "xb") as f:  # "x" = fail if it already exists, never overwrite
                for chunk in chunks:
                    f.write(chunk)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def open(self, key: str) -> BinaryIO:
        return open(self._path(key), "rb")

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


def get_storage() -> FileStorage:
    """FastAPI dependency. Tests replace it with a temporary directory."""
    return LocalFileStorage(settings.upload_dir)
