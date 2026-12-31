import subprocess
import sys

from blowup import discover, inputs
from blowup.worker import is_blowup


def curve(*costs):
    return [(2048 * 2 ** i, seconds, None) for i, seconds in enumerate(costs)]


def test_linear_curve_with_a_late_spike_is_not_a_blowup():
    assert not is_blowup(curve(0.0010, 0.0019, 0.0041, 0.0092, 0.022, 0.038, 0.124, 0.51))
    assert is_blowup(curve(0.005, 0.02, 0.08, 0.32))


def test_guard_blocks_only_while_active(tmp_path):
    code = ("import sys, os; from blowup.guard import Guard, Blocked\n"
            "guard = Guard(); path = sys.argv[1]\n"
            "open(path, 'w').close()\n"
            "for act in (lambda: open(path, 'a'), lambda: os.remove(path), lambda: os.system('exit 0')):\n"
            "    with guard:\n"
            "        try: act(); sys.exit('not blocked')\n"
            "        except Blocked: pass\n"
            "    with guard: open(path).close()\n")
    result = subprocess.run([sys.executable, "-c", code, str(tmp_path / "f")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "f").exists()


def test_literal_runs_reads_escapes():
    assert "\x1b]" in inputs.literal_runs(r"\x1b\](.*?)\x1b\\")


def test_literal_runs_rejoins_factored_prefixes():
    assert {"\x1b]", "\x1b["} <= set(inputs.literal_runs(r"(?:\x1b\](.*?)x)|(?:\x1b\[[0-9]*m)"))


def test_private_and_non_package_names_are_skipped():
    names = {t.path for t in discover.targets("sample_pkg")}
    assert "_bad_private" not in names and "re" not in names
    assert "BadParser.feed" in names


def test_constructor_arguments_are_filled_and_shown_in_the_repro():
    targets = {t.path: t for t in discover.targets("sample_pkg")}
    assert "OkNeedsObject.render" not in targets
    target = targets["BadConfigured.render"]
    assert target.source("'a'") == "from sample_pkg import BadConfigured; BadConfigured(width=80, label='a', mode='a').render(text='a')"
    exec(target.source("'a'"), {})
