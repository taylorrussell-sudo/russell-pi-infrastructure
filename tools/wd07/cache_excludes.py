#!/usr/bin/env python3
"""Emit exact Restic exclusions for an existing, private Music Assistant stage."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


HEX = r"[0-9a-f]{64}"
SAFE_PATH = re.compile(r"[A-Za-z0-9_./-]+")
THUMBNAIL = re.compile(HEX + r"_[0-9]+_v2(?:_flat)?\.(?:jpg|png)")
PROTECTED_AUDIO_NAME = re.compile(
    r"auth|credential|token|dbrt|login|pair|session|config|setting|queue|library|"
    r"\.(?:db|sqlite[0-9]*)(?:[-.]|$)",
    re.IGNORECASE,
)


class Refuse(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Refuse(message)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def plain_file(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and path.resolve() == path


def relative(value):
    path = Path(value)
    require(SAFE_PATH.fullmatch(value) and not path.is_absolute() and path.parts
            and ".." not in path.parts and value == path.as_posix(), "Unsafe relative path in policy.")
    return path


def audio_path(name):
    path = relative(name)
    parts = path.parts
    require(len(parts) >= 4 and parts[0] == ".cache" and not parts[1].startswith(".")
            and parts[2] == "soloist-cache"
            and all(not PROTECTED_AUDIO_NAME.search(part) for part in parts[3:]),
            "Audio file is outside the supported Soloist cache scope or has a protected name.")
    return path


def thumbnail(path):
    if not THUMBNAIL.fullmatch(path.name) or not plain_file(path):
        return False
    # Keep unknown bytes, even when the filename resembles a generated image.
    with path.open("rb") as stream:
        header = stream.read(8)
    if path.suffix == ".png":
        return header == b"\x89PNG\r\n\x1a\n"
    return header.startswith(b"\xff\xd8\xff")


def exclusions(stage, scratch, live, policy, image):
    require(all(path.is_absolute() and path.resolve() == path and path.is_dir() and path != Path("/")
                for path in (stage, scratch, live)),
            "Use existing canonical directories for the stage, scratch and live root.")
    info = scratch.stat()
    require(stage != scratch and stage.is_relative_to(scratch)
            and not scratch.is_relative_to(live) and not live.is_relative_to(scratch)
            and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700
            and SAFE_PATH.fullmatch(str(stage)), "A private scratch stage disjoint from live data is required.")
    require(set(policy) == {"image", "required_files", "soloist_audio"}
            and re.fullmatch("sha256:" + HEX, image) and image == policy["image"],
            "Music Assistant image differs from the reviewed policy.")
    keep = policy["required_files"]
    audio = policy["soloist_audio"]
    require(isinstance(keep, list) and keep and isinstance(audio, dict),
            "Explicit recovery file checks and an audio map are required.")
    required = {stage / relative(name) for name in keep}
    require(all(path.is_file() and path.resolve() == path for path in required),
            "A required recovery file is absent from the Music Assistant stage.")
    approved = {stage / audio_path(name): digest for name, digest in audio.items()}
    require(all(isinstance(digest, str) and re.fullmatch(HEX, digest) for digest in approved.values())
            and required.isdisjoint(approved), "Invalid or conflicting audio policy.")

    candidates = set()
    thumbs = stage / ".cache/thumbnails"
    if thumbs.resolve() == thumbs and thumbs.is_dir():
        candidates.update(path for path in thumbs.iterdir() if path not in required and thumbnail(path))
    for path, digest in approved.items():
        if plain_file(path) and sha256(path) == digest:
            candidates.add(path)
    return sorted(candidates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stage", "scratch", "live", "policy"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    try:
        info = args.policy.lstat()
        require(plain_file(args.policy) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o077, "Use an owner-only policy file.")
        policy = json.loads(args.policy.read_bytes())
        paths = exclusions(args.stage, args.scratch, args.live, policy, args.image)
        # Only literal absolute paths enter Restic's pattern parser.
        sys.stdout.write("".join(f"{path}\n" for path in paths))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("WD-07 exclusion preflight failed. Check private inputs and staged recovery files.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
