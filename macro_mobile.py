# ==============================================================================
# AI株式分析データジェネレーター - macro_mobile.py (v2026.11 Rev.2.5)
# 目的：外出先スマホ横向き閲覧向けのマクロ6パネル・14指標専用ビューア（Streamlit Cloud並行デプロイ用）
# 仕様：data_fetcher.py (Rev.9.12) の get_macro_data_and_history() を共有 /
#       6パネル構成・配色・2軸配置・252日動的基準線・基準日統一は chart_maker.py (Rev.6.6) に完全準拠 /
#       [Rev.1.1〜1.5] 選択中1パネル単独描画・左サイド2列マトリクス・PWA独立ウィンドウ最適化 /
#       [Rev.2.0] 6パネル・14指標拡張＆左2列×6段マトリクス化＆「解説」トグルボタン新設 /
#       [Rev.2.1] 最下段フッター(.panel-summary-footer)のStreamlit右下バッジ重なり回避 /
#       [Rev.2.2] text.parse_math=False 適用によるPanel5凡例$文字化け修正 ＆ HTMLエスケープ$対策 /
#       [Rev.2.3] data_fetcher.py Rev.9.12 完全同期（split("|", 9)修正・フッター項目別ブロック化・
#                 VIX9D/VIX小数第4位＆新規/継続同期・60D以外相対凡例「表示N本差」表記） /
#       [Rev.2.4] 役割分離：解説カードから現在値表示を削除し、純粋Tips/Help専用カードへ刷新 /
#       [Rev.2.5] 解説・🔄ボタンのhelpツールチップを廃止し、🔄押下後のデータ再取得完了時のみ
#                 st.toast()を右下バッジ(王冠マーク)真上へ一時表示するよう改修
# ==============================================================================
import base64
from datetime import datetime, timedelta, timezone
import html
import io
import os
import re
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

from data_fetcher import get_macro_data_and_history

st.set_page_config(
    page_title="マクロチャート6段 (Mobile)",
    layout="wide",
    initial_sidebar_state="collapsed",
)

JST = timezone(timedelta(hours=9))
SYS_FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
if not os.path.exists(SYS_FONT_PATH):
    SYS_FONT_PATH = "C:/Windows/Fonts/meiryo.ttc"

HARD_CAPS_DEFAULT = {"^VIX": 30.0, "^VVIX": 130.0, "^SKEW": 162.0, "^MOVE": 135.0}

PANEL_OPTIONS = ["VIX", "SKEW", "MOVE", "米株", "資源", "日経"]
PANEL_ID_MAP = {lbl: idx + 1 for idx, lbl in enumerate(PANEL_OPTIONS)}
PERIOD_OPTIONS = ["20D", "60D", "120D", "1Y"]
TAIL_DAYS_MAP = {"20D": 20, "60D": 60, "120D": 120, "1Y": 250}

