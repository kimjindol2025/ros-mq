#!/usr/bin/env python3
"""ros-mq: a minimal message queue PoC.

Flow: produce -> consume -> ack -> offset commit -> redelivery -> recovery.
Goal: at-least-once delivery, single process, standard library only.

This is a PoC, not a product. No networking, no concurrency primitives
beyond a single in-process lock. Durability is a JSON-lines append log.
"""

import json
import os
import sys
import time
import threading


class MQ:
    """A single-topic queue backed by an append-only JSON-lines log.

    State model
    -----------
    Two files on disk:
      - <path>.log   : append-only event log. One JSON object per line.
                       event kinds: "produce" (a message) and "ack".
      - <path>.commit: a tiny JSON file holding the committed offset
                       (highest contiguous acked position) -- the cursor.

    In memory we rebuild:
      - messages: list of {offset, payload}
      - acked: set of acked offsets
      - inflight: offset -> deadline (visibility timeout) for delivered-but-unacked

    Delivery
    --------
    consume() hands out the lowest offset that is (a) not acked and
    (b) not currently inflight (deadline in the future). It stamps a
    visibility deadline. If the consumer does not ack before the deadline,
    redelivery() makes the message eligible again -> at-least-once.

    Offset commit
    -------------
    The committed offset is the highest offset such that every offset
    <= it has been acked (contiguous prefix). It's persisted so recovery
    can skip the fully-drained prefix. Acks past a gap stay in the log
    but don't advance the commit cursor.
    """

    def __init__(self, path, visibility_timeout=5.0):
        self.path = path
        self.log_path = path + ".log"
        self.commit_path = path + ".commit"
        self.visibility_timeout = visibility_timeout
        self._lock = threading.Lock()

        self.messages = []          # [{offset, payload}]
        self.acked = set()          # {offset}
        self.committed_offset = -1  # last committed (contiguous-acked) offset
        self.inflight = {}          # offset -> deadline timestamp
        self._next_offset = 0

        self._recover()

    # ---- persistence ----

    def _append(self, event):
        with open(self.log_path, "a") as f:
            f.write(json.dumps(event) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def _write_commit(self):
        tmp = self.commit_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"committed_offset": self.committed_offset}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.commit_path)

    def _recover(self):
        """Rebuild state from the log + commit file on startup."""
        if os.path.exists(self.commit_path):
            try:
                with open(self.commit_path) as f:
                    self.committed_offset = json.load(f)["committed_offset"]
            except (json.JSONDecodeError, KeyError):
                self.committed_offset = -1

        if not os.path.exists(self.log_path):
            return

        with open(self.log_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    # torn last line (crash mid-write) -- drop it
                    continue
                if ev["kind"] == "produce":
                    self.messages.append(
                        {"offset": ev["offset"], "payload": ev["payload"]}
                    )
                    self._next_offset = max(self._next_offset, ev["offset"] + 1)
                elif ev["kind"] == "ack":
                    self.acked.add(ev["offset"])

        # inflight is intentionally NOT persisted: after a restart every
        # un-acked message is immediately eligible again (redelivery).
        self._advance_commit()

    # ---- core ops ----

    def _advance_commit(self):
        """Move committed_offset forward over the contiguous acked prefix."""
        moved = False
        nxt = self.committed_offset + 1
        while nxt in self.acked:
            self.committed_offset = nxt
            nxt += 1
            moved = True
        if moved:
            self._write_commit()

    def produce(self, payload):
        with self._lock:
            offset = self._next_offset
            self._next_offset += 1
            ev = {"kind": "produce", "offset": offset, "payload": payload}
            self._append(ev)
            self.messages.append({"offset": offset, "payload": payload})
            return offset

    def consume(self):
        """Return the next deliverable message or None.

        Eligible = not acked, and not inflight with a live deadline.
        """
        with self._lock:
            now = time.time()
            for m in self.messages:
                off = m["offset"]
                if off in self.acked:
                    continue
                deadline = self.inflight.get(off)
                if deadline is not None and deadline > now:
                    continue  # still owned by an earlier delivery
                self.inflight[off] = now + self.visibility_timeout
                return {"offset": off, "payload": m["payload"]}
            return None

    def ack(self, offset):
        with self._lock:
            if offset in self.acked:
                return False
            self._append({"kind": "ack", "offset": offset})
            self.acked.add(offset)
            self.inflight.pop(offset, None)
            self._advance_commit()
            return True

    def redelivery(self):
        """Expire stale inflight leases. Returns offsets made eligible again."""
        with self._lock:
            now = time.time()
            expired = [off for off, dl in self.inflight.items() if dl <= now]
            for off in expired:
                del self.inflight[off]
            return expired

    def stats(self):
        with self._lock:
            return {
                "total": len(self.messages),
                "acked": len(self.acked),
                "committed_offset": self.committed_offset,
                "inflight": len(self.inflight),
            }


# ---------------------------------------------------------------------------
# self-test
# ---------------------------------------------------------------------------

def _log(msg):
    print(msg, flush=True)


def selftest():
    import tempfile
    import shutil

    d = tempfile.mkdtemp(prefix="rosmq-")
    path = os.path.join(d, "q")
    failures = []

    def check(cond, label):
        status = "PASS" if cond else "FAIL"
        _log(f"  [{status}] {label}")
        if not cond:
            failures.append(label)

    try:
        _log("== 1. produce ==")
        q = MQ(path, visibility_timeout=1.0)
        o0 = q.produce("hello")
        o1 = q.produce("world")
        o2 = q.produce("third")
        _log(f"  produced offsets: {o0}, {o1}, {o2}")
        check(q.stats()["total"] == 3, "3 messages produced")

        _log("== 2. consume + ack + offset commit ==")
        m = q.consume()
        _log(f"  consumed: {m}")
        check(m["offset"] == 0, "first consume returns offset 0")
        q.ack(m["offset"])
        _log(f"  acked offset 0; stats={q.stats()}")
        check(q.stats()["committed_offset"] == 0, "commit advanced to 0")

        _log("== 3. ack out of order (gap) does not advance commit ==")
        m2 = q.consume()  # offset 1
        m3 = q.consume()  # offset 2
        _log(f"  consumed {m2['offset']} and {m3['offset']}")
        q.ack(m3["offset"])  # ack 2, but 1 still un-acked
        _log(f"  acked offset 2 (gap at 1); stats={q.stats()}")
        check(q.stats()["committed_offset"] == 0,
              "commit stays at 0 because offset 1 unacked")

        _log("== 4. redelivery of un-acked inflight ==")
        # offset 1 was consumed but never acked. wait past visibility timeout.
        _log("  waiting past visibility timeout (1.0s)...")
        time.sleep(1.1)
        expired = q.redelivery()
        _log(f"  redelivery expired: {expired}")
        check(1 in expired, "offset 1 became eligible again")
        m_redel = q.consume()
        _log(f"  re-consumed: {m_redel}")
        check(m_redel is not None and m_redel["offset"] == 1,
              "offset 1 redelivered (at-least-once)")
        q.ack(m_redel["offset"])
        _log(f"  acked offset 1; stats={q.stats()}")
        check(q.stats()["committed_offset"] == 2,
              "commit jumps to 2 (1 and 2 now both acked)")

        _log("== 5. recovery after restart ==")
        # produce one more, do NOT ack it, then 'restart' by building a new MQ.
        o3 = q.produce("after-restart-msg")
        _log(f"  produced offset {o3} (unacked)")
        m_pre = q.consume()
        _log(f"  consumed {m_pre['offset']} (held inflight, NOT acked)")
        del q  # simulate process exit

        _log("  --- restarting from disk ---")
        q2 = MQ(path, visibility_timeout=1.0)
        _log(f"  recovered stats={q2.stats()}")
        check(q2.stats()["total"] == 4, "all 4 messages recovered")
        check(q2.stats()["committed_offset"] == 2,
              "committed offset 2 recovered from commit file")
        # the unacked message (offset 3) must NOT be lost and must be redeliverable
        m_after = q2.consume()
        _log(f"  consume after restart: {m_after}")
        check(m_after is not None and m_after["offset"] == 3,
              "unacked offset 3 survives restart (not lost)")

        _log("== 6. no duplicate delivery of acked messages ==")
        q2.ack(3)
        _log(f"  acked 3; stats={q2.stats()}")
        check(q2.stats()["committed_offset"] == 3, "commit advanced to 3")
        # consuming now should yield nothing (all acked)
        leftover = q2.consume()
        _log(f"  consume when all acked: {leftover}")
        check(leftover is None, "no message delivered when queue drained")

        _log("== 7. re-restart: acked messages stay acked (no resurrection) ==")
        del q2
        q3 = MQ(path, visibility_timeout=1.0)
        _log(f"  recovered stats={q3.stats()}")
        check(q3.consume() is None,
              "fully-acked queue delivers nothing after 2nd restart")

    finally:
        shutil.rmtree(d, ignore_errors=True)

    _log("")
    if failures:
        _log(f"RESULT: FAIL ({len(failures)} checks failed): {failures}")
        return 1
    _log("RESULT: ALL CHECKS PASS")
    return 0


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--test":
        sys.exit(selftest())
    print(__doc__)
    print("Usage: python3 mq.py --test")


if __name__ == "__main__":
    main()
