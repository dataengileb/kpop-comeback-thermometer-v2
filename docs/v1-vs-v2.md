# v1 vs. v2: the same system, built in a different order

[v1](https://github.com/dataengileb/kpop-comeback-thermometer) and v2 answer the same RFP with the same AWS pipeline. Most of the code is identical. The difference is **when acceptance was defined, and what decides whether a change ships.**

| | v1: build, then test | v2: evals first |
| --- | --- | --- |
| First pull request | Ingestion code | [Scope and the eval suite](https://github.com/dataengileb/kpop-comeback-thermometer-v2/pull/1), no code |
| What "done" means | The tests pass and the site looks right | Six evals tied to the RFP's acceptance criteria pass at their thresholds ([evals.md](evals.md)) |
| Thresholds | Implicit | 100% on golden sets, because one wrong rank can flip a budget decision |
| Launch detection | Unit tests with about 40 hand-picked titles, added as misses appeared | 687 real uploads labeled by failure mode, including 577 hard negatives (E1) |
| Day-N and rank rules | Invariant checks in production (`CheckGold`); no expected values | 13 synthetic videos, one per failure mode, with expected values worked out by hand, run in Athena with the production SQL (E2–E4) |
| Where the gold rules are tested | Only on real data, after deploying | A separate eval database, before deploying ([ADR 5](adr/0005-evals-are-the-acceptance-gate.md)) |
| Deploy | `deploy.sh` packages and deploys | `deploy.sh` runs the suite first and stops on any failure |
| A new artist or format | Change the config, then add tests | Add the eval cases, watch them fail, then change the config |
| Grading | Assertions only | The grading ladder: code everywhere, a human for unfamiliar titles, and a written reason for not using an LLM judge |

## What v1 found in production that v2 would have caught earlier

| v1 incident | Found by | In v2 |
| --- | --- | --- |
| NMIXX titles written `NMIXX(엔믹스)` were missed | Comparing the site with the channel | E1 adversarial case: native-name variants |
| tripleS "Rising" (native name first) and msnz visual clips were missed | The same | E1 golden rows; the weekly sweep sends new formats for review |
| Last.fm did not know one tripleS unit, and the whole run stopped | A failed run on 25 Nov | E5 failure mode: each source catches its own failure, checked on the state machine definition |
| Stale Last.fm rows for units no longer tracked reached the site | Reading the site | E6 failure mode: the export drops Last.fm rows for artists no longer tracked there |

Each one passed v1's unit tests. They were gaps between the code and what the client needed, which is what evals written from the acceptance criteria measure and tests written from the code don't.

## What it cost

- Week 0 produced no running system, only a spec and datasets that all failed.
- A second Glue database, about USD 0.0005 of Athena per eval run, and a weekly human review of new titles.
- Hand-working expected values is slow, and it is also where the real ambiguities appear. While building them, the first draft got a rank wrong after a tie (#3, not #2): the kind of question that otherwise surfaces in production.

## How to read the repo in class

1. Read the [RFP](rfp.md), then [evals.md](evals.md): how each acceptance criterion became a number.
2. Open pull requests [#1](https://github.com/dataengileb/kpop-comeback-thermometer-v2/pull/1) to [#6](https://github.com/dataengileb/kpop-comeback-thermometer-v2/pull/6) in order, and follow the eval log at the end of `evals.md` as it goes from red to green.
3. Compare v1's [pull request history](https://github.com/dataengileb/kpop-comeback-thermometer/pulls?q=is%3Apr) with v2's: in v1, fixes follow incidents; in v2, code follows evals.
