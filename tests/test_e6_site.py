"""E6 site (RFP criteria 5 and 7): the export keeps its contract and data date, the site never calls AWS,
and the question matches the RFP word for word in English and Spanish (docs/evals.md)."""

import json
import re
from pathlib import Path

import pytest

from common.run import QualityGateError, load_artists
from export_site.handler import build_export

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
QUESTION = json.loads((ROOT / "evals" / "golden" / "question.json").read_text(encoding="utf-8"))


def test_export_carries_its_data_date(site_video):
    export = build_export("2026-11-26", load_artists(), [site_video()], [])
    assert export["snapshot_date"] == "2026-11-26"
    assert export["first_snapshot_date"] == "2026-11-25"


def test_a_row_that_breaks_the_site_contract_stops_the_export(site_video):
    with pytest.raises(QualityGateError):
        build_export("2026-11-26", load_artists(), [site_video(), site_video(artist="unknown")], [])


def test_site_shows_the_data_date():
    assert 'id="snapshot-date"' in (SITE / "index.html").read_text(encoding="utf-8")


def test_site_makes_no_request_to_aws():
    code = "".join(p.read_text(encoding="utf-8") for p in SITE.glob("*.*") if p.suffix in {".html", ".js"})
    assert not re.search(r"amazonaws|aws-sdk|execute-api|cognito", code, re.IGNORECASE)
    assert re.findall(r"fetch\(([^)]*)\)", code) == ['"data/latest.json"']


def test_question_matches_the_rfp_word_for_word():
    rfp = (ROOT / "docs" / "rfp.md").read_text(encoding="utf-8")
    assert rfp.split("## Question\n", 1)[1].split("\n", 1)[0] == QUESTION["en"]
    app = (SITE / "app.js").read_text(encoding="utf-8")
    for text in QUESTION.values():
        assert json.dumps(text, ensure_ascii=False) in app


def test_export_drops_lastfm_rows_for_artists_no_longer_tracked_there(site_video):
    """v1: MERGE never deletes, so tripleS units kept stale Last.fm rows after lastfm_name was set to null."""
    rows = [{"artist": "twice", "listeners": 1}, {"artist": "triples-aaa", "listeners": 1}]
    export = build_export("2026-11-26", load_artists(), [site_video()], rows)
    assert [r["artist"] for r in export["lastfm"]] == ["twice"]


def test_site_dates_lastfm_figures_older_than_the_page(site_video):
    """Last.fm stopped on 30 Nov 2026; its figures must carry their own date, not borrow the page's."""
    rows = [{"artist": "twice", "snapshot_date": "2026-11-30", "listeners": 1}]
    export = build_export("2026-12-01", load_artists(), [site_video()], rows)
    assert export["lastfm"][0]["snapshot_date"] == "2026-11-30"
    app = (SITE / "app.js").read_text(encoding="utf-8")
    assert app.count("lastfm_asof:") == 2 and 't("lastfm_asof"' in app
