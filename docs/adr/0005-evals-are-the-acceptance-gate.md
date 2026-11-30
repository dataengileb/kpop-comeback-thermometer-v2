# 5. Evals are the acceptance gate, written before the code

**Status:** accepted · 2026-11

## Context
v1 was built first and tested afterwards. Its unit tests checked the code as written, not the RFP's acceptance criteria. Three problems reached production before any check caught them: music videos the title patterns skipped, one failing source cancelling the other two, and stale Last.fm rows for units that were no longer tracked. Two more had no check at all. The gold rules for day N and ranks ran only in Athena, with invariant checks but no expected values. And nothing tied a change to `artists.json` to its effect on the results.

## Decision
- **The suite comes first.** [`docs/evals.md`](../evals.md) and its golden datasets are written before production code. Each RFP acceptance criterion maps to an eval with a threshold, failure modes and adversarial cases.
- **Code-based grading throughout.** A human labels new formats in launch detection, and the verdicts become golden rows. There is no LLM judge, because no output needs interpretation.
- **Gold rules are evaluated in Athena with the production SQL.** CloudFormation creates a second Glue database, `<stack>_eval`, with the same tables over `evals/` in the data bucket. The eval runner loads a synthetic silver fixture, runs the `MERGE` and the data checks taken from `infra/template.yaml`, and compares every row with hand-worked expected values. It runs the build twice to check reprocessing.
- **The suite gates deploys.** `scripts/deploy.sh` runs `scripts/evals.sh` first and stops on any failure.

## Consequences
- A change to the matcher, the config, the gold SQL or the template is accepted by the same numbers the client accepted.
- The gold rules are tested against the engine that runs them. Reimplementing them in Python would test a copy.
- **Cost:** one eval run is about ten Athena queries at the 10 MB minimum, roughly USD 0.0005, covered by free-tier credits like the daily run.
- **Upkeep:** a parallel set of tables, two golden datasets and a weekly human review of new titles. A golden set that falls behind the system gives false confidence, so a change request starts with its eval cases.

## Alternatives considered
- **Reimplement the gold rules in Python or DuckDB for local tests:** faster, but it would test a second implementation, and DuckDB is outside the AWS-only constraint.
- **Evaluate against production tables:** no expected values exist for real data, and a bad run could write to the gold the site depends on.
- **LLM-as-judge for launch detection:** adds cost and nondeterminism to a task with one right answer per row.
