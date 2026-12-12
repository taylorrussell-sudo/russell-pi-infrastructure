# Backup impact and recovery coverage

The toolkit adds two dedicated recovery snapshots to the existing encrypted Home Assistant Restic/Rclone repository per authorized transaction. Acceptance also runs the existing guarded Home Assistant backup job against the live canonical configuration and verifies decryption and scoped restore before enabling restart. An unchanged already verified archive can be considered for reuse at review. The implemented transaction takes a fresh dedicated reference and checks its restored bytes. Restic deduplication may avoid uploading duplicate chunks. It still incurs I/O, rehashing and snapshot processing. No new production repository, credentials, retention or schedule changes are required.

## Capacity and transfer

Registry descriptors give ARM64 compressed layer totals of 637,862,647 bytes for A and 677,341,993 bytes for B/C. These approximate a clean pull of each version before overlap and protocol overhead. They do not predict Docker save tar size or the extra bytes introduced by alternate dependencies or writable layers. C can share the B base image, but its effective dependency set may require separate bytes. The actual evidence is Docker archive byte count, measured local disk delta and Restic backup/restore durations. Preserve imported image ID and rootfs diff IDs alongside OCI registry metadata.

Plan space for source config and WAL, candidate tree, sealed cold copy, restored verification copy, recorder scratch main+WAL, image archives and transient restored image tar, plus daemon extraction and migration headroom. Retaining multiple rollback pairs adds one candidate and one sealed tree per transition. A conservative local planning bound during validation is three additional full uncompressed config trees across staging and restore, one standalone DB+WAL scratch, two copies of the largest archive and the unpacked layers, in addition to existing disks and retained runs. Use actual `du` and `df`, count inodes and include sparse-file worst case. Do not add archive bytes to the daily backup’s source selection implicitly. Review existing include/exclude scope and choose a private staging location outside ordinary scanned trees.

```bash
df -B1 "$wd_root" "$wd_baseline_config"
df -i "$wd_root" "$wd_baseline_config"
du -s -B1 "$wd_baseline_config" "$wd_run/image" "$wd_run/checkpoint"
du -s -B1 --apparent-size "$wd_baseline_config" "$wd_run/image"
stat -c '%s bytes' "$wd_run/image/image.tar"
restic stats "$wd_image_snapshot" --mode restore-size
restic stats "$wd_state_snapshot" --mode restore-size
```

Record `data_added_packed` and `total_duration` from a private `restic backup --json` summary when the installed version reports them. Compare backend counters where available. At 10 Mbit/s, 638 MB of uploaded bytes needs at least about 8.5 minutes in one direction before overhead. Estimate upload and download separately using actual effective rate and new bytes, and include hashing, verification and provider latency. Stage the large image before freeze and measure exact-state verification. Keep enough rollback reserve if the restore endpoint slows down. If the measured stopped-state transfer and verification exceed the budget, roll back in time and revise the window before retrying. The regular 03:00 workflow and 30-minute service timeout remain unchanged.

## What counts for the Core gate

| Area | Essential evidence |
| --- | --- |
| Exact effective image | Verified immutable Core identities, documented writable-layer disposition, encrypted image restore/import into a clean image store, exact image ID and layer check, boot matching state offline on native target. |
| Exact stopped state | Private full tree, launch/proxy support, auth, custom components, dashboard assets and TaskMate Store, consistent SQLite main/WAL, content and metadata seal. Verify encrypted restoration against full snapshot ID and same seal. |
| Fast rollback | Previous sealed tree restored to the canonical bind, pinned Compose definition restored, and candidate disabled before creating and starting the matching previous container. Hold previous software, pre-migration state and proxy together. Measure clock against the rollback reserve. |
| Scheduled backup and durable launch | Shared guard checks the active canonical inode and effective Compose selection. Restore a snapshot created by the real guarded job and verify critical files plus recorder history and progress before acceptance. Reuse proven targeted recovery for unchanged areas. Confirm scope, last successful snapshots and accessible key material. Re-run a representative HA restore for changed areas and verify the next scheduled result. |
| Full NVMe exercise | Deferred to wider disaster recovery. Includes bootloader, host OS, services, credentials, independently managed application recovery, storage layout and full bring-up in order. It is separate from Core rollback acceptance. |

The toolbox hashes xattrs, hard-link topology and ownership and fails closed when restore cannot reproduce them. It skips no required file by design. The supported layout has a single writable config bind and SQLite inside that tree. Out-of-scope volume writes, remote databases, unaccounted external state, unsafe special files and excluded resources need a separate reviewed coverage plan. Any private checkpoint receipts belong outside Git, with an independently reachable record of role, full snapshot IDs, saved archive hash, recovery image ID, seal, cutoff and exact tool revision.


## System control coverage

The existing `raspberry-pi-system` stage includes a bounded WD-00 payload of up to 2 MiB of source control files plus a small generated manifest. Include only the exact installed revision, private site and backup definitions, changed source-selection inputs, journal, Compose variants and retained checkpoint receipts. A separate System subtree restore verifies this payload before the first prepare and after each completed transaction. The image tar, config checkpoint, failed candidate, public wheelhouse and scratch restores stay outside the daily System selection. The consolidated job still runs all four categories through its existing Rclone/Restic, SQLite, alert and timer settings.
