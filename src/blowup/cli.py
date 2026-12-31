"""blowup PACKAGE: print every public function whose time grows quadratically, with a repro for each."""
import argparse
import importlib.util
import json
import os
import sys
from dataclasses import asdict

from . import baseline
from .scan import scan, seconds_per_square, shorten
from .worker import slopes

CLEAN, FOUND, FAILED = 0, 1, 2


def describe(hits):
    best = min(hits, key=seconds_per_square)
    _, seconds, _ = best.points[-1]
    if best.hung:
        headline = f"over {seconds:.0f} s"
    else:
        headline = f"{seconds:.2f} s, n^{slopes(best.points)[-1]:.1f}"
    lines = [f"{best.target}", f"    {headline}"]
    if best.culprit:
        file, line, name, inner = best.culprit
        lines.append(f"    in {name} at {shorten(file)}:{line}" + (f", inside {inner}" if inner else ""))
    others = sorted({h.target for h in hits} - {best.target})
    if others:
        lines.append(f"    also reached by {', '.join(others[:3])}" + (f" and {len(others) - 3} more" if len(others) > 3 else ""))
    lines.append(f"    repro: {best.repro}")
    return "\n".join(lines)


def parse(argv):
    parser = argparse.ArgumentParser(prog="blowup", description=__doc__)
    parser.add_argument("package", help="import name of an installed package")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument("--per-function", type=float, default=8, metavar="SECONDS")
    parser.add_argument("--budget", type=float, default=300, metavar="SECONDS")
    parser.add_argument("--json", metavar="FILE")
    parser.add_argument("--baseline", metavar="FILE", help="known blowups: report and fail only on new ones")
    parser.add_argument("--update-baseline", action="store_true", help="write what this scan finds to the --baseline file")
    options = parser.parse_args(argv)
    if options.update_baseline and not options.baseline:
        parser.error("--update-baseline needs --baseline FILE")
    if importlib.util.find_spec(options.package) is None:
        parser.error(f"{options.package} is not installed in this environment")
    options.known = []
    if options.baseline and not (options.update_baseline and not os.path.exists(options.baseline)):
        try:
            options.known = baseline.load(options.baseline, options.package)
        except baseline.BaselineError as exc:
            parser.error(str(exc))
    return options


def show_progress(report):
    if sys.stderr.isatty():
        print(f"\r{sum(report.statuses.values())}/{len(report.targets)} functions, {len(report.groups())} found ", end="", file=sys.stderr)


def write_json(path, report):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"package": report.package, "statuses": report.statuses, "targets": [t.name for t in report.targets],
                   "hits": [asdict(h) for h in report.hits]}, handle)


def update_baseline(options, report):
    """An unfinished scan did not look everywhere, so it only adds entries."""
    kept = [] if report.finished else baseline.gone(report, options.known)
    baseline.save(options.baseline, options.package, kept + baseline.current(report))
    print(f"\nwrote {options.baseline}" + ("" if report.finished else "; old entries kept because the scan did not finish"))


def main(argv=None):
    options = parse(argv)
    report = scan(options.package, options.jobs, options.per_function, options.budget, show_progress)
    groups = report.groups()
    new = baseline.new_groups(report, options.known)
    print(f"{options.package}: {len(groups)} blowups in {len(report.targets)} public parameters "
          f"({', '.join(f'{k} {v}' for k, v in report.statuses.most_common())})" + ("" if report.finished else " - stopped at the time budget"))
    if options.json:
        write_json(options.json, report)
    if not report.targets:
        print(f"nothing was scanned: {options.package} failed to import or has no public function to call", file=sys.stderr)
        return FAILED
    if options.baseline and not options.update_baseline:
        print(f"{len(new)} new, {len(groups) - len(new)} in the baseline")
    for hits in groups if options.update_baseline else new:
        print("\n" + describe(hits))
    if options.update_baseline:
        update_baseline(options, report)
        return CLEAN
    fixed = baseline.gone(report, options.known) if report.finished else []
    if fixed:
        print("\nin the baseline but not found; if fixed, run --update-baseline:")
        print("\n".join(f"    {entry.target}" for entry in fixed))
    return FOUND if new else CLEAN


if __name__ == "__main__":
    sys.exit(main())
