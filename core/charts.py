import hashlib
import math

COLOR_IN_PROGRESS = "#7DD3FC"  # 已修（進行中）：淺藍
COLOR_COMPLETED = "#FACC15"    # 完成（達標）：亮黃
COLOR_UNFILLED = "#E2E8F0"     # 未修：灰色


def _calc_progress(earned, target):
  safe_target = float(target) if target and target > 0 else 0.0
  safe_earned = max(0.0, float(earned))
  if safe_target == 0.0:
    is_completed = safe_earned > 0
    ratio = 1.0 if is_completed else 0.0
  else:
    is_completed = safe_earned >= safe_target
    ratio = min(safe_earned / safe_target, 1.0)
  return safe_earned, safe_target, ratio, is_completed


def build_donut(title, earned, target, size="large", prev_earned=None):
  """
  繪製下方開口的 270° 彎曲條狀進度圖：
  - prev_earned is None：首次出現 -> 順時針先跑藍/黃，再跑灰
  - prev_earned 有值且有變化：灰色底軌固定，藍/黃從上次長度平滑增減
  - prev_earned 有值且無變化：靜態呈現不閃動
  """
  safe_earned, safe_target, ratio, is_completed = _calc_progress(earned, target)
  fill_color = COLOR_COMPLETED if is_completed else COLOR_IN_PROGRESS

  is_large = size == "large"
  w, h = (240, 220) if is_large else (175, 165)
  cx, cy = w / 2, (124 if is_large else 92)
  r = 76 if is_large else 54
  stroke_w = 22 if is_large else 16
  title_y = 24 if is_large else 18
  title_size = 17 if is_large else 13
  num_size = 28 if is_large else 18

  circumference = 2.0 * math.pi * r
  arc_270 = 0.75 * circumference
  filled_len = ratio * arc_270
  unfilled_len = (1.0 - ratio) * arc_270
  start_deg = 135.0

  uid = hashlib.md5(
      f"{title}_{safe_earned}_{safe_target}_{size}_{prev_earned}".encode("utf-8")
  ).hexdigest()[:10]
  center_text = f"{safe_earned:g}/{safe_target:g}"

  circles_svg = []
  keyframes_css = []

  # === 狀態 1：首次出現（順時針先畫藍/黃，再畫灰）===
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

  # === 狀態 2 & 3：已出現過（底層灰軌固定，上層藍/黃平滑增減或保持靜止）===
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
      # 平滑增減（長度與顏色同步過渡）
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
  """通識下方小點：未滿淺藍、達標全變亮黃、未修灰色"""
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