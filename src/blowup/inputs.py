"""Inputs that can be grown: repeated text (a universal alphabet plus the package's own literals), bytes and containers."""
import ast
import functools
import inspect
import re
import string
import sys

UNIVERSAL = ["a", " ", "\n", "\t", "\r", "\x1b", "\u00e9", "\u4e2d", *string.punctuation, "a ", "a\n", "1.", "a,", "\n\n", "\\\\", "<a>", "a=b;", "1a"]
# Last, because text that means a huge number can hang a function that is not slow in the length of its input.
DIGITS = ["1", "0"]
MAX_HARVESTED = 40
MAX_FROM_PACKAGE = 30
SUFFIXES = ("", "!")
_LITERAL, _BRANCH, _SUBPATTERN = re._constants.LITERAL, re._constants.BRANCH, re._constants.SUBPATTERN


class Generated(str):
    """A Python expression for input that is not repeated text. Its last N stands for the size."""


CONTAINERS = [Generated(e) for e in (
    "[str(i) for i in range(N)]", "['a'] * N", "[(str(i), 'a') for i in range(N)]", "{str(i): 'a' for i in range(N)}", "list(range(N))", "[['a']] * N")]
BYTES = [Generated(f"{unit!r} * N") for unit in (b"a", b" ", b"\n", b"\r\n", b"\x00", b"\xff", b"\x80", b"@", b"0", b":", b",", b"-", b"=", b"&", b"%", b"<", b"a: b\r\n")]


def literal_runs(pattern, flags=0):
    """Consecutive literal characters inside a regex, such as ESC ] in an OSC pattern."""
    try:
        tree = re._parser.parse(pattern, flags)
    except Exception:
        return []
    runs = []

    def walk(node, run=""):
        for item in node:
            operator = item[0] if isinstance(item, tuple) and item else None
            if operator is _LITERAL:
                run += chr(item[1])
                continue
            # The parser moves a prefix shared by all branches in front of them, so carry it into each one.
            if operator is _BRANCH:
                for branch in item[1][1]:
                    walk(branch, run)
                run = ""
                continue
            if operator is _SUBPATTERN:
                walk(item[1][-1], run)
                run = ""
                continue
            runs.append(run)
            run = ""
            if isinstance(item, (tuple, list, re._parser.SubPattern)):
                walk(item)
        runs.append(run)
    walk(tree)
    return [r for r in runs if r]


def module_patterns(module):
    holders = [vars(module)] + [vars(v) for v in vars(module).values() if isinstance(v, type) and v.__module__ == module.__name__]
    for holder in holders:
        for value in list(holder.values()):
            for item in value if isinstance(value, (list, tuple)) else [value]:
                if isinstance(item, re.Pattern) and isinstance(item.pattern, str):
                    yield item.pattern, item.flags & ~re.UNICODE


def harvest(module):
    """Short non-word literals from a module, most frequent first."""
    counts = {}

    def add(text, weight=1):
        if 1 <= len(text) <= 12 and not text.isalnum() and text not in UNIVERSAL:
            counts[text] = counts.get(text, 0) + weight
    for pattern, flags in module_patterns(module):
        for run in literal_runs(pattern, flags):
            add(run, 3)
    try:
        tree = ast.parse(inspect.getsource(module))
    except (OSError, TypeError, SyntaxError):
        return sorted(counts, key=lambda t: -counts[t])[:MAX_HARVESTED]
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 400:
            add(node.value)
            if any(c in node.value for c in "\\[(*+"):
                for run in literal_runs(node.value):
                    add(run)
    return sorted(counts, key=lambda t: -counts[t])[:MAX_HARVESTED]


@functools.cache
def package_literals(package):
    """Regex literals from anywhere in the package: a function's patterns often live in another module."""
    counts = {}
    for name, module in list(sys.modules.items()):
        if module and name.split(".")[0] == package:
            for pattern, flags in module_patterns(module):
                for run in literal_runs(pattern, flags):
                    if 2 <= len(run) <= 12 and not run.isalnum():
                        counts[run] = counts.get(run, 0) + 1
    return sorted(counts, key=lambda t: (-counts[t], len(t)))[:MAX_FROM_PACKAGE]


def units(function):
    name = getattr(function, "__module__", None) or ""
    module = sys.modules.get(name)
    own = harvest(module) if module else []
    return list(dict.fromkeys(UNIVERSAL + own + package_literals(name.split(".")[0]) + DIGITS))


def expression(unit, suffix, n):
    """Python source that evaluates to the input."""
    if isinstance(unit, Generated):
        return str(n).join(unit.rsplit("N", 1))
    return f"{unit!r} * {max(1, n // len(unit))}" + (f" + {suffix!r}" if suffix else "")


def build(unit, suffix, n):
    if isinstance(unit, Generated):
        return eval(expression(unit, suffix, n))
    return unit * max(1, n // len(unit)) + suffix


def smallest_step(unit):
    return 1 if isinstance(unit, Generated) else len(unit)
