"""Keeps the eval suite current: every RFP acceptance criterion has an eval, and every gold fixture case
has hand-worked expected values (docs/evals.md, section 5)."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))

import gold  # noqa: E402

EVALS = (ROOT / "docs" / "evals.md").read_text(encoding="utf-8")
RFP = (ROOT / "docs" / "rfp.md").read_text(encoding="utf-8")


def test_every_acceptance_criterion_has_an_eval():
    criteria = re.findall(r"^(\d+)\. ", RFP.split("## Acceptance criteria", 1)[1].split("##", 1)[0], re.MULTILINE)
    covered = set()
    for row in re.findall(r"^\| \*\*E\d .*$", EVALS, re.MULTILINE):
        cell = row.split("|")[3]
        for a, b in re.findall(r"(\d+)(?:[–-](\d+))?", cell):
            covered.update(range(int(a), int(b or a) + 1))
    assert {int(c) for c in criteria} <= covered


def test_every_eval_has_a_runner():
    tests = {p.name for p in (ROOT / "tests").glob("test_e*_*.py")}
    for n in (1, 4, 5, 6):
        assert any(name.startswith(f"test_e{n}_") for name in tests), f"E{n}"
    assert {"E2", "E3", "E4"} <= set(re.findall(r"E\d", (ROOT / "evals" / "gold.py").read_text()))


def test_every_gold_fixture_case_has_expected_values():
    fixture = gold.load(gold.FIXTURE)
    expected = gold.load(gold.EXPECTED)
    assert {v["video_id"] for v in fixture["videos"]} == set(expected["gold_video_launch"])
    assert len(fixture["lastfm"]) == len(expected["gold_artist_daily"])


def test_fixture_skips_missing_days_and_days_before_release():
    files = gold.silver_files(gold.load(gold.FIXTURE))
    days = {k.split("=")[1].split("/")[0] for k, rows in files.items()
            for r in rows if r.get("video_id") == "fixture0003"}
    assert "2025-01-19" not in days and "2025-01-20" not in days
    assert min(days) == "2025-01-12"
    assert json.dumps(files)  # serialisable as JSONL
