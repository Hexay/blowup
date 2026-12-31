"""Child process that calls targets and streams measurements. The parent kills it when a call hangs.

Messages to the parent: ("found", targets), ("confirm", index), ("ready",), ("probe",), ("call", unit, suffix, n), ("points", unit, suffix, points),
("hit", ...), ("done", index, status). It answers "ready" with the index of the next target.
"""
import cProfile
import gc
import importlib
import inspect
import itertools
import math
import os
import pstats
import sys
import time
import types

from . import discover, inputs
from .guard import Guard

SCREEN = (2_048, 8_192)
CONFIRM_START_N, CONFIRM_STEP = 12, 1.25
SCREEN_MIN_S, SCREEN_RATIO, SCREEN_SLOW_S, SCREEN_FAILED_S = 0.001, 4 ** 1.4, 0.25, 0.02
CONFIRM_MAX_N, CONFIRM_STOP_S, CONFIRM_MIN_S = 1_048_576, 0.4, 0.04
HIT_SLOPE, HIT_MEAN_SLOPE, EXPONENTIAL_SLOPE = 1.7, 1.6, 5
MAX_HITS_PER_TARGET = 6
WRONG_TYPE = (TypeError, AttributeError)
# CPU time, because wall time looks superlinear when the machine gets busy mid-climb. On Windows it only ticks every 16 ms.
clock = time.perf_counter if sys.platform == "win32" else time.process_time


def run(call, argument, n):
    """Call and exhaust a returned generator, which would otherwise do no work. The cap stops infinite ones."""
    result = call(argument)
    if isinstance(result, types.GeneratorType):
        for _ in itertools.islice(result, 10 * n + 1000):
            pass


