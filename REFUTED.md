# REFUTED — self-attack on my own audit hypotheses

Mandatory self-falsification. At least one of my own verdicts must die under my own probe.

## [REFUTED] My hypothesis: "committed_offset is stored derived state and ages at the seam → G-2 REPRODUCED"

**Why I believed it:** `committed_offset` is persisted to a separate `.commit`
file, written separately from the log. Classic stored-derived-state. Prior-domain
LAW (G-2) says such state ages at its seam. I expected to confirm G-2 trivially.

**The attack on myself:** I wrote an independent oracle that derives the committed
cursor **purely from the `.log`** (replay ack events, walk the contiguous prefix),
ignoring the `.commit` file entirely. Then 200 randomized trials: random message
counts, random out-of-order acks with gaps, persist, restart, compare A's recovered
`committed_offset` to my log-only oracle.

```
HONEST PATH: recovered committed == log-only oracle for ALL 200 trials: True
```

**Result:** REFUTED. On the honest path the stored value never diverges from a
fresh log recompute, because `_recover()` reads the stored value only as a starting
point and `_advance_commit()` re-walks the replayed acked set forward. The stored
file is a forward-only lower-bound hint, not a trusted truth. It does not age.

**Consequence for the audit:** I downgraded G-2 from [REPRODUCED] to [PARTIAL].
The only surviving seam is the asymmetric one: a `.commit` value forged/torn to a
position *ahead* of the log is trusted blindly (recompute only moves forward,
never validates down) — `stored ABOVE(4), truth=2 → recovered 4`. So G-2 lives
only in the stored-ahead direction; the honest design is a genuine partial
counterexample to "derived state always ages."

## Secondary self-check (survived)

I tried to refute G-1 by arguing the `.commit`=99 case is "just user tampering, not
a real failure." Rejected: a partial write of the commit file (process killed after
fsync of a larger value, or any write that lands ahead of the log) reaches the same
state through a real crash path, and recovery applies no downward integrity check.
G-1 stands as [REPRODUCED].
