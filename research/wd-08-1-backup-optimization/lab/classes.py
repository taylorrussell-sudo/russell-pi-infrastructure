"""Metadata decisions on virtual records only. No filesystem or selection output."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Record:
    role: str
    kind: str = "regular"
    approved_root: bool = True
    stable: bool = True
    single_link: bool = True
    writer_verified: bool = False
    source_verified: bool = False
    restored: bool = False
    matched_cutoff: bool = False


def classify(r):
    if (r.kind != "regular" or r.approved_root is not True or r.single_link is not True
            or r.stable is not True):
        return "stop"
    if r.role in ("auth", "queue", "cache_db", "provider", "library", "config", "integration",
                  "history", "original_art", "sidecar", "recorder", "rollback", "archive"):
        return "essential"
    if r.role in ("rendered_thumbnail", "compiled_asset", "temporary_export"):
        if all(x is True for x in (r.writer_verified, r.source_verified, r.restored)):
            return "reconstruction demonstrated in fixture"
        return "conditional"
    if r.role == "duplicate":
        if all(x is True for x in (r.source_verified, r.matched_cutoff, r.restored, r.writer_verified)):
            return "equivalence demonstrated in fixture"
        return "conditional"
    return "unknown"
