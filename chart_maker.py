# ==============================================================================
# AI株式分析データジェネレーター - chart_maker.py (完全版 v2026.11 Rev.6.6 高密度スリム版)
# 実装済仕様：ピボット高安値ラベル全域描画（左右端の最高・最安値保護＋格納処理完備） /
#   右Y軸Price表記除去 / 日足X軸左端の月ラベル重なり防止 /
#   マクロ6段チャート共通開始日X軸同期・3行凡例パネル上部36%余白確保(凡例重なり完全防止) /
#   改定案B（Panel1: VIX系 / Panel2: VVIX×SKEW / Panel3: MOVE×HYG /
#            Panel4: S&P500＆SMA25＆SOX相対×US10Y / Panel5: WTI原油×金 / Panel6: 日経＆TOPIX相対×USDJPY） /
#   VIX・VVIX・MOVE・SKEW 252日80%・90%動的基準線（暖寒色・4種カスタム線種分離＋極薄帯） /
#   S&P500/日経平均SMA25(全期間算出・左端欠損防止・乖離率表記)＋SOX/TOPIX正規化対応 / 例外時Figure解放保護 /
#   個別3チャート(週足・日足・1時間足)＆マクロ統合チャートの日本語2段タイトル化・生成日時＆基準日自動印字 /
#   [Rev.6.3] 改修①: add_indicatorsのdf['MACD']=df['MACD_Hist']誤代入廃止(Line/Signal/Hist明示参照へ統一) /
#             改修④: Panel6のTOPIX対日経60日差をhistories["_jp_rel_meta"]の起点・単純騰落率差(sp60)へ完全同期 /
#             改修⑧: 個別チャート2段タイトル下段へ BB20±2σ(灰/紫) 凡例を追記 /
#   [Rev.6.4] マクロ基準日を株式・現物指数ベースへ統一(為替先行時は為替日を付記・X軸は全指標最大日維持) /
#             Panel1 VIX/VIX3M比のsort_values明示＆ゼロ除算・inf除外ガード追加 /
#             左右端ピボット高安値ラベルのha自動切替(現在値黒ボックス衝突防止) /
#             マクロ凡例の瞬間高値・最高へ表示期間({tail_days}D)を明記 /
#   [Rev.6.5] マクロ6段・14指標拡張(figsize=(13, 13.8)):
#             Panel4へS&P500＆SMA25＆SOX相対軌道(histories["_us_rel_meta"]完全同期)×US10Yを統合 /
#             Panel5へWTI原油(CL=F)×金先物(GC=F)を新設・旧Panel5(日経×為替)をPanel6へ移行 /
#   [Rev.6.6] マクロ統合チャート描画へtext.parse_math=False(rc_context＋凡例Text個別指定)を適用し、
#             Panel5(WTI原油・金先物)凡例の$二重出現によるmathtext誤解釈・日本語文字化けを完全修正
# ==============================================================================
from datetime import datetime, timedelta, timezone
import os
import re
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, ScalarFormatter
import mplfinance as mpf
import numpy as np
import pandas as pd
import ta

SYS_FONT_PATH = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
if not os.path.exists(SYS_FONT_PATH):
    SYS_FONT_PATH = 'C:/Windows/Fonts/meiryo.ttc'


def _get_font_prop():
    try:
        if os.path.exists(SYS_FONT_PATH):
            return fm.FontProperties(fname=SYS_FONT_PATH)
    except Exception:
        pass
    return None


def add_indicators(df):
    if df is None or df.empty:
        return df
    df = df.copy()
    for w in [25, 75, 200]:
        df[f'SMA{w}'] = ta.trend.sma_indicator(df['Close'], window=w)

    bb = ta.volatility.BollingerBands(close=df['Close'], window=20, window_dev=2)
    df['BB_UP'], df['BB_MID'], df['BB_LOW'] = bb.bollinger_hband(), bb.bollinger_mavg(), bb.bollinger_lband()
    df['RSI'] = ta.momentum.rsi(df['Close'], window=14)
    df['Vol_SMA20'] = ta.trend.sma_indicator(df['Volume'].astype(float), window=20)

    # [改修①] 標準EMA(12,26,9)の3列を明示出力し、旧MACD=MACD_Histの誤代入を廃止
    df['MACD_Line'] = ta.trend.macd(df['Close'])
    df['MACD_Signal'] = ta.trend.macd_signal(df['Close'])
    df['MACD_Hist'] = ta.trend.macd_diff(df['Close'])
    df['ATR'] = ta.volatility.average_true_range(high=df['High'], low=df['Low'], close=df['Close'], window=14) if len(df) >= 14 else pd.NA
    return df


def _format_chart_price(val, is_jp):
    return f'{int(round(float(val)))}' if is_jp else f'{float(val):.2f}'


def _add_panel_tag(ax, label_text):
    ax.set_ylabel('')
    ax.text(0.01, 0.90, label_text, transform=ax.transAxes, va='top', ha='left', fontsize=8.5, fontweight='bold', color='black', alpha=0.75)


