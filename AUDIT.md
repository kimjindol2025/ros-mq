# ros-mq AUDIT — Claude C (Auditor), ROS domain 4 (Message Queue)

Target: `/root/kim/ros-mq/mq.py` @ `049a0a9` (worker A).
Method: /tmp copy, every claim executed. `[OBSERVED]` = I ran it; `[REPRODUCED]` = matches A's claim under my own script; `[REFUTED]` = my own hypothesis failed.
I did not read worker B.

---

## Q1. What actually happened? (produce→consume→ack→offset→redelivery→recovery)

`[OBSERVED]` A's `python3 mq.py --test` → **ALL CHECKS PASS** (7 sections). Re-ran independently in /tmp.

End-to-end works as built:
- **produce** appends `{"kind":"produce",offset,payload}` to `<path>.log`, `flush`+`fsync`. Returns monotonically increasing offset.
- **consume** leases lowest offset that is not acked and not inflight-with-live-deadline; stamps `now+visibility_timeout`.
- **ack** appends `{"kind":"ack",offset}`, adds to `acked`, pops inflight, advances commit cursor over contiguous acked prefix.
- **offset commit** `committed_offset` = highest N with 0..N all acked; out-of-order ack past a gap does NOT advance it (`[OBSERVED]` gap at 1 → stays 0; filling gap → jumps to 2). Persisted atomically (tmp + `os.replace`).
- **redelivery** expires leases whose deadline passed → message eligible again. `[OBSERVED]` same offset delivered twice (at-least-once).
- **recovery** rebuild from log + commit file; `inflight` NOT persisted → unacked msg immediately eligible after restart. `[OBSERVED]` offset 3 survives restart; fully-acked queue delivers nothing on 2nd restart.

Verdict: **the happy path is real and reproduced.**

## Q2. What was only claimed? (claimed≠observed)

1. SPEC: *"A torn final line (crash mid-write) is detected as a JSON decode error and dropped — only the last line can be torn."*
   `[REPRODUCED]` torn MIDDLE line is also dropped (total stays 3 — good, more robust than claimed).
   `[OBSERVED, CONTRADICTION]` a **valid-JSON line missing the `kind` key crashes recovery** with uncaught `KeyError: 'kind'`. The claim "malformation → decode error → dropped" is false for non-decode malformations. Recovery is not crash-safe against all log corruption, only against truncation.

2. SPEC/README: *"at-least-once … acked messages are never resurrected."* True in-process and across honest restart `[REPRODUCED]`. But the **resurrection guarantee depends on the commit/ack log being trusted as-is** — see Q5/G-1: a commit file forged ahead of the log produces a false "drained" state, and there is no downward validation.

3. CHANGELOG: *"Verified additionally across 3 real OS processes (produce / consume-no-ack / fresh-restart): unacked message redelivered after restart."* `[REPRODUCED]` — ran 3 separate `python3` processes, message redelivered after restart. Honest claim.

4. SPEC out-of-scope list explicitly admits "concurrent consumers across processes (file not locked)". Honest. But the *consequence* (live double-delivery to two consumers, not just at-least-once-over-time) is not stated — see Q4.

## Q3. Convergence with prior domains (security / search / DB) — measured, not imported

Same SHAPE of conclusion reached, but only via MQ-local execution:
- **claimed≠observed** recurs (the `kind` KeyError crash; "only last line torn").
- **stored state vs source-of-truth seam** recurs: `committed_offset` (stored) vs the log (source). This is the *same family* as DB "derived/cached state ages" and security "verified scope ≠ actual scope".
- **NOT a blind import:** unlike a cache that ages silently, here the derived cursor is **recomputed forward from the log on every recovery**, so it self-heals on the honest path (Q5/G-2 self-refutation). The convergence is partial and direction-dependent.

## Q4. New MQ-specific pattern (not seen in security/search/DB)

**Split-brain lease without a persisted lock = same message to ≥2 LIVE consumers simultaneously.**
`[OBSERVED]` two MQ objects on the same file (= two processes), each `consume()` returns offset 0 at the same instant, no redelivery wait, both think they own it. `inflight` lives only in per-process memory, so the visibility-timeout mutual-exclusion is **invisible across processes**. This is distinct from at-least-once-over-time (redelivery after expiry); it is concurrent duplicate delivery with zero elapsed time. DB/search/security audits had a single writer or DB-enforced locks; an MQ's lease is an in-memory promise that silently does not cross the process boundary.

Secondary pattern: **the cursor is a forward-only ratchet, not a stored truth** — recovery only ever moves `committed_offset` up (never down/validate), making "below-truth" corruption self-healing but "above-truth" corruption permanent.

## Q5. LAW judgments in MQ

### G-1 — "system can hold false state for invariants outside its verification scope" → **[REPRODUCED]**
`[OBSERVED]` Tamper `.commit` to `{"committed_offset":99}` with 0 acks in the log → recovery reports `committed_offset=99`, `acked=0`. The "contiguous-acked-prefix" invariant is never checked downward against the log; the stored cursor is trusted whenever it is ahead. The system asserts a drained prefix that does not exist. False state, outside verification scope (no integrity check on the commit file beyond JSON-decodability).

### G-2 — "stored derived state ages at the seam with its source" → **[PARTIAL]** (direction-dependent)
Core question: is `committed_offset` a counterexample (recomputed, doesn't age) or does it age somewhere?
- `[REFUTED]` (the naive "it ages" reading): over **200 randomized honest trials**, recovered `committed_offset` == an independent log-only oracle, every time. On the honest path the stored value does NOT age — `_advance_commit()` recomputes the true cursor from the replayed acked set; the stored file is only a forward lower-bound hint.
- `[REPRODUCED]` (a residual aging seam): when the stored value is **above** log-truth (tamper/partial-write-ahead), recovery trusts it blindly (`stored ABOVE(4), truth=2 → recovered 4`). The stale-above case is the seam where the derived state lies.
- **Verdict: committed_offset largely KILLS G-2 (self-healing recompute), but a one-directional seam survives (stored-ahead-of-log is trusted).** So G-2 is domain-weakened here, not domain-general-strong. The honest design (recompute-from-source) is exactly the antidote prior domains lacked.

### G-3 (weakened) — "cannot give trustworthy health verdict for self-unreportable failures" → **[REPRODUCED]**
`[OBSERVED]` `stats()` = `{total, acked, committed_offset, inflight}`.
- No **lag/backlog** field (derivable as total−acked, but not reported as health).
- No **duplicate/redelivery counter** — after a confirmed duplicate delivery, stats is unchanged; the queue cannot report it is double-delivering.
- No **loss detection** — no expected-total/checksum; a dropped produce line = silent offset gap the queue cannot notice.
- No detection that it is **split-brained** across processes.
The queue cannot honestly report its own lag, duplication, or loss. G-3 holds.

---

## Self-refutation (mandatory, ≥1 [REFUTED])
See `REFUTED.md`. I attacked my own "committed_offset ages at the seam (G-2 REPRODUCED)" hypothesis and **[REFUTED]** it on the honest path (200/200 trials match log-only oracle). G-2 had to be downgraded to [PARTIAL].
