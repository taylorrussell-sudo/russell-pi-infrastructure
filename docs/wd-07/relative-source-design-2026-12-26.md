# WD-07 relative Restic source qualification · 2026-12-26

Design for owner review. Base `ab7696cc3542cd01f7354e80f4730ceae172deab` (merged PR #4). Follow [the WD-07 operator runbook](operator.md) for recovery, deployment and rollback.

## Pi evidence

The owner tested the installed Restic in a disposable encrypted local repository using a canonical private staging directory, one relative Music Assistant source, and an absolute exclusion file entry. Restic restored and verified the protected settings fixture at the original Music Assistant archive path and omitted the thumbnail fixture. This checks Restic path matching and restore layout for that form. The fixture used a manually written exclusion entry, so the result does not exercise the selector, production staging, or a post-change encrypted restore.

## Proposed correction

For the Music Assistant invocation only, accept a single relative category directory from the existing private stage working directory when it resolves exactly to the canonical stage passed to the selector. Keep the source argument, working directory and archive layout. The selector still receives absolute canonical stage, scratch and live paths and emits literal absolute exclusions. Write its output to an owner-only file outside the selected source within the existing cleanup scope, check its exit status, and attach the file only to the Music Assistant backup command. Reject source or stage drift and preserve the existing failure routing. Scope the runbook correction to the tested relative form.

Before local publication, trace the actual staging, backup dispatch and cleanup privately. Test the relative invocation with the actual selector and representative synthetic data. Require the intended thumbnail omission, the existing archive layout, and verified byte-for-byte restores of settings, databases, queues, Spotify state and unclassified files in the fixture. Preserve prior encrypted Music Assistant and System recovery evidence, review the private before/after diff and run the fingerprint-bound check. Owner approval gates publication and the guarded verification run. Verify all four backup categories and exact targeted encrypted restores of Music Assistant and System. Follow the reviewed rollback path if a gate fails.

No production or retention changes are part of this design. The growth impact is measured after successful deployment.
