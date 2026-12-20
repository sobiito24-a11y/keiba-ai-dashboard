# 7-way pre-start probability research (2026-12-20)

This is a shadow-only experiment, not a production probability or ticket model.
The existing five-way axis trial, production win probability, score/rank/marks
and sorting are unchanged.

- Frozen methods: original, calibration, pickup, development, weight,
  growth_near, combined. JRA/NAR and win/place coefficients are separate.
- Frozen historical features: saved development formal_candidate/selected_check,
  development_plus/caution lists, load change (negative, <= -2, unknown), weight
  drop with predicted corner4 <= 4, recent 3 indices increasing, same-surface
  +/-200m (excluding exact distance) recent podium, and same jockey.
- The separate win_evidence_display_v1 record uses the current view's existing
  select_indices and the 4-corner comparison group's cards. It is a candidate
  projection, not a user click log or evidence that the user opened a tab.
  It includes actual displayed weight/corner, identities and the matching
  independent input hash. These current UI facts are NOT substituted into
  coefficients fitted on historical definitions.
- Dashboard: per-race generation in batch, embedded win_evidence_shadow_v1 in
  .keiba; CLI separately persists first same-day / previous-day JSON in
  win_evidence_trial/. Display observation is recorded when the normal view
  is visited before post and the matching research record exists.
- Mobile: first capture at prediction export construction, included in the
  prediction ZIP JSON when downloaded; UI observation is separate. Neither
  server-session state nor a ready record alone proves durable storage.
- Fail closed on invalid input hash, incomplete identity, withdrawal,
  result data, missing valid pre-start timestamps or after post. At least
  4 runners. Existing records are preserved. No results or odds used for
  scoring. Post-race archives are not prospective records.
- algorithm.py preserves frozen research extraction and formula, with the
  CLI removed and import adapted. validation.py is the exact frozen input
  checker. The historical model's historical_only flag describes its
  training evidence, not whether a new forecast was produced before post.
  All fixed dependencies have SHA-256 checks.

## Comparison before integration

Original research: 420 races / 4,733 horses, 371 known unique winners.
Temporal holdout after 12/13: 28 JRA and 154 NAR races; 1,937 horses, all
unique winners. Residual fit uses earlier races; original model's training
overlap is not excluded. This is retrospective comparison, not independent
future proof. Adapter replay of the 182 races reproduced all 23,244 stored
non-original probabilities (win/place x 6 methods) to within 4.45e-16;
the original is returned unchanged.

| Method | JRA top win (28) | NAR top win (154) | JRA top place (28)* | NAR top place (154)* |
|---|---:|---:|---:|---:|
| original |6|65|13|120|
| calibration |6|65|13|120|
| pickup |6|65|13|120|
| development |6|66|13|120|
| weight |6|65|13|120|
| growth_near |7|63|15|118|
| combined |7|63|13|117|

*Top horse by place probability, actually in top 3.

Win log loss original / combined: JRA 2.1984 / 2.1362; NAR 1.7194 / 1.7135.
No method is sufficiently robust for a live replacement. Keep separate
JRA/NAR prospective cohorts and compare on 150-race interim / 300-race
review: top win/place, log loss, Brier, top3 capture and all-three-in-top5.
Only genuinely pre-start preserved records count; duplicate races and late
or retrospective captures do not. No production replacement based on one race.
