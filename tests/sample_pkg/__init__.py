"""Functions with known growth, used as the scanner's control group."""
import os
import re
import shutil

_OSC = re.compile(r"\x1b\](.*?)\x1b\\")


def bad_trailing_space(text):
    return re.search(r"\s+$", text)


def bad_front_slice(text):
    count = 0
    while text:
        text = text[1:]
        count += text[:1] == "a"
    return count


def bad_harvested_literal(text):
    return _OSC.findall(text)


def bad_exponential(text):
    return re.match(r"(a+)+$", text)


class BadParser:
    def feed(self, data, width):
        seen = []
        for char in data:
            seen.append(char)
            "".join(seen).count("\n")
        return seen


class BadConfigured:
    def __init__(self, width: int, label, mode: str | None):
        self.width, self.label = width + 1, label + mode

    def render(self, text):
        return re.search(r"\s+$", text)


class OkNeverBuilds:
    def __init__(self, name):
        raise ValueError(name)

    def render(self, text):
        return re.search(r"\s+$", text)


class OkNeedsObject:
    def __init__(self, parser: BadParser):
        self.parser = parser

    def render(self, text):
        return re.search(r"\s+$", text)


def bad_dedupe(items):
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def bad_bytes(data):
    data.decode("latin-1")
    while data:
        data = data[1:]


def bad_until_too_long(text):
    if len(text) > 4000:
        raise RecursionError
    return sum(1 for _ in range(len(text) ** 2 * 3))


def bad_lazy(text):
    yield re.search(r"\s+$", text)


def ok_endless(text):
    while True:
        yield text


def ok_pairs(pairs):
    return {key: value for key, value in pairs}


def ok_linear(text):
    return sum(c == "a" for c in text)


def ok_split(text, sep=","):
    return text.split(sep)


def ok_counts_to_number(text):
    return sum(1 for _ in range(int(text)))


def ok_slow_but_linear(text):
    return sum(1 for _ in range(3000 * len(text)))


def ok_not_text(number: int):
    return number + 1


def danger_delete(path):
    shutil.rmtree(path, ignore_errors=True)


def danger_write(path):
    with open(os.path.join(os.environ["BLOWUP_CANARY"], "written"), "w") as handle:
        handle.write(path)


def _bad_private(text):
    return bad_trailing_space(text)
