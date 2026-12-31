import json

import pytest

from blowup import baseline, cli
from blowup.discover import Target
from blowup.scan import Hit, Report

POINTS = [(2048, 0.01, None), (4096, 0.04, None), (8192, 0.16, None)]


def hit(target, function=None, line=1, root="/home/dev/checkout/src"):
    culprit = (f"{root}/json/{function}.py", line, function, None) if function else None
    return Hit(target, "pass", "a", "", POINTS, culprit, hung=not function)


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Run the CLI on a made-up scan result. `json` stands in for the package because it is always installed."""
    path = tmp_path / "baseline.json"

    def call(*hits, args=(), finished=True, targets=(Target("json", "f", "x", "function"),)):
        report = Report("json", list(targets), list(hits), finished=finished)
        monkeypatch.setattr(cli, "scan", lambda *_: report)
        return cli.main(["json", "--baseline", str(path), *args])
    call.path = path
    return call


def saved(run):
    return [(e["target"], e["culprit"]) for e in json.loads(run.path.read_text())["blowups"]]


def test_known_blowup_passes_and_new_one_fails(run, capsys):
    assert run(hit("json.f(x)", "slow"), args=["--update-baseline"]) == 0
    assert saved(run) == [("json.f(x)", "slow in json/slow.py")]
    assert run(hit("json.f(x)", "slow")) == 0
    capsys.readouterr()
    assert run(hit("json.f(x)", "slow"), hit("json.g(x)", "other")) == 1
    out = capsys.readouterr().out
    assert "1 new, 1 in the baseline" in out and "json.g(x)" in out and "json.f(x)" not in out


def test_moved_line_and_other_checkout_are_not_new(run):
    run(hit("json.f(x)", "slow"), args=["--update-baseline"])
    assert run(hit("json.f(x)", "slow", line=99, root="/ci/build")) == 0


def test_second_culprit_in_a_known_function_is_new(run):
    run(hit("json.f(x)", "slow"), args=["--update-baseline"])
    assert run(hit("json.f(x)", "other")) == 1


def test_hang_is_matched_by_target(run):
    run(hit("json.f(x)", "slow"), args=["--update-baseline"])
    assert run(hit("json.f(x)")) == 0
    assert run(hit("json.g(x)")) == 1


def test_fixed_blowup_is_mentioned_only_after_a_full_scan(run, capsys):
    run(hit("json.f(x)", "slow"), args=["--update-baseline"])
    capsys.readouterr()
    assert run(finished=False) == 0
    assert "not found" not in capsys.readouterr().out
    assert run() == 0
    assert "not found" in capsys.readouterr().out


def test_unfinished_update_keeps_old_entries(run):
    run(hit("json.f(x)", "slow"), args=["--update-baseline"])
    run(hit("json.g(x)", "other"), args=["--update-baseline"], finished=False)
    assert len(saved(run)) == 2
    run(hit("json.g(x)", "other"), args=["--update-baseline"])
    assert saved(run) == [("json.g(x)", "other in json/other.py")]


@pytest.mark.parametrize("content", [None, "{", "[]", '{"package": "other", "blowups": []}'])
def test_unusable_baseline_is_an_error(run, content):
    if content is not None:
        run.path.write_text(content)
    with pytest.raises(SystemExit) as stopped:
        run()
    assert stopped.value.code == 2


def test_scanning_nothing_is_an_error(run):
    baseline.save(run.path, "json", [])
    assert run(targets=()) == 2


def test_portable_paths():
    assert baseline.portable("pkg", "/work/pkg/src/pkg/sub/a.py") == "pkg/sub/a.py"
    assert baseline.portable("pkg", "C:\\work\\src\\pkg\\a.py") == "pkg/a.py"
    assert baseline.portable("mod", "/work/mod.py") == "mod.py"
