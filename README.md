# Comeback Thermometer v2

**English** · [Español](README.es.md)

How strong is each new TWICE, NMIXX or tripleS launch at day 1, 7 and 28, compared with the same artist's earlier launches in the same market? Artists include their units and soloists. YouTube only shows lifetime totals, which always favour old hits, so this project snapshots the counters every day.

**v2 is built evals-first.** It has the same client, question and AWS pipeline as [v1](https://github.com/dataengileb/kpop-comeback-thermometer), but the [eval suite](docs/evals.md) was written before any code. Every acceptance criterion in the [RFP](docs/rfp.md) is an eval with a threshold, and nothing deploys while one fails ([ADR 5](docs/adr/0005-evals-are-the-acceptance-gate.md)). The pull requests show the order, and [v1 vs. v2](docs/v1-vs-v2.md) compares the two approaches.

**Site:** [dataengileb.github.io/kpop-comeback-thermometer-v2](https://dataengileb.github.io/kpop-comeback-thermometer-v2/) · **Scope:** [RFP](docs/rfp.md) and [SOW](docs/sow.md) · **Evals:** [evals.md](docs/evals.md) · **Artists and channels:** [`artists.json`](src/config/artists.json)

## How it works

1. Every day at 07:00 Mexico City time, Step Functions runs three Lambdas that snapshot YouTube, Last.fm and MusicBrainz into S3. Raw responses land untouched in bronze. Records that pass their [contract](src/contracts) go to silver and the rest to quarantine, and if more than 5% break it, the run stops.
2. Athena rebuilds two Iceberg gold tables with `MERGE` and runs data checks ([ADR 4](docs/adr/0004-gold-iceberg-tables-rebuilt-with-merge.md)).
3. A Lambda exports gold to a dated JSON file, which the static site reads. The site never calls AWS.
4. **Before any deploy**, `deploy.sh` runs the eval suite: E1, E4–E6 locally, then E2–E4 in a separate Athena database with the production SQL.

![Architecture: EventBridge Scheduler starts Step Functions daily, which runs three ingestion Lambdas into S3, an Athena MERGE into gold Iceberg tables, and export_site, which writes the JSON that GitHub Pages serves. Apart from the daily run, scripts/deploy.sh runs the eval suite against its own Glue eval database and deploys the CloudFormation stack only if every eval passes.](docs/architecture.png)

Drawn with [Diagramon](https://github.com/dataengileb/diagramon) from [this source](docs/architecture.diagramon.txt). The dotted grey lines are the eval gate: `deploy.sh` runs before each deploy, never during the daily run, and the gold evals use a separate `_eval` database over `evals/`.

## What it is and what it isn't

- It measures attention on YouTube and Last.fm, not sales, chart positions or streams on other platforms.
- Day-N values exist only for videos released after the first snapshot (25 Nov 2026, inherited from v1). Older comebacks are shown but not ranked.
- Each release is compared only with the same artist's releases for the same market (Korea or Japan).
- Last.fm users skew toward Western listeners, and Last.fm is skipped for tripleS's units, whose plays it credits to tripleS.
- It keeps YouTube statistics past the 30 days YouTube's policies allow, and ranks them. That is accepted for this non-commercial course project, not for a commercial client ([risk](docs/sow.md#6-risks)).

## Run it

You need an AWS account, the AWS CLI and Python 3.14, with `pip install -r requirements-dev.txt`. Use `us-east-1` unless you set `AWS_REGION`. The cost is about USD 0.01 a month for the daily run, plus about USD 0.0005 per eval run, all covered by free-tier credits.

```bash
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/youtube-api-key --value "$KEY"
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/lastfm-api-key --value "$KEY"
unset KEY
ALERT_EMAIL=you@example.com ./scripts/deploy.sh
```

Confirm the SNS email. To run the suite without deploying: `./scripts/evals.sh`. To refresh the site, run `./scripts/fetch_export.sh`, commit `site/data/`, then run `./scripts/publish_site.sh`, every Monday and daily during a launch's first week. Each Monday, `./scripts/eval_titles.sh` also lists new uploads for review. v2 started from a copy of v1's raw history, rebuilt with [`scripts/replay_bronze.py`](scripts/replay_bronze.py).
