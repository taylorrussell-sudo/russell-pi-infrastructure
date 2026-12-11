# WD-00 development handoff · 2026-12-11 UTC

Implementation follows the approval of design commit `3e8e655bd6edfde927bb16fc0f722c2ad55648a4`. The review branch is `research/wd-00-ha-core-upgrade`, with GitHub `main` at `29e6dc4301c5221a129cb1558ca9bf9c0f42dfe8` at implementation start. The publishing report records the resulting HEAD and pull request.

The [operator runbook](operator.md) is the entry point. Use the [native Pi procedure](native-arm64.md) before proposing a production window. The [coverage and capacity assessment](backup-impact.md) distinguishes essential Core recovery proof from later full NVMe reconstruction. The [acceptance matrix](acceptance.md) records External Viewer r05's guest window behavior and the existing remote Calendar iframe limitation.

## Verification performed

- `python3 -m unittest discover -s tests -v` with local synthetic Docker adapters. Covers exact roles, failed and interrupted startup, frozen-state recovery, image/checkpoint mismatches, interrupted stage, transaction locking, path and ownership checks, and redacted errors.
- The same suite with Restic 0.18.0 and rsync 3.2.7 exposed on `PATH` from packages extracted to a temporary directory. The real utilities copied and verified an encrypted synthetic checkpoint, including hard links, relative symlinks, xattrs, ownership and recorder history schema. A wrong password failed. The test uses an ephemeral local repository with a generated test password and does not use Rclone or the production repository. A whole-snapshot restore initially failed on unrelated ancestor ownership in the cloud namespace. The final implementation selects the exact Restic snapshot subtree and the round trip passes.
- `python3 tools/wd00/wd00.py verify-oci <version> <metadata-directory>` against the six retained public registry metadata objects for both versions. Both chains matched including descriptors and expected config IDs. Layer payloads were outside this run.
- `python3 -m compileall -q tools/wd00 tests` and `git diff --check`.

## Remaining qualification

The workspace is x86_64 with 4 KiB pages. Docker client probes against both available local socket paths returned permission denied. No Docker transaction, ARM64 or 16 KiB run, device/provider action, actual Rclone backup, or production operation was performed. The existing private launch and backup layout, stopped writable-layer fingerprint, exact TaskMate and dashboard paths, migration-time resource demands, encrypted transfer speed, native Docker archive load, proxy behavior and recorder startup all require local evidence. Unsupported mount/database layouts need their own reviewed recovery plan. The proposed window and reserve remain measured approval inputs.

Next, review the toolkit on GitHub and authorize a synthetic-only alternate-boot window on the existing Pi 5. Prove network isolation, exact offline A import/boot and rollback from a direct B rehearsal. Use independent synthetic B → C tests and record protected rollback time before asking for any production operation. Full NVMe reconstruction is a later exercise.
