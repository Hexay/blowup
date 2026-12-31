"""Known blowups, stored in a file so that CI fails only on new ones.

A blowup is recognised by the function where the time goes, not its line, so unrelated edits do not make it look new.
Timings are left out because they differ between machines.
"""
import json
from dataclasses import dataclass

from .scan import shorten
from .worker import slopes


class BaselineError(Exception):
    pass


@dataclass(frozen=True)
class Known:
    target: str
    culprit: str | None
    growth: float | None

    def matches(self, other):
        """A hang has no culprit, so it can only be compared by target."""
        if self.culprit and other.culprit:
            return self.culprit == other.culprit
        return self.target == other.target


def portable(package, file):
    """A path that is the same on every machine, also for a package installed from a checkout."""
    path = file.replace("\\", "/")
    root = package.split(".")[0]
    _, found, tail = path.rpartition(f"/{root}/")
    if found:
        return f"{root}/{tail}"
    return shorten(file).replace("\\", "/") if path.rpartition("/")[2] != f"{root}.py" else f"{root}.py"


def known(package, hit):
    if hit.hung or not hit.culprit:
        return Known(hit.target, None, None)
    file, _, name, _ = hit.culprit
    return Known(hit.target, f"{name} in {portable(package, file)}", round(slopes(hit.points)[-1], 1))


def load(path, package):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        entries = [Known(e["target"], e["culprit"], e["growth"]) for e in data["blowups"]]
        owner = data["package"]
    except FileNotFoundError:
        raise BaselineError(f"{path} does not exist; create it with --update-baseline") from None
    except (ValueError, KeyError, TypeError) as exc:
        raise BaselineError(f"{path} is not a blowup baseline: {exc!r}") from None
    if owner != package:
        raise BaselineError(f"{path} is a baseline for {owner}, not {package}")
    return entries


def save(path, package, entries):
    unique = {(e.target, e.culprit or ""): e for e in entries}
    blowups = [vars(unique[key]) for key in sorted(unique)]
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"package": package, "blowups": blowups}, handle, indent=2)
        handle.write("\n")


def current(report):
    return [known(report.package, hit) for hits in report.groups() for hit in hits]


def new_groups(report, entries):
    return [hits for hits in report.groups()
            if not any(entry.matches(known(report.package, hit)) for hit in hits for entry in entries)]


def gone(report, entries):
    """Baseline entries this scan did not find. Only meaningful for a finished scan."""
    found = current(report)
    return [entry for entry in entries if not any(entry.matches(other) for other in found)]
