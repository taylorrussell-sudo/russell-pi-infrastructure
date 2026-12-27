"""Prepare private candidate files in a fresh directory, without changing Home Assistant."""

import argparse
import hashlib
import runpy
import shutil
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOMAIN = "russell_wall_calendar"


def stage(source, parent):
    directory = Path(tempfile.mkdtemp(prefix="wall-calendar-stage-", dir=parent))
    try:
        component = Path("custom_components") / DOMAIN
        files = {
            component / name: HERE / component / name
            for name in ("__init__.py", "manifest.json", "view.py")
        }
        files[Path("www/russell-wall-calendar.js")] = (
            HERE / "frontend/russell-wall-calendar.js"
        )
        private = Path(DOMAIN) / "calendar.html"
        files[private] = source
        manifest = []
        for path, src in files.items():
            target = directory / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
            target.chmod(0o600 if path == private else 0o644)
            manifest.append(
                f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {path.as_posix()}"
            )
        compiler = runpy.run_path(str(directory / component / "view.py"))[
            "compile_view"
        ]
        compiler(directory / private)
        (directory / "SHA256SUMS").write_text("\n".join(manifest) + "\n")
        return directory
    except BaseException:
        shutil.rmtree(directory)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Accepted Calendar index.html")
    parser.add_argument(
        "--parent",
        type=Path,
        default=Path.cwd(),
        help="Parent of a new private staging directory",
    )
    args = parser.parse_args()
    print(stage(args.source, args.parent))
