"""Rebuild silver and quarantine for past days from the raw responses in bronze, with today's code and config.

    DATA_BUCKET=<bucket> python scripts/replay_bronze.py 2026-11-25 2026-11-26 ...

v2 started from a copy of v1's bronze: the APIs can't return past counters, but the raw responses
were kept untouched, so silver can be rebuilt from them at any time. Each day goes through the same
matcher, contracts and quality gate as a live run. Gold is rebuilt by the next pipeline run.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import boto3  # noqa: E402

from common import storage  # noqa: E402
from common.run import QualityGateError, load_config, publish  # noqa: E402
from ingest_lastfm.handler import artist_record, track_records  # noqa: E402
from ingest_musicbrainz.handler import to_records as release_records  # noqa: E402
from ingest_youtube.handler import match_videos, to_records as video_records  # noqa: E402

s3 = boto3.client("s3")
BUCKET = os.environ["DATA_BUCKET"]


def read(key: str):
    try:
        return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())
    except s3.exceptions.NoSuchKey:
        return None


def replay(day: str) -> list[dict]:
    config = load_config()
    summaries = []

    matches = {}
    for channel in config["channels"]:
        name = channel["handle"].lstrip("@").lower()
        pages = read(storage.bronze_key("youtube", day, f"uploads_{name}")) or []
        artists = [a for a in config["artists"] if channel["handle"] in a["channels"]]
        matches.update(match_videos(pages, artists, channel["market"], config["video_types"], config["artists"]))
    video_pages = read(storage.bronze_key("youtube", day, "videos")) or []
    # videos.json holds the statistics fetched that day; keep the videos today's matcher accepts.
    kept = [{**p, "items": [i for i in p.get("items", []) if i["id"] in matches]} for p in video_pages]
    fetched = {i["id"] for p in kept for i in p["items"]}
    if set(matches) - fetched:
        print(json.dumps({"day": day, "matched_without_statistics": sorted(set(matches) - fetched)}))
    summaries.append(publish("youtube_video_stats", "youtube_video_stats", video_records(kept, matches, day), day))

    artists, tracks = [], []
    for artist in (a for a in config["artists"] if a["lastfm_name"]):
        info = read(storage.bronze_key("lastfm", day, f"artist_{artist['slug']}"))
        top = read(storage.bronze_key("lastfm", day, f"toptracks_{artist['slug']}"))
        if info and top:
            artists.append(artist_record(info, artist["slug"], day))
            tracks.extend(track_records(top, artist["slug"], day))
    summaries.append(publish("lastfm_artist_stats", "lastfm_artist_stats", artists, day))
    summaries.append(publish("lastfm_track_stats", "lastfm_track_stats", tracks, day))

    releases = []
    for artist in config["artists"]:
        pages = read(storage.bronze_key("musicbrainz", day, f"release_groups_{artist['slug']}"))
        if pages:
            releases.extend(release_records(pages, artist["slug"], day))
    if releases:
        summaries.append(publish("musicbrainz_release", "musicbrainz_release", releases, day))
    return summaries


if __name__ == "__main__":
    failed = False
    for day in sys.argv[1:]:
        try:
            replay(day)
        except QualityGateError as error:
            print(f"{day}: {error}", file=sys.stderr)
            failed = True
    sys.exit(1 if failed else 0)
