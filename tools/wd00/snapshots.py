"""Discover Restic snapshots from completed jobs and inspect their archive paths."""
from datetime import datetime
from pathlib import PurePosixPath

from artifacts import need


HA_FILES = {"/home-assistant/config/configuration.yaml",
            "/home-assistant/config/home-assistant_v2.db", "/home-assistant/docker/compose.yaml"}


def recent(snapshot, receipt):
    when = datetime.fromisoformat(snapshot["time"])
    need(when.tzinfo is not None, "Restic snapshot time has no offset.")
    return receipt["started"] - 1 <= when.timestamp() <= receipt["ended"] + 1


def discover(host, receipt=None, *, required=HA_FILES):
    rows = host.snapshots()
    if receipt is not None:
        rows = [row for row in rows if recent(row, receipt)]
    for row in sorted(rows, key=lambda r: datetime.fromisoformat(r["time"]), reverse=True):
        if required.issubset(host.archive_paths(row["id"])):
            if receipt is None:
                return row["id"]
            yield_id = row["id"]
            break
    else:
        need(False, "No snapshot contains the required archive paths for this job.")
    matches = [row["id"] for row in rows if row["id"] != yield_id
               and required.issubset(host.archive_paths(row["id"]))]
    need(not matches, "More than one snapshot matches this job. Review the local backup report.")
    return yield_id


def system_path(value):
    path = PurePosixPath(value)
    need(path.is_absolute() and path != PurePosixPath("/") and ".." not in path.parts
         and str(path) == value, "Use the actual absolute System archive subtree.")
    return path
