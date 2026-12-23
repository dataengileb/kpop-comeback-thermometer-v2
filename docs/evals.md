# Eval suite

This suite was written before any production code. It defines the RFP's acceptance in measurable terms, and nothing is deployed unless it passes. It is the difference between v1 and v2: [v1](https://github.com/dataengileb/kpop-comeback-thermometer) was tested after it was built, and its first misses (music videos the title patterns skipped, one source taking the whole run down) were found in production.

Writing it first forced three things:
1. **Success is stated as numbers.** It is no longer "the site looks right".
2. **Design assumptions are exposed while they are cheap to change.** For example: what "day 7" means when the day-7 snapshot is missing, whether a visual clip is ranked with music videos, and which calendar day a video released at 23:30 UTC belongs to.
3. **Every change has a gate.** A new artist, a title pattern, the gold SQL or the template either keeps the suite green or does not ship.

## 1. From the business requirement to behaviors

The [RFP](rfp.md) asks for one decision: add or pull promotion budget during a release's first four weeks, depending on whether it is ahead of or behind the same artist's earlier launches at the same day. One wrong value or one wrong rank can flip that decision for a release. So the threshold for every behavior that feeds it is **100% on the golden set**. It is not chosen from what a prototype happened to reach.

| Eval | Behavior, in measurable terms | RFP criterion | Threshold |
| --- | --- | --- | --- |
| **E1 Launch detection** | Every upload on a tracked channel is either rejected, or accepted with the correct artist, market (`kr`/`jp`) and video type (`mv`/`visual_clip`) | Feeds 1–4 | Precision, recall and field accuracy 100% on labeled rows |
| **E2 Day-N values** | `views_dN` is the snapshot N days after the publish date (UTC), else N+1, else N−1 once day N+1 has passed, else empty; only comparable launches get values | 1 | 100% exact match |
| **E3 Rank scope** | `rank_dN` and `compared_dN` are computed only among the same artist's comparable originals in the same market and comparison group, with ties sharing a rank. Older launches and duplicates are never ranked | 2, 3, 4 | 100% exact match; `CheckGold` returns no failures |
| **E4 Reprocessing** | Building gold twice from the same silver leaves every row identical, and the same input gives the same storage keys and export | 6 | 100% identical |
| **E5 Data quality** | A record that breaks its contract goes to quarantine with a reason and is counted. More than 5% invalid, or an empty source, stops the run before silver | Standard | 100% of cases |
| **E6 Site** | The export validates against its contract and carries its data date; the site makes no request to AWS; the question on the site matches the RFP word for word in English and Spanish | 5, 7 | 100% of checks |

A test (`tests/test_eval_coverage.py`) fails if an RFP acceptance criterion has no eval in this table.

## 2. Task specification per eval

Each eval names its input, its failure modes and its adversarial cases. **The failure modes are the categories of its golden dataset.** A dataset with only clean inputs would score well and predict nothing.

### E1 Launch detection
- **Input:** an upload (video ID, channel, title). **Output:** reject, or `{artist, market, video_type}`.
- **Golden set:** `evals/golden/youtube_titles.jsonl`. It holds every upload in v1's bronze snapshot of 2026-11-25 that names a tracked artist and looks like a video, plus 40 music videos by other JYP artists. Later change requests add their own rows, starting with Aura (CR-4).
- **Failure modes:** missed launch, false launch, wrong artist (unit vs. group), wrong market, wrong type.
- **Adversarial cases:**
  - Teasers and trailers, and short, vertical or director's cut versions.
  - Alternate edits such as "… Ver.", member and stage cuts.
  - Performance, lyric, audio and visualizer uploads; concept films; reactions.
  - Titles written native name first (`트리플에스(tripleS)`), and units titled under their group.
  - Other artists whose titles contain a tracked name, such as GOT7 "NOT BY THE MOON".
  - Collaborations of several acts, and re-uploads of the same MV.

### E2, E3, E4 Gold rules
- **Input:** a synthetic silver dataset, `evals/golden/gold_fixture.json`, with daily snapshots from 2025-01-01 to 2025-02-28. **Output:** the `gold_video_launch` and `gold_artist_daily` rows that the production `MERGE` writes.
- **Golden set:** `evals/golden/gold_expected.json`, with expected values worked out by hand from the definitions in [ADR 4](adr/0004-gold-iceberg-tables-rebuilt-with-merge.md), never from the SQL's output.
- **Where it runs:** Athena, in a separate eval database (`<stack>_eval`) with the same table definitions. It runs the exact SQL from `infra/template.yaml`, so what is evaluated is what runs in production (ADR 5).

