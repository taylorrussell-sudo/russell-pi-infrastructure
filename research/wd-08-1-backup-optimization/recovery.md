# Cohort safety before capacity estimates

The [WD-08 retention specification](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/blob/32852bb217049cc39e58cfd689995046dcf7ef90/research/wd-08-backup-sustainability/retention.md) remains the review baseline. No automatic release, removal utility or maintenance sequence is included.

## New recovery dependency

The owner distinguishes currently deployed HA integration 0.3.0 / Mountain 0.7.1 from merged 0.3.1 / 0.7.2. The [WW-11C checklist](../../wall/whitewater-access/release/0.3.1/RECOVERY.md) makes three exact pairs significant. Do not treat branch contents as deployment receipts.

1. **0.3.0 / 0.7.1**. A current eligible scheduled or finalization proof can support the pre-change check. Match immutable software, installed metadata, configuration, policies and state. Preserve full HA and System IDs, exact selectors and independent writer/rollback evidence.
2. **0.3.1 / 0.7.1**. Separate host approval. Only the component manifest and Python view change. Verify all five files, original owners/modes, unchanged JS registration, dashboard, native mapping, secrets, sessions, viewer policy and denied access. One Core restart in that window. Require physical acceptance and one eligible consolidated post-change recovery of the new pair. An overnight run is eligible only after the change with matching scope and no drift.
3. **0.3.1 / 0.7.2**. Separate Mountain approval. [Finalization](https://github.com/taylorrussell-sudo/whitewater-mountain/blob/756b747485c983d31bb8a3849478f7b6c98cc1e5/deploy/pi/upgrade.py#L963-L1026) records the prior inventory and requires one eligible new System result. Reuse the matching HA member of that run after verification. No generic prior ID can replace it. Verified the referenced public upgrader digest against the WW-11C pin. Match active selector, release record, wrapper, recovery template, ingress, firewall, units and effective drop-ins. Preserve independent archive continuity. Reconcile interrupted finalization before retry.

If reversal becomes necessary after stage 3, retain 0.3.1 until Mountain has returned to verified 0.7.1. Then, only if needed, restore both original integration files and verify the paired state. Preserve newer sessions, history and archive rows. No expert text capture. A two-file reversal is independent of archive recovery.

## Proof matrix for a later private preview

|Invariant|Required evidence and failure response|
|---|---|
|Complete population|Reconcile reported total against disjoint, exactly classified members and unknowns, with duplicates and multi-tags explicit. Any unresolved residual blocks the **whole** preview. Counts alone cannot show which records are extra. Never reconstruct a missing manifest from a spot check.|
|Identity|Exact repository ID and endpoint scope, full IDs, complete sorted tags, host epoch, actual source and archive layout, service invocation and transaction stage. Sort reports by full ID. Randomized paths cannot identify cohorts. Host/tag groups can reflect prior hosts, additional tags or changed edition. Privately compare host × tag tuple × era × layout with existing receipts.|
|Coherence|Require one successful member per category, same authoritative invocation and stable deployment with all applicable verification. Hold unclassified sources, legacy releases, ties, failed, interrupted, partially recovered and special jobs. Earlier sanctioned residual pairs require their own authenticated history. Do not synthesize missing members.|
|Protections|Union all prior WD-07 direct references with later receipts, last-known-good, pre/post installs, rollback, pending and failed releases, WD-00 software and state, credential/security boundaries, HA and Music settings, Calendar, all Mountain pairs, v1 writer setup, empty/active/populated proofs and transitions. Bind each reference to category, repository, role, exact restore and identity. Require dependency inventory completeness across storage media.|
|Closure|Take every sibling of each selected member and every required related recovery point, recursively, including cross-application and older predecessor links. Every reference must resolve once. Preserve all Calendar and System snapshots separately. Those category holds alone do not promote every ordinary job to a release point. Any independently required System/Calendar dependency does promote the linked job.|
|Archive|Preserve last verified populated v1, cutover prefix, independent monthly stages 0–3, first and later seal proofs, catalog, UUID and watermarks. Each stage needs a distinct new full System ID and independent recovery. No merging epochs. No season expiry.|
|Drift|Bind canonical input/output hashes to a separate trusted owner record, exact category and reason counts, timezone rules, approved job mapping and ledger revision. Recompute after any drift, including a new job, policy or changed evidence with identical counts. Discard stale review. No action follows automatically.|

Only after each check passes, select newest complete job per latest **occupied** civil day, ISO week-year and month within each approved lineage by aware UTC completion time and pinned local zone. Union buckets and apply closure. Preserve newest, verified and explicitly protected points regardless of overlap. Require independent clean restores of exact retained cohorts and role-specific contents, including isolated matched boot with default-deny networking and synthetic peers. Retain independently accessible recovery instructions, keys and encrypted rollback copy. No approval to test real data here.

## Synthetic qualification

[Generated history](lab/cohorts.py) · [counts](evidence/cohorts.json). A strict subset of the above rules is modeled. Two separately bucketed fictional hosts, two jobs/day for 210 days, four changing source paths per job, eight host/tag keys. Job identity, role and status are synthetic authoritative inputs. An extra tag, unsupported edition, missing metadata, ambiguous join, missing reference or wrong repository stops estimation. No real manifest adapter. Three more complete jobs enter through dependency closure including a cycle.

|Daily / weekly / monthly|Complete points held|HA / Music held each|Calendar / System held each|
|---|---:|---:|---:|
|7 / 4 / 3|28|28|420|
|14 / 8 / 6|50|50|420|
|30 / 12 / 12|85|85|420|

Keep 14/8/6 as a **preview comparator**. Splitting lineages and preserving dependencies explains why it holds more than the WD-08 single-lineage exercise. Shorter coverage trades delayed-error protection for uncertain byte savings. Permanent references can saturate all 420 jobs. Review obsolete roles individually after proven supersession, never expire them automatically. Require owner approval per role and full ID, separate from any future maintenance.

For the separate five-job microcase, all jobs share a day. Security pins job 0, which depends on job 2. Job 4 wins all latest buckets. The lab generated 20 members versus an alternative history of 16 containing those three complete cohorts plus every Calendar/System member. Both restored all twelve mandatory members, checking config bytes and modes and each Music queue from the cache DB. Physical growth **1,217,827 vs 948,075 B**, difference **269,752 B**. The fixture gives HA large unique changes and Music small ones. The 20% count difference yielded a 22.15% byte difference here. With shared chunks it could be close to zero.

These are independent from-empty histories. **No measured in-place reclamation.** Already allocated packs persist while references exist and partly used packs may require replacement plus index space. Trash, versions, other objects and lag can delay relief. Assume zero recoverable capacity until exact scope, protected survival, independent fallback, peak funding and post-operation settlement are independently demonstrated with separate approvals. No guaranteed reversal after data loss.
