# WD-08.1 · What is actually using encrypted backup space?

**Keep the existing daily encrypted four-category job, private staging, authentication boundaries and independent v1 writer. Hold v2.** The free allocation is plausible for a sufficiently low measured draw. Year-long sustainability is unproven even without expansion. No new storage, hardware or service is assumed. Use existing records before authorizing any new measurement.

First reconcile local evidence. If comparable quota records are absent, seek approval for four small aggregate observations over one week. Make the capacity decision earlier if the next job or recovery margin is threatened. No deletion, retention policy, code change or access is authorized by this report.

## What changes the decision since WD-08

* **A parent can save no reads.** All 129 files in a rebuilt random stage were read even with a selected parent. Zero new data blobs were needed. A special-tag snapshot could be selected as parent of an ordinary one. Keep the staging boundary and verify recovery by exact identity.
* **Ask which database forms are staged.** In seven captures a second byte-identical SQLite copy cost 222 extra encrypted bytes despite 41.3 MiB more logical input. Separate main/WAL plus standalone cost 1.62 MiB more. The installed selection remains unknown. The first case mainly wastes local work. Neither result supports excluding a database.
* **WW-11C provides specific opportunities to skip a redundant job.** Preserve the intermediate release pair. Use a qualifying post-host scheduled job and the eligible HA member of the later Mountain finalization. Never substitute an overnight snapshot for that new finalization.
* **Account for v1 itself.** Its earlier synthetic monolithic history accelerated with age. Extrapolating the late normal slope spends more than a GiB in a year. Recheck observed growth before promising a free year. Stress monthly admission needs at least 1,688 MiB + 1,024 MiB, plus ordinary and unrelated growth, exceptional costs and proven time margins.
* **Unclassified records block retention.** A numerical inventory discrepancy or unknown dependency prevents proof. The count of snapshots alone cannot fund a recovery plan.

[Architecture and app attribution](architecture.md) · [Matched encrypted experiments](experiments.md) · [Read-only evidence request](measurement.md) · [Protection and release gates](recovery.md) · [Capacity and resource assumptions](capacity.md) · [30/60/90/April/year tables](evidence/budget.md) · [Dated handoff](handoff-2026-12-31.md)

## Ranked minimum-change roadmap

Ranges below are conditional lab results or mechanisms. Allow **zero** new production savings until verified. Approval is specific to each step.

|Priority and status|Physical benefit and confidence|Effort, RAM and time|Risk, reversibility, approval and validation|
|---|---|---|---|
|1 · Read-only measurement|0 saved. High decision value from account trajectory and inclusion mapping.|Low. Offline reader bounded. Four quota samples only if missing.|Approve local review and quota evidence separately. Stop on busy, stale, unsafe or mismatched evidence. No persistent agent.|
|2 · Reuse exact eligible checkpoints|0 to one extra job's marginal growth per avoided duplicate. High confidence in avoiding a stop, low in bytes saved.|Low. Avoids staging, memory peak, Music interruption and uploads for that duplicate.|Approve release practice per applicable gate. Require verified current pair, coverage, age, identity and data drift checks. When ineligible use existing approved process.|
|3 · Target proven redundant stage representations|Exact duplicate mainly saves temporary disk and file reads. Dual-form fixture saved ~9% of dual physical growth by keeping standalone. Low transferability.|Medium. May reduce local copy and scan work. Extra online copies could increase load.|Implementation review only after confirmed duplication, equivalent cutoff and recovery. Joint WD-00, WD-07 and Mountain fingerprint review. Keep former script, receipts and protected data for approved reversal.|
|4 · Review HA nested exports and exact generated artifacts, then Music derivatives|Unknown. Potentially material only if frequently changed and unique. No credit for static assets or existing exclusions.|Medium. Measure metadata first. Regeneration can consume CPU, network and memory.|Approve each narrow change separately. Prove source access, exact restore, offline boot, queue and session continuity. Restore prior rules and requalify on failure. No broad cache removal.|
|5 · Protected 14/8/6 preview only|Potentially large or zero. Low confidence until all historical references and actual marginal physical bytes reconcile.|Moderate review. Later maintenance can have high RAM, transfer and temporary space costs.|Require every role and dependency, independent copy, owner approvals per release of protection and separate irreversible decisions. Discard any stale preview. No guaranteed undo after removal.|
|6 · Optional future stage or runtime changes|No established gain from stronger compression, path stabilization, independent System-only job or changing snapshot method.|High qualification cost. Steady stages risk stale data, overlap and confidentiality. Separate jobs complicate guards.|Defer. Require isolated equivalence and failure trials, owner review and exact rollback of all paired controls before considering a change.|

Reject routine history reduction, dropping Music cache DB, copying a changing DB file set, automatic expiry, stopping unrelated services or relying on future browser savings. Do not change authorization, locks, deadlines, software versions or collector behavior to meet a quota. Preserve encrypted offsite recovery and independently accessible key and release custody.

## Acceptance boundary

Evidence is static review and controlled Linux x86-64 simulation. See [test output](evidence/tests.txt), [encrypted measurements](evidence/replay.json), [archive anchors](evidence/archive-check.txt) and [synthetic protection counts](evidence/cohorts.json). No live workload, native hardware, recovered container boot or real provider timings were tested. Any future implementation needs an independently approved clean pre/post restore on matched software, default-deny native isolation with synthetic peers, exact database and history checks, one successful subsequent scheduled job, validated restart/alert behavior and explicit owner acceptance. A failed proof stops progression.