| Case | What it pins down | Failure mode it catches |
| --- | --- | --- |
| Clean launch, every snapshot present | Day 1, 7 and 28 from exact days | Off-by-one day |
| Day-7 snapshot missing | Falls back to day 8 | Wrong fallback order |
| Days 7 and 8 missing | Falls back to day 6 | Fallback stops too early |
| Days 6, 7 and 8 missing | Day 7 is empty and is not ranked | A value invented from a far day |
| Published 23:30 UTC | Day 1 is the next UTC calendar day | Time-zone drift |
| First seen at age 1, and at age 2 | Comparable, and not comparable | Wrong boundary |
| Released before the first snapshot | No day-N values, no rank | Old hits ranked against new launches |
| Same song uploaded twice | The less-viewed copy is a duplicate and never ranked | Double counting |
| Same release, Japan market | Ranked only within Japan | Markets mixed |
| Soloist with far more views | Ranked only against the soloist's own launches | Artists mixed |
| Visual clip vs. music videos | Ranked in the same `release` group | Wrong comparison group |
| Two launches with the same day-1 views | Shared rank; the next rank is skipped | Unstable ties |
| Released 8 days before the last snapshot | Day 28 empty, days 1 and 7 present | A value for a day that hasn't happened |
| Last snapshot is the day before day 1, 7 or 28 | Empty until the day arrives; the site shows the days left | Day N−1 shown and ranked as day N |
| Day-7 snapshot missing, day 8 not reached yet | Empty until day 8 has passed | Falling back too early |
| Last.fm day missing for one artist | Change computed against the previous day present | Wrong lag |

### E5 Data quality
- **Input:** source responses recorded in `tests/fixtures/`, plus records broken on purpose. **Output:** the keys written and the error raised.
- **Failure modes:** an invalid record reaches silver, a record is set aside with no reason, the gate lets more than 5% through, an empty source passes as a good day, a past date is overwritten, one failing source cancels the other two (v1's incident of 25 Nov), or a transient network error (read timeout, connection reset) fails a source instead of being retried (v1's incident of 30 Nov), or a source that is context rather than the question (Last.fm, MusicBrainz) stops the run when it fails (Last.fm became paid-only on 1 Dec 2026; MusicBrainz answered 503 on 18 and 20–23 Dec 2026).

### E6 Site
- **Input:** the export and the files in `site/`. **Output:** pass or fail per check.
- **Failure modes:** an export row that breaks the `site_video` contract, Last.fm rows for an artist no longer tracked there, Last.fm figures shown without their own date when they are older than the page, a missing data date, a call to `amazonaws.com` or an AWS SDK in the site, or the question drifting from the RFP text.

## 3. How each eval is graded

The grading ladder: use the cheapest reliable method, and climb only when a behavior needs it.

| Method | Used for | Why |
| --- | --- | --- |
| **Code** (exact match, schema, assertions) | E1–E6 | Every behavior here has one right answer: a launch or not, a number, a rank, a key, a string. Code checks run in milliseconds (E1, E4–E6 locally) or in one short Athena run (E2–E4), and they never drift. |
| **Human review** | New uploads that E1's weekly sweep finds, before they join the golden set | Whether an unfamiliar format is a launch is a judgment about the artist's catalogue. The owner decides with the rubric below, and the verdict becomes a labeled row, so after that it is graded by code. |
| **LLM judge** | Not used | No step produces output that needs interpretation, such as tone or reasoning. A model judge would add cost and nondeterminism and catch nothing that code misses. If a change request ever adds model-written text, its eval adds a judge then: a fixed set of verdict labels, reasoning before the verdict, calibration against human-labeled rows, and a different model from the one being graded. |

