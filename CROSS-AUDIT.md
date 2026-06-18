# CROSS-AUDIT — does MQ converge with security / search / DB domains?

Auditor: Claude C. All judgments from MQ-local execution; prior-domain conclusions
referenced only as the LAW statements I was asked to test, not re-imported as truth.

## Convergent (same conclusion, independently reached)

| Pattern | Prior domains | MQ evidence | Verdict |
|---|---|---|---|
| claimed≠observed | security/search/DB | SPEC "only last line torn / decode-drop"; observed `KeyError 'kind'` crashes recovery on a non-decode malformation | CONVERGENT |
| false state outside verification scope (G-1) | security (verified scope ≠ real) | forged `.commit`=99 with 0 acks → reports committed_offset=99 | CONVERGENT |
| no honest self-health for unreportable failures (G-3) | all | stats() has no lag/dup/loss/split-brain field | CONVERGENT |

## Divergent (MQ refines or breaks the prior law)

| Pattern | Prior law | MQ finding | Verdict |
|---|---|---|---|
| stored derived state ages (G-2) | DB: cache/derived state ages at seam | committed_offset is RECOMPUTED forward from the log on every recovery; 200/200 honest trials match a log-only oracle → does NOT age on honest path | DIVERGENT / weakened. MQ shows the antidote: derive-from-source-on-read instead of trust-stored. Only the stored-AHEAD-of-log direction still ages. |

## New MQ-only pattern (absent in security/search/DB)

**Cross-process split-brain lease.** Visibility-timeout mutual exclusion is an
in-memory promise (`inflight` dict) that is never persisted or file-locked, so two
processes lease the *same* offset to two live consumers at the same instant —
concurrent duplicate delivery, not at-least-once-over-time. Prior domains had a
single writer or a DB-enforced lock; the MQ's "lease" silently evaporates at the
process boundary. `[OBSERVED]` proc1 and proc2 both got offset 0.

## Net reading

The LAWs are **mostly general but not uniformly strong**. G-1 and G-3 reproduce
cleanly. G-2 is the interesting case: an MQ whose cursor is recomputed from an
append-only log is a partial COUNTEREXAMPLE to "derived state always ages" —
it ages only when the stored hint is forged ahead of its source. The design
discipline "recompute from the log, treat the stored value as a lower-bound hint"
is precisely what neutralizes the seam other domains suffered from.
