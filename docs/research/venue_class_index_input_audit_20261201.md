# Class/index input audit — 2026-12-01

Read-only follow-up to the venue-class research. No scoring, rank, model, or production-branch changes.

## Dataset

- Original archive: `20261126.zip`, 2026-11-25 through 2026-11-30; six daily `*_all.keiba` snapshots, research export duplicates excluded.
- Additional: `2026-12-01_NAR_大井.keiba` and `2026-12-01_NAR_水沢.keiba`.
- Deduplicated by race_id: 294 races, 3,415 horse entries (JRA 48 / 690; NAR 246 / 2,725).
- All examined original daily snapshots have empty embedded result_file.results. No outcome calibration is claimed.
- Counts below are horse-history observations, not unique historical races.

## Observed data defects and parsing gaps

| Check | Count | Interpretation |
|---|---:|---|
| Tokai exact numbered class title (A/B/C + one or two digits, optional 組) in overall_table.records._past_runs | 542 | Venue must be retained |
| Two-digit Tokai group truncated to first digit in legacy class_label | 253 | 46.7%; retain exact source title |
| Kanazawa compact class titles matching A/B/C + tier 1/2 + 1–2 digits | 324 | Existing conservative parser rejects these; require explicit class source before resolving |
| Oi compact titles starting A/B/C + numeric tier + digit | 60 | Do not guess segmentation |
| JRA named past race with explicit trailing class/grade token in mobile_snapshot.horses.recent_races | 598 | Current exact-label parser cannot directly parse named title; verify source and safely separate terminal token |
| JRA-venue past runs with both ISO race_date and MM/DD previous_date in overall_table.records._past_runs | 348 | Compare month/day before trusting date |
| Month/day disagreement among those JRA-venue rows | 344 | 98.9%; likely legacy date construction from JRA race identifier; verify against dated source |

Examples of dates (ISO vs saved month/day):
- 函館 202602010706: 2026-01-07 vs 07/04
- 函館 202602011105: 2026-01-11 vs 07/18
- 札幌 202601020403: 2026-02-04 vs 08/30

The JRA race identifier is not a YYYYMMDD date; do not construct dates by slicing it. Do not repair dates by guessing the year. Use dated newspaper/history or official race record, preserve original values and provenance, and quarantine conflicts.

Examples of JRA explicit trailing class tokens: 忘れな草賞 L, 香嵐渓特別 1勝, 土湯温泉特別 1勝, 三春駒特別 1勝. Avoid inferring a class from the sponsor/race title alone. Separate age-limited, mixed-class and graded races.

## Next acceptance gates

1. Confirm source date and class from saved HTML or official records; retain unresolved/conflicting observations as unknown.
2. Validate group parsing per venue, including historical rule changes. Never interpret all compact labels as a single universal ordinal.
3. Join independently verified results by race and horse identity before fitting a class/index relationship. Ensure every feature is strictly pre-race, and use chronological holdout without duplicate races.
4. Compare baseline and class context in shadow mode; no manual universal class bonus, no automatic rank change. Preserve existing independent AI and SABCD.
5. Both research branches diverge from main; reconcile main changes and run regression tests before any production merge.

These are input-quality audit findings, not evidence that class adjustment improves accuracy.
