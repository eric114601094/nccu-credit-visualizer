"""
app.py — 政大學分可視化網站主入口程式（Streamlit 渲染協調層）

【程式功能】
作為整體應用程式的啟動入口，負責設定網頁組態、透過 @st.cache_data 快取全校課程
資料庫、管理跨分頁共享的 st.session_state 勾選狀態，並依序串接：
「頂部身分選單（ui/header.py） → 學分計算引擎（core/calculator.py） →
中段置頂圓餅圖儀表板（ui/charts_area.py） → 下方四大功能分頁（ui/tabs_content.py） →
頁尾免責聲明與回饋表單」。

【執行方式】
- 本機開發：./venv/bin/python -m streamlit run app.py
- 雲端部署：由 Streamlit Community Cloud 直接指定 app.py 啟動
"""

import streamlit as st
from core import calculator, data_loader
from ui.charts_area import render_charts_area
from ui.header import render_header
from ui.tabs_content import render_tab_content

# ==============================================================================
# 一、頁面組態、分頁常數、回饋表單與置頂樣式（CSS）
# ==============================================================================

st.set_page_config(page_title="政大學分可視化網站", page_icon="🎓", layout="wide")

TABS = [
    ("總學分", "📊 總學分"),
    ("必修", "📚 必修"),
    ("通識", "🌍 通識"),
    ("選修", "🎯 選修"),
]

# 課綱勘誤／問題回報 Google 表單網址（留空 "" 時按鈕會自動隱藏）
FEEDBACK_FORM_URL = "https://forms.gle/WqbW2gLT7uBSDzN19s"

# 透過 CSS :has() 精準鎖定含 .sticky-charts-anchor 的容器，實現下滑時圓餅圖置頂固定
STICKY_CHARTS_CSS = """
<style>
/* 1. 隱藏定位用錨點，不佔額外高度 */
div[data-testid="stElementContainer"]:has(.sticky-charts-anchor),
div.element-container:has(.sticky-charts-anchor) {
    display: none !important;
}

/* 2. 解除主容器到圓餅圖外殼間的 overflow 限制（不動最外層 stMain 捲軸） */
div[data-testid="stMainBlockContainer"],
div[data-testid="stMainBlockContainer"] div:has(.sticky-charts-anchor) {
    overflow: visible !important;
}

/* 3. 精準鎖定主頁 stVerticalBlock 下的直接子外殼（相容各版 Streamlit） */
div[data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] > div:has(.sticky-charts-anchor),
div[data-testid="stMainBlockContainer"] > div:not([data-testid="stVerticalBlock"]) > div[data-testid="stVerticalBlock"] > div:has(.sticky-charts-anchor),
div[data-testid="stMainBlockContainer"] > div:not([data-testid="stVerticalBlock"]) > div:not([data-testid="stVerticalBlock"]) > div[data-testid="stVerticalBlock"] > div:has(.sticky-charts-anchor) {
    position: sticky !important;
    top: 3.5rem;
    z-index: 99;
    width: 100%;
    background-color: #FFFFFF;
    padding: 0.2rem 0.5rem 0.35rem 0.5rem;
    border-bottom: 1px solid #E2E8F0;
    box-shadow: 0 4px 10px -4px rgba(0, 0, 0, 0.08);
}

/* 4. 收緊置頂圓餅圖容器內部間距 */
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sticky-charts-anchor),
div[data-testid="stVerticalBlock"]:has(> div.element-container .sticky-charts-anchor) {
    gap: 0.2rem !important;
}
</style>
"""


# ==============================================================================
# 二、資料快取、Session State 狀態管理與頁尾元件
# ==============================================================================


@st.cache_data
def get_database():
  """載入並快取全校必修、輔系、通識、選修與規則資料庫，避免每次點擊重讀硬碟。"""
  return data_loader.load_all_data()


def init_state():
  """初始化所有跨分頁共享的 st.session_state 預設欄位。"""
  defaults = {
      "active_tab": "總學分",
      "total_donut_expanded": False,
      "selected_gen_ed_ids": [],
      "selected_elective_ids": [],
      "gen_ed_domain_choices": {},
      "last_major_context": None,
      "checked_req_uids": set(),
      "checked_pe_indices": set(),
      "checked_track_uids": {},
      "last_track_contexts": {},
  }
  for k, v in defaults.items():
    if k not in st.session_state:
      st.session_state[k] = v


def _set_tab(tab_key):
  """切換目前作用中的功能分頁。"""
  st.session_state["active_tab"] = tab_key


def sync_required_defaults(dept_data, max_grade_level):
  """僅在切換入學年度或本系時，依入學年度重新初始化預設勾選的必修集合。"""
  context = (dept_data["key"], max_grade_level)
  if st.session_state["last_major_context"] != context:
    st.session_state["checked_req_uids"] = {
        c["uid"]
        for c in dept_data["courses"]
        if calculator.should_precheck_required(c, max_grade_level)
    }
    # 清除舊系所殘留的核取方塊暫存 key
    for k in [k for k in st.session_state if str(k).startswith("req_cb_")]:
      del st.session_state[k]
    st.session_state["last_major_context"] = context