# 各パネルの純粋Tips/Help定義（data_fetcher.py Rev.9.12 / stock-swing-analyzer 判定基準と同期）
PANEL_GUIDE_MAP = {
    1: {
        "title": "Panel 1: 株式ボラティリティ・期間構造 (VIX / VIX3M / VIX9D)",
        "prefixes": ("VIX (", "VIX3M ("),
        "extra_prefix": "・VIX期間構造レシオ",
        "role": "米国株の短期恐怖水準と、期近(VIX/VIX9D)対3ヶ月先(VIX3M)の期間構造から機関投資家の急落ヘッジ逼迫度を測る。",
        "thresholds": "VIX絶対水準は20超=高ボラ残存・30超=極高ボラ。VIX/VIX3M比は1.05以上=本格パニック、1.00超=軽度逆転、0.98〜1.00=臨界フラット、0.92未満=正常(コンタンゴ)。超短期VIX9D/VIX > 1.00は直近数日の急変警戒。",
        "watch": "VIX/VIX3Mの1.00超逆転、超短期VIX9D/VIXの「新規逆転発生」、およびVIXの252日80%・90%基準線突破や+2σスパイク。",
        "caution": "逆転中は逆指値のダマシ狩りが多発。必ず前日比×5D差の「方向混在」と「5D高値からの収縮幅」を併読する。単日反落でも5D基調が拡大中なら楽観禁物、逆に5D高値から明確に収縮開始していればパニック一服・底打ち兆候にもなる。",
    },
    2: {
        "title": "Panel 2: 株式オプション内部構造・テールリスク (VVIX / SKEW)",
        "prefixes": ("VVIX (", "SKEW ("),
        "extra_prefix": "",
        "role": "VIX自体の変動率(VVIX)で急騰の前兆を捉え、OTMプット需要(SKEW)で機関投資家のブラックスワン警戒度を見る。",
        "thresholds": "252日80%・90%基準線（上限キャップ VVIX:130 / SKEW:162）および20日Zスコア(+1.5σ警戒 / +2σスパイク)で平時との乖離を判定。",
        "watch": "SKEWの252日基準突破は暴落前のヘッジ積み増し予兆。VVIX急騰(基準線突破・+2σ超)はVIXスパイクの先行警報になりやすい。",
        "caution": "SKEWは平時の強気相場でも高止まり(偽陽性)しやすい。SKEW単独で見送り確定とせず、VIX/VIX3M悪化・VVIX急騰・S&P500/日経のSMA25割れと重なった際の警戒度引き上げフィルターとして使う。",
    },
    3: {
        "title": "Panel 3: 債券ボラティリティ・信用市場 (MOVE / HYG)",
        "prefixes": ("MOVE (", "HYG ("),
        "extra_prefix": "",
        "role": "米国債市場の動揺度(MOVE)とハイイールド社債ETF(HYG)から、金利ショックやクレジット収縮の波及リスクを測る。",
        "thresholds": "MOVEは252日80%・90%基準線(上限キャップ135)で金利ボラ異常を監視。HYGは20日Zスコア(-1σ下落基調 / -2σ急落スパイク)と60日位置で信用環境を評価。",
        "watch": "MOVE急騰(基準線突破)とHYG急落の同時発生は「金利発ショック・信用収縮」の危険信号。株価が高値圏でもHYGが先行下落していれば弱気ダイバージェンス。",
        "caution": "HYGが堅調に推移している間は、株式の下げは一時的な調整にとどまりやすい。MOVE単体の振れだけでなくHYGの崩れ有無をセットで確認する。",
    },
    4: {
        "title": "Panel 4: 米国株親トレンド・半導体相対・長期金利 (S&P500 / SOX / US10Y)",
        "prefixes": ("S&P500 (", "SOX (", "US10Y ("),
        "extra_prefix": "・米国株インデックス相対強弱",
        "role": "米国市場全体(S&P500＆SMA25)の地合い、半導体主導か否か(SOX相対軌道)、バリュエーション圧力(米10年債利回り)を統合確認する。",
        "thresholds": "相対強弱(SOX − S&P500)は[20D基準]で±2.0%超を優位判定し、60D差±5.0%超で中長期基調との乖離を注記。親指数はSMA25との上下位置・乖離率で地合いを測る。",
        "watch": "S&P500のSMA25割れ＋US10Y急騰(悪い金利上昇)はグロース・日本ハイテク株の強い逆風。SOXの急激な劣後は半導体固有の調整または資金ローテーションの合図。",
        "caution": "US10Y上昇でもS&P500・SOXが揃って堅調なら景気拡大を映す「良い金利上昇」の可能性がある。20D相対優位だけでリスクオン/オフを断定せず、60D基調(劣後圏からの戻しか優位圏での一服か)と1D/5D急変を併読する。",
    },
    5: {
        "title": "Panel 5: コモディティ・インフレ/有事リスク (WTI原油 / 金先物)",
        "prefixes": ("WTI原油先物", "金先物 Gold"),
        "extra_prefix": "",
        "role": "エネルギー起点のインフレ再燃・地政学ショック(WTI原油)と、有事逃避・実質金利低下の受け皿(金先物)を監視する。",
        "thresholds": "20日Zスコア(±1σで上昇・下落基調 / ±2σで急騰・急落スパイク)および60日位置(レンジ内の高値・安値圏)で需給の偏りを測る。",
        "watch": "WTI原油の急騰(+2σ超など)はインフレ再燃→米金利上昇→株安の連鎖リスク。原油と金の同時急騰は中東等の地政学リスク警戒。",
        "caution": "原油の緩やかな上昇は景気堅調を反映する場合があり、金上昇も「実質金利低下(株に追い風)」と「有事逃避(株に逆風)」の2面性を持つ。VIX・US10Y・ニュースヘッドラインと併せて文脈を判断する。",
    },
    6: {
        "title": "Panel 6: 日本株親トレンド・市場広がり・為替 (日経平均 / TOPIX相対 / ドル円)",
        "prefixes": ("Nikkei225 (", "TOPIX連動ETF", "USD/JPY ("),
        "extra_prefix": "・日本株インデックス相対強弱",
        "role": "日本株の主軸トレンド(日経平均＆SMA25)、東証全体の広がり(TOPIX相対軌道)、輸出採算・為替需給(ドル円)を一体把握する。",
        "thresholds": "相対強弱(TOPIX − 日経平均)は[20D基準]で±1.0%超を優位判定し、60D差±3.0%超で中長期乖離を注記。TOPIX優位＝内需・バリュー拡散、日経優位＝値がさハイテク偏重。",
        "watch": "日経平均のSMA25割れ＋急激な円高(ドル円急落)は輸出・値がさ株の強い逆風。日経のみ堅調でTOPIXが弱い局面は一部大型株依存の歪みに注意。",
        "caution": "20Dと60Dで優位側が逆向きの場合は一時的なリバウンドか主役交代途上かを見極める。為替介入警戒や日銀利上げ観測が強い局面ではドル円と日本株が素直に連動しない点、休日明けは為替のみ日付先行する点にも注意。",
    },
}

