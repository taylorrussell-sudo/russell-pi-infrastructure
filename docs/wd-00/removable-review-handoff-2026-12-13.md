# WD-00 PR #2 review handoff · 2026-12-13 UTC

The correction commit follows reviewed HEAD `e81c47f658a55e54e596ccb819f6e100b8ca1826` on `feature/wd-00-removable-recovery`. The exact base is `a952483fc31c432de2295307ca239b6c21c491d6`. The PR records the revised HEAD. [PR #2](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/2)

| Finding | Correction |
| --- | --- |
| R01 · Inventory | Read normalized name-to-version-list inventories and reject divergent values. The fixture covers 1,627 → 1,649, 22 additions, 25 replacements and zero removals. |
| R02 · Capture | Match file content against package RECORD hashes, screen for secret markers, and sign off the exact private audit hash plus fingerprints of exceptions. Validate metadata and chunks before staging and replay the exact software verification against the stopped source. |
| R03 · Isolation | Supervise a separate dockerd/containerd pair on Pi NVMe. Verify private PID, mount and network namespaces, loopback-only interfaces, active socket ownership, data and runtime configuration, masked production paths and an empty image/content store. |
| R04 · Utility updates | Verify and atomically exchange exact revisions. Park older programs by full SHA for subsequent upgrades or rollback. Preserve the original enrollment and keep the System export restricted to the active program and small control files. |
| R05 · Native smoke | Exercise the local frontend, representative HA-MCP, Hyundai/Kia, Lennox and auth imports, synthetic JWT and MCP message handling, and the exact complete distribution metadata. |
| R06 · Timing | Submit bounded systemd jobs for lengthy online preparation. Retain private sanitized progress, protect 02:30–04:00 local time and preserve the daily service. Measure full software replay before freezing and recheck exactly within the remaining outage budget. |

The owner-provided hardware evidence covers the connected, currently unmounted Lexar. It passed an ext4 setup, 56.33 GiB random write and SHA-256 readback, cleanup, all five e2fsck passes, unmount and persistent service exit 0. Observed write was approximately 4.3 MiB/s and late readback approximately 110 MiB/s. Carry this evidence forward without repeating the hardware qualification. The encrypted repository, image transfer duration, full software capture, native boot, installed update, and post-change System recovery remain Pi gates.

All 62 tests passed with `python3 -m unittest discover -s tests -v`. The suite uses synthetic topology, package and transaction fixtures. The encrypted Restic tests use real local repositories with Restic 0.18.0 and rsync 3.2.7. This development environment runs x86_64 with 4 KiB pages and has no usable local Docker or systemd service manager. Actual Pi process isolation, Docker image build and layer metadata, provider package imports, unit scheduling, and restore throughput require a supervised local rehearsal. The smoke checks use synthetic data and loopback. Full production auth and integration acceptance stay in their original gates.

After review and host authorization, install the exact revision and refresh System verification. Probe and enroll the already-qualified filesystem, then audit and capture while Core is online. Prove the supervised builder and fresh restore lab on the Pi before any cutover. Disconnect the USB, run the existing consolidated backup and verify the exact new System receipt. Use measured replay and restore timings to set the downtime and rollback reserve. Retain the existing encrypted cloud image option and cloud configuration and recorder recovery. [Concise installation and recovery runbook](removable-recovery.md)

The review work used no production, USB or live household data access. No merge, deployment, formatting, pruning, settings changes or Funnel activation took place.
