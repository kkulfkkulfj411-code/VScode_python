# ==============================================================================
# AI株式分析データジェネレーター - macro_mobile.py (v2026.11 Rev.1.5)
# 目的：外出先スマホ横向き閲覧向けのマクロ5パネル専用ビューア（Streamlit Cloud並行デプロイ用）
# 仕様：data_fetcher.py (Rev.9.10) の get_macro_data_and_history() を共有（既存3ファイル非変更） /
#       5パネル構成・配色・2軸配置・252日動的基準線・基準日統一は chart_maker.py (Rev.6.4) に完全準拠 /
#       [Rev.1.1] 選択中1パネルのみのオンデマンド描画・VIXフルテキストのチャート直下退避 /
#       [Rev.1.2] 左サイド2列×5段マトリクス操作バー（1列目:パネル5種 / 2列目:期間4種+更新）へ移行 /
#       [Rev.1.3] X軸ラベル水平化(rotation=0)・上下余白圧縮 /
#       [Rev.1.4] PWA独立ウィンドウ(URLバーなし)専用最適化・左5段ボタン高さclamp自動伸縮 /
#       [Rev.1.5] PWA横画面でのX軸日付1/3切れ解消微調整：max-height(100dvh-22px)・
#                 figsize(8.8,3.95)・上端/X軸パディング再圧縮・左ボタン高さ連動調整
# ==============================================================================
import base64
from datetime import datetime, timedelta, timezone
import io
import os
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

from data_fetcher import get_macro_data_and_history

st.set_page_config(
    page_title="マクロチャート (Mobile)",
    layout="wide",
    initial_sidebar_state="collapsed",
)

JST = timezone(timedelta(hours=9))
SYS_FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
if not os.path.exists(SYS_FONT_PATH):
    SYS_FONT_PATH = "C:/Windows/Fonts/meiryo.ttc"

HARD_CAPS_DEFAULT = {"^VIX": 30.0, "^VVIX": 130.0, "^SKEW": 162.0, "^MOVE": 135.0}

PANEL_OPTIONS = ["VIX", "SKEW", "MOVE", "SOX", "日経"]
PANEL_ID_MAP = {lbl: idx + 1 for idx, lbl in enumerate(PANEL_OPTIONS)}
PERIOD_OPTIONS = ["20D", "60D", "120D", "1Y"]
TAIL_DAYS_MAP = {"20D": 20, "60D": 60, "120D": 120, "1Y": 250}

st.session_state.setdefault("sel_panel", "VIX")
st.session_state.setdefault("sel_period", "60D")


def _set_panel(p: str):
    st.session_state["sel_panel"] = p


def _set_period(per: str):
    st.session_state["sel_period"] = per


def _refresh_cache():
    st.cache_data.clear()


