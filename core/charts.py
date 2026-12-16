"""
core/charts.py — 純 Python SVG + CSS 動畫進度圖表生成模組

【程式功能】
接收計算層（core/calculator.py）產出的學分與門檻數值，動態計算圓弧比例並輸出
輕量級 HTML/SVG 字串供 Streamlit 渲染，不依賴任何外部繪圖套件。

【視覺與動畫設計】
1. 270° 下方開口進度圓餅圖（build_donut）：
   - 色彩規則：進行中為淺藍（#7DD3FC）、達標轉亮黃（#FACC15）、未修為灰（#E2E8F0）。
   - 三種動畫狀態：首次出現時順時針「先畫進度、再畫灰軌」；數值變動時僅平滑伸縮
     長度與顏色；數值不變時完全靜止不閃爍。
2. 通識下方點狀指標（build_gen_ed_dots_html）：
   - 以圓點呈現核心通識（2 門不同領域）與體育必修（4 學期）的完成進度。
"""

import hashlib
import math

# ==============================================================================
# 一、視覺色彩常數
# ==============================================================================

COLOR_IN_PROGRESS = "#7DD3FC"  # 已修（進行中）：淺藍
COLOR_COMPLETED = "#FACC15"    # 完成（達標）：亮黃
COLOR_UNFILLED = "#E2E8F0"     # 未修：灰色


# ==============================================================================
# 二、進度比例計算輔助函式
# ==============================================================================


def _calc_progress(earned, target):
  """安全計算學分達成比例（0.0~1.0）與達標布林值，避免除以零錯誤。"""
  safe_target = float(target) if target and target > 0 else 0.0
  safe_earned = max(0.0, float(earned))
  if safe_target == 0.0:
    is_completed = safe_earned > 0
    ratio = 1.0 if is_completed else 0.0
  else:
    is_completed = safe_earned >= safe_target
    ratio = min(safe_earned / safe_target, 1.0)
  return safe_earned, safe_target, ratio, is_completed


# ==============================================================================
# 三、SVG 進度圓餅圖與點狀指標生成器
# ==============================================================================


