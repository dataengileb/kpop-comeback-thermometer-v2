"""E2-E4: run the production gold SQL in Athena against a synthetic silver fixture.

    python evals/gold.py            # needs the deployed stack (STACK, AWS_REGION)

It writes the fixture to evals/silver/ in the data bucket, empties the eval gold tables, runs the
MERGE and data-check statements taken verbatim from infra/template.yaml in the <stack>_eval
database, and compares every row with evals/golden/gold_expected.json. Then it builds again and
checks that nothing changed. It never touches the production database or prefixes.
"""

import json
import os
import sys
import time
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "evals" / "golden" / "gold_fixture.json"
EXPECTED = ROOT / "evals" / "golden" / "gold_expected.json"
TEMPLATE = ROOT / "infra" / "template.yaml"

# Which eval each gold column belongs to, for the per-category report.
E2_FIELDS = ("comparable", "first_snapshot_date", "last_snapshot_date", "views_latest",
             "views_d1", "views_d7", "views_d28")
E3_FIELDS = ("is_duplicate", "rank_d1", "rank_d7", "rank_d28", "compared_d1", "compared_d7", "compared_d28")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def production_sql() -> dict[str, str]:
    """The exact statements the state machine runs, so the eval tests what ships."""
    from cfnlint.decode import cfn_yaml
    states = cfn_yaml.load(str(TEMPLATE))["Resources"]["Pipeline"]["Properties"]["Definition"]["States"]
    return {name: states[name]["Arguments"]["QueryString"]
            for name in ("BuildVideoLaunch", "BuildArtistDaily", "CheckGold")}


def silver_files(fixture: dict) -> dict[str, list[dict]]:
    """Silver JSONL files, keyed by their S3 key under evals/, built from the fixture's rules."""
    first, last = date.fromisoformat(fixture["first"]), date.fromisoformat(fixture["last"])
    files = defaultdict(list)
    for v in fixture["videos"]:
        published = date.fromisoformat(v["published_at"][:10])
        day = max(first, published)
        while day <= last:
            if day.isoformat() not in v["missing"]:
                views = v["m"] * ((day - published).days + 1) * 1000
                files[f"silver/youtube_video_stats/snapshot_date={day}/part-0000.jsonl"].append({
                    "artist": v["artist"], "market": v["market"], "video_type": v["video_type"],
                    "compare_with": v["compare_with"], "video_id": v["video_id"], "title": v["title"],
                    "published_at": v["published_at"], "view_count": views,
                    "like_count": views // 100, "comment_count": views // 1000})
            day += timedelta(days=1)
    for row in fixture["lastfm"]:
        files[f"silver/lastfm_artist_stats/snapshot_date={row['snapshot_date']}/part-0000.jsonl"].append(
            {"artist": row["artist"], "artist_mbid": None, "listeners": row["listeners"], "playcount": row["playcount"]})
    return dict(files)


def as_athena(value):
    """Athena returns every value as a string, and NULL as a missing value."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def compare(expected: dict, actual: list[dict]) -> list[tuple[str, str, str, object, object]]:
    """(eval, row, column, expected, actual) for every mismatch."""
    failures = []
    by_id = {r["video_id"]: r for r in actual}
    for video_id, columns in expected["gold_video_launch"].items():
        row = by_id.get(video_id)
        for column, value in columns.items():
            got = row.get(column) if row else "<missing row>"
            if as_athena(value) != got:
                failures.append(("E2" if column in E2_FIELDS else "E3", video_id, column, value, got))
    for video_id in set(by_id) - set(expected["gold_video_launch"]):
        failures.append(("E2", video_id, "*", "<no row>", "unexpected row"))
    return failures


def compare_daily(expected: dict, actual: list[dict]) -> list[tuple]:
    want = {(r["artist"], r["snapshot_date"]): r for r in expected["gold_artist_daily"]}
    got = {(r["artist"], r["snapshot_date"]): r for r in actual}
    failures = []
    for key in sorted(set(want) | set(got)):
        for column in ("listeners", "playcount", "listeners_change", "playcount_change"):
            a = as_athena(want[key][column]) if key in want else "<no row>"
            b = got[key].get(column) if key in got else "<missing row>"
            if a != b:
                failures.append(("E2", "|".join(key), column, a, b))
    return failures


class Athena:
    def __init__(self, session, workgroup: str, database: str):
        self.client = session.client("athena")
        self.workgroup, self.database = workgroup, database

    def run(self, sql: str) -> str:
        qid = self.client.start_query_execution(
            QueryString=sql, WorkGroup=self.workgroup,
            QueryExecutionContext={"Database": self.database})["QueryExecutionId"]
        while True:
            status = self.client.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
            if status["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
                break
            time.sleep(1)
        if status["State"] != "SUCCEEDED":
            raise RuntimeError(f"{status['State']}: {status.get('StateChangeReason')}\n{sql[:200]}")
        return qid

    def rows(self, sql: str) -> list[dict]:
        qid, out, columns = self.run(sql), [], None
        for page in self.client.get_paginator("get_query_results").paginate(QueryExecutionId=qid):
            for row in page["ResultSet"]["Rows"]:
                values = [cell.get("VarCharValue") for cell in row["Data"]]
                if columns is None:
                    columns = values
                else:
                    out.append(dict(zip(columns, values)))
        return out


def main() -> int:
    import boto3
    stack = os.environ.get("STACK", "comeback-thermometer-v2")
    session = boto3.Session(region_name=os.environ.get("AWS_REGION", "us-east-1"))
    outputs = {o["OutputKey"]: o["OutputValue"] for o in
               session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]}
    bucket, athena = outputs["DataBucketName"], Athena(session, outputs["AthenaWorkGroup"], outputs["EvalDatabase"])
    sql, expected = production_sql(), load(EXPECTED)

    s3 = session.client("s3")
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="evals/silver/"):
        for obj in page.get("Contents", []):
            s3.delete_object(Bucket=bucket, Key=obj["Key"])
    for key, rows in silver_files(load(FIXTURE)).items():
        body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        s3.put_object(Bucket=bucket, Key=f"evals/{key}", Body=body.encode())

    athena.run("DELETE FROM gold_video_launch")
    athena.run("DELETE FROM gold_artist_daily")

    def build():
        athena.run(sql["BuildVideoLaunch"])
        athena.run(sql["BuildArtistDaily"])
        return (athena.rows("SELECT * FROM gold_video_launch ORDER BY video_id"),
                athena.rows("SELECT * FROM gold_artist_daily ORDER BY artist, snapshot_date"))

    videos, daily = build()
    checks = athena.rows(sql["CheckGold"])
    failures = compare(expected, videos) + compare_daily(expected, daily)
    failures += [("E3", "CheckGold", c["check_name"], "0", c["failures"]) for c in checks]
    again = build()
    if again != (videos, daily):
        failures.append(("E4", "gold", "*", "identical after a second build", "changed"))

    for name in ("E2", "E3", "E4"):
        found = [f for f in failures if f[0] == name]
        print(f"{name}: {'pass' if not found else f'{len(found)} failures'}")
        for _, row, column, want, got in found:
            print(f"  {row} {column}: expected {want!r}, got {got!r}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
