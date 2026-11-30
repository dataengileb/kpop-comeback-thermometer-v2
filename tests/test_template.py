"""Static checks on infra/template.yaml: the gold SQL must agree with the Glue table definitions."""

import json
import re
from pathlib import Path

import pytest
from cfnlint.decode import cfn_yaml

TEMPLATE = cfn_yaml.load(str(Path(__file__).resolve().parent.parent / "infra" / "template.yaml"))
RESOURCES = TEMPLATE["Resources"]
STATES = RESOURCES["Pipeline"]["Properties"]["Definition"]["States"]


def _columns(logical_id: str) -> list[str]:
    return [c["Name"] for c in RESOURCES[logical_id]["Properties"]["TableInput"]["StorageDescriptor"]["Columns"]]


def _sql(state: str) -> str:
    return STATES[state]["Arguments"]["QueryString"]


@pytest.mark.parametrize("state, table", [("BuildVideoLaunch", "GoldVideoLaunch"), ("BuildArtistDaily", "GoldArtistDaily")])
def test_merge_inserts_every_gold_column(state, table):
    insert = re.search(r"INSERT \(([^)]*)\)", _sql(state)).group(1)
    assert [c.strip() for c in insert.split(",")] == _columns(table)


def test_merge_updates_every_non_key_column():
    updated = re.findall(r"^\s*(\w+) = s\.\1", _sql("BuildVideoLaunch"), re.MULTILINE)
    assert updated == _columns("GoldVideoLaunch")[1:]


def test_gold_tables_are_iceberg():
    for logical_id in ("GoldVideoLaunch", "GoldArtistDaily"):
        assert RESOURCES[logical_id]["Properties"]["OpenTableFormatInput"]["IcebergInput"]["MetadataOperation"] == "CREATE"


@pytest.mark.parametrize("table", ["SilverYouTube", "SilverLastfmArtist", "GoldVideoLaunch", "GoldArtistDaily"])
def test_eval_tables_mirror_production(table):
    """The gold evals run against the eval database, so its tables must match production column for column."""
    prod, ev = RESOURCES[table]["Properties"], RESOURCES[f"Eval{table}"]["Properties"]
    assert ev["DatabaseName"] == {"Ref": "EvalCatalog"}
    assert ev["TableInput"]["Name"] == prod["TableInput"]["Name"]
    assert _columns(f"Eval{table}") == _columns(table)
    assert ev.get("OpenTableFormatInput") == prod.get("OpenTableFormatInput")
    location = ev["TableInput"]["StorageDescriptor"]["Location"]["Fn::Sub"]
    assert location.startswith("s3://${DataBucket}/evals/")


def test_pipeline_never_touches_the_eval_prefix():
    policy = json.dumps(RESOURCES["PipelineRole"]["Properties"]["Policies"])
    assert "evals/" not in policy and "EvalCatalog" not in policy