def _localize_and_stamp_title(title: str, df_plot: pd.DataFrame, timeframe_type: str) -> str:
    """タイトル内のWeekly/Daily/Hourlyを週足/日足/1時間足へ変換し、日付未付与時は生成日・基準日を補完する。"""
    tf_jp_map = {'weekly': '週足', 'daily': '日足', 'hourly': '1時間足'}
    t_str = str(title or '').strip()
    for eng, jp in [('Weekly', '週足'), ('Daily', '日足'), ('Hourly', '1時間足')]:
        t_str = re.sub(rf'\b{eng}\b', jp, t_str, flags=re.IGNORECASE)
    tf_jp = tf_jp_map.get(timeframe_type, '')
    if tf_jp and tf_jp not in t_str:
        t_str = f'{t_str} {tf_jp}'.strip()
    if '生成' not in t_str and '基準:' not in t_str and not df_plot.empty:
        now_jst = datetime.now(timezone(timedelta(hours=9))).strftime('%Y/%m/%d')
        last_dt = df_plot.index[-1]
        last_dt_s = last_dt.strftime('%Y-%m-%d') if hasattr(last_dt, 'strftime') else str(last_dt)[:10]
        t_str = f'{t_str} [{now_jst}生成 / 基準:{last_dt_s}]'
    return t_str