def build_donut(title, earned, target, size="large", prev_earned=None):
  """
  繪製下方開口的 270° 彎曲條狀進度圖：
  - prev_earned is None：首次出現 -> 順時針先畫藍／黃進度，再接續畫灰色底軌
  - prev_earned 有值且有變化：灰色底軌固定，藍／黃進度從上次長度平滑增減
  - prev_earned 有值且無變化：靜態呈現，避免畫面重播閃動
  """
  safe_earned, safe_target, ratio, is_completed = _calc_progress(earned, target)
  fill_color = COLOR_COMPLETED if is_completed else COLOR_IN_PROGRESS

  # 依大／小尺寸決定畫布寬高、圓心、半徑與字體大小
  is_large = size == "large"
  w, h = (240, 220) if is_large else (175, 165)
  cx, cy = w / 2, (124 if is_large else 92)
  r = 76 if is_large else 54
  stroke_w = 22 if is_large else 16
  title_y = 24 if is_large else 18
  title_size = 17 if is_large else 13
  num_size = 28 if is_large else 18

  # 計算圓周長與 270° 弧長分配（起始角度 135° 對應左下角）
  circumference = 2.0 * math.pi * r
  arc_270 = 0.75 * circumference
  filled_len = ratio * arc_270
  unfilled_len = (1.0 - ratio) * arc_270
  start_deg = 135.0

  # 產生唯一動畫名稱雜湊值，避免同頁面多張圖表的 CSS @keyframes 互相覆蓋
  uid = hashlib.md5(
      f"{title}_{safe_earned}_{safe_target}_{size}_{prev_earned}".encode("utf-8")
  ).hexdigest()[:10]
  center_text = f"{safe_earned:g}/{safe_target:g}"

  circles_svg = []
  keyframes_css = []

  # 狀態 1：首次出現（順時針先畫藍／黃進度，再畫灰色剩餘軌道）
  if prev_earned is None:
    gray_start_deg = start_deg + ratio * 270.0
    fill_dur = 0.65 if filled_len > 0 else 0.0
    gray_dur = 0.45 if unfilled_len > 0 else 0.0

    if filled_len > 0:
      keyframes_css.append(
          f"@keyframes draw_fill_{uid} {{"
          f" from {{ stroke-dasharray: 0 {circumference:.2f}; }}"
          f" to {{ stroke-dasharray: {filled_len:.2f} {circumference:.2f}; }}"
          f" }}"
      )
      circles_svg.append(
          f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
          f'stroke="{fill_color}" stroke-width="{stroke_w}" '
          f'stroke-dasharray="0 {circumference:.2f}" '
          f'transform="rotate({start_deg:.2f} {cx} {cy})" '
          f'style="animation: draw_fill_{uid} {fill_dur:.2f}s ease-out forwards;" />'
      )

    if unfilled_len > 0:
      keyframes_css.append(
          f"@keyframes draw_gray_{uid} {{"
          f" from {{ stroke-dasharray: 0 {circumference:.2f}; }}"
          f" to {{ stroke-dasharray: {unfilled_len:.2f} {circumference:.2f}; }}"
          f" }}"
      )
      circles_svg.append(
          f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
          f'stroke="{COLOR_UNFILLED}" stroke-width="{stroke_w}" '
          f'stroke-dasharray="0 {circumference:.2f}" '
          f'transform="rotate({gray_start_deg:.2f} {cx} {cy})" '
          f'style="animation: draw_gray_{uid} {gray_dur:.2f}s ease-out {fill_dur:.2f}s forwards;" />'
      )

  # 狀態 2 & 3：已出現過（底層灰軌固定，上層藍／黃平滑增減或保持靜止）
  else:
    _, _, prev_ratio, prev_completed = _calc_progress(prev_earned, target)
    prev_filled_len = prev_ratio * arc_270
    prev_color = COLOR_COMPLETED if prev_completed else COLOR_IN_PROGRESS

    # 固定完整的 270° 灰色底軌
    circles_svg.append(
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
        f'stroke="{COLOR_UNFILLED}" stroke-width="{stroke_w}" '
        f'stroke-dasharray="{arc_270:.2f} {circumference:.2f}" '
        f'transform="rotate({start_deg:.2f} {cx} {cy})" />'
    )

    changed = (abs(prev_ratio - ratio) > 1e-6) or (prev_completed != is_completed)

    if changed and (filled_len > 0 or prev_filled_len > 0):
      # 數值變動 -> 長度與顏色同步平滑過渡
      keyframes_css.append(
          f"@keyframes morph_{uid} {{"
          f" from {{ stroke-dasharray: {prev_filled_len:.2f} {circumference:.2f}; stroke: {prev_color}; }}"
          f" to {{ stroke-dasharray: {filled_len:.2f} {circumference:.2f}; stroke: {fill_color}; }}"
          f" }}"
      )
      circles_svg.append(
          f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
          f'stroke="{prev_color}" stroke-width="{stroke_w}" '
          f'stroke-dasharray="{prev_filled_len:.2f} {circumference:.2f}" '
          f'transform="rotate({start_deg:.2f} {cx} {cy})" '
          f'style="animation: morph_{uid} 0.4s ease-out forwards;" />'
      )
    elif filled_len > 0:
      # 數值無變化 -> 完全靜止不重播
      circles_svg.append(
          f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
          f'stroke="{fill_color}" stroke-width="{stroke_w}" '
          f'stroke-dasharray="{filled_len:.2f} {circumference:.2f}" '
          f'transform="rotate({start_deg:.2f} {cx} {cy})" />'
      )

  style_block = f"<style>{''.join(keyframes_css)}</style>" if keyframes_css else ""

  return f"""
  {style_block}
  <div style="display:flex; justify-content:center; align-items:center; width:100%;">
    <svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">
      <text x="{cx}" y="{title_y}" text-anchor="middle" font-size="{title_size}" font-weight="700" fill="#000000">{title}</text>
      {''.join(circles_svg)}
      <text x="{cx}" y="{cy + num_size * 0.32:.1f}" text-anchor="middle" font-size="{num_size}" font-weight="700" fill="#000000">{center_text}</text>
    </svg>
  </div>
  """


def build_gen_ed_dots_html(core_count, pe_count):
  """繪製通識圓餅圖下方的核通（2 點）與體育（4 點）進度圓點：未滿淺藍、達標全變亮黃、未修灰色。"""
  def _render_dots(filled_num, total_num):
    is_done = filled_num >= total_num
    active_color = COLOR_COMPLETED if is_done else COLOR_IN_PROGRESS
    active_border = "#CA8A04" if is_done else "#38BDF8"

    dots = []
    for i in range(total_num):
      if i < filled_num:
        bg, bd = active_color, active_border
      else:
        bg, bd = COLOR_UNFILLED, "#CBD5E1"
      dots.append(
          f"<span style='display:inline-block;width:13px;height:13px;"
          f"border-radius:50%;background:{bg};border:1.5px solid {bd};"
          f"margin:0 4px;vertical-align:middle;'></span>"
      )
    return "".join(dots)

  core_dots = _render_dots(core_count, 2)
  pe_dots = _render_dots(pe_count, 4)

  return f"""
  <div style="text-align:center; margin-top:-12px; line-height:1.8; font-size:13px; color:#000000;">
    <div><span style="margin-right:6px;">核通</span>{core_dots}</div>
    <div><span style="margin-right:6px;">體育</span>{pe_dots}</div>
  </div>
  """