# What changed in the offline evidence

2026-12-31 UTC · Linux x86-64, Python 3.12.14, SQLite 3.53.1, Restic 0.18.0, repository format 2. [All 75 encrypted backup measurements](evidence/replay.json) · [driver](lab/replay.py) · [tests](evidence/tests.txt).

## Parent selection and physical bytes are separate

Each flat fixture has 128 small files and a 2 MiB file. All captures use the same relative category name. Only the synthetic directory is watched with Linux inotify for distinct regular-file access events during backup. Timestamps, inode metadata and randomized repository parameters make exact byte counts run-specific.

|Step|Parent step|Files read|New data blobs|Δ packs B|Δ index B|Δ snapshot B|Δ total B|
|---|---:|---:|---:|---:|---:|---:|---:|
|1 · seed|–|129|131|2,116,543|5,528|423|2,122,494|
|2 · unchanged in place|1|0|0|0|0|456|456|
|3 · change large file mtime|2|1|0|7,201|273|470|7,944|
|4 · change mode|3|1|0|7,202|273|468|7,943|
|5 · fresh stage, default|–|129|0|7,153|273|420|7,846|
|6 · fresh stage, host/tags|5|129|0|7,191|275|466|7,932|
|7 · same stage, extra tag, default|6|0|0|0|0|467|467|
|8 · fresh stage, host/tags|7|129|0|7,178|273|465|7,916|

Stable files permitted the shortcut. Fresh copies with a chosen parent still required reading content. An ordinary tag selected a parent with an extra special tag in step 8. This follows [tag containment](https://github.com/restic/restic/blob/v0.18.0/internal/restic/snapshot.go#L185-L210) in [latest filtering](https://github.com/restic/restic/blob/v0.18.0/internal/restic/snapshot_find.go), while [group keys](https://github.com/restic/restic/blob/v0.18.0/internal/restic/snapshot_group.go) use the complete sorted tuple. Don't repurpose a parent as recovery or lineage proof. No case justifies changing grouping, suppressing change checks, reusing mutable staging, or weakening random private roots. File access events cannot establish bytes read from disk, RAM cache hits or syscall counts.

Compression comparison on identical inputs (repeating text plus deterministic noise, 4,177,152 B) yielded **4,179,009 / 2,099,354 / 2,099,320 B** repository growth for off / auto / max. The 34 B difference between auto and max is too small for a tuning recommendation. No inference about actual compression, CPU on ARM or artwork/audio.

## Database representation

Each arm starts from the same empty disposable repository template with identical chunker parameters. Each regenerates the same synthetic 1,536 rows of 3,000 pseudorandom bytes at 4 KiB SQLite page size. One connection, WAL with auto-checkpoint disabled. No other writers. Standalone copies use the SQLite backup API in 64-page steps. The idle arm copies a motionless main plus nonempty WAL. Dual includes both forms. Exact duplicate adds a second byte copy of the standalone. Each includes synthetic critical configuration.

|Event|Standalone Δ B|Exact duplicate Δ B|Idle set Δ B|Dual Δ B|
|---|---:|---:|---:|---:|
|Seed|4,649,972|4,650,015|4,649,962|5,034,376|
|No change|1,841|1,874|1,839|1,916|
|24 nearby updates|385,934|385,962|74,910|458,986|
|24 dispersed updates|4,634,656|4,634,691|147,687|4,780,880|
|Checkpoint only|1,845|1,872|4,634,657|386,006|
|Fixture holes and checkpoint|3,987,704|3,987,723|3,987,691|4,318,168|
|Fixture VACUUM and checkpoint|3,986,341|3,986,378|3,986,348|4,370,792|
|Total|17,648,293|17,648,515|17,483,094|19,351,124|

The extra identical representation cost **43,282,432 B logical across seven captures but 222 B physical**. Both arms stored 51 new data blobs. These are lengths of repository files, excluding filesystem allocation slack and provider billing. The separate index and snapshot costs explain why summed packed additions miss part of growth. Eliminating an exact duplicate is principally a local staging/I/O opportunity. Dual cost **1,702,831 B** beyond standalone (~9.65% of standalone). Even that modest difference depends on actual selection and changes. No positive production savings assigned. Checkpointing shifted cost between events. Compaction rewrote roughly 4 MB even after the holes were already captured. No intentional maintenance is warranted by this result.

After dispersed updates and after rewrite both database forms were verified wherever present by exact restored file set, modes and hashes, integrity, foreign keys and every ordered row. The fixtures have no foreign-key relationships. [Counterfactual recovery](recovery.md) adds queue and shared-checkpoint tests. All ten arms passed full repository data checks and **33 clean-destination restores**. No real applications, ARM, cold cloud, concurrent SQLite, failure durability or production manifests tested.

## Reproduce without production inputs

The existing lab binary was authenticated before execution. Verified the [release checksum signature](https://github.com/restic/restic/releases/tag/v0.18.0) using the [public key](https://restic.net/gpg-key-alex.asc) and full fingerprint `CF8F18F2844575973F79D4E191A6868BD3F7A907` from [pinned installation documentation](https://github.com/restic/restic/blob/v0.18.0/doc/020_installation.rst). GnuPG returned VALIDSIG for that exact fingerprint. No personal trust certification implied. Linux amd64 compressed SHA-256 `98f6dd8bf5b59058d04bfd8dab58e196cc2a680666ccee90275a3b722374438e` matched the signed list. Decompressed bytes matched the existing executable byte-for-byte. The driver pins its SHA-256. No downloads, package installs or network clients in the experiments.

With trusted Python, standard library, timezone data and that authenticated Restic on PATH, from the research directory on an isolated disposable x86-64 Linux lab as a non-root user:

```sh
python3 -EB test_offline.py
python3 -EB lab/model.py
python3 -EB lab/cohorts.py
research_dir="$(pwd -P)"
empty_lab="$(mktemp -d)" && (cd "$empty_lab" && python3 -EB "$research_dir/lab/replay.py")
```

Allow at least 1 GiB scratch. No arguments or external data for replay. The temporary tree gets its own secret, explicit local backend, private home/temp, clean child environment, no cache, one Go processor and a 192 MiB soft target. Empty template clones share **synthetic** identity only and must never leave scratch. Only new temporary fixtures are automatically cleaned. No repository removal verbs. Output includes aggregate measurements only. Tests validate the committed evidence separately. Random boundaries, OS metadata and timing may change repeat-run counts and deltas.

Observed 135.64 s wall, 23.16 s driver CPU, 83.00 s child CPU, maximum RSS 21,188 / 100,280 KiB respectively. Largest sampled sum of regular-file lengths at backup/restore boundaries 461,947,524 B. Brief peaks, allocation slack, OS cache and combined service peaks are unmeasured. Results are Linux lab evidence only.
