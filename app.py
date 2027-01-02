from __future__ import annotations

import html
import json
import re
import traceback
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping
from urllib.parse import parse_qs, urlparse

import pandas as pd
import requests
import streamlit as st

from core.audit_features import (
    audit_table_to_csv_bytes,
    audit_table_to_json_bytes,
    audit_table_to_markdown,
    build_audit_export_table,
)
from core.ability_watch import attach_ability_watch_columns
from core.betting_recommendation import (
    LAST_MATCH_AUDIT,
    BettingRecommendation,
    adoption_map_from_recommendations,
    build_betting_recommendations,
)
from core.condition_fit import condition_fit_badge_text, resolved_condition_fit
from core.course_materials import four_corner_rates_display
from core.jra_purchase_navigator import build_jra_purchase_navigation
from core.position_signals import nar_position_reference
from core.nar_recent_form_reference import evaluate_nar_rows
from core.condition_support import condition_support_text, condition_support_html
from core.jra_display_mark import jra_display_mark_from_row
from core.jra_purchase_navigation_ui import jra_purchase_navigation_html
from core.jra_win_probability import probability_text, JRA_WIN_PROB_LABEL
from core.nar_win_probability import nar_probability_text, NAR_WINPROB_LABEL
from core.horse_card_evaluation import card_evaluation_html
from core.supplementary_assessment import annotate as annotate_supplementary
from core.material_display import material_map
from core.jra_rank_display import official_jra_result_rows, official_jra_display_rows, official_jra_sort_key, official_jra_text, official_jra_values
from core.prediction_table_ui import prediction_table_records, prediction_table_html, horse_key, jockey_place_text, recent_condition_stars, recommended_cards_html, sex_age_text, load_weight_text, netkeiba_position_text, display_index_rows, index_badges_html, supplementary_card_html, jockey_text
from core.investment_decision import (
    InvestmentDecision,
    build_investment_decision,
    confidence_label,
)
from core.purchase_conditions import build_purchase_condition_recommendations, horse_no
from core.research_bets import build_research_bet
from core.shadow_ver3 import evaluate_shadow_race as evaluate_shadow_ver3_race
from core.html_classifier import (
    DISPLAY_ORDER,
    classify_html,
    classify_many,
    kind_label,
    required_kinds,
    validate_upload_bundle,
)
from core.models import ClassifiedHtml, PredictionResult, RaceMode, UploadBundleValidation
from core.market_compare import (
    build_race_summary as build_market_race_summary,
    freeze_market_prediction,
    price_band_rows,
    race_pace_snapshot,
)
from core.nar_ability_rank import canonical_nar_ability_rank
from core.nar_condition_rescue import build_nar_condition_rescue
from core.nar_race_diagnostics import (
    build_full_field_comparison,
    build_nar_full_field_comparison,
    build_nar_race_diagnostics,
    category_reason,
    comparison_position_icon,
    diagnostic_line,
    position_group_label,
    validate_v1_consistency,
)
from core.nar_json_input import (
    NarJsonDataError,
    NarJsonPredictionInput,
    build_nar_prediction_inputs_from_uploads,
)
from core.prediction_input import predict_from_html_inputs
from core.prediction_history import (
    prediction_zip_bytes,
    prediction_zip_filename,
    save_prediction_history,
)
from core.practical_validation import (
    freeze_practical_prediction,
    practical_validation_summary,
    settle_practical_result,
)
from core.recent_races import (
    recent_races_detail_text as rich_recent_races_detail_text,
    recent_races_summary_text,
)
from core.star_trace import log_star_trace, star_trace_row
from core.value_support import (
    VALUE_FIELD_NAMES,
    attach_value_signals,
    course_material_display,
    current_mark_reference,
    stable_comment_display,
    training_display,
    value_reference_rows,
)
from core.version import APP_VERSION
from core.ver4_engine import prediction_logic_version as normalize_prediction_logic_version
from render.mobile_png import MobilePngRenderError, render_mobile_png


st.set_page_config(
    page_title="Keiba AI Dashboard",
    page_icon="🏇",
    layout="wide",
    initial_sidebar_state="collapsed",
)


MOBILE_CSS = """
<style>
  .block-container {
    max-width: 560px;
    padding: 1.2rem 0.9rem 2.5rem;
  }
  h1 {
    font-size: 1.55rem !important;
    line-height: 1.25 !important;
    margin-bottom: 0.35rem !important;
  }
  h2, h3 {
    letter-spacing: 0 !important;
  }
  .ka-muted {
    color: #687385;
    font-size: 0.92rem;
  }
  .ka-card {
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    padding: 0.85rem 0.9rem;
    margin: 0.65rem 0;
    background: #ffffff;
  }
  .ka-ok {
    color: #067647;
    font-weight: 700;
  }
  .ka-ng {
    color: #b42318;
    font-weight: 700;
  }
  .ka-file {
    color: #344054;
    font-size: 0.9rem;
    overflow-wrap: anywhere;
  }
  .ka-section {
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    padding: 0.8rem 0.85rem;
    margin: 0.55rem 0 1rem;
    background: #ffffff;
    white-space: pre-wrap;
    line-height: 1.6;
    overflow-wrap: anywhere;
  }
  .ka-dashboard-card {
    border: 1px solid #e4e7ec;
    border-radius: 10px;
    padding: 0.85rem 0.9rem;
    margin: 0.55rem 0 0.9rem;
    background: linear-gradient(180deg, #ffffff 0%, #fbfcfe 100%);
    box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
  }
  .ka-dashboard-title {
    font-size: 0.78rem;
    color: #667085;
    font-weight: 700;
    letter-spacing: 0 !important;
    margin-bottom: 0.25rem;
  }
  .ka-dashboard-value {
    font-size: 1.1rem;
    color: #101828;
    font-weight: 800;
    margin-bottom: 0.2rem;
  }
  .ka-chip {
    display: inline-block;
    border-radius: 999px;
    padding: 0.16rem 0.48rem;
    margin: 0.08rem 0.18rem 0.08rem 0;
    font-size: 0.78rem;
    font-weight: 700;
    border: 1px solid #d0d5dd;
    color: #344054;
    background: #f9fafb;
  }
  .ka-chip.ss { background: #fff1f3; border-color: #fecdd6; color: #b42318; }
  .ka-chip.a { background: #fff7ed; border-color: #fed7aa; color: #b45309; }
  .ka-chip.b { background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8; }
  .ka-chip.c { background: #f0fdf4; border-color: #bbf7d0; color: #15803d; }
  .ka-chip.z { background: #f2f4f7; border-color: #d0d5dd; color: #667085; }
  .ka-power-group {
    border: 1px solid #e5e7eb;
    border-radius: 10px;
    padding: 0.75rem;
    margin: 0.55rem 0;
    background: #ffffff;
  }
  .ka-power-row {
    padding: 0.28rem 0;
    border-top: 1px solid #f2f4f7;
    font-size: 0.9rem;
    line-height: 1.45;
  }
  .ka-power-row:first-of-type { border-top: none; }
  .ka-horse-card details summary {
    cursor: pointer;
    list-style: none;
  }
  .ka-horse-card details summary::-webkit-details-marker {
    display: none;
  }
  .ka-horse-title-line {
    display: flex;
    gap: 0.35rem;
    align-items: baseline;
    flex-wrap: wrap;
    font-weight: 800;
    color: #101828;
  }
  .ka-horse-quick {
    margin-top: 0.35rem;
    color: #344054;
    font-size: 0.92rem;
    line-height: 1.55;
  }
  .ka-ability-wrap {
    margin-top: 0.5rem;
  }
  .ka-ability-head {
    display: flex;
    justify-content: space-between;
    gap: 0.75rem;
    color: #344054;
    font-size: 0.84rem;
    font-weight: 800;
  }
  .ka-ability-track {
    width: 100%;
    height: 9px;
    margin-top: 0.2rem;
    border-radius: 999px;
    overflow: hidden;
    background: #eef2f6;
  }
  .ka-ability-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #3563e9 0%, #4ea1ff 100%);
  }
  .ka-material-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 0.24rem;
    margin-top: 0.45rem;
  }
  .ka-material-badge {
    display: inline-flex;
    align-items: center;
    border-radius: 999px;
    padding: 0.1rem 0.42rem;
    font-size: 0.76rem;
    font-weight: 800;
    border: 1px solid #d0d5dd;
    color: #475467;
    background: #f9fafb;
    white-space: nowrap;
  }
  .ka-material-badge.plus { color: #047857; background: #ecfdf3; border-color: #abefc6; }
  .ka-material-badge.minus { color: #b42318; background: #fff1f3; border-color: #fecdd6; }
  .ka-material-badge.info { color: #175cd3; background: #eff8ff; border-color: #b2ddff; }
  .ka-material-badge.neutral { color: #475467; background: #f9fafb; border-color: #d0d5dd; }
  .ka-horse-detail {
    margin-top: 0.65rem;
    padding-top: 0.55rem;
    border-top: 1px solid #eef2f6;
    color: #344054;
    font-size: 0.9rem;
    line-height: 1.55;
  }
  .ka-horse-card {
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    padding: 0.75rem 0.8rem;
    margin: 0.55rem 0;
    background: #ffffff;
    line-height: 1.55;
  }
  .ka-horse-card.watch {
    border-left: 4px solid #6f98c5;
    background: #f8fbff;
  }
  .ka-horse-title {
    font-weight: 700;
    margin-bottom: 0.35rem;
    color: #172033;
  }
  .ka-horse-meta {
    color: #344054;
    font-size: 0.92rem;
  }
  .ka-note {
    color: #344054;
    font-size: 0.92rem;
    line-height: 1.55;
  }
  .ka-market-band {
    display: grid;
    grid-template-columns: 2.4rem 1fr;
    gap: 0.55rem;
    align-items: start;
    border-top: 1px solid #eef2f6;
    padding: 0.5rem 0;
  }
  .ka-market-band:first-child { border-top: none; }
  .ka-market-band-label {
    font-weight: 900;
    color: #101828;
    font-size: 1rem;
  }
  .ka-market-price {
    display: inline-block;
    margin: 0 0.35rem 0.25rem 0;
    font-weight: 800;
    color: #1d2939;
    white-space: nowrap;
  }
  .ka-market-fair { color: #667085; font-weight: 500; font-size: 0.78rem; }
  .ka-market-card-title { font-size: 1rem; font-weight: 900; color: #101828; }
  .ka-market-card-line { color: #344054; font-size: 0.88rem; line-height: 1.55; }
  .ka-market-plus { color: #047857; }
  .ka-market-minus { color: #b42318; }
  .ka-nar-diagnostic-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 0.55rem;
    margin: 0.55rem 0 0.9rem;
  }
  .ka-nar-diagnostic-card {
    border: 1px solid #e4e7ec;
    border-radius: 10px;
    padding: 0.7rem 0.75rem;
    background: #ffffff;
    min-height: 100%;
  }
  .ka-nar-diagnostic-card.win { border-color: #fed7aa; background: #fffbeb; }
  .ka-nar-diagnostic-card.partner { border-color: #bbf7d0; background: #f0fdf4; }
  .ka-nar-diagnostic-card.pace { border-color: #b2ddff; background: #eff8ff; }
  .ka-nar-diagnostic-card.outside { border-color: #fed7aa; background: #fff7ed; }
  .ka-nar-diagnostic-card.insufficient { border-color: #d9d6fe; background: #f4f3ff; }
  .ka-nar-diagnostic-title {
    font-weight: 900;
    color: #101828;
    font-size: 0.92rem;
    margin-bottom: 0.35rem;
  }
  .ka-nar-diagnostic-item {
    border-top: 1px solid rgba(16,24,40,0.08);
    padding: 0.34rem 0;
    color: #344054;
    font-size: 0.86rem;
    line-height: 1.45;
  }
  .ka-nar-diagnostic-item:first-of-type { border-top: none; }
  .ka-position-stage {
    border: 1px solid #e4e7ec;
    border-radius: 10px;
    padding: 0.7rem 0.75rem;
    margin: 0.35rem 0;
    background: #ffffff;
  }
  .ka-position-line {
    display: grid;
    grid-template-columns: 2.8rem 1fr;
    gap: 0.35rem;
    align-items: start;
    font-size: 0.86rem;
    color: #344054;
    padding: 0.12rem 0;
  }
  .ka-horse-pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 1.55rem;
    height: 1.55rem;
    border-radius: 999px;
    margin: 0 0.16rem 0.16rem 0;
    background: #f2f4f7;
    color: #344054;
    font-weight: 900;
    font-size: 0.78rem;
  }
  .ka-summary-grid,
  .ka-recommend-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
    gap: 0.45rem;
    margin: 0.45rem 0 0.7rem;
  }
  .ka-summary-card,
  .ka-recommend-card {
    border: 1px solid #e4e7ec;
    border-radius: 8px;
    background: #ffffff;
    padding: 0.55rem 0.6rem;
  }
  .ka-summary-title {
    font-size: 0.78rem;
    color: #667085;
    font-weight: 800;
  }
  .ka-summary-value {
    color: #101828;
    font-weight: 900;
    margin-top: 0.15rem;
    font-size: 0.9rem;
    line-height: 1.35;
  }
  .ka-comparison-scroll {
    overflow-x: auto;
    overflow-y: visible;
    -webkit-overflow-scrolling: touch;
    margin: 0.45rem 0 1rem;
    border: 1px solid #e4e7ec;
    border-radius: 10px;
    background: #ffffff;
  }
  .ka-comparison-table {
    border-collapse: separate;
    border-spacing: 0;
    min-width: 760px;
    width: max-content;
    font-size: 0.82rem;
    line-height: 1.35;
  }
  .ka-comparison-table th,
  .ka-comparison-table td {
    border-right: 1px solid #eef2f6;
    border-bottom: 1px solid #eef2f6;
    padding: 0.42rem 0.5rem;
    vertical-align: top;
    min-width: 7.2rem;
    color: #344054;
    background: #ffffff;
  }
  .ka-comparison-table th.ka-sticky-metric,
  .ka-comparison-table td.ka-sticky-metric {
    position: sticky;
    left: 0;
    z-index: 3;
    min-width: 7.4rem;
    background: #f8fafc;
    color: #101828;
    font-weight: 900;
  }
  .ka-comparison-table th.ka-sticky-no,
  .ka-comparison-table td.ka-sticky-no,
  .ka-comparison-table th.ka-sticky-name,
  .ka-comparison-table td.ka-sticky-name,
  .ka-comparison-table th.ka-sticky-mark,
  .ka-comparison-table td.ka-sticky-mark {
    position: sticky;
    z-index: 3;
    background: #f8fafc;
    font-weight: 900;
  }
  .ka-comparison-table th.ka-sticky-no,
  .ka-comparison-table td.ka-sticky-no {
    left: 0;
    min-width: 3.4rem;
  }
  .ka-comparison-table th.ka-sticky-name,
  .ka-comparison-table td.ka-sticky-name {
    left: 3.4rem;
    min-width: 8.4rem;
  }
  .ka-comparison-table th.ka-sticky-mark,
  .ka-comparison-table td.ka-sticky-mark {
    left: 11.8rem;
    min-width: 3.4rem;
  }
  .ka-comparison-table thead th {
    position: sticky;
    top: 0;
    z-index: 2;
    background: #f8fafc;
    color: #101828;
    font-weight: 900;
  }
  .ka-comparison-table th:first-child,
  .ka-comparison-table td:first-child {
    color: #101828;
  }
  .ka-comparison-table thead th.ka-sticky-no,
  .ka-comparison-table thead th.ka-sticky-name,
  .ka-comparison-table thead th.ka-sticky-mark,
  .ka-comparison-table thead th.ka-sticky-metric { z-index: 5; }
  .ka-comparison-table tbody tr.ka-comparison-sticky-row td {
    position: sticky;
    z-index: 4;
    background: #fff;
    box-shadow: 0 1px 0 #eef2f6;
  }
  .ka-comparison-table tbody tr.ka-comparison-sticky-row td.ka-sticky-metric {
    z-index: 6;
    background: #f8fafc;
  }
  .ka-comparison-table tbody tr.ka-comparison-sticky-1 td { top: 2.75rem; }
  .ka-comparison-table tbody tr.ka-comparison-sticky-2 td { top: 5.35rem; }
  .ka-comparison-cell-front { color: #047857; font-weight: 900; }
  .ka-comparison-cell-back { color: #b42318; font-weight: 800; }
  .ka-comparison-tag {
    display: inline-block;
    border-radius: 999px;
    padding: 0.08rem 0.34rem;
    margin: 0.06rem 0.08rem 0.06rem 0;
    font-size: 0.72rem;
    font-weight: 800;
    white-space: nowrap;
  }
  .ka-comparison-tag.plus {
    color: #047857;
    background: #ecfdf3;
    border: 1px solid #abefc6;
  }
  .ka-comparison-tag.minus {
    color: #b42318;
    background: #fff1f3;
    border: 1px solid #fecdd6;
  }
  .ka-comparison-vs {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    gap: 0.6rem;
    align-items: stretch;
  }
  .ka-comparison-vs-card {
    border: 1px solid #e4e7ec;
    border-radius: 10px;
    padding: 0.65rem 0.7rem;
    background: #ffffff;
    font-size: 0.86rem;
    line-height: 1.45;
  }
  .ka-comparison-vs-mid {
    align-self: center;
    font-weight: 900;
    color: #667085;
  }
  @media (max-width: 640px) {
    .ka-comparison-table {
      min-width: 680px;
      font-size: 0.78rem;
    }
    .ka-comparison-table th,
    .ka-comparison-table td {
      min-width: 6.4rem;
      padding: 0.36rem 0.42rem;
    }
    .ka-comparison-vs {
      grid-template-columns: 1fr;
    }
    .ka-comparison-vs-mid {
      text-align: center;
    }
  }
  div[data-testid="stRadio"] label {
    align-items: flex-start;
  }
</style>
"""


FETCH_TIMEOUT_SECONDS = 20
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
    ),
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}


@dataclass(frozen=True)
class GeneratedHtmlSpec:
    kind: str
    label: str
    url: str
    required: bool = True


class HtmlFetchError(RuntimeError):
    def __init__(self, failures: list[dict[str, str]]) -> None:
        super().__init__("必要HTMLを取得できませんでした。")
        self.failures = failures


def main() -> None:
    st.markdown(MOBILE_CSS, unsafe_allow_html=True)
    from core.game_race_ui import theme_css
    st.markdown(theme_css(), unsafe_allow_html=True)
    # Dashboard orchestration only. Prediction and selected-race rendering use
    # the canonical Mobile functions imported in this module.
    import importlib
    from core import dashboard_application
    # A Streamlit worker can retain imported modules across source deploys.
    # Refresh the display controller once per release, not on every rerun.
    expected = DASHBOARD_DISPLAY_RELEASE
    if getattr(dashboard_application, "RESUME_RELEASE", None) != expected:
        importlib.invalidate_caches()
        from core import dashboard_browser_resume, dashboard_history_batch, research_bundle, nar_hybrid_evaluation
        # Refresh changed API providers before their callers, even before
        # the first race is displayed (saved-file opening happens earlier).
        importlib.reload(research_bundle)
        importlib.reload(nar_hybrid_evaluation)
        importlib.reload(dashboard_browser_resume)
        importlib.reload(dashboard_history_batch)
        # Refresh the private archive provider before its UI on warm deploys.
        # Importing these modules does not open the database or authorize guests.
        for name in ("dashboard_cloud_archive", "dashboard_device_login", "dashboard_cloud_archive_ui", "dashboard_mark_refresh"):
            importlib.reload(importlib.import_module("core." + name))
        for name in ("unified_marks_shadow", "unified_marks_archive", "saved_prediction_prices", "unified_race_decision", "unified_ai_score"):
            importlib.reload(importlib.import_module("core." + name))
        importlib.reload(dashboard_application)
    dashboard_application.render_dashboard(render_colab_style_result, prepare_history_view=prepare_batch_history_view)


def _init_state() -> None:
    st.session_state.setdefault("url_input_key", 0)
    st.session_state.setdefault("uploader_key", 0)
    st.session_state.setdefault("prediction_result", None)
    st.session_state.setdefault("png_bytes", None)
    st.session_state.setdefault("fetch_failures", [])
    st.session_state.setdefault("fetch_race_id", "")
    st.session_state.setdefault("input_signature", "")
    st.session_state.setdefault("prediction_logic_version", "v3")


def render_nar_json_flow() -> None:
    st.subheader("地方データ追加")
    st.caption("iPhoneショートカットで保存した3ファイルをまとめて選択してください。")
    st.caption("出走表ページ → JSON（または競馬新聞HTML） / タイム指数ページ → JSON / コース分析の脚質ページ → HTMLまたはJSON")
    uploaded_files = st.file_uploader(
        "iPhoneショートカットで保存した地方競馬ファイルを選択",
        type=["json", "html"],
        accept_multiple_files=True,
        help="ファイル名や拡張子ではなく、中身で自動判定します。entry JSONが無い場合は地方競馬新聞HTMLから出走表相当データを生成します。",
        key=f"nar_json_upload_{st.session_state.uploader_key}",
    )

    package: NarJsonPredictionInput | None = None
    current_input_signature = "nar:json"
    if uploaded_files:
        current_input_signature += ":" + "|".join(
            f"{file.name}:{getattr(file, 'size', 0)}" for file in uploaded_files
        )
    if st.session_state.input_signature != current_input_signature:
        clear_prediction_state()
        st.session_state.input_signature = current_input_signature

    st.subheader("認識結果")
    if not uploaded_files:
        st.info("出走表JSONまたは競馬新聞HTML、タイム指数JSON、コース脚質HTML/JSONを追加してください。")
    else:
        try:
            package = build_nar_prediction_inputs_from_uploads(
                [(file.name, file.getvalue()) for file in uploaded_files]
            )
            render_nar_json_status(package)
        except NarJsonDataError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"地方データ入力の確認中に失敗しました: {exc}")
            with st.expander("開発者向け詳細", expanded=False):
                st.code(traceback.format_exc())

    fallback_selected: dict[str, ClassifiedHtml] = {}
    fallback_grouped: dict[str, list[ClassifiedHtml]] = {}
    fallback_ready = False
    with st.expander("詳細設定：HTMLを直接アップロード", expanded=False):
        st.caption("JSONを作れない場合だけ使用してください。競馬新聞HTML、タイム指数HTML、脚質分析HTMLをまとめて選択します。")
        (
            fallback_selected,
            fallback_grouped,
            has_fallback_uploads,
            fallback_missing,
            fallback_validation,
        ) = render_upload_input(
            "nar",
            key_prefix="nar_json_direct",
        )
        fallback_ready = (
            has_fallback_uploads
            and not fallback_missing
            and fallback_validation.is_valid
            and bool(fallback_selected)
        )
        if fallback_ready:
            st.info("直接アップロードHTMLを使用して予想できます。JSONが揃っている場合はJSONを優先します。")

    st.subheader("予想")
    can_predict = package is not None or fallback_ready
    if st.button("予想する", disabled=not can_predict, type="primary", use_container_width=True, key="predict_nar_json"):
        clear_prediction_state(keep_input=True)
        if package is not None:
            result, png_bytes = run_nar_json_prediction_with_progress(package)
            if result is not None and png_bytes is not None:
                st.session_state.prediction_result = result
                st.session_state.png_bytes = png_bytes
        elif fallback_ready:
            result, png_bytes = run_upload_prediction_with_progress(
                "nar",
                fallback_selected,
                fallback_grouped,
            )
            if result is not None and png_bytes is not None:
                st.session_state.prediction_result = result
                st.session_state.png_bytes = png_bytes

    with st.expander("詳細設定：旧URL入力モード", expanded=False):
        st.caption("通常はJSONアップロード方式を使用してください。URL方式はCloudからnetkeibaへ取得できる場合のみ使えます。")
        use_legacy_url = st.checkbox("旧URL入力モードを使う", value=False, key="use_legacy_nar_url")
        if use_legacy_url:
            render_nar_legacy_url_flow()


def render_nar_json_status(package: NarJsonPredictionInput) -> None:
    st.success(f"{package.race_id} のデータを読み込みました")
    entry_label = "競馬新聞HTMLから生成" if package.entry_source == "nar_newspaper_html" else "JSON"
    st.write(f"出走表：{package.entry_count}頭（{entry_label}）")
    st.write(f"タイム指数：{package.speed_count}頭")
    st.write(f"各馬脚質：{package.horse_style_count}頭")
    if package.running_styles:
        st.write("コース脚質：" + "・".join(package.running_styles))
    else:
        st.write("コース脚質：未取得")
    render_nar_previous_jockey_upload_trace(package)
    render_nar_star_upload_trace(package)


def render_nar_previous_jockey_upload_trace(package: NarJsonPredictionInput) -> None:
    rows = list(getattr(package, "debug_logs", ()) or ())
    if not rows:
        return
    with st.expander("地方前走騎手診断（アップロード解析）", expanded=False):
        st.caption("HTML全文は表示せず、前走騎手の抽出・統合経路だけを表示します。")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_nar_star_upload_trace(package: NarJsonPredictionInput) -> None:
    rows = list(getattr(package, "star_debug_logs", ()) or ())
    if not rows:
        return
    with st.expander("地方★最高指数診断（アップロード〜HTML生成）", expanded=False):
        st.caption("JSON読込直後、speed疑似HTML生成時、courseanalysis生成時のyear_max_index / star_max_indexです。")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_nar_legacy_url_flow() -> None:
    st.subheader("出馬表URL")
    race_url = st.text_input(
        "地方競馬の出馬表URL",
        placeholder="https://nar.netkeiba.com/race/shutuba.html?race_id=202644072012",
        help="出馬表URLを1つ貼るだけで、出馬表・タイム指数・脚質分析を自動取得します。",
        key=f"race_url_{st.session_state.url_input_key}",
    )
    current_input_signature = f"nar:{race_url.strip()}"
    if st.session_state.input_signature != current_input_signature:
        clear_prediction_state()
        st.session_state.input_signature = current_input_signature

    race_id = extract_race_id(race_url)
    specs = build_nar_generated_url_specs(race_id) if race_id else []

    st.subheader("認識結果")
    if not race_url.strip():
        st.info("出馬表URLを入力してください。")
    elif not race_id:
        st.error("URLから race_id を取得できませんでした。netkeiba地方競馬の出馬表URLを入力してください。")
    else:
        st.success(f"race_id を取得しました: {race_id}")
        render_generated_url_cards(specs)

    if (
        st.session_state.fetch_failures
        and st.session_state.fetch_race_id == race_id
    ):
        render_fetch_failures(st.session_state.fetch_failures)

    fallback_selected: dict[str, ClassifiedHtml] = {}
    fallback_grouped: dict[str, list[ClassifiedHtml]] = {}
    fallback_ready = False
    with st.expander("詳細設定：HTMLを直接アップロード", expanded=False):
        st.caption("URL自動取得に失敗する場合だけ使用してください。")
        fallback_selected, fallback_grouped, has_uploads, missing, validation = render_upload_input(
            "nar",
            key_prefix="nar_fallback",
        )
        fallback_ready = has_uploads and not missing and validation.is_valid and bool(fallback_selected)
        if fallback_ready:
            st.info("直接アップロードHTMLを使用して予想します。")

    st.subheader("予想")
    can_predict = fallback_ready or bool(race_id)
    if st.button("予想する", disabled=not can_predict, type="primary", use_container_width=True):
        clear_prediction_state(keep_input=True)
        if fallback_ready:
            result, png_bytes = run_upload_prediction_with_progress(
                "nar",
                fallback_selected,
                fallback_grouped,
            )
        else:
            result, png_bytes = run_nar_url_prediction_with_progress(race_id or "", specs)
        if result is not None and png_bytes is not None:
            st.session_state.prediction_result = result
            st.session_state.png_bytes = png_bytes


def render_upload_flow(mode: RaceMode) -> None:
    current_input_signature = f"{mode}:upload"
    if st.session_state.input_signature != current_input_signature:
        clear_prediction_state()
        st.session_state.input_signature = current_input_signature

    st.subheader("中央データ追加" if mode == "jra" else "HTML追加")
    if mode == "jra":
        st.caption("iPhone Safariで保存した中央競馬HTMLをまとめて選択してください。")
        st.caption("タイム指数 / 競馬新聞 / 脚質分析が必須です。調教HTMLは任意で反映します。")
    selected, grouped, has_uploads, missing, validation = render_upload_input(mode, key_prefix=mode)

    st.subheader("予想")
    can_predict = has_uploads and not missing and validation.is_valid and bool(selected)
    if st.button("予想する", disabled=not can_predict, type="primary", use_container_width=True):
        clear_prediction_state(keep_input=True)
        result, png_bytes = run_upload_prediction_with_progress(mode, selected, grouped)
        if result is not None and png_bytes is not None:
            st.session_state.prediction_result = result
            st.session_state.png_bytes = png_bytes


def render_upload_input(
    mode: RaceMode,
    key_prefix: str,
) -> tuple[
    dict[str, ClassifiedHtml],
    dict[str, list[ClassifiedHtml]],
    bool,
    list[str],
    UploadBundleValidation,
]:
    uploader_label = "iPhoneショートカットで保存した中央競馬ファイルを選択" if mode == "jra" and key_prefix == "jra" else "HTMLを直接アップロード"
    uploaded_files = st.file_uploader(
        uploader_label,
        type=["html", "htm"],
        accept_multiple_files=True,
        help="必要なHTMLをまとめて選択してください。内容から自動判定します。",
        key=f"html_upload_{key_prefix}_{st.session_state.uploader_key}",
    )

    grouped: dict[str, list[ClassifiedHtml]] = {}
    has_uploads = bool(uploaded_files)
    if uploaded_files:
        grouped = classify_many([(file.name, file.getvalue()) for file in uploaded_files], mode)
    validation = validate_upload_bundle(grouped, mode)

    st.markdown("#### 認識結果")
    allow_expanders = "fallback" not in key_prefix
    selected = render_recognition(
        grouped,
        mode,
        allow_expanders=allow_expanders,
        key_prefix=key_prefix,
    )
    missing = [kind for kind in required_kinds(mode) if kind not in selected]

    if not uploaded_files:
        st.info("HTMLを追加してください。")
    elif missing:
        for kind in missing:
            st.markdown(
                f'<div class="ka-card"><span class="ka-ng">× {kind_label(kind)}HTMLが不足しています</span></div>',
                unsafe_allow_html=True,
            )
    elif selected and validation.is_valid:
        st.success("必要なHTMLが揃いました。")

    if validation.race_id and validation.detected_mode:
        st.caption(
            f"検証済み: race_id={validation.race_id} / {validation.detected_mode.upper()}"
        )
    for message in validation.errors:
        st.error(message)
    for message in validation.warnings:
        st.warning(message)

    render_unknown_files(grouped, allow_expander=allow_expanders)
    return selected, grouped, has_uploads, missing, validation


def render_recognition(
    grouped: dict[str, list[ClassifiedHtml]],
    mode: RaceMode,
    allow_expanders: bool = True,
    key_prefix: str = "upload",
) -> dict[str, ClassifiedHtml]:
    selected: dict[str, ClassifiedHtml] = {}
    if not grouped:
        return selected

    for kind in DISPLAY_ORDER[mode]:
        candidates = grouped.get(kind, [])
        label = kind_label(kind)
        if not candidates:
            continue
        if len(candidates) == 1:
            item = candidates[0]
            selected[kind] = item
            render_recognized_item(label, item)
            continue

        st.markdown(
            f'<div class="ka-card"><span class="ka-ng">! {label}</span><br>'
            f'同じ種類のHTMLが{len(candidates)}件あります。自動上書きしません。</div>',
            unsafe_allow_html=True,
        )
        options = list(range(len(candidates)))
        chosen_index = st.radio(
            f"{label}HTMLを選択",
            options=options,
            format_func=lambda index: (
                f"{index + 1}. {candidates[index].file_name} "
                f"(race_id={candidates[index].meta.race_id or '未確認'})"
            ),
            key=f"{key_prefix}_{mode}_{kind}_duplicate",
            label_visibility="visible",
        )
        selected[kind] = candidates[chosen_index]

    extra_kinds = [
        kind
        for kind in grouped
        if kind not in set(DISPLAY_ORDER[mode]) | {"unknown"}
    ]
    if extra_kinds and allow_expanders:
        with st.expander("任意HTML / 今回は補助として使用", expanded=False):
            for kind in extra_kinds:
                for item in grouped[kind]:
                    st.write(f"{kind_label(kind)}: {item.file_name}")
    elif extra_kinds:
        st.markdown("任意HTML / 今回は補助として使用")
        for kind in extra_kinds:
            for item in grouped[kind]:
                st.write(f"{kind_label(kind)}: {item.file_name}")

    return selected