# PWA横向き全画面向けに「左2列×5段ボタン（自動伸縮）＋右チャート(100dvh - 22px)」へ固定するCSS
st.markdown(
    """
    <style>
    header[data-testid="stHeader"],
    div[data-testid="stToolbar"],
    div[data-testid="stDecoration"],
    div[data-testid="stStatusWidget"],
    #MainMenu,
    footer {
        display: none !important;
        height: 0 !important;
    }
    div[data-testid="stElementContainer"]:has(style) {
        display: none !important;
    }
    .block-container {
        padding-top: 0.04rem !important;
        padding-bottom: 0.08rem !important;
        padding-left: 0.22rem !important;
        padding-right: 0.22rem !important;
        max-width: 100% !important;
    }
    div[data-testid="stVerticalBlock"] {
        gap: 0.16rem !important;
    }
    div[data-testid="stButton"] button {
        padding: 0.10rem 0.20rem !important;
        min-height: 1.90rem !important;
        height: 2.10rem !important;
        font-size: 0.80rem !important;
        font-weight: 700 !important;
        line-height: 1.05 !important;
        white-space: nowrap !important;
        border-radius: 6px !important;
    }
    .chart-stage {
        width: 100%;
        display: flex;
        justify-content: center;
        align-items: flex-start;
        background: #ffffff;
    }
    .chart-stage img {
        max-width: 100%;
        max-height: calc(100dvh - 22px);
        width: auto;
        height: auto;
        object-fit: contain;
        display: block;
    }
    .vix-summary-footer {
        background: #f4f6f9;
        border-left: 3px solid #6a3d9a;
        border-radius: 3px;
        padding: 0.24rem 0.45rem;
        font-size: 0.76rem;
        line-height: 1.32;
        color: #1f2937;
        margin-top: 0.22rem;
        word-break: break-word;
    }
    .portrait-hint {
        display: none;
        background: #fff8e1;
        border: 1px solid #f5c26b;
        border-radius: 3px;
        padding: 0.16rem 0.4rem;
        font-size: 0.72rem;
        color: #7c4a03;
    }
    @media (orientation: landscape) {
        div[data-testid="stElementContainer"]:has(.portrait-hint) {
            display: none !important;
        }
        div[data-testid="stHorizontalBlock"] {
            flex-wrap: nowrap !important;
            align-items: flex-start !important;
            gap: 0.24rem !important;
        }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(1) {
            flex: 0 0 68px !important;
            width: 68px !important;
            min-width: 68px !important;
        }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(2) {
            flex: 0 0 58px !important;
            width: 58px !important;
            min-width: 58px !important;
        }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(3) {
            flex: 1 1 auto !important;
            min-width: 0 !important;
        }
        div[data-testid="stButton"] button {
            height: clamp(1.90rem, calc((100dvh - 48px) / 5), 3.2rem) !important;
            min-height: 1.90rem !important;
        }
    }
    @media (orientation: portrait) {
        .portrait-hint { display: block; }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(1) div[data-testid="stVerticalBlock"],
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(2) div[data-testid="stVerticalBlock"] {
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            gap: 0.2rem !important;
        }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(1) div[data-testid="stElementContainer"],
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(2) div[data-testid="stElementContainer"] {
            flex: 1 1 0 !important;
            width: auto !important;
            min-width: 0 !important;
        }
        .chart-stage img {
            max-height: none;
            width: 100%;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _get_font_prop():
    try:
        if os.path.exists(SYS_FONT_PATH):
            return fm.FontProperties(fname=SYS_FONT_PATH)
    except Exception:
        pass
    return None


def _extract_vix_summary_line(macro_text: str) -> str:
    """data_fetcher.py Rev.9.10 の出力テキストからVIX期間構造＋超短期VIX9D/VIX行を抽出する。"""
    if not macro_text:
        return "VIX期間構造データ未取得"
    for line in macro_text.splitlines():
        s = line.strip()
        if s.startswith("・VIX期間構造レシオ"):
            return s.lstrip("・").strip()
    return "VIX期間構造データ未取得"


def _build_vix9d_short_tag(macro_df_dict: dict) -> str:
    """Panel 1 タイトル併記用の超短期 VIX9D/VIX 短縮タグを生成する。"""
    vix_df = macro_df_dict.get("^VIX")
    vix9d_df = macro_df_dict.get("_vix9d")
    if (
        not isinstance(vix_df, pd.DataFrame) or vix_df.empty or "Close" not in vix_df.columns
        or not isinstance(vix9d_df, pd.DataFrame) or vix9d_df.empty or "Close" not in vix9d_df.columns
    ):
        return ""
    v30 = vix_df["Close"].dropna()
    v9 = vix9d_df["Close"].dropna()
    common = v9.index.intersection(v30.index).sort_values()
    if common.empty:
        return ""
    dt = common[-1]
    val9, val30 = float(v9.loc[dt]), float(v30.loc[dt])
    if pd.isna(val9) or pd.isna(val30) or val30 <= 0:
        return ""
    r9 = val9 / val30
    st9 = "逆転" if r9 > 1.0 else ("フラット" if r9 >= 0.96 else "正常")
    return f" | VIX9D/VIX:{r9:.3f}({st9})"


def _compute_date_bounds(macro_df_dict: dict, tail_days: int) -> tuple:
    """共通開始日・X軸最大日・株式現物基準日・為替先行注記を算出する（chart_maker.py Rev.6.4準拠）。"""
    common_start_date, common_end_date = None, None
    for ref_key in ["^VIX", "HYG", "^SOX", "^N225"]:
        ref_df = macro_df_dict.get(ref_key)
        if isinstance(ref_df, pd.DataFrame) and not ref_df.empty and "Close" in ref_df.columns:
            ref_c = ref_df["Close"].dropna()
            if len(ref_c) >= 5:
                common_start_date, common_end_date = ref_c.tail(tail_days).index[0], ref_c.index[-1]
                break

    equity_ref_keys = ["^N225", "1306.T", "^VIX", "^VIX3M", "^VVIX", "^SKEW", "^MOVE", "HYG", "^SOX", "^TNX"]
    equity_last_dates = [
        macro_df_dict[k]["Close"].dropna().index[-1]
        for k in equity_ref_keys
        if isinstance(macro_df_dict.get(k), pd.DataFrame)
        and not macro_df_dict[k].empty
        and "Close" in macro_df_dict[k].columns
        and not macro_df_dict[k]["Close"].dropna().empty
    ]
    all_last_dates = [
        v["Close"].dropna().index[-1]
        for k, v in macro_df_dict.items()
        if not str(k).startswith("_")
        and isinstance(v, pd.DataFrame)
        and not v.empty
        and "Close" in v.columns
        and not v["Close"].dropna().empty
    ]
    plot_end_date = max(all_last_dates) if all_last_dates else common_end_date
    base_end_date = max(equity_last_dates) if equity_last_dates else plot_end_date

    fx_note = ""
    fx_df = macro_df_dict.get("USDJPY=X")
    if (
        isinstance(fx_df, pd.DataFrame) and not fx_df.empty
        and "Close" in fx_df.columns and not fx_df["Close"].dropna().empty
        and base_end_date is not None
    ):
        fx_last = fx_df["Close"].dropna().index[-1]
        if fx_last > base_end_date and hasattr(fx_last, "strftime"):
            fx_note = f" / 為替:{fx_last.strftime('%m/%d')}"

    return common_start_date, plot_end_date, base_end_date, fx_note


def _render_single_panel_png(macro_df_dict: dict, panel_id: int, tail_days: int) -> bytes | None:
    """指定パネル（1〜5）をPWA横向き画面向けに単独描画し、PNGバイト列で返す。"""
    if not macro_df_dict:
        return None

    font_prop = _get_font_prop()
    if font_prop:
        try:
            plt.rcParams["font.family"] = font_prop.get_name()
        except Exception:
            pass

    thresholds_meta = macro_df_dict.get("_thresholds", {})
    jp_rel_meta = macro_df_dict.get("_jp_rel_meta") or {}
    common_start_date, plot_end_date, base_end_date, fx_note = _compute_date_bounds(macro_df_dict, tail_days)

    def _prep_series(key):
        df = macro_df_dict.get(key)
        if not isinstance(df, pd.DataFrame) or df.empty or "Close" not in df.columns or df["Close"].dropna().empty:
            return pd.Series(dtype=float), pd.Series(dtype=float), None, None
        c_all = df["Close"].dropna()
        s_close = c_all.loc[c_all.index >= common_start_date] if common_start_date is not None else c_all.tail(tail_days)
        if s_close.empty:
            s_close = c_all.tail(tail_days)
        s_high = np.maximum(df["High"].reindex(s_close.index).replace(0, np.nan).fillna(s_close), s_close) if "High" in df.columns else s_close
        th_info = thresholds_meta.get(key, {})
        warn_th, alert_th = th_info.get("warn"), th_info.get("alert")
        if warn_th is None and len(c_all) >= 20:
            win252 = c_all.tail(252)
            cap = HARD_CAPS_DEFAULT.get(key, float("inf"))
            warn_th = min(float(win252.quantile(0.80)), cap * 0.92)
            alert_th = min(max(float(win252.quantile(0.90)), warn_th + 0.1), cap)
        return s_close, s_high, warn_th, alert_th

    def _fmt_th_label(warn_v, alert_v):
        if warn_v and alert_v:
            return f" | 基準:{warn_v:.1f}/{alert_v:.1f}"
        return f" | 80%:{warn_v:.1f}" if warn_v else ""

    def _draw_th_bands(ax, warn_v, alert_v, c_w, c_a, ls_w="--", ls_a="--", lw_w=0.95, lw_a=1.05, al_w=0.75, al_a=0.82, span_c=None, span_al=0.06):
        if warn_v is not None:
            ax.axhline(warn_v, color=c_w, ls=ls_w, lw=lw_w, alpha=al_w)
        if alert_v is not None:
            ax.axhline(alert_v, color=c_a, ls=ls_a, lw=lw_a, alpha=al_a)
        if warn_v is not None and alert_v is not None and alert_v > warn_v:
            ax.axhspan(warn_v, alert_v, color=span_c or c_w, alpha=span_al)

    def _style_axis(ax, ylabel_txt, color_code, loc_str, is_bold=True, top_margin=0.24):
        y0, y1 = ax.get_ylim()
        if y1 > y0:
            ax.set_ylim(y0, y1 + (y1 - y0) * top_margin)
        ax.set_ylabel(ylabel_txt, color=color_code, fontsize=9.0 if is_bold else 8.5, fontweight="bold" if is_bold else "normal", labelpad=3)
        if color_code != "black":
            ax.tick_params(axis="y", labelcolor=color_code, labelsize=8.5 if is_bold else 8.2)
        else:
            ax.tick_params(axis="y", labelsize=8.5)
        handles, _ = ax.get_legend_handles_labels()
        if handles:
            leg = ax.legend(loc=loc_str, fontsize=7.9, framealpha=0.88, labelspacing=0.22, borderpad=0.26, handlelength=1.6)
            if leg:
                leg.set_zorder(20)

    fig, ax = plt.subplots(figsize=(8.8, 3.95))
    try:
        end_dt_str = base_end_date.strftime("%Y-%m-%d") if base_end_date is not None and hasattr(base_end_date, "strftime") else "N/A"
        date_suffix = f"[{tail_days}D / 基準:{end_dt_str}{fx_note}]"

        if panel_id == 1:
            vix_c, vix_h, vix_warn, vix_alert = _prep_series("^VIX")
            vix3m_c, _, _, _ = _prep_series("^VIX3M")
            if not vix_c.empty:
                ax.plot(vix_c.index, vix_c.values, color="#d62728", lw=1.9, label=f"VIX (終値:{vix_c.iloc[-1]:.2f}{_fmt_th_label(vix_warn, vix_alert)})")
                ax.plot(vix_h.index, vix_h.values, color="#d62728", lw=0.9, ls=":", alpha=0.6, label=f"VIX ({tail_days}D高:{vix_h.max():.2f})")
                _draw_th_bands(ax, vix_warn, vix_alert, "#ff7f0e", "#d62728", span_c="#d62728", span_al=0.05)
            if not vix3m_c.empty:
                ax.plot(vix3m_c.index, vix3m_c.values, color="#1f77b4", lw=1.45, ls="--", label=f"VIX3M ({vix3m_c.iloc[-1]:.2f})")
            _style_axis(ax, "VIX / VIX3M", "black", "upper left", top_margin=0.30)

            ratio_tag = ""
            if not vix_c.empty and not vix3m_c.empty:
                common_idx = vix_c.index.intersection(vix3m_c.index).sort_values()
                if len(common_idx) > 0:
                    denom = vix3m_c.loc[common_idx].where(vix3m_c.loc[common_idx] > 0)
                    ratio_s = (vix_c.loc[common_idx] / denom).replace([np.inf, -np.inf], np.nan).dropna()
                    if not ratio_s.empty:
                        ax_r = ax.twinx()
                        ax_r.plot(ratio_s.index, ratio_s.values, color="purple", lw=1.3, alpha=0.8, label=f"VIX/VIX3M比 ({ratio_s.iloc[-1]:.4f})")
                        ax_r.axhline(1.0, color="purple", ls=":", lw=1.0, alpha=0.85)
                        _style_axis(ax_r, "Term Ratio", "purple", "upper right", is_bold=False, top_margin=0.30)
                        ratio_tag = f" | 比:{ratio_s.iloc[-1]:.4f}"
            v9_tag = _build_vix9d_short_tag(macro_df_dict)
            ax.set_title(f"Panel 1: VIX × VIX3M {date_suffix}{ratio_tag}{v9_tag}", fontsize=9.2, fontweight="bold", pad=3)

        elif panel_id == 2:
            vvix_c, vvix_h, vvix_warn, vvix_alert = _prep_series("^VVIX")
            skew_c, _, skew_warn, skew_alert = _prep_series("^SKEW")
            if not vvix_c.empty:
                ax.plot(
                    vvix_c.index, vvix_c.values, color="#ff7f0e", lw=1.9,
                    label=f"VVIX (終値:{vvix_c.iloc[-1]:.1f} / {tail_days}D高:{vvix_h.max():.1f}{_fmt_th_label(vvix_warn, vvix_alert)})",
                )
                ax.plot(vvix_h.index, vvix_h.values, color="#ff7f0e", lw=0.8, ls=":", alpha=0.55)
                _draw_th_bands(ax, vvix_warn, vvix_alert, "#ff7f0e", "#d62728", ls_w=(0, (6, 3)), ls_a=(0, (1.5, 1.5)), lw_w=1.0, lw_a=1.15, al_w=0.8, al_a=0.85)
            _style_axis(ax, "VVIX", "#d95f02", "upper left", top_margin=0.22)

            if not skew_c.empty:
                ax_r = ax.twinx()
                ax_r.plot(
                    skew_c.index, skew_c.values, color="#1f77b4", lw=1.8,
                    label=f"SKEW (終値:{skew_c.iloc[-1]:.1f}{_fmt_th_label(skew_warn, skew_alert)})",
                )
                _draw_th_bands(ax_r, skew_warn, skew_alert, "#1f77b4", "#08306b", ls_w=(0, (4, 2, 1, 2)), ls_a=(3, (3, 3)), lw_w=1.0, lw_a=1.15, al_w=0.8, al_a=0.85)
                _style_axis(ax_r, "CBOE SKEW", "#08519c", "upper right", top_margin=0.22)
            ax.set_title(f"Panel 2: VVIX × SKEW (株式オプション内部構造) {date_suffix}", fontsize=9.2, fontweight="bold", pad=3)

        elif panel_id == 3:
            move_c, move_h, move_warn, move_alert = _prep_series("^MOVE")
            hyg_c, _, _, _ = _prep_series("HYG")
            if not move_c.empty:
                ax.plot(
                    move_c.index, move_c.values, color="#2ca02c", lw=1.8,
                    label=f"MOVE 米国債Vol (終値:{move_c.iloc[-1]:.1f} / {tail_days}D高:{move_h.max():.1f}{_fmt_th_label(move_warn, move_alert)})",
                )
                ax.plot(move_h.index, move_h.values, color="#2ca02c", lw=0.8, ls=":", alpha=0.55)
                _draw_th_bands(ax, move_warn, move_alert, "#2ca02c", "#1b611b", ls_w="--", ls_a=":", lw_w=0.95, lw_a=1.1, al_w=0.72, al_a=0.85)
            _style_axis(ax, "MOVE Index", "#2ca02c", "upper left", top_margin=0.22)

            if not hyg_c.empty:
                ax_r = ax.twinx()
                ax_r.plot(hyg_c.index, hyg_c.values, color="#17becf", lw=1.8, label=f"HYG ハイイールド債ETF ({hyg_c.iloc[-1]:.2f}$)")
                _style_axis(ax_r, "HYG (Credit)", "#0f7f8a", "upper right", top_margin=0.22)
            ax.set_title(f"Panel 3: MOVE × HYG (債券・クレジット市場) {date_suffix}", fontsize=9.2, fontweight="bold", pad=3)

        elif panel_id == 4:
            sox_c, _, _, _ = _prep_series("^SOX")
            tnx_c, tnx_h, _, _ = _prep_series("^TNX")
            if not sox_c.empty:
                ax.plot(sox_c.index, sox_c.values, color="#1f77b4", lw=1.9, label=f"SOX 半導体指数 ({sox_c.iloc[-1]:.1f})")
            _style_axis(ax, "SOX Index", "#1f77b4", "upper left", top_margin=0.20)

            if not tnx_c.empty:
                ax_r = ax.twinx()
                ax_r.plot(tnx_c.index, tnx_c.values, color="#e377c2", lw=1.8, label=f"米10年債利回り ({tnx_c.iloc[-1]:.2f}% / {tail_days}D高:{tnx_h.max():.2f}%)")
                _style_axis(ax_r, "US 10Y (%)", "#c51b8a", "upper right", top_margin=0.20)
            ax.set_title(f"Panel 4: SOX × 米10年債利回り {date_suffix}", fontsize=9.2, fontweight="bold", pad=3)

        elif panel_id == 5:
            n225_c, _, _, _ = _prep_series("^N225")
            usdjpy_c, usdjpy_h, _, _ = _prep_series("USDJPY=X")
            if not n225_c.empty:
                ax.plot(n225_c.index, n225_c.values, color="#222222", lw=1.9, label=f"日経平均 ({int(round(n225_c.iloc[-1]))}円)")
                n225_df_raw = macro_df_dict.get("^N225")
                n225_all_c = n225_df_raw["Close"].dropna() if (isinstance(n225_df_raw, pd.DataFrame) and "Close" in n225_df_raw.columns) else pd.Series(dtype=float)
                if len(n225_all_c) >= 25:
                    n225_sma25 = n225_all_c.rolling(25).mean().reindex(n225_c.index).dropna()
                    if not n225_sma25.empty:
                        last_sma25 = float(n225_sma25.iloc[-1])
                        dev_pct = ((float(n225_c.iloc[-1]) - last_sma25) / last_sma25) * 100.0
                        ax.plot(
                            n225_sma25.index, n225_sma25.values, color="#6a3d9a", lw=1.3, ls="--", alpha=0.88,
                            label=f"日経SMA25 ({int(round(last_sma25))}円 | 乖離:{dev_pct:+.1f}%)",
                        )

                topix_df_raw = macro_df_dict.get("1306.T")
                if not isinstance(topix_df_raw, pd.DataFrame) or topix_df_raw.empty or "Close" not in topix_df_raw.columns:
                    topix_df_raw = macro_df_dict.get("^TOPX")
                topix_all_c = topix_df_raw["Close"].dropna() if (isinstance(topix_df_raw, pd.DataFrame) and "Close" in topix_df_raw.columns) else pd.Series(dtype=float)
                if not n225_all_c.empty and not topix_all_c.empty:
                    common_jp_all = n225_all_c.index.intersection(topix_all_c.index).sort_values()
                    if len(common_jp_all) >= 5:
                        meta_start, meta_sp60 = jp_rel_meta.get("start_date"), jp_rel_meta.get("sp60")
                        if tail_days == 60 and meta_start is not None:
                            common_t_idx = common_jp_all[common_jp_all >= pd.Timestamp(meta_start)]
                            lbl_span = "60日差"
                        else:
                            days_span = min(tail_days - 1, len(common_jp_all) - 1)
                            common_t_idx = common_jp_all[-(days_span + 1):]
                            lbl_span = f"{len(common_t_idx)}D差"
                        if len(common_t_idx) >= 2:
                            base_n225 = float(n225_all_c.loc[common_t_idx[0]])
                            base_topix = float(topix_all_c.loc[common_t_idx[0]])
                            if base_n225 > 0 and base_topix > 0:
                                topix_norm = topix_all_c.loc[common_t_idx] * (base_n225 / base_topix)
                                if tail_days == 60 and meta_sp60 is not None and pd.notna(meta_sp60):
                                    sp_disp = float(meta_sp60)
                                else:
                                    sp_disp = (
                                        (float(topix_all_c.loc[common_t_idx[-1]]) / base_topix - 1.0)
                                        - (float(n225_all_c.loc[common_t_idx[-1]]) / base_n225 - 1.0)
                                    ) * 100.0
                                ax.plot(
                                    topix_norm.index, topix_norm.values, color="#0072b2", lw=1.4, ls="-.", alpha=0.88,
                                    label=f"TOPIX相対軌道 (対日経{lbl_span}:{sp_disp:+.2f}%)",
                                )
            _style_axis(ax, "Nikkei 225", "#222222", "upper left", top_margin=0.32)

            if not usdjpy_c.empty:
                ax_r = ax.twinx()
                ax_r.plot(
                    usdjpy_c.index, usdjpy_c.values, color="#2ca02c", lw=1.8,
                    label=f"ドル円 ({usdjpy_c.iloc[-1]:.2f}円 / {tail_days}D高:{usdjpy_h.max():.2f}円)",
                )
                _style_axis(ax_r, "USD/JPY", "#2ca02c", "upper right", top_margin=0.32)
            ax.set_title(f"Panel 5: 日経平均＆TOPIX相対軌道 × ドル円 {date_suffix}", fontsize=9.2, fontweight="bold", pad=3)

        if common_start_date is not None and plot_end_date is not None:
            pad_days = 1 if tail_days <= 60 else (2 if tail_days <= 120 else 4)
            ax.set_xlim(common_start_date - pd.Timedelta(days=pad_days), plot_end_date + pd.Timedelta(days=pad_days))

        ax.grid(True, which="major", axis="both", linestyle="--", linewidth=0.6, color="gray", alpha=0.45)
        for side in ["top", "bottom", "left", "right"]:
            ax.spines[side].set_visible(True)
            ax.spines[side].set_color("black")
            ax.spines[side].set_linewidth(0.9)

        if tail_days <= 20:
            ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
        elif tail_days <= 60:
            ax.xaxis.set_major_locator(mdates.DayLocator(interval=6))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
        elif tail_days <= 120:
            ax.xaxis.set_major_locator(mdates.DayLocator(interval=12))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
        else:
            ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%y/%m"))

        ax.tick_params(axis="x", pad=1.5)
        plt.setp(ax.get_xticklabels(), rotation=0, fontsize=8.0)
        fig.tight_layout(pad=0.18)

        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=170, bbox_inches="tight", pad_inches=0.02)
        return buf.getvalue()
    except Exception:
        return None
    finally:
        plt.close(fig)


st.markdown(
    '<div class="portrait-hint">📱 横向きにすると左操作バー＋チャート全体が1画面に収まります。</div>',
    unsafe_allow_html=True,
)

sel_panel = st.session_state["sel_panel"]
sel_period = st.session_state["sel_period"]

# 左1列目: 5パネル切替 / 左2列目: 4期間切替＋更新 / 右メイン: 選択中パネル全高表示
col_p, col_t, col_chart = st.columns([0.9, 0.8, 8.3], gap="small")

with col_p:
    for p_lbl in PANEL_OPTIONS:
        st.button(
            p_lbl,
            key=f"btn_p_{p_lbl}",
            type="primary" if sel_panel == p_lbl else "secondary",
            on_click=_set_panel,
            args=(p_lbl,),
            width="stretch",
        )

with col_t:
    for per_lbl in PERIOD_OPTIONS:
        st.button(
            per_lbl,
            key=f"btn_t_{per_lbl}",
            type="primary" if sel_period == per_lbl else "secondary",
            on_click=_set_period,
            args=(per_lbl,),
            width="stretch",
        )
    st.button(
        "🔄",
        key="btn_refresh",
        help="キャッシュ更新",
        on_click=_refresh_cache,
        width="stretch",
    )

macro_text, macro_histories = "", {}
with col_chart:
    with st.spinner("マクロデータ取得・描画中..."):
        macro_text, macro_histories = get_macro_data_and_history()
    png_bytes = _render_single_panel_png(macro_histories, PANEL_ID_MAP[sel_panel], TAIL_DAYS_MAP[sel_period])
    if png_bytes:
        b64_img = base64.b64encode(png_bytes).decode("ascii")
        st.markdown(
            f'<div class="chart-stage"><img src="data:image/png;base64,{b64_img}" alt="{sel_panel}" /></div>',
            unsafe_allow_html=True,
        )
    else:
        st.warning(f"{sel_panel} のチャート描画データが不足しています。")

# VIX期間構造フルテキストはチャート直下へ退避（必要な時のみ下スクロールで確認）
vix_summary_line = _extract_vix_summary_line(macro_text)
now_jst_str = datetime.now(JST).strftime("%Y/%m/%d %H:%M JST")
st.markdown(
    f'<div class="vix-summary-footer"><b>🌐 {now_jst_str}</b> ｜ {vix_summary_line}</div>',
    unsafe_allow_html=True,
)