def sync_track_states(active_tracks):
  """管理雙主修／輔系的勾選集合，僅在該槽位更換或移除科系時重置對應狀態。"""
  active_slots = set()
  track_contexts = st.session_state["last_track_contexts"]

  for tr in active_tracks:
    slot = tr["slot"]
    active_slots.add(slot)
    tkey = tr["data"]["key"]
    if track_contexts.get(slot) != tkey:
      st.session_state["checked_track_uids"][slot] = set()
      for k in [
          k for k in st.session_state if str(k).startswith(f"trc_cb_{slot}_")
      ]:
        del st.session_state[k]
      track_contexts[slot] = tkey

  # 清理已移除的雙輔槽位殘留狀態
  for old_slot in list(st.session_state["checked_track_uids"].keys()):
    if old_slot not in active_slots:
      del st.session_state["checked_track_uids"][old_slot]
      track_contexts.pop(old_slot, None)


def render_footer():
  """網站底部：使用提醒、免責聲明與勘誤回報按鈕。"""
  st.divider()
  col_info, col_btn = st.columns([4.5, 1.5], vertical_alignment="center")

  with col_info:
    st.caption(
        "**⚠️ 免責聲明與使用提醒**  \n"
        "1. 本網站為學生自製之非官方學分試算工具，與國立政治大學教務處無涉；資料整理自公開之必修／輔系科目表與課程查詢系統，僅供修課規劃參考。  \n"
        "2. 各系群修細則、擋修、雙主修／輔系重疊抵免與實際畢業資格認定，仍以**教務處、全人系統及各系所最新公告**為準。  \n"
        "3. 本工具採免登入設計且不蒐集個人資料，重新整理或關閉分頁後勾選紀錄將重置，試算完成建議自行截圖保存。"
    )

  with col_btn:
    if FEEDBACK_FORM_URL and "換成你的表單代碼" not in FEEDBACK_FORM_URL:
      st.link_button(
          "🐛 課綱勘誤／問題回報",
          FEEDBACK_FORM_URL,
          use_container_width=True,
      )


# ==============================================================================
# 三、主程式入口與整體頁面組裝流程
# ==============================================================================


def main():
  """主流程：初始化狀態 → 頂部選單 → 計算引擎 → 置頂圓餅圖 → 四大分頁 → 頁尾。"""
  init_state()
  db = get_database()

  if not db["depts"]:
    st.error("在 data/raw/ 找不到 dept_*.json 必修表檔案，請確認資料夾路徑。")
    st.stop()

  # 步驟 1：最上方身分設定列（左側主修 ＋ 右側動態雙輔）
  dept_data, active_tracks = render_header(db)

  # 尚未選完系級前，僅顯示引導提示與頁尾，不展開圓餅圖與課表
  if dept_data is None:
    st.divider()
    st.info(
        "👆 請先在上方依序選擇「入學年度 → 學院 → 系所」，即可展開你的專屬學分儀表板與修課清單。"
    )
    render_footer()
    return

  grade_label, max_grade_level = calculator.get_grade_from_admission_year(
      dept_data["year"]
  )
  sync_required_defaults(dept_data, max_grade_level)
  sync_track_states(active_tracks)

  # 步驟 2：彙整跨分頁勾選狀態，送入純 Python 計算引擎取得所有學分與警示
  checked_req_uids = set(st.session_state["checked_req_uids"])
  selected_gen_ed = [
      db["gen_ed_map"][cid]
      for cid in st.session_state["selected_gen_ed_ids"]
      if cid in db["gen_ed_map"]
  ]
  selected_electives = [
      db["elective_map"][cid]
      for cid in st.session_state["selected_elective_ids"]
      if cid in db["elective_map"]
  ]
  pe_checked_slots = [
      name
      for i, name in enumerate(calculator.PE_SLOTS)
      if i in st.session_state["checked_pe_indices"]
  ]
  track_checked_map = {
      tr["slot"]: set(
          st.session_state["checked_track_uids"].get(tr["slot"], set())
      )
      for tr in active_tracks
  }

  result = calculator.calculate_all(
      dept_data=dept_data,
      checked_req_uids=checked_req_uids,
      selected_gen_ed_courses=selected_gen_ed,
      pe_checked_slots=pe_checked_slots,
      selected_elective_courses=selected_electives,
      active_tracks=active_tracks,
      track_checked_map=track_checked_map,
      gen_ed_rules=db.get("gen_ed_rules"),
      gen_ed_domain_choices=st.session_state["gen_ed_domain_choices"],
  )

  st.divider()

  # 步驟 3：中段置頂圓餅圖儀表板與學制警示訊息
  st.markdown(STICKY_CHARTS_CSS, unsafe_allow_html=True)
  with st.container():
    st.markdown(
        '<div class="sticky-charts-anchor"></div>', unsafe_allow_html=True
    )
    render_charts_area(st.session_state["active_tab"], result)

  for msg in result["warnings"]:
    st.warning(msg)

  st.divider()

  # 步驟 4：四大功能分頁切換按鈕（總學分 / 必修 / 通識 / 選修）
  tab_cols = st.columns(4)
  for idx, (tab_key, tab_label) in enumerate(TABS):
    is_active = st.session_state["active_tab"] == tab_key
    with tab_cols[idx]:
      st.button(
          tab_label,
          key=f"nav_tab_{tab_key}",
          type="primary" if is_active else "secondary",
          on_click=_set_tab,
          args=(tab_key,),
          use_container_width=True,
      )

  st.write("")

  # 步驟 5：下方對應分頁的操作內容
  render_tab_content(
      st.session_state["active_tab"],
      db,
      dept_data,
      active_tracks,
      result,
      grade_label,
      max_grade_level,
  )

  # 步驟 6：網站底部免責聲明與回饋表單
  render_footer()


if __name__ == "__main__":
  main()