class Worker:
    def __init__(self, conn, target_seconds):
        self.conn, self.target_seconds = conn, target_seconds
        self.guard = Guard()

    def timed(self, call, unit, suffix, n, repeats=1):
        best, error = math.inf, None
        for _ in range(repeats):
            self.conn.send(("call", unit, suffix, n))  # restarts the parent's hang timer
            argument = inputs.build(unit, suffix, n)  # rebuilt because the call may consume it
            with self.guard:
                start = clock()
                try:
                    run(call, argument, n)
                    error = None
                except (Exception, SystemExit) as exc:
                    error = type(exc).__name__
                best = min(best, clock() - start)
            if best > CONFIRM_STOP_S:
                break
        return max(best, 1e-7), error

    def outcome(self, call, argument):
        """ok, wrong type, or error (right type but not a valid value)."""
        with self.guard:
            try:
                run(call, argument, 1)
                return "ok"
            except WRONG_TYPE:
                return "wrong type"
            except (Exception, SystemExit):
                return "error"

    def constructs(self, target):
        """Whether the made-up constructor arguments give an object to call the method on."""
        if not target.init:
            return True
        self.conn.send(("probe",))
        return self.outcome(lambda init: discover.owner_of(target)(**init), target.init) == "ok"

    def usable_units(self, call, function):
        """Containers must work outright: many functions raise their own errors for a list they cannot use."""
        self.conn.send(("probe",))
        units = [unit for unit in inputs.CONTAINERS if self.outcome(call, inputs.build(unit, "", 3)) == "ok"]
        if any(self.outcome(call, probe) != "wrong type" for probe in ("a", "1", "a b", "")):
            return units + inputs.units(function)
        if self.outcome(call, b"a") != "wrong type":
            return units + inputs.BYTES
        return units

    def climb(self, call, unit, suffix, start, step=2):
        """Grow the input until it is clearly slow. Return the points, or [] when growth is not superlinear."""
        points, n = [], start
        while n <= CONFIRM_MAX_N:
            seconds, error = self.timed(call, unit, suffix, n, repeats=3)
            points.append((n, seconds, error))
            self.conn.send(("points", unit, suffix, points))
            if seconds > CONFIRM_STOP_S or error in ("RecursionError", "MemoryError"):
                break
            exponential = len(points) > 1 and seconds > 1e-4 and slopes(points)[-1] > EXPONENTIAL_SLOPE
            n = max(n if exponential else int(n * step), n + inputs.smallest_step(unit))
        return points if is_blowup(points) else []

    def confirm(self, target, unit, suffix):
        """Re-run an input that hung, from a tiny size, to see whether it grows or was simply expensive."""
        call = discover.bind(target)
        points = self.climb(call, unit, suffix, CONFIRM_START_N, CONFIRM_STEP)
        if points:
            self.conn.send(("hit", unit, suffix, points, self.culprit(call, unit, suffix, points[-2][0])))

    def culprit(self, call, unit, suffix, n):
        """File, line and name of the function with the most own time, and the C function it was in, if any."""
        profile, argument = cProfile.Profile(), inputs.build(unit, suffix, n)
        with self.guard:
            try:
                profile.runcall(run, call, argument, n)
            except (Exception, SystemExit):
                pass
        rows = pstats.Stats(profile).stats
        (file, line, name), row = max(rows.items(), key=lambda kv: kv[1][2])
        inner = None
        while (file == "~" or os.sep + "re" + os.sep in file) and row[4]:
            inner = inner or name
            file, line, name = max(row[4].items(), key=lambda kv: kv[1][3])[0]
            row = rows[(file, line, name)]
        return file, line, name, inner

    def scan(self, target):
        call = discover.bind(target)
        owner = importlib.import_module(target.module)
        function = inspect.unwrap(getattr(getattr(owner, target.path.split(".")[0]), target.path.split(".")[-1], None)
                                  if "." in target.path else getattr(owner, target.path))
        if not self.constructs(target):
            return "cannot construct"
        units = self.usable_units(call, function)
        if not units:
            return "no input fits"
        deadline, hits = time.monotonic() + self.target_seconds, 0
        for unit in units:
            for suffix in ("",) if isinstance(unit, inputs.Generated) else inputs.SUFFIXES:
                if time.monotonic() > deadline:
                    return "out of time"
                small, _ = self.timed(call, unit, suffix, SCREEN[0])
                large, _ = self.timed(call, unit, suffix, SCREEN[1])
                if small > SCREEN_SLOW_S or small > max(SCREEN_FAILED_S, 2 * large):
                    # Not comparable: the larger size may fail early, for example by hitting the recursion limit.
                    points = self.climb(call, unit, suffix, CONFIRM_START_N, CONFIRM_STEP)
                elif large < SCREEN_MIN_S or large / small < SCREEN_RATIO:
                    continue
                else:
                    points = self.climb(call, unit, suffix, SCREEN[0])
                if points:
                    hits += 1
                    self.conn.send(("hit", unit, suffix, points, self.culprit(call, unit, suffix, points[-2][0])))
                    break
            if hits >= MAX_HITS_PER_TARGET:
                break
        return "scanned"


def is_blowup(points):
    if len(points) < 3 or points[-1][1] < CONFIRM_MIN_S:
        return False
    recent = slopes(points)[-3:]
    return min(recent[-2:]) >= HIT_SLOPE and sum(recent) / len(recent) >= HIT_MEAN_SLOPE


def slopes(points):
    """Growth exponent between neighbouring points: 1 is linear, 2 is quadratic."""
    return [math.log(t2 / t1) / math.log(n2 / n1) for (n1, t1, _), (n2, t2, _) in zip(points, points[1:])]


def is_steep(points):
    """Whether a climb that was cut short had already been growing superlinearly."""
    timed = [p for p in points if p[1] > 1e-4]
    return len(timed) >= 2 and min(slopes(timed)[-2:]) >= HIT_SLOPE


def silence():
    sys.stdin = open(os.devnull)
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")


def main(conn, package, target_seconds, confirm=None):
    silence()
    sys.dont_write_bytecode = True
    found = discover.targets(package)
    conn.send(("found", found))
    worker = Worker(conn, target_seconds)
    gc.disable()
    if confirm:
        index, unit, suffix = confirm
        conn.send(("confirm", index))
        worker.confirm(found[index], unit, suffix)
    while True:
        conn.send(("ready",))
        index = conn.recv()
        try:
            status = worker.scan(found[index])
        except Exception as exc:
            status = f"error: {type(exc).__name__}: {exc}"
        gc.collect()
        conn.send(("done", index, status))
