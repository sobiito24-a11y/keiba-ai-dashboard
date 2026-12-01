# Unified residual experiment 2026-12-01

Research only. Reuse the 401-race / 4,742-horse audited extract from the preceding empirical report; source completeness and historical reuse limitations remain. No production score changes. A fixed offset logit with ridge 40 and prespecified feature scales, no hyperparameter search in this run. Inputs are ability_z, course_top, course_start, history_known, class_delta, group_delta, class_rel_index, class_level_index and their missing flags. Fit on all earlier dates only; JRA first 2 dates and NAR first 3 dates are warmup. Full races with exactly three positive labels and more than three starters only. Common logit shift solves sum(p)=3; not a claim of calibration. Compare with coherent baseline to isolate added information.

|mode|model|races|horses|Brier|logloss|top1|top3 capture|top5 capture|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|JRA|baseline|61|877|.149898|.465537|.4426|.3934|.6120|
|JRA|coherent baseline|61|877|.147996|.459696|.4426|.3934|.6120|
|JRA|unified offset|61|877|.149654|.464070|.4590|.4098|.6120|
|JRA|unified coherent|61|877|.147784|.458915|.4590|.4098|.6120|
|NAR|baseline|184|2005|.160692|.491122|.6793|.5543|.7500|
|NAR|coherent baseline|184|2005|.158835|.485671|.6793|.5543|.7500|
|NAR|unified offset|184|2005|.159610|.487549|.6957|.5562|.7428|
|NAR|unified coherent|184|2005|.157368|.481685|.6957|.5562|.7428|

For the same later NAR dates as the previous report (11/18,25: 62R /692), baseline vs coherent baseline vs unified coherent Brier .169019/.167641/.167112; top3 .4892/.4892/.5054, top5 .6774/.6774/.6935. Paired race bootstrap 5000 resamples, unified coherent minus coherent baseline Brier: JRA -.000211 (95% interval -.000718,+.000299); NAR later -.000530 (-.002423,+.001460). Dates are previously inspected; intervals ignore meeting/date clustering. Therefore cannot conclude independent future benefit. Do not deploy new weights or alter saved ratings, class thresholds, buy logic. Need frozen prospective trial with verified features, complete field and actual finishes, including class label coverage improvements. Class features remain limited in this archive; no new per-venue class reference table has been trained. Run using python scripts/unified_residual_research.py verified.csv metrics.csv rows.csv (requires pandas, numpy, scipy); the input audit is external and not implemented by this trainer.
