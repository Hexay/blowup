"""Merge scan results, one block per culprit line, worst first. usage: summarize.py RESULTS_DIR"""
import glob
import json
import os
import sys


def cost(hit):
    """Input size that takes one second, assuming quadratic growth. Lower is worse."""
    n, seconds, _ = hit["points"][-1]
    return n / max(seconds, 1e-9) ** 0.5


def main(folder):
    groups, scanned, empty = {}, 0, []
    for path in glob.glob(os.path.join(folder, "*.json")):
        data = json.load(open(path, encoding="utf-8"))
        scanned += 1
        if not data["targets"]:
            empty.append(data["package"])
        for hit in data["hits"]:
            where = tuple(hit["culprit"][:2]) if hit["culprit"] else hit["target"]
            groups.setdefault(where, {}).setdefault(data["package"], []).append(hit)
    failed = [os.path.basename(p)[:-4] for p in glob.glob(os.path.join(folder, "*.txt")) if not os.path.exists(p[:-4] + ".json")]
    ranked = sorted(groups.items(), key=lambda item: min(cost(h) for hits in item[1].values() for h in hits))
    print(f"{scanned} packages scanned, {len(ranked)} culprit lines; no parameters: {', '.join(empty) or '-'}; no result: {', '.join(failed) or '-'}\n")
    for where, packages in ranked:
        hits = [h for found in packages.values() for h in found]
        best = min(hits, key=cost)
        n, seconds, _ = best["points"][-1]
        place = f"{where[0].rpartition('site-packages/')[2]}:{where[1]}" if isinstance(where, tuple) else "hung"
        targets = sorted({h["target"] for h in hits}, key=lambda t: (t.count("."), t))
        print(f"[{'/'.join(sorted(packages))}] {place}  n={n} {seconds:.2f}s\n    {best['repro'][:200]}\n    via {', '.join(targets[:4])}")


if __name__ == "__main__":
    main(sys.argv[1])
