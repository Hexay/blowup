"""Parent side: run workers, kill hung calls, and merge what they found."""
import multiprocessing as mp
import os
import sys
import time
from collections import Counter, deque
from dataclasses import dataclass, field

from . import inputs, worker

CALL_LIMIT_S = 6
START_LIMIT_S = 60


@dataclass
class Hit:
    target: str
    repro: str
    unit: str
    suffix: str
    points: list
    culprit: tuple | None
    hung: bool = False


@dataclass
class Report:
    package: str
    targets: list = field(default_factory=list)
    hits: list = field(default_factory=list)
    statuses: Counter = field(default_factory=Counter)
    finished: bool = True

    def groups(self):
        """Hits by culprit line, slowest first. A hang has no profile, so it only counts if its target has no profiled hit."""
        groups, profiled = {}, {hit.target for hit in self.hits if hit.culprit}
        for hit in self.hits:
            if hit.hung and hit.target in profiled:
                continue
            groups.setdefault(hit.culprit[:3] if hit.culprit else hit.target, []).append(hit)
        return sorted(groups.values(), key=lambda hits: min(seconds_per_square(h) for h in hits))


def seconds_per_square(hit):
    """Lower is worse: input size needed for one second, assuming quadratic growth."""
    n, seconds, _ = hit.points[-1]
    return n / max(seconds, 1e-9) ** 0.5


def shorten(path):
    for marker in ("site-packages", f"python{sys.version_info.major}.{sys.version_info.minor}", "Lib"):
        head, found, tail = path.rpartition(os.sep + marker + os.sep)
        if found:
            return tail
    return path


class Lane:
    """One worker process that takes targets from the shared `pending` queue, restarted after a hang."""

    def __init__(self, package, target_seconds, report, pending):
        self.package, self.target_seconds, self.report, self.pending = package, target_seconds, report, pending
        self.finished = False
        self.launch()

    def launch(self, confirm=None):
        self.confirming, self.index = False, None
        self.conn, child = mp.get_context("spawn").Pipe()
        self.process = mp.get_context("spawn").Process(
            target=worker.main, args=(child, self.package, self.target_seconds, confirm), daemon=True)
        self.process.start()
        child.close()
        self.call, self.points, self.since, self.limit = None, [], time.monotonic(), START_LIMIT_S

    def add_hit(self, unit, suffix, points, culprit, hung=False):
        target = self.report.targets[self.index]
        repro = target.source(inputs.expression(unit, suffix, points[-1][0]))
        self.report.hits.append(Hit(target.name, repro, unit, suffix, points, culprit, hung))

    def handle(self, message):
        kind, *rest = message
        self.since, self.limit = time.monotonic(), CALL_LIMIT_S * 3
        if kind == "found":
            if not self.report.targets:
                self.report.targets = rest[0]
                self.pending.extend(range(len(rest[0])))
        elif kind == "confirm":
            self.confirming, self.index = True, rest[0]
        elif kind == "ready":
            self.confirming, self.call, self.points = False, None, []
            if self.pending:
                self.index = self.pending.popleft()
                self.conn.send(self.index)
            else:
                self.finished = True
        elif kind == "call":
            if self.call is None or self.call[:2] != tuple(rest[:2]):
                self.points = []
            self.call, self.limit = tuple(rest), CALL_LIMIT_S
        elif kind == "points":
            self.points = rest[2]
        elif kind == "hit":
            self.add_hit(*rest)
        elif kind == "done":
            self.report.statuses[rest[1].split(":")[0]] += 1

    def step_once(self):
        try:
            while not self.finished and self.conn.poll():
                self.handle(self.conn.recv())
        except (EOFError, OSError):
            self.abandon("crashed")
            return
        if not self.finished and time.monotonic() - self.since > self.limit:
            self.abandon("hung")

    def abandon(self, reason):
        """Carry on in a new process, which first confirms a hang from a tiny input."""
        self.process.kill()
        self.process.join()
        if self.index is None:  # it never got as far as a target, and would not the next time either
            self.finished = True
            return
        confirm = None
        if not self.confirming:
            self.report.statuses[reason] += 1
        if reason == "hung" and self.call and not self.call[0].isdecimal():
            unit, suffix, n = self.call
            steep = worker.is_steep(self.points)
            if steep:
                self.add_hit(unit, suffix, [*self.points, (n, CALL_LIMIT_S, "timeout")], None, hung=True)
            if not self.confirming and (steep or len(self.points) < 3):
                confirm = (self.index, unit, suffix)
        if confirm or self.pending:
            self.launch(confirm)
        else:
            self.finished = True


def scan(package, jobs, target_seconds, total_seconds, progress=lambda report: None):
    report, pending = Report(package), deque()
    lanes = [Lane(package, target_seconds, report, pending) for _ in range(jobs)]
    deadline = time.monotonic() + total_seconds
    while not all(lane.finished for lane in lanes):
        for lane in lanes:
            if not lane.finished:
                lane.step_once()
        progress(report)
        if time.monotonic() > deadline:
            report.finished = False
            break
        time.sleep(0.01)
    if pending:
        report.finished = False
    for lane in lanes:
        lane.process.kill()
        lane.process.join()
    return report
