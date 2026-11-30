"""E4 reprocessing (RFP criterion 6), local part: the same input gives the same keys and export.
The gold part runs in Athena: evals/gold.py builds twice and compares."""

import json

from common import run
from export_site.handler import build_export


def test_same_day_always_writes_the_same_keys(monkeypatch):
    written = []
    monkeypatch.setattr(run.storage, "put_jsonl", lambda key, rows: written.append(key))
    record = {"snapshot_date": "2026-11-24", "artist": "twice", "listeners": 1, "playcount": 1}
    run.publish("lastfm_artist_stats", "lastfm_artist_stats", [record], "2026-11-24")
    first = list(written)
    run.publish("lastfm_artist_stats", "lastfm_artist_stats", [record], "2026-11-24")
    assert written[len(first):] == first == [
        "quarantine/lastfm_artist_stats/snapshot_date=2026-11-24/part-0000.jsonl",
        "silver/lastfm_artist_stats/snapshot_date=2026-11-24/part-0000.jsonl",
    ]


def test_same_gold_rows_give_a_byte_identical_export(site_video):
    artists = run.load_artists()
    first = json.dumps(build_export("2026-11-26", artists, [site_video()], []), sort_keys=True)
    second = json.dumps(build_export("2026-11-26", artists, [site_video()], []), sort_keys=True)
    assert first == second