def render_recognized_item(label: str, item: ClassifiedHtml) -> None:
    reason = item.reasons[0] if item.reasons else "分類条件に一致"
    file_name = html.escape(item.file_name)
    reason_text = html.escape(reason)
    st.markdown(
        f"""
        <div class="ka-card">
          <span class="ka-ok">✓ {label}</span>
          <div class="ka-file">{file_name}</div>
          <div class="ka-muted">{reason_text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_unknown_files(grouped: dict[str, list[ClassifiedHtml]], allow_expander: bool = True) -> None:
    unknowns = grouped.get("unknown", [])
    if allow_expander:
        with st.expander("不明なHTML（解析しません）", expanded=False):
            if unknowns:
                for item in unknowns:
                    st.write(item.file_name)
            else:
                st.write("なし")
        return

    st.markdown("不明なHTML（解析しません）")
    if unknowns:
        for item in unknowns:
            st.write(item.file_name)
    else:
        st.write("なし")


def clear_prediction_state(keep_input: bool = False) -> None:
    st.session_state.prediction_result = None
    st.session_state.png_bytes = None
    st.session_state.fetch_failures = []
    st.session_state.fetch_race_id = ""
    if not keep_input:
        st.session_state.input_signature = ""


def extract_race_id(value: str) -> str:
    text = clean_text(value)
    if re.fullmatch(r"\d{10,14}", text):
        return text

    try:
        parsed = urlparse(text)
        query_race_ids = parse_qs(parsed.query).get("race_id", [])
        for candidate in query_race_ids:
            if re.fullmatch(r"\d{10,14}", candidate):
                return candidate
    except ValueError:
        pass

    match = re.search(r"race_id=(\d{10,14})", text)
    return match.group(1) if match else ""


def build_nar_generated_url_specs(race_id: str) -> list[GeneratedHtmlSpec]:
    return [
        GeneratedHtmlSpec(
            "shutuba",
            kind_label("shutuba"),
            f"https://nar.netkeiba.com/race/shutuba.html?race_id={race_id}",
        ),
        GeneratedHtmlSpec(
            "speed",
            kind_label("speed"),
            f"https://nar.netkeiba.com/race/speed.html?race_id={race_id}",
        ),
        GeneratedHtmlSpec(
            "style",
            kind_label("style"),
            f"https://nar.netkeiba.com/race/data_list.html?race_id={race_id}&mode=courseanalysis&cid=1",
        ),
        GeneratedHtmlSpec(
            "jockey",
            kind_label("jockey"),
            f"https://nar.netkeiba.com/race/data_list.html?race_id={race_id}&mode=courseanalysis&cid=2",
            required=False,
        ),
    ]


def render_generated_url_cards(specs: list[GeneratedHtmlSpec]) -> None:
    for spec in specs:
        label = html.escape(spec.label)
        url = html.escape(spec.url)
        required = "必須" if spec.required else "任意"
        st.markdown(
            f"""
            <div class="ka-card">
              <span class="ka-ok">✓ {label}URLを生成しました</span>
              <div class="ka-muted">{required}</div>
              <div class="ka-file">{url}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_fetch_failures(failures: list[dict[str, str]]) -> None:
    st.error("取得できなかったURLがあります。")
    for failure in failures:
        label = html.escape(failure.get("label", "HTML"))
        reason = html.escape(failure.get("reason", "取得失敗"))
        st.markdown(
            f"""
            <div class="ka-card">
              <span class="ka-ng">× {label}: {reason}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )


def fetch_generated_html(
    specs: list[GeneratedHtmlSpec],
    race_id: str,
) -> tuple[dict[str, str], dict[str, str]]:
    html_files: dict[str, str] = {}
    file_names: dict[str, str] = {}
    failures: list[dict[str, str]] = []

    for spec in specs:
        try:
            response = requests.get(
                spec.url,
                headers=REQUEST_HEADERS,
                timeout=FETCH_TIMEOUT_SECONDS,
            )
            if response.status_code != 200:
                failures.append(
                    {
                        "label": spec.label,
                        "url": spec.url,
                        "reason": f"HTTP {response.status_code}",
                    }
                )
                continue
            if response.apparent_encoding:
                response.encoding = response.apparent_encoding
            html_text = response.text or ""
            if not html_text.strip():
                failures.append(
                    {
                        "label": spec.label,
                        "url": spec.url,
                        "reason": "HTML本文が空です",
                    }
                )
                continue
            invalid_reason = validate_fetched_nar_html(spec, html_text, race_id)
            if invalid_reason:
                failures.append(
                    {
                        "label": spec.label,
                        "url": spec.url,
                        "reason": invalid_reason,
                    }
                )
                continue
            html_files[spec.kind] = html_text
            file_names[spec.kind] = f"{spec.label}_{race_id}.html"
        except requests.RequestException as exc:
            failures.append(
                {
                    "label": spec.label,
                    "url": spec.url,
                    "reason": str(exc),
                }
            )

    required_missing = [failure for failure in failures if _is_required_failure(failure, specs)]
    if required_missing:
        raise HtmlFetchError(required_missing)
    return html_files, file_names


def validate_fetched_nar_html(spec: GeneratedHtmlSpec, html_text: str, race_id: str) -> str:
    text = html_text or ""
    head = text[:160_000]
    if not text.strip():
        return "HTML本文が空です"
    if looks_like_login_page(head):
        return "ログインページが返されました"
    if not fetched_page_matches_race_id(head, race_id):
        return "入力race_idと取得ページのrace_idが一致しません"

    classified = classify_html(spec.url, text, "nar")
    if classified.kind == spec.kind:
        return ""
    if spec.kind in classified.all_matches:
        return ""
    if has_required_nar_page_marker(spec.kind, text):
        return ""
    return "必要なテーブルを取得できませんでした"


def looks_like_login_page(html_text: str) -> bool:
    text = html_text or ""
    lower = text.lower()
    title = simple_title(text)
    if "ログイン" in title or "login" in title.lower():
        return True
    login_markers = (
        'id="login',
        "id='login",
        "loginform",
        "login_form",
        "/account/login",
        "/login?return_url",
    )
    return any(marker in lower for marker in login_markers)


def fetched_page_matches_race_id(html_text: str, race_id: str) -> bool:
    text = html_text or ""
    head_refs = []
    for pattern in (
        r"""<link\b[^>]*rel\s*=\s*['"][^'"]*canonical[^'"]*['"][^>]*>""",
        r"""<meta\b[^>]*(?:property|name)\s*=\s*['"]og:url['"][^>]*>""",
    ):
        head_refs.extend(re.findall(pattern, text, flags=re.I | re.S))
    ids: list[str] = []
    for ref in head_refs:
        ids.extend(re.findall(r"race_id=(\d{10,14})", ref))
    if ids:
        return race_id in ids
    return race_id in text[:300_000]


def has_required_nar_page_marker(kind: str, html_text: str) -> bool:
    text = html_text or ""
    if kind == "jockey":
        normalized = html.unescape(text).lower()
        return bool(
            "mode=courseanalysis" in normalized
            and re.search(r"(?:[?&])cid=2(?:\D|$)", normalized)
            and "table_sort_back" in normalized
            and "複勝率" in text
            and "出走" in text
        )
    markers_by_kind = {
        "shutuba": (
            "Shutuba_Table",
            "RaceTable_Shutuba",
            "NAR_RaceTable",
            "馬番",
            "馬名",
            "斤量",
        ),
        "newspaper": (
            "newspaper.html",
            "競馬新聞",
            "NewsPaper",
            "RaceNewspaper",
            "HorseList",
            "Jockey",
        ),
        "speed": (
            "Speed_List",
            "SpeedIndex_Table",
            "タイム指数",
            "指数",
        ),
        "style": (
            "mode=courseanalysis",
            "CourseAnalysis",
            "RaceData_CourseAnalysis",
            "有利な脚質",
            "脚質傾向",
        ),
    }
    markers = markers_by_kind.get(kind, ())
    return any(marker in text for marker in markers)


def simple_title(html_text: str) -> str:
    match = re.search(r"<title\b[^>]*>(.*?)</title>", html_text or "", flags=re.I | re.S)
    if not match:
        return ""
    title = re.sub(r"<[^>]+>", " ", match.group(1))
    return re.sub(r"\s+", " ", html.unescape(title)).strip()


def _is_required_failure(failure: dict[str, str], specs: list[GeneratedHtmlSpec]) -> bool:
    failed_url = failure.get("url", "")
    return any(spec.url == failed_url and spec.required for spec in specs)


def render_fetch_success(html_files: dict[str, str]) -> None:
    with st.expander("取得したHTML", expanded=False):
        for kind, html_text in html_files.items():
            st.write(f"{kind_label(kind)}: {len(html_text):,}文字")


def run_nar_json_prediction_with_progress(
    package: NarJsonPredictionInput,
) -> tuple[PredictionResult | None, bytes | None]:
    progress = st.progress(0)
    status = st.empty()

    def step(percent: int, message: str) -> None:
        progress.progress(percent)
        status.write(message)

    try:
        step(15, "1. JSON確認中")
        step(35, "2. AI入力データ整理中")
        html_files = dict(package.html_files)
        file_names = dict(package.file_names)
        step(55, "3. AI予想中")
        result = run_prediction("nar", html_files, file_names)
        step(72, "4. 結果整理中")
        validate_result(result)
        step(88, "5. PNG生成中")
        png_bytes = render_mobile_png(result)
        step(100, "6. 完了")
        st.success("スマホ用PNGを生成しました。")
        return result, png_bytes
    except MobilePngRenderError as exc:
        progress.empty()
        status.empty()
        st.error(f"PNG生成に失敗しました: {exc}")
        with st.expander("開発者向け詳細", expanded=False):
            st.code(traceback.format_exc())
        return None, None
    except Exception as exc:
        progress.empty()
        status.empty()
        st.error(f"予想処理に失敗しました: {exc}")
        with st.expander("開発者向け詳細", expanded=False):
            st.code(traceback.format_exc())
        return None, None


def run_nar_url_prediction_with_progress(
    race_id: str,
    specs: list[GeneratedHtmlSpec],
) -> tuple[PredictionResult | None, bytes | None]:
    progress = st.progress(0)
    status = st.empty()

    def step(percent: int, message: str) -> None:
        progress.progress(percent)
        status.write(message)

    try:
        st.session_state.fetch_failures = []
        st.session_state.fetch_race_id = race_id
        step(10, "1. URL確認中")
        step(25, "2. HTML取得中")
        html_files, file_names = fetch_generated_html(specs, race_id)
        render_fetch_success(html_files)
        step(45, "3. AI予想中")
        result = run_prediction("nar", html_files, file_names)
        step(60, "4. 結果整理中")
        validate_result(result)
        step(80, "5. PNG生成中")
        png_bytes = render_mobile_png(result)
        step(100, "6. 完了")
        st.success("スマホ用PNGを生成しました。")
        return result, png_bytes
    except MobilePngRenderError as exc:
        progress.empty()
        status.empty()
        st.error(f"PNG生成に失敗しました: {exc}")
        with st.expander("開発者向け詳細", expanded=False):
            st.code(traceback.format_exc())
        return None, None
    except HtmlFetchError as exc:
        progress.empty()
        status.empty()
        st.session_state.fetch_failures = exc.failures
        st.session_state.fetch_race_id = race_id
        render_fetch_failures(exc.failures)
        with st.expander("開発者向け詳細", expanded=False):
            st.code(traceback.format_exc())
        return None, None
    except Exception as exc:
        progress.empty()
        status.empty()
        st.error(f"予想処理に失敗しました: {exc}")
        with st.expander("開発者向け詳細", expanded=False):
            st.code(traceback.format_exc())
        return None, None


def run_upload_prediction_with_progress(
    mode: RaceMode,
    selected: dict[str, ClassifiedHtml],
    grouped: dict[str, list[ClassifiedHtml]],
) -> tuple[PredictionResult | None, bytes | None]:
    progress = st.progress(0)
    status = st.empty()

    def step(percent: int, message: str) -> None:
        progress.progress(percent)
        status.write(message)

    try:
        step(20, "1. HTML整理中")
        html_files = {kind: item.html_text for kind, item in selected.items()}
        file_names = {kind: item.file_name for kind, item in selected.items()}
        step(45, "2. AI予想中")
        result = run_prediction(mode, html_files, file_names)
        step(65, "3. 結果整理中")
        validate_result(result)
        step(85, "4. PNG生成中")
        png_bytes = render_mobile_png(result)
        step(100, "5. 完了")
        st.success("スマホ用PNGを生成しました。")
        return result, png_bytes
    except MobilePngRenderError as exc:
        progress.empty()
        status.empty()
        st.error(f"PNG生成に失敗しました: {exc}")
        with st.expander("開発者向け詳細", expanded=False):
            st.code(traceback.format_exc())
        return None, None
    except Exception as exc:
        progress.empty()
        status.empty()
        st.error(f"予想処理に失敗しました: {exc}")
        with st.expander("開発者向け詳細", expanded=False):
            st.code(traceback.format_exc())
        return None, None


def run_prediction(
    mode: RaceMode,
    html_files: dict[str, str],
    file_names: dict[str, str],
    prediction_logic_version: str | None = None,
) -> PredictionResult:
    version = prediction_logic_version
    if version is None:
        version = st.session_state.get("prediction_logic_version", "v3")
    version = normalize_prediction_logic_version(version)
    result = predict_from_html_inputs(
        mode,
        html_files,
        file_names,
        prediction_logic_version=version,
    )
    from core.class_margin_newspaper import attach as attach_class_margin
    result = attach_class_margin(result, html_files)
    if mode == "jra":
        # Runtime UI context only; not a prediction field or serialized snapshot.
        result._jra_live_display = True
    return result


def validate_result(result: PredictionResult) -> None:
    if result.status != "ok":
        raise RuntimeError(result.message or "PredictionResultが正常状態ではありません。")
    if result.overall_table is None:
        raise RuntimeError("レース全体表が取得できませんでした。")
    if result.horse_evaluation is None:
        raise RuntimeError("馬評価が取得できませんでした。")


OVERALL_DETAIL_COLUMNS = [
    "表示印",
    "展開印",
    "馬番",
    "馬名",
    "馬年齢",
    "斤量",
    "騎手",
    "オッズ",
    "脚質",
    "レース間隔",
    "AI点",
    "総合評価",
    "市場反映勝率",
    "単勝期待値",
    "クラス変動",
    "クラス根拠",
    "馬場実績",
    "距離指数",
    "コース指数",
    "3走前",
    "2走前",
    "前走",
    "平均指数",
    "過去1年最高指数",
    "★最高指数",
    "★該当走",
    "★条件",
    "★最高指数の取得元",
    "評価／検討材料",
]

OVERALL_SIMPLE_COLUMNS = [
    "表示印",
    "展開印",
    "馬番",
    "馬名",
    "騎手",
    "オッズ",
    "脚質",
    "能力評価値",
    "能力ランク",
    "勢いランク",
    "近3走傾向",
    "能力帯",
    "総合評価",
    "評価／検討材料",
]

HORSE_EVALUATION_COLUMNS = [
    "馬番",
    "印",
    "表示印",
    "馬名",
    "馬年齢",
    "騎手",
    "脚質",
    "単勝オッズ",
    "斤量詳細",
    "騎手詳細",
    "能力評価値",
    "能力ランク",
    "勢いランク",
    "能力帯",
    "市場評価",
    "クラス変動",
    "対戦評価",
    "調教評価",
    "厩舎コメント",
    "評価／検討材料",
    "馬タイプ",
    "穴候補",
    "注意馬",
    "チェック項目",
    "補足",
    "一言コメント",
]

AUDIT_EVALUATION_COLUMNS = [
    "馬番",
    "馬名",
    "旧AI点",
    "old_ai_score",
    "raw_score",
    "能力評価値",
    "ability_display_score",
    "正規化AI点",
    "normalized_ai_score",
    "AI順位",
    "ai_rank",
    "旧印",
    "old_final_mark",
    "総合評価監査点",
    "final_mark_score",
    "市場評価点",
    "market_score",
    "軸信頼度",
    "axis_confidence",
    "軸信頼度理由",
    "axis_confidence_reason",
    "能力帯",
    "ability_band",
    "能力ランク",
    "ability_rank",
    "能力ランク理由",
    "ability_rank_reason",
    "勢いスコア",
    "momentum_score",
    "勢いランク",
    "momentum_rank",
    "勢い理由",
    "momentum_reason",
    "近3走傾向",
    "recent3_trend",
    "recent3_slope",
    "recent3_volatility",
    "recent3_valid_count",
    "総合ランク",
    "overall_rank",
    "総合ランク理由",
    "overall_rank_reason",
    "勢力図グループ",
    "power_group",
    "勢力図役割",
    "power_group_label",
    "能力差",
    "ability_gap_level",
    "レース難易度",
    "race_difficulty",
    "レース難易度理由",
    "race_difficulty_reason",
    "表示コメント",
    "display_comment",
    "表示印",
    "display_mark",
    "脚質",
    "脚質表示",
    "running_style_display",
    "旧✓",
    "old_watch_mark",
    "穴候補",
    "hole_candidate",
    "注意馬",
    "watch_horse",
    "has_same_course",
    "has_same_distance",
    "has_same_turn",
    "has_heavy_track",
    "チェック項目",
    "check_summary",
    "補足",
    "supplement_note",
    "horse_score_v4",
    "race_rank_v4",
    "base_ability_score",
    "condition_score",
    "jockey_score",
    "age_weight_score",
    "training_score",
    "momentum_score_v4",
    "race_shape_score",
    "condition_fit_mark",
    "condition_fit_level",
    "condition_matched_quality",
    "group_v4",
    "mark_v4",
    "warning_reason",
    "positive_reasons_v4",
    "negative_reasons_v4",
    "watch_reason_v4",
    "axis_score",
    "axis_confidence_v4",
    "ticket_candidate_score",
    "opponent_eligible_v4",
    "opponent_veto_reason_v4",
]


def render_result_area(result: PredictionResult, png_bytes: bytes) -> None:
    investment_decision = render_colab_style_result(result)
    render_audit_details(result)
    render_nar_previous_jockey_result_trace(result)
    render_nar_star_result_trace(result)

    st.divider()
    if getattr(result, "logic_version", "v3") == "market":
        with st.expander("旧評価の互換PNG", expanded=False):
            st.caption("比較モードの主画面は上の能力帯×価格・全頭表・カードです。このPNGは旧評価の研究互換用です。")
            st.image(png_bytes, use_container_width=True)
            st.download_button(
                "互換PNGを保存",
                data=png_bytes,
                file_name=make_download_file_name(result),
                mime="image/png",
                use_container_width=True,
            )
    else:
        with st.expander("従来PNGの保存・プレビュー", expanded=False):
            st.subheader("スマホ用PNG")
            st.image(png_bytes, use_container_width=True)
            st.download_button(
                "PNGを保存",
                data=png_bytes,
                file_name=make_download_file_name(result),
                mime="image/png",
                use_container_width=True,
            )
    st.download_button(
        "予想結果ファイル出力",
        data=prediction_zip_bytes(result, investment_decision),
        file_name=prediction_zip_filename(result),
        mime="application/zip",
        use_container_width=True,
    )
    if getattr(result, "logic_version", "v3") == "practical":
        if st.button("予想を固定保存（100R検証）", use_container_width=True):
            saved_path = save_prediction_history(result, investment_decision)
            fixed_path = freeze_practical_prediction(result, investment_decision)
            st.success(f"予想を変更不可の状態で固定しました: {fixed_path}")
            st.caption(f"通常履歴: {saved_path}")
        render_practical_validation_status(result)
    elif getattr(result, "logic_version", "v3") == "market":
        if st.button("比較データを固定保存", use_container_width=True):
            fixed_path = freeze_market_prediction(result)
            st.success(f"能力・価格・条件・展開とユーザー選択を固定しました: {fixed_path}")
            st.caption("確定結果はprediction.jsonへ混ぜず、別フェーズで保存してください。")
    elif st.button("予想履歴をローカル保存", use_container_width=True):
        saved_path = save_prediction_history(result, investment_decision)
        st.success(f"予想履歴を保存しました: {saved_path}")

    with st.expander("PredictionResult簡易確認", expanded=False):
        st.write(
            {
                "version": result.version,
                "created_at": result.created_at,
                "mode": result.race_mode,
                "race_name": result.race_name,
                "status": result.status,
                "logic_version": getattr(result, "logic_version", "v3"),
            }
        )

    if st.button("次のレースを予想", use_container_width=True):
        st.session_state.prediction_result = None
        st.session_state.png_bytes = None
        st.session_state.fetch_failures = []
        st.session_state.fetch_race_id = ""
        st.session_state.url_input_key += 1
        st.rerun()


def render_practical_validation_status(result: PredictionResult) -> None:
    summary = practical_validation_summary()
    overall = (summary.get("scopes") or {}).get("ALL", {})
    st.markdown(
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">新規100R 固定検証</div>'
        f'<div class="ka-dashboard-value">{int(summary.get("prediction_count") or 0)} / 100R 固定済み</div>'
        f'<div class="ka-note">結果照合 {int(summary.get("settled_count") or 0)}R / '
        f'BUY {int(overall.get("buy_count") or 0)}R / '
        f'投資額 {int(overall.get("investment_yen") or 0):,}円 / '
        f'払戻額 {int(overall.get("payout_yen") or 0):,}円 / '
        f'収支 {int(overall.get("profit_yen") or 0):+,}円 / '
        f'回収率 {format_rate(overall.get("return_rate"))}</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    with st.expander("レース終了後のresult.json照合", expanded=False):
        st.caption("先に予想を固定保存してください。結果はprediction.jsonへ上書きせず別ファイルで照合します。")
        uploaded = st.file_uploader(
            "確定着順・単勝払戻を含むresult.json",
            type=["json"],
            accept_multiple_files=False,
            key="practical_result_json",
        )
        if uploaded is not None and st.button("固定予想へ結果を照合", use_container_width=True):
            try:
                payload = json.loads(uploaded.getvalue().decode("utf-8-sig"))
                race_id = clean_text(payload.get("race_id")) or clean_text((result.race_info or {}).get("race_id"))
                settled_path = settle_practical_result(race_id, payload)
                st.success(f"結果を照合しました: {settled_path}")
                st.rerun()
            except Exception as exc:
                st.error(f"結果照合に失敗しました: {exc}")


def format_rate(value: Any) -> str:
    number = to_float(value)
    return "—" if number is None else f"{number:.1f}%"


def render_nar_previous_jockey_result_trace(result: PredictionResult) -> None:
    if result.race_mode != "nar":
        return
    rows = list((getattr(result, "debug_info", {}) or {}).get("nar_previous_jockey_trace", []) or [])
    if not rows:
        return
    with st.expander("地方前走騎手診断（PredictionResult・表示直前）", expanded=False):
        st.caption("PredictionResult作成時の内部列と、app.pyカード表示が参照する騎手詳細です。")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_nar_star_result_trace(result: PredictionResult) -> None:
    if result.race_mode != "nar":
        return
    rows = list((getattr(result, "debug_info", {}) or {}).get("nar_star_trace", []) or [])
    if not rows:
        return
    with st.expander("地方★最高指数診断（予想処理〜表示直前）", expanded=False):
        st.caption("parse_nar_speed_table、star_index.py、add_scores_and_comments、PredictionResult、app.py、PNGの値の流れです。")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


DASHBOARD_DISPLAY_RELEASE = "2027.01.03-dashboard-ver17-45"


def _render_race_update_actions(rid):
    """Keep the two existing acquisition actions visible on all screen widths."""
    with st.container(key="race_update_actions"):
        quick_col, all_col = st.columns(2, gap="small")
        quick = quick_col.button("簡易更新", key="race_quick_update_"+rid,
                                 use_container_width=True,
                                 help="オッズ・馬体重・地方公式出馬表")
        detail_update = all_col.button("一括更新", key="race_update_all_"+rid,
                                       use_container_width=True, type="primary",
                                       help="オッズ・馬体重・過去走・適性実績を照合して印を表示")
    return quick, detail_update


def prepare_batch_history_view(result, archive):
    """Build the ordinary read-only lineup without rendering widgets."""
    from core.game_race_ui import build_view
    from core.material_reconsideration import saved_materials
    from core.past_clock_evidence import restore_observations
    rows = sorted_display_rows(result)
    records = prediction_detail_records(result)
    sources = result.overall_table.to_dict("records") if result.overall_table is not None else []
    info = result.race_info or {}
    view = build_view(rows, records, sources, result.race_mode, info, saved_materials(result), {})
    rid = str(archive.get("race_id") or "")
    date = info.get("race_date") or info.get("date") or archive.get("date")
    view = restore_observations(view, archive, rid, date)
    if result_race_mode(result) == "jra":
        from core.jra_newspaper_horse_history import with_jra_history_context
        view = with_jra_history_context(view, sources, info)
    from core.past_corner_slots import overlay_saved_shadow
    return overlay_saved_shadow(view, result.debug_info or {}, date)


def render_game_prediction(result, *, show_header=False):
    """Read-only all-horse table and client-side selected horse card."""
    # Streamlit Cloud may keep previously imported core modules alive after
    # a deploy. Refresh only the display projection, once per worker release;
    # do not reload predictors or mutate the saved result.
    import importlib
    from core import race_explorer_ui as comparison_ui
    release = DASHBOARD_DISPLAY_RELEASE
    if getattr(comparison_ui, "_dashboard_release_refreshed", None) != release:
        for name in ("prestart_display", "pedigree_fit", "nar_blood", "pedigree_reference", "past_clock_evidence", "past_corner_slots", "past_run_content_reference", "recent_material_display", "nar_past_class_display", "game_ui_frames", "game_ui_uploads", "race_explorer_facts",
                     "race_matchup_display", "historical_result_alternates", "race_matchup_time_refresh", "nar_verified_class_history", "nar_class_history_official", "nar_official_card_reference", "class_font_reference", "nar_material_display",
                     "annual_class_rules", "nar_current_class_official", "class_index_context", "sabcd_fixed_candidate", "independent_ai_sabcd",
                     "career_condition_records", "condition_evidence", "condition_evidence_capture",
                     "running_evidence", "current_form_display", "display_evidence_snapshot", "jra_past_history_refresh", "newspaper_incidents", "jra_newspaper_horse_history",
                     "decision_evidence", "race_display_highlights", "runner_strengths", "race_explorer_columns", "race_explorer_cards", "course_evidence_comparison",
                     "class_margin_comparison", "class_margin_newspaper", "mixed_newspaper_display", "lineup_four_axes", "position_lanes", "axis_panel", "race_compact_ui", "dashboard_mark_refresh", "race_explorer_ui", "postrace_review_ui", "game_race_ui", "race_auto_refresh", "race_odds_ui_live", "jra_body_weight", "jra_body_weight_alternates", "jra_body_weight_sports_history", "jra_body_weight_history", "jra_body_weight_ui", "nar_body_weight_ui", "race_class_history_ui"):
            importlib.reload(importlib.import_module("core." + name))
        comparison_ui._dashboard_release_refreshed = release
    from core.game_race_ui import build_view, render_component, frame_number
    from core.game_ui_frames import newspaper_frames
    from core.newspaper_v2_inputs import race_id
    from core.material_reconsideration import saved_materials
    from core.game_ui_uploads import uploaded_frames
    rows = sorted_display_rows(result)
    records = prediction_detail_records(result)
    sources = result.overall_table.to_dict("records") if result.overall_table is not None else []
    rid = race_id(result)
    names = {r['馬番 / 馬名'].partition(' ')[0]: r['馬番 / 馬名'].partition(' ')[2] for r in records}
    frames, audit = uploaded_frames(st.session_state, rid, names)
    if st.session_state.get("game_ui_debug", False) and rows and any(frame_number(h) is None for h in rows):
        with st.expander("枠番の新聞HTML照合", expanded=False):
            st.caption("保存データに枠番がない場合、同じレースの競馬新聞HTMLを照合します。予想と保存データは変更しません。")
            upload = st.file_uploader("競馬新聞HTML", type=['html','htm'], key='game_frames_'+rid)
            if upload is not None:
                extra, messages = newspaper_frames(upload.getvalue(), rid, names)
                frames.update(extra)
                audit.extend(messages)
            st.caption(f"新聞から照合済み：{len(frames)}頭")
            for message in dict.fromkeys(audit): st.caption(message)
    view = build_view(rows, records, sources, result.race_mode, result.race_info, saved_materials(result), frames)
    from core.class_margin_newspaper import overlay as overlay_class_margin
    view = overlay_class_margin(view, result, rid)
    # Old experimental overlays are archived, not run in normal prediction.
    event = st.session_state.get("dashboard_event_snapshot")
    archived = (event.get("races") or []) if isinstance(event, Mapping) else []
    same_race = [r for r in archived if isinstance(r, Mapping)
                 and str(r.get("race_id") or "") == str(rid)]
    from core.past_clock_evidence import restore_observations
    if len(same_race) == 1:
        view = restore_observations(view, same_race[0], rid, result.race_info.get("race_date") or result.race_info.get("date"))
    if result_race_mode(result) == "jra":
        from core.jra_newspaper_horse_history import with_jra_history_context
        view = with_jra_history_context(view, sources, result.race_info)
    from core.past_corner_slots import overlay_saved_shadow
    view = overlay_saved_shadow(view, result.debug_info or {}, (result.race_info or {}).get("race_date") or (result.race_info or {}).get("date"))
    by = {horse_key(h): h for h in sources}
    display_by = {horse_key(h): h for h in rows}
    for horse in view:
        source = dict(by.get(horse['no'], {}))
        source.update({k:v for k,v in display_by.get(horse['no'], {}).items() if clean_text(v)})
        horse['past'] = rich_recent_races_detail_text(source) + '\n\n' + recent3_detail_text(source)
    if result_race_mode(result)=="nar":
        from core.nar_current_class_official import overlay as overlay_current_class, fetch as fetch_current_class, verified as verified_current_class
        class_key="nar_current_class_v3_"+rid
        current=st.session_state.get(class_key) or verified_current_class(rid,result.race_info or {})
        # Normal navigation uses only saved/verified class; network is explicit.
        if current:
            st.session_state[class_key]=current
        view=overlay_current_class(view,rid,result.race_info or {},current)
    if show_header:
        # Use the same pre-race all-horse projection as the table: no
        # independently recomputed rankings, outcomes, or market odds.
        from core.game_race_ui import race_header
        st.markdown(race_header(result, view), unsafe_allow_html=True)
    # Streamlit reruns app.py but keeps imported core modules in sys.modules.
    # In a warm cloud worker the outer expander can update while the inner
    # odds UI still renders the old connector-only disabled button.
    # Reload the lightweight UI module on every rerun to make the button
    # implementation match the deployed app.py code (not the cached version).
    import importlib
    from core import race_odds_ui_live as odds_ui_module
    render_prices = odds_ui_module.render
    # Two normal-use odds buttons only; the underlying historical/current
    # acquisition, provenance checks and overlay are preserved.
    from core.race_development import KEY as pace_key
    from core.race_compact_ui import display_race_pace, race_banner
    banner_pace = display_race_pace(result.race_info, (result.debug_info or {}).get(pace_key), sources)
    banner_view = [dict(view[0], compact_banner_pace=banner_pace)] if view else []
    banner_slot = st.empty()
    initial_banner = race_banner(banner_view,rid)
    banner_slot.markdown('<div class="dashboard-native-race-banner">'+initial_banner+'</div>',unsafe_allow_html=True)
    quick, detail_update = _render_race_update_actions(rid)
    # Place the principal comparison immediately after the actions. Secondary
    # settings, acquisition details, and diagnostics remain accessible below.
    comparison_area = st.container()
    decision_area = st.container()
    update_all = quick or detail_update
    with st.expander("レース情報更新の設定・詳細", expanded=False):
        st.caption("表示版 "+DASHBOARD_DISPLAY_RELEASE)
        st.caption("過去開催も更新可能。取得済み情報は保存・再表示します。過去の掲載値は当日リアル値と区別します。")
        auto_enabled = st.checkbox("当日オッズをレースを開いた時に自動更新", value=True, key="dashboard_auto_odds_enabled")
        st.caption("自動更新は当日・選択レースの単複オッズのみ（JRA同レース3分、地方は2分単位の公式ZIPキャッシュ）。過去走・馬体重・適性は従来の更新ボタンで取得します。")
        from core.race_auto_refresh import due as auto_odds_due
        auto_odds = auto_odds_due(st.session_state, race_id=rid, mode=result_race_mode(result),
            race_info=result.race_info or {}, opened=bool(getattr(result,"_dashboard_race_opened",False)),
            enabled=auto_enabled, practice=bool(getattr(result,"_prediction_practice_context",None)), manual=update_all)
        result._dashboard_cloud_refresh_requested = bool(update_all or auto_odds)
        if auto_odds:
            st.caption("当日オッズを自動更新しています。取得できなければ保存時の表示を維持します。")
        st.caption("簡易更新は取得済み過去走を活用します。未取得の上がり順位・通算適性などは一括更新で補完。")
        view = render_prices(result, view, compact=True, live_requested=update_all or auto_odds,
                             live_only=auto_odds and not update_all)
        if update_all and result_race_mode(result)=="nar":
            from core.nar_official_card_reference import fetch as fetch_official_card
            result._nar_card_reference = None
            try:
                with st.spinner("地方公式出馬表の馬体重・過去走・通算情報を照合中…"):
                    result._nar_card_reference = fetch_official_card(result)
                card = result._nar_card_reference
                st.caption(f"地方公式出馬表：馬体重 {len(card['weights'])}/{len(view)}頭・過去走 {sum(map(len,card['histories'].values()))}走・通算照合用 {len(card['profiles'])}/{len(view)}頭。")
            except Exception as exc:
                st.caption("地方公式出馬表の補完不可："+type(exc).__name__+" "+str(exc)[:160]+"（従来取得元も確認）")
    # Same one-click, read-only bodyweight panel for JRA and NAR.
    # Refresh the module on warm Streamlit workers (avoids cached signatures).
    if result_race_mode(result) in ("jra", "nar"):
        with st.container():
            if result_race_mode(result) == "jra":
                # Warm Streamlit workers also cache the underlying JRA parser.
                # Reload it before the UI so updates to acquisition logic
                # take effect without requiring the user to restart the app.
                from core import jra_body_weight as jra_body_weight_module
                # Modules already refreshed once for this release.
                # Streamlit can retain dependent modules across reruns. Reload
                # both career data providers as well as the top-level parser.
                from core import jra_body_weight_sports_history as jra_sports_history_module
                from core import jra_body_weight_history as jra_history_module
                # No repeated reload during navigation.
                from core import jra_body_weight_ui as body_weight_ui_module
            else:
                from core import nar_body_weight_ui as body_weight_ui_module
            view = body_weight_ui_module.render(result, view, compact=True, update_requested=update_all)
    # Display-only class history: one visible action alongside odds and weight.
    from core import race_class_history_ui
    before_class_refresh = view
    history_requested = detail_update
    with st.expander("過去走データの取得結果・詳細ログ", expanded=False):
        st.caption("公開ページに初B・出遅れ等の記載がない場合は、閲覧できる競馬新聞をブラウザでHTML保存して取り込めます。")
        newspaper_file = st.file_uploader("競馬新聞HTML（任意・同一レース）", type=["html","htm"], key="race_newspaper_evidence_"+rid)
        newspaper_data = newspaper_file.getvalue() if newspaper_file is not None else None
        import hashlib
        newspaper_digest = hashlib.sha256(newspaper_data).hexdigest() if newspaper_data else None
        newspaper_key = "race_newspaper_evidence_saved_"+rid
        newspaper_import = bool(newspaper_digest and st.session_state.get(newspaper_key)!=newspaper_digest)
        view = race_class_history_ui.render(
            result, view, headers=REQUEST_HEADERS, timeout=FETCH_TIMEOUT_SECONDS, update_requested=history_requested,
            newspaper_html=newspaper_data if newspaper_import else None)
        from core.class_archive_capture import render as render_class_archive
        try:
            render_class_archive(st, before_class_refresh, view, rid,
                result.race_info.get("race_date") or result.race_info.get("date"),
                updated=history_requested)
        except (ValueError, TypeError, KeyError, OSError):
            st.caption("クラスDB研究用の蓄積に失敗しました。既存の評価は変更されていません。")
    # Optional history I/O cannot stop the main comparison screen.
    try:
        from core import career_condition_records
        # Keep the release-loaded module; use session-local evidence cache.
        mode = result_race_mode(result)
        identity_key = repr(("career-condition-v1", rid, mode, tuple((str(h.get("no")),str(h.get("name"))) for h in view)))
        career_cache = {**{str(h["no"]):h["career_condition_records"] for h in view if h.get("career_condition_records")}, **st.session_state.get(identity_key, {})}
        existing = career_condition_records.overlay(view, career_cache)
        def career_keys(h):
            cells = career_condition_records.display_cells(h)
            return career_condition_records.KEYS if cells.get("condition_turn") in ("左", "右") else career_condition_records.KEYS[:3]
        missing = {str(h["no"]) for h in existing if
                   any(not career_condition_records.display_cells(h).get(k) for k in career_keys(h))}
        if detail_update:
            from functools import partial
            with st.spinner("開催日前の通算適性実績を照合中…"):
                shown, career_cache, career_status = career_condition_records.safe_refresh(
                    view, rid, result.race_info or {}, mode, career_cache,
                    get=requests.get, requested=bool(missing), timeout=5, budget=22,
                    fetcher=partial(career_condition_records.fetch,only_numbers=missing,
                                    official_profiles=(getattr(result,"_nar_card_reference",None) or {}).get("profiles")))
        else:
            shown, career_cache, career_status = career_condition_records.safe_refresh(
                view, rid, result.race_info or {}, mode, career_cache, get=requests.get)
        view = shown
        st.session_state[identity_key] = career_cache
        confirmed=sum(all(career_condition_records.display_cells(h).get(k) for k in career_condition_records.KEYS[:3]) for h in view)
        turn_count=sum(bool(career_condition_records.display_cells(h).get("record_turn")) for h in view)
        turn_applicable=sum(career_condition_records.display_cells(h).get("condition_turn") in ("左","右") for h in view)
        st.caption(f"通算適性実績：従来3項目 {confirmed}/{len(view)}頭・同回り {turn_count}/{turn_applicable}頭。開催日前の成績のみ。")
        if update_all and career_status == "unavailable":
            st.caption("通算成績の取得元・全走照合を確認できませんでした。取得済みの実績は保持します。")
    except Exception:
        if update_all:
            st.caption("通算成績を取得できませんでした。馬一覧・予想はそのまま表示します。")
    from core.past_clock_evidence import coverage as clock_coverage
    clock_total, clock_counts = clock_coverage(view)
    if clock_total:
        st.caption(f"近3走の実測情報：走破 {clock_counts['finish_time']}/{clock_total}・上がり {clock_counts['past_late3f_seconds']}/{clock_total}・上がり順位 {clock_counts['past_late3f_rank']}/{clock_total}・ペース {clock_counts['past_pace']}/{clock_total}・馬場 {clock_counts['past_going']}/{clock_total}・序盤 {clock_counts['past_initial_position']}/{clock_total}・実4角 {clock_counts['past_corner4']}/{clock_total}（未取得は空欄。一括更新で補完）")
    from core.running_evidence import summarize as running_summary
    running = [running_summary(h) for h in view]
    if running:
        st.caption(f"末脚順位確認 {sum(r['late_n'] for r in running)}走／先行粘り確認 {sum(r['pos_n'] for r in running)}走。分母は確認走数、未取得は凡走扱いしません。")
        if not any(r['late_n'] or r['pos_n'] for r in running):
            st.caption("保存済み走行情報なし。上の一括更新ボタンで公開結果を照合してください。")
    score_packet = getattr(result, "_unified_score_display", None)
    if score_packet is not None:
        from core.unified_ai_score import annotate_view
        view = annotate_view(view, score_packet)
        with decision_area:
            st.caption("AI評価順は3着以内を目標とした内部評価のレース内順位です。人気・確率とは異なります。")
            if score_packet.get("version"):
                st.caption("AI評価の基礎版："+str(score_packet["version"]))
            if score_packet.get("status") != "ready":
                st.caption("AI評価未算出：保存された全頭のモデル入力を照合できませんでした。")
            elif score_packet.get("display_only"):
                st.caption("基礎評価（v2）：保存入力から再計算した参考順位。元のAI点・予想記録は保持しています。")
            elif score_packet.get("origin") == "legacy_recomputed":
                st.caption("旧保存入力からAI評価順を再計算。当初予想とは区別して記録します。")
            elif not score_packet.get("prospective_candidate"):
                st.caption("学習・評価期間内の参考計算。事前検証の成績には含めません。")
    from core.axis_model.display import attach as attach_axis_layer
    view = attach_axis_layer(view, getattr(result, "_axis_layer_display", None))
    from core.prestart_display import attach as attach_win_reference
    view = attach_win_reference(view, (result.debug_info or {}).get("independent_ai_v3"), race_id=rid)
    # Store the first pre-start UI projection separately from the fixed 7-way trial.
    try:
        from core.win_evidence.capture import DISPLAY_KEY, KEY as WIN_TRIAL_KEY, display_observation
        original = same_race[0] if len(same_race) == 1 else {}
        if (not getattr(result, "_prediction_practice_context", None)
                and (original.get(WIN_TRIAL_KEY) or {}).get("status") == "ready"
                and DISPLAY_KEY not in original):
            result._win_evidence_display = display_observation(
                view, (result.debug_info or {}).get("independent_ai_v3") or {}, rid, surface="dashboard")
    except Exception:
        pass
    comparison_view = view
    if result.race_mode == "jra":
        from core.pedigree_reference import display_view
        comparison_view = display_view(st, result, view, rid)
        from core.runner_strengths import apply_e
        comparison_view = apply_e(comparison_view)
    from core.dashboard_mark_refresh import receipt as mark_receipt, status as mark_status
    mark_date = result.race_info.get("race_date") or result.race_info.get("date")
    mark_archive = same_race[0] if len(same_race) == 1 else {}
    marks_ready, marks_note = mark_status(view, rid, mark_date, mark_archive, refreshed=detail_update)
    if detail_update and marks_ready:
        result._dashboard_mark_refresh = mark_receipt(view, rid, mark_date)
    # Preserve only the current-class observation needed by class text color.
    # The underlying view / AI / marks and comparison evidence stay unchanged.
    from core.class_font_reference import attach as attach_class_font, KEY as class_font_key
    if result_race_mode(result)=="nar":
        comparison_view=attach_class_font(
            comparison_view,rid,result.race_info or {},mark_archive,
            getattr(result,"_nar_card_reference",None))
    # Archive observed reference evidence separately from the frozen prediction.
    # A post-start refresh must never become a pre-start feature.
    # Merely visiting a race must not create a new observation or trigger export.
    if update_all or newspaper_import:
        try:
            from core.display_evidence_snapshot import observe, new_observations
            observations = observe(
                view, rid, result.race_info.get("race_date") or result.race_info.get("date"),
                (result.debug_info or {}).get("independent_ai_v3"))
            color_refs={str(h["no"]):h[class_font_key] for h in comparison_view if h.get(class_font_key)}
            for ob in observations:
                if ref:=color_refs.get(str(ob.get("horse_no"))):
                    ob[class_font_key]=ref
            result._display_evidence_observations = new_observations(observations, same_race[0] if len(same_race)==1 else {})
            if update_all or newspaper_import:
                measured=sum(sum(run.get("finish_time") is not None for run in row.get("past_runs",[])) for row in observations)
                st.caption(f".keiba保存対象：実測走破タイム {measured}走・新規/更新観測 {len(result._display_evidence_observations)}頭。未取得は欠損のまま。")
            if newspaper_import:
                st.session_state[newspaper_key] = newspaper_digest
        except (ValueError, TypeError, KeyError, OSError):
            st.caption("適性実績の.keiba保存用記録を作成できませんでした。")
    if detail_update and marks_ready:
        # The custom component sends a ready acknowledgement that can interrupt
        # this run. Checkpoint before drawing it, not only in the controller
        # after the component returns.
        from core.dashboard_mark_refresh import stage as stage_mark_refresh
        if not stage_mark_refresh(st.session_state, result, rid):
            st.caption("印の判定記録を保存できませんでした。取得済みの情報のみ表示します。")
    # Mark readiness is UI metadata only; keep the source view unchanged.
    comparison_view = [dict(h, dashboard_marks_ready=marks_ready,
                            dashboard_marks_note=marks_note) for h in comparison_view]
    # Banner-only forecast reading; no mutation of view, saved inputs, or scores.
    comparison_view = [dict(h, compact_banner_pace=banner_pace) for h in comparison_view]
    final_banner = race_banner(comparison_view,rid)
    if final_banner != initial_banner:
        banner_slot.markdown('<div class="dashboard-native-race-banner">'+final_banner+'</div>',unsafe_allow_html=True)
    # Display-only supplemental newspaper observations. Keep the original
    # mark/score projection and all captured research/prestart data untouched.
    if result_race_mode(result)=="nar":
        try:
            from core.game_ui_frames import normalize_name
            from core.mixed_newspaper_display import attach as attach_mixed_newspaper, capture_history,combine_histories
            from core.candidate_profile import day
            mixed_history={}
            packet=(result.debug_info or {}).get("mixed_newspaper_display_history") or {}
            if (isinstance(packet,Mapping) and packet.get("race_id")==str(rid)
                    and day(mark_date) and day(packet.get("date"))==day(mark_date)
                    and isinstance(packet.get("horses"),Mapping) and isinstance(packet.get("names"),Mapping)):
                mixed_history={no:runs for no,runs in packet["horses"].items() if no in names and normalize_name(names[no])==normalize_name(packet["names"].get(no))}
            if newspaper_data:
                uploaded=capture_history(newspaper_data,rid,names,mark_date)
                for no,runs in uploaded.items():
                    mixed_history[no]=combine_histories(mixed_history.get(no,[]),runs,mark_date)
            comparison_view=attach_mixed_newspaper(comparison_view,result.debug_info or {},rid,mark_date,newspaper_history=mixed_history)
        except (ValueError,TypeError,KeyError,AttributeError):
            # A missing/conflicting optional paper cannot obscure the lineup.
            pass
    if result_race_mode(result)=="nar":
        from core.nar_material_display import attach as attach_point_free_materials
        comparison_view=attach_point_free_materials(comparison_view,result.debug_info or {},sources,rid,result.race_info or {})
    with comparison_area:
        result._practice_submission = render_component(comparison_view, rid, None,
            # Quick refresh changes data, not the iframe identity. Full update
            # and manual redraw still remount as before.
            postrace=getattr(result, '_postrace_review', None), refresh=detail_update,
            practice=getattr(result, '_prediction_practice_context', None), external_banner=True)
    if (getattr(result, "_prediction_practice_context", None)
            and isinstance(result._practice_submission, dict)
            and result._practice_submission.get("practice")):
        from core.race_explorer_ui import records as display_records
        from core.race_condition_index_display import restore_display_indices
        result._practice_display = display_records(restore_display_indices(view), career=True)
    # Journal is display research only, after the main lineup is rendered.
    try:
        from core.condition_evidence_capture import render as render_condition_evidence
        render_condition_evidence(st, view, rid,
            result.race_info.get("race_date") or result.race_info.get("date"),
            (result.debug_info or {}).get("independent_ai_v3"), updated=update_all, show_ui=False)
    except Exception:
        if update_all:
            st.caption("条件適性の研究用保存に失敗しました。馬一覧・予想は変更しません。")
    return view


def render_full_field_commentary(result, view):
    """Always visible above the lineup; no separate click or network request."""
    import importlib
    from core import all_field_commentary
    from core.race_development import snapshot
    st.subheader("AIレース考察（走行実績 v4）")
    try:
        st.markdown(importlib.reload(all_field_commentary).render(
            view, snapshot(result).get("pace_prediction")), unsafe_allow_html=True)
    except Exception:
        # A missing or invalid reference must not stop the normal lineup.
        st.caption("考察を表示できませんでした。馬一覧・保存済み考察は引き続き確認できます。")


def render_game_commentary(result, view=None):
    from core.race_development import render_html
    rows = jra_enriched_display_rows(result) if result_race_mode(result) == 'jra' else nar_enriched_display_rows(result)
    st.markdown(render_html(result, mobile=False, display_rows=rows), unsafe_allow_html=True)


def render_colab_style_result(result: PredictionResult) -> Any:
    from core.game_race_ui import theme_css
    st.markdown(theme_css(), unsafe_allow_html=True)
    render_game_prediction(result)
 
    # Old independent purchase decision is no longer generated during display.
    return None


def render_market_compare_result(result: PredictionResult) -> None:
    """Render the normal JRA/NAR Top5 view."""

    render_race_header(result)
    table = market_source_table(result)
    if table.empty:
        st.info("Ver3表示に必要な全頭データを取得できませんでした。")
        return
    st.caption("JRA・NARとも全頭の独立指標を表示。最終評価・印・総合順位は通常画面では使用しません。旧計算値は監査用に保存します。")
    render_market_race_facts(result, table)
    render_full_field_comparison(table, result.race_mode, race_info=getattr(result, "race_info", {}) or {})
    if clean_text(result.race_mode).lower() == "nar":
        render_nar_form_reference_table(
            table, getattr(result, "race_info", {}) or {},
            (getattr(result, "debug_info", None) or {}).get("nar_newspaper_v2_shadow"),
        )
    with st.expander("全頭の詳細情報", expanded=False):
        render_market_full_table(table, result.race_mode)
    with st.expander("旧AI診断・研究メモ（監査）", expanded=False):
        if clean_text(result.race_mode).lower() == "nar":
            render_nar_race_diagnostics(table, result.race_mode, race_info=getattr(result, "race_info", {}) or {}, layout="dashboard")
        else:
            render_jra_race_diagnostics(table, result.race_mode)
    render_market_user_selection(result, table)
    render_market_audit_details(result, table)
    with st.expander("新聞モデル比較（研究・監査のみ）", expanded=False):
        from core.newspaper_v2_ui import render_newspaper_v2_shadow
        render_newspaper_v2_shadow(result)



def render_nar_form_reference_table(
    table: pd.DataFrame, race_info: dict[str, Any], newspaper_shadow: dict[str, Any] | None = None,
) -> None:
    """Independent pre-race NAR research panel; all horses, no marks or Top5 cut."""
    evaluated = evaluate_nar_rows(table.to_dict("records"), race_info, newspaper_shadow)
    if not evaluated:
        return
    records = []
    for row in evaluated:
        old_rank = pick(row, "market_ability_rank", "ability_rank", "nar_pure_ability_rank")
        rank = row.get("nar_form_ref_rank")
        records.append({
            "馬番": horse_no(pick(row, "馬番", "horse_no", "number")),
            "馬名": clean_text(pick(row, "馬名", "horse_name")),
            "純能力順位": old_rank if pd.notna(old_rank) else "—",
            "参考順位": rank if rank is not None else "—",
            "参考スコア": row.get("nar_form_ref_score") if row.get("nar_form_ref_score") is not None else "—",
            "今回4角想定": pick(row, "netkeiba_corner4_rank", "_netkeiba_corner4_rank") or "—",
            "前走4角": row.get("nar_form_ref_prior_corner") or "未取得",
            "前走内容の根拠": row.get("nar_form_ref_reason", ""),
            "再確認材料": row.get("nar_form_ref_flag", ""),
            "ペース実値": row.get("nar_form_ref_pace", "未確認"),
        })
    records.sort(key=lambda x: (x["参考順位"] if isinstance(x["参考順位"], int) else 999, int(x["馬番"] or 999)))
    st.subheader("NAR 前走内容・全頭参考順位（研究）")
    watch = [
        row for row in evaluated
        if "再確認" in str(row.get("nar_form_ref_flag") or "")
    ]
    if watch:
        watch = sorted(
            watch,
            key=lambda row: (
                int(to_float(pick(row, "market_ability_rank", "ability_rank")) or 999),
                int(horse_no(pick(row, "馬番", "horse_no")) or 999),
            ),
        )
        labels = [
            f"{horse_no(pick(row, '馬番', 'horse_no'))}番"
            f" {clean_text(pick(row, '馬名', 'horse_name'))}"
            f"（{row['nar_form_ref_flag'].split(' / ')[0]}）"
            for row in watch[:4]
        ]
        extra = f"、ほか{len(watch) - 4}頭" if len(watch) > 4 else ""
        st.caption("前走内容からの再確認候補： " + " / ".join(labels) + extra)
    st.caption(
        "純能力を土台に、前走着順・競馬新聞の前走4角通過順・着差・今回の4角想定・同会場距離実績・直接対戦・指数変化を控えめに補足。"
        "前走4角は実データがある場合だけ採用。ペース未取得は加減点しません。"
        "これは確率・最終印・買い目ではなく、回収率の改善は未検証です。"
    )
    st.dataframe(pd.DataFrame.from_records(records), use_container_width=True, hide_index=True)




def market_source_table(result: PredictionResult) -> pd.DataFrame:
    for table in (result.overall_table, result.horse_evaluation):
        if isinstance(table, pd.DataFrame) and not table.empty and _has_ver3_display_columns(table):
            merged = merge_market_display_supplements(table.copy(), result)
            display = attach_ver3_display_columns(merged)
            display = attach_shadow_ver3_candidate_columns(
                display,
                getattr(result, "race_mode", ""),
                race_info=getattr(result, "race_info", {}) or {},
            )
            return attach_nar_pure_top5_columns(
                display,
                getattr(result, "race_mode", ""),
                race_info=getattr(result, "race_info", {}) or {},
            )
    return pd.DataFrame()


VER3_MARK_COLUMNS = ("最終印", "表示印", "display_mark", "mark", "印", "ai_current_mark")
VER3_SCORE_COLUMNS = ("_最終印点", "総合評価点", "総合評価", "補正AI点", "final_mark_score", "AI点")
VER3_ABILITY_VALUE_COLUMNS = ("market_ability_score", "ability_value", "saved_ability_value", "能力評価値", "AI点", "ability_display_score", "normalized_ai_score", "raw_score", "ability_score")
VER3_ABILITY_RANK_COLUMNS = ("market_ability_rank", "ability_rank", "saved_ability_rank", "AI順位", "能力順位", "ai_rank")
VER3_RANK_COLUMNS = ("総合評価順位", "ver3_current_evaluation_rank", "_最終印順", "current_evaluation_rank")


def _has_ver3_display_columns(table: pd.DataFrame) -> bool:
    columns = set(table.columns)
    return bool(columns.intersection(VER3_MARK_COLUMNS) or columns.intersection(VER3_SCORE_COLUMNS) or "ability_band_v2" in columns)


def attach_ver3_display_columns(table: pd.DataFrame) -> pd.DataFrame:
    """Attach display aliases without changing saved Ver3 values."""

    result = table.copy()
    result["ver3_final_mark"] = [ver3_mark_text(pick(row, *VER3_MARK_COLUMNS)) for row in result.to_dict("records")]
    result["ver3_ability_value"] = [pick(row, *VER3_ABILITY_VALUE_COLUMNS) for row in result.to_dict("records")]
    result["ver3_ability_rank"] = [pick(row, *VER3_ABILITY_RANK_COLUMNS) for row in result.to_dict("records")]
    rank_series = ver3_current_rank_series(result)
    result["ver3_current_evaluation_rank"] = rank_series
    return result


def attach_shadow_ver3_candidate_columns(
    table: pd.DataFrame,
    race_mode: str,
    *,
    race_info: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Apply only the accepted Shadow candidate to normal display aliases."""

    if clean_text(race_mode).lower() != "jra" or table.empty:
        return table
    result = table.copy()
    try:
        evaluated = evaluate_shadow_ver3_race(result.to_dict("records"), "jra", race_info or {}).get("candidate_b", [])
    except Exception:
        return result
    by_no = {horse_no(pick(row, "horse_no", "馬番", "馬", "number")): row for row in evaluated}
    if not by_no:
        return result
    result["baseline_ver3_final_mark"] = result.get("ver3_final_mark", pd.Series("", index=result.index))
    result["baseline_ver3_current_evaluation_rank"] = result.get(
        "ver3_current_evaluation_rank",
        pd.Series(pd.NA, index=result.index),
    )
    result["shadow_ver3_candidate"] = "jra_candidate_b"
    for index, row in result.iterrows():
        key = horse_no(pick(row.to_dict(), "馬番", "馬", "horse_no", "number"))
        candidate = by_no.get(key)
        if not candidate:
            continue
        result.at[index, "ver3_final_mark"] = clean_text(candidate.get("candidate_b_mark"))
        result.at[index, "ver3_current_evaluation_rank"] = candidate.get("candidate_b_rank")
        result.at[index, "shadow_ver3_candidate_score"] = candidate.get("candidate_b_score")
        result.at[index, "shadow_reproducibility"] = candidate.get("shadow_reproducibility")
        result.at[index, "shadow_reproducibility_reason"] = candidate.get("shadow_reproducibility_reason")
        result.at[index, "shadow_state_eval"] = candidate.get("shadow_state_eval")
        result.at[index, "shadow_state_reason"] = candidate.get("shadow_state_reason")
        result.at[index, "shadow_pace_eval"] = candidate.get("shadow_pace_eval")
        result.at[index, "shadow_pace_reason"] = candidate.get("shadow_pace_reason")
        reason_parts = [
            clean_text(candidate.get("shadow_reproducibility_reason")),
            clean_text(candidate.get("shadow_state_reason")),
            clean_text(candidate.get("shadow_pace_reason")),
        ]
        result.at[index, "shadow_ver3_candidate_reason"] = " / ".join(part for part in reason_parts if part)
    return result


def attach_nar_pure_top5_columns(
    table: pd.DataFrame,
    race_mode: str,
    *,
    race_info: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Attach official NAR pure-ability Top5 aliases for display/export."""

    if clean_text(race_mode).lower() != "nar" or table.empty:
        return table
    result = table.copy()
    try:
        comparison = build_full_field_comparison(
            result.to_dict("records"),
            race_mode="nar",
            sort_mode="horse_number",
            race_info=race_info or {},
        )
    except Exception:
        return result
    rows = comparison.get("rows") if isinstance(comparison, dict) else []
    by_no = {
        normalize_horse_number_key(row.get("number")): row
        for row in rows or []
        if isinstance(row, dict) and normalize_horse_number_key(row.get("number"))
    }
    fields = (
        "nar_pure_ability_score",
        "nar_pure_ability_rank",
        "nar_ability_gap_from_top",
        "nar_top5_rank",
        "nar_top5_score",
        "nar_top5_mark",
        "nar_top5_role",
        "nar_top5_reason",
        "nar_pure_top5",
        "nar_ver3_top5",
        "nar_top5_swap_status",
        "nar_warning_candidate",
        "nar_warning_reason",
        "partner_trust_score",
        "partner_trust_level",
        "partner_trust_reason",
        "race_purchase_judgement",
        "race_purchase_label",
        "race_purchase_score",
        "race_purchase_reason",
        "ability_gap_1_2",
        "ability_gap_1_2_level",
        "honmei_market_rank",
        "honmei_odds",
        "win_bet_allowed",
        "win_bet_block_reason",
        "trusted_partner_count",
        "recommended_ticket_mode",
        "top5_data_shortage_count",
        "baseline_ver3_final_mark",
        "baseline_ver3_current_evaluation_rank",
        "ver3_score",
    )
    for index, row in result.iterrows():
        key = normalize_horse_number_key(pick(row.to_dict(), "馬番", "馬", "horse_no", "number"))
        comparison_row = by_no.get(key)
        if not comparison_row:
            continue
        for field in fields:
            if field in comparison_row:
                result.at[index, field] = comparison_row.get(field)
    return result


def ver3_current_rank_series(table: pd.DataFrame) -> pd.Series:
    explicit = first_numeric_series(table, ("総合評価順位", "ver3_current_evaluation_rank"))
    if explicit is not None and explicit.notna().any():
        return explicit
    score = first_numeric_series(table, VER3_SCORE_COLUMNS)
    if score is not None and score.notna().any():
        return score.rank(method="min", ascending=False)
    fallback = first_numeric_series(table, ("current_evaluation_rank", "_最終印順"))
    if fallback is not None:
        return fallback
    return pd.Series(pd.NA, index=table.index, dtype="object")


def first_numeric_series(table: pd.DataFrame, columns: tuple[str, ...]) -> pd.Series | None:
    for column in columns:
        if column in table.columns:
            series = pd.to_numeric(table[column], errors="coerce")
            if series.notna().any():
                return series
    return None


def ver3_mark_text(value: Any) -> str:
    mark = clean_text(value)
    return "" if mark in {"無印", "-", "—", "なし"} else mark


MARKET_DISPLAY_SUPPLEMENT_COLUMNS = (
    "騎手詳細",
    "jockey_detail",
    "騎手継続/乗替",
    "jockey_change",
    "_display_previous_jockey",
    "_previous_jockey",
    "前走騎手",
    "previous_jockey",
    "_previous_jockey_id",
    "previous_jockey_id",
    "前走騎手ID",
    "_display_current_jockey",
    "_current_jockey",
    "_current_jockey_id",
    "current_jockey_id",
    "jockey_id",
    "jockey_display_market",
    "_jockey_course_win_rate",
    "_jockey_course_quinella_rate",
    "_jockey_course_place_rate",
    "_jockey_course_starts",
    "_jockey_course_condition",
    "_jockey_course_source",
    "jockey_course_win_rate",
    "jockey_course_top2_rate",
    "jockey_course_top3_rate",
    "jockey_course_runs",
    "jockey_course_rank",
    "jockey_watch",
    "jockey_upgrade_candidate",
    "netkeiba_pace",
    "netkeiba_start_position",
    "netkeiba_start_rank",
    "netkeiba_corner3_position",
    "netkeiba_corner3_rank",
    "netkeiba_corner4_position",
    "netkeiba_corner4_rank",
    "_netkeiba_corner4_rank",
    "nar_position_bonus_shadow",
    "nar_corner4_reference_win_rate",
    "netkeiba_old_style",
    "netkeiba_position_path",
    "netkeiba_corner4_front",
    "netkeiba_position_agreement",
    "netkeiba_pace_watch",
    "netkeiba_position_watch",
    "netkeiba_position_disagreement",
    "jockey_course_place_rate",
    "騎手コース複勝率",
    "jockey_course_stats_market",
    "jockey_course_sample_market",
    "_display_current_load_weight",
    "_current_load_weight",
    "_display_previous_load_weight",
    "_previous_load_weight",
    "_display_load_weight_change",
    "_load_weight_change",
    "斤量詳細",
    "weight_detail",
    "★最高指数",
    "star_max_index",
    "★最高",
)


def merge_market_display_supplements(table: pd.DataFrame, result: PredictionResult) -> pd.DataFrame:
    """Fill display-only fields from the sibling prediction table by horse number."""

    merged = table.copy()
    sources = [getattr(result, "overall_table", None), getattr(result, "horse_evaluation", None)]
    for source in sources:
        if source is None or not isinstance(source, pd.DataFrame) or source.empty or source is table:
            continue
        supplemental = {
            horse_no(pick(row, "馬番", "馬", "horse_no", "horse_number")): row
            for row in source.to_dict("records")
        }
        for index, row in merged.iterrows():
            key = horse_no(pick(row.to_dict(), "馬番", "馬", "horse_no", "horse_number"))
            if not key or key not in supplemental:
                continue
            extra = supplemental[key]
            for column in MARKET_DISPLAY_SUPPLEMENT_COLUMNS:
                if column not in extra:
                    continue
                if column not in merged.columns:
                    merged[column] = pd.Series([None] * len(merged), index=merged.index, dtype="object")
                current_value = merged.at[index, column]
                extra_value = extra[column]
                prefer_jockey_rate = (
                    column == "jockey_display_market"
                    and "複" not in clean_text(current_value)
                    and "複" in clean_text(extra_value)
                )
                prefer_real_jockey_stats = (
                    column == "jockey_course_stats_market"
                    and clean_text(current_value) in {"", "騎手成績なし", "取得不能"}
                    and clean_text(extra_value) not in {"", "騎手成績なし", "取得不能"}
                )
                if is_missing_value(current_value) or prefer_jockey_rate or prefer_real_jockey_stats:
                    merged.at[index, column] = extra[column]
    return merged


def render_market_band_prices(table: pd.DataFrame) -> None:
    st.subheader("能力帯 × 単勝オッズ")
    rows_by_band = price_band_rows(table)
    blocks = []
    for band in ("AA", "A", "B", "C", "Z"):
        horse_bits = []
        for item in rows_by_band.get(band, []):
            odds = "—" if item.get("odds") is None else f"{float(item['odds']):.1f}倍"
            horse_bits.append(
                '<span class="ka-market-price">'
                f"{plain_text_to_html(item.get('horse_no') or '—')} {plain_text_to_html(odds)}"
                "</span>"
            )
        body = "".join(horse_bits) or '<span class="ka-muted">該当なし</span>'
        blocks.append(
            '<div class="ka-market-band">'
            f'<div class="ka-market-band-label">{band}</div><div>{body}</div>'
            "</div>"
        )
    st.markdown('<div class="ka-dashboard-card">' + "".join(blocks) + "</div>", unsafe_allow_html=True)
    st.caption("帯内はオッズ順です。価格差を数値で示すだけで、買い・VALUE等の判定は行いません。")


def render_market_race_facts(result: PredictionResult, table: pd.DataFrame) -> None:
    st.subheader("レースの事実整理")
    all_debug = getattr(result, "debug_info", {}) or {}
    debug = (all_debug.get("market_compare") or {})
    # The facts panel must not promote a final rank, marks, or Top5 picks.
    # Past model outputs remain in debug/audit for historical verification.
    ability_rows = []
    for horse in table.to_dict("records"):
        ability = to_float(pick(horse, "market_ability_score", "ver3_ability_core", "能力評価値"))
        if ability is not None:
            ability_rows.append((float(ability), horse_no(pick(horse, "馬番", "馬", "horse_no")), clean_text(pick(horse, "馬名"))))
    ability_rows.sort(key=lambda x: (-x[0], int(x[1] or 999)))
    st.caption(
        f"出走馬 {len(table)}頭 / 純能力取得 {len(ability_rows)}頭"
        + (f" / 純能力首位：{ability_rows[0][1]}番 {ability_rows[0][2]}（{ability_rows[0][0]:.1f}）" if ability_rows else "")
        + "。この欄は事実の整理のみで、最終評価ではありません。"
    )
    course = all_debug.get("course_materials") if isinstance(all_debug.get("course_materials"), dict) else {}
    pace = debug.get("pace") or race_pace_snapshot(table)
    horses = pace.get("horses") or {}
    counts = pace.get("counts") or {}
    provider_pace = clean_text(course.get("pace"))
    if result.race_mode == "nar":
        lap_status = clean_text(course.get("lap_prediction_status")).lower()
        if not lap_status:
            for horse in table.to_dict("records"):
                lap_status = clean_text(pick(horse, "_lap_prediction_status", "lap_prediction_status_market")).lower()
                if lap_status:
                    break
        if any(term in lap_status for term in ("実値なし", "未取得", "存在しない", "missing", "unavailable")):
            provider_pace = ""
    pace_label = {"H": "ハイペース", "M": "平均ペース", "S": "スローペース"}.get(provider_pace, "")
    front_count = int(counts.get("逃", 0)) + int(counts.get("先", 0))
    course_lines: list[str] = []
    condition = clean_text(course.get("course_condition"))
    if condition:
        course_lines.append(condition)
    if pace_label:
        course_lines.append(f"想定：{pace_label}")
    else:
        course_lines.append(f"想定：{clean_text(pace.get('scenario')) or '判定保留'}")
    if front_count >= 3:
        course_lines.append("先行馬多数")
        if provider_pace == "H":
            course_lines.append("→ 前半は流れやすく、差し馬に展開利の可能性")
    favorable = clean_text(course.get("favorable_position_label"))
    if favorable:
        course_lines.append(f"4角傾向：{favorable}")
    favorite_numbers = [str(item.get("horse_number")) for item in course.get("favorable_horses", []) if item.get("horse_number")]
    if favorite_numbers:
        course_lines.append("推定有利馬：" + "・".join(favorite_numbers))
    st.markdown(
        '<div class="ka-section"><b>今回のコース/展開</b><br>'
        + "<br>".join(plain_text_to_html(line) for line in course_lines)
        + "</div>",
        unsafe_allow_html=True,
    )
    if result.race_mode == "nar" and not provider_pace:
        st.caption("地方のペース実値は未確認。先行馬の構成から見た参考展開のみ表示しています。")


def render_nar_race_diagnostics(
    table: pd.DataFrame,
    race_mode: str,
    *,
    race_info: dict[str, Any] | None = None,
    layout: str = "mobile",
) -> None:
    diagnostics = build_nar_race_diagnostics(
        table.to_dict("records"),
        race_mode=race_mode,
        race_info=race_info or {},
    )
    if not diagnostics.get("show"):
        return
    st.subheader("🔍 AIレース診断")
    summary = diagnostics.get("summary") if isinstance(diagnostics.get("summary"), dict) else {}
    summary_lines = [
        f"想定ペース：{clean_text(diagnostics.get('pace')) or '—'}",
        f"勝ち候補：{nar_summary_text(summary.get('win_candidates'))}",
        f"4角前方：{nar_summary_text(summary.get('front_at_4c'))}",
        f"相手本線：{nar_summary_text(summary.get('main_partners'))}",
        f"能力外警戒：{nar_summary_text(summary.get('ability_outside_watch'))}",
        f"データ不足警戒：{nar_summary_text(summary.get('data_insufficient_watch'))}",
    ]
    st.markdown(
        '<div class="ka-dashboard-card">'
        + "<br>".join(plain_text_to_html(line) for line in summary_lines)
        + '<div class="ka-note">研究中の診断です。購入条件ではありません。</div>'
        + "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(nar_diagnostic_unified_html(diagnostics), unsafe_allow_html=True)
    render_nar_position_flow(diagnostics, layout=layout)


def render_jra_race_diagnostics(table: pd.DataFrame, race_mode: str) -> None:
    if clean_text(race_mode).lower() != "jra":
        return
    rows = table.to_dict("records")
    labels: list[str] = []
    warnings: list[str] = []
    for row in rows:
        top_label = clean_text(pick(row, "ability_top_match_label"))
        if top_label:
            labels.append(top_label)
        warning = clean_text(pick(row, "ability_unmarked_warning"))
        if warning:
            horse = join_nonempty([horse_no(pick(row, "馬番", "馬")), pick(row, "馬名")], sep=" ")
            warnings.append(f"{horse}：{warning}")
    if not labels and not warnings:
        return
    body: list[str] = []
    if labels:
        body.append("能力1位確認：" + " / ".join(unique_nonempty(labels)))
    if warnings:
        body.append("既存alert：" + "<br>".join(plain_text_to_html(line) for line in warnings))
    st.subheader("🔍 AIレース診断")
    st.markdown(
        '<div class="ka-dashboard-card">'
        + "<br>".join(line if "<br>" in line else plain_text_to_html(line) for line in body)
        + '<div class="ka-note">保存済みのJRA alertを表示しています。印・評価は変更しません。</div>'
        + "</div>",
        unsafe_allow_html=True,
    )


def nar_summary_text(values: Any) -> str:
    if not isinstance(values, list) or not values:
        return "—"
    return " / ".join(clean_text(value) for value in values if clean_text(value)) or "—"


def nar_diagnostic_card_html(
    title: str,
    horses: list[dict[str, Any]],
    category: str,
    empty_text: str,
    *,
    include_title: bool = True,
) -> str:
    blocks = []
    if include_title:
        blocks.append(f'<div class="ka-nar-diagnostic-title">{plain_text_to_html(title)}</div>')
    if not horses:
        blocks.append(f'<div class="ka-nar-diagnostic-item ka-muted">{plain_text_to_html(empty_text)}</div>')
    for horse in horses:
        reason = category_reason(horse, category)
        blocks.append(
            '<div class="ka-nar-diagnostic-item">'
            f'<b>{plain_text_to_html(diagnostic_line(horse))}</b>'
            + (f'<br><span class="ka-muted">{plain_text_to_html(reason)}</span>' if reason else "")
            + "</div>"
        )
    return f'<div class="ka-nar-diagnostic-card {category}">' + "".join(blocks) + "</div>"


def nar_diagnostic_unified_html(diagnostics: dict[str, Any]) -> str:
    category_sets = {
        "勝ち候補": {clean_text(horse.get("number")) for horse in diagnostics.get("win_candidates") or []},
        "相手本線": {clean_text(horse.get("number")) for horse in diagnostics.get("main_partners") or []},
        "4角前": {clean_text(horse.get("number")) for horse in diagnostics.get("pace_watch") or []},
        "能力外警戒": {clean_text(horse.get("number")) for horse in diagnostics.get("ability_outside_watch") or []},
        "データ不足": {clean_text(horse.get("number")) for horse in diagnostics.get("data_insufficient_watch") or []},
    }
    horses = diagnostics.get("horses") or []
    rows: list[str] = []
    for horse in sorted(
        horses,
        key=lambda item: (
            item.get("ability_rank") if item.get("ability_rank") is not None else 999,
            item.get("current_evaluation_rank") if item.get("current_evaluation_rank") is not None else 999,
            to_float(item.get("number")) or 999,
        ),
    ):
        number = clean_text(horse.get("number"))
        badges = [label for label, members in category_sets.items() if number in members]
        if not badges:
            continue
        badge_html = "".join(
            f'<span class="ka-comparison-tag plus">{plain_text_to_html(label)}</span>'
            for label in badges
        )
        rows.append(
            '<div class="ka-nar-diagnostic-item">'
            f'<b>{plain_text_to_html(diagnostic_line(horse))}</b><br>{badge_html}'
            "</div>"
        )
    if not rows:
        rows.append('<div class="ka-nar-diagnostic-item ka-muted">該当馬なし</div>')
    return '<div class="ka-nar-diagnostic-card">' + "".join(rows) + "</div>"


def render_nar_position_flow(diagnostics: dict[str, Any], *, layout: str = "mobile") -> None:
    positions = diagnostics.get("positions") if isinstance(diagnostics.get("positions"), dict) else {}
    if not positions:
        return
    st.subheader("展開イメージ")
    st.caption("保存済み位置予測を表示しています。購入条件ではありません。")
    st.markdown(nar_position_stage_html("4コーナー", positions.get("corner4") or {}), unsafe_allow_html=True)
    with st.expander("スタート・3コーナーを見る", expanded=False):
        st.markdown(nar_position_stage_html("スタート", positions.get("start") or {}), unsafe_allow_html=True)
        st.markdown(nar_position_stage_html("3コーナー", positions.get("corner3") or {}), unsafe_allow_html=True)


def nar_position_stage_html(title: str, groups: dict[str, list[dict[str, str]]]) -> str:
    lines = [f'<div class="ka-nar-diagnostic-title">{plain_text_to_html(title)}</div>']
    for group in ("front", "middle", "back", "unknown"):
        horses = groups.get(group) or []
        if not horses and group == "unknown":
            continue
        pills = "".join(
            f'<span class="ka-horse-pill">{plain_text_to_html(clean_text(item.get("number")) or "—")}</span>'
            for item in horses
            if clean_text(item.get("number"))
        ) or '<span class="ka-muted">—</span>'
        lines.append(
            '<div class="ka-position-line">'
            f'<b>{plain_text_to_html(position_group_label(group))}</b><div>{pills}</div>'
            "</div>"
        )
    return '<div class="ka-position-stage">' + "".join(lines) + "</div>"


def render_full_field_comparison(
    table: pd.DataFrame,
    race_mode: str,
    *,
    race_info: dict[str, Any] | None = None,
) -> None:
    """Primary JRA/NAR full-field display: independent evidence, not final scores.

    Legacy Top5/mark calculations remain unchanged and available in debug/audit.
    """
    mode = clean_text(race_mode).lower()
    comparison = build_full_field_comparison(
        table.to_dict("records"), race_mode=mode,
        sort_mode="horse_number", race_info=race_info or {},
    )
    rows = list(comparison.get("rows") or [])
    if not rows:
        st.info("全頭比較の材料を取得できませんでした。")
        return

    def number_or(value: Any, fallback: float) -> float:
        direct = to_float(value)
        if direct is not None:
            return float(direct)
        # Text indices may be formatted as '63 / 1位'. Parse only the
        # leading *score*, never accidentally parse a trailing rank.
        match = re.match(r"^\s*(-?\d+(?:\.\d+)?)", clean_text(value))
        return float(match.group(1)) if match else fallback

    raw = {
        normalize_horse_number_key(pick(row, "馬番", "馬", "horse_no", "number")): row
        for row in table.to_dict("records")
    }

    def sort_key(horse: dict[str, Any], selected: str) -> tuple[float, ...]:
        no = number_or(horse.get("number"), 999)
        ability = number_or(horse.get("ability_rank"), 999)
        original = raw.get(normalize_horse_number_key(horse.get("number")), {})
        corner = number_or(pick(original, "netkeiba_corner4_rank", "_netkeiba_corner4_rank"), 999)
        if selected == "純能力順":
            return (ability, no)
        if selected == "4角想定順":
            return (corner, ability, no)
        if selected == "コース指数順":
            return (-number_or(horse.get("course_index"), -999999), ability, no)
        if selected == "距離指数順":
            return (-number_or(horse.get("distance_index"), -999999), ability, no)
        return (no,)

    def display_ability(horse: dict[str, Any]) -> str:
        main = horse.get("jra_pure_ability_score") if mode == "jra" else horse.get("nar_pure_ability_score")
        return number_display(main if main is not None else horse.get("ability_value"))

    def display_corner(horse: dict[str, Any]) -> str:
        original = raw.get(normalize_horse_number_key(horse.get("number")), {})
        rank = number_or(pick(original, "netkeiba_corner4_rank", "_netkeiba_corner4_rank"), 999)
        rank_text = f"{int(rank)}位 / " if rank < 999 else ""
        label = clean_text(horse.get("corner4_display"))
        if not label:
            label = comparison_position_icon(clean_text(horse.get("corner4_group")))
        return rank_text + label

    st.subheader("全頭横比較")
    st.caption("最終評価・印による並び替えはしません。純能力、コース・距離、4角、近走、騎手などをそれぞれ独立して比較します。")
    sort_options = ["馬番順", "純能力順", "コース指数順", "距離指数順", "4角想定順"]
    selected = st.selectbox(
        "表示順", sort_options, index=0,
        key=full_field_comparison_sort_key(table, race_mode) + "_independent",
    )
    rows = sorted(rows, key=lambda horse: sort_key(horse, selected))
    metrics: list[tuple[str, str, Any]] = [
        ("純能力", "", display_ability),
        ("純能力順位", "", lambda h: rank_display(h.get("ability_rank"))),
        ("コース指数", "", lambda h: clean_text(h.get("course_index")) or "—"),
        ("距離指数", "", lambda h: clean_text(h.get("distance_index")) or "—"),
        ("4角想定", "position", display_corner),
        ("脚質", "", lambda h: clean_text(h.get("running_style")) or "—"),
        ("近3走指数", "", lambda h: clean_text(h.get("recent3_indices")) or "—"),
        ("近3走条件", "", lambda h: clean_text(h.get("recent3_conditions")) or "—"),
        ("同距離実績", "", lambda h: clean_text(h.get("same_distance")) or "—"),
        ("同コース実績", "", lambda h: clean_text(h.get("same_course")) or "—"),
        ("騎手・乗替・複勝率", "", comparison_jockey_info_text),
        ("斤量", "", lambda h: clean_text(h.get("weight")) or "—"),
        ("休養・間隔", "", lambda h: clean_text(h.get("interval")) or "—"),
        ("クラス実績", "", lambda h: clean_text(h.get("class_record")) or "—"),
    ]
    if mode == "jra":
        metrics.extend([
            ("同回り", "", lambda h: clean_text(h.get("same_turn_display")) or "—"),
            ("調教", "", lambda h: clean_text(h.get("training")) or "—"),
            ("厩舎コメント", "", lambda h: clean_text(h.get("stable_comment")) or "—"),
        ])
    else:
        metrics.extend([
            ("前走相手", "", lambda h: clean_text(h.get("matchup")) or "—"),
            ("転入状態", "", lambda h: clean_text(h.get("transfer_status")) or "—"),
        ])
    metrics.extend([
        ("プラス材料", "plus", lambda h: h.get("positive_tags") or []),
        ("不安材料", "minus", lambda h: h.get("negative_tags") or []),
    ])
    # Blank mark key deliberately omits marks in every horse header.
    st.markdown(
        comparison_table_html(rows, metrics, mark_key="_no_final_mark_display"),
        unsafe_allow_html=True,
    )


def ver3_conclusion_html(comparison: dict[str, Any]) -> str:
    """Render the single normal-screen conclusion from saved Ver3 fields."""

    rows = [row for row in comparison.get("rows", []) if isinstance(row, dict) and clean_text(row.get("mark"))]
    rows = sorted(
        rows,
        key=lambda horse: (
            to_float(horse.get("current_evaluation_rank")) if to_float(horse.get("current_evaluation_rank")) is not None else 999,
            final_mark_sort_value(horse.get("mark")),
            to_float(horse.get("ability_rank")) if to_float(horse.get("ability_rank")) is not None else 999,
            horse_no(horse.get("number")) or 999,
        ),
    )
    cards = []
    for horse in rows:
        title = " ".join(
            part
            for part in (
                clean_text(horse.get("mark")),
                clean_text(horse.get("number")),
                clean_text(horse.get("sex_age")),
                clean_text(horse.get("name")),
            )
            if part
        )
        cards.append(
            '<div class="ka-recommend-card">'
            f'<b>{plain_text_to_html(title or "—")}</b>'
            f'<div class="ka-note">Ver3今回評価 {plain_text_to_html(rank_display(horse.get("current_evaluation_rank")))}</div>'
            '</div>'
        )
    body = "".join(cards) or '<div class="ka-note">Ver3の保存印がある馬はありません。</div>'
    return (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">今回の結論（Ver3高度設定）</div>'
        '<div class="ka-recommend-grid">'
        + body
        + '</div></div>'
    )


def jra_comparison_from_result(result: PredictionResult, *, sort_mode: str = "current") -> dict[str, Any]:
    from core.jra_formal_snapshot import saved_formal_comparison
    saved = saved_formal_comparison(result)
    if saved is not None:
        return saved
    rows = result_rows(result)
    if not rows:
        return {"rows": [], "race_mode": "jra"}
    return build_full_field_comparison(
        rows,
        race_mode="jra",
        sort_mode=sort_mode,
        race_info=getattr(result, "race_info", {}) or {},
    )


def conclusion_horse_cards(result: PredictionResult, selected: list[dict[str, Any]], rows: list[dict[str, Any]]) -> str:
    materials = material_map(result)
    sources = {horse_key(h): h for h in (result.overall_table.to_dict('records') if result.overall_table is not None else [])}
    rows = annotate_supplementary(rows, list(sources.values()), result.race_mode, getattr(result, 'race_info', {}) or {})
    enriched = {horse_key(h): h for h in display_index_rows(rows, list(sources.values()), getattr(result, "race_info", {}) or {}, result.race_mode)}
    if result.race_mode == 'jra':
        enriched = {horse_key(h): h for h in official_jra_result_rows(result, list(enriched.values()))}
        from core.jra_final_mark import final_mark_sort_key
        selected = sorted(selected, key=lambda h: final_mark_sort_key(enriched.get(horse_key(h), {})))
    cards, seen = [], set()
    for item in selected:
        key = horse_key(item)
        if not key or key in seen:
            continue
        seen.add(key)
        row = dict(sources.get(key, {})); row.update(enriched.get(key, {}))
        ability = pick(row, 'nar_pure_ability_score', 'jra_pure_ability_score', 'market_ability_score', 'ability_value')
        rank = canonical_nar_ability_rank(row) if result.race_mode == 'nar' else pick(row, 'jra_pure_ability_rank', '_v1_ability_rank', 'market_ability_rank', 'ability_rank')
        mark = display_mark_from_row(row, result.race_mode)
        role = item.get('card_role') or ''
        if role in ('条件適性救済', '注目馬'):
            mark = '✔︎'
        stars = recent_condition_stars(sources.get(key, row), getattr(result, 'race_info', {}) or {})
        conditions = ' / '.join(x for x in [stars['★'], stars['☆']] if x != '—') or '—'
        lines = [f"純能力 {format_number(ability) or '—'}（{rank_display(rank)}）",
                 f"単勝 {format_odds(pick(row, '単勝オッズ', 'オッズ', '単勝', 'actual_odds')) or '—'}",
                 '相手信頼度 ' + (clean_text(row.get('partner_trust_level')) or '—'),
                 sex_age_text(row) + '　' + load_weight_text(row),
                 '騎手：' + jockey_text(row), jockey_place_text(row), clean_text(row.get('jockey_positive_reason')),
                 '脚質：' + short_running_style(row), 'netkeiba想定：' + netkeiba_position_text(row)]
        if result.race_mode == 'nar':
            lines.insert(0, 'NAR最終順位 ' + (rank_display(row.get('nar_final_rank')) if row.get('pure_ability_top5_group') else '—（正式Top5圏外）'))
            lines.insert(0, NAR_WINPROB_LABEL + ' ' + nar_probability_text(row))
            rate = nar_position_reference(row)['nar_corner4_reference_win_rate']
            if rate is not None:
                lines.append(f'4角参考勝率 {rate:.1f}%（71Rバックテスト参考）')
        else:
            lines.insert(1, JRA_WIN_PROB_LABEL + " " + probability_text(row))
            lines.insert(0, official_jra_text(row))
            lines.append(f"位置bonus {float(row.get('jra_position_bonus') or 0):+.1f}")
        cards.append(dict(number=key, name=pick(row, 'name', '馬名') or item.get('name', ''), mark=mark, role=role, lines=lines,
                          evaluation_html=card_evaluation_html(row, result.race_mode, materials.get(key)), badges_html=index_badges_html(row), conditions='条件材料：' + conditions, support_html=condition_support_html(row, result.race_mode)))
    return recommended_cards_html(cards)


def render_jra_top5_result_summary(result: PredictionResult) -> None:
    comparison = jra_comparison_from_result(result, sort_mode="current")
    navigation = build_jra_purchase_navigation(
        jra_enriched_display_rows(result, comparison=comparison), race_mode=result.race_mode,
        race_info=getattr(result, "race_info", {}) or {},
        saved_rows=result.overall_table.to_dict("records") if result.overall_table is not None else [],
    )
    markup = jra_purchase_navigation_html(navigation).replace("JRA 最終購入判断", "今回の結論")
    markup = markup.replace(str(navigation.get("purchase_grade")) + " " + str(navigation.get("purchase_label")), str(navigation.get("purchase_grade")) + "｜" + str(navigation.get("purchase_label")))
    selected = []
    for role, horses in navigation.get('buy_groups', {}).items():
        selected.extend(dict(h, card_role=role) for h in horses)
    selected.extend(dict(h, card_role='穴注意') for h in navigation.get('hole_attention', []))
    cards = ""  # Profiles are shown below the all-horse table.
    if markup:
        st.markdown(markup + cards, unsafe_allow_html=True)


def nar_comparison_from_result(result: PredictionResult, *, sort_mode: str = "current") -> dict[str, Any]:
    rows = result_rows(result)
    if not rows:
        return {"rows": [], "race_mode": "nar"}
    comparison = build_full_field_comparison(
        rows,
        race_mode="nar",
        sort_mode=sort_mode,
        race_info=getattr(result, "race_info", {}) or {},
    )

    comparison["condition_rescue"] = []
    return comparison


def render_nar_top5_result_summary(result: PredictionResult) -> None:
    comparison = nar_comparison_from_result(result, sort_mode="current")
    if comparison.get("rows"):
        markup = nar_purchase_judgement_html(comparison).replace("NAR 最終購入判断", "今回の結論")
        for grade in ("A", "B", "C", "D"):
            markup = markup.replace(grade + " ", grade + "｜", 1)
        warnings = [h for h in comparison['rows'] if h.get('nar_check_selected') and not h.get('pure_ability_top5_group')]
        warning_text = ' / '.join(horse_label_for_summary(h) for h in warnings) or 'なし'
        markup = markup.replace('<details>', '<p><b>✓ 追加ヒモ候補（正式Top5圏外）</b>：' + plain_text_to_html(warning_text) + '</p><details>', 1)
        selected = [dict(h, card_role=clean_text(h.get('nar_top5_role')) or '相手候補') for h in comparison['rows'] if h.get('pure_ability_top5_group')]
        selected.extend(dict(h, card_role='条件適性救済') for h in comparison.get('condition_rescue', []))
        selected.extend(dict(h, card_role='追加ヒモ候補（正式Top5圏外）') for h in warnings)
        cards = ""  # Profiles are shown below the all-horse table.
        st.markdown(markup + cards, unsafe_allow_html=True)


def jra_top5_summary_lines(comparison: dict[str, Any]) -> list[str]:
    rows = [row for row in comparison.get("rows") or [] if isinstance(row, dict)]
    if not rows:
        return ["JRA Top5評価に必要な出走馬データを確認できません。"]
    top_rows = sorted(rows, key=jra_top5_row_sort_key)
    top5 = [row for row in top_rows if to_float(row.get("v1_final_rank")) is not None and to_float(row.get("v1_final_rank")) <= 5]
    if not top5:
        top5 = top_rows[:5]
    ability_sorted = sorted(
        rows,
        key=lambda row: (
            -(to_float(row.get("jra_pure_ability_score")) if to_float(row.get("jra_pure_ability_score")) is not None else -9999.0),
            int(to_float(row.get("number")) or 999),
        ),
    )
    top_ability = ability_sorted[0] if ability_sorted else {}
    second_ability = ability_sorted[1] if len(ability_sorted) > 1 else {}
    gap = None
    if top_ability and second_ability:
        first = to_float(top_ability.get("jra_pure_ability_score"))
        second = to_float(second_ability.get("jra_pure_ability_score"))
        if first is not None and second is not None:
            gap = first - second
    strong_repro = [row for row in rows if clean_text(row.get("v1_reproducibility")) in {"S", "A"}]
    top5_pace_front = [row for row in top5 if clean_text(row.get("v1_pace_eval")) == "○"]
    warnings = jra_warning_rows(rows)
    leader = top5[0] if top5 else {}
    return [
        "純能力＋再現性＋展開＋調教でTop5を評価。状態は参考表示でスコアには加算しません。",
        "純能力首位："
        + horse_label_for_summary(top_ability)
        + (f"、2位との差{gap:.1f}" if gap is not None else "、2位との差—"),
        "Top5首位："
        + horse_label_for_summary(leader)
        + f"（{number_display(leader.get('jra_top5_score'))}）",
        f"再現性S/A：{len(strong_repro)}頭、Top5内の展開○：{len(top5_pace_front)}頭、注意馬：{len(warnings)}頭",
    ]


def nar_top5_summary_lines(comparison: dict[str, Any]) -> list[str]:
    rows = [row for row in comparison.get("rows") or [] if isinstance(row, dict)]
    if not rows:
        return ["NAR Top5評価に必要な出走馬データを確認できません。"]
    top_rows = sorted(rows, key=nar_top5_row_sort_key)
    top5 = [row for row in top_rows if row.get("pure_ability_top5_group")]
    ability_sorted = sorted(
        rows,
        key=lambda row: (
            -(to_float(row.get("nar_pure_ability_score")) if to_float(row.get("nar_pure_ability_score")) is not None else -9999.0),
            int(to_float(row.get("number")) or 999),
        ),
    )
    top_ability = ability_sorted[0] if ability_sorted else {}
    second_ability = ability_sorted[1] if len(ability_sorted) > 1 else {}
    gap = None
    if top_ability and second_ability:
        first = to_float(top_ability.get("nar_pure_ability_score"))
        second = to_float(second_ability.get("nar_pure_ability_score"))
        if first is not None and second is not None:
            gap = first - second
    leader = top5[0] if top5 else {}
    front_top5 = [row for row in top5 if nar_row_position_group(row) == "front"]
    warnings = nar_warning_rows(rows)
    gap_text = f"{gap:.1f}（{nar_ability_gap_label(gap)}）" if gap is not None else "—（判定保留）"
    return [
        "NARは純能力Top5圏（5位同着を含む）を保護し、圏内を能力＋4角で再順位します。",
        "純能力首位："
        + horse_label_for_summary(top_ability)
        + f"、◎○能力差{gap_text}",
        "Top5首位：" + horse_label_for_summary(leader),
        f"Top5内の4角前方：{len(front_top5)}頭、注意馬：{len(warnings)}頭",
    ]


def horse_label_for_summary(row: dict[str, Any] | None) -> str:
    if not isinstance(row, dict) or not row:
        return "—"
    number = clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬"))
    name = clean_text(row.get("name")) or clean_text(pick(row, "馬名"))
    return join_nonempty([number, name], sep=" ")


def jra_warning_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        rank = to_float(row.get("v1_final_rank"))
        if rank is not None and rank <= 5:
            continue
        if truthy_display(row.get("jra_warning_candidate")):
            out.append(row)
    return sorted(out, key=jra_top5_row_sort_key)


def nar_warning_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.get("nar_top5_order_version"):
            continue
        rank = to_float(row.get("nar_top5_rank"))
        if rank is not None and rank <= 5:
            continue
        if truthy_display(row.get("nar_warning_candidate")):
            out.append(row)
    return sorted(out, key=nar_top5_row_sort_key)


def nar_purchase_judgement_html(comparison: dict[str, Any]) -> str:
    purchase = comparison.get("race_purchase") if isinstance(comparison.get("race_purchase"), dict) else {}
    rows = [row for row in comparison.get("rows") or [] if isinstance(row, dict)]
    if not purchase and rows:
        first = rows[0]
        purchase = {
            "race_purchase_judgement": clean_text(first.get("race_purchase_judgement")),
            "race_purchase_label": clean_text(first.get("race_purchase_label")),
            "race_purchase_score": first.get("race_purchase_score"),
            "race_purchase_reason": clean_text(first.get("race_purchase_reason")),
            "ability_gap_1_2": first.get("ability_gap_1_2"),
            "axis_support_score": first.get("axis_support_score"),
            "axis_support_level": clean_text(first.get("axis_support_level")),
            "axis_support_reason": clean_text(first.get("axis_support_reason")),
            "trusted_partner_count": first.get("trusted_partner_count"),
            "recommended_ticket_mode": clean_text(first.get("recommended_ticket_mode")),
            "venue_profile_grade": clean_text(first.get("venue_profile_grade")),
            "venue_profile_type": clean_text(first.get("venue_profile_type")),
            "venue_profile_sample_races": first.get("venue_profile_sample_races"),
            "venue_profile_note": clean_text(first.get("venue_profile_note")),
        }
    judgement = clean_text(purchase.get("race_purchase_judgement")) or "—"
    label = clean_text(purchase.get("race_purchase_label")) or {
        "A": "軸あり", "B": "買い候補", "C": "複数候補", "D": "見送り"
    }.get(judgement, "")
    ticket_mode = clean_text(purchase.get("recommended_ticket_mode")) or "PASS"
    reason = nar_warning_reason_display(purchase.get("race_purchase_reason")) or "判定材料不足"
    gap_label = nar_ability_gap_label(purchase.get("ability_gap_1_2"))
    axis_level = clean_text(purchase.get("axis_support_level")) or "—"
    axis_score = format_number(purchase.get("axis_support_score")) or "—"
    venue_grade = clean_text(purchase.get("venue_profile_grade")) or "—"
    venue_type = clean_text(purchase.get("venue_profile_type")) or "標準型"
    venue_n = clean_text(purchase.get("venue_profile_sample_races")) or "0"
    venue_note = clean_text(purchase.get("venue_profile_note"))

    partner_rows = [
        row for row in sorted(rows, key=nar_top5_row_sort_key)
        if (to_float(row.get("nar_top5_rank")) or 999) in {2, 3, 4, 5}
    ]
    partner_lines = []
    for row in partner_rows:
        partner_lines.append(
            plain_text_to_html(
                join_nonempty([
                    nar_top5_mark_from_row(row),
                    clean_text(row.get("number")),
                    clean_text(row.get("name")),
                    clean_text(row.get("partner_trust_level")) or "—",
                ], sep=" ")
            )
        )

    rescue = comparison.get("condition_rescue")
    if rescue is None:
        rescue = build_nar_condition_rescue(rows)
    rescue_html = "".join(
        '<p><b>✔︎ ' + plain_text_to_html(h['number'] + ' ' + h['name']) + '</b><br>'
        + plain_text_to_html(h['nar_condition_rescue_reason'])
        + ('<br>' + plain_text_to_html(nar_warning_reason_display(h['existing_warning_reason'])) if h['existing_warning_reason'] else '') + '</p>'
        for h in rescue
    ) or 'なし'
    pure_top5 = sorted([h for h in rows if h.get('pure_ability_top5_group')], key=nar_top5_row_sort_key)
    quick_top5 = ' / '.join(horse_label_for_summary(h) for h in pure_top5)
    quick_axis = next((horse_label_for_summary(h) for h in pure_top5 if to_float(h.get('nar_final_rank')) == 1), '判定材料不足')
    quick_main = ' / '.join(horse_label_for_summary(h) for h in pure_top5 if to_float(h.get('nar_final_rank')) in (2, 3)) or 'なし'
    quick_aim = ' / '.join(horse_label_for_summary(h) for h in pure_top5 if h.get('nar_final_mark') == '✔︎') or 'なし'
    quick_reserve = ' / '.join(horse_label_for_summary(h) for h in pure_top5 if h.get('nar_final_mark') == '△') or 'なし'
    action = '見送り' if judgement == 'D' else '慎重に比較' if judgement == 'C' else '購入候補を確認'
    detail_lines = [
        f"◎○能力差：{format_number(purchase.get('ability_gap_1_2')) or '—'}（{gap_label}）",
        f"信頼相手：{clean_text(purchase.get('trusted_partner_count')) or '0'}頭",
        f"会場特性：{venue_grade} / {venue_type} / 検証{venue_n}R",
        f"推奨：{ticket_mode}",
    ]
    return (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">NAR 最終購入判断</div>'
        f'<div><b style="font-size:1.1rem;">{plain_text_to_html(join_nonempty([judgement, label], sep=" "))}</b></div>'
        f'<p><b>{plain_text_to_html(action)}</b></p>'
        f'<p><b>純能力Top5圏（同着保護）</b>：{plain_text_to_html(quick_top5)}</p>'
        f'<p><b>中心</b>：{plain_text_to_html(quick_axis)}<br><b>本線</b>：{plain_text_to_html(quick_main)}<br><b>狙い</b>：{plain_text_to_html(quick_aim)}<br><b>押さえ</b>：{plain_text_to_html(quick_reserve)}</p>'
        '<p class="ka-note">候補は純能力Top5圏。圏内のみ能力＋4角で再順位します。</p>'
        '<details><summary>詳細を見る</summary>'
        f'<div class="ka-note">{plain_text_to_html(" / ".join(detail_lines))}</div>'
        f'<div class="ka-note">相手信頼度：{" / ".join(partner_lines) if partner_lines else "—"}</div>'
        f'<div class="ka-note">理由：{plain_text_to_html(reason)}</div>'
        + (f'<div class="ka-note">会場メモ：{plain_text_to_html(venue_note)}</div>' if venue_note else "")
        + '<div class="ka-note">取得時オッズ・人気は購入判定に使用しません。最終オッズは購入直前の期待値確認専用です。</div>'
        '</details></div>'
    )

def jra_top5_conclusion_html(comparison: dict[str, Any]) -> str:
    rows = [row for row in comparison.get("rows") or [] if isinstance(row, dict)]
    recommendations = comparison.get("v1_recommendations")
    if not isinstance(recommendations, list) or not recommendations:
        recommendations = [row for row in sorted(rows, key=jra_top5_row_sort_key) if (to_float(row.get("v1_final_rank")) or 999) <= 5]
    summary_lines = jra_top5_summary_lines(comparison)
    summary = (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">JRA Top5サマリー</div>'
        '<div class="ka-note">'
        + "<br>".join(plain_text_to_html(line) for line in summary_lines)
        + "</div></div>"
    )
    cards: list[str] = []
    for horse in sorted(recommendations, key=jra_top5_row_sort_key)[:5]:
        title = " ".join(
            part
            for part in (
                clean_text(horse.get("v1_final_mark")),
                clean_text(horse.get("number")),
                clean_text(horse.get("name")),
            )
            if part
        )
        detail_lines = [
            f"JRA Top5 {number_display(horse.get('jra_top5_score'))}",
            f"純能力 {number_display(horse.get('jra_pure_ability_score'))}",
            f"再現性{clean_text(horse.get('v1_reproducibility')) or '—'} {signed_number_display(horse.get('jra_repro_bonus'))}",
            f"展開{clean_text(horse.get('v1_pace_eval')) or '—'} {signed_number_display(horse.get('jra_pace_bonus'))}",
            f"調教{clean_text(horse.get('jra_training_grade')) or '—'} {signed_number_display(horse.get('jra_training_bonus'))}",
        ]
        role = clean_text(horse.get("v1_final_role")) or "Top5候補"
        cards.append(
            '<div class="ka-recommend-card">'
            f'<b>{plain_text_to_html(title or "—")}</b>'
            f'<div>{plain_text_to_html(role)}</div>'
            f'<div class="ka-note">{plain_text_to_html(" / ".join(detail_lines))}</div>'
            '</div>'
        )
    top5 = (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">今回の結論（JRA Top5）</div>'
        '<div class="ka-recommend-grid">'
        + ("".join(cards) or '<div class="ka-note">JRA Top5を表示できません。</div>')
        + '</div><div class="ka-note">純能力・再現性・展開・調教の計算済みTop5順です。状態は参考表示で、スコアには加算しません。</div></div>'
    )
    warnings = jra_warning_rows(rows)
    warning_html = ""
    if warnings:
        blocks = []
        for horse in warnings:
            strength = clean_text(horse.get("jra_warning_strength"))
            label = "強い注意候補" if strength == "strong" else "注意候補"
            title = join_nonempty(
                [clean_text(horse.get("number")), clean_text(horse.get("name")), label],
                sep=" ",
            )
            reason = clean_text(horse.get("jra_warning_reason")) or "再現性・展開・調教の注意条件に該当"
            blocks.append(
                '<div class="ka-recommend-card">'
                f'<b>{plain_text_to_html(title)}</b>'
                f'<div class="ka-note">{plain_text_to_html(reason)}</div>'
                '</div>'
            )
        warning_html = (
            '<div class="ka-dashboard-card">'
            '<div class="ka-dashboard-title">注意馬</div>'
            '<div class="ka-recommend-grid">'
            + "".join(blocks)
            + '</div><div class="ka-note">Top5へは強制挿入せず、JRA Top5スコア順の外側で確認します。</div></div>'
        )
    return summary + top5 + warning_html


def nar_top5_conclusion_html(comparison: dict[str, Any]) -> str:
    rows = [row for row in comparison.get("rows") or [] if isinstance(row, dict)]
    recommendations = comparison.get("nar_top5_recommendations")
    if not isinstance(recommendations, list) or not recommendations:
        recommendations = [row for row in sorted(rows, key=nar_top5_row_sort_key) if (to_float(row.get("nar_top5_rank")) or 999) <= 5]
    summary_lines = nar_top5_summary_lines(comparison)
    summary = (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">NAR Top5サマリー</div>'
        '<div class="ka-note">'
        + "<br>".join(plain_text_to_html(line) for line in summary_lines)
        + "</div></div>"
    )
    cards: list[str] = []
    gap_1_2 = comparison.get("ability_gap_1_2")
    for horse in sorted(recommendations, key=nar_top5_row_sort_key):
        title = " ".join(
            part
            for part in (
                nar_top5_mark_from_row(horse),
                clean_text(horse.get("number")),
                clean_text(horse.get("name")),
            )
            if part
        )
        rank = to_float(horse.get("nar_top5_rank"))
        pure_line = f"純能力 {number_display(horse.get('nar_pure_ability_score'))}（{rank_display(rank)}）"
        if rank == 2 and to_float(gap_1_2) is not None and to_float(gap_1_2) <= 1.0:
            pure_line += " / 同格圏"
        condition_materials = nar_condition_materials_text(horse)
        detail_lines = [
            pure_line,
            f"取得時単勝（参考） {format_odds(pick(horse, 'actual_odds', '単勝オッズ', 'オッズ', '単勝')) or '—'}",
            f"相手信頼度 {clean_text(horse.get('partner_trust_level')) or '—'}",
            f"騎手：{compact_table_jockey_text(horse)}",
            f"脚質：{short_running_style(horse)}",
        ]
        if condition_materials:
            detail_lines.append(f"条件材料：{condition_materials}")
        role = clean_text(horse.get("nar_top5_role")) or "Top5候補"
        cards.append(
            '<div class="ka-recommend-card">'
            f'<b>{plain_text_to_html(title or "—")}</b>'
            f'<div>{plain_text_to_html(role)}</div>'
            f'<div class="ka-note">{plain_text_to_html(" / ".join(detail_lines))}</div>'
            '</div>'
        )
    top5 = (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">今回の結論（NAR Top5）</div>'
        '<div class="ka-recommend-grid">'
        + ("".join(cards) or '<div class="ka-note">NAR Top5を表示できません。</div>')
        + '</div><div class="ka-note">NARは純能力順位1〜5位を正式Top5として表示します。展開・コース・距離・近走・騎手はTop5内の確認材料または能力外警戒として扱います。</div></div>'
    )
    rescue = comparison.get("condition_rescue")
    if rescue is None:
        rescue = build_nar_condition_rescue(rows)
    rescue_numbers = {h["number"] for h in rescue}
    warnings = [h for h in nar_warning_rows(rows) if str(h.get("number")) not in rescue_numbers]
    warning_html = ""
    if warnings:
        blocks = []
        for horse in warnings[:3]:
            title = join_nonempty(["✓", clean_text(horse.get("number")), clean_text(horse.get("name"))], sep=" ")
            reason = nar_short_attention_reason(horse)
            detail_lines = [
                f"純能力 {number_display(horse.get('nar_pure_ability_score'))}（{rank_display(horse.get('nar_pure_ability_rank'))}）",
                f"総合注目度 {nar_total_attention_rank(horse)}",
                f"取得時単勝（参考） {format_odds(pick(horse, 'actual_odds', '単勝オッズ', 'オッズ', '単勝')) or '—'}",
                f"脚質：{short_running_style(horse)}",
            ]
            blocks.append(
                '<div class="ka-recommend-card">'
                f'<b>{plain_text_to_html(title)}</b>'
                f'<div class="ka-note">{plain_text_to_html(" / ".join(detail_lines))}</div>'
                f'<div class="ka-note">注目理由：{plain_text_to_html(reason)}</div>'
                '</div>'
            )
        warning_html = (
            '<div class="ka-dashboard-card">'
            '<div class="ka-dashboard-title">✓注目馬</div>'
            '<div class="ka-recommend-grid">'
            + "".join(blocks)
            + '</div><div class="ka-note">正式Top5へは入れ替えず、能力順位以上に警戒する馬だけを別枠で確認します。</div></div>'
        )
    purchase_html = nar_purchase_judgement_html(comparison)
    return purchase_html + summary + top5 + warning_html


def full_field_ver3_comparison_html(comparison: dict[str, Any]) -> str:
    """Render the normal comparison using only existing Ver3 display fields."""

    rows = comparison.get("rows") or []
    if not rows:
        return '<div class="ka-dashboard-card">比較できる出走馬データがありません。</div>'
    race_mode = clean_text(comparison.get("race_mode")).lower()
    metrics: list[tuple[str, str, Any]] = [
        ("能力値", "", lambda horse: number_display(horse.get("ability_value"))),
        ("能力順位", "", lambda horse: rank_display(horse.get("ability_rank"))),
        ("1位との差", "", lambda horse: clean_text(horse.get("ability_gap_text")) or "—"),
        ("今回評価順位", "", lambda horse: rank_display(horse.get("current_evaluation_rank"))),
        ("4角位置", "position", lambda horse: clean_text(horse.get("corner4_display")) or comparison_position_icon(clean_text(horse.get("corner4_group")))),
        ("脚質", "", lambda horse: clean_text(horse.get("running_style")) or "—"),
        ("近3走指数", "", lambda horse: clean_text(horse.get("recent3_indices")) or "—"),
        ("近3走条件", "", lambda horse: clean_text(horse.get("recent3_conditions")) or "—"),
        ("距離指数", "", lambda horse: clean_text(horse.get("distance_index")) or "—"),
        ("コース指数", "", lambda horse: clean_text(horse.get("course_index")) or "—"),
        ("同距離", "", lambda horse: clean_text(horse.get("same_distance")) or "—"),
        ("同コース", "", lambda horse: clean_text(horse.get("same_course")) or "—"),
        ("騎手情報", "", comparison_jockey_info_text),
        ("斤量", "", lambda horse: clean_text(horse.get("weight")) or "—"),
        ("馬体重", "", lambda horse: clean_text(horse.get("body_weight")) or "—"),
        ("レース間隔", "", lambda horse: clean_text(horse.get("interval")) or "—"),
        ("クラス実績", "", lambda horse: clean_text(horse.get("class_record")) or "—"),
        ("プラス材料", "plus", lambda horse: horse.get("positive_tags") or []),
        ("不安材料", "minus", lambda horse: horse.get("negative_tags") or []),
        ("印", "", lambda horse: clean_text(horse.get("mark")) or "—"),
    ]
    if race_mode == "jra":
        course_index = next((index for index, item in enumerate(metrics) if item[0] == "同コース"), len(metrics) - 1)
        metrics.insert(course_index + 1, ("同回り", "", lambda horse: clean_text(horse.get("same_turn_display")) or "—"))
        metrics.insert(course_index + 2, ("調教", "", lambda horse: clean_text(horse.get("training")) or "—"))
        metrics.insert(course_index + 3, ("厩舎コメント", "", lambda horse: clean_text(horse.get("stable_comment")) or "—"))
    elif race_mode == "nar":
        class_index = next((index for index, item in enumerate(metrics) if item[0] == "クラス実績"), len(metrics) - 2)
        metrics.insert(class_index, ("転入状態", "transfer", lambda horse: clean_text(horse.get("transfer_status")) or "判定不明"))
        metrics.insert(class_index + 1, ("地方実績", "", lambda horse: clean_text(horse.get("local_experience")) or "判定不明"))
    return comparison_table_html(rows, metrics, mark_key="mark")


def full_field_nar_top5_comparison_html(comparison: dict[str, Any]) -> str:
    source_rows = comparison.get("rows") or []
    if not source_rows:
        return '<div class="ka-dashboard-card">比較できる出走馬データがありません。</div>'
    rows: list[dict[str, Any]] = []
    for row in source_rows:
        if not isinstance(row, dict):
            continue
        normalized = dict(row)
        normalized["nar_display_mark"] = nar_display_mark_from_row(normalized)
        rows.append(normalized)
    rows = apply_nar_warning_display_limit(rows)
    for normalized in rows:
        normalized["nar_display_mark"] = nar_display_mark_from_row(normalized)
    metrics: list[tuple[str, str, Any]] = [
        ("NAR Top5順位", "", lambda horse: rank_display(horse.get("nar_top5_rank"))),
        ("NAR最終印", "", lambda horse: nar_display_mark_from_row(horse) or "—"),
        ("純能力", "", lambda horse: number_display(horse.get("nar_pure_ability_score"))),
        ("純能力順位", "", lambda horse: rank_display(horse.get("nar_pure_ability_rank"))),
        ("能力首位差", "", lambda horse: format_number(horse.get("nar_ability_gap_from_top")) or "—"),
        ("相手信頼度", "", lambda horse: clean_text(horse.get("partner_trust_level")) or "—"),
        ("総合注目度", "", lambda horse: nar_total_attention_rank(horse)),
        ("✓注目馬", "", lambda horse: "✓" if truthy_display(horse.get("nar_warning_display")) else "—"),
        ("注目理由", "", lambda horse: nar_short_attention_reason(horse) if truthy_display(horse.get("nar_warning_display")) else "—"),
        ("単勝オッズ", "", lambda horse: format_odds(pick(horse, "actual_odds", "単勝オッズ", "オッズ", "単勝")) or "—"),
        ("騎手", "", comparison_jockey_info_text),
        ("脚質", "", lambda horse: clean_text(horse.get("running_style")) or "—"),
        ("4角位置", "position", lambda horse: clean_text(horse.get("corner4_display")) or comparison_position_icon(clean_text(horse.get("corner4_group")))),
        ("近3走指数", "", lambda horse: clean_text(horse.get("recent3_indices")) or "—"),
        ("距離指数", "", lambda horse: clean_text(horse.get("distance_index")) or "—"),
        ("コース指数", "", lambda horse: clean_text(horse.get("course_index")) or "—"),
        ("同距離", "", lambda horse: clean_text(horse.get("same_distance")) or "—"),
        ("同コース", "", lambda horse: clean_text(horse.get("same_course")) or "—"),
        ("プラス材料", "plus", lambda horse: horse.get("positive_tags") or []),
        ("不安材料", "minus", lambda horse: horse.get("negative_tags") or []),
    ]
    return comparison_table_html(rows, metrics, mark_key="nar_display_mark")


def full_field_jra_top5_comparison_html(comparison: dict[str, Any]) -> str:
    rows = comparison.get("rows") or []
    if not rows:
        return '<div class="ka-dashboard-card">比較できる出走馬データがありません。</div>'
    metrics: list[tuple[str, str, Any]] = [
        ("JRA Top5スコア", "", lambda horse: number_display(horse.get("jra_top5_score"))),
        ("純能力", "", lambda horse: number_display(horse.get("jra_pure_ability_score"))),
        ("能力首位差", "", lambda horse: signed_number_display(-to_float(horse.get("jra_ability_gap_from_top"))) if to_float(horse.get("jra_ability_gap_from_top")) is not None else "—"),
        ("再現性", "", lambda horse: f"{clean_text(horse.get('v1_reproducibility')) or '—'} {signed_number_display(horse.get('jra_repro_bonus'))}"),
        ("再現性根拠", "", lambda horse: clean_text(horse.get("v1_reproducibility_reason")) or "—"),
        ("展開", "", lambda horse: f"{clean_text(horse.get('v1_pace_eval')) or '—'} {signed_number_display(horse.get('jra_pace_bonus'))}"),
        ("展開理由", "", lambda horse: clean_text(horse.get("v1_pace_reason")) or "—"),
        ("調教", "", lambda horse: f"{clean_text(horse.get('jra_training_grade')) or '—'} {signed_number_display(horse.get('jra_training_bonus'))}"),
        ("調教詳細", "", lambda horse: clean_text(horse.get("training")) or "—"),
        ("状態（参考）", "", lambda horse: clean_text(horse.get("v1_state_eval")) or "—"),
        ("状態理由（参考）", "", lambda horse: clean_text(horse.get("v1_state_reason")) or "—"),
        ("騎手情報", "", comparison_jockey_info_text),
        ("4角位置", "position", lambda horse: clean_text(horse.get("corner4_display")) or comparison_position_icon(clean_text(horse.get("corner4_group")))),
        ("脚質", "", lambda horse: clean_text(horse.get("running_style")) or "—"),
        ("近3走指数", "", lambda horse: clean_text(horse.get("recent3_indices")) or "—"),
        ("近3走条件", "", lambda horse: clean_text(horse.get("recent3_conditions")) or "—"),
        ("距離指数", "", lambda horse: clean_text(horse.get("distance_index")) or "—"),
        ("コース指数", "", lambda horse: clean_text(horse.get("course_index")) or "—"),
        ("同距離", "", lambda horse: clean_text(horse.get("same_distance")) or "—"),
        ("同コース", "", lambda horse: clean_text(horse.get("same_course")) or "—"),
        ("同回り", "", lambda horse: clean_text(horse.get("same_turn_display")) or "—"),
        ("JRA注意", "", lambda horse: clean_text(horse.get("jra_warning_reason")) or "—"),
        ("JRA Top5順位", "", lambda horse: rank_display(horse.get("v1_final_rank"))),
        ("JRA最終印", "", lambda horse: clean_text(horse.get("v1_final_mark")) or "—"),
        ("JRA役割", "", lambda horse: clean_text(horse.get("v1_final_role")) or "—"),
        ("JRA最終理由", "", lambda horse: clean_text(horse.get("v1_final_reason")) or "—"),
    ]
    return comparison_table_html(rows, metrics, mark_key="v1_final_mark")


def full_field_comparison_sort_key(table: pd.DataFrame, race_mode: str) -> str:
    """Use a stable widget key so the selected sort survives Streamlit reruns."""

    mode = clean_text(race_mode).lower() or "race"
    race_bits: list[str] = [mode]
    for column in ("race_id", "race_id_market", "レースID", "race_date", "開催日", "開催場", "venue", "race_name"):
        if column in table.columns:
            values = [clean_text(value) for value in table[column].dropna().head(2).tolist()]
            race_bits.extend(value for value in values if value)
    number_column = next((column for column in ("馬番", "horse_no", "horse_number", "number") if column in table.columns), "")
    if number_column:
        numbers = [clean_text(value) for value in table[number_column].dropna().tolist()]
        race_bits.append("-".join(numbers[:24]))
    seed = "_".join(bit for bit in race_bits if bit) or "race"
    seed = re.sub(r"[^0-9A-Za-z_\-]+", "_", seed)[:120]
    return f"full_field_comparison_sort_{seed}"


def render_nar_full_field_comparison(table: pd.DataFrame, race_mode: str) -> None:
    render_full_field_comparison(table, race_mode)


def render_v1_overview(comparison: dict[str, Any]) -> None:
    summary = comparison.get("v1_summary") if isinstance(comparison.get("v1_summary"), dict) else {}
    recommendations = comparison.get("v1_recommendations")
    if not summary and not recommendations:
        return
    st.markdown(v1_summary_html(summary), unsafe_allow_html=True)
    if isinstance(recommendations, list) and recommendations:
        st.markdown(v1_recommendations_html(recommendations), unsafe_allow_html=True)


def render_v2_overview(comparison: dict[str, Any]) -> None:
    summary = comparison.get("v2_summary") if isinstance(comparison.get("v2_summary"), dict) else {}
    recommendations = comparison.get("v2_recommendations")
    if summary:
        st.markdown(v2_summary_html(summary), unsafe_allow_html=True)
    if isinstance(recommendations, list) and recommendations:
        st.markdown(v2_recommendations_html(recommendations), unsafe_allow_html=True)
    st.markdown(
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">評価の見方</div>'
        '<div class="ka-note">'
        'AI点：今回の総合評価 / 能力：基礎能力 / 条件：コース・距離実績 / '
        '展開：今回ペース×脚質 / 近走・状態：直近状態 / 騎手：名前＋複勝率。'
        '</div></div>',
        unsafe_allow_html=True,
    )


def v2_summary_html(summary: dict[str, Any]) -> str:
    cards = [
        ("能力", clean_text(summary.get("能力")) or "能力値を土台に比較"),
        ("再現性", clean_text(summary.get("再現性")) or "今回条件の実績を確認"),
        ("展開", clean_text(summary.get("展開")) or "想定ペースと脚質"),
        ("近走/状態", clean_text(summary.get("近走/状態")) or "直近状態の加減点"),
        ("今回評価", clean_text(summary.get("今回評価")) or "AI点の上位馬"),
    ]
    inner = "".join(
        '<div class="ka-summary-card">'
        f'<div class="ka-summary-title">{plain_text_to_html(title)}</div>'
        f'<div class="ka-summary-value">{plain_text_to_html(value)}</div>'
        '</div>'
        for title, value in cards
    )
    return (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">v2 AI評価サマリー</div>'
        f'<div class="ka-summary-grid">{inner}</div>'
        '<div class="ka-note">能力 → 条件 → 展開 → 近走/状態 → AI点 → 印。通常画面の結論はv2 AI点に一本化しています。</div>'
        '</div>'
    )


def v2_recommendations_html(recommendations: list[dict[str, Any]]) -> str:
    cards: list[str] = []
    for horse in recommendations[:5]:
        title = " ".join(
            part
            for part in [
                clean_text(horse.get("v2_final_mark")),
                clean_text(horse.get("number")),
                clean_text(horse.get("name")),
                f"AI点 {number_display(horse.get('v2_ai_score'))}",
            ]
            if part
        )
        components = " ｜ ".join(
            part
            for part in [
                f"能力 {number_display(horse.get('v2_ability_score'))}",
                f"条件 {signed_number_display(horse.get('v2_condition_score'))}",
                f"展開 {signed_number_display(horse.get('v2_pace_score'))}",
                f"近走/状態 {signed_number_display(horse.get('v2_recent_state_score'))}",
            ]
            if part
        )
        reason = clean_text(horse.get("v2_final_reason"))
        cards.append(
            '<div class="ka-recommend-card">'
            f'<b>{plain_text_to_html(title or "—")}</b>'
            f'<div>{plain_text_to_html(clean_text(horse.get("v2_final_role")) or "相手候補")}</div>'
            f'<div class="ka-note">{plain_text_to_html(components)}</div>'
            f'<div class="ka-note">{plain_text_to_html(comparison_jockey_brief_text(horse))}</div>'
            + (f'<div class="ka-note">根拠：{plain_text_to_html(reason)}</div>' if reason else "")
            + '</div>'
        )
    return (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">今回の結論</div>'
        '<div class="ka-recommend-grid">'
        + "".join(cards)
        + '</div><div class="ka-note">v2 AI点順です。Baseline v0やv1の保存/派生値は監査情報に分離しています。</div></div>'
    )


def v1_summary_html(summary: dict[str, Any], *, title: str = "v1監査サマリー") -> str:
    cards = [
        ("能力", clean_text(summary.get("能力")) or "能力値を土台に比較"),
        ("再現性", clean_text(summary.get("再現性")) or "今回条件で走れる根拠"),
        ("展開", clean_text(summary.get("展開")) or "4角位置と脚質"),
        ("状態", clean_text(summary.get("状態")) or "斤量・間隔・調教等"),
        ("今回評価", clean_text(summary.get("今回評価")) or "総合判断の前段"),
    ]
    inner = "".join(
        '<div class="ka-summary-card">'
        f'<div class="ka-summary-title">{plain_text_to_html(title)}</div>'
        f'<div class="ka-summary-value">{plain_text_to_html(value)}</div>'
        '</div>'
        for title, value in cards
    )
    return (
        '<div class="ka-dashboard-card">'
        f'<div class="ka-dashboard-title">{plain_text_to_html(title)}</div>'
        f'<div class="ka-summary-grid">{inner}</div>'
        '<div class="ka-note">能力 → 再現性 → 展開 → 状態 → 今回評価 → 印。市場・人気・オッズは使いません。</div>'
        '</div>'
    )


def v1_recommendations_html(recommendations: list[dict[str, Any]], *, title: str = "v1監査 推奨") -> str:
    cards: list[str] = []
    for horse in recommendations[:5]:
        card_title = " ".join(
            part
            for part in [
                clean_text(horse.get("v1_final_mark")) or clean_text(horse.get("v1_mark")) or clean_text(horse.get("mark")),
                clean_text(horse.get("number")),
                clean_text(horse.get("name")),
            ]
            if part
        )
        axes = [
            f"能力{rank_display(horse.get('ability_rank'))}",
            f"再現性{clean_text(horse.get('v1_reproducibility')) or '—'}",
            f"展開{clean_text(horse.get('v1_pace_eval')) or '—'}",
            f"状態{clean_text(horse.get('v1_state_eval')) or '—'}",
        ]
        reason = clean_text(horse.get("v1_final_reason"))
        cards.append(
            '<div class="ka-recommend-card">'
            f'<b>{plain_text_to_html(card_title or "—")}</b>'
            f'<div>{plain_text_to_html(clean_text(horse.get("v1_final_role")) or clean_text(horse.get("v1_role")) or "相手候補")}</div>'
            f'<div class="ka-note">{plain_text_to_html(" / ".join(axes))}</div>'
            + (f'<div class="ka-note">{plain_text_to_html(reason)}</div>' if reason else "")
            + '</div>'
        )
    return (
        '<div class="ka-dashboard-card">'
        f'<div class="ka-dashboard-title">{plain_text_to_html(title)}</div>'
        '<div class="ka-recommend-grid">'
        + "".join(cards)
        + '</div><div class="ka-note">v1最終評価順です。Baseline v0の保存印は変更しません。</div></div>'
    )


def nar_comparison_top_two_html(comparison: dict[str, Any]) -> str:
    top1 = comparison.get("top1")
    top2 = comparison.get("top2")
    if not isinstance(top1, dict) or not isinstance(top2, dict):
        return ""
    gap = comparison.get("gap_1_2")
    gap_text = f"能力差：{float(gap):.1f}" if gap is not None else "能力差：—"
    return (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">能力1位 vs 能力2位</div>'
        '<div class="ka-comparison-vs">'
        f'{nar_comparison_vs_card_html(top1)}'
        f'<div class="ka-comparison-vs-mid">{plain_text_to_html(gap_text)}</div>'
        f'{nar_comparison_vs_card_html(top2)}'
        '</div>'
        '</div>'
    )


def nar_comparison_vs_card_html(horse: dict[str, Any]) -> str:
    lines = [
        f"{clean_text(horse.get('mark'))}{clean_text(horse.get('number'))} {clean_text(horse.get('name'))}",
        f"能力{rank_display(horse.get('ability_rank'))} / {number_display(horse.get('ability_value'))}",
        f"4角：{clean_text(horse.get('corner4_label')) or comparison_position_icon(clean_text(horse.get('corner4_group')))}",
        f"近走3着内：{'あり' if int(horse.get('recent_top3_count') or 0) > 0 else 'なし'}",
        f"今回評価：{rank_display(horse.get('current_evaluation_rank'))}",
    ]
    if clean_text(horse.get("transfer_status")):
        lines.append(f"転入：{clean_text(horse.get('transfer_status'))}")
    if clean_text(horse.get("training")):
        lines.append(f"調教：{clean_text(horse.get('training'))}")
    return (
        '<div class="ka-comparison-vs-card">'
        + "<br>".join(plain_text_to_html(line) for line in lines if clean_text(line))
        + "</div>"
    )


def full_field_comparison_html(comparison: dict[str, Any], *, include_body_weight: bool = False) -> str:
    rows = comparison.get("rows") or []
    if not rows:
        return '<div class="ka-dashboard-card">比較できる出走馬データがありません。</div>'
    race_mode = clean_text(comparison.get("race_mode")).lower()
    metrics: list[tuple[str, str, Any]] = [
        ("能力値", "", lambda horse: number_display(horse.get("ability_value"))),
        ("能力順位", "", lambda horse: rank_display(horse.get("ability_rank"))),
        ("1位との差", "", lambda horse: clean_text(horse.get("ability_gap_text")) or "—"),
        ("再現性", "", lambda horse: clean_text(horse.get("v1_reproducibility")) or "—"),
        ("再現性根拠", "", lambda horse: clean_text(horse.get("v1_reproducibility_reason")) or "—"),
        ("4角位置", "position", lambda horse: clean_text(horse.get("corner4_display")) or clean_text(horse.get("corner4_label")) or comparison_position_icon(clean_text(horse.get("corner4_group")))),
        ("脚質", "", lambda horse: clean_text(horse.get("running_style")) or "—"),
        ("展開評価", "", lambda horse: clean_text(horse.get("v1_pace_eval")) or "—"),
        ("状態評価", "", lambda horse: clean_text(horse.get("v1_state_eval")) or "—"),
        ("状態理由", "", lambda horse: clean_text(horse.get("v1_state_reason")) or "—"),
        ("騎手情報", "", comparison_jockey_info_text),
        ("近3走指数", "", lambda horse: clean_text(horse.get("recent3_indices")) or "—"),
        ("近3走条件", "", lambda horse: clean_text(horse.get("recent3_conditions")) or "—"),
        ("距離指数", "", lambda horse: clean_text(horse.get("distance_index")) or "—"),
        ("コース指数", "", lambda horse: clean_text(horse.get("course_index")) or "—"),
        ("同距離", "", lambda horse: clean_text(horse.get("same_distance")) or "—"),
        ("同コース", "", lambda horse: clean_text(horse.get("same_course")) or "—"),
        ("レース間隔", "", lambda horse: clean_text(horse.get("interval")) or "—"),
        ("クラス実績", "", lambda horse: clean_text(horse.get("class_record")) or "—"),
        ("対戦", "", lambda horse: clean_text(horse.get("matchup")) or "—"),
        ("プラス材料", "plus", lambda horse: horse.get("positive_tags") or []),
        ("不安材料", "minus", lambda horse: horse.get("negative_tags") or []),
        ("v1今回評価順位", "", lambda horse: rank_display(horse.get("v1_final_rank"))),
        ("v1最終印", "", lambda horse: clean_text(horse.get("v1_final_mark")) or "—"),
        ("v1役割", "", lambda horse: clean_text(horse.get("v1_final_role")) or "—"),
        ("v1最終理由", "", lambda horse: clean_text(horse.get("v1_final_reason")) or "—"),
        ("Baseline総合順位", "", lambda horse: rank_display(horse.get("baseline_current_evaluation_rank") if horse.get("baseline_current_evaluation_rank") is not None else horse.get("current_evaluation_rank"))),
        ("Baseline印", "", lambda horse: clean_text(horse.get("baseline_mark")) or clean_text(horse.get("mark")) or "—"),
    ]
    if include_body_weight or any(clean_text(horse.get("body_weight")) not in {"", "—"} for horse in rows):
        interval_index = next((index for index, item in enumerate(metrics) if item[0] == "レース間隔"), len(metrics) - 2)
        metrics.insert(interval_index, ("馬体重", "", lambda horse: clean_text(horse.get("body_weight")) or "—"))
    if race_mode == "nar":
        metrics.insert(-2, ("転入状態", "transfer", lambda horse: clean_text(horse.get("transfer_status")) or "判定不明"))
        metrics.insert(-2, ("地方実績", "", lambda horse: clean_text(horse.get("local_experience")) or "判定不明"))
    if race_mode == "jra":
        course_index = next((index for index, item in enumerate(metrics) if item[0] == "同コース"), 13)
        metrics.insert(course_index + 1, ("同回り", "", lambda horse: clean_text(horse.get("same_turn_display")) or "—"))
        state_index = next((index for index, item in enumerate(metrics) if item[0] == "状態理由"), 8)
        metrics.insert(state_index + 1, ("調教評価", "", lambda horse: clean_text(horse.get("training")) or "—"))
        metrics.insert(state_index + 2, ("厩舎コメント", "", lambda horse: clean_text(horse.get("stable_comment")) or "—"))
    header = ['<th class="ka-sticky-metric">比較項目</th>']
    for horse in rows:
        title = " ".join(
            part
            for part in [
                clean_text(horse.get("number")),
                clean_text(horse.get("sex_age")),
                clean_text(horse.get("name")),
            ]
            if part
        ) or "—"
        mark = clean_text(horse.get("v1_final_mark")) or clean_text(horse.get("v1_mark"))
        header.append(
            "<th>"
            f"{plain_text_to_html(title)}"
            + (f'<br><span class="ka-muted">{plain_text_to_html(mark)}</span>' if mark else "")
            + "</th>"
        )
    body_rows = []
    for label, kind, getter in metrics:
        cells = [f'<td class="ka-sticky-metric">{plain_text_to_html(label)}</td>']
        for horse in rows:
            value = getter(horse)
            if kind in {"plus", "minus"}:
                cells.append(f"<td>{nar_comparison_tags_html(value, kind)}</td>")
            elif kind == "position":
                group = clean_text(horse.get("corner4_group"))
                css = "ka-comparison-cell-front" if group == "front" else "ka-comparison-cell-back" if group == "back" else ""
                cells.append(f'<td class="{css}">{plain_text_to_html(clean_text(value) or "—")}</td>')
            elif kind == "transfer" and "JRA" in clean_text(value) and "NAR" in clean_text(value):
                cells.append(f'<td>{nar_comparison_tags_html([value], "minus")}</td>')
            else:
                cells.append(f"<td>{plain_text_to_html(clean_text(value) or '—')}</td>")
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    return (
        '<div class="ka-comparison-scroll"><table class="ka-comparison-table">'
        "<thead><tr>"
        + "".join(header)
        + "</tr></thead><tbody>"
        + "".join(body_rows)
        + "</tbody></table></div>"
    )


def full_field_v2_comparison_html(comparison: dict[str, Any]) -> str:
    rows = comparison.get("rows") or []
    if not rows:
        return '<div class="ka-dashboard-card">比較できる出走馬データがありません。</div>'
    metrics: list[tuple[str, str, Any]] = [
        ("印", "", lambda horse: clean_text(horse.get("v2_final_mark")) or "—"),
        ("AI点", "", lambda horse: number_display(horse.get("v2_ai_score"))),
        ("トップ差", "", lambda horse: clean_text(horse.get("v2_top_gap_text")) or "—"),
        ("能力", "", lambda horse: number_display(horse.get("v2_ability_score"))),
        ("条件", "", lambda horse: signed_number_display(horse.get("v2_condition_score"))),
        ("展開", "", lambda horse: signed_number_display(horse.get("v2_pace_score"))),
        ("近走/状態", "", lambda horse: signed_number_display(horse.get("v2_recent_state_score"))),
        ("騎手", "", comparison_jockey_name_text),
        ("複勝率", "", lambda horse: clean_text(horse.get("jockey_course_place_rate")) or "—"),
        ("根拠", "", lambda horse: clean_text(horse.get("v2_final_reason")) or "—"),
    ]
    return comparison_table_html(rows, metrics, mark_key="v2_final_mark")


def comparison_table_html(
    rows: list[dict[str, Any]],
    metrics: list[tuple[str, str, Any]],
    *,
    mark_key: str,
) -> str:
    header = ['<th class="ka-sticky-metric">比較項目</th>']
    for horse in rows:
        title = " ".join(
            part
            for part in [
                clean_text(horse.get("number")),
                clean_text(horse.get("sex_age")),
                clean_text(horse.get("name")),
            ]
            if part
        ) or "—"
        mark = clean_text(horse.get(mark_key))
        header.append(
            "<th>"
            f"{plain_text_to_html(title)}"
            + (f'<br><span class="ka-muted">{plain_text_to_html(mark)}</span>' if mark else "")
            + "</th>"
        )
    body_rows = []
    for label, kind, getter in metrics:
        cells = [f'<td class="ka-sticky-metric">{plain_text_to_html(label)}</td>']
        for horse in rows:
            value = getter(horse)
            if kind in {"plus", "minus"}:
                cells.append(f"<td>{nar_comparison_tags_html(value, kind)}</td>")
            elif kind == "position":
                group = clean_text(horse.get("corner4_group"))
                css = "ka-comparison-cell-front" if group == "front" else "ka-comparison-cell-back" if group == "back" else ""
                cells.append(f'<td class="{css}">{plain_text_to_html(clean_text(value) or "—")}</td>')
            elif kind == "transfer" and "JRA" in clean_text(value) and "NAR" in clean_text(value):
                cells.append(f'<td>{nar_comparison_tags_html([value], "minus")}</td>')
            else:
                cells.append(f"<td>{plain_text_to_html(clean_text(value) or '—')}</td>")
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    return (
        '<div class="ka-comparison-scroll"><table class="ka-comparison-table">'
        "<thead><tr>"
        + "".join(header)
        + "</tr></thead><tbody>"
        + "".join(body_rows)
        + "</tbody></table></div>"
    )


def comparison_jockey_name_text(horse: dict[str, Any]) -> str:
    value = clean_text(horse.get("jockey_info"))
    if value and value != "—":
        return value.split("｜", 1)[0]
    value = clean_text(horse.get("jockey_display"))
    if value and value != "—":
        return re.sub(r"\s*\d+(?:\.\d+)?%.*$", "", value).strip()
    return "—"


def comparison_jockey_brief_text(horse: dict[str, Any]) -> str:
    name = comparison_jockey_name_text(horse)
    rate = clean_text(horse.get("jockey_course_place_rate")) or "—"
    return f"{name}｜複勝率{rate}" if name != "—" else f"騎手｜複勝率{rate}"


def signed_number_display(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return "—"
    if abs(number) < 0.0001:
        return "0"
    return f"{number:+.1f}"


def comparison_jockey_info_text(horse: dict[str, Any]) -> str:
    existing = clean_text(horse.get("jockey_info"))
    if existing:
        return existing
    parts = [
        clean_text(horse.get("jockey_display")),
        clean_text(horse.get("jockey_change")),
        clean_text(horse.get("weight")),
    ]
    return "｜".join(part for part in parts if part) or "—"


def nar_comparison_tags_html(values: Any, kind: str) -> str:
    if not isinstance(values, list):
        values = [values] if clean_text(values) else []
    values = [clean_text(value) for value in values if clean_text(value)]
    if not values:
        return '<span class="ka-muted">—</span>'
    css = "plus" if kind == "plus" else "minus"
    return "".join(
        f'<span class="ka-comparison-tag {css}">{plain_text_to_html(value)}</span>'
        for value in values
    )


def rank_display(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return "未成立"
    return f"{int(number)}位"


def number_display(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return "—"
    return f"{number:.1f}"


def render_market_research_bet(table: pd.DataFrame, race_mode: str, *, context: str) -> None:
    if table is None or table.empty:
        return
    research = build_research_bet(table.to_dict("records"), race_mode, context=context)
    if not research.get("show"):
        return
    st.subheader(clean_text(research.get("title")) or "研究買い")
    lines = "<br>".join(plain_text_to_html(line) for line in research.get("lines", []) if clean_text(line))
    note_bits = [
        clean_text(research.get("note")),
        clean_text(research.get("trio_condition")),
        clean_text(research.get("reason")),
        f"research_rule_id：{clean_text(research.get('research_rule_id'))}",
    ]
    monitor_lines = [clean_text(line) for line in research.get("monitor_lines", []) if clean_text(line)]
    if monitor_lines:
        note_bits.extend(["🔎 NAR監視情報", *monitor_lines, clean_text(research.get("monitor_note"))])
    notes = "<br>".join(plain_text_to_html(bit) for bit in note_bits if bit)
    total = int(research.get("total") or 0)
    total_html = f"<br><br>合計：{total:,}円" if total > 0 else ""
    st.markdown(
        '<div class="ka-dashboard-card">'
        f'<div class="ka-dashboard-value">{lines}</div>'
        f'<div class="ka-note">{notes}{total_html}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_market_ai_evaluation(table: pd.DataFrame, race_mode: str = "jra") -> None:
    st.subheader("AI今回評価")
    ordered = table.sort_values(["current_evaluation_rank", "market_ability_rank"], ascending=[True, True])
    records = []
    for row in ordered.to_dict("records"):
        horse_label = join_nonempty([horse_no(pick(row, "馬番", "馬")), pick(row, "馬名")], sep=" ")
        age = market_horse_age_text(row)
        if age:
            horse_label = f"{horse_label}（{age}）"
        records.append(
            {
                "今回評価": f"{clean_text(pick(row, 'current_evaluation_rank'))}位",
                "印": clean_text(pick(row, "ai_current_mark")),
                "馬": horse_label,
                "能力": f"{clean_text(pick(row, 'ability_band_v2'))}・{clean_text(pick(row, 'market_ability_rank'))}位",
                "実オッズ": format_odds(pick(row, "actual_odds")) or "—",
                "判断材料": market_ai_material_text(row, race_mode),
            }
        )
    st.dataframe(pd.DataFrame.from_records(records), use_container_width=True, hide_index=True)
    st.caption("今回評価は能力を土台に条件・状態・展開等を横比較した順位です。実オッズと能力順位は別軸のまま保持します。")


def market_horse_age_text(row: dict[str, Any]) -> str:
    """Return only an uploaded/parser-provided sex/age value."""

    value = clean_text(
        pick(
            row,
            "馬年齢",
            "性齢",
            "sex_age",
            "horse_age",
            "馬齢",
            "age",
            "年齢",
        )
    )
    numeric = re.fullmatch(r"(\d{1,2})(?:\.0+)?", value)
    return f"{numeric.group(1)}歳" if numeric else value


def market_ability_value_text(row: dict[str, Any]) -> str:
    """Display the existing Ver3 ability value without changing the stored value."""

    value = pick(row, "ver3_ability_value", *VER3_ABILITY_VALUE_COLUMNS)
    number = to_float(value)
    if number is None:
        return clean_text(value) or "—"
    return f"{number:.1f}"


def market_training_text(row: dict[str, Any], race_mode: str, *, with_prefix: bool = True) -> str:
    """Display-only JRA workout label from saved training data."""

    if clean_text(race_mode).lower() != "jra":
        return ""
    display = training_display(row, race_mode).get("display", "")
    if not display:
        display = training_display(
            {
                "training_short": pick(row, "training_short", "training_market"),
                "調教評価": pick(row, "調教評価", "追切評価", "training_grade", "_調教評価記号"),
                "調教コメント": pick(row, "training_short_comment", "training_comment", "調教短評", "追切短評", "調教コメント", "_調教評価文"),
            },
            race_mode,
        ).get("display", "")
    if not display:
        return ""
    return display if with_prefix else re.sub(r"^調教\s*[：:]*\s*", "", display)


def market_stable_comment_text(row: dict[str, Any], race_mode: str) -> str:
    if clean_text(race_mode).lower() != "jra":
        return ""
    return stable_comment_display(
        {
            "stable_comment": pick(
                row,
                "stable_comment_market",
                "stable_comment_summary",
                "stable_comment",
                "厩舎コメント",
                "新聞コメント",
                "newspaper_comment",
                "馬コメント",
            )
        },
        race_mode,
    )


MARKET_AMBIGUOUS_JOCKEY_SURNAMES = {
    "横山",
    "吉田",
    "柴田",
    "木幡",
    "小林",
    "西村",
    "田中",
    "藤田",
    "岩田",
    "鮫島",
}

MARKET_JOCKEY_NAME_ALIASES = {
    "Cルメール": "ルメール",
    "クリストフルメール": "ルメール",
    "Mデムーロ": "デムーロ",
    "ミルコデムーロ": "デムーロ",
    "松山弘平": "松山",
    "川田将雅": "川田",
    "坂井瑠星": "坂井",
    "団野大成": "団野",
    "森田誠也": "森田",
    "岩田望来": "岩田望",
    "鮫島克駿": "鮫島駿",
}


def market_jockey_display_text(row: dict[str, Any], *, include_place_rate: bool = True) -> str:
    base = market_jockey_base_text(row)
    if not base:
        return ""
    if not include_place_rate:
        return base
    return f"{base}｜{jockey_place_rate_display_text(row)}"


def market_jockey_base_text(row: dict[str, Any]) -> str:
    display = clean_text(pick(row, "jockey_display_market"))
    detail = clean_text(pick(row, "騎手詳細", "jockey_detail", "騎手継続/乗替", "jockey_change"))
    current = market_clean_jockey_display_name(
        pick(row, "jockey_market", "_display_current_jockey", "_current_jockey", "騎手", "jockey")
    )
    previous = market_clean_jockey_display_name(
        pick(row, "previous_jockey_market", "_display_previous_jockey", "_previous_jockey", "前走騎手", "previous_jockey")
    )
    for value in (display, detail):
        if "→" not in value:
            continue
        left, right = [part.strip() for part in value.split("→", 1)]
        previous = previous or market_clean_jockey_display_name(left)
        current = current or market_clean_jockey_display_name(right)
    if "→" not in display and "→" not in detail:
        displayed_current = market_clean_jockey_display_name(display or detail)
        if displayed_current and (
            not current
            or (
                market_same_jockey_display_name(current, displayed_current) is True
                and len(displayed_current) > len(current)
            )
        ):
            current = displayed_current
    if not current:
        current = market_clean_jockey_display_name(display or detail)
    if not current or current == "未取得":
        return ""

    status = market_jockey_change_status(row, current=current, previous=previous, display=display, detail=detail)
    if status == "乗替":
        return f"{previous} → {current}【乗替】" if previous else f"{current}【乗替】"
    if status == "継続":
        return f"{current}【継続】"
    return current


def market_jockey_change_status(
    row: dict[str, Any],
    *,
    current: str,
    previous: str,
    display: str,
    detail: str,
) -> str:
    current_id = pick(row, "_current_jockey_id", "current_jockey_id", "jockey_id", "騎手ID")
    previous_id = pick(row, "_previous_jockey_id", "previous_jockey_id", "前走騎手ID")
    same = market_same_jockey_identity(current, previous, current_id, previous_id) if previous else None
    if same is True:
        return "継続"
    if same is False:
        return "乗替"
    raw = clean_text(
        pick(
            row,
            "jockey_change_market",
            "騎手継続/乗替",
            "jockey_change",
            "_display_jockey_changed",
            "_jockey_changed",
            "jockey_changed",
        )
    )
    if raw in {"True", "true", "1", "乗替", "乗り替わり", "乗り替", "替"}:
        return "乗替"
    if raw in {"False", "false", "0", "継続", "継"}:
        return "継続"
    combined = f"{display} {detail}"
    if "→" in combined or "乗替" in combined or "乗り替" in combined or "【替】" in combined or "（替" in combined:
        return "乗替"
    if "継続" in combined or "【継" in combined or "（継" in combined:
        return "継続"
    return ""


def market_same_jockey_identity(current: Any, previous: Any, current_id: Any = "", previous_id: Any = "") -> bool | None:
    current_id_text = clean_text(current_id)
    previous_id_text = clean_text(previous_id)
    if current_id_text and previous_id_text:
        return current_id_text == previous_id_text
    return market_same_jockey_display_name(current, previous)


def market_clean_jockey_display_name(value: Any) -> str:
    text = clean_text(value)
    if "｜" in text:
        text = text.split("｜", 1)[0]
    text = re.sub(r"[\(（]\s*(?:替|継|乗替|乗り替わり|継続|複\d+(?:\.\d+)?%|複勝率\d+(?:\.\d+)?%)\s*[\)）]", "", text)
    text = re.sub(r"【\s*(?:替|継|乗替|乗り替わり|継続|前走データなし|判定保留)\s*】", "", text)
    text = re.sub(r"複勝率\d+(?:\.\d+)?%|複\d+(?:\.\d+)?%", "", text)
    return text.strip()


def market_jockey_compare_name(value: Any) -> str:
    text = unicodedata.normalize("NFKC", market_clean_jockey_display_name(value))
    text = re.sub(r"^[▲△☆★◇◆▽▼]+", "", text)
    text = re.sub(r"(?:騎手)$", "", text)
    text = re.sub(r"[\s・･.．]", "", text)
    return MARKET_JOCKEY_NAME_ALIASES.get(text, text)


def market_same_jockey_display_name(current: Any, previous: Any) -> bool | None:
    current_text = market_jockey_compare_name(current)
    previous_text = market_jockey_compare_name(previous)
    if not current_text or not previous_text:
        return None
    if current_text == previous_text:
        return True
    short, long = (
        (current_text, previous_text)
        if len(current_text) <= len(previous_text)
        else (previous_text, current_text)
    )
    if (
        long.startswith(short)
        and len(short) >= 2
        and short not in MARKET_AMBIGUOUS_JOCKEY_SURNAMES
        and 1 <= len(long) - len(short) <= 2
    ):
        return True
    return False


def market_weight_display_text(row: dict[str, Any]) -> str:
    """Show carried weight and its recorded change without affecting evaluation."""

    weight = clean_text(pick(row, "weight_market"))
    if weight in {"", "未取得"}:
        current = to_float(pick(row, "_display_current_load_weight", "_current_load_weight", "斤量", "weight"))
        weight = f"{current:.1f}kg" if current is not None else ""
    if not weight or "前走比" in weight:
        return weight

    change = to_float(
        pick(
            row,
            "weight_change_market",
            "_display_load_weight_change",
            "_load_weight_change",
            "斤量増減",
            "weight_change",
        )
    )
    if change is None:
        detail = clean_text(pick(row, "斤量詳細", "weight_detail"))
        match = re.search(r"(?:前走比\s*)?([+-−]\d+(?:\.\d+)?|±\s*0)\s*(?:kg)?", detail)
        if match:
            change = to_float(match.group(1).replace("−", "-").replace("±", "").replace(" ", ""))
    if change is None:
        current = to_float(pick(row, "_display_current_load_weight", "_current_load_weight", "斤量", "weight"))
        previous = to_float(pick(row, "_display_previous_load_weight", "_previous_load_weight"))
        if current is not None and previous is not None:
            change = current - previous
    if change is None:
        return weight

    change_text = "±0" if abs(change) < 0.0001 else f"{change:+.1f}"
    return f"{weight}（前走比{change_text}kg）"


def has_jockey_change_context(text: str) -> bool:
    value = clean_text(text)
    return any(token in value for token in ("継続", "乗替", "乗り替", "替", "→"))


def normalize_jockey_display_text(text: str) -> str:
    value = clean_text(text)
    if not value:
        return ""
    value = value.replace("【継続】", "（継続）")
    value = value.replace("（継）", "（継続）")
    value = value.replace("（継・", "（継続・")
    value = value.replace("【乗り替わり】", "（乗替）")
    value = value.replace("【乗替】", "（乗替）")
    value = value.replace("【替】", "（乗替）")
    if "→" in value:
        value = value.replace("（乗替）", "")
    return value


def remove_jockey_place_rate_text(text: str) -> str:
    value = clean_text(text)
    value = re.sub(r"・?\s*複\d+(?:\.\d+)?%", "", value)
    value = re.sub(r"[\(（]\s*[\)）]", "", value)
    value = value.replace("・・", "・").replace("（・", "（").replace("・）", "）")
    return value


def jockey_place_rate_text(row: dict[str, Any]) -> str:
    rate = jockey_course_top3_rate_value(row)
    if rate is None:
        stats = clean_text(pick(row, "jockey_course_stats_market", "騎手コース成績"))
        matches = re.findall(r"(\d+(?:\.\d+)?)\s*%", stats)
        if len(matches) >= 3:
            rate = to_float(matches[2])
        elif len(matches) == 1 and "複" in stats:
            rate = to_float(matches[0])
    if rate is None:
        embedded = clean_text(pick(row, "jockey_display_market", "騎手詳細", "jockey_detail"))
        match = re.search(r"(?:複勝率|複)\s*(\d+(?:\.\d+)?)\s*%", embedded)
        if match:
            rate = to_float(match.group(1))
    if rate is None:
        return ""
    label = f"{rate:.0f}" if float(rate).is_integer() else f"{rate:.1f}"
    return f"複{label}%"


def percent_value(value: Any) -> float | None:
    text = clean_text(value).replace("％", "%").replace("%", "")
    return to_float(text)


def jockey_course_runs_value(row: dict[str, Any]) -> float | None:
    return to_float(pick(row, "jockey_course_runs", "_jockey_course_starts", "jockey_course_starts", "騎手コース出走回数"))


def jockey_course_top3_rate_value(row: dict[str, Any]) -> float | None:
    return percent_value(
        pick(
            row,
            "jockey_course_top3_rate",
            "_jockey_course_place_rate",
            "jockey_course_place_rate",
            "騎手コース複勝率",
        )
    )


def percent_fullwidth_text(value: Any) -> str:
    number = percent_value(value)
    if number is None:
        return ""
    label = f"{number:.0f}" if float(number).is_integer() else f"{number:.1f}"
    return f"{label}％"


def jockey_course_stats_card_text(row: dict[str, Any]) -> str:
    parts: list[str] = []
    runs = jockey_course_runs_value(row)
    rate = jockey_course_top3_rate_value(row)
    if runs is not None:
        parts.append(f"騎乗回数 {int(runs)}")
    rate_text = percent_fullwidth_text(rate)
    if rate_text:
        parts.append(f"複勝率 {rate_text}")
    return " / ".join(parts)


def jockey_course_stats_compact_text(row: dict[str, Any]) -> str:
    parts: list[str] = []
    runs = jockey_course_runs_value(row)
    rate = jockey_course_top3_rate_value(row)
    if runs is not None:
        parts.append(f"{int(runs)}走")
    rate_text = percent_fullwidth_text(rate)
    if rate_text:
        parts.append(f"複{rate_text}")
    return " / ".join(parts) or "—"


def jockey_place_rate_column_text(row: dict[str, Any]) -> str:
    display = jockey_place_rate_display_text(row)
    if display == "複勝率—":
        return "—"
    return display.replace("複勝率", "", 1)


def jockey_course_starts_text(row: dict[str, Any]) -> str:
    starts = jockey_course_runs_value(row)
    if starts is None:
        sample = clean_text(pick(row, "jockey_course_sample_market", "騎手コースサンプル"))
        match = re.search(r"n\s*=\s*(\d+)", sample)
        if match:
            starts = to_float(match.group(1))
    if starts is None:
        return ""
    return f"n={int(starts)}"


def jockey_place_rate_display_text(row: dict[str, Any]) -> str:
    rate = jockey_place_rate_text(row)
    if not rate:
        return "複勝率—"
    label = rate.replace("複", "複勝率", 1)
    sample = jockey_course_starts_text(row)
    return f"{label}（{sample}）" if sample else label


def append_jockey_place_rate(text: str, rate: str) -> str:
    if not text or not rate or "複" in text:
        return text
    if text.endswith("）") and "（" in text:
        return f"{text[:-1]}・{rate}）"
    return f"{text}（{rate}）"


def market_position_path_text(row: dict[str, Any]) -> str:
    path = clean_text(pick(row, "position_path_market", "想定位置", "推定位置"))
    if not path:
        return "位置不明"
    if "top=" in path or "left=" in path:
        return "位置不明"
    return path


def market_corner4_label_text(row: dict[str, Any]) -> str:
    label = clean_text(pick(row, "position_corner4_label_market", "_estimated_position_corner4_label", "corner4_evaluation", "4角評価"))
    if label and label not in {"位置不明", "未取得"} and "top=" not in label and "left=" not in label:
        return label
    path = market_position_path_text(row)
    if not path or path == "位置不明":
        return ""
    parts = [part.strip() for part in re.split(r"→|>|/|／", path) if part.strip()]
    return parts[-1] if parts else ""


def market_course_material_text(row: dict[str, Any]) -> str:
    mark = clean_text(pick(row, "course_development_mark"))
    reason = clean_text(pick(row, "course_development_reason"))
    if "推定有利馬" in reason:
        return ""
    if reason == "4角傾向フラット":
        return ""
    if mark in {"◎", "○"} and reason:
        return f"＋ {reason}"
    if mark in {"△", "×"} and reason:
        return f"－ {reason}"
    support = course_material_display(row)
    label = clean_text(support.get("label"))
    if label and "フラット" not in label and "推定有利馬" not in label:
        return label
    return ""


def market_netkeiba_favorable_text(row: dict[str, Any]) -> str:
    reason = clean_text(pick(row, "course_development_reason"))
    if "推定有利馬" in reason:
        return "○ 推定有利馬"
    label = clean_text(course_material_display(row).get("netkeiba_label"))
    return label


def market_netkeiba_position_text(row: dict[str, Any]) -> str:
    path = clean_text(
        pick(
            row,
            "netkeiba_position_path",
            "_netkeiba_position_path",
            "position_path_market",
            "_estimated_position_path",
        )
    )
    corner4 = clean_text(
        pick(
            row,
            "netkeiba_corner4_position",
            "_netkeiba_corner4_position",
            "position_corner4_label_market",
            "_estimated_position_corner4_label",
        )
    )
    rank = to_float(pick(row, "netkeiba_corner4_rank", "_netkeiba_corner4_rank"))
    pace = clean_text(pick(row, "netkeiba_pace", "_netkeiba_pace"))
    parts: list[str] = []
    if path and "top=" not in path and "left=" not in path:
        parts.append(path.replace(" → ", "→"))
    elif corner4 and "top=" not in corner4 and "left=" not in corner4:
        parts.append(f"4角：{corner4}")
    if rank is not None:
        parts.append(f"4角{int(rank)}番手")
    if pace:
        parts.append(f"ペース{pace}")
    return " / ".join(parts) or market_netkeiba_favorable_text(row)


def market_pace_material_text(row: dict[str, Any]) -> str:
    text = join_nonempty([pick(row, "pace_mark_market"), pick(row, "pace_reason_market")], sep=" ")
    if not text:
        return ""
    return text.replace("○ ", "＋ ", 1).replace("△ ", "－ ", 1)


def market_ai_material_text(row: dict[str, Any], race_mode: str) -> str:
    parts = [
        clean_text(pick(row, "ai_current_reason")),
        market_pace_material_text(row),
        market_course_material_text(row),
        market_netkeiba_position_text(row),
        market_training_text(row, race_mode, with_prefix=False),
        market_stable_comment_text(row, race_mode),
    ]
    return " / ".join(unique_nonempty(parts)) or "—"


def unique_nonempty(values: list[Any]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = clean_text(value)
        if not text or text in seen:
            continue
        seen.add(text)
        out.append(text)
    return out


def render_market_full_table(table: pd.DataFrame, race_mode: str) -> None:
    st.subheader("全頭横比較表")
    records = []
    for row in table.to_dict("records"):
        no = horse_no(pick(row, "馬番", "馬"))
        state = join_nonempty(
            [clean_text(pick(row, "state_arrow")), clean_text(pick(row, "state_label_market"))],
            sep=" ",
        )
        weight = market_weight_display_text(row)
        record = {
            "馬番": no,
            "馬名": clean_text(pick(row, "馬名")),
            "馬齢": market_horse_age_text(row) or "—",
            "能力帯": clean_text(pick(row, "ability_band_v2", "能力帯", "ability_band")) or "Z",
            "能力順位": clean_text(
                pick(row, "jra_pure_ability_rank", "market_ability_rank", "ability_rank")
                if race_mode == "jra" else canonical_nar_ability_rank(row)
            ) or "—",
            "能力値": format_index_value(
                pick(row, "jra_pure_ability_score", "market_ability_score", "ver3_ability_value", *VER3_ABILITY_VALUE_COLUMNS)
                if race_mode == "jra"
                else pick(row, "nar_pure_ability_score", "market_ability_score", "ver3_ability_value", *VER3_ABILITY_VALUE_COLUMNS)
            ),
            "実オッズ": format_odds(pick(row, "actual_odds")) or "—",
            "騎手": market_jockey_display_text(row, include_place_rate=False),
            "騎手複勝率": jockey_place_rate_column_text(row),
            "騎手注目": clean_text(pick(row, "jockey_watch")) or "—",
            "斤量": weight,
            "能力注記": clean_text(pick(row, "ability_watch_label")) or "—",
            "クラス": clean_text(pick(row, "current_class_market")),
            "クラス変動": clean_text(pick(row, "class_shift_market")),
            "クラス実績": clean_text(pick(row, "class_basis_market")),
            "間隔": clean_text(pick(row, "race_interval_market")),
            "状態": state,
            "脚質": clean_text(pick(row, "running_style_market")),
            "今回の展開": market_pace_material_text(row) or "—",
            "今回のコース材料": market_course_material_text(row) or "—",
            "netkeiba想定": market_netkeiba_position_text(row) or "—",
            "想定位置": market_position_path_text(row),
            "距離": format_index_value(pick(row, "距離指数")),
            "コース": format_index_value(pick(row, "コース指数")),
            "3走前": format_index_value(pick(row, "3走前")),
            "2走前": format_index_value(pick(row, "2走前")),
            "前走": format_index_value(pick(row, "前走")),
            "平均": format_index_value(pick(row, "平均指数", "3走平均")),
            "★": format_star_value(pick(row, "★最高指数", "star_max_index", "★最高")),
            "＋材料": clean_text(pick(row, "plus_materials_display")),
            "－材料": clean_text(pick(row, "minus_materials_display")),
        }
        if race_mode == "jra":
            record["調教"] = market_training_text(row, race_mode, with_prefix=False) or "—"
        records.append(record)
    comparison = pd.DataFrame.from_records(records)
    st.dataframe(comparison, use_container_width=True, hide_index=True)


def render_market_horse_cards(
    table: pd.DataFrame,
    race_mode: str,
    *,
    race_info: dict[str, Any] | None = None,
    materials=None,
) -> None:
    st.subheader("馬別コンパクトカード")
    mode = clean_text(race_mode).lower()
    if mode in {"jra", "nar"}:
        comparison = build_full_field_comparison(
            table.to_dict("records"),
            race_mode=mode,
            sort_mode="current",
            race_info=race_info or {},
        )
        comparison_by_number = {
            normalize_horse_number_key(row.get("number")): row
            for row in comparison.get("rows", [])
            if isinstance(row, dict) and normalize_horse_number_key(row.get("number"))
        }
        rows: list[dict[str, Any]] = []
        for row in table.to_dict("records"):
            merged = dict(row)
            number_key = normalize_horse_number_key(pick(row, "馬番", "馬", "horse_no", "number"))
            if number_key in comparison_by_number:
                merged.update(comparison_by_number[number_key])
            rows.append(merged)
        if mode == "nar":
            rows = apply_nar_warning_display_limit(rows)
        if mode == "jra":
            rows = official_jra_display_rows(rows, table.to_dict("records"))
        sort_key = official_jra_sort_key if mode == "jra" else nar_top5_row_sort_key
        rows = annotate_supplementary(rows, table.to_dict('records'), mode, race_info)
        for row in sorted(rows, key=sort_key):
            st.markdown(market_horse_card_html(row, race_mode, (materials or {}).get(horse_key(row))), unsafe_allow_html=True)
        return
    ordered = market_horse_cards_ordered(table, race_mode=race_mode, race_info=race_info or {})
    for row in ordered.to_dict("records"):
        st.markdown(market_horse_card_html(row, race_mode, (materials or {}).get(horse_key(row))), unsafe_allow_html=True)


def market_horse_cards_ordered(
    table: pd.DataFrame,
    *,
    race_mode: str = "jra",
    race_info: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Display compact cards in the active Top5 order."""

    ordered = table.copy()
    mode = clean_text(race_mode).lower()
    if mode == "jra":
        # Existing official rank only; unknown ranks remain at the end in saved order.
        order = sorted(range(len(ordered)), key=lambda i: official_jra_sort_key(ordered.iloc[i].to_dict()))
        return ordered.iloc[order].copy()
    if mode in {"jra", "nar"}:
        rank_column = (
            "v1_final_rank"
            if mode == "jra" and "v1_final_rank" in ordered.columns
            else "jra_top5_rank"
            if mode == "jra" and "jra_top5_rank" in ordered.columns
            else "nar_top5_rank"
            if mode == "nar" and "nar_top5_rank" in ordered.columns
            else ""
        )
        score_column = (
            "jra_top5_score"
            if mode == "jra" and "jra_top5_score" in ordered.columns
            else "nar_top5_score"
            if mode == "nar" and "nar_top5_score" in ordered.columns
            else ""
        )
        ability_column = (
            "jra_pure_ability_score"
            if mode == "jra" and "jra_pure_ability_score" in ordered.columns
            else "nar_pure_ability_score"
            if mode == "nar" and "nar_pure_ability_score" in ordered.columns
            else "market_ability_score"
            if "market_ability_score" in ordered.columns
            else "ability_value"
            if "ability_value" in ordered.columns
            else "saved_ability_value"
            if "saved_ability_value" in ordered.columns
            else ""
        )
        ordered["_card_final_rank_sort"] = pd.to_numeric(
            ordered[rank_column] if rank_column else pd.Series(pd.NA, index=ordered.index),
            errors="coerce",
        )
        ordered["_card_top5_score_sort"] = pd.to_numeric(
            ordered[score_column] if score_column else pd.Series(pd.NA, index=ordered.index),
            errors="coerce",
        )
        ordered["_card_ability_sort"] = pd.to_numeric(
            ordered[ability_column] if ability_column else pd.Series(pd.NA, index=ordered.index),
            errors="coerce",
        )
        ordered["_card_horse_no_sort"] = pd.to_numeric(
            ordered["馬番"] if "馬番" in ordered.columns else ordered["number"] if "number" in ordered.columns else pd.Series(pd.NA, index=ordered.index),
            errors="coerce",
        )
        ordered = ordered.sort_values(
            ["_card_final_rank_sort", "_card_top5_score_sort", "_card_ability_sort", "_card_horse_no_sort"],
            ascending=[True, False, False, True],
            na_position="last",
            kind="mergesort",
        )
        return ordered.drop(columns=["_card_final_rank_sort", "_card_top5_score_sort", "_card_ability_sort", "_card_horse_no_sort"])
    mark_source = (
        ordered["ver3_final_mark"]
        if "ver3_final_mark" in ordered.columns
        else ordered["最終印"]
        if "最終印" in ordered.columns
        else ordered["ai_current_mark"]
        if "ai_current_mark" in ordered.columns
        else pd.Series("", index=ordered.index)
    )
    ordered["_card_mark_sort"] = mark_source.map(final_mark_sort_value)
    ordered["_card_ability_rank_sort"] = pd.to_numeric(
        ordered["ver3_ability_rank"] if "ver3_ability_rank" in ordered.columns else ordered["AI順位"] if "AI順位" in ordered.columns else ordered["market_ability_rank"] if "market_ability_rank" in ordered.columns else pd.Series(pd.NA, index=ordered.index),
        errors="coerce",
    )
    ordered["_card_current_rank_sort"] = pd.to_numeric(
        ordered["ver3_current_evaluation_rank"] if "ver3_current_evaluation_rank" in ordered.columns else ordered["current_evaluation_rank"] if "current_evaluation_rank" in ordered.columns else pd.Series(pd.NA, index=ordered.index),
        errors="coerce",
    )
    ordered["_card_horse_no_sort"] = pd.to_numeric(
        ordered["馬番"] if "馬番" in ordered.columns else pd.Series(pd.NA, index=ordered.index),
        errors="coerce",
    )
    ordered = ordered.sort_values(
        ["_card_mark_sort", "_card_current_rank_sort", "_card_ability_rank_sort", "_card_horse_no_sort"],
        ascending=[True, True, True, True],
        na_position="last",
        kind="mergesort",
    )
    return ordered.drop(columns=["_card_mark_sort", "_card_ability_rank_sort", "_card_current_rank_sort", "_card_horse_no_sort"])


def final_mark_sort_value(value: Any) -> int:
    mark = clean_text(value)
    return {"◎": 0, "○": 1, "▲": 2, "△": 3, "☆": 4, "✔︎": 5, "✔": 5, "✓": 5}.get(mark, 6)


def market_horse_card_html(row: dict[str, Any], race_mode: str, material=None) -> str:
    is_jra = clean_text(race_mode).lower() == "jra"
    is_nar = clean_text(race_mode).lower() == "nar"
    number = horse_no(pick(row, "馬番", "馬")) or "—"
    name = clean_text(pick(row, "馬名")) or "名称未取得"
    band = clean_text(pick(row, "ability_band_v2", "能力帯", "ability_band")) or "Z"
    odds = format_odds(pick(row, "actual_odds")) or "—"
    if is_jra:
        mark = clean_text(pick(row, "v1_final_mark"))
    elif is_nar:
        mark = nar_display_mark_from_row(row)
    else:
        mark = ver3_mark_text(pick(row, "ver3_final_mark", *VER3_MARK_COLUMNS))
    age = market_horse_age_text(row)
    ability_value = (
        format_number(pick(row, "jra_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value", "能力評価値")) or "—"
        if is_jra
        else format_number(pick(row, "nar_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value", "能力評価値")) or "—"
    )
    ability_rank = (
        clean_text(pick(row, "jra_pure_ability_rank", *VER3_ABILITY_RANK_COLUMNS)) or "—"
        if is_jra
        else clean_text(canonical_nar_ability_rank(row)) or "—"
    )
    current_rank = (
        clean_text(official_jra_values(row)[0]) or "—"
        if is_jra
        else clean_text(pick(row, "nar_top5_rank")) or "—"
    )
    state = join_nonempty([pick(row, "state_arrow"), pick(row, "state_label_market")], sep=" ")
    jockey = market_jockey_display_text(row, include_place_rate=False)
    jockey_stats = jockey_course_stats_card_text(row)
    weight = market_weight_display_text(row)
    body_weight = clean_text(pick(row, "body_weight_market"))
    if body_weight == "未取得":
        body_weight = ""
    interval = clean_text(pick(row, "race_interval_market"))
    current_class = clean_text(pick(row, "current_class_market"))
    class_shift = clean_text(pick(row, "class_shift_market"))
    class_basis = clean_text(pick(row, "class_basis_market"))
    corner4_label = market_corner4_label_text(row)
    quick = join_nonempty(
        [
            clean_text(pick(row, "running_style_market")),
            f"4角：{corner4_label}" if corner4_label else "",
            jockey,
            jockey_stats,
            weight,
            body_weight,
            interval,
            f"今回{current_class}" if current_class and current_class != "未取得" else "",
        ],
        sep="｜",
    )
    plus = clean_text(pick(row, "plus_materials_display"))
    minus = clean_text(pick(row, "minus_materials_display"))
    position_path = market_position_path_text(row)
    pace = market_pace_material_text(row)
    course = market_course_material_text(row)
    netkeiba = market_netkeiba_position_text(row)
    training_display_text = market_training_text(row, race_mode)
    stable_summary = market_stable_comment_text(row, race_mode)
    ability_watch_label = clean_text(pick(row, "ability_watch_label"))
    ability_watch_warning = clean_text(pick(row, "ability_unmarked_warning"))
    detail_ability_value = (
        pick(row, "jra_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value", "能力評価値")
        if is_jra
        else pick(row, "nar_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value", "能力評価値")
    )
    detail_lines = [
        f"{'純能力' if is_jra else '純能力'}：{format_index_value(detail_ability_value)}（能力順位 {ability_rank}位）",
        f"実オッズ：{odds}",
        f"騎手成績：{jockey_stats or '—'}",
        clean_text(row.get("jockey_positive_reason")),
        (
            f"JRA Top5評価：{current_rank}位 {mark}｜{clean_text(pick(row, 'v1_final_reason'))}"
            if is_jra
            else f"NAR正式順位：{rank_display(current_rank)} {nar_top5_mark_from_row(row) or '—'}"
        ),
    ]
    if is_jra:
        detail_lines.extend(
            [
                f"JRA Top5スコア：{format_number(pick(row, 'jra_top5_score')) or '—'}",
                f"能力首位差：{format_number(pick(row, 'jra_ability_gap_from_top')) or '—'}",
                f"再現性：{clean_text(pick(row, 'v1_reproducibility')) or '—'}（{signed_number_display(pick(row, 'jra_repro_bonus'))}）",
                f"展開：{clean_text(pick(row, 'v1_pace_eval')) or '—'}（{signed_number_display(pick(row, 'jra_pace_bonus'))}）",
                f"調教：{clean_text(pick(row, 'jra_training_grade')) or '—'}（{signed_number_display(pick(row, 'jra_training_bonus'))}）",
                f"状態：{clean_text(pick(row, 'v1_state_eval')) or '—'}（参考表示・スコア加点なし）",
            ]
        )
    elif is_nar:
        attention_reason = nar_short_attention_reason(row) if truthy_display(row.get("nar_warning_candidate")) else ""
        detail_lines.extend(
            [
                f"相手信頼度：{clean_text(pick(row, 'partner_trust_level')) or '—'}",
                f"総合注目度：{nar_total_attention_rank(row)}",
                f"能力首位差：{format_number(pick(row, 'nar_ability_gap_from_top')) or '—'}",
                f"注目理由：{attention_reason or '—'}",
            ]
        )
    if ability_watch_label:
        detail_lines.append(f"能力注記：{ability_watch_label}")
    if state:
        detail_lines.append(f"状態：{state}（{clean_text(pick(row, 'state_transition'))}）")
    if weight:
        detail_lines.append(f"斤量：{weight}")
    if interval and interval not in {"未取得", "未確認"}:
        detail_lines.append(f"レース間隔：{interval}")
    class_parts = [
        current_class if current_class not in {"", "未取得"} else "",
        class_shift if class_shift not in {"", "判定保留"} else "",
    ]
    if any(class_parts):
        detail_lines.append(f"クラス：{'｜'.join(part for part in class_parts if part)}")
    if class_basis and class_basis not in {"取得不能", "未取得"}:
        detail_lines.append(f"クラス実績：{class_basis}")
    if body_weight:
        detail_lines.append(f"馬体重：{body_weight}")
    if position_path:
        detail_lines.append(f"想定位置：{position_path}")
    if corner4_label:
        detail_lines.append(f"4角位置：{corner4_label}")
    if pace:
        detail_lines.append(f"展開：{pace}")
    if course:
        detail_lines.append(f"コース：{course}")
    if netkeiba:
        detail_lines.append(f"netkeiba想定：{netkeiba}")
    jockey_watch = clean_text(pick(row, "jockey_watch"))
    if jockey_watch:
        detail_lines.append(f"騎手注目：{jockey_watch}")
    detail_lines.append(
        f"距離：{format_index_value(pick(row, '距離指数'))}｜コース：{format_index_value(pick(row, 'コース指数'))}"
    )
    if race_mode == "jra":
        if training_display_text:
            detail_lines.append(f"調教：{training_display_text}")
        stable_original = clean_text(pick(row, "stable_comment_market", "厩舎コメント", "新聞コメント", "stable_comment"))
        if stable_original:
            detail_lines.append("厩舎コメント：" + stable_original)
    if is_jra:
        detail_lines.insert(0, official_jra_text(row))
    detail = "<br>".join(plain_text_to_html(line) for line in detail_lines)
    material_lines = ""
    if plus:
        material_lines += f'<div class="ka-market-card-line ka-market-plus">＋ {plain_text_to_html(plus)}</div>'
    if minus:
        material_lines += f'<div class="ka-market-card-line ka-market-minus">－ {plain_text_to_html(minus)}</div>'
    if course:
        material_lines += f'<div class="ka-market-card-line ka-market-plus">{plain_text_to_html(course)}</div>'
    if netkeiba:
        material_lines += f'<div class="ka-market-card-line ka-market-plus">{plain_text_to_html(netkeiba)}</div>'
    if training_display_text:
        css = "ka-market-minus" if "調教:D" in training_display_text else "ka-market-plus"
        sign = "－ " if "調教:D" in training_display_text else "＋ "
        material_lines += f'<div class="ka-market-card-line {css}">{plain_text_to_html(sign + training_display_text)}</div>'
    if stable_summary and not is_jra:
        material_lines += f'<div class="ka-market-card-line">{plain_text_to_html(stable_summary)}</div>'
    if ability_watch_label:
        css = "ka-market-minus" if ability_watch_warning else "ka-market-plus"
        material_lines += f'<div class="ka-market-card-line {css}">{plain_text_to_html(ability_watch_label)}</div>'
    if is_nar:
        main_parts = [
            mark,
            odds,
            age,
            f"純能力{ability_value}（{rank_display(ability_rank)}）",
        ]
    else:
        main_parts = [
            mark,
            odds,
            age,
            f"{'純能力' if is_jra else '能力値'}{ability_value}",
            (f"JRA Top5 {current_rank}位" if is_jra else f"NAR Top5 {current_rank}位"),
        ]
    if is_jra:
        main_parts = [mark, official_jra_text(row), odds, age]
    title_text = (
        f"{plain_text_to_html(mark)} {plain_text_to_html(number)} {plain_text_to_html(name)}".strip()
        if (is_jra or is_nar)
        else f"{plain_text_to_html(band)} {plain_text_to_html(number)} {plain_text_to_html(name)}"
    )
    return (
        '<div class="ka-horse-card"><details>'
        '<summary>'
        f'<div class="ka-market-card-title">{title_text}</div>'
        f'{card_evaluation_html(row, race_mode, material)}'
        f'<div class="ka-market-card-line"><b>{plain_text_to_html("｜".join(part for part in main_parts if clean_text(part)))}</b></div>'
        f'<div class="ka-market-card-line">{plain_text_to_html(quick)}</div>'
        f'{material_lines}'
        '</summary>'
        f'<div class="ka-horse-detail">{detail}<br><b>能力値・能力帯への条件補正：なし</b></div>'
        '</details></div>'
    )


def render_market_audit_details(result: PredictionResult, table: pd.DataFrame) -> None:
    with st.expander("詳細/監査情報", expanded=False):
        all_debug = getattr(result, "debug_info", {}) or {}
        market = all_debug.get("market_compare") if isinstance(all_debug.get("market_compare"), dict) else {}
        course = all_debug.get("course_materials") if isinstance(all_debug.get("course_materials"), dict) else {}
        jockey = all_debug.get("jockey_course_materials") if isinstance(all_debug.get("jockey_course_materials"), dict) else {}
        calibration = market.get("calibration") if isinstance(market.get("calibration"), dict) else {}
        st.caption("ここは取得状況と互換情報の確認用です。能力値・能力順位・能力帯へは加算していません。")
        if calibration:
            st.write(calibration.get("display") or "AI適正オッズは通常表示対象外")
            if calibration.get("reason"):
                st.caption(calibration.get("reason"))
        if course:
            coverage = course.get("position_coverage") or {}
            horse_count = course.get("horse_count") or "?"
            lines = [
                f"コース情報取得状態：{clean_text(course.get('source_status')) or 'html内に存在しない'}",
                f"推定位置カバー：始 {coverage.get('start', 0)}/{horse_count}・3角 {coverage.get('corner3', 0)}/{horse_count}・4角 {coverage.get('corner4', 0)}/{horse_count}",
                f"トラックバイアス：{clean_text(course.get('track_bias_status')) or 'html内に存在しない'}",
                f"ラップ予測：{clean_text(course.get('lap_prediction_status')) or 'html内に存在しない'}",
                f"前半/後半3F：{course.get('predicted_3f_coverage', 0)}/{horse_count}",
            ]
            matrix = four_corner_rates_display(course.get("four_corner_place_rates"))
            if matrix:
                lines.append(f"4角位置別複勝率：{matrix}")
            st.markdown("<br>".join(plain_text_to_html(line) for line in lines), unsafe_allow_html=True)
        if jockey:
            st.write(
                f"騎手コースHTML：{clean_text(jockey.get('source_status')) or '未アップロード'}"
                + (f" / {len(jockey.get('horses') or {})}頭" if jockey.get("horses") else "")
            )
        raw_records = []
        for row in table.to_dict("records"):
            raw = join_nonempty(
                [pick(row, "position_start_market"), pick(row, "position_corner3_market"), pick(row, "position_corner4_market")],
                sep=" / ",
            )
            if raw and raw != "未取得 / 未取得 / 未取得":
                raw_records.append(
                    {
                        "馬": join_nonempty([horse_no(pick(row, "馬番", "馬")), pick(row, "馬名")], sep=" "),
                        "生座標（始/3/4角）": raw,
                        "人間向け位置": clean_text(pick(row, "position_path_market")) or "位置不明",
                    }
                )
        if raw_records:
            st.dataframe(pd.DataFrame.from_records(raw_records), use_container_width=True, hide_index=True)
        watch_records = []
        for row in table.to_dict("records"):
            label = clean_text(pick(row, "ability_watch_label"))
            if not label:
                continue
            watch_records.append(
                {
                    "馬": join_nonempty([horse_no(pick(row, "馬番", "馬")), pick(row, "馬名")], sep=" "),
                    "能力注記": label,
                    "ability_top_match": bool(pick(row, "ability_top_match")),
                    "ability_top3_unmarked": bool(pick(row, "ability_top3_unmarked")),
                    "market_supported_unmarked": bool(pick(row, "market_supported_unmarked")),
                    "high_risk_unmarked": bool(pick(row, "high_risk_unmarked")),
                    "ability_gap_1_2": pick(row, "ability_gap_1_2"),
                }
            )
        if watch_records:
            st.write("能力順位×印×保存オッズ 監査")
            st.dataframe(pd.DataFrame.from_records(watch_records), use_container_width=True, hide_index=True)
        if result_race_mode(result) == "nar":
            nar_audit_columns = existing_columns(
                table,
                [
                    "馬番",
                    "馬名",
                    "nar_top5_score",
                    "nar_top5_rank",
                    "nar_top5_mark",
                    "nar_pure_ability_score",
                    "nar_pure_ability_rank",
                    "nar_ability_gap_from_top",
                    "baseline_ver3_current_evaluation_rank",
                    "ver3_score",
                    "baseline_ver3_final_mark",
                    "nar_top5_swap_status",
                    "partner_trust_score",
                    "partner_trust_level",
                    "partner_trust_reason",
                    "nar_distance_bonus",
                    "nar_course_bonus",
                    "nar_pace_bonus",
                    "nar_recent_bonus",
                    "race_purchase_judgement",
                    "race_purchase_score",
                    "ability_gap_1_2",
                    "honmei_market_rank",
                    "trusted_partner_count",
                    "win_bet_allowed",
                    "recommended_ticket_mode",
                    "nar_warning_candidate",
                    "nar_warning_reason",
                ],
            )
            if nar_audit_columns:
                st.write("NAR Top5・購入判定 監査")
                st.dataframe(table.loc[:, nar_audit_columns], use_container_width=True, hide_index=True)
        legacy_columns = existing_columns(
            table,
            ["表示印", "最終印", "グループ", "AI点", "総合評価", "SS指数", "SS", "BUY", "単勝期待値", "軸信頼度"],
        )
        if legacy_columns:
            st.write("旧評価・印（互換表示）")
            st.dataframe(table.loc[:, legacy_columns], use_container_width=True, hide_index=True)
        render_raw_text_section("旧AIレース考察", result.ai_race_review)
        render_raw_text_section("旧馬券構成", result.betting_structure)


def render_market_user_selection(result: PredictionResult, table: pd.DataFrame) -> None:
    st.subheader("自分の選択を保存")
    debug = ((getattr(result, "debug_info", {}) or {}).get("market_compare") or {})
    saved = debug.get("user_selection") if isinstance(debug.get("user_selection"), dict) else {}
    options = [
        join_nonempty([horse_no(pick(row, "馬番", "馬")), pick(row, "馬名")], sep=" ")
        for row in table.to_dict("records")
    ]
    default_horses = [value for value in saved.get("horses", []) if value in options]
    selected = st.multiselect("気になる馬・本命候補・相手候補", options, default=default_horses, key="market_user_horses")
    reason = st.text_area("理由", value=clean_text(saved.get("reason")), placeholder="例：A帯7倍 / 同距離 / 状態↑", key="market_user_reason")
    ticket = st.text_input("券種・買い方（自由入力）", value=clean_text(saved.get("ticket")), key="market_user_ticket")
    if st.button("今回の選択を保存", use_container_width=True, key="save_market_user_selection"):
        market = dict(debug)
        market["user_selection"] = {"horses": list(selected), "reason": reason.strip(), "ticket": ticket.strip()}
        all_debug = dict(getattr(result, "debug_info", {}) or {})
        all_debug["market_compare"] = market
        result.debug_info = all_debug
        st.session_state.prediction_result = result
        st.success("今回の選択を予測データへ保存しました。固定保存すると一緒に記録されます。")


def format_signed_number(value: Any) -> str:
    number = to_float(value)
    return "未取得" if number is None else f"{number:+.1f}kg"


def append_nar_star_display_trace(
    result: PredictionResult,
    stage: str,
    table: pd.DataFrame,
    *,
    horse_no_pos: int = 2,
    horse_name_pos: int = 3,
) -> None:
    if result.race_mode != "nar" or table is None or getattr(table, "empty", False):
        return
    debug_info = getattr(result, "debug_info", None)
    if debug_info is None:
        result.debug_info = {}
        debug_info = result.debug_info
    flag = f"_logged_{stage}"
    if debug_info.get(flag):
        return
    rows = []
    for _, row in table.iterrows():
        rows.append(
            star_trace_row(
                horse_no=row.iloc[horse_no_pos] if len(row) > horse_no_pos else "",
                horse_name=row.iloc[horse_name_pos] if len(row) > horse_name_pos else "",
                year_max_index=_star_trace_value(row, "year_max_index", 23),
                star_max_index=_star_trace_value(row, "star_max_index", 24),
                star_source=row.get("star_max_source"),
            )
        )
    debug_info.setdefault("nar_star_trace", []).extend(log_star_trace(stage, rows))
    debug_info[flag] = True


def _star_trace_value(row: pd.Series, key: str, fallback_pos: int):
    value = row.get(key)
    if value is not None:
        try:
            if pd.notna(value):
                return value
        except TypeError:
            return value
    if len(row) > fallback_pos:
        return row.iloc[fallback_pos]
    return value


def render_raw_text_section(title: str, text: str) -> None:
    st.subheader(title)
    body = clean_multiline(text)
    if not body:
        st.markdown('<div class="ka-section ka-muted">未取得です。</div>', unsafe_allow_html=True)
        return
    st.markdown(f'<div class="ka-section">{plain_text_to_html(body)}</div>', unsafe_allow_html=True)


POWER_GROUPS = [
    ("SS", ""),
    ("A", ""),
    ("B", ""),
    ("C", ""),
    ("Z", ""),
]


def render_race_header(result: PredictionResult) -> None:
    info = result.race_info or {}
    mode = "地方" if result.race_mode == "nar" else "中央"
    title = clean_text(result.race_name) or clean_text(pick(info, "race_name", "レース名")) or "レース"
    items = [
        mode,
        pick(info, "venue", "競馬場", "place"),
        pick(info, "race_number", "R", "レース番号"),
        pick(info, "class", "クラス"),
        pick(info, "post_time", "発走時刻", "発走"),
        pick(info, "distance", "距離"),
        pick(info, "surface", "芝ダート", "馬場種別"),
        pick(info, "turn", "回り"),
        _horse_count_text(result),
    ]
    chips = "".join(f'<span class="ka-chip">{plain_text_to_html(item)}</span>' for item in items if clean_text(item))
    st.markdown(
        f'<div class="ka-dashboard-card"><div class="ka-dashboard-title">レース基本情報</div>'
        f'<div class="ka-dashboard-value">{plain_text_to_html(title)}</div>{chips}</div>',
        unsafe_allow_html=True,
    )


def render_race_summary(result: PredictionResult) -> None:
    rows = result_rows(result)
    if not rows:
        return
    first = rows[0]
    if result.race_mode == "nar":
        # Axis A/B remains saved research data, not a normal UI recommendation.
        return
    if getattr(result, "logic_version", "v3") == "practical":
        practical = ((getattr(result, "debug_info", {}) or {}).get("practical") or {}).get("summary", {})
        st.markdown(
            '<div class="ka-dashboard-card">'
            '<div class="ka-dashboard-title">実戦モード</div>'
            '<div><span class="ka-chip ss">Ver3印を固定</span>'
            '<span class="ka-chip">★/☆/※は補助情報</span>'
            '<span class="ka-chip">◎単勝100円固定</span></div>'
            f'<div class="ka-note">購入判断：{plain_text_to_html(clean_text(practical.get("decision")) or "WATCH")} / '
            '条件適性による順位の強制変更は行いません。</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        return
    if getattr(result, "logic_version", "v3") in {"v4", "v4.1"}:
        summary = dict(getattr(result, "ver4_summary", {}) or {})
        st.markdown(
            '<div class="ka-dashboard-card">'
            '<div class="ka-dashboard-title">レースサマリー Ver4</div>'
            f'<div><span class="ka-chip">{plain_text_to_html("軸信頼度：" + clean_text(summary.get("axis_confidence") or "なし"))}</span>'
            f'<span class="ka-chip">{plain_text_to_html("上位差：" + format_number(summary.get("top_score_gap")))}</span>'
            f'<span class="ka-chip">{plain_text_to_html(clean_text(summary.get("race_competitiveness")) or "未判定")}</span></div>'
            f'<div class="ka-note">判断：{plain_text_to_html(clean_text(summary.get("decision_v4")) or "SKIP")} / '
            f'軸馬：{plain_text_to_html(clean_text(summary.get("axis_horse_no")) or "—")} / '
            f'軸Score：{plain_text_to_html(format_number(summary.get("axis_score")) or "—")}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        return
    difficulty = clean_text(pick(first, "レース難易度", "race_difficulty")) or "-"
    difficulty_reason = clean_text(pick(first, "レース難易度理由", "race_difficulty_reason")) or "-"
    gap = clean_text(pick(first, "能力差", "ability_gap_level")) or "-"
    axis = clean_text(pick(first, "軸信頼度", "axis_confidence")) or "-"
    axis_reason = clean_text(pick(first, "軸信頼度理由", "axis_confidence_reason")) or "-"
    body = (
        '<div class="ka-dashboard-card">'
        '<div class="ka-dashboard-title">レースサマリー</div>'
        f'<div><span class="ka-chip">{plain_text_to_html("能力差：" + gap)}</span>'
        f'<span class="ka-chip">{plain_text_to_html("難易度：" + difficulty)}</span>'
        f'<span class="ka-chip">{plain_text_to_html("軸信頼度：" + axis)}</span></div>'
        f'<div class="ka-note">{plain_text_to_html(difficulty_reason)}<br>{plain_text_to_html(axis_reason)}</div>'
        '</div>'
    )
    st.markdown(body, unsafe_allow_html=True)


def result_prediction_table(result: PredictionResult) -> pd.DataFrame | None:
    table = result.overall_table
    if table is None or getattr(table, "empty", False):
        table = result.horse_evaluation
    return table


def render_investment_decision(result: PredictionResult) -> InvestmentDecision:
    table = result_prediction_table(result)
    decision = build_investment_decision(
        table,
        result.race_mode,
        race_info=result.race_info,
        prediction_logic_version=getattr(result, "logic_version", "v3"),
    )
    st.subheader("今回買うべき馬券")

    if getattr(result, "logic_version", "v3") == "practical":
        render_practical_investment_decision(decision)
        return decision
    if getattr(result, "logic_version", "v3") in {"v4", "v4.1"}:
        render_ver4_investment_decision(decision)
        return decision

    source_race_count = decision.source_race_count
    race_label = "地方" if decision.race_type == "nar" else "中央"
    source_line = (
        f"{race_label}{source_race_count}R時点の暫定検証"
        if source_race_count
        else f"{race_label}の暫定検証"
    )
    if decision.updated_at:
        source_line += f" / 更新: {decision.updated_at}"

    judgement_class = {
        "買い": "ss",
        "保留": "a",
        "見送り": "z",
    }.get(decision.judgement, "z")

    if decision.selected is None:
        reasons = "<br>".join(plain_text_to_html("・" + line) for line in decision.reason_lines) or "・正式購入条件の一致なし"
        st.markdown(
            '<div class="ka-dashboard-card">'
            f'<div><span class="ka-chip {judgement_class}">総合判定：{plain_text_to_html(decision.judgement)}</span></div>'
            '<div class="ka-dashboard-value">今回は見送り推奨</div>'
            f'<div class="ka-note">今回は正式購入条件に一致する馬券がありません。<br><br>'
            f'見送り理由<br>{reasons}<br><br>{plain_text_to_html(source_line)}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        render_investment_audit(decision)
        return decision

    selected = decision.selected
    score = selected.audit.get("strategy_score")
    confidence = confidence_label(score if isinstance(score, (int, float)) else None)
    tickets = "<br>".join(plain_text_to_html(line) for line in selected.tickets) or "買い目なし"
    matched = "<br>".join(plain_text_to_html("✓ " + line) for line in selected.matched_conditions) or "✓ 条件成立"
    context_lines = decision.final_context_summary or decision.horse_trust_summary
    horse_basis = "<br>".join(
        plain_text_to_html("・" + line) for line in context_lines
    ) or "・対象馬の根拠は未取得"
    ticket_basis = investment_ticket_basis_html(decision)
    alignment_basis = investment_alignment_html(decision)
    caution = ""
    if decision.source_note:
        caution = f"<br>{plain_text_to_html(decision.source_note)}"
    st.markdown(
        '<div class="ka-dashboard-card">'
        f'<div><span class="ka-chip {judgement_class}">総合判定：{plain_text_to_html(decision.judgement)}</span></div>'
        f'<div class="ka-dashboard-value">{plain_text_to_html(selected.ticket_type)} {plain_text_to_html(selected.label)}</div>'
        f'<div class="ka-note">実際の買い目<br>{tickets}<br><br>'
        f'{selected.ticket_count}点 / 合計{decision.total_stake}円（1点100円）<br><br>'
        f'【今回の中心馬・相手馬】<br>{horse_basis}<br><br>'
        f'【馬券側の根拠】<br>{ticket_basis}<br><br>'
        f'【今回評価との一致】<br>{alignment_basis}<br><br>'
        f'過去実績<br>対象{selected.sample_races}R / 的中率{(selected.hit_rate or 0):.1f}% / '
        f'回収率{(selected.expected_roi or 0):.1f}%<br>'
        f'信頼度：{plain_text_to_html(confidence)}<br><br>'
        f'買い条件<br>{matched}<br><br>'
        f'注意<br>{plain_text_to_html(source_line)}{caution}</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    render_investment_audit(decision)
    return decision


def render_practical_investment_decision(decision: InvestmentDecision) -> None:
    is_buy = clean_text(decision.practical_decision) == "BUY"
    label = "BUY" if is_buy else "WATCH"
    chip_class = "ss" if is_buy else "z"
    reason_lines = decision.practical_reason_lines or decision.reason_lines
    reasons = "<br>".join(plain_text_to_html("✓ " + line) for line in reason_lines[:4]) or "判定理由なし"
    honmei = join_nonempty([decision.honmei_horse_no, decision.honmei_horse_name], sep=" ") or "—"
    ticket = "◎単勝 1点100円" if is_buy else "購入なし"
    st.markdown(
        '<div class="ka-dashboard-card">'
        f'<div><span class="ka-chip {chip_class}">{label}</span></div>'
        f'<div class="ka-dashboard-value">{plain_text_to_html(ticket)}</div>'
        f'<div class="ka-note">◎ {plain_text_to_html(honmei)}<br><br>'
        f'判定理由<br>{reasons}<br><br>'
        '予想順位・◎○▲△✓はVer3のままです。★/☆/※は購入判断の補助情報で、必須条件ではありません。'
        '</div></div>',
        unsafe_allow_html=True,
    )


def render_ver4_investment_decision(decision: InvestmentDecision) -> None:
    decision_v4 = clean_text(getattr(decision, "decision_v4", "")) or "SKIP"
    label = {"BUY": "買い", "LIGHT": "軽め", "WATCH": "様子見", "SKIP": "見送り"}.get(decision_v4, decision_v4)
    chip_class = {"BUY": "ss", "LIGHT": "a", "WATCH": "b", "SKIP": "z"}.get(decision_v4, "z")
    selected = decision.selected
    if selected is None:
        reasons = "<br>".join(plain_text_to_html("・" + line) for line in decision.reason_lines) or "・買い条件不成立"
        st.markdown(
            '<div class="ka-dashboard-card">'
            f'<div><span class="ka-chip {chip_class}">Ver4判断：{plain_text_to_html(label)}</span></div>'
            f'<div class="ka-dashboard-value">軸信頼度：{plain_text_to_html(clean_text(decision.axis_confidence_v4) or "なし")}</div>'
            f'<div class="ka-note">軸Score：{plain_text_to_html(format_number(decision.axis_score) or "—")}<br>'
            f'買い候補Score：{plain_text_to_html(format_number(decision.ticket_candidate_score) or "—")}<br><br>'
            f'{reasons}</div></div>',
            unsafe_allow_html=True,
        )
        return

    tickets = "<br>".join(plain_text_to_html(ticket) for ticket in selected.tickets)
    st.markdown(
        '<div class="ka-dashboard-card">'
        f'<div><span class="ka-chip {chip_class}">Ver4判断：{plain_text_to_html(label)}</span></div>'
        f'<div class="ka-dashboard-value">{plain_text_to_html(selected.ticket_type)}　{plain_text_to_html(selected.label)}</div>'
        f'<div class="ka-note">実際の買い目<br>{tickets}<br><br>'
        f'{selected.ticket_count}点 / 合計{decision.total_stake}円（1点100円）<br><br>'
        f'軸Score：{plain_text_to_html(format_number(decision.axis_score) or "—")}<br>'
        f'軸信頼度：{plain_text_to_html(clean_text(decision.axis_confidence_v4) or "—")}<br>'
        f'買い候補Score：{plain_text_to_html(format_number(decision.ticket_candidate_score) or "—")}<br><br>'
        'Horse Scoreと適性で軸・相手を決め、相手VETO通過後に低点数で構成しています。'
        '</div></div>',
        unsafe_allow_html=True,
    )


def investment_alignment_html(decision: InvestmentDecision) -> str:
    lines = decision.ticket_alignment_summary
    if not lines and decision.selected is not None:
        lines = tuple(decision.selected.audit.get("ticket_alignment_summary", ()) or ())
    if not lines:
        return "今回評価との照合データは未取得"
    return "<br>".join(plain_text_to_html(line) for line in lines)


def investment_ticket_basis_html(decision: InvestmentDecision) -> str:
    selected = decision.selected
    if selected is None:
        return "記録なし"
    rationale = decision.ticket_rationale or selected.audit.get("ticket_rationale", {})
    lines = [
        f"{selected.ticket_type} {selected.label}",
        f"過去{selected.sample_races}件",
        f"{int(to_float(rationale.get('hits')) or 0)}的中" if rationale.get("hits") not in (None, "") else "",
        f"回収率 {(selected.expected_roi or 0):.1f}%",
    ]
    max_dependency = rationale.get("max_payout_contribution")
    max_losing = rationale.get("max_losing_streak")
    if max_dependency not in (None, ""):
        lines.append(f"高配当依存 {format_number(max_dependency)}%")
    if max_losing not in (None, ""):
        lines.append(f"最大連敗 {format_number(max_losing)}")
    return "<br>".join(plain_text_to_html(line) for line in lines if clean_text(line)) or "記録なし"


def render_investment_target_horses(result: PredictionResult, decision: InvestmentDecision) -> None:
    selected = decision.selected
    if selected is None or not selected.ticket_horses:
        return
    st.subheader("今回の対象馬")
    context_by_no = {
        clean_text(item.get("horse_number")): clean_text(item.get("display_summary"))
        for item in decision.final_betting_context
    }
    trust_by_no = {clean_text(item.get("horse_no")): clean_text(item.get("summary")) for item in decision.horse_trust}
    horse_lines_list = []
    for label in selected.ticket_horses:
        no_match = re.search(r"(?<!\d)(\d{1,2})(?!\d)", clean_text(label))
        no = no_match.group(1) if no_match else ""
        trust = context_by_no.get(no, "") or trust_by_no.get(no, "")
        horse_lines_list.append(f"{label}\n{trust}" if trust else label)
    horse_lines = "<br><br>".join(plain_text_to_html(line) for line in horse_lines_list)
    matched = "<br>".join(plain_text_to_html("・" + line) for line in selected.matched_conditions) or "・条件成立"
    ticket_lines = " / ".join(selected.tickets)
    st.markdown(
        '<div class="ka-dashboard-card">'
        f'<div class="ka-dashboard-value">{horse_lines}</div>'
        f'<div class="ka-note">一致条件<br>{matched}<br><br>'
        f'採用馬券<br>{plain_text_to_html(selected.ticket_type)} {plain_text_to_html(selected.label)} '
        f'{plain_text_to_html(ticket_lines)}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_investment_audit(decision: InvestmentDecision) -> None:
    if not decision.audit_rows:
        return
    with st.expander("監査モード：馬券戦略選択", expanded=False):
        st.dataframe(pd.DataFrame(decision.audit_rows), use_container_width=True, hide_index=True)


def render_recommended_betting(result: PredictionResult) -> list[BettingRecommendation]:
    if result.race_mode != "jra":
        return []
    table = result.overall_table
    if table is None or getattr(table, "empty", False):
        table = result.horse_evaluation
    recommendations = build_betting_recommendations(table)
    st.subheader("今回のおすすめ買い方")
    if not recommendations:
        st.markdown(
            '<div class="ka-dashboard-card">'
            '<div class="ka-dashboard-title">今回は見送り推奨</div>'
            '<div class="ka-note">現在レースで正式条件に一致する買い方がありません。'
            'ランキング上位を無理に表示せず、条件が成立した時だけ表示します。</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        render_recommendation_audit()
        return []
    blocks = []
    for item in recommendations:
        roi = f"期待回収率：{item.expected_roi:.0f}%" if item.expected_roi is not None else "期待回収率：検証中"
        hit = f"的中率：{item.hit_rate:.1f}%" if item.hit_rate is not None else "的中率：検証中"
        matched = "<br>".join(plain_text_to_html("✓ " + line) for line in item.matched_conditions) or "✓ 条件一致"
        ticket_lines = "<br>".join(plain_text_to_html(line) for line in item.tickets) or "買い目なし"
        blocks.append(
            '<div class="ka-dashboard-card">'
            f'<div class="ka-dashboard-title">{plain_text_to_html(item.stars)}</div>'
            f'<div class="ka-dashboard-value">{plain_text_to_html(item.ticket_type)}　{plain_text_to_html(item.label)}</div>'
            f'<div class="ka-note">一致条件<br>{matched}<br><br>'
            f'過去実績<br>{plain_text_to_html(str(item.sample_races) + "R")} / {plain_text_to_html(roi)} / {plain_text_to_html(hit)}<br><br>'
            f'実際の買い目（{item.ticket_count}点）<br>{ticket_lines}</div>'
            '</div>'
        )
    st.markdown("".join(blocks), unsafe_allow_html=True)
    render_recommendation_audit()
    return recommendations


def render_recommendation_audit() -> None:
    if not LAST_MATCH_AUDIT:
        return
    with st.expander("監査モード：おすすめ買い方判定", expanded=False):
        st.dataframe(pd.DataFrame(LAST_MATCH_AUDIT), use_container_width=True, hide_index=True)


def render_purchase_condition_recommendations(
    result: PredictionResult,
    betting_recommendations: list[BettingRecommendation] | None = None,
) -> None:
    if result.race_mode != "jra":
        return
    betting_recommendations = betting_recommendations or []
    adoption_map = adoption_map_from_recommendations(betting_recommendations)
    adopted_horse_numbers = set(adoption_map)
    if not adopted_horse_numbers:
        return
    table = result.overall_table
    if table is None or getattr(table, "empty", False):
        table = result.horse_evaluation
    recommendations = build_purchase_condition_recommendations(
        table,
        adopted_horse_numbers=adopted_horse_numbers,
        adoption_map=adoption_map,
    )
    if not recommendations:
        return
    st.subheader("今回のおすすめ購入条件")
    blocks = []
    for item in recommendations:
        condition_lines = "<br>".join(plain_text_to_html(label) for label in item.condition_labels)
        horses = " / ".join(item.matched_horses)
        adopted = " / ".join(item.adopted_betting_labels)
        tickets = " / ".join(item.recommended_ticket_types) or plain_text_to_html(item.ticket_type)
        blocks.append(
            '<div class="ka-dashboard-card">'
            f'<div class="ka-dashboard-title">{plain_text_to_html(item.stars)} {plain_text_to_html(tickets)}</div>'
            f'<div class="ka-dashboard-value">{plain_text_to_html(horses)}</div>'
            f'<div class="ka-note">一致条件<br>{condition_lines}<br><br>'
            f'推奨: {plain_text_to_html(tickets)}<br>'
            f'過去実績: 対象{item.target_horses}頭・{item.target_races}R<br>'
            f'単勝回収率{item.win_roi:.0f}% / 複勝回収率{item.place_roi:.0f}%<br>'
            f'勝率{item.win_rate:.1f}% / 複勝率{item.place_rate:.1f}%<br>'
            f'信頼度: {plain_text_to_html(item.reliability)} / score {item.condition_score:.1f}<br>'
            f'採用買い方: {plain_text_to_html(adopted)}</div>'
            '</div>'
        )
    st.markdown("".join(blocks), unsafe_allow_html=True)


def render_power_map(result: PredictionResult) -> None:
    if result_race_mode(result) == "jra":
        return
    rows = sorted_display_rows(result)
    if not rows:
        return
    st.subheader("勢力図")
    blocks = []
    for group, _label in POWER_GROUPS:
        nums = group_numbers(rows, group)
        if not nums:
            continue
        blocks.append(
            f'<div class="ka-power-group"><span class="ka-chip {group.lower()}">{plain_text_to_html(group)}</span>'
            f'<div class="ka-dashboard-value">{plain_text_to_html("・".join(nums))}</div></div>'
        )
    if blocks:
        st.markdown("".join(blocks), unsafe_allow_html=True)


def render_race_flow(result: PredictionResult) -> None:
    rows = sorted_display_rows(result)
    if not rows:
        return
    st.subheader("レース展開・レース考察")
    raw_flow = extract_raw_section(result, ["展開予想"])
    pace = extract_named_value(raw_flow, ["ペース", "想定ペース"]) or "既存展開考察を確認"
    front, middle, back, unknown = running_position_groups(rows)
    body = [
        '<div class="ka-dashboard-card">',
        '<div class="ka-dashboard-title">前半の展開予想</div>',
        f'<div class="ka-chip">{plain_text_to_html("想定ペース：" + pace)}</div>',
        flow_line_html("前方", front),
        flow_line_html("中団", middle),
        flow_line_html("後方", back),
    ]
    if unknown:
        body.append(flow_line_html("未分類", unknown))
    body.append("</div>")
    flow_review = race_flow_review_lines(rows, pace, race_mode=result.race_mode)
    if flow_review:
        body.append('<div class="ka-dashboard-card"><div class="ka-dashboard-title">レース考察</div>')
        body.append(
            '<div class="ka-note">'
            + plain_text_to_html("\n\n".join(flow_review))
            + "</div>"
        )
        body.append("</div>")
    st.markdown("".join(body), unsafe_allow_html=True)

    review = strip_section_title(result.ai_race_review, "AIレース考察")
    if clean_multiline(review):
        with st.expander("展開考察本文", expanded=False):
            st.markdown(f'<div class="ka-section">{plain_text_to_html(clean_multiline(review))}</div>', unsafe_allow_html=True)


def render_horse_summary_cards(result: PredictionResult) -> None:
    materials = material_map(result)
    rows = sorted_display_rows_with_value_support(result)
    if not rows:
        st.info("馬別サマリーは未取得です。")
        return
    rows = annotate_supplementary(rows, result.overall_table.to_dict('records') if result.overall_table is not None else [], result.race_mode, getattr(result, 'race_info', {}) or {})
    if result_race_mode(result) == "nar":
        from core.nar_display_mark import summary_rows
        rows = summary_rows(rows)
    overall_rows_by_horse = build_overall_rows_by_horse(result.overall_table)
    display_rows = {horse_key(h): h for h in display_index_rows(rows, list(overall_rows_by_horse.values()), getattr(result, "race_info", {}) or {}, result.race_mode)}

    def card_html(row: dict[str, Any]) -> str:
        horse_key = normalize_horse_number_key(pick(row, "馬番", "馬"))
        index_row = overall_rows_by_horse.get(horse_key, {})
        markup = horse_summary_card_html(row, result.race_mode, index_row, getattr(result, "race_info", {}) or {}, material=materials.get(horse_key))
        source = merged_card_source(row, index_row)
        old_stats = jockey_course_stats_card_text(source)
        if old_stats:
            markup = markup.replace(plain_text_to_html(old_stats), plain_text_to_html(jockey_place_text(source)))
        else:
            markup = markup.replace('</div>', '<div class="ka-note">' + plain_text_to_html(jockey_place_text(source)) + '</div></div>', 1)
        old_star = star_summary_text(index_row)
        new_star = recent_condition_stars(index_row, getattr(result, 'race_info', {}) or {})['★']
        if old_star:
            markup = markup.replace(plain_text_to_html(old_star), plain_text_to_html(new_star))
        source.update(display_rows.get(horse_key, {}))
        extra = supplementary_card_html(source, result.race_mode)
        markup = markup.replace('<div class="ka-muted">詳細を見る</div>', extra + '<div class="ka-muted">詳細を見る</div>', 1)
        return markup

    st.subheader("馬別サマリーカード")
    for row in rows:
        st.markdown(card_html(row), unsafe_allow_html=True)


def render_backtest_reference(result: PredictionResult) -> None:
    rows = sorted_display_rows_with_value_support(result)
    references = value_reference_rows()
    honmei = next((row for row in rows if display_mark_from_row(row, result.race_mode) == "◎"), None)
    current_ref = current_mark_reference(honmei) if honmei else None
    blocks: list[str] = []
    for item in references:
        blocks.append(backtest_reference_line(item))
    if current_ref:
        blocks.append("現在◎参考： " + backtest_reference_line(current_ref))
    value_rows = [row for row in rows if truthy_display(pick(row, "value_signal"))]
    if value_rows:
        value_bits = []
        for row in value_rows:
            value_bits.append(
                join_nonempty(
                    [
                        pick(row, "馬番", "馬"),
                        pick(row, "馬名"),
                        clean_text(pick(row, "value_reason")),
                    ],
                    sep=" ",
                )
            )
        blocks.append("妙味あり候補： " + " / ".join(value_bits))
    if not blocks:
        return
    st.subheader("過去検証参考")
    st.caption("現行印を過去データで続けた場合の参考値です。予想順位・印・能力値には反映していません。")
    body = "<br>".join(plain_text_to_html(block) for block in blocks if clean_text(block))
    st.markdown(f'<div class="ka-dashboard-card"><div class="ka-note">{body}</div></div>', unsafe_allow_html=True)


def backtest_reference_line(item: dict[str, Any]) -> str:
    label = clean_text(item.get("label")) or "参考"
    sample = item.get("sample")
    hit_rate = item.get("hit_rate")
    roi = item.get("roi")
    top1 = item.get("top1_excluded_roi")
    category = clean_text(item.get("category")) or "未校正"
    parts = [
        label,
        f"{int(to_float(sample) or 0)}件",
        f"的中{format_number(hit_rate)}%" if to_float(hit_rate) is not None else "",
        f"回収{format_number(roi)}%" if to_float(roi) is not None else "",
        f"最大除外{format_number(top1)}%" if to_float(top1) is not None else "",
        f"→ {category}",
    ]
    return "｜".join(part for part in parts if clean_text(part))


def card_pick(row: dict[str, Any], index_row: dict[str, Any], *names: str) -> Any:
    value = pick(row, *names)
    if not is_missing_value(value):
        return value
    return pick(index_row, *names)


def merged_card_source(row: dict[str, Any], index_row: dict[str, Any]) -> dict[str, Any]:
    merged = dict(index_row or {})
    for key, value in (row or {}).items():
        if not is_missing_value(value):
            merged[key] = value
    return merged


def ability_value_for_card(row: dict[str, Any], index_row: dict[str, Any], race_mode: str = "") -> Any:
    if clean_text(race_mode).lower() == "jra":
        return card_pick(
            row,
            index_row,
            "jra_pure_ability_score",
            "market_ability_score",
            "ability_value",
            "saved_ability_value",
            "能力評価値",
        )
    if clean_text(race_mode).lower() == "nar":
        return card_pick(
            row,
            index_row,
            "nar_pure_ability_score",
            "market_ability_score",
            "ability_value",
            "saved_ability_value",
            "能力評価値",
        )
    return card_pick(row, index_row, "horse_score_v4", "能力評価値", "ability_display_score", "raw_score", "_raw_score")


def clamp_ability_display_value(value: Any) -> int | None:
    number = to_float(value)
    if number is None:
        return None
    return int(round(max(0.0, min(100.0, number))))


def ability_bar_html(row: dict[str, Any], index_row: dict[str, Any], race_mode: str = "") -> str:
    display_value = clamp_ability_display_value(ability_value_for_card(row, index_row, race_mode))
    if display_value is None:
        return ""
    return (
        '<div class="ka-ability-wrap">'
        '<div class="ka-ability-head"><span>能力評価</span>'
        f'<span>{display_value}</span></div>'
        '<div class="ka-ability-track">'
        f'<div class="ka-ability-fill" style="width:{display_value}%"></div>'
        '</div></div>'
    )


def signed_material_value(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return ""
    if abs(number) < 0.05:
        return "±0"
    sign = "+" if number > 0 else ""
    return f"{sign}{format_number(number)}"


def index_material_badge(label: str, value: Any) -> tuple[str, str] | None:
    number = to_float(value)
    if number is None:
        return None
    if number >= 60:
        return f"{label}◎", "plus"
    if number >= 45:
        return f"{label}○", "neutral"
    return f"{label}△", "minus"


def initial_blinker_source(
    row: dict[str, Any],
    race_mode: str,
    index_row: dict[str, Any] | None = None,
) -> str:
    if race_mode != "jra":
        return ""
    index_row = index_row or {}
    fields = [
        "補足",
        "supplement_note",
        "評価／検討材料",
        "評価/検討材料",
        "調教/評価/検討材料",
        "馬具",
        "新聞コメント",
        "厩舎コメント",
        "stable_comment",
        "表示コメント",
        "display_comment",
    ]
    text = " ".join(clean_text(card_pick(row, index_row, field)) for field in fields)
    if not text:
        return ""
    first_blinker_patterns = ["初ブリンカー", "初Ｂ", "初B", "B初", "Ｂ初", "ブリンカー初", "初めてブリンカー"]
    if any(pattern in text for pattern in first_blinker_patterns):
        return text
    return ""


def ability_material_badges(
    row: dict[str, Any],
    index_row: dict[str, Any],
    race_mode: str,
) -> list[tuple[str, str]]:
    badges: list[tuple[str, str]] = []
    age_adjustment = card_pick(row, index_row, "年齢補正", "age_adjustment")
    age_text = signed_material_value(age_adjustment)
    if age_text:
        tone = "plus" if age_text.startswith("+") else "minus" if age_text.startswith("-") else "neutral"
        badges.append((f"年齢{age_text}", tone))
    else:
        badges.append(("年齢±0", "neutral"))

    for badge in (
        index_material_badge("距離", card_pick(row, index_row, "距離指数")),
        index_material_badge("コース", card_pick(row, index_row, "コース指数")),
    ):
        if badge:
            badges.append(badge)

    state = state_label_from_row(row)
    if state:
        if any(key in state for key in ["上昇", "良化", "安定", "持ち直し", "反発"]):
            badges.append((f"状態{state}", "plus"))
        elif any(key in state for key in ["下降", "急落", "不安", "波"]):
            badges.append((f"状態{state}", "minus"))
        else:
            badges.append((f"状態{state}", "neutral"))

    weight = compact_weight_text(row)
    if weight:
        if "前走データなし" in weight:
            badges.append(("斤量不明", "neutral"))
        elif "+" in weight or "＋" in weight:
            badges.append(("斤量増", "minus"))
        elif "-" in weight or "－" in weight:
            badges.append(("斤量減", "plus"))
        elif "±" in weight or "ﾂｱ" in weight:
            badges.append(("斤量±0", "neutral"))

    jockey = compact_jockey_text(row)
    if jockey:
        if "乗替" in jockey or "乗り替" in jockey or "乗り替わり" in jockey:
            badges.append(("乗替△", "minus"))
        elif "継続" in jockey:
            badges.append(("継続", "plus"))

    if initial_blinker_source(row, race_mode, index_row):
        badges.append(("初B", "info"))

    pace_mark = clean_text(card_pick(row, index_row, "展開印", "pace_mark"))
    if pace_mark:
        badges.append((f"展開{pace_mark}", "neutral"))

    return badges[:8]


def material_badges_html(badges: list[tuple[str, str]]) -> str:
    if not badges:
        return ""
    parts = [
        f'<span class="ka-material-badge {plain_text_to_html(tone)}">{plain_text_to_html(label)}</span>'
        for label, tone in badges
    ]
    return '<div class="ka-material-badges">' + "".join(parts) + "</div>"


def horse_summary_card_html(
    row: dict[str, Any],
    race_mode: str,
    overall_row: dict[str, Any] | None = None,
    race_info: dict[str, Any] | None = None,
    material: dict[str, Any] | None = None,
) -> str:
    is_jra = clean_text(race_mode).lower() == "jra"
    is_nar = clean_text(race_mode).lower() == "nar"
    is_top5_mode = is_jra or is_nar
    index_row = row if overall_row is None else overall_row
    recent_source = merged_card_source(row, index_row)
    if is_jra:
        recent_source.update({key: value for key, value in row.items() if key.startswith('_display_jra_top5_')})
    mark = display_mark_from_row(row, race_mode)
    no = clean_text(pick(row, "馬番", "馬"))
    name = clean_text(pick(row, "馬名"))
    odds = format_odds(pick(row, "単勝オッズ", "オッズ", "単勝"))
    group = "" if is_top5_mode else display_group_from_row(row)
    age = clean_text(pick(row, "馬年齢", "性齢", "馬齢")) or "—"
    weight = compact_weight_text(row)
    jockey = compact_jockey_text(row)
    jockey_stats = jockey_course_stats_card_text(recent_source)
    style = display_running_style_from_row(row) or "データなし"
    star = star_summary_text(index_row)
    distance = index_summary_text("距離", pick(index_row, "距離指数"))
    course = index_summary_text("コース", pick(index_row, "コース指数"))
    state = state_label_from_row(row)
    recent_summary = recent_races_summary_text(recent_source)
    recent_detail = rich_recent_races_detail_text(recent_source)
    condition_fit = resolved_condition_fit(recent_source, race_info)
    condition_badge = condition_fit_badge_text(recent_source, race_info)
    condition_status = clean_text(condition_fit.get("condition_fit_data_status")) or "—"
    practical_warning = clean_text(card_pick(row, index_row, "practical_warning_reason"))
    legacy_recent_detail = recent3_detail_text(index_row)
    if clean_text(legacy_recent_detail):
        if clean_text(recent_detail) and "データなし" not in clean_text(recent_detail):
            recent_detail = f"{recent_detail}\n\n{legacy_recent_detail}"
        else:
            recent_detail = legacy_recent_detail
    corner4 = clean_text(card_pick(row, index_row, "4隗剃ｺ域Φ", "4角予想", "4角評価", "corner4_evaluation"))
    straight = clean_text(card_pick(row, index_row, "逶ｴ邱夊ｩ穂ｾ｡", "直線評価", "straight_evaluation"))
    ability_raw = ability_value_for_card(row, index_row, race_mode)
    ability_display = clamp_ability_display_value(ability_raw)
    ability_bar = ability_bar_html(row, index_row, race_mode)
    material_badges = ability_material_badges(row, index_row, race_mode)
    if clean_text(row.get("jockey_positive_reason")):
        material_badges.append((clean_text(row["jockey_positive_reason"]), "positive"))
    material_badges_markup = material_badges_html(material_badges)
    material_labels = " ／ ".join(label for label, _tone in material_badges)
    first_blinker_source = initial_blinker_source(row, race_mode, index_row)
    training_label = market_training_text(recent_source, race_mode)
    stable_comment = market_stable_comment_text(recent_source, race_mode)
    course_material = clean_text(card_pick(row, index_row, "course_material_label"))
    course_material_detail = clean_text(card_pick(row, index_row, "course_material_detail"))
    merged_netkeiba_row = {}
    if isinstance(index_row, Mapping):
        merged_netkeiba_row.update(index_row)
    if isinstance(row, Mapping):
        merged_netkeiba_row.update(row)
    netkeiba_favorable = clean_text(market_netkeiba_position_text(merged_netkeiba_row))
    value_signal = truthy_display(card_pick(row, index_row, "value_signal"))
    value_reason = clean_text(card_pick(row, index_row, "value_reason"))
    value_plus = card_pick(row, index_row, "value_plus_materials")
    value_minus = card_pick(row, index_row, "value_minus_materials")
    mark_part = mark if mark else ""
    quick_items = [
        f"{age}　{weight}" if weight else age,
        jockey,
        jockey_stats,
        f"脚質：{style}",
        star,
        distance,
        course,
        f"条件実績：{condition_badge}" if condition_badge else "",
        f"状態：{state}",
    ]
    if training_label:
        quick_items.append(training_label)
    # Original stable comment remains in the expanded horse details.
    if course_material:
        quick_items.append(f"コース：{course_material}")
    if netkeiba_favorable:
        quick_items.append(netkeiba_favorable)
    if value_signal:
        quick_items.append(f"妙味あり：{value_reason}")
    horse_score_v4 = card_pick(row, index_row, "horse_score_v4")
    race_rank_v4 = card_pick(row, index_row, "race_rank_v4")
    if is_jra:
        jra_rank, jra_score = official_jra_values(recent_source)
        jra_reason = clean_text(card_pick(row, index_row, "v1_final_reason"))
        pure_rank = card_pick(row, index_row, "jra_pure_ability_rank", "_v1_ability_rank", "market_ability_rank", "ability_rank")
        quick_items.insert(0, f"純能力 {format_number(ability_raw) or '—'}（{rank_display(pure_rank)}）")
        quick_items.insert(0, official_jra_text(recent_source))
        if jra_reason:
            quick_items.append(f"JRA理由：{jra_reason}")
    elif is_nar:
        nar_rank = canonical_nar_ability_rank(row)
        nar_ability = card_pick(row, index_row, "nar_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value")
        if not is_missing_value(nar_ability):
            quick_items.insert(0, f"純能力：{format_number(nar_ability)}（{rank_display(nar_rank)}）")
        if mark == "✓":
            reason = nar_short_attention_reason(row)
            if reason:
                quick_items.append(f"✓注目：{reason}")
    elif not is_missing_value(horse_score_v4):
        quick_items.insert(0, f"Horse Score：{format_number(horse_score_v4)}（Race Rank {format_number(race_rank_v4)}）")
    if recent_summary:
        quick_items.append(f"近3走\n{recent_summary}")
    if practical_warning:
        quick_items.append(f"warning：{practical_warning}")
    if corner4:
        quick_items.append(f"4角：{corner4}")
    if straight:
        quick_items.append(f"直線：{straight}")
    quick = "<br>".join(plain_text_to_html(item) for item in quick_items if clean_text(item))
    central_lines = central_card_lines(row) if race_mode == "jra" else []
    stable_comment_detail = (clean_text(pick(recent_source, "stable_comment_market", "厩舎コメント", "新聞コメント", "stable_comment")) if is_jra else stable_comment) or "厩舎コメント：—"
    detail_lines = [
        "出走馬詳細",
        (f"{mark_part} {no} {name}".strip() if is_top5_mode else f"【{group}】{mark_part} {no} {name}".strip()),
        f"{age}",
        weight,
        jockey,
        f"騎手成績：{jockey_stats or '—'}",
        clean_text(row.get("jockey_positive_reason")),
        f"脚質：{style}",
        f"オッズ：{odds or '—'}",
        "",
        f"距離指数：{format_index_value(pick(index_row, '距離指数'))}",
        f"コース指数：{format_index_value(pick(index_row, 'コース指数'))}",
        f"★最高指数：{format_star_value(pick(index_row, '★最高指数', 'star_max_index'))}",
        f"状態：{state}",
        "",
        "近3走",
        recent_detail,
        f"3走平均：{format_index_value(pick(index_row, '平均指数', '3走平均', '近3走平均'))}",
        "",
        f"★該当走：{clean_text(pick(index_row, '★該当走', 'star_max_race')) or '—'}",
        f"★条件：{star_condition_text_from_row(index_row) or '—'}",
        f"条件実績：{condition_badge or '—条件実績なし'}",
        f"条件実績理由：{clean_text(condition_fit.get('condition_fit_reason')) or '—'}",
        f"condition data status：{condition_status}",
        f"条件実績該当走：{condition_fit_matched_runs_text(condition_fit)}",
        f"warning：{practical_warning or '—'}",
        f"{'純能力' if is_jra else '能力評価値'}：{format_number(ability_raw) or '—'}",
        f"能力評価表示：{ability_display if ability_display is not None else '—'}",
        f"表示材料：{material_labels or '—'}",
        "数値補正：なし（既存の能力評価値をそのまま表示）",
        "二重補正回避：年齢・距離・コース・斤量・騎手は通常カードの材料表示のみ",
        f"調教表示：{training_label or '—'}",
        stable_comment_detail if stable_comment_detail.startswith("厩舎コメント") else f"厩舎コメント：{stable_comment_detail}",
        f"展開/コース：{course_material or '—'}",
        f"展開/コース監査：{course_material_detail or '—'}",
        f"netkeiba想定：{netkeiba_favorable or '—'}",
        f"妙味あり：{'該当' if value_signal else '—'}",
        f"妙味理由：{value_reason or '—'}",
        f"妙味＋材料：{reason_list_text(value_plus) or '—'}",
        f"妙味－材料：{reason_list_text(value_minus) or '—'}",
        f"近3走指数推移：{recent3_text_from_row(index_row, row)}",
        f"4角：{corner4 or '—'}　直線：{straight or '—'}",
        f"コメント：{short_comment_from_row(row)}",
        f"穴候補：{'該当' if truthy_display(pick(row, '穴候補', 'hole_candidate')) else '—'}　注意馬：{'該当' if truthy_display(pick(row, '注意馬', 'watch_horse')) else '—'}",
    ]
    if is_jra:
        detail_lines.extend(
            [
                "",
                f"JRA Top5順位：{rank_display(official_jra_values(recent_source)[0])}",
                f"JRA Top5スコア：{format_number(official_jra_values(recent_source)[1]) or '—'}",
                f"JRA最終印：{clean_text(card_pick(row, index_row, 'v1_final_mark')) or '—'}",
                f"JRA役割：{clean_text(card_pick(row, index_row, 'v1_final_role')) or '—'}",
                f"JRA最終理由：{clean_text(card_pick(row, index_row, 'v1_final_reason')) or '—'}",
                f"能力首位差：{format_number(card_pick(row, index_row, 'jra_ability_gap_from_top')) or '—'}",
                f"再現性補正：{signed_number_display(card_pick(row, index_row, 'jra_repro_bonus'))}",
                f"展開補正：{signed_number_display(card_pick(row, index_row, 'jra_pace_bonus'))}",
                f"調教補正：{signed_number_display(card_pick(row, index_row, 'jra_training_bonus'))}",
                f"状態：{clean_text(card_pick(row, index_row, 'v1_state_eval')) or '—'}（参考表示・スコア加点なし）",
            ]
        )
    elif is_nar:
        attention_reason = nar_short_attention_reason(row) if mark == "✓" else ""
        detail_lines.extend(
            [
                "",
                f"NAR正式順位：{rank_display(row.get('nar_final_rank')) if row.get('pure_ability_top5_group') else '圏外（注目参考）'}",
                f"NAR最終印：{display_mark_from_row(row, race_mode) or '—'}",
                f"NAR役割：{clean_text(card_pick(row, index_row, 'nar_top5_role')) or '—'}",
                f"相手信頼度：{clean_text(card_pick(row, index_row, 'partner_trust_level')) or '—'}",
                f"総合注目度：{rank_display(card_pick(row, index_row, 'baseline_ver3_current_evaluation_rank', 'ver3_current_evaluation_rank', 'current_evaluation_rank'))}",
                f"能力首位差：{format_number(card_pick(row, index_row, 'nar_ability_gap_from_top')) or '—'}",
                f"注目理由：{attention_reason or '—'}",
            ]
        )
    elif not is_missing_value(horse_score_v4):
        positive_reasons = card_pick(row, index_row, "positive_reasons_v4")
        negative_reasons = card_pick(row, index_row, "negative_reasons_v4")
        detail_lines.extend(
            [
                "",
                f"Horse Score Ver4：{format_number(horse_score_v4)}",
                f"Race Rank Ver4：{format_number(race_rank_v4)}",
                f"評価理由：{reason_list_text(positive_reasons) or '—'}",
                f"注意理由：{reason_list_text(negative_reasons) or '—'}",
                f"✓理由：{clean_text(card_pick(row, index_row, 'watch_reason_v4')) or '—'}",
            ]
        )
    if race_mode == "jra":
        detail_lines.extend(
            [
                f"初B：{'該当' if first_blinker_source else '—'}",
                f"初B取得元：{shorten_text(first_blinker_source, 80) if first_blinker_source else '—'}",
            ]
        )
    if central_lines:
        detail_lines.extend(["", *central_lines])
    title = (f"{mark_part} {no} {name}　{odds}" if is_top5_mode else f"【{group}】{mark_part} {no} {name}　{odds}").strip()
    if first_blinker_source:
        title = f"{title}　初B"
    return (
        f'<div class="ka-horse-card">'
        f'<details><summary>'
        f'<div class="ka-horse-title-line">'
        + ("" if is_top5_mode or not group else f'<span class="ka-chip {group.lower()}">{plain_text_to_html(group)}</span>')
        + f'<span>{plain_text_to_html(title)}</span></div>'
        f'{card_evaluation_html(recent_source, race_mode, material)}'
        f'<div class="ka-horse-quick">{quick}</div>'
        f'{ability_bar}'
        f'{material_badges_markup}'
        f'<div class="ka-muted">詳細を見る</div>'
        f'</summary><div class="ka-horse-detail">{plain_text_to_html(chr(10).join(line for line in detail_lines if clean_text(line)))}</div></details>'
        f'</div>'
    )


def result_rows(result: PredictionResult) -> list[dict[str, Any]]:
    for table in (result.horse_evaluation, result.overall_table):
        if table is not None and not getattr(table, "empty", False):
            rows = table.to_dict("records")
            if result.race_mode == "nar":
                from core.nar_top5_order import overlay_saved
                rows = overlay_saved(result, rows)
            from core.jockey_positive import overlay as jockey_overlay
            return jockey_overlay(result, rows)
    return []


def result_race_mode(result: PredictionResult) -> str:
    return clean_text(getattr(result, "race_mode", "")).lower()


def jra_top5_row_sort_key(row: dict[str, Any]) -> tuple[int, float, float, int]:
    rank = to_float(row.get("_display_jra_top5_rank", row.get("jra_top5_rank")))
    score = to_float(row.get("jra_top5_score"))
    ability = to_float(row.get("jra_pure_ability_score"))
    number = to_float(row.get("number")) or to_float(pick(row, "馬番", "馬"))
    return (
        int(rank) if rank is not None else 999,
        -(score if score is not None else -9999.0),
        -(ability if ability is not None else -9999.0),
        int(number) if number is not None else 999,
    )


def nar_top5_row_sort_key(row: dict[str, Any]) -> tuple[int, float, float, int]:
    rank = to_float(row.get("nar_top5_rank"))
    score = to_float(row.get("nar_top5_score"))
    ability = to_float(row.get("nar_pure_ability_score")) or to_float(pick(row, "market_ability_score", "ability_value", "saved_ability_value"))
    number = to_float(row.get("number")) or to_float(pick(row, "馬番", "馬"))
    return (
        int(rank) if rank is not None else 999,
        -(score if score is not None else -9999.0),
        -(ability if ability is not None else -9999.0),
        int(number) if number is not None else 999,
    )


def nar_top5_mark_from_rank(rank: Any) -> str:
    value = to_float(rank)
    if value is None:
        return ""
    return {1: "◎", 2: "○", 3: "▲", 4: "✔︎", 5: "△"}.get(int(value), "")


def nar_top5_mark_from_row(row: dict[str, Any]) -> str:
    if "nar_final_mark" in row:
        return clean_text(row.get("nar_final_mark"))
    return nar_top5_mark_from_rank(pick(row, "nar_top5_rank"))


def nar_display_mark_from_row(row: dict[str, Any]) -> str:
    if "nar_final_mark" in row:
        from core.nar_display_mark import display_mark
        return display_mark(row)
    mark = nar_top5_mark_from_row(row)
    if mark:
        return mark
    from core.nar_display_mark import submark
    return submark(row)


def apply_nar_warning_display_limit(rows: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    # Compatibility entry point: selection is race-wide, never per-row.
    from core.nar_check_selection import select
    if not all("nar_check_selected" in r for r in rows):
        rows = select(rows)
    from core.nar_display_mark import submark
    return [dict(row, nar_warning_display=bool(submark(row))) for row in rows]


def nar_ability_gap_label(gap: Any) -> str:
    value = to_float(gap)
    if value is None:
        return "判定保留"
    if value <= 1.0:
        return "同格圏"
    if value <= 3.0:
        return "接戦"
    return "通常"


def nar_warning_reason_display(value: Any) -> str:
    text = clean_text(value)
    if not text:
        return ""
    replacements = {
        "Ver3今回評価Top5": "総合注目度上位",
        "能力外警戒": "能力順位以上に警戒",
        "VER3_ONLY": "総合注目度上位",
        "PURE_ONLY": "純能力Top5のみ",
        "IN/OUT": "",
        "VERY_CLOSE": "同格圏",
        "CLOSE": "接戦",
        "GOOD": "通常",
        "STRONG": "通常",
        "UNKNOWN": "判定保留",
    }
    for before, after in replacements.items():
        text = text.replace(before, after)
    return text.strip(" ：/")


def nar_total_attention_rank(row: dict[str, Any]) -> str:
    return rank_display(pick(row, "baseline_ver3_current_evaluation_rank", "ver3_current_evaluation_rank", "current_evaluation_rank"))


def nar_condition_materials_text(row: dict[str, Any]) -> str:
    parts: list[str] = []
    if clean_text(pick(row, "same_course")) == "★":
        parts.append("★同コース")
    if clean_text(pick(row, "same_distance")) == "★":
        parts.append("★同距離")
    distance_index = to_float(pick(row, "distance_index", "距離指数"))
    course_index = to_float(pick(row, "course_index", "コース指数"))
    if distance_index is not None and distance_index >= 80:
        parts.append(f"距離指数{format_number(distance_index)}")
    if course_index is not None and course_index >= 80:
        parts.append(f"コース指数{format_number(course_index)}")
    return " / ".join(parts)


def nar_short_attention_reason(row: dict[str, Any]) -> str:
    reason = nar_warning_reason_display(row.get("nar_warning_reason"))
    if reason:
        return reason
    if truthy_display(row.get("nar_warning_candidate")):
        return "能力順位以上に警戒"
    return clean_text(row.get("nar_top5_role")) or "純能力Top5"


def jra_enriched_display_rows(result: PredictionResult, rows: list[dict[str, Any]] | None = None,
                              *, comparison: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if comparison is None:
        from core.jra_formal_snapshot import saved_formal_comparison
        comparison = saved_formal_comparison(result)
    source_rows = list(rows or result_rows(result))
    if not source_rows:
        return list((comparison or {}).get("rows", []))
    if comparison is None:
        comparison = build_full_field_comparison(
            source_rows,
            race_mode="jra",
            sort_mode="current",
            race_info=getattr(result, "race_info", {}) or {},
        )
    comparison_by_number = {
        normalize_horse_number_key(row.get("number")): row
        for row in comparison.get("rows", [])
        if isinstance(row, dict) and normalize_horse_number_key(row.get("number"))
    }
    merged_rows: list[dict[str, Any]] = []
    for row in source_rows:
        number_key = normalize_horse_number_key(pick(row, "馬番", "馬", "number", "horse_no", "horse_number"))
        merged = dict(row)
        if number_key in comparison_by_number:
            merged.update(comparison_by_number[number_key])
        merged_rows.append(merged)
    return official_jra_result_rows(result, sorted(merged_rows, key=jra_top5_row_sort_key))


def nar_enriched_display_rows(result: PredictionResult, rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    source_rows = list(rows or result_rows(result))
    if not source_rows:
        return []
    comparison = build_full_field_comparison(
        source_rows,
        race_mode="nar",
        sort_mode="current",
        race_info=getattr(result, "race_info", {}) or {},
    )
    comparison_by_number = {
        normalize_horse_number_key(row.get("number")): row
        for row in comparison.get("rows", [])
        if isinstance(row, dict) and normalize_horse_number_key(row.get("number"))
    }
    merged_rows: list[dict[str, Any]] = []
    for row in source_rows:
        number_key = normalize_horse_number_key(pick(row, "馬番", "馬", "number", "horse_no", "horse_number"))
        merged = dict(row)
        if number_key in comparison_by_number:
            merged.update(comparison_by_number[number_key])
        merged_rows.append(merged)
    for merged in merged_rows:
        merged.update(nar_position_reference(merged))
    from core.nar_top5_order import sort_key
    return sorted(merged_rows, key=sort_key)


def sorted_display_rows(result: PredictionResult) -> list[dict[str, Any]]:
    rows = result_rows(result)
    if result_race_mode(result) == "jra":
        return official_jra_result_rows(result, jra_enriched_display_rows(result, rows))
    if result_race_mode(result) == "nar":
        return nar_enriched_display_rows(result, rows)
    return sorted(rows, key=lambda row: (horse_no(pick(row, "馬番", "馬")) or 999, clean_text(pick(row, "馬名"))))


def sorted_display_rows_with_value_support(result: PredictionResult) -> list[dict[str, Any]]:
    rows = sorted_display_rows(result)
    if not rows:
        return []
    overall_rows_by_horse = build_overall_rows_by_horse(result.overall_table)
    merged_rows: list[dict[str, Any]] = []
    for row in rows:
        horse_key = normalize_horse_number_key(pick(row, "馬番", "馬"))
        merged_rows.append(merged_card_source(row, overall_rows_by_horse.get(horse_key, {})))
    enriched = attach_value_signals(merged_rows, result.race_mode)
    out: list[dict[str, Any]] = []
    for row, value_row in zip(rows, enriched, strict=False):
        copied = dict(row)
        for field in VALUE_FIELD_NAMES:
            if field in value_row:
                copied[field] = value_row[field]
        out.append(copied)
    return out


def _horse_count_text(result: PredictionResult) -> str:
    info = result.race_info or {}
    count = pick(info, "頭数", "horse_count", "runners", "出走頭数")
    if not count:
        count = len(result_rows(result))
    number = to_float(count)
    if number is not None:
        return f"{int(number)}頭"
    text = clean_text(count)
    return text if "頭" in text else f"{text}頭" if text else ""


def recent3_text_from_row(row: dict[str, Any], trend_row: dict[str, Any] | None = None) -> str:
    values = [
        pick(row, "3走前", "race3", "three_back_index"),
        pick(row, "2走前", "race2", "two_back_index"),
        pick(row, "前走", "race1", "last_index"),
    ]
    parts = [format_number(value) if not is_missing_value(value) else "-" for value in values]
    trend = clean_text(pick(trend_row or row, "近3走傾向", "recent3_trend"))
    if not trend:
        return " → ".join(parts)
    arrow = "↗" if trend in {"連続上昇", "上昇", "持ち直し", "反発"} else "↘" if trend in {"連続下降", "下降", "急落"} else "→"
    return f"{' → '.join(parts)}　{arrow} {trend}"


def star_text_from_row(row: dict[str, Any]) -> str:
    star = pick(row, "★最高指数", "star_max_index")
    if is_missing_value(star):
        return "なし"
    star_text = format_number(star) or clean_text(star)
    race = clean_text(pick(row, "★該当走", "star_max_race"))
    condition_text = star_condition_text_from_row(row)
    pieces = [f"★{star_text}"]
    if condition_text:
        pieces.append(condition_text)
    if race:
        pieces.append(race)
    return "｜".join(pieces)


def star_condition_text_from_row(row: dict[str, Any]) -> str:
    condition = clean_text(pick(row, "★条件", "star_max_condition"))
    if condition:
        return condition
    level = clean_text(pick(row, "star_match_level"))
    return "今回と同条件" if level and level != "none" else ""


def condition_fit_matched_runs_text(condition_fit: dict[str, Any]) -> str:
    runs = condition_fit.get("matched_past_runs") if isinstance(condition_fit, dict) else []
    if not isinstance(runs, list) or not runs:
        return "—"
    labels: list[str] = []
    for run in runs[:3]:
        if not isinstance(run, dict):
            continue
        label = clean_text(run.get("label"))
        venue = clean_text(run.get("venue"))
        distance = clean_text(run.get("distance"))
        distance_text = f"{distance}m" if distance and distance.isdigit() else distance
        finish = clean_text(run.get("finish"))
        index = clean_text(run.get("time_index"))
        parts = [label, venue, distance_text, finish, f"指数{index}" if index else ""]
        text = " ".join(part for part in parts if part)
        if text:
            labels.append(text)
    return " / ".join(labels) if labels else "—"


def truthy_display(value: Any) -> bool:
    if is_missing_value(value):
        return False
    if isinstance(value, bool):
        return value
    text = clean_text(value).lower()
    return text not in {"", "-", "なし", "false", "0", "no", "nan", "none", "×"}


def display_group_from_row(row: dict[str, Any]) -> str:
    group = clean_text(pick(row, "グループ", "display_group", "能力グループ", "ability_group", "勢力図グループ", "group_v4"))
    if group in {"SS", "A", "B", "C", "Z", "未評価"}:
        return group
    return display_group_from_mark(display_mark_from_row(row))


def display_group_from_mark(mark: Any) -> str:
    text = clean_text(mark)
    if text == "◎":
        return "SS"
    if text in {"○", "▲"}:
        return "A"
    if text == "△":
        return "B"
    if text in {"✓", "✔"}:
        return "C"
    return "Z"


def original_mark_from_row(row: dict[str, Any]) -> str:
    return clean_text(pick(row, "元印", "original_mark", "旧印", "old_final_mark", "最終印"))


def group_numbers(rows: list[dict[str, Any]], group: str) -> list[str]:
    return [clean_text(pick(row, "馬番", "馬")) for row in rows if display_group_from_row(row) == group and clean_text(pick(row, "馬番", "馬"))]


def flow_line_html(label: str, nums: list[str]) -> str:
    value = "・".join(nums) if nums else "—"
    return f'<div class="ka-power-row"><b>{plain_text_to_html(label)}</b><br>{plain_text_to_html(value)}</div>'


def running_position_groups(rows: list[dict[str, Any]]) -> tuple[list[str], list[str], list[str], list[str]]:
    front: list[str] = []
    middle: list[str] = []
    back: list[str] = []
    unknown: list[str] = []
    for row in rows:
        no = clean_text(pick(row, "馬番", "馬"))
        if not no:
            continue
        style = display_running_style_from_row(row)
        if style in {"逃げ", "先行"}:
            front.append(no)
        elif style == "差し":
            middle.append(no)
        elif style == "追込":
            back.append(no)
        else:
            unknown.append(no)
    return front, middle, back, unknown


def horse_refs(rows: list[dict[str, Any]], numbers: list[str], limit: int = 4) -> str:
    by_number = {clean_text(pick(row, "馬番", "馬")): row for row in rows}
    refs = []
    for no in numbers[:limit]:
        name = clean_text(pick(by_number.get(no, {}), "馬名"))
        refs.append(f"{no}番{name}" if name else f"{no}番")
    if len(numbers) > limit:
        refs.append("ほか")
    return "・".join(refs) if refs else "該当なし"


def race_flow_review_lines(rows: list[dict[str, Any]], pace: str, race_mode: str = "") -> list[str]:
    if clean_text(race_mode).lower() == "jra":
        return jra_race_flow_review_lines(rows, pace)
    if clean_text(race_mode).lower() == "nar":
        return nar_race_flow_review_lines(rows, pace)
    front, middle, _back, _unknown = running_position_groups(rows)
    lines = [
        f"【スタート】\n{horse_refs(rows, front)}がハナ・好位候補。{horse_refs(rows, middle)}は中団から運ぶ想定です。",
        f"【前半】\n想定ペースは{pace}。先頭に行く馬と、最後まで残る評価は分けて確認します。",
    ]
    return lines


def jra_race_flow_review_lines(rows: list[dict[str, Any]], pace: str) -> list[str]:
    top_rows = sorted(rows, key=jra_top5_row_sort_key)
    top5 = [row for row in top_rows if (to_float(row.get("v1_final_rank")) or 999) <= 5]
    if not top5:
        top5 = top_rows[:5]
    front_top5 = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if jra_row_position_group(row) == "front"]
    middle_top5 = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if jra_row_position_group(row) == "middle"]
    back_top5 = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if jra_row_position_group(row) == "back"]
    pace_positive = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if clean_text(row.get("v1_pace_eval")) == "○"]
    warnings = jra_warning_rows(rows)
    warning_numbers = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in warnings]
    top3_numbers = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5[:3]]
    lines = [
        f"【スタート】\n想定ペースは{pace}。Top5候補の脚質と序盤位置を分けて確認します。",
        f"【4角】\nTop5内で前方想定は{horse_refs(rows, front_top5)}。中団は{horse_refs(rows, middle_top5)}、後方は{horse_refs(rows, back_top5)}です。",
        f"【直線】\n中心候補はTop5 1〜3位の{horse_refs(rows, top3_numbers)}。展開○は{horse_refs(rows, pace_positive)}です。",
    ]
    if warnings:
        lines.append(
            "【注意馬】\n"
            f"Top5外では{horse_refs(rows, warning_numbers)}が再現性・展開・調教の条件で注意対象です。"
        )
    return lines


def nar_race_flow_review_lines(rows: list[dict[str, Any]], pace: str) -> list[str]:
    top_rows = sorted(rows, key=nar_top5_row_sort_key)
    top5 = [row for row in top_rows if (to_float(row.get("nar_top5_rank")) or 999) <= 5]
    front_top5 = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if nar_row_position_group(row) == "front"]
    middle_top5 = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if nar_row_position_group(row) == "middle"]
    back_top5 = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if nar_row_position_group(row) == "back"]
    pace_positive = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5 if clean_text(row.get("v1_pace_eval")) == "○"]
    warnings = nar_warning_rows(rows)
    warning_numbers = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in warnings]
    top3_numbers = [clean_text(row.get("number")) or clean_text(pick(row, "馬番", "馬")) for row in top5[:3]]
    lines = [
        f"【スタート】\n想定ペースは{pace}。NAR Top5候補の脚質と序盤位置を分けて確認します。",
        f"【4角】\nTop5内で前方想定は{horse_refs(rows, front_top5)}。中団は{horse_refs(rows, middle_top5)}、後方は{horse_refs(rows, back_top5)}です。",
        f"【直線】\n中心候補はTop5 1〜3位の{horse_refs(rows, top3_numbers)}。展開○は{horse_refs(rows, pace_positive)}です。",
    ]
    if warnings:
        lines.append(
            "【注意馬】\n"
            f"Top5外では{horse_refs(rows, warning_numbers)}が注意対象です。"
        )
    return lines


def jra_row_position_group(row: dict[str, Any]) -> str:
    group = clean_text(row.get("corner4_group"))
    if group in {"front", "middle", "back"}:
        return group
    label = clean_text(pick(row, "corner4_display", "4角位置", "4角予想", "_estimated_position_corner4_label", "estimated_position_label", "想定位置"))
    if any(key in label for key in ("逃げ", "逃", "先頭", "先団", "前方")):
        return "front"
    if "中団" in label:
        return "middle"
    if any(key in label for key in ("後方", "追込", "追")):
        return "back"
    return ""


def nar_row_position_group(row: dict[str, Any]) -> str:
    group = clean_text(row.get("corner4_group"))
    if group in {"front", "middle", "back"}:
        return group
    label = clean_text(pick(row, "corner4_display", "4角位置", "4角予想", "_estimated_position_corner4_label", "estimated_position_label", "想定位置"))
    if any(key in label for key in ("逃げ", "逃", "先頭", "先団", "前方")):
        return "front"
    if "中団" in label:
        return "middle"
    if any(key in label for key in ("後方", "追込", "追")):
        return "back"
    return ""


def extract_named_value(text: str, names: list[str]) -> str:
    body = clean_multiline(text)
    if not body:
        return ""
    for line in body.splitlines():
        compact = clean_text(line)
        for name in names:
            if compact.startswith(f"{name}：") or compact.startswith(f"{name}:"):
                return compact.split("：", 1)[-1].split(":", 1)[-1].strip()
    return ""


def compact_weight_text(row: dict[str, Any]) -> str:
    detail = clean_text(pick(row, "斤量詳細"))
    if detail:
        detail = detail.replace("前走比", "")
        detail = re.sub(r"（\s*([+\-＋－±]?\d+(?:\.\d+)?)kg\s*）", lambda m: f"（{normalize_sign(m.group(1))}）", detail)
        detail = detail.replace("＋", "+").replace("－", "-")
        return detail
    weight = format_number(pick(row, "斤量"))
    return f"{weight}kg" if weight else ""


def normalize_sign(value: str) -> str:
    text = clean_text(value).replace("＋", "+").replace("－", "-")
    if text in {"0", "0.0", "+0", "+0.0", "-0", "-0.0", "±0.0"}:
        return "±0"
    if text.startswith("+"):
        return text
    if text.startswith("-") or text.startswith("±"):
        return text
    return f"+{text}"


def compact_jockey_text(row: dict[str, Any]) -> str:
    detail = clean_text(pick(row, "騎手詳細"))
    jockey = clean_text(pick(row, "騎手", "jockey"))
    if detail:
        if "前走データなし" in detail:
            return jockey or detail.split("【", 1)[0]
        return detail.replace("【乗り替わり】", "【乗替】")
    return jockey


def compact_table_jockey_text(row: dict[str, Any]) -> str:
    detail = compact_jockey_text(row)
    if "【継続】" in detail:
        return detail.replace("【継続】", "（継）")
    if "【乗替】" in detail:
        return detail.replace("【乗替】", "（替）")
    return detail or "—"


def short_running_style(row: dict[str, Any]) -> str:
    style = display_running_style_from_row(row)
    return {"逃げ": "逃", "先行": "先", "差し": "差", "追込": "追"}.get(style, style or "—")


def format_index_value(value: Any) -> str:
    if is_missing_value(value):
        return "—"
    number = to_float(value)
    if number is None:
        return clean_text(value) or "—"
    return f"{number:.1f}".rstrip("0").rstrip(".")


def normalize_horse_number_key(value: Any) -> str:
    number = to_float(value)
    if number is not None and number.is_integer():
        return str(int(number))
    return clean_text(value)


def build_overall_rows_by_horse(table: Any) -> dict[str, dict[str, Any]]:
    if table is None or getattr(table, "empty", False):
        return {}
    rows_by_horse: dict[str, dict[str, Any]] = {}
    for row in table.to_dict("records"):
        horse_key = normalize_horse_number_key(pick(row, "馬番", "馬"))
        if horse_key:
            rows_by_horse[horse_key] = row
    return rows_by_horse


def index_summary_text(label: str, value: Any) -> str:
    formatted = format_index_value(value)
    return f"{label}{formatted}" if formatted != "—" else f"{label}—"


def format_star_value(value: Any) -> str:
    formatted = format_index_value(value)
    return "該当なし" if formatted == "—" else formatted


def star_summary_text(row: dict[str, Any]) -> str:
    value = format_star_value(pick(row, "★最高指数", "star_max_index"))
    return f"★{value}" if value != "該当なし" else "★該当なし"


def state_label_from_row(row: dict[str, Any]) -> str:
    existing = clean_text(pick(row, "状態", "form_state"))
    if existing:
        return existing
    trend = clean_text(pick(row, "近3走傾向", "recent3_trend"))
    if trend in {"連続上昇", "上昇"}:
        return "上昇"
    if trend in {"横ばい", "安定"}:
        return "安定"
    if trend in {"連続下降", "下降", "急落"}:
        return "下降"
    if trend in {"持ち直し", "反発"}:
        return "反発"
    if trend in {"判定保留", "未判定"}:
        return "判定なし"
    volatility = to_float(pick(row, "recent3_volatility"))
    if volatility is not None and volatility >= 18:
        return "波あり"
    return "判定なし"


def recent3_detail_text(row: dict[str, Any]) -> str:
    parts = []
    for label, index_name, condition_names in [
        ("3走前", "3走前", ["3走前条件", "three_back_condition"]),
        ("2走前", "2走前", ["2走前条件", "two_back_condition"]),
        ("前走", "前走", ["前走条件", "last_condition"]),
    ]:
        index = format_index_value(pick(row, index_name))
        condition = clean_text(pick(row, *condition_names))
        parts.append(f"{label}：{condition + ' ' if condition else ''}{index}")
    return "\n↓\n".join(parts)


def central_card_lines(row: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    training = training_display(row, "jra").get("display", "")
    stable = clean_text(pick(row, "stable_comment_summary", "stable_comment_market", "厩舎コメント", "新聞コメント", "stable_comment"))
    if training:
        lines.append(f"調教表示：{training}")
    if stable:
        summary = stable_comment_display(row, "jra")
        if summary:
            lines.append(summary)
    return lines


def short_comment_from_row(row: dict[str, Any]) -> str:
    comment = clean_text(pick(row, "表示コメント", "display_comment", "一言コメント", "コメント"))
    if comment:
        return shorten_text(comment, 42)
    material = clean_text(pick(row, "評価／検討材料", "評価/検討材料", "評価材料"))
    if not material:
        return "—"
    parts = re.split(r"[／/、,\s]+", material)
    parts = [part for part in parts if part]
    return " / ".join(parts[:2]) if parts else shorten_text(material, 42)


def condition_support_rows(result: PredictionResult) -> list[dict[str, Any]]:
    rows = sorted_display_rows(result)
    overall = result.overall_table.to_dict("records") if result.overall_table is not None else []
    return display_index_rows(rows, overall, getattr(result, "race_info", {}) or {}, result.race_mode)


def render_condition_attention(result: PredictionResult) -> None:
    rows = condition_support_rows(result)
    selected = []
    for h in rows:
        if result.race_mode == 'jra':
            rank = to_float(h.get('jra_top5_rank'))
            include = rank is not None and rank > 5 and h.get('jra_condition_attention')
        else:
            include = h.get('nar_condition_attention')
        if include:
            selected.append(h)
    if not selected:
        return
    parts = ['<div class="condition-attention"><b>✓ 条件注目（参考・購入候補への自動追加なし）</b>']
    for h in selected:
        number = horse_key(h)
        name = clean_text(pick(h, 'name', '馬名'))
        ability = pick(h, 'jra_pure_ability_score', 'nar_pure_ability_score', 'market_ability_score', 'ability_value')
        rank = canonical_nar_ability_rank(h) if result.race_mode == 'nar' else pick(h, '_v1_ability_rank', 'market_ability_rank', 'ability_rank')
        parts.append('<div style="font-size:12px;margin:6px 0;">✓ ' + plain_text_to_html(number + ' ' + name)
                     + '<br>' + plain_text_to_html(f"純能力 {format_number(ability) or '—'}（{rank_display(rank)}）")
                     + '<br>' + plain_text_to_html(condition_support_text(h, result.race_mode)) + '</div>')
    parts.append('</div>')
    st.markdown(''.join(parts), unsafe_allow_html=True)


def position_index_audit_records(result: PredictionResult) -> list[dict[str, Any]]:
    rows = sorted_display_rows(result)
    overall = result.overall_table.to_dict("records") if result.overall_table is not None else []
    audit = []
    for h in display_index_rows(rows, overall, getattr(result, "race_info", {}) or {}, result.race_mode):
        item = {"馬番": horse_key(h), "distance_index_rank": h['distance_index_rank'],
                "course_index_rank": h['course_index_rank']}
        if result.race_mode == 'nar':
            item.update(nar_position_reference(h))
        else:
            item['jra_position_bonus'] = h.get('jra_position_bonus')
        item.update({key: value for key, value in h.items() if key.startswith(('jra_condition_', 'nar_condition_'))
                     or key in ('star_index_value', 'star_index_rank', 'away_same_distance_index_value', 'away_same_distance_index_rank')})
        audit.append(item)
    return audit


def prediction_detail_records(result: PredictionResult) -> list[dict[str, Any]]:
    from core.material_reconsideration import ensure_current_material_reference
    ensure_current_material_reference(result)
    rows = sorted_display_rows(result)
    if result.race_mode == "nar":
        rows = apply_nar_warning_display_limit(rows)
    overall = result.overall_table.to_dict("records") if result.overall_table is not None else []
    rescue = []
    marks = {horse_key(h): display_mark_from_row(h, result.race_mode) for h in rows}
    from core.material_reconsideration import saved_materials
    return prediction_table_records(rows, overall, getattr(result, "race_info", {}) or {}, result.race_mode, marks=marks, rescue=rescue, materials=saved_materials(result))


def render_prediction_detail_table(result: PredictionResult) -> None:
    st.subheader("詳細予想表")
    records = prediction_detail_records(result)
    st.markdown(prediction_table_html(records, result.race_mode), unsafe_allow_html=True)


def render_overall_table(result: PredictionResult) -> None:
    st.subheader("出走馬詳細分析表")
    table = result.overall_table
    if table is None or getattr(table, "empty", False):
        st.info("出走馬詳細分析表は未取得です。")
        return

    append_nar_star_display_trace(result, "09 app.py display DataFrame creation", table)

    overall_rows_by_horse = build_overall_rows_by_horse(table)

    rows = sorted_display_rows_with_value_support(result)
    display_table = build_detail_analysis_table(rows, overall_rows_by_horse, result.race_mode)
    append_nar_star_display_trace(result, "11 Streamlit detail table before st.dataframe", display_table)
    st.dataframe(display_table, use_container_width=True, hide_index=True)


def build_detail_analysis_table(
    rows: list[dict[str, Any]],
    overall_rows_by_horse: dict[str, dict[str, Any]] | None = None,
    race_mode: str = "jra",
) -> pd.DataFrame:
    if clean_text(race_mode).lower() == "nar":
        rows = apply_nar_warning_display_limit(rows)
    records: list[dict[str, Any]] = []
    for row in rows:
        no = clean_text(pick(row, "馬番", "馬"))
        name = clean_text(pick(row, "馬名"))
        if overall_rows_by_horse is None:
            index_row = row
        else:
            horse_key = normalize_horse_number_key(pick(row, "馬番", "馬"))
            index_row = overall_rows_by_horse.get(horse_key, {})
        if clean_text(race_mode).lower() == "jra":
            warning_label = ""
            if truthy_display(row.get("jra_warning_candidate")):
                warning_label = "強い注意候補" if clean_text(row.get("jra_warning_strength")) == "strong" else "注意候補"
            record = {
                "JRA Top5順位": rank_display(pick(row, "v1_final_rank", "jra_top5_rank")),
                "JRA Top5スコア": format_number(pick(row, "jra_top5_score")) or "—",
                "JRA最終印": display_mark_from_row(row, race_mode) or "—",
                "純能力": format_number(pick(row, "jra_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value")) or "—",
                "能力首位差": format_number(pick(row, "jra_ability_gap_from_top")) or "—",
                "再現性": clean_text(pick(row, "v1_reproducibility")) or "—",
                "展開": clean_text(pick(row, "v1_pace_eval")) or "—",
                "調教": market_training_text(row, race_mode, with_prefix=False) or clean_text(pick(row, "jra_training_grade")) or "—",
                "状態（参考）": clean_text(pick(row, "v1_state_eval")) or state_label_from_row(row) or "—",
                "注意馬": warning_label or "—",
                "馬": join_nonempty([no, name], sep=" "),
                "オッズ": format_odds(pick(row, "単勝オッズ", "オッズ", "単勝")) or "—",
                "年齢": clean_text(pick(row, "馬年齢", "性齢", "馬齢")) or "—",
                "騎手": compact_table_jockey_text(row),
                "騎手成績": jockey_course_stats_compact_text(row),
                "斤量": compact_weight_text(row).replace("kg", "") or "—",
                "脚質": short_running_style(row),
                "今回の展開": clean_text(pick(row, "v1_pace_reason", "pace_material_label", "pace_mark_market", "展開印")) or "—",
                "今回のコース材料": clean_text(pick(row, "course_material_label")) or "—",
                "netkeiba想定": market_netkeiba_position_text(row) or "—",
                "想定位置": clean_text(pick(row, "corner4_display", "estimated_position_label", "position_path_market", "推定位置", "想定位置")) or "位置不明",
                "距離": format_index_value(pick(index_row, "距離指数")),
                "コース": format_index_value(pick(index_row, "コース指数")),
                "★": format_star_value(pick(index_row, "★最高指数", "star_max_index")),
                "3走前": format_index_value(pick(index_row, "3走前")),
                "2走前": format_index_value(pick(index_row, "2走前")),
                "前走": format_index_value(pick(index_row, "前走")),
                "3走平均": format_index_value(pick(index_row, "平均指数", "3走平均", "近3走平均")),
                "状態理由（参考）": clean_text(pick(row, "v1_state_reason")) or "—",
                "JRA理由": clean_text(pick(row, "v1_final_reason")) or "—",
                "妙味": "妙味あり" if truthy_display(pick(row, "value_signal")) else "—",
                "＋材料": reason_list_text(pick(row, "value_plus_materials")) or "—",
                "－材料": reason_list_text(pick(row, "value_minus_materials")) or "—",
                "コメント": short_comment_from_row(row),
            }
        else:
            warning_label = "✓" if truthy_display(row.get("nar_warning_candidate")) and not nar_top5_mark_from_row(row) else ""
            attention_reason = nar_short_attention_reason(row) if warning_label else ""
            record = {
                "NAR Top5順位": rank_display(pick(row, "nar_top5_rank")),
                "NAR最終印": display_mark_from_row(row, race_mode) or "—",
                "純能力": format_number(pick(row, "nar_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value")) or "—",
                "純能力順位": rank_display(pick(row, "nar_pure_ability_rank")),
                "能力首位差": format_number(pick(row, "nar_ability_gap_from_top")) or "—",
                "相手信頼度": clean_text(pick(row, "partner_trust_level")) or "—",
                "総合注目度": nar_total_attention_rank(row),
                "✓注目馬": warning_label or "—",
                "注目理由": attention_reason or "—",
                "馬": join_nonempty([no, name], sep=" "),
                "単勝オッズ": format_odds(pick(row, "単勝オッズ", "オッズ", "単勝")) or "—",
                "年齢": clean_text(pick(row, "馬年齢", "性齢", "馬齢")) or "—",
                "騎手": compact_table_jockey_text(row),
                "脚質": short_running_style(row),
                "想定位置": clean_text(pick(row, "estimated_position_label", "position_path_market", "推定位置", "想定位置")) or "位置不明",
                "距離": format_index_value(pick(index_row, "距離指数")),
                "コース": format_index_value(pick(index_row, "コース指数")),
                "前走": format_index_value(pick(index_row, "前走")),
                "状態": state_label_from_row(row),
                "コメント": short_comment_from_row(row),
            }
        records.append(record)
    return pd.DataFrame.from_records(records)


def render_betting_consideration(result: PredictionResult) -> None:
    st.subheader("今回の検討馬券")
    rows = sorted_display_rows(result)
    group_blocks = []
    for group, _label in POWER_GROUPS:
        nums = group_numbers(rows, group)
        if nums:
            group_blocks.append(f"<b>{plain_text_to_html(group)}</b><br>{plain_text_to_html('・'.join(nums))}")
    betting = strip_section_title(result.betting_structure, "今回の馬券構成")
    betting = strip_section_title(betting, "今回の検討馬券")
    body = '<div class="ka-dashboard-card">'
    if group_blocks:
        body += "<br><br>".join(group_blocks)
    if clean_multiline(betting):
        body += '<div class="ka-horse-detail">' + plain_text_to_html(clean_multiline(betting)) + "</div>"
    else:
        body += '<div class="ka-muted">既存馬券構成は未取得です。</div>'
    body += "</div>"
    st.markdown(body, unsafe_allow_html=True)


def render_race_difficulty(result: PredictionResult) -> None:
    rows = []
    if result.overall_table is not None and not getattr(result.overall_table, "empty", False):
        rows = result.overall_table.to_dict("records")
    if not rows and result.horse_evaluation is not None and not getattr(result.horse_evaluation, "empty", False):
        rows = result.horse_evaluation.to_dict("records")
    if not rows:
        return
    first = rows[0]
    gap = clean_text(pick(first, "能力差", "ability_gap_level"))
    difficulty = clean_text(pick(first, "レース難易度", "race_difficulty"))
    reason = clean_text(pick(first, "レース難易度理由", "race_difficulty_reason"))
    if not gap and not difficulty:
        return
    st.subheader("レース難易度")
    body = join_nonempty(
        [
            f"能力差：{gap}" if gap else "",
            f"レース難易度：{difficulty}" if difficulty else "",
            reason,
        ],
        sep="\n",
    )
    st.markdown(f'<div class="ka-section">{plain_text_to_html(body)}</div>', unsafe_allow_html=True)


def render_horse_evaluation(result: PredictionResult) -> None:
    st.subheader("馬評価（全頭）")
    table = result.horse_evaluation
    if table is None or getattr(table, "empty", False):
        st.info("馬評価は未取得です。")
        return

    mode = st.radio(
        "馬評価の表示",
        ["カード表示", "一覧表"],
        horizontal=True,
        key="horse_evaluation_mode",
        label_visibility="collapsed",
    )
    if mode == "一覧表":
        columns = existing_columns(table, HORSE_EVALUATION_COLUMNS)
        st.dataframe(table.loc[:, columns or list(table.columns)], use_container_width=True, hide_index=True)
        return

    for row in table.to_dict("records"):
        st.markdown(horse_evaluation_card_html(row, result.race_mode), unsafe_allow_html=True)


def render_audit_details(result: PredictionResult) -> None:
    table = result.overall_table
    if table is None or getattr(table, "empty", False) or not existing_columns(table, AUDIT_EVALUATION_COLUMNS):
        table = result.horse_evaluation
    if table is None or getattr(table, "empty", False):
        return
    audit_table = build_audit_export_table(table)
    if audit_table.empty:
        return
    with st.expander("監査モード：評価値詳細", expanded=False):
        st.dataframe(audit_table, use_container_width=True, hide_index=True)
        course_rows = course_material_audit_rows(result)
        if course_rows:
            st.caption("展開/コース材料監査（netkeiba想定有利馬とは別表示）")
            st.dataframe(pd.DataFrame(course_rows), use_container_width=True, hide_index=True)
        col1, col2, col3 = st.columns(3)
        base_name = make_download_file_name(result).replace(".png", "")
        col1.download_button(
            "監査CSV",
            data=audit_table_to_csv_bytes(audit_table),
            file_name=f"{base_name}_audit.csv",
            mime="text/csv",
            use_container_width=True,
        )
        col2.download_button(
            "監査JSON",
            data=audit_table_to_json_bytes(audit_table),
            file_name=f"{base_name}_audit.json",
            mime="application/json",
            use_container_width=True,
        )
        col3.download_button(
            "監査MD",
            data=audit_table_to_markdown(audit_table).encode("utf-8"),
            file_name=f"{base_name}_audit.md",
            mime="text/markdown",
            use_container_width=True,
        )


def course_material_audit_rows(result: PredictionResult) -> list[dict[str, Any]]:
    rows = sorted_display_rows_with_value_support(result)
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "馬番": pick(row, "馬番", "馬"),
                "馬名": pick(row, "馬名"),
                "展開/コース": pick(row, "course_material_label"),
                "展開/コース詳細": pick(row, "course_material_detail"),
                "netkeiba想定": market_netkeiba_position_text(row),
                "netkeibaペース": pick(row, "netkeiba_pace", "_netkeiba_pace"),
                "netkeiba4角": pick(row, "netkeiba_corner4_position"),
                "netkeiba4角順位": pick(row, "netkeiba_corner4_rank"),
                "netkeiba位置注目": pick(row, "netkeiba_position_watch"),
                "netkeiba元値": pick(row, "netkeiba_favorable_source"),
                "推定位置": pick(row, "estimated_position_label"),
                "騎手コース複勝率": pick(row, "jockey_course_top3_rate", "_jockey_course_place_rate"),
                "騎手コース出走": pick(row, "jockey_course_runs", "_jockey_course_starts"),
                "騎手注目": pick(row, "jockey_watch"),
                "妙味": "妙味あり" if truthy_display(pick(row, "value_signal")) else "",
                "妙味理由": pick(row, "value_reason"),
            }
        )
    return out


def render_attention_horses(result: PredictionResult) -> None:
    st.subheader("注目馬")
    blocks = [clean_multiline(block) for block in result.attention_horses if clean_multiline(block)]
    if not blocks:
        st.markdown('<div class="ka-section ka-muted">未取得です。</div>', unsafe_allow_html=True)
        return
    for block in blocks:
        st.markdown(f'<div class="ka-section">{plain_text_to_html(block)}</div>', unsafe_allow_html=True)


def horse_evaluation_card_html(row: dict[str, Any], race_mode: str) -> str:
    mark = display_mark_from_row(row, race_mode)
    no = pick(row, "馬番", "馬")
    name = pick(row, "馬名")
    horse_age = pick(row, "馬年齢", "性齢", "馬齢") or "データなし"
    jockey = pick(row, "騎手", "jockey") or "―"
    style = display_running_style_from_row(row) or "データなし"
    weight_detail = pick(row, "斤量詳細")
    jockey_detail = pick(row, "騎手詳細") or jockey
    odds = format_odds(pick(row, "単勝オッズ", "オッズ", "単勝"))
    market = pick(row, "市場評価")
    if clean_text(race_mode).lower() == "jra":
        ability_value = format_number(pick(row, "jra_pure_ability_score", "market_ability_score", "ability_value", "saved_ability_value", "能力評価値"))
    else:
        ability_value = format_number(pick(row, "能力評価値", "ability_display_score", "raw_score"))
    ability_band = clean_text(pick(row, "能力帯", "ability_band")) or "-"
    class_shift = pick(row, "クラス変動") or "-"
    material = pick(row, "評価／検討材料", "評価/検討材料", "評価材料") or "-"
    horse_type = pick(row, "馬タイプ") or "-"
    comment = pick(row, "表示コメント", "display_comment", "一言コメント", "コメント")
    support_label = "対戦評価" if race_mode == "nar" else "調教評価"
    support_value = (
        pick(row, "対戦評価", "対戦材料", "対戦")
        if race_mode == "nar"
        else pick(row, "調教評価", "調教/評価/検討材料", "状態材料")
    ) or ("未評価" if race_mode == "nar" else "未取得")
    stable_comment = pick(row, "厩舎コメント", "新聞コメント") if race_mode == "jra" else ""
    audit_labels = join_nonempty(
        [
            "穴候補：該当" if clean_text(pick(row, "穴候補", "hole_candidate")) in ("○", "True", "true", "1") else "",
            "注意馬：該当" if clean_text(pick(row, "注意馬", "watch_horse")) in ("○", "True", "true", "1") else "",
        ],
        sep="　",
    )
    card_class = "ka-horse-card watch" if "✓" in str(mark) else "ka-horse-card"
    title = join_nonempty([mark, no, name], sep=" ")
    lines = [
        f"馬年齢：{horse_age}",
        f"脚質：{style}",
        f"斤量：{weight_detail}" if weight_detail else "",
        f"騎手：{jockey_detail}",
        f"単勝：{odds}" if odds else "単勝：―",
        join_nonempty([f"能力評価値：{ability_value}" if ability_value else "", f"能力帯：{ability_band}" if ability_band else ""], sep="　"),
        f"市場評価：{market}" if market else "",
        audit_labels,
        join_nonempty([f"クラス：{class_shift}", f"{support_label}：{support_value}"], sep="　"),
        f"評価材料：{material}",
        f"馬タイプ：{horse_type}",
    ]
    if stable_comment:
        lines.append(f"厩舎コメント：{shorten_text(stable_comment, 84)}")
    if comment:
        lines.append(f"コメント：{comment}")
    content = "<br>".join(plain_text_to_html(line) for line in lines if clean_text(line))
    return f'<div class="{card_class}"><div class="ka-horse-title">{plain_text_to_html(title)}</div><div class="ka-horse-meta">{content}</div></div>'


def display_mark_from_row(row: dict[str, Any], race_mode: str = "") -> str:
    if clean_text(race_mode).lower() == "jra":
        return jra_display_mark_from_row(row)
    if clean_text(race_mode).lower() == "nar":
        return nar_display_mark_from_row(row)
    if "mark_v4" in row and not is_missing_value(row.get("mark_v4")):
        return clean_text(row.get("mark_v4"))
    if "表示印" in row:
        return clean_text(row.get("表示印"))
    if "display_mark" in row:
        return clean_text(row.get("display_mark"))
    return clean_text(pick(row, "印", "最終印"))


def reason_list_text(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return " / ".join(clean_text(item) for item in value if clean_text(item))
    return clean_text(value)


def display_running_style_from_row(row: dict[str, Any]) -> str:
    text = clean_text(pick(row, "脚質表示", "running_style_display", "脚質", "running_style", "style"))
    if not text:
        return ""
    if "逃" in text:
        return "逃げ"
    if "先" in text:
        return "先行"
    if "差" in text:
        return "差し"
    if "追" in text:
        return "追込"
    return text


def shorten_text(value: Any, max_len: int) -> str:
    text = clean_text(value)
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def extract_raw_section(result: PredictionResult, titles: list[str]) -> str:
    raw = clean_multiline(result.raw_output)
    if not raw:
        return ""
    escaped_titles = "|".join(re.escape(title) for title in titles)
    pattern = re.compile(
        rf"【(?P<title>{escaped_titles})】\s*\n?(?P<body>.*?)(?=\n【[^】]+】|\Z)",
        re.DOTALL,
    )
    match = pattern.search(raw)
    if not match:
        return ""
    return clean_multiline(match.group("body"))


def strip_section_title(text: str, title: str) -> str:
    cleaned = clean_multiline(text)
    for candidate in (f"【{title}】", title):
        if cleaned.startswith(candidate):
            return cleaned[len(candidate) :].strip()
    return cleaned


def ordered_existing_columns(table: Any, preferred: list[str]) -> list[str]:
    columns = list(getattr(table, "columns", []))
    selected = [column for column in preferred if column in columns]
    selected.extend(column for column in columns if column not in selected)
    return selected


def existing_columns(table: Any, preferred: list[str]) -> list[str]:
    columns = set(getattr(table, "columns", []))
    return [column for column in preferred if column in columns]


def pick(row: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name not in row:
            continue
        value = row.get(name)
        if not is_missing_value(value):
            return value
    return ""


def format_odds(value: Any) -> str:
    text = clean_text(value)
    if not text:
        return ""
    number = to_float(text)
    if number is None or number <= 0:
        return ""
    return f"{number:g}倍"


def format_number(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return clean_text(value)
    return f"{number:.1f}".rstrip("0").rstrip(".")


def to_float(value: Any) -> float | None:
    try:
        if is_missing_value(value):
            return None
        text = str(value).replace(",", "").replace("倍", "").strip()
        if not text or text.lower() == "nan":
            return None
        return float(text)
    except (TypeError, ValueError):
        return None


def clean_text(value: Any) -> str:
    if is_missing_value(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def clean_multiline(value: Any) -> str:
    if is_missing_value(value):
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    compact: list[str] = []
    blank = False
    for line in lines:
        if not line:
            if not blank and compact:
                compact.append("")
            blank = True
            continue
        compact.append(line)
        blank = False
    return "\n".join(compact).strip()


def plain_text_to_html(value: Any) -> str:
    if is_missing_value(value):
        return ""
    return html.escape(str(value)).replace("\n", "<br>")


def join_nonempty(parts: list[Any], sep: str = " ") -> str:
    return sep.join(clean_text(part) for part in parts if clean_text(part))


def is_missing_value(value: Any) -> bool:
    if value is None:
        return True
    try:
        missing = pd.isna(value)
        try:
            if bool(missing):
                return True
        except (TypeError, ValueError):
            pass
    except (TypeError, ValueError):
        pass
    return str(value).strip() in {"", "None", "none", "nan", "NaN", "<NA>", "NaT"}


def make_download_file_name(result: PredictionResult) -> str:
    mode = "nar" if result.race_mode == "nar" else "jra"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    race = sanitize_ascii(result.race_name) or "race"
    return f"keiba_ai_mobile_{mode}_{timestamp}_{race}.png"


def sanitize_ascii(value: str) -> str:
    text = re.sub(r"[^A-Za-z0-9_-]+", "_", clean_text(value))
    text = re.sub(r"_+", "_", text).strip("_")
    return text[:36]


if __name__ == "__main__":
    main()
