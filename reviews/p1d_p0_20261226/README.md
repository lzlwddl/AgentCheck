# P1d P0 decision snapshot regression

Pinned baseline5699e83 reproduced an old09:00 click saving unseen14:00 in memory (before.json).
The new opaque decision_version covers confirmation, full proposal, history, mode
and a monotonic generation; reused local operation IDs cannot reuse it. All three
decision actions compare and mutate under one lock. Stale/missing requests return
409 with a fresh snapshot and never act. The page refreshes the difference without
retrying the choice. Python callers must also pass the displayed decision_version;
old signatures fail closed, not silently act on the newest state.

Calendar96 tests passed, including9 new decision tests, unchanged older assertions
with their required version supplied. Tests cover old accept/keep/recheck,
same-revision replacement, reused-ID ABA, double/concurrent clicks, phase change
and missing versions. This is synthetic local regression evidence, not browser or
external-human signoff. Browser validation is delivered separately later.
