# 2026-12-15 condition score research — not approved for production

13 saved .keiba archives were joined to previously collected result data by race ID. 599 unique races, 7,009 registered runners; 97 races without a valid podium omitted. Sources: 83 result packets (922 rows), 190 prior name-matched races (2,226 rows), 326 prior podium-number-only races (3,861 rows). Only 2,043 rows have a numeric finish. These are not freshly independently verified official results. Same-day timestamp checks were date-only. Scratch handling, complete starters, exact off times, and upstream ability feature lineage remain to audit.

Training: Oct 17–Nov 18, 390 races (JRA 117, NAR 273). Evaluation: Nov 28–Dec 13, 209 races (JRA 98, NAR 111). Existing score was trained through Dec 13, so comparison is retrospective, not a symmetric untouched test. StandardScaler + L2 logistic regression C=.1 fitted only on training data. Condition form is a fixed trial prior: sum(top3-.3)/(n+3). No fixed score clipping. Missing values contribute neutral zero; this is not calibrated uncertainty. No direct win, odds, official rank or independent AI input.

Top-three ranking contains at least two actual podium runners:
- JRA: existing 41/98, ability 34/98, ability+condition 34/98, class/last finish extension 39/98.
- NAR: existing 68/111, ability 69/111, ability+condition 72/111, class/last finish/previous venue extension 70/111.
- NAR condition vs existing: +3.6 percentage points; exploratory race-level paired bootstrap 95% interval -4.5 to +11.7 pp. No statistically established improvement; selection after evaluation requires new prospective validation.
- NAR condition 0 captured: 5/111 vs 7/111. Median top-two score gap 13.1 vs 12.5; 20+ gap 36 vs 32. Removing win input does not guarantee smaller gaps.
- Class/transfer model not selected. Previous venue is not proof of transfer. Crude class parsing and class cross-system equivalence need further validation. Running-style and closing-speed features not yet fitted.

Research module reproduces 111 evaluation races / 1,138 NAR runner scores, maximum absolute difference 2.85e-14 points in local parity test; modifying win, odds, rank and independent win/place does not change output on tested race. No live prediction path imports this module. Do not merge as replacement score without full official results, independent prospective evaluation and regression checks on both clients. No artificial score compression.

Next gate: use untouched dates after Dec 15 and match all starters and results, compare by race/date, check performance and gap reliability, exclude cancelled runners, audit source feature lineage, freeze parameters before validation. JRA current model remains unchanged. No betting or purchasing recommendation.
