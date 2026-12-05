"""Private immutable blobs; HTTP clients never supply storage keys or local paths."""
import os
import tempfile
from pathlib import Path
from typing import Protocol
from .config import settings


class PrivateStorage(Protocol):
    def put(self, key: str, content: bytes) -> None: ...
    def read(self, key: str) -> bytes: ...


class LocalPrivateStorage:
    def __init__(self, root: Path):
        self.root = root

    def put(self, key: str, content: bytes) -> None:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temporary = tempfile.mkstemp(dir=self.root)
        try:
            with os.fdopen(fd, 'wb') as target:
                target.write(content)
            try:
                os.link(temporary, self.root / key)  # atomic and never replaces existing bytes
            except FileExistsError:
                pass  # Same owner/work/content hash is an idempotent upload.
        finally:
            os.unlink(temporary)

    def read(self, key: str) -> bytes:
        return (self.root / key).read_bytes()


def get_storage() -> PrivateStorage:
    return LocalPrivateStorage(settings.private_storage_dir)
