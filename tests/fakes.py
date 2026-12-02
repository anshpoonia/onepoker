import heapq
import itertools


class Handle:
    def __init__(self):
        self.cancelled = False

    def cancel(self):
        self.cancelled = True


class FakeClock:
    """A controllable clock + scheduler (``call_later``) for deterministic tests."""

    def __init__(self, start=1_000_000.0):
        self.t = start
        self._q = []
        self._n = itertools.count()

    def __call__(self):
        return self.t

    def call_later(self, delay, fn):
        h = Handle()
        heapq.heappush(self._q, (self.t + delay, next(self._n), fn, h))
        return h

    def advance(self, dt):
        target = self.t + dt
        while self._q and self._q[0][0] <= target:
            when, _, fn, h = heapq.heappop(self._q)
            self.t = max(self.t, when)
            if not h.cancelled:
                fn()
        self.t = target

    def pending(self):
        return sum(1 for *_, h in self._q if not h.cancelled)
