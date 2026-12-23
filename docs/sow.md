# Statement of Work: Comeback Thermometer v2

**Client:** Lumen Music MX, marketing team (fictional). **Provider:** the data engineering team that answered the [RFP](rfp.md). **Starts:** 30 November 2026.

## 1. Approach
YouTube and Last.fm only return totals as of today, and no source publishes how a video grew. The provider will therefore build a daily batch pipeline in the client's AWS account. It takes a snapshot of every counter each day, keeps the raw responses, validates each record against a data contract, and computes views at day 1, 7 and 28 from those snapshots. A dated export of the results feeds a static bilingual site.

**The work starts with the acceptance test, not the code.** In week 0 the provider writes the [eval suite](evals.md): each acceptance criterion in the RFP becomes a measurable behavior, with a threshold, its failure modes, and a golden dataset that includes adversarial cases. The client signs off the thresholds and datasets before any production code is written. From then on, a deliverable is accepted when its evals pass, and nothing is deployed while one fails. The design decisions are recorded in [docs/adr](adr/).

The sources are the three in the RFP's [Data available](rfp.md#data-available). Known limits: Last.fm users are mostly Western, and Last.fm credits tripleS's units to tripleS; some MusicBrainz dates have only the year.

## 2. Deliverables and acceptance
| # | Deliverable | Accepted when |
| --- | --- | --- |
| 0 | Eval suite | The client signs off the thresholds and golden datasets in [evals.md](evals.md), before any production code |
| 1 | Daily ingestion | E1 and E5 pass; seven consecutive daily runs succeed; a forced failure sends the alert email |
| 2 | Gold tables | E2, E3 and E4 pass in Athena with the production SQL |
| 3 | Dated export | E6's export checks pass; one command copies the latest export into `site/data/` |
| 4 | Public site | E6 passes, and the client confirms every [acceptance criterion](rfp.md#acceptance-criteria) on the site |
| 5 | Handover | The README, ADRs, eval suite and this SOW let the client's team deploy from scratch, and `scripts/deploy.sh` refuses to deploy when an eval fails |
| 6 | Executive presentation | Twenty minutes with the client, followed by questions; the slides go in `docs/presentation.pdf` |

## 3. Milestones
| Week | Milestone |
| --- | --- |
| 0 | Eval suite signed off (deliverable 0); golden datasets in the repo; every eval fails because nothing is built |
| 1 | Ingestion and gold tables turn E1–E5 green (deliverables 1 and 2) |
| 2 | Export and site turn E6 green (deliverables 3 and 4) |
| 2 to 6 | The pipeline runs daily; the weekly sweep sends new titles for review; the first launch measured from day 1 is reviewed with the client |
| 6 | Handover and presentation (deliverables 5 and 6) |

## 4. Responsibilities
- **Client:** provides one AWS account and the YouTube and Last.fm API keys, confirms the alert email, signs off the eval suite, labels the new titles the weekly sweep finds, and reviews each deliverable within three working days.
- **Provider:** writes the eval suite, then builds, tests and documents the pipeline and the site until the suite passes. The provider also reports any failure that is not resolved the same day.

## 5. Assumptions
- Official music videos are uploaded to the channels listed in [`src/config/artists.json`](../src/config/artists.json).
- A music video's publish time is the start of its comeback (day 0), counted in UTC calendar days.
- The client accepts that launches released before the first snapshot cannot be ranked.
- v2 starts from a read-only copy of v1's raw snapshots (bronze), so it keeps v1's history without touching v1.

## 6. Risks
| Risk | Mitigation |
| --- | --- |
| No history before the first snapshot | Older launches are shown but labelled as not comparable (E3) |
| A missed day cannot be recovered later | Each source runs independently, and a failure alerts the client the same day (E5) |
| A channel changes its title format and an MV is missed | E1's golden set covers known formats; the weekly sweep sends new ones for review |
| The eval suite falls behind the system and gives false confidence | A change request starts with its eval cases; a test fails if an acceptance criterion has no eval |
| A source changes, rate-limits or drops its API | Contracts and the quality gate stop bad data before it reaches gold. Only YouTube, which answers the question, can stop the run; a Last.fm or MusicBrainz failure is reported and the run continues (E5). MusicBrainz answered 503 on 18 and 20–23 Dec 2026 |
| YouTube's [Developer Policies](https://developers.google.com/youtube/terms/developer-policies) (III.E.4) forbid keeping statistics fetched with an API key for more than 30 days, and forbid derived metrics; this design keeps daily view counts and ranks them | This is a breach, and non-commercial use does not exempt it. The project owner accepted the risk on 2026-11-25 for this course project, and the site discloses it. The likely consequence is a warning or a suspended API key. If YouTube objects, YouTube statistics are deleted from bronze, silver and gold and the site drops its view counts. A commercial client cannot accept this risk: it needs YouTube's written approval, or it keeps 30 days of statistics and loses comparisons with older launches |
| Since 1 Dec 2026 Last.fm's API needs a paid Pro account: every free-key call returns 403, error 33, "Pro Required" | Materialised on 1 Dec 2026. Last.fm is context, not the question, so its failure no longer stops the run (CR-3). Its figures stay at 30 Nov 2026 and the site dates them. Restoring them needs Last.fm Pro, which breaks the zero-cost constraint |
| Last.fm's [API terms](https://www.last.fm/api/tos) allow non-commercial use only and require attribution | The site credits "Powered by AudioScrobbler" and links each artist to its Last.fm page; a commercial client needs a separate Last.fm agreement |

## 7. Cost
No fixed cost. Athena bills per query with a 10 MB minimum: about USD 0.01 a month for the daily run, plus about USD 0.0005 for each eval run, all covered by free-tier credits, so the out-of-pocket cost is zero. Every other service stays inside the free tier. A budget alert, net of credits, emails the client at the first cent actually spent. This course project carries no fee. In a commercial SOW, each milestone would have a price, paid when it is accepted.

## 8. Change control
Any change in scope is written down as a change request, estimated, and approved by the client before work starts. Its first step is adding the eval cases that define it, so the suite fails until the change is done. v2's baseline already includes v1's two change requests: MISAMO, the TWICE soloists and Japanese releases (CR-1), and tripleS's units (CR-2). Changes since:

| # | Date | Change | Effect |
| --- | --- | --- | --- |
| CR-3 | 2026-12-01 | Last.fm's API became paid-only | A Last.fm failure alerts but no longer stops the run; Last.fm figures stay at 30 Nov 2026 |
| CR-4 | 2026-12-23 | Add tripleS's new unit Aura | Tracked from the 24 Dec 2026 run. "Dream Drip" (11 Dec) is shown but not ranked, because its first days were not recorded; Last.fm skipped |

## 9. Out of scope
Everything listed under "Out of scope" in the [RFP](rfp.md).