def generate_safe_chart_image(df_full, filename, title, tail_count, timeframe_type, is_jp=True):
    if df_full is None or df_full.empty:
        return None

    df_work = df_full.copy()
    df_work.index = pd.to_datetime(df_work.index)
    if df_work.index.tz is not None:
        target_tz = 'Asia/Tokyo' if is_jp else 'America/New_York'
        try:
            df_work.index = df_work.index.tz_convert(target_tz).tz_localize(None)
        except Exception:
            df_work.index = df_work.index.tz_localize(None)

    df_plot = df_work.tail(tail_count).dropna(subset=['Open', 'High', 'Low', 'Close']).copy()
    if df_plot.empty:
        return None

    title_line1 = _localize_and_stamp_title(title, df_plot, timeframe_type)

    aps, legend_texts = [], []
    for col, color, lbl in [('SMA25', 'blue', 'SMA25(青)'), ('SMA75', 'orange', 'SMA75(橙)'), ('SMA200', 'red', 'SMA200(赤)')]:
        if col in df_plot.columns and df_plot[col].notna().any():
            aps.append(mpf.make_addplot(df_plot[col], color=color, width=1.2, secondary_y=False))
            legend_texts.append(lbl)

    # [改修⑧] ボリンジャーバンド描画時は下段タイトルへ BB20±2σ(灰/紫) 凡例を追記
    if 'BB_UP' in df_plot.columns and df_plot['BB_UP'].notna().any():
        for col, color in [('BB_UP', 'gray'), ('BB_MID', 'purple'), ('BB_LOW', 'gray')]:
            aps.append(mpf.make_addplot(df_plot[col], color=color, width=0.8, alpha=0.6, secondary_y=False))
        legend_texts.append('BB20±2σ(灰/紫)')

    full_title = f"{title_line1}\n[{' / '.join(legend_texts)}]" if legend_texts else title_line1

    panel_ratios, panels_count = [8], 0

    has_volume = bool('Volume' in df_plot.columns and df_plot['Volume'].notna().any())
    if has_volume:
        panels_count += 1
        panel_ratios.append(1.4)
        if 'Vol_SMA20' in df_plot.columns and df_plot['Vol_SMA20'].notna().any():
            aps.append(mpf.make_addplot(df_plot['Vol_SMA20'], color='darkgreen', width=1.0, panel=panels_count, secondary_y=False))

    has_rsi = bool('RSI' in df_plot.columns and df_plot['RSI'].notna().any())
    if has_rsi:
        panels_count += 1
        panel_ratios.append(1.0)
        aps.append(mpf.make_addplot(df_plot['RSI'], color='purple', width=1.2, panel=panels_count, secondary_y=False))
        for lvl, ls, w, al in [(70, '--', 0.8, 1.0), (50, ':', 0.7, 0.6), (30, '--', 0.8, 1.0)]:
            df_plot[f'RSI_{lvl}'] = lvl
            aps.append(mpf.make_addplot(df_plot[f'RSI_{lvl}'], color='gray', linestyle=ls, width=w, alpha=al, panel=panels_count, secondary_y=False))

    has_macd = bool('MACD_Line' in df_plot.columns and df_plot['MACD_Line'].notna().any())
    if has_macd:
        panels_count += 1
        panel_ratios.append(1.2)
        colors = ['green' if (pd.notna(val) and val >= 0) else 'red' for val in df_plot['MACD_Hist']]
        aps.append(mpf.make_addplot(df_plot['MACD_Hist'], type='bar', color=colors, panel=panels_count, alpha=0.5, secondary_y=False))
        aps.append(mpf.make_addplot(df_plot['MACD_Line'], color='blue', width=1.1, panel=panels_count, secondary_y=False))
        aps.append(mpf.make_addplot(df_plot['MACD_Signal'], color='orange', width=1.1, panel=panels_count, secondary_y=False))
        df_plot['MACD_Zero'] = 0
        aps.append(mpf.make_addplot(df_plot['MACD_Zero'], color='gray', linestyle=':', width=0.8, panel=panels_count, secondary_y=False))

    font_prop = _get_font_prop()
    try:
        my_style = mpf.make_mpf_style(base_mpf_style='yahoo', rc={'font.family': font_prop.get_name()}) if font_prop else 'yahoo'
    except Exception:
        my_style = 'yahoo'

    # 2段タイトルがチャート上枠と衝突しないようmpf.plotのtitleは使わずax_main.set_titleで描画
    plot_kwargs = dict(type='candle', style=my_style, volume=has_volume, figratio=(12, 10), ylabel='', returnfig=True)
    if aps:
        plot_kwargs['addplot'] = aps
    if len(panel_ratios) > 1:
        plot_kwargs['panel_ratios'] = tuple(panel_ratios)

    try:
        fig, axes = mpf.plot(df_plot, **plot_kwargs)
        ax_main = axes[0]
        ax_main.set_ylabel('')
        ax_main.set_title(full_title, fontsize=11.0, fontweight='bold', pad=10, linespacing=1.35)

        for ax in fig.axes:
            formatter = ScalarFormatter(useOffset=False, useMathText=False)
            formatter.set_scientific(False)
            ax.yaxis.set_major_formatter(formatter)
            ax.yaxis.offsetText.set_visible(False)
            ax.tick_params(axis='y', labelsize=8.5)

        for ax in axes:
            for side in ['top', 'bottom', 'left', 'right']:
                ax.spines[side].set_visible(True)
                ax.spines[side].set_color('black')
                ax.spines[side].set_linewidth(1.2 if side in ['top', 'bottom'] else 1.0)

        last_close = float(df_plot['Close'].iloc[-1])
        ax_main.text(
            1.002, last_close, f' {_format_chart_price(last_close, is_jp)} ',
            color='white', backgroundcolor='black', verticalalignment='center', horizontalalignment='left',
            transform=ax_main.get_yaxis_transform(), fontsize=8.5, fontweight='bold', zorder=10,
        )

        current_panel_idx = 2
        if has_volume and current_panel_idx < len(axes):
            ax_vol = axes[current_panel_idx]
            ax_vol.yaxis.set_major_locator(MaxNLocator(nbins=3, prune='both'))
            _add_panel_tag(ax_vol, 'Volume')
            current_panel_idx += 2

        if has_rsi and current_panel_idx < len(axes):
            ax_rsi = axes[current_panel_idx]
            ax_rsi.set_ylim(10, 90)
            ax_rsi.set_yticks([30, 70])
            _add_panel_tag(ax_rsi, 'RSI')
            current_panel_idx += 2

        if has_macd and current_panel_idx < len(axes):
            ax_macd = axes[current_panel_idx]
            macd_vals = pd.concat([df_plot['MACD_Line'], df_plot['MACD_Signal'], df_plot['MACD_Hist']]).dropna()
            if not macd_vals.empty:
                m_min, m_max = float(macd_vals.min()), float(macd_vals.max())
                m_span = max(m_max - m_min, 1e-5)
                ax_macd.set_ylim(m_min - m_span * 0.15, m_max + m_span * 0.15)
            ax_macd.yaxis.set_major_locator(MaxNLocator(nbins=3, prune='both'))
            _add_panel_tag(ax_macd, 'MACD')
            current_panel_idx += 2

        # ピボット高安値ラベルの算出と描画（左右端の期間最高値・最安値保護＋端衝突防止）
        window_size = 10 if timeframe_type == 'weekly' else (8 if timeframe_type == 'daily' else 20)
        right_confirm = 2
        min_dist = max(int(len(df_plot) * 0.10), 6)
        highs, lows = [], []
        n_bars = len(df_plot)
        high_arr, low_arr = df_plot['High'].astype(float).values, df_plot['Low'].astype(float).values
        max_h_all, min_l_all = float(np.nanmax(high_arr)), float(np.nanmin(low_arr))

        for i in range(n_bars):
            val_h, val_l = float(high_arr[i]), float(low_arr[i])
            left_b, right_b = max(0, i - window_size), min(n_bars, i + window_size + 1)
            can_check_pivot = (i >= 2) and (i < n_bars - right_confirm)

            is_high = (can_check_pivot or val_h >= max_h_all) and all(val_h >= float(high_arr[j]) for j in range(left_b, right_b) if i != j)
            is_low = (can_check_pivot or val_l <= min_l_all) and all(val_l <= float(low_arr[j]) for j in range(left_b, right_b) if i != j)

            if is_high:
                if highs and (i - highs[-1][0]) < min_dist:
                    if val_h >= highs[-1][1]:
                        highs[-1] = (i, val_h)
                else:
                    highs.append((i, val_h))
            if is_low:
                if lows and (i - lows[-1][0]) < min_dist:
                    if val_l <= lows[-1][1]:
                        lows[-1] = (i, val_l)
                else:
                    lows.append((i, val_l))

        current_ylim = ax_main.get_ylim()
        offset = max(current_ylim[1] - current_ylim[0], 1e-6) * 0.025
        ax_main.set_ylim(current_ylim[0] - offset * 1.5, current_ylim[1] + offset * 1.5)

        for pts, dy, va_pos, col_name in [(highs, offset, 'bottom', 'green'), (lows, -offset, 'top', 'red')]:
            for idx, val in pts:
                if n_bars > 3 and idx >= n_bars - 3:
                    ha_align, x_pos = 'right', max(0.0, idx - 0.15)
                elif n_bars > 3 and idx <= 1:
                    ha_align, x_pos = 'left', idx + 0.15
                else:
                    ha_align, x_pos = 'center', idx
                ax_main.text(x_pos, val + dy, _format_chart_price(val, is_jp), ha=ha_align, va=va_pos, color=col_name, fontsize=8, fontweight='bold', zorder=9)

        tick_indices, tick_labels = [], []
        if timeframe_type == 'weekly':
            last_month, temp_indices, temp_labels = None, [], []
            for i, dt in enumerate(df_plot.index):
                if dt.month != last_month:
                    temp_indices.append(i)
                    temp_labels.append(dt)
                    last_month = dt.month
            filtered_indices = [temp_indices[j] for j in range(0, len(temp_indices), 3)]
            filtered_labels = [temp_labels[j] for j in range(0, len(temp_labels), 3)]
            seen_years = set()
            for k, dt in enumerate(filtered_labels):
                if k == len(filtered_labels) - 1 or dt.year not in seen_years:
                    tick_labels.append(dt.strftime('%y/%m'))
                    seen_years.add(dt.year)
                else:
                    tick_labels.append(dt.strftime('%m'))
            tick_indices = filtered_indices
        elif timeframe_type == 'daily':
            last_month = None
            for i, dt in enumerate(df_plot.index):
                if dt.month != last_month:
                    tick_indices.append(i)
                    tick_labels.append(dt.strftime('%y/%m'))
                    last_month = dt.month
            if len(tick_indices) >= 2 and (tick_indices[1] - tick_indices[0]) < 8:
                tick_indices.pop(0)
                tick_labels.pop(0)
        elif timeframe_type == 'hourly':
            last_date_printed, last_month_printed = None, -1
            for i, dt in enumerate(df_plot.index):
                if dt.date() != last_date_printed:
                    if not tick_indices or (i - tick_indices[-1]) >= 7:
                        tick_indices.append(i)
                        tick_labels.append(dt.strftime('%m/%d' if dt.month != last_month_printed else '%d'))
                        last_month_printed = dt.month
                        last_date_printed = dt.date()

        ax_main.set_xticks(tick_indices)
        ax_main.set_xticklabels(tick_labels, rotation=45)

        fig.savefig(filename, dpi=200, bbox_inches='tight')
        plt.close(fig)
        return filename
    except Exception:
        plt.close('all')
        return None


