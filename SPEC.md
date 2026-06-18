# ros-mq SPEC (v0)

PoC scope. No networking, no multi-topic, no multi-process coordination
(beyond the fact that recovery is safe because the log is append-only and
fsync'd). Standard library only.

## Storage model

Append-only event log, one JSON object per line:

- `{"kind":"produce","offset":N,"payload":...}`
- `{"kind":"ack","offset":N}`

Every append is `flush()` + `os.fsync()`. The log is the source of truth.
A torn final line (crash mid-write) is detected on recovery as a JSON
decode error and dropped — only the last line can be torn because writes
are append-only and ordered.

A separate `<path>.commit` file holds the **committed offset**, written
atomically via temp-file + `os.replace()`.

## Offset / cursor commit

`committed_offset` = the highest offset N such that **every** offset
0..N has been acked (the contiguous acked prefix). Acks past a gap are
recorded but do not advance the cursor until the gap is filled.

Purpose: marks the drained prefix so recovery / log-compaction could skip
it. (Compaction itself is NOT implemented.)

## Delivery

`consume()` returns the lowest-offset message that is:
1. not acked, AND
2. not currently leased with a live deadline (`inflight`).

On delivery the offset gets a lease deadline = `now + visibility_timeout`.

## Redelivery (visibility timeout)

`redelivery()` removes leases whose deadline has passed, making those
messages eligible for `consume()` again. This is what makes delivery
**at-least-once**: an unacked message will be handed out again.

## Recovery

On `MQ()` construction:
1. read committed offset (if present),
2. replay the log to rebuild messages + acked set,
3. **inflight is intentionally NOT persisted** — after restart every
   unacked message is immediately eligible again.

Result: messages delivered-but-not-acked before a crash are redelivered
after restart; acked messages stay acked and are never resurrected.

## Known to be out of scope (not built)

- exactly-once / dedup on the consumer side
- log compaction / truncation of the committed prefix
- concurrent consumers across processes (file is not locked between procs)
- ordering guarantees under concurrent producers beyond the in-process lock
- backpressure, message TTL/expiry, dead-letter queue
