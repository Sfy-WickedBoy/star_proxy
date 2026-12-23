"""Bounded process counters, with no identities or request content."""
from collections import Counter
from threading import Lock
from time import monotonic


class RelayMetrics:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.active = 0
        self.seconds = {}

    def _bucket(self):
        now = int(self.clock())
        if now not in self.seconds:
            self.seconds = {t: counts for t, counts in self.seconds.items() if t >= now - 5}
        return self.seconds.setdefault(now, Counter())

    def start(self):
        with self.lock:
            self.active += 1
            self._bucket()["requests"] += 1

    def finish(self):
        with self.lock:
            self.active -= 1

    def traffic(self, received=0, sent=0):
        with self.lock:
            bucket = self._bucket()
            bucket["received"] += received
            bucket["sent"] += sent

    def database(self, seconds):
        with self.lock:
            bucket = self._bucket()
            bucket["dbTime"] += seconds
            bucket["dbCount"] += 1

    def snapshot(self):
        with self.lock:
            now = int(self.clock())
            total = Counter()
            for second, counts in self.seconds.items():
                if now - 5 <= second < now:
                    total.update(counts)
            return {
                "active": self.active, "qps": total["requests"] / 5,
                "rxBytesPerSecond": total["received"] / 5, "txBytesPerSecond": total["sent"] / 5,
                "dbMeanMs": round(total["dbTime"] * 1000 / total["dbCount"], 2) if total["dbCount"] else None,
            }