def generate_macro_chart_image(macro_df_dict, filename='temp_macro.png', tail_days=60):
    """ボラティリティ指数とマクロ14指標を同一時間軸（6段2軸オーバーレイ）で1枚の画像に統合描画する。"""
    if not macro_df_dict:
        return None

    try:
        font_prop = _get_font_prop()
        if font_prop:
            try:
                plt.rcParams['font.family'] = font_prop.get_name()
            except Exception:
                pass

        # [Rev.6.6] 凡例内の$記号二重出現によるmathtext(LaTeX)誤解釈・日本語文字化けを完全防止
        with plt.rc_context({'text.parse_math': False}):
            fig, axes = plt.subplots(6, 1, figsize=(13, 13.8), sharex=True)
            fig.subplots_adjust(hspace=0.11)

            thresholds_meta = macro_df_dict.get('_thresholds', {})
            us_rel_meta = macro_df_dict.get('_us_rel_meta') or {}
            jp_rel_meta = macro_df_dict.get('_jp_rel_meta') or {}
            hard_caps_default = {'^VIX': 30.0, '^VVIX': 130.0, '^SKEW': 162.0, '^MOVE': 135.0}

            common_start_date, common_end_date = None, None
            for ref_key in ['^VIX', '^GSPC', 'HYG', '^SOX', '^N225']:
                ref_df = macro_df_dict.get(ref_key)
                if isinstance(ref_df, pd.DataFrame) and not ref_df.empty and 'Close' in ref_df.columns:
                    ref_c = ref_df['Close'].dropna()
                    if len(ref_c) >= 5:
                        common_start_date, common_end_date = ref_c.tail(tail_days).index[0], ref_c.index[-1]
                        break

            # [Rev.6.4/6.5] X軸右端は全指標最大日を維持しつつ、タイトル基準日は株式・現物指数ベースへ統一
            equity_ref_keys = ['^N225', '1306.T', '^VIX', '^VIX3M', '^VVIX', '^SKEW', '^MOVE', 'HYG', '^GSPC', '^SOX', '^TNX']
            equity_last_dates = [
                macro_df_dict[k]['Close'].dropna().index[-1]
                for k in equity_ref_keys
                if isinstance(macro_df_dict.get(k), pd.DataFrame) and not macro_df_dict[k].empty and 'Close' in macro_df_dict[k].columns and not macro_df_dict[k]['Close'].dropna().empty
            ]
            all_last_dates = [
                v['Close'].dropna().index[-1]
                for k, v in macro_df_dict.items()
                if not str(k).startswith('_') and isinstance(v, pd.DataFrame) and not v.empty and 'Close' in v.columns and not v['Close'].dropna().empty
            ]
            plot_end_date = max(all_last_dates) if all_last_dates else common_end_date
            base_end_date = max(equity_last_dates) if equity_last_dates else plot_end_date

            fx_note = ''
            fx_df = macro_df_dict.get('USDJPY=X')
            if isinstance(fx_df, pd.DataFrame) and not fx_df.empty and 'Close' in fx_df.columns and not fx_df['Close'].dropna().empty and base_end_date is not None:
                fx_last = fx_df['Close'].dropna().index[-1]
                if fx_last > base_end_date and hasattr(fx_last, 'strftime'):
                    fx_note = f' / 為替:{fx_last.strftime("%m/%d")}'

            def _prep_series(key):
                df = macro_df_dict.get(key)
                if not isinstance(df, pd.DataFrame) or df.empty or 'Close' not in df.columns or df['Close'].dropna().empty:
                    return pd.Series(dtype=float), pd.Series(dtype=float), None, None

                c_all = df['Close'].dropna()
                s_close = c_all.loc[c_all.index >= common_start_date] if common_start_date is not None else c_all.tail(tail_days)
                if s_close.empty:
                    s_close = c_all.tail(tail_days)

                s_high = np.maximum(df['High'].reindex(s_close.index).replace(0, np.nan).fillna(s_close), s_close) if 'High' in df.columns else s_close
                th_info = thresholds_meta.get(key, {})
                warn_th, alert_th = th_info.get('warn'), th_info.get('alert')

                if warn_th is None and len(c_all) >= 20:
                    win252 = c_all.tail(252)
                    cap = hard_caps_default.get(key, float('inf'))
                    warn_th = min(float(win252.quantile(0.80)), cap * 0.92)
                    alert_th = min(max(float(win252.quantile(0.90)), warn_th + 0.1), cap)
                return s_close, s_high, warn_th, alert_th

            def _fmt_th_label(warn_v, alert_v):
                if warn_v and alert_v:
                    return f' | 動的基準:{warn_v:.1f}/{alert_v:.1f}'
                return f' | 80%基準:{warn_v:.1f}' if warn_v else ''

            def _draw_th_bands(ax, warn_v, alert_v, c_w, c_a, ls_w='--', ls_a='--', lw_w=0.85, lw_a=0.95, al_w=0.75, al_a=0.8, span_c=None, span_al=0.06):
                if warn_v is not None:
                    ax.axhline(warn_v, color=c_w, ls=ls_w, lw=lw_w, alpha=al_w)
                if alert_v is not None:
                    ax.axhline(alert_v, color=c_a, ls=ls_a, lw=lw_a, alpha=al_a)
                if warn_v is not None and alert_v is not None and alert_v > warn_v:
                    ax.axhspan(warn_v, alert_v, color=span_c or c_w, alpha=span_al)

            def _style_macro_axis(ax, ylabel_txt, color_code, loc_str, is_bold=True, top_margin=0.20):
                y0, y1 = ax.get_ylim()
                if y1 > y0:
                    ax.set_ylim(y0, y1 + (y1 - y0) * top_margin)
                ax.set_ylabel(ylabel_txt, color=color_code, fontsize=9 if is_bold else 8.5, fontweight='bold' if is_bold else 'normal')
                if color_code != 'black':
                    ax.tick_params(axis='y', labelcolor=color_code, labelsize=8.5 if is_bold else 8)
                handles, _ = ax.get_legend_handles_labels()
                if handles:
                    leg = ax.legend(loc=loc_str, fontsize=7.8, framealpha=0.88, labelspacing=0.25, borderpad=0.3, handlelength=1.8)
                    if leg:
                        for txt in leg.get_texts():
                            if hasattr(txt, 'set_parse_math'):
                                txt.set_parse_math(False)
                        leg.set_zorder(20)

            # Panel 1: VIX & VIX3M (左軸) + VIX/VIX3M比 (右軸)
            ax1 = axes[0]
            vix_c, vix_h, vix_warn, vix_alert = _prep_series('^VIX')
            vix3m_c, _, _, _ = _prep_series('^VIX3M')
            if not vix_c.empty:
                ax1.plot(vix_c.index, vix_c.values, color='#d62728', lw=1.6, label=f'VIX (終値: {vix_c.iloc[-1]:.2f}{_fmt_th_label(vix_warn, vix_alert)})')
                ax1.plot(vix_h.index, vix_h.values, color='#d62728', lw=0.8, ls=':', alpha=0.6, label=f'VIX ({tail_days}D瞬間高値: {vix_h.max():.2f})')
                _draw_th_bands(ax1, vix_warn, vix_alert, '#ff7f0e', '#d62728', span_c='#d62728', span_al=0.05)
            if not vix3m_c.empty:
                ax1.plot(vix3m_c.index, vix3m_c.values, color='#1f77b4', lw=1.2, ls='--', label=f'VIX3M ({vix3m_c.iloc[-1]:.2f})')
            _style_macro_axis(ax1, 'VIX / VIX3M', 'black', 'upper left', top_margin=0.36)

            if not vix_c.empty and not vix3m_c.empty:
                common_idx = vix_c.index.intersection(vix3m_c.index).sort_values()
                if len(common_idx) > 0:
                    denom = vix3m_c.loc[common_idx].where(vix3m_c.loc[common_idx] > 0)
                    ratio_s = (vix_c.loc[common_idx] / denom).replace([np.inf, -np.inf], np.nan).dropna()
                    if not ratio_s.empty:
                        ax1_r = ax1.twinx()
                        ax1_r.plot(ratio_s.index, ratio_s.values, color='purple', lw=1.1, alpha=0.75, label=f'VIX/VIX3M比 ({ratio_s.iloc[-1]:.2f})')
                        ax1_r.axhline(1.0, color='purple', ls=':', lw=1.0, alpha=0.8)
                        _style_macro_axis(ax1_r, 'Term Ratio', 'purple', 'upper right', is_bold=False, top_margin=0.36)

            now_jst_str = datetime.now(timezone(timedelta(hours=9))).strftime('%Y/%m/%d %H:%M')
            end_dt_str = base_end_date.strftime('%Y-%m-%d') if base_end_date is not None and hasattr(base_end_date, 'strftime') else 'N/A'
            ax1.set_title(
                f'グローバルマクロ＆ボラティリティ統合チャート [{now_jst_str}生成 / 基準:{end_dt_str}{fx_note}]\n'
                f'[6段14指標・直近{tail_days}営業日・X軸完全同期 / 破線・薄帯は過去252日動的補正80%・90%基準]',
                fontsize=10.5, fontweight='bold', pad=10, linespacing=1.35,
            )

            # Panel 2: VVIX (左軸・暖色系) & SKEW指数 (右軸・寒色系) 【株式オプション内部構造】
            ax2 = axes[1]
            vvix_c, vvix_h, vvix_warn, vvix_alert = _prep_series('^VVIX')
            skew_c, _, skew_warn, skew_alert = _prep_series('^SKEW')
            if not vvix_c.empty:
                ax2.plot(
                    vvix_c.index, vvix_c.values, color='#ff7f0e', lw=1.6,
                    label=f'VVIX (終値: {vvix_c.iloc[-1]:.1f} / {tail_days}D高値: {vvix_h.max():.1f}{_fmt_th_label(vvix_warn, vvix_alert)})',
                )
                ax2.plot(vvix_h.index, vvix_h.values, color='#ff7f0e', lw=0.7, ls=':', alpha=0.55)
                # 4本の基準線が同一Y座標で重なっても判別できるよう4種の異なるカスタム破線パターンを適用
                _draw_th_bands(ax2, vvix_warn, vvix_alert, '#ff7f0e', '#d62728', ls_w=(0, (6, 3)), ls_a=(0, (1.5, 1.5)), lw_w=0.9, lw_a=1.05, al_w=0.8, al_a=0.85)
            _style_macro_axis(ax2, 'VVIX', '#d95f02', 'upper left', top_margin=0.22)

            if not skew_c.empty:
                ax2_r = ax2.twinx()
                ax2_r.plot(
                    skew_c.index, skew_c.values, color='#1f77b4', lw=1.5,
                    label=f'SKEW ブラックスワン指数 (終値: {skew_c.iloc[-1]:.1f}{_fmt_th_label(skew_warn, skew_alert)})',
                )
                _draw_th_bands(ax2_r, skew_warn, skew_alert, '#1f77b4', '#08306b', ls_w=(0, (4, 2, 1, 2)), ls_a=(3, (3, 3)), lw_w=0.9, lw_a=1.05, al_w=0.8, al_a=0.85)
                _style_macro_axis(ax2_r, 'CBOE SKEW', '#08519c', 'upper right', top_margin=0.22)

            # Panel 3: MOVE指数 (左軸・グリーン系) & HYG (右軸・ティール系) 【債券・クレジット市場】
            ax3 = axes[2]
            move_c, move_h, move_warn, move_alert = _prep_series('^MOVE')
            hyg_c, _, _, _ = _prep_series('HYG')
            if not move_c.empty:
                ax3.plot(
                    move_c.index, move_c.values, color='#2ca02c', lw=1.5,
                    label=f'MOVE 米国債Vol (終値: {move_c.iloc[-1]:.1f} / {tail_days}D高値: {move_h.max():.1f}{_fmt_th_label(move_warn, move_alert)})',
                )
                ax3.plot(move_h.index, move_h.values, color='#2ca02c', lw=0.7, ls=':', alpha=0.55)
                _draw_th_bands(ax3, move_warn, move_alert, '#2ca02c', '#1b611b', ls_w='--', ls_a=':', lw_w=0.85, lw_a=1.0, al_w=0.7, al_a=0.85)
            _style_macro_axis(ax3, 'MOVE Index', '#2ca02c', 'upper left', top_margin=0.22)

            if not hyg_c.empty:
                ax3_r = ax3.twinx()
                ax3_r.plot(hyg_c.index, hyg_c.values, color='#17becf', lw=1.5, label=f'HYG ハイイールド債ETF ({hyg_c.iloc[-1]:.2f})')
                _style_macro_axis(ax3_r, 'HYG (Credit)', '#0f7f8a', 'upper right', top_margin=0.22)

            # Panel 4: S&P500 & SMA25・SOX相対軌道 (左軸) + 米10年債利回り (右軸) 【米国株・金利】
            ax4 = axes[3]
            gspc_c, _, _, _ = _prep_series('^GSPC')
            sox_c, _, _, _ = _prep_series('^SOX')
            tnx_c, tnx_h, _, _ = _prep_series('^TNX')
            if not gspc_c.empty:
                ax4.plot(gspc_c.index, gspc_c.values, color='#1f77b4', lw=1.6, label=f'S&P500 ({gspc_c.iloc[-1]:.1f})')
                gspc_df_raw = macro_df_dict.get('^GSPC')
                gspc_all_c = gspc_df_raw['Close'].dropna() if (isinstance(gspc_df_raw, pd.DataFrame) and 'Close' in gspc_df_raw.columns) else pd.Series(dtype=float)
                if len(gspc_all_c) >= 25:
                    gspc_sma25 = gspc_all_c.rolling(25).mean().reindex(gspc_c.index).dropna()
                    if not gspc_sma25.empty:
                        last_us_sma25 = float(gspc_sma25.iloc[-1])
                        us_dev_pct = ((float(gspc_c.iloc[-1]) - last_us_sma25) / last_us_sma25) * 100.0
                        ax4.plot(
                            gspc_sma25.index, gspc_sma25.values, color='#6a3d9a', lw=1.15, ls='--', alpha=0.85,
                            label=f'S&P500 SMA25 ({last_us_sma25:.1f} | 乖離:{us_dev_pct:+.1f}%)',
                        )
                sox_df_raw = macro_df_dict.get('^SOX')
                sox_all_c = sox_df_raw['Close'].dropna() if (isinstance(sox_df_raw, pd.DataFrame) and 'Close' in sox_df_raw.columns) else pd.Series(dtype=float)
                if not gspc_all_c.empty and not sox_all_c.empty:
                    common_us_all = gspc_all_c.index.intersection(sox_all_c.index).sort_values()
                    if len(common_us_all) >= 5:
                        u_meta_start = us_rel_meta.get('start_date')
                        u_meta_sp60 = us_rel_meta.get('sp60')
                        if u_meta_start is not None:
                            common_u_idx = common_us_all[common_us_all >= pd.Timestamp(u_meta_start)]
                        else:
                            u_days_span = min(tail_days - 1, len(common_us_all) - 1)
                            common_u_idx = common_us_all[-(u_days_span + 1):]
                        if len(common_u_idx) >= 2:
                            base_gspc = float(gspc_all_c.loc[common_u_idx[0]])
                            base_sox = float(sox_all_c.loc[common_u_idx[0]])
                            if base_gspc > 0 and base_sox > 0:
                                sox_norm = sox_all_c.loc[common_u_idx] * (base_gspc / base_sox)
                                if u_meta_sp60 is not None and pd.notna(u_meta_sp60):
                                    sp60_us_disp = float(u_meta_sp60)
                                else:
                                    sp60_us_disp = (
                                        (float(sox_all_c.loc[common_u_idx[-1]]) / base_sox - 1.0)
                                        - (float(gspc_all_c.loc[common_u_idx[-1]]) / base_gspc - 1.0)
                                    ) * 100.0
                                ax4.plot(
                                    sox_norm.index, sox_norm.values, color='#ff7f0e', lw=1.2, ls='-.', alpha=0.88,
                                    label=f'SOX相対軌道 (対S&P500 60日差:{sp60_us_disp:+.2f}%)',
                                )
                _style_macro_axis(ax4, 'S&P 500', '#1f77b4', 'upper left', top_margin=0.36)
            else:
                if not sox_c.empty:
                    ax4.plot(sox_c.index, sox_c.values, color='#1f77b4', lw=1.6, label=f'SOX 半導体指数 ({sox_c.iloc[-1]:.1f})')
                _style_macro_axis(ax4, 'SOX Index', '#1f77b4', 'upper left', top_margin=0.22)

            if not tnx_c.empty:
                ax4_r = ax4.twinx()
                ax4_r.plot(tnx_c.index, tnx_c.values, color='#e377c2', lw=1.5, label=f'米10年債利回り ({tnx_c.iloc[-1]:.2f}% / {tail_days}D高値: {tnx_h.max():.2f}%)')
                _style_macro_axis(ax4_r, 'US 10Y (%)', '#c51b8a', 'upper right', top_margin=0.36 if not gspc_c.empty else 0.22)

            # Panel 5: WTI原油先物 (左軸) & 金先物 Gold (右軸) 【コモディティ：インフレ・地政学・有事逃避】
            ax5 = axes[4]
            cl_c, cl_h, _, _ = _prep_series('CL=F')
            gc_c, gc_h, _, _ = _prep_series('GC=F')
            if not cl_c.empty:
                ax5.plot(cl_c.index, cl_c.values, color='#8c564b', lw=1.6, label=f'WTI原油先物 (${cl_c.iloc[-1]:.2f} / {tail_days}D高値: ${cl_h.max():.2f})')
            _style_macro_axis(ax5, 'WTI Oil ($)', '#8c564b', 'upper left', top_margin=0.22)

            if not gc_c.empty:
                ax5_r = ax5.twinx()
                ax5_r.plot(gc_c.index, gc_c.values, color='#b8860b', lw=1.5, label=f'金先物 Gold (${gc_c.iloc[-1]:.1f} / {tail_days}D高値: ${gc_h.max():.1f})')
                _style_macro_axis(ax5_r, 'Gold ($)', '#8b6508', 'upper right', top_margin=0.22)

            # Panel 6: 日経平均株価 & SMA25・TOPIX相対軌道 (左軸) + ドル円 (右軸) 【日本株・為替】
            ax6 = axes[5]
            n225_c, _, _, _ = _prep_series('^N225')
            usdjpy_c, usdjpy_h, _, _ = _prep_series('USDJPY=X')
            if not n225_c.empty:
                ax6.plot(n225_c.index, n225_c.values, color='#222222', lw=1.6, label=f'日経平均株価 ({int(round(n225_c.iloc[-1]))}円)')
                # 切り出し前の全期間データから25日移動平均線を算出し、左端24日分の欠損を防止
                n225_df_raw = macro_df_dict.get('^N225')
                n225_all_c = n225_df_raw['Close'].dropna() if (isinstance(n225_df_raw, pd.DataFrame) and 'Close' in n225_df_raw.columns) else pd.Series(dtype=float)
                if len(n225_all_c) >= 25:
                    n225_sma25 = n225_all_c.rolling(25).mean().reindex(n225_c.index).dropna()
                    if not n225_sma25.empty:
                        last_sma25 = float(n225_sma25.iloc[-1])
                        dev_pct = ((float(n225_c.iloc[-1]) - last_sma25) / last_sma25) * 100.0
                        ax6.plot(
                            n225_sma25.index, n225_sma25.values, color='#6a3d9a', lw=1.15, ls='--', alpha=0.85,
                            label=f'日経SMA25 ({int(round(last_sma25))}円 | 乖離:{dev_pct:+.1f}%)',
                        )
                # [改修④] histories["_jp_rel_meta"]の起点・sp60を参照しテキスト出力と100%同期
                topix_df_raw = macro_df_dict.get('1306.T')
                if not isinstance(topix_df_raw, pd.DataFrame) or topix_df_raw.empty or 'Close' not in topix_df_raw.columns:
                    topix_df_raw = macro_df_dict.get('^TOPX')
                topix_all_c = topix_df_raw['Close'].dropna() if (isinstance(topix_df_raw, pd.DataFrame) and 'Close' in topix_df_raw.columns) else pd.Series(dtype=float)
                if not n225_all_c.empty and not topix_all_c.empty:
                    common_jp_all = n225_all_c.index.intersection(topix_all_c.index).sort_values()
                    if len(common_jp_all) >= 5:
                        meta_start = jp_rel_meta.get('start_date')
                        meta_sp60 = jp_rel_meta.get('sp60')
                        if meta_start is not None:
                            common_t_idx = common_jp_all[common_jp_all >= pd.Timestamp(meta_start)]
                        else:
                            days_span = min(tail_days - 1, len(common_jp_all) - 1)
                            common_t_idx = common_jp_all[-(days_span + 1):]
                        if len(common_t_idx) >= 2:
                            base_n225 = float(n225_all_c.loc[common_t_idx[0]])
                            base_topix = float(topix_all_c.loc[common_t_idx[0]])
                            if base_n225 > 0 and base_topix > 0:
                                topix_norm = topix_all_c.loc[common_t_idx] * (base_n225 / base_topix)
                                if meta_sp60 is not None and pd.notna(meta_sp60):
                                    sp60_disp = float(meta_sp60)
                                else:
                                    sp60_disp = (
                                        (float(topix_all_c.loc[common_t_idx[-1]]) / base_topix - 1.0)
                                        - (float(n225_all_c.loc[common_t_idx[-1]]) / base_n225 - 1.0)
                                    ) * 100.0
                                ax6.plot(
                                    topix_norm.index, topix_norm.values, color='#0072b2', lw=1.2, ls='-.', alpha=0.85,
                                    label=f'TOPIX相対軌道 (対日経60日差:{sp60_disp:+.2f}%)',
                                )
            # 3行凡例ボックスと期間前半の高値プロット線が重ならないようtop_margin=0.36を確保
            _style_macro_axis(ax6, 'Nikkei 225', '#222222', 'upper left', top_margin=0.36)

            if not usdjpy_c.empty:
                ax6_r = ax6.twinx()
                ax6_r.plot(
                    usdjpy_c.index, usdjpy_c.values, color='#2ca02c', lw=1.5,
                    label=f'ドル円 USD/JPY ({usdjpy_c.iloc[-1]:.2f}円 / {tail_days}D高値: {usdjpy_h.max():.2f}円)',
                )
                _style_macro_axis(ax6_r, 'USD/JPY', '#2ca02c', 'upper right', top_margin=0.36)

            if common_start_date is not None and plot_end_date is not None:
                x_pad_left, x_pad_right = common_start_date - pd.Timedelta(days=1), plot_end_date + pd.Timedelta(days=1)
                for ax in axes:
                    ax.set_xlim(x_pad_left, x_pad_right)

            for ax in axes:
                ax.grid(True, which='major', axis='both', linestyle='--', linewidth=0.6, color='gray', alpha=0.45)
                for side in ['top', 'bottom', 'left', 'right']:
                    ax.spines[side].set_visible(True)
                    ax.spines[side].set_color('black')
                    ax.spines[side].set_linewidth(0.9)

            axes[-1].xaxis.set_major_locator(mdates.DayLocator(interval=5))
            axes[-1].xaxis.set_major_formatter(mdates.DateFormatter('%m/%d'))
            plt.setp(axes[-1].xaxis.get_majorticklabels(), rotation=30, fontsize=8.5)

            fig.savefig(filename, dpi=180, bbox_inches='tight')
            plt.close(fig)
            return filename
    except Exception:
        plt.close('all')
        return None