# WD-08B.5b · 2027-01-02 UTC

The owner reported one remaining overlap in .5a. A synthetic L519 early return for the Christmas management action reproduced the sole failure. The pinned reader now recognizes a flag reset and two cancellation methods on the handler event followed by return. Only the exact non-dispatching branch is excluded from the duplicate check. All other branches remain checked. The real private method names still need verification on the Pi.

47 Python tests passed locally (python3 -ESB -m unittest), including the complete synthetic qualification, extra dispatch, wrong event, missing return and duplicate outside the guard. Both frontend checksums passed. No UI, installation, runtime, backup or recovery changes. Prior screenshot evidence still applies. Use the fresh qualification block in PR #14. Keep previous cases private. See RECOVERY.md for pending gates and rollback. No merge or deployment.
