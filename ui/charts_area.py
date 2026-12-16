"""
ui/charts_area.py — 中段圓餅圖儀表板渲染模組

【程式功能】
負責將計算層（core/calculator.py）產出的學分結果，透過圖表層（core/charts.py）
轉成 SVG 進度圓餅圖並排版呈現在網頁中段，並管理各圖表的前後數值紀錄以控制
動畫播放時機。

【主要功能與版面模式】
1. 動畫狀態控制：於 st.session_state["chart_prev_earned"] 記錄各圖表前次數值，
   切換分頁或系級時自動重置以播放入場動畫；同頁增減學分時僅平滑伸縮變動項目。
2. 四大分頁對應圖表配置：
   - 總學分：左側總學分大圖（可展開／收合右側「必修／選修／通識」三小圖與核通體育點）。
   - 必修：左側必修總覽大圖 ＋ 右側「必修＋各群修領域」小圖網格。
   - 通識：左側通識總覽大圖（含核通與體育點） ＋ 右側 7 大通識領域小圖網格。
   - 選修：左側選修總覽大圖 ＋ 右側雙主修／輔系專屬進度小圖網格。
"""

import streamlit as st
from core import charts

# ==============================================================================
# 一、狀態切換與單張圓餅圖渲染輔助函式
# ==============================================================================


def _toggle_total_expand():
  """切換總學分右側拆解圖的展開／收合狀態；收合時清除紀錄以利下次重播入場動畫。"""
  st.session_state["total_donut_expanded"] = not st.session_state[
      "total_donut_expanded"
  ]
  if not st.session_state["total_donut_expanded"]:
    prev_map = st.session_state.get("chart_prev_earned", {})
    for k in ("sub_total_req", "sub_total_elec", "sub_total_ge"):
      prev_map.pop(k, None)


def _render_donut(chart_key, title, earned, target, size="large"):
  """渲染單張 SVG 進度圓餅圖，並將本次學分數寫入 session_state 供下次平滑過渡。"""
  prev_map = st.session_state.setdefault("chart_prev_earned", {})
  prev_earned = prev_map.get(chart_key, None)

  html = charts.build_donut(
      title, earned, target, size=size, prev_earned=prev_earned
  )
  st.markdown(html, unsafe_allow_html=True)

  # 記錄本次數值，供下一次加減學分時計算平滑動畫起點
  prev_map[chart_key] = float(earned)


def _render_small_donuts_grid(items, key_prefix, cols_per_row=4):
  """將不定數量的小型進度圓餅圖依指定欄數自動排成整齊的網格。"""
  if not items:
    return
  for start in range(0, len(items), cols_per_row):
    chunk = items[start : start + cols_per_row]
    cols = st.columns(cols_per_row)
    for idx, item in enumerate(chunk):
      with cols[idx]:
        chart_key = f"{key_prefix}_{item['label']}"
        _render_donut(
            chart_key,
            item["label"],
            item["earned"],
            item["target"],
            size="small",
        )


# ==============================================================================
# 二、中段圓餅圖儀表板主渲染函式
# ==============================================================================


def render_charts_area(active_tab, result):
  """依目前所在分頁（總學分／必修／通識／選修）渲染對應的圓餅圖儀表板。"""
  # 切換分頁或更換系級時重置前次數值紀錄，讓新畫面播放一次首次入場動畫
  chart_context = (
      active_tab,
      st.session_state.get("major_year"),
      st.session_state.get("major_dept"),
  )
  if st.session_state.get("last_chart_context") != chart_context:
    st.session_state["chart_prev_earned"] = {}
    st.session_state["last_chart_context"] = chart_context

  # 模式 1：總學分（左側總學分大圖 ＋ 右側可展開三小圖）
  if active_tab == "總學分":
    left_c, right_c = st.columns([3.2, 6.8], vertical_alignment="center")

    with left_c:
      _render_donut(
          "main_total",
          "總學分",
          result["total_earned"],
          result["total_target"],
          size="large",
      )
      btn_text = (
          "◀ 收合學分拆解"
          if st.session_state["total_donut_expanded"]
          else "▶ 點擊展開必修／選修／通識"
      )
      st.button(btn_text, on_click=_toggle_total_expand, use_container_width=True)

    with right_c:
      if st.session_state["total_donut_expanded"]:
        c1, c2, c3 = st.columns(3)
        with c1:
          _render_donut(
              "sub_total_req",
              "必修",
              result["req_earned"],
              result["req_target"],
              size="small",
          )
        with c2:
          _render_donut(
              "sub_total_elec",
              "選修",
              result["elective_earned"],
              result["elective_target"],
              size="small",
          )
        with c3:
          _render_donut(
              "sub_total_ge",
              "通識",
              result["gen_ed_counted"],
              result["gen_ed_target"],
              size="small",
          )
          st.markdown(
              charts.build_gen_ed_dots_html(
                  result["core_count"], result["pe_count"]
              ),
              unsafe_allow_html=True,
          )
      else:
        st.info(
            "👈 點擊左側總學分圓餅圖下方按鈕，展開「必修／選修／通識（含核通與體育）」即時拆解圖。"
        )

  # 模式 2：必修（左側必修總覽 ＋ 右側固定必修與各群修小圖）
  elif active_tab == "必修":
    left_c, right_c = st.columns([3.2, 6.8], vertical_alignment="center")
    with left_c:
      _render_donut(
          "main_req",
          "必修總覽",
          result["req_earned"],
          result["req_target"],
          size="large",
      )
    with right_c:
      sub_items = [
          {
              "label": "必修",
              "earned": result["fixed_req_earned"],
              "target": result["fixed_req_target"],
          }
      ] + result["group_stats"]
      _render_small_donuts_grid(
          sub_items,
          key_prefix="req_sub",
          cols_per_row=min(max(len(sub_items), 2), 4),
      )

  # 模式 3：通識（左側通識總覽與核通體育點 ＋ 右側 7 大領域小圖）
  elif active_tab == "通識":
    left_c, right_c = st.columns([3.2, 6.8], vertical_alignment="center")
    with left_c:
      _render_donut(
          "main_ge",
          "通識總覽",
          result["gen_ed_counted"],
          result["gen_ed_target"],
          size="large",
      )
      st.markdown(
          charts.build_gen_ed_dots_html(
              result["core_count"], result["pe_count"]
          ),
          unsafe_allow_html=True,
      )
    with right_c:
      _render_small_donuts_grid(
          result["gen_ed_domain_stats"], key_prefix="ge_dom", cols_per_row=4
      )

  # 模式 4：選修（左側選修總覽 ＋ 右側雙主修／輔系進度小圖）
  elif active_tab == "選修":
    left_c, right_c = st.columns([3.2, 6.8], vertical_alignment="center")
    with left_c:
      _render_donut(
          "main_elec",
          "選修總覽",
          result["elective_earned"],
          result["elective_target"],
          size="large",
      )
    with right_c:
      if result["track_stats"]:
        _render_small_donuts_grid(
            result["track_stats"], key_prefix="elec_track", cols_per_row=3
        )
      else:
        st.caption(
            "目前未設定雙主修或輔系；若於最上方新增雙輔，對應的進度圓餅圖將會出現在這裡。"
        )