"""Version the durable queue steps and reservations by their implementation."""

from hashlib import sha256
from pathlib import Path


def source_version():
    package = Path(__file__).parent
    sources = sorted([*package.glob("*.py"), package.parent / "merge_queue.py"])
    digest = sha256()
    for source in sources:
        digest.update(source.name.encode() + b"\0" + sha256(source.read_bytes()).digest())
    return digest.hexdigest()


QUEUE_VERSION = source_version()
