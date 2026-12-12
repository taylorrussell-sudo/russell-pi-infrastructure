# WD-00 production integration handoff · 2026-12-12 UTC

This update continues [PR #1](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/1) from reviewed commit `5c90f980ce3b5ff316e34f8c6f75b8263e63efa2` against `main` at `29e6dc4301c5221a129cb1558ca9bf9c0f42dfe8`. The PR description and publication report record the exact resulting HEAD. The repository uses synthetic examples. Production facts below are the supplied read-only preflight, separate from the tests in this revision.

## Integrated contract

- The active Core remains Docker-managed under the canonical `homeassistant` Compose service. Before exchange the previous container is stopped with restart disabled. The candidate is created from `restart: "no"` before any startup. The committed decision precedes final Compose publication and the Docker restart policy change. A crash before commitment can leave Core stopped pending rollback. The previous pinned service and sealed data remain paired.
- Compose mode 0664 and UID/GID 1000:1000 are preserved if the actual file, group, ACL and controlling ancestors pass the trusted-write gate. No automatic permission changes are included.
- The existing root oneshot remains the one four-category backup entrypoint. Its script retains the existing shared lock, timer, cgroup, alerts, output, timeout, randomized staging and online SQLite copy. WD-00 holds only its journal lock while the job runs. Maintenance takes the shared lock after the journal lock. `run-backup` takes neither lock while waiting for systemd.
- HA discovery uses exact archive entries within the guarded job interval and restores `SNAPSHOT:/home-assistant`. Snapshot metadata source paths can differ. The System category must include the bounded control payload and verify its exact restored bytes and source revision. Run the guarded job again after a committed release or rollback to cover the final journal. [Operator runbook](operator.md)

## Evidence

- `python3 -m unittest discover -s tests -v` with Restic 0.18.0 and rsync 3.2.7 passed all 34 tests covering synthetic deployment, shared lock, interrupted create/reboot, ownership, automatic plan/discovery and encrypted restore tests. The real Restic exercise staged synthetic data for all four categories under a generated directory, selected HA by archive contents and restored the bounded System payload. Docker and systemd effects were simulated. A real local `flock` subprocess exercised exclusion.
- The local Compose CLI, Python compilation, Markdown links, Bash syntax and Git whitespace were checked. Public OCI identity verification from WD-00 remains independently recorded in the recovery design.
- The development host is x86_64 with 4 KiB pages. Native Docker 29.9.3, Compose 5.7.1, the actual Pi filesystem/boot sequence, effective unit argv and real Rclone System staging layout remain untested by this revision. Confirm the group/ACL checks, shared lock owner/inode, exact snapshot/archive subtree, clean archive import and timings on the Pi. The restore selector is exercised on real Restic with synthetic randomized source paths. No production contact or host changes were made.

## Short operator sequence after review

Run read-only `qualify`. Rehearse alternate-boot native ARM64 with synthetic data. Under separately approved installation scope stage `enroll`, integrate the small System staging payload, install the scoped backup drop-in, then run `run-backup` and `verify-system`. Under approved Core scope run `plan → prepare → promote → run-backup → accept → run-backup → verify-system`. When needed use `status → rollback → run-backup → verify-system`. Qualify B → C separately with pinned 9.5.0 and the existing proxy security controls. Use the [native Pi procedure](native-arm64.md) and keep measured rollback reserve before proposing the production window.
