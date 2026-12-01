"""E5 data quality: invalid records are set aside with a reason and counted, and the gate stops a bad day
before silver (docs/evals.md)."""

import pytest

from common import run
from common.contracts import split_valid


@pytest.fixture
def written(monkeypatch):
    calls = {}
    monkeypatch.setattr(run.storage, "put_jsonl", lambda key, rows: calls.__setitem__(key, rows))
    monkeypatch.setenv("MAX_INVALID_RATIO", "0.25")
    return calls


def _record(playcount):
    return {"snapshot_date": "2026-11-24", "artist": "twice", "listeners": 1, "playcount": playcount}


def test_invalid_record_goes_to_quarantine_with_its_reason(written):
    good = [_record(i) for i in range(4)]
    summary = run.publish("lastfm_artist_stats", "lastfm_artist_stats", good + [_record("x")], "2026-11-24")
    assert summary["valid"] == 4 and summary["invalid"] == 1
    quarantined = written["quarantine/lastfm_artist_stats/snapshot_date=2026-11-24/part-0000.jsonl"]
    assert quarantined[0]["errors"] == ["playcount: expected integer, got str"]
    assert len(written["silver/lastfm_artist_stats/snapshot_date=2026-11-24/part-0000.jsonl"]) == 4


def test_gate_stops_the_run_above_the_threshold_and_writes_no_silver(written):
    with pytest.raises(run.QualityGateError):
        run.publish("lastfm_artist_stats", "lastfm_artist_stats", [_record(1), _record("x")], "2026-11-24")
    assert list(written) == ["quarantine/lastfm_artist_stats/snapshot_date=2026-11-24/part-0000.jsonl"]


def test_gate_stops_the_run_on_an_empty_source(written):
    with pytest.raises(run.QualityGateError):
        run.publish("lastfm_artist_stats", "lastfm_artist_stats", [], "2026-11-24")


def test_a_past_snapshot_date_is_never_overwritten():
    with pytest.raises(ValueError, match="cannot be re-taken"):
        run.snapshot_date({"snapshot_date": "2026-11-01"})


@pytest.mark.parametrize("bad, reason", [
    ({"video_id": "short"}, "video_id: does not match"),
    ({"view_count": -1}, "view_count: -1 < 0"),
    ({"artist": "itzy"}, "artist: 'itzy' not in"),
    ({"market": "us"}, "market: 'us' not in"),
    ({"published_at": "yesterday"}, "published_at: not a valid"),
])
def test_youtube_records_breaking_the_contract_are_caught(fixture, bad, reason):
    from common.contracts import load_contract
    from ingest_youtube.handler import to_records
    mv = {"artist": "twice", "market": "kr", "video_type": "mv", "compare_with": "release"}
    records = to_records([fixture("youtube_videos_page.json")], {"aaaaaaaaaa1": mv, "bbbbbbbbbb1": mv}, "2026-11-24")
    _, invalid = split_valid([{**records[0], **bad}], load_contract("youtube_video_stats"))
    assert any(e.startswith(reason) for e in invalid[0]["errors"]), invalid[0]["errors"]


def test_one_failing_source_never_cancels_the_others():
    """v1, 25 Nov: Last.fm failed on one unit and the Parallel state cancelled YouTube and MusicBrainz."""
    from pathlib import Path
    from cfnlint.decode import cfn_yaml
    template = cfn_yaml.load(str(Path(__file__).resolve().parent.parent / "infra" / "template.yaml"))
    states = template["Resources"]["Pipeline"]["Properties"]["Definition"]["States"]
    for branch in states["Ingest"]["Branches"]:
        task = branch["States"][branch["StartAt"]]
        fallback = task["Catch"][0]
        assert fallback["ErrorEquals"] == ["States.ALL"]
        assert branch["States"][fallback["Next"]]["Type"] == "Pass"
        assert "'failed': true" in fallback["Output"]
    assert states["Ingest"]["Next"] == "CheckSources"


@pytest.mark.parametrize("error", [TimeoutError("The read operation timed out"), ConnectionResetError("reset by peer")])
def test_a_transient_network_error_is_retried(monkeypatch, error):
    """v1, 30 Nov: a MusicBrainz read timeout was raised as TimeoutError, which the client did not retry,
    so the source failed and the day's gold was not rebuilt."""
    import io
    from common import http
    calls = []

    def flaky(request, timeout):
        calls.append(1)
        if len(calls) == 1:
            raise error
        return io.BytesIO(b'{"ok": true}')

    monkeypatch.setattr(http.urllib.request, "urlopen", flaky)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    assert http.get_json("https://example.org") == {"ok": True}
    assert len(calls) == 2


def test_a_client_error_is_not_retried(monkeypatch):
    import urllib.error
    from common import http
    calls = []

    def forbidden(request, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(request.full_url, 403, "quota", {}, None)

    monkeypatch.setattr(http.urllib.request, "urlopen", forbidden)
    with pytest.raises(urllib.error.HTTPError):
        http.get_json("https://example.org")
    assert len(calls) == 1


def test_lastfm_alone_never_stops_the_run():
    """Since 1 Dec 2026 Last.fm answers every free-key call with 403 "Pro Required" (error 33). Last.fm is
    context, not the RFP's question, so its failure must alert without blocking gold and the export.
    A YouTube or MusicBrainz failure still stops the run."""
    from pathlib import Path
    from cfnlint.decode import cfn_yaml
    template = cfn_yaml.load(str(Path(__file__).resolve().parent.parent / "infra" / "template.yaml"))
    states = template["Resources"]["Pipeline"]["Properties"]["Definition"]["States"]
    choices = states["CheckSources"]["Choices"]
    fatal = [c for c in choices if c["Next"] == "NotifyFailure"]
    assert len(fatal) == 1 and "source != 'lastfm'" in fatal[0]["Condition"]
    skipped = [c for c in choices if c["Next"] != "NotifyFailure"]
    assert len(skipped) == 1 and "source = 'lastfm'" in skipped[0]["Condition"]
    notice = states[skipped[0]["Next"]]
    assert notice["Resource"] == "arn:aws:states:::sns:publish"
    assert notice["Next"] == "BuildVideoLaunch"
    assert all(c["Next"] == "BuildVideoLaunch" for c in notice["Catch"])
    assert states["CheckSources"]["Default"] == "BuildVideoLaunch"
