import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def fixture():
    def load(name: str):
        return json.loads((FIXTURES / name).read_text())
    return load


@pytest.fixture
def site_video():
    """One gold row as the export reads it; override any column."""
    def make(**overrides):
        video = {"video_id": "aaaaaaaaaa1", "artist": "twice", "market": "kr", "video_type": "mv",
                 "compare_with": "release", "title": 'TWICE "THIS IS FOR" M/V',
                 "published_at": "2025-07-11T04:00:00Z", "first_snapshot_date": "2026-11-25",
                 "last_snapshot_date": "2026-11-25", "views_latest": 1, "comparable": False, "is_duplicate": False,
                 "views_d1": None, "views_d7": None, "views_d28": None, "rank_d1": None, "rank_d7": None,
                 "rank_d28": None, "compared_d1": None, "compared_d7": None, "compared_d28": None}
        return {**video, **overrides}
    return make
