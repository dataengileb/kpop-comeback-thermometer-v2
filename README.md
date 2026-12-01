# Comeback Thermometer

**English** · [Español](README.es.md)

How strong is each new TWICE, NMIXX or tripleS launch at day 1, 7 and 28, compared with the same artist's earlier launches in the same market? Artists include their units and soloists. YouTube only shows lifetime totals, which always favour old hits, so this project snapshots the counters every day and compares launches at the same age.

**Site:** [dataengileb.github.io/kpop-comeback-thermometer-v2](https://dataengileb.github.io/kpop-comeback-thermometer-v2/) · **Scope:** [RFP](docs/rfp.md) and [SOW](docs/sow.md) · **Evals:** [evals.md](docs/evals.md) · **Artists and channels:** [`artists.json`](src/config/artists.json)

## Read it in this order

The project was built in this order: the client's request, then how "done" is measured, then the design, then the code.

| # | Read | What it settles |
| --- | --- | --- |
| 1 | [RFP](docs/rfp.md) | The client, the question, the decision it supports, and seven acceptance criteria |
| 2 | [SOW](docs/sow.md) | Approach, deliverables, milestones, risks (including YouTube's terms) and change control |
| 3 | [Eval suite](docs/evals.md) and [`evals/`](evals) | Each acceptance criterion as a measurable eval, with its threshold, failure modes and golden data, written before any code |
| 4 | [ADRs](docs/adr) | Five design decisions and the alternatives rejected; [ADR 5](docs/adr/0005-evals-are-the-acceptance-gate.md) makes the evals the deploy gate |
| 5 | [`infra/template.yaml`](infra/template.yaml) | Every AWS resource, in one CloudFormation template |
| 6 | [`src/`](src) and [`tests/`](tests) | Ingestion, contracts, quality gate and export; one test file per eval (`test_e1_…` to `test_e6_…`) |
| 7 | [`site/`](site) and [`scripts/`](scripts) | The static site, and the commands to deploy, evaluate, refresh and publish |

## How it works

1. Every day at 07:00 Mexico City time, Step Functions runs three Lambdas that snapshot YouTube, Last.fm and MusicBrainz into S3. Raw responses land untouched in bronze. Records that pass their [contract](src/contracts) go to silver and the rest to quarantine, and if more than 5% break it, the run stops.
2. Athena rebuilds two Iceberg gold tables with `MERGE` and runs data checks ([ADR 4](docs/adr/0004-gold-iceberg-tables-rebuilt-with-merge.md)).
3. A Lambda exports gold to a dated JSON file, which the static site reads. The site never calls AWS.
4. Before any deploy, `deploy.sh` runs the eval suite: E1 and E4–E6 locally, then E2–E4 in a separate Athena database with the production SQL. If one eval fails, nothing ships.

![Architecture: EventBridge Scheduler starts Step Functions daily, which runs three ingestion Lambdas into S3, an Athena MERGE into gold Iceberg tables, and export_site, which writes the JSON that GitHub Pages serves. Apart from the daily run, scripts/deploy.sh runs the eval suite against its own Glue eval database and deploys the CloudFormation stack only if every eval passes.](docs/architecture.png)

Drawn with [Diagramon](https://github.com/dataengileb/diagramon) from [this source](docs/architecture.diagramon.txt). The dotted grey lines are the eval gate, which runs before each deploy and never during the daily run.

## What it is and what it isn't

- It measures attention on YouTube and Last.fm, not sales, chart positions or streams on other platforms.
- Day-N values exist only for videos released after the first snapshot (25 Nov 2026). Older comebacks are shown but not ranked.
- Each release is compared only with the same artist's releases for the same market (Korea or Japan).
- Last.fm users skew toward Western listeners, and Last.fm is skipped for tripleS's units, whose plays it credits to tripleS. Since 1 Dec 2026 Last.fm's API needs a paid account, so its figures stop on 30 Nov 2026 ([CR-3](docs/sow.md#8-change-control)).
- It keeps YouTube statistics past the 30 days YouTube's policies allow, and ranks them, which those policies also forbid. Being a course project does not exempt it: the owner accepts the risk, most likely losing access to the API. A commercial client could not ([risk](docs/sow.md#6-risks)).

## Run it

You need an AWS account, the AWS CLI and Python 3.14, with `pip install -r requirements-dev.txt`. Use `us-east-1` unless you set `AWS_REGION`. The cost is about USD 0.01 a month for the daily run, plus about USD 0.0005 per eval run, all covered by free-tier credits.

```bash
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/youtube-api-key --value "$KEY"
read -rs KEY && aws ssm put-parameter --region us-east-1 --type SecureString --name /comeback-thermometer/lastfm-api-key --value "$KEY"
unset KEY
ALERT_EMAIL=you@example.com ./scripts/deploy.sh
```

Confirm the SNS email. Then:

- **Run the suite without deploying:** `./scripts/evals.sh`.
- **Every Monday, and daily during a launch's first week:** run `./scripts/fetch_export.sh`, commit `site/data/`, and run `./scripts/publish_site.sh`.
- **Every Monday:** `./scripts/eval_titles.sh` lists new uploads for a human verdict.
- **Past days:** silver can be rebuilt from bronze with [`scripts/replay_bronze.py`](scripts/replay_bronze.py).
