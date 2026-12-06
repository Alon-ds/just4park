# Journey prediction feature and evaluation review — 2026-12-06

## Evidence boundary

No feature collector, training job, or real-data model was enabled or changed during this review. The fresh local audit has seven UTC dates, 57.3% lot-hour slot coverage, a maximum per-lot observation gap of about 30.5 hours, and 39/94 facilities without a usable status. The release gate fails its 28-day and 70% coverage requirements. Candidate predictions therefore remain unavailable in production mode; only explicitly labeled development fixtures produce synthetic probabilities.

The earlier prediction-engine audit identified three known research defects to re-check before any tournament: permanently unknown lots were not filtered in the research tournament, weekday coverage was not included as a release condition, and float hour features were used as grouping keys. This branch does not change those research/training paths. The real model comparison and metric values below are consequently **not run**; do not treat synthetic metrics as evidence for a live model.

## Feature availability at prediction issue time

| Feature | Candidate source | Point-in-time rule | Status / limitation |
| --- | --- | --- | --- |
| Time of day, Israeli weekday/weekend, DST | `Asia/Jerusalem` and the requested issue timestamp | Derive from the issue time, never the target observation timestamp. Friday/Saturday must be separate from Sunday–Thursday. | Deterministic and available; data is too short to learn stable weekly effects. |
| Nearby parking pressure | Existing live snapshots for nearby lots | Use only snapshots observed at or before issue time; include observation age and missingness. | Available in local tables, but snapshot duplicates and collection gaps require deduplication and freshness checks. Do not infer pressure from stale or unknown lots. |
| Holidays | Official Israel Civil Service calendar PDF; a separately maintained calendar may be needed for religious/community observances | Publish dates ahead of time and version each calendar used by a model. | Official calendar documents work schedules and selected observances, not a complete public-parking demand taxonomy. Do not infer a parking effect from its labels. |
| Rain and temperature observations | Israel Meteorological Service (IMS) observation API | Join only observations published by issue time; preserve station, timestamp, and timezone. | IMS documents API-token access, terms of use, and station-based observations. Token/terms are prerequisites. |
| Weather forecast | IMS forecast product/API, if its licensed endpoint and issue timestamps are confirmed | Use the forecast vintage available at issue time; never join later revised forecasts. | Not verified as a usable licensed machine endpoint in this task; do not substitute future realized weather. |
| Theatre, concert, sport events | Venue calendars or verified event feeds | Event records must have been published by issue time, with event start/end and location. | No stable open feed was verified for Habima/Cameri or all city venues. Existing audit found venue HTML, not a verified JSON event API. |
| Road closures and demonstrations | City/police/transport authority incident feeds | Use only notices published before issue time, retaining start/end and affected geometry. | No authoritative, complete, machine-readable source was verified in this task. Do not treat absence of a feed item as evidence of no disruption. |

## Evaluation design before implementation

1. Deduplicate observations on the provider event identity and preserve both `observed_at` and `fetched_at`. Use `observed_at` for availability labels and freshness; exclude duplicate rows from sample counts.
2. Build labels only from known live availability. Keep UNKNOWN and operational CLOSED separate from binary available/unavailable targets. Exclude permanently unknown facilities from supervised training and report their coverage separately.
3. Create chronological, non-overlapping train / calibration / test windows by time, not random rows. Fit scalers, imputers, feature selection, and calibration on training/calibration windows only. No target-window feature may include a snapshot or contextual record published after issue time.
4. Evaluate irregular observation intervals explicitly. Report each prediction horizon's label delay, per-lot gap distribution, stale fraction, and coverage; don't let repeated polling duplicates make the sample count look larger.
5. Compare persistence, seasonal mean, Markov, Logistic Regression, Random Forest, and gradient boosting on the same chronological windows and eligible lots.
6. Report Brier score, log loss, PR-AUC, reliability/calibration curves, and confidence intervals. Stratify by horizon, weekday, hour, and lot. Compare calibration only on held-out calibration data and preserve a final untouched test period.
7. Require a persistence baseline and adequate coverage before an advanced model can be considered. A model that improves scores only on synthetic samples is not a release candidate.

## Verified sources

- The [IMS observation-data API](https://ims.gov.il/en/ObservationDataAPI) documents station/channel/time-range queries, an API token, terms-of-use acceptance, and observation timestamps represented in Israel winter time (UTC+2). Normalize with a tested source-specific timezone rule; do not trust a hard-coded UTC+2 conversion through summer time.
- The [Israel Civil Service 2026 calendar](https://www.gov.il/BlobFolder/policy/calendar_2026/he/calendar_2026.pdf) provides an official work schedule and selected dates. It is not a general event-demand feed.
- The existing repository audit [prediction-engine-audit-2026-12-02.md](../audits/prediction-engine-audit-2026-12-02.md) documents previously verified occupancy-layer semantics and model-study risks.
- The fresh [local-data-audit-2026-12-06.md](../audits/local-data-audit-2026-12-06.md) is the current dataset quality evidence.

## Decision

Implement deterministic calendar features and point-in-time database validation only after fixing the known research defects and defining label semantics. Keep IMS, holiday, event, closure, and demonstration features out of the serving model until terms, access, publication timestamps, retention, and coverage are verified. No real metrics are reported because no compliant real-data tournament was run.
