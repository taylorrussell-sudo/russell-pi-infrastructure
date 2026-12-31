# Reproduction and validation

Linux x86-64, 2026-12-31 UTC. Synthetic and static evidence only. Use an unprivileged account in an offline lab with an empty, private scratch working directory, Python 3.12 with SQLite and IANA timezone data, and a trusted Restic 0.18.0 on PATH. No production installation. The tested [Restic release](https://github.com/restic/restic/releases/tag/v0.18.0) Linux amd64 compressed binary matched the published SHA-256 `98f6dd8bf5b59058d04bfd8dab58e196cc2a680666ccee90275a3b722374438e`. That comparison checks the published checksum, not independent signer verification. No dependencies to install in this branch. Allow e.g. 512 MiB scratch and ample memory in a lab, no device admission implied.

From this lab directory in a shell, the first two programs need no scratch input. For the encrypted program change to an empty new private directory. Keep the temporary directory outside Git.

```sh
python3 -B preview.py
python3 -B capacity.py
lab_dir="$(pwd -P)"
fixture_dir="$(mktemp -d)" && (cd "$fixture_dir" && python3 -B "$lab_dir/encrypted.py")
```

Optionally check the public Mountain measurements against the pinned **synthetic** file from an already available read-only Git clone. From this lab directory, with the local public project clone path in `mountain`:

```sh
git -C "$mountain" show 575a4fd6debc2252f40b2f0174173199a207f110:research/ww-09a-2/winter.jsonl |
  python3 -B capacity.py --audit-public
```

The input size is capped and its digest checked before parsing. [Result](../evidence/archive-audit.txt) · [public sensitivity tables](../evidence/projections.md). Direct run checks the two reserve series, horizon and pre-credit thresholds. No operational data or CLI for account access.

## What ran

[Encrypted result](../evidence/encrypted.json) · Python 3.12.14, SQLite 3.53.1, Restic 0.18.0 built with Go 1.24.1. Three newly initialized format 2 repositories. Random private root under the working directory, fresh per-fixture paths and secrets, umask 077, explicit local backend, empty inherited client environment, no cache, child HOME and TMPDIR confined, one Go processor, 192 MiB Go soft target. No repository argument, supplied paths, external inputs, remote commands or maintenance verbs. Only temporary lab roots are automatically cleaned up. Use trusted binaries and a private unshared working directory. No OS network sandbox claim.

* Thirteen household snapshots from three four-category jobs in one day, historical and current synthetic hosts, plus a partial extra-tag snapshot. Host+paths and host+tags+paths both produced 13 groups. Host+tags yielded eight ordinary groups and one extra. Tags alone reduced these to five. Relative sources recorded the randomized absolute metadata paths and selected no parent. Restored the middle complete job by full IDs and verified exact membership and bytes in four fresh destinations. Both job order and file content were controlled.
* Initial four-category input 4,194,308 B, repository delta 4,201,335 B. Same-host repeated job 4,194,308 B, one new data blob, packed additions 2,836 B and **5,885 B** repository delta. The first development assertion wrongly expected four new markers. The common marker deduplicates across categories. The corrected test checks precisely that. No claim of a portable ratio.
* Two SQLite experiments run one at a time, six snapshots each. Seed 2,048 rows of 3,000 deterministic pseudorandom bytes, 4 KiB SQLite pages. Update 32 clustered rows, then 32 distributed rows, checkpoint, then **fixture only** delete every eleventh key and VACUUM to stimulate a rewrite. No live file copy. In the idle case one connection is held, no activity during copying main and any nonempty WAL. The second uses the SQLite online backup API to a fresh file after the same operations. Before checkpoint and after rewrite both methods restored with exact file verification, SQLite integrity and ordered row equality. Each repository passed a complete Restic data read check.

|Event|Idle main + WAL, repository Δ B|Online copy, repository Δ B|Interpretation|
|---|---:|---:|---|
|Seed|6,200,726|6,200,717|Different logical and compressed amounts|
|No data change|1,907|1,904|Zero new data blobs, metadata still costs bytes|
|Clustered|99,202|386,104|96,000 B of changed payload does not fix chunk cost|
|Distributed|196,181|6,179,238|Same changed payload, broad main-file churn|
|Checkpoint|6,179,256|1,903|Idle approach pays much of that cost later|
|Rewrite|5,631,994|5,631,989|Smaller logical database, expensive new bytes|

The replay measures local repository file lengths before and after successful commands. These exclude filesystem block slack, backend accounting and transient peaks. Independent random chunker parameters, keys, file metadata and clocks can change exact counts. The direction and scale depend on workload. No concurrent writers, application locks, migration, native service timing, crash/power safety, Pi page/cache behavior, integrity of real backups or WAN performance tested.

**Resource observation.** Recorded 30.75 s elapsed, Python / maximum child RSS 18,204 / 90,040 KiB, CPU 6.15 / 19.06 seconds, peak sampled file allocation 205,471,744 B (~196 MiB). Linux getrusage reports separate maxima, no joint cgroup peak. Sampling roughly every 0.1 s plus traversal misses brief peaks and excludes directories, OS page cache and unrelated services. Traversal adds CPU. A soft runtime target cannot guarantee an RSS ceiling. Do not transfer this to a shared Pi amid swap activity.

## Preview exercise

[Six passing test methods and comparison](../evidence/preview.txt). Generated opaque IDs and invocation metadata only, no manifest importer, no action output. Tests cover permutation invariance, expected category counts, paired versus four-way scope, protected sibling closure, full and missing IDs, incorrect category, duplicate records, wrong repository, changed metadata and counts between reads, policy drift, a complete pin saturation case, unknowns, incomplete or failed stages, older hosts/layouts, extra tags, ambiguous instants, missing timestamps, aware spring gap and autumn fold, local month/year boundary and ISO week-year. The preview uses a fictional DST zone. It assumes upstream invocation evidence, exact layout and proof validity are already classified. Ambiguous rows are held in the fixture. Operational blockers, receipt signatures, private manifest completeness, real lock races, multi-lineage review, authorized approval and execution are intentionally outside the simulation. Read the [full design](../retention.md).
