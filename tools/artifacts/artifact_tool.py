from __future__ import annotations

import argparse
import mimetypes
import os
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
ALLOWED_HOST = "artifacts.mimukodik.hu"


def base_url() -> str:
    value = os.environ.get("ARTIFACTS_BASE_URL", "").rstrip("/")
    parsed = urlparse(value)
    if (
        parsed.scheme != "https"
        or parsed.hostname != ALLOWED_HOST
        or parsed.port is not None
        or parsed.path
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "ARTIFACTS_BASE_URL must be exactly https://artifacts.mimukodik.hu"
        )
    return value


def artifact_files(source: Path) -> list[tuple[Path, str]]:
    if not source.exists():
        raise ValueError(f"no such file or directory: {source}")
    if source.is_symlink():
        raise ValueError("refusing to publish a symlink")
    if source.is_file():
        name = (
            "index.html" if source.suffix.lower() in {".html", ".htm"} else source.name
        )
        return [(source, name)]

    files = []
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if path.is_symlink() or any(part.startswith(".") for part in relative.parts):
            continue
        if path.is_file():
            files.append((path, relative.as_posix()))
    if not files:
        raise ValueError(f"directory has no publishable files: {source}")
    return files


def publish(source: Path, slug: str | None, client: httpx.Client) -> str:
    if slug is None:
        stem = re.sub(r"[^a-z0-9]+", "-", source.stem.lower()).strip("-")
        slug = f"{stem or 'artifact'}-{secrets.token_hex(3)}"
    if not SLUG_RE.fullmatch(slug):
        raise ValueError(
            "slug must contain only letters, digits, dot, dash, or underscore"
        )

    root = base_url()
    files = artifact_files(source)
    for path, relative in files:
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        key = "/".join(quote(part, safe="._-") for part in (slug, *relative.split("/")))
        response = client.put(
            f"{root}/{key}",
            content=path.read_bytes(),
            headers={"content-type": content_type},
        )
        response.raise_for_status()

    if source.is_dir() and not (source / "index.html").is_file():
        return f"{root}/{slug}/ (no index.html)"
    if source.is_file() and source.suffix.lower() not in {".html", ".htm"}:
        return f"{root}/{slug}/{quote(source.name, safe='._-')}"
    return f"{root}/{slug}/"


def health(client: httpx.Client) -> None:
    response = client.get(f"{base_url()}/-/list", params={"prefix": "health-probe/"})
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload.get("objects"), list):
        raise TypeError("artifacts health response has no objects list")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="artifacts")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "health", help="check brokered publishing access without writing"
    )
    publish_parser = commands.add_parser("publish", help="publish a file or directory")
    publish_parser.add_argument("source", type=Path)
    publish_parser.add_argument("slug", nargs="?")
    return result


def main() -> None:
    args = parser().parse_args()
    try:
        with httpx.Client(timeout=30, follow_redirects=False, trust_env=True) as client:
            if args.command == "health":
                health(client)
                print("artifacts broker and host are healthy")
            else:
                print(publish(args.source, args.slug, client))
    except (TypeError, ValueError, OSError, httpx.HTTPError) as error:
        print(f"artifacts: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