st.session_state.setdefault("sel_panel", "VIX")
st.session_state.setdefault("sel_period", "60D")
st.session_state.setdefault("show_guide", False)
st.session_state.setdefault("notify_refreshed", False)


def _set_panel(p: str):
    st.session_state["sel_panel"] = p


def _set_period(per: str):
    st.session_state["sel_period"] = per
    st.session_state["show_guide"] = False


def _toggle_guide():
    st.session_state["show_guide"] = not st.session_state.get("show_guide", False)


def _refresh_cache():
    st.cache_data.clear()
    st.session_state["notify_refreshed"] = True


def _escape_html_safe(text: str) -> str:
    """HTMLエスケープに加え、Streamlit MarkdownのKaTeX数式誤解釈を防ぐため$を実体参照化する。"""
    return html.escape(str(text)).replace("$", "&#36;")


# PWA横向き全画面向けに「左2列×6段ボタン＋右チャート(100dvh - 22px)」を維持しつつ、下部スクロール領域を項目別カード化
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
    /* st.toast を右下バッジ(王冠マーク等)の真上へ収める位置調整 */
    div[data-testid="stToastContainer"] {
        top: auto !important;
        bottom: 3.4rem !important;
        right: 0.8rem !important;
        left: auto !important;
        z-index: 999999 !important;
    }
    div[data-testid="stToast"] {
        max-width: 260px !important;
        padding: 0.42rem 0.68rem !important;
        font-size: 0.78rem !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.16) !important;
    }
    .block-container {
        padding-top: 0.04rem !important;
        padding-bottom: 0.08rem !important;
        padding-left: 0.22rem !important;
        padding-right: 0.22rem !important;
        max-width: 100% !important;
    }
    div[data-testid="stVerticalBlock"] {
        gap: 0.14rem !important;
    }
    div[data-testid="stButton"] button {
        padding: 0.08rem 0.18rem !important;
        min-height: 1.60rem !important;
        height: 1.95rem !important;
        font-size: 0.76rem !important;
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
    .guide-card {
        background: #ffffff;
        border: 1px solid #d1d5db;
        border-left: 4px solid #1f77b4;
        border-radius: 6px;
        padding: 0.50rem 0.68rem;
        font-size: 0.81rem;
        line-height: 1.46;
        color: #111827;
    }
    .guide-title {
        font-size: 0.90rem;
        font-weight: 700;
        color: #0f172a;
        margin-bottom: 0.36rem;
        border-bottom: 1px solid #e5e7eb;
        padding-bottom: 0.22rem;
    }
    .guide-sec {
        margin-bottom: 0.34rem;
    }
    .guide-sec:last-child {
        margin-bottom: 0;
    }
    .guide-badge {
        display: inline-block;
        font-weight: 700;
        padding: 0.04rem 0.38rem;
        border-radius: 3px;
        margin-right: 0.34rem;
        font-size: 0.74rem;
    }
    .b-role { background: #e0f2fe; color: #075985; }
    .b-th { background: #ede9fe; color: #5b21b6; }
    .b-watch { background: #fee2e2; color: #991b1b; }
    .b-caut { background: #fef3c7; color: #92400e; }

    /* 詳細確認用スクロールフッター（項目別カード構成） */
    .panel-summary-footer {
        box-sizing: border-box;
        width: 80%;
        max-width: calc(100% - 170px);
        background: #f8fafc;
        border: 1px solid #d1d5db;
        border-left: 4px solid #6a3d9a;
        border-radius: 6px;
        padding: 0.48rem 0.62rem;
        font-size: 0.80rem;
        line-height: 1.44;
        color: #111827;
        margin-top: 0.36rem;
        margin-bottom: 1.2rem;
        word-break: break-word;
    }
    .footer-header {
        font-size: 0.82rem;
        font-weight: 700;
        color: #1e293b;
        padding-bottom: 0.28rem;
        margin-bottom: 0.38rem;
        border-bottom: 1px solid #cbd5e1;
    }
    .extra-box {
        background: #eef2ff;
        border: 1px solid #c7d2fe;
        border-left: 3px solid #4f46e5;
        border-radius: 4px;
        padding: 0.34rem 0.48rem;
        margin-bottom: 0.42rem;
    }
    .extra-main {
        font-weight: 700;
        color: #1e1b4b;
        font-size: 0.80rem;
    }
    .extra-sub {
        margin-top: 0.18rem;
        padding-left: 0.45rem;
        color: #334155;
        font-size: 0.76rem;
        line-height: 1.42;
    }
    .metric-block {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 5px;
        padding: 0.34rem 0.48rem;
        margin-bottom: 0.34rem;
    }
    .metric-block:last-child {
        margin-bottom: 0;
    }
    .metric-head {
        display: flex;
        flex-wrap: wrap;
        align-items: baseline;
        gap: 0.45rem;
        margin-bottom: 0.18rem;
    }
    .metric-name {
        font-weight: 700;
        color: #0f172a;
        font-size: 0.81rem;
    }
    .metric-val {
        font-weight: 700;
        color: #1d4ed8;
        font-size: 0.85rem;
    }
    .metric-chips {
        display: flex;
        flex-wrap: wrap;
        gap: 0.24rem;
        margin-bottom: 0.20rem;
    }
    .m-chip {
        display: inline-block;
        background: #f1f5f9;
        border: 1px solid #e2e8f0;
        border-radius: 3px;
        padding: 0.04rem 0.34rem;
        font-size: 0.74rem;
        color: #334155;
        white-space: nowrap;
    }
    .metric-status {
        font-size: 0.77rem;
        color: #1f2937;
        line-height: 1.38;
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
            flex: 0 0 66px !important;
            width: 66px !important;
            min-width: 66px !important;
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
            height: clamp(1.60rem, calc((100dvh - 52px) / 6), 2.70rem) !important;
            min-height: 1.60rem !important;
        }
    }
    @media (orientation: portrait) {
        .portrait-hint { display: block; }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(1) div[data-testid="stVerticalBlock"],
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(2) div[data-testid="stVerticalBlock"] {
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            gap: 0.16rem !important;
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
        .panel-summary-footer {
            width: 100%;
            max-width: 100%;
            margin-bottom: 3.6rem;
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


def _extract_panel_status_items(macro_text: str, panel_id: int) -> tuple:
    """data_fetcher.py Rev.9.12 の出力テキストから選択中パネル該当の指標辞書リストと総括行を抽出する。"""
    spec = PANEL_GUIDE_MAP.get(panel_id, {})
    prefixes = spec.get("prefixes", ())
    extra_prefix = spec.get("extra_prefix", "")
    metric_items, extra_line = [], ""
    if not macro_text:
        return metric_items, extra_line

    for raw in macro_text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if extra_prefix and s.startswith(extra_prefix):
            extra_line = s.lstrip("・").strip()
            continue
        if " | " in s and any(s.startswith(pf) for pf in prefixes):
            # 列9の状態判定文に「 | 」が含まれるため最大9回分割で途中切断を防止
            cols = [c.strip() for c in s.split("|", 9)]
            if len(cols) >= 10:
                metric_items.append({
                    "name": cols[0],
                    "val": cols[1],
                    "range": cols[2],
                    "d1": cols[3],
                    "d5": cols[4],
                    "h5": cols[5],
                    "d20": cols[6],
                    "z": cols[7],
                    "pos60": cols[8],
                    "status": cols[9],
                })
            else:
                metric_items.append({"raw": s})
    return metric_items, extra_line


def _render_extra_box_html(extra_line: str) -> str:
    """VIX期間構造・日米相対強弱などの総括行を主判定と詳細補足へ整形したHTMLを返す。"""
    if not extra_line:
        return ""
    main_part = extra_line
    sub_lines = []

    m_brk = re.search(r"\s+\[(.+)\]$", extra_line)
    if m_brk and ("VIX期間構造レシオ" in extra_line):
        main_part = extra_line[: m_brk.start()].strip()
        bracket_body = extra_line[m_brk.start():].strip()
        for grp in re.findall(r"\[([^\]]+)\]", bracket_body):
            for seg in grp.split(" | "):
                seg_clean = seg.strip()
                if seg_clean:
                    sub_lines.append(seg_clean)
    elif " → " in extra_line:
        left, right = extra_line.split(" → ", 1)
        main_part = left.strip()
        sub_lines.append(f"判定: {right.strip()}")

    sub_html = ""
    if sub_lines:
        rows_html = "".join(f"<div>・{_escape_html_safe(line)}</div>" for line in sub_lines)
        sub_html = f'<div class="extra-sub">{rows_html}</div>'

    return (
        f'<div class="extra-box">'
        f'<div class="extra-main">▶ {_escape_html_safe(main_part)}</div>'
        f"{sub_html}"
        f"</div>"
    )


def _render_metric_blocks_html(metric_items: list) -> str:
    """抽出済み指標辞書リストを1指標1ブロックの見やすいHTMLカード群へ変換する。"""
    if not metric_items:
        return '<div class="metric-block">定量データ未取得</div>'

    blocks = []
    for item in metric_items:
        if "raw" in item:
            blocks.append(f'<div class="metric-block">{_escape_html_safe(item["raw"])}</div>')
            continue
        chips = [
            f"1D: {item['d1']}",
            f"5D: {item['d5']}",
            f"20D: {item['d20']}",
            f"Z: {item['z']}",
            f"60日位置: {item['pos60']}",
        ]
        if item.get("h5") and item["h5"] != "-":
            chips.append(f"5D高: {item['h5']}")
        chips_html = "".join(f'<span class="m-chip">{_escape_html_safe(c)}</span>' for c in chips)
        blocks.append(
            f'<div class="metric-block">'
            f'<div class="metric-head">'
            f'<span class="metric-name">{_escape_html_safe(item["name"])}</span>'
            f'<span class="metric-val">{_escape_html_safe(item["val"])}</span>'
            f"</div>"
            f'<div class="metric-chips">{chips_html}</div>'
            f'<div class="metric-status">判定: {_escape_html_safe(item["status"])}</div>'
            f"</div>"
        )
    return "".join(blocks)


def _build_vix9d_short_tag(macro_df_dict: dict) -> str:
    """Panel 1 タイトル併記用の超短期 VIX9D/VIX 短縮タグを生成する（data_fetcher.py Rev.9.12 同期）。"""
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
    prev_inv = None
    if len(common) >= 2:
        pdt = common[-2]
        pv9, pv30 = float(v9.loc[pdt]), float(v30.loc[pdt])
        if pd.notna(pv9) and pd.notna(pv30) and pv30 > 0:
            prev_inv = (pv9 / pv30) > 1.0
    if r9 > 1.0:
        st9 = "逆転継続" if prev_inv is True else ("逆転発生" if prev_inv is False else "逆転")
    elif r9 >= 0.96:
        st9 = "フラット"
    else:
        st9 = "正常"
    dt_note = f"/{dt.strftime('%m/%d')}基準" if dt != v30.index[-1] else ""
    return f" | VIX9D/VIX:{r9:.4f}({st9}{dt_note})"


def _compute_date_bounds(macro_df_dict: dict, tail_days: int) -> tuple:
    """共通開始日・X軸最大日・株式現物基準日・為替先行注記を算出する（chart_maker.py Rev.6.6準拠）。"""
    common_start_date, common_end_date = None, None
    for ref_key in ["^VIX", "^GSPC", "HYG", "^SOX", "^N225"]:
        ref_df = macro_df_dict.get(ref_key)
        if isinstance(ref_df, pd.DataFrame) and not ref_df.empty and "Close" in ref_df.columns:
            ref_c = ref_df["Close"].dropna()
            if len(ref_c) >= 5:
                common_start_date, common_end_date = ref_c.tail(tail_days).index[0], ref_c.index[-1]
                break

    equity_ref_keys = ["^N225", "1306.T", "^VIX", "^VIX3M", "^VVIX", "^SKEW", "^MOVE", "HYG", "^GSPC", "^SOX", "^TNX"]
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
    """指定パネル（1〜6）をPWA横向き画面向けに単独描画し、PNGバイト列で返す。"""
    if not macro_df_dict:
        return None

    font_prop = _get_font_prop()
    if font_prop:
        try:
            plt.rcParams["font.family"] = font_prop.get_name()
        except Exception:
            pass

    thresholds_meta = macro_df_dict.get("_thresholds", {})
    us_rel_meta = macro_df_dict.get("_us_rel_meta") or {}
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
                for txt in leg.get_texts():
                    if hasattr(txt, "set_parse_math"):
                        txt.set_parse_math(False)
                leg.set_zorder(20)

    # [Rev.2.2] 凡例内の$記号二重出現によるmathtext(LaTeX)誤解釈・日本語文字化けを完全防止
    with plt.rc_context({"text.parse_math": False}):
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
                ax.set_title(f"Panel 1: VIX × VIX3M {date_suffix}{ratio_tag}{v9_tag}", fontsize=9.0, fontweight="bold", pad=3)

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
                gspc_c, _, _, _ = _prep_series("^GSPC")
                sox_c, _, _, _ = _prep_series("^SOX")
                tnx_c, tnx_h, _, _ = _prep_series("^TNX")
                if not gspc_c.empty:
                    ax.plot(gspc_c.index, gspc_c.values, color="#1f77b4", lw=1.9, label=f"S&P500 ({gspc_c.iloc[-1]:.1f})")
                    gspc_df_raw = macro_df_dict.get("^GSPC")
                    gspc_all_c = gspc_df_raw["Close"].dropna() if (isinstance(gspc_df_raw, pd.DataFrame) and "Close" in gspc_df_raw.columns) else pd.Series(dtype=float)
                    if len(gspc_all_c) >= 25:
                        gspc_sma25 = gspc_all_c.rolling(25).mean().reindex(gspc_c.index).dropna()
                        if not gspc_sma25.empty:
                            last_us_sma25 = float(gspc_sma25.iloc[-1])
                            us_dev_pct = ((float(gspc_c.iloc[-1]) - last_us_sma25) / last_us_sma25) * 100.0
                            ax.plot(
                                gspc_sma25.index, gspc_sma25.values, color="#6a3d9a", lw=1.3, ls="--", alpha=0.88,
                                label=f"S&P500 SMA25 ({last_us_sma25:.1f} | 乖離:{us_dev_pct:+.1f}%)",
                            )
                    sox_df_raw = macro_df_dict.get("^SOX")
                    sox_all_c = sox_df_raw["Close"].dropna() if (isinstance(sox_df_raw, pd.DataFrame) and "Close" in sox_df_raw.columns) else pd.Series(dtype=float)
                    if not gspc_all_c.empty and not sox_all_c.empty:
                        common_us_all = gspc_all_c.index.intersection(sox_all_c.index).sort_values()
                        if len(common_us_all) >= 5:
                            u_meta_start, u_meta_sp60 = us_rel_meta.get("start_date"), us_rel_meta.get("sp60")
                            if tail_days == 60 and u_meta_start is not None:
                                common_u_idx = common_us_all[common_us_all >= pd.Timestamp(u_meta_start)]
                                u_lbl_span = "60日差"
                            else:
                                u_days_span = min(tail_days - 1, len(common_us_all) - 1)
                                common_u_idx = common_us_all[-(u_days_span + 1):]
                                u_lbl_span = f"表示{len(common_u_idx)}本差"
                            if len(common_u_idx) >= 2:
                                base_gspc = float(gspc_all_c.loc[common_u_idx[0]])
                                base_sox = float(sox_all_c.loc[common_u_idx[0]])
                                if base_gspc > 0 and base_sox > 0:
                                    sox_norm = sox_all_c.loc[common_u_idx] * (base_gspc / base_sox)
                                    if tail_days == 60 and u_meta_sp60 is not None and pd.notna(u_meta_sp60):
                                        sp_us_disp = float(u_meta_sp60)
                                    else:
                                        sp_us_disp = (
                                            (float(sox_all_c.loc[common_u_idx[-1]]) / base_sox - 1.0)
                                            - (float(gspc_all_c.loc[common_u_idx[-1]]) / base_gspc - 1.0)
                                        ) * 100.0
                                    ax.plot(
                                        sox_norm.index, sox_norm.values, color="#ff7f0e", lw=1.4, ls="-.", alpha=0.90,
                                        label=f"SOX相対軌道 (対S&P500 {u_lbl_span}:{sp_us_disp:+.2f}%)",
                                    )
                    _style_axis(ax, "S&P 500", "#1f77b4", "upper left", top_margin=0.32)
                else:
                    if not sox_c.empty:
                        ax.plot(sox_c.index, sox_c.values, color="#1f77b4", lw=1.9, label=f"SOX 半導体指数 ({sox_c.iloc[-1]:.1f})")
                    _style_axis(ax, "SOX Index", "#1f77b4", "upper left", top_margin=0.22)

                if not tnx_c.empty:
                    ax_r = ax.twinx()
                    ax_r.plot(tnx_c.index, tnx_c.values, color="#e377c2", lw=1.8, label=f"米10年債利回り ({tnx_c.iloc[-1]:.2f}% / {tail_days}D高:{tnx_h.max():.2f}%)")
                    _style_axis(ax_r, "US 10Y (%)", "#c51b8a", "upper right", top_margin=0.32 if not gspc_c.empty else 0.22)
                ax.set_title(f"Panel 4: S&P500＆SOX相対軌道 × 米10年債利回り {date_suffix}", fontsize=9.2, fontweight="bold", pad=3)

            elif panel_id == 5:
                cl_c, cl_h, _, _ = _prep_series("CL=F")
                gc_c, gc_h, _, _ = _prep_series("GC=F")
                if not cl_c.empty:
                    ax.plot(cl_c.index, cl_c.values, color="#8c564b", lw=1.9, label=f"WTI原油先物 (${cl_c.iloc[-1]:.2f} / {tail_days}D高:${cl_h.max():.2f})")
                _style_axis(ax, "WTI Oil ($)", "#8c564b", "upper left", top_margin=0.22)

                if not gc_c.empty:
                    ax_r = ax.twinx()
                    ax_r.plot(gc_c.index, gc_c.values, color="#b8860b", lw=1.8, label=f"金先物 Gold (${gc_c.iloc[-1]:.1f} / {tail_days}D高:${gc_h.max():.1f})")
                    _style_axis(ax_r, "Gold ($)", "#8b6508", "upper right", top_margin=0.22)
                ax.set_title(f"Panel 5: WTI原油 × 金先物 (インフレ・有事逃避) {date_suffix}", fontsize=9.2, fontweight="bold", pad=3)

            elif panel_id == 6:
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
                                lbl_span = f"表示{len(common_t_idx)}本差"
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
                ax.set_title(f"Panel 6: 日経平均＆TOPIX相対軌道 × ドル円 {date_suffix}", fontsize=9.2, fontweight="bold", pad=3)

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


def _render_guide_card_html(panel_id: int) -> str:
    """選択中パネルの純粋Tips/HelpカードHTMLを生成する（現在値は下部詳細フッターへ集約）。"""
    spec = PANEL_GUIDE_MAP[panel_id]
    return (
        f'<div class="guide-card">'
        f'<div class="guide-title">📖 {_escape_html_safe(spec["title"])}</div>'
        f'<div class="guide-sec"><span class="guide-badge b-role">役割・見方</span>{_escape_html_safe(spec["role"])}</div>'
        f'<div class="guide-sec"><span class="guide-badge b-th">数値の目安</span>{_escape_html_safe(spec["thresholds"])}</div>'
        f'<div class="guide-sec"><span class="guide-badge b-watch">警戒サイン</span>{_escape_html_safe(spec["watch"])}</div>'
        f'<div class="guide-sec"><span class="guide-badge b-caut">注意点・ダマシ回避</span>{_escape_html_safe(spec["caution"])}</div>'
        f"</div>"
    )


def _render_footer_html(now_jst_str: str, sel_panel: str, metric_items: list, extra_line: str) -> str:
    """詳細確認時スクロール閲覧向けの項目別ブロックフッターHTMLを生成する。"""
    body_html = _render_extra_box_html(extra_line) + _render_metric_blocks_html(metric_items)
    return (
        f'<div class="panel-summary-footer">'
        f'<div class="footer-header">🌐 {_escape_html_safe(now_jst_str)} [{_escape_html_safe(sel_panel)}] 定量詳細ステータス</div>'
        f"{body_html}"
        f"</div>"
    )


st.markdown(
    '<div class="portrait-hint">📱 横向きにすると左2列×6段操作バー＋チャート全体が1画面に収まります。</div>',
    unsafe_allow_html=True,
)

sel_panel = st.session_state["sel_panel"]
sel_period = st.session_state["sel_period"]
show_guide = st.session_state["show_guide"]
sel_panel_id = PANEL_ID_MAP[sel_panel]

# 左1列目: 6パネル切替 / 左2列目: 4期間切替＋解説切替＋更新 / 右メイン: チャートまたはTips解説カード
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
            type="primary" if (sel_period == per_lbl and not show_guide) else "secondary",
            on_click=_set_period,
            args=(per_lbl,),
            width="stretch",
        )
    st.button(
        "解説",
        key="btn_guide",
        type="primary" if show_guide else "secondary",
        on_click=_toggle_guide,
        width="stretch",
    )
    st.button(
        "🔄",
        key="btn_refresh",
        on_click=_refresh_cache,
        width="stretch",
    )

macro_text, macro_histories = "", {}
metric_items, extra_line = [], ""
with col_chart:
    with st.spinner("マクロデータ取得・描画中..."):
        macro_text, macro_histories = get_macro_data_and_history()
    if st.session_state.pop("notify_refreshed", False):
        has_valid_data = any(
            isinstance(v, pd.DataFrame) and not v.empty
            for k, v in macro_histories.items()
            if not str(k).startswith("_")
        )
        if has_valid_data:
            st.toast(f"最新データへ更新しました ({datetime.now(JST).strftime('%H:%M:%S JST')})", icon="🔄")
        else:
            st.toast("データ更新に失敗しました", icon="⚠️")

    metric_items, extra_line = _extract_panel_status_items(macro_text, sel_panel_id)

    if show_guide:
        st.markdown(_render_guide_card_html(sel_panel_id), unsafe_allow_html=True)
    else:
        png_bytes = _render_single_panel_png(macro_histories, sel_panel_id, TAIL_DAYS_MAP[sel_period])
        if png_bytes:
            b64_img = base64.b64encode(png_bytes).decode("ascii")
            st.markdown(
                f'<div class="chart-stage"><img src="data:image/png;base64,{b64_img}" alt="{sel_panel}" /></div>',
                unsafe_allow_html=True,
            )
        else:
            st.warning(f"{sel_panel} のチャート描画データが不足しています。")

# チャート直下フッター（詳細確認時スクロール閲覧用：項目別ブロック構成・右下バッジ回避維持）
now_jst_str = datetime.now(JST).strftime("%Y/%m/%d %H:%M JST")
st.markdown(
    _render_footer_html(now_jst_str, sel_panel, metric_items, extra_line),
    unsafe_allow_html=True,
)