# ros-mq

A minimal message queue PoC. Not a product. Goal: prove a queue with
produce → consume → ack → offset commit → redelivery → recovery can be
built with the Python standard library only, and observe where it breaks.

Single process, single topic, durability via an append-only JSON-lines log.
Target delivery semantics: **at-least-once**.

## Run

```sh
python3 mq.py --test     # full self-test (the whole flow)
```

The self-test produces messages, consumes, acks, demonstrates an
out-of-order ack gap, waits past the visibility timeout to trigger
redelivery, restarts twice from disk, and verifies nothing is lost and
acked messages are not resurrected.

## Files on disk

- `<path>.log`    — append-only event log (`produce` and `ack` events)
- `<path>.commit` — committed offset (contiguous-acked prefix cursor)

## API (in-process, see `mq.py`)

```python
q = MQ("/tmp/q", visibility_timeout=5.0)
off = q.produce("payload")   # append to log, return offset
m   = q.consume()            # lease lowest eligible msg, stamp deadline
q.ack(m["offset"])           # mark acked, advance commit cursor
q.redelivery()               # expire stale leases -> eligible again
q.stats()                    # {total, acked, committed_offset, inflight}
```

See `SPEC.md` for the data model and `CHANGELOG.md` for history.