**E1 labeling rubric.** A launch is the official, full-length video for one song, on a channel in `artists.json`, credited to one tracked act as lead, of a type in `artists.json`. Everything else is not a launch: teasers, trailers, intros, short, vertical and director's cut versions, alternate edits, performances and stages, lyric, audio and visualizer uploads, concept films, reactions and promos. Collaborations billed to several acts are not a launch either. The market is `jp` if the channel is a Japan channel or the title marks a Japanese version, otherwise `kr`. An act missing from `artists.json` is not a launch: tracking it needs a change request ([SOW §8](sow.md#8-change-control)).

## 4. The gate

```bash
./scripts/evals.sh            # E1, E4–E6 locally, then E2–E4 in Athena
```

- **When:** before every deploy, and on every change to `src/config/`, `src/`, `infra/` or `site/`. `scripts/deploy.sh` runs it first and stops on a failure.
- **Weekly:** with the Monday site refresh, `./scripts/eval_titles.sh` lists new uploads that need a human verdict (E1).
- **Report:** overall pass/fail, plus a breakdown by eval and by failure-mode category. A change that keeps the total green but breaks one category has failed.

## 5. Keeping the suite current

An out-of-date suite is worse than none: it passes while measuring behavior that no longer exists.

- **A change request starts with its eval cases.** Adding ITZY, for example, first adds ITZY titles and adversarial cases to E1's golden set, and the suite goes red. Then the config changes until it is green.
- **Golden rows are never edited to make a test pass.** A wrong label is fixed with a reason in its `note`, and the pull request says so.
- **Thresholds come from the RFP.** If the client changes the decision the system supports, the thresholds are revisited in the same change.

## Eval log

| Date | Change | Result |
| --- | --- | --- |
| 2026-11-30 | Suite defined, before any code | Not run yet: no system to run against |
| 2026-11-30 | Golden datasets and runners added | **Red, as expected.** E1, E4, E5 and E6 fail to import code that does not exist yet; E2–E4 in Athena cannot run without the stack. The coverage checks pass: every acceptance criterion has an eval, and every fixture case has expected values. |
| 2026-11-30 | Ingestion (config, matcher, contracts, quality gate) | **E1 and E5 green.** E1: precision, recall and field accuracy 1.000 on 681 labeled rows. E4 and E6 still fail to import the export; E2–E4 still need the stack. |
| 2026-11-30 | Gold SQL, eval database, export Lambda, gated `deploy.sh` | **E4 (local) green; E6 export checks green.** E6 site checks still red, so `deploy.sh` refuses to deploy: the gate works before there is anything to protect. E2–E4 in Athena run on the first deploy. |
| 2026-11-30 | Static site | **All local evals green** (102 tests). E2–E4 in Athena: next, on the first deploy. |
| 2026-11-30 | First deploy | **E2, E3, E4 green in Athena on the first run**, 13 videos and 5 Last.fm rows matching by hand-worked values. Checked that the eval can fail: four deliberately wrong expected values were each reported under the right eval. |
| 2026-11-30 | Writing the v1 vs. v2 comparison | Two v1 incidents had no eval yet: one source failing must not cancel the others (added to E5), and stale Last.fm rows in the export (added to E6). 104 tests. |
| 2026-11-30 | v1's run failed on a MusicBrainz read timeout that was never retried | New E5 cases written first and failing; then the HTTP client retries any `OSError`. 107 tests and E2–E4 green; deployed through the gate. |
| 2026-12-01 | Last.fm's API became paid-only; the daily run failed at CheckSources | CR-3, eval first: E5 (Last.fm alone must not stop the run) and E6 (Last.fm figures carry their own date) written failing, then the state machine and site changed. 109 tests. |
| 2026-12-23 | MusicBrainz answered 503 and stopped the run on 18 and 20–23 Dec | CR-3 had classed MusicBrainz as essential, but neither gold nor the export reads it. E5 written failing first: only YouTube may stop the run, and nothing published may depend on MusicBrainz. Then `CheckSources` changed. 110 tests. |
| 2026-12-23 | The site showed NAYEON "BOY" day 27 as day 28 | The fallback to day N−1 also applied before day N arrived, and the early value was ranked. Four fixture cases added first (16 mismatches in Athena), then the gold SQL changed: N−1 only once day N+1 has passed. 17 videos, E2–E4 green. |
| 2026-12-23 | CR-4: track tripleS's new unit Aura, found by the title sweep | Seven real uploads added first (recall fell to 0.963, four launches missed), then the config and contracts changed. E1 back to 1.000 on 688 labeled rows. |
