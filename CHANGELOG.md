# Changelog

## v0 (2026-06-18)

Initial PoC. Single-file `mq.py` (stdlib only).

- produce: append `produce` event to fsync'd JSON-lines log
- consume: lease lowest eligible message with visibility-timeout deadline
- ack: append `ack` event, advance committed (contiguous-acked) offset
- offset commit: atomic temp-file + `os.replace` of `<path>.commit`
- redelivery: expire stale leases -> at-least-once
- recovery: replay log + read commit file; inflight not persisted so
  unacked messages are redelivered after restart
- `--test` self-test covering the full flow incl. out-of-order ack gap,
  redelivery, and two restarts. Observed: ALL CHECKS PASS.
- Verified additionally across 3 real OS processes (produce / consume-
  no-ack / fresh-restart): unacked message redelivered after restart.
