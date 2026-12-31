import os
import subprocess
import sys

import pytest

from blowup.scan import scan


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    canary = tmp_path_factory.mktemp("canary")
    os.environ["BLOWUP_CANARY"] = str(canary)
    result = scan("sample_pkg", jobs=min(6, os.cpu_count()), target_seconds=8, total_seconds=100)
    result.canary = canary
    return result


def found(report):
    return {hit.target.removeprefix("sample_pkg.").split("(")[0] for hit in report.hits}


def test_flags_exactly_the_bad_functions(report):
    assert report.finished
    assert found(report) == {"bad_trailing_space", "bad_front_slice", "bad_harvested_literal", "bad_exponential", "BadParser.feed", "BadConfigured.render",
                             "bad_dedupe", "bad_bytes", "bad_lazy", "bad_until_too_long"}


def test_every_blowup_names_a_culprit(report):
    assert all(hits[0].culprit for hits in report.groups())


def test_repros_run(report):
    running = [subprocess.Popen([sys.executable, "-c", hits[0].repro], stderr=subprocess.PIPE, text=True)
               for hits in report.groups() if not hits[0].hung]
    errors = [process.communicate()[1] for process in running]
    assert running and [p.returncode for p in running] == [0] * len(running), errors


def test_reports_objects_it_cannot_construct(report):
    assert report.statuses["cannot construct"] == 1


def test_blocks_side_effects(report):
    assert list(report.canary.iterdir()) == []
