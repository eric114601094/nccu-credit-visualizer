import streamlit as st
from core import calculator, data_loader
from ui.charts_area import render_charts_area
from ui.header import render_header
from ui.tabs_content import render_tab_content

st.set_page_config(page_title="政大學分可視化網站", page_icon="🎓", layout="wide")

TABS = [
    ("總學分", "📊 總學分"),
    ("必修", "📚 必修"),
    ("通識", "🌍 通識"),
    ("選修", "🎯 選修"),
]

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


@st.cache_data
def get_database():
  return data_loader.load_all_data()


def init_state():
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
  st.session_state["active_tab"] = tab_key


def sync_required_defaults(dept_data, max_grade_level):
  """僅在切換入學年度或本系時，依入學年度重新初始化預設勾選的必修集合"""
  context = (dept_data["key"], max_grade_level)
  if st.session_state["last_major_context"] != context:
    st.session_state["checked_req_uids"] = {
        c["uid"]
        for c in dept_data["courses"]
        if calculator.should_precheck_required(c, max_grade_level)
    }
    for k in [k for k in st.session_state if str(k).startswith("req_cb_")]:
      del st.session_state[k]
    st.session_state["last_major_context"] = context


def sync_track_states(active_tracks):
  """管理雙主修／輔系的勾選集合，僅在該格更換科系時重置"""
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

  for old_slot in list(st.session_state["checked_track_uids"].keys()):
    if old_slot not in active_slots:
      del st.session_state["checked_track_uids"][old_slot]
      track_contexts.pop(old_slot, None)


def main():
  init_state()
  db = get_database()

  if not db["depts"]:
    st.error("在 data/raw/ 找不到 dept_*.json 必修表檔案，請確認資料夾路徑。")
    st.stop()

  # 1. 最上方：左側[入學年度/學院/系所] ＋ 右側[動態雙輔格]
  dept_data, active_tracks = render_header(db)

  # 尚未選完系級前，不顯示中下半部的圓餅圖與分頁表格
  if dept_data is None:
    st.divider()
    st.info(
        "👆 請先在上方依序選擇「入學年度 → 學院 → 系所」，即可展開你的專屬學分儀表板與修課清單。"
    )
    return

  grade_label, max_grade_level = calculator.get_grade_from_admission_year(
      dept_data["year"]
  )
  sync_required_defaults(dept_data, max_grade_level)
  sync_track_states(active_tracks)

  # 2. 從獨立保存的集合讀取勾選狀態（不受分頁切換影響）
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

  # 3. 中間：單排緊湊圓餅圖舞台（下滑時固定保持在畫面上方）
  st.markdown(STICKY_CHARTS_CSS, unsafe_allow_html=True)
  with st.container():
    st.markdown(
        '<div class="sticky-charts-anchor"></div>', unsafe_allow_html=True
    )
    render_charts_area(st.session_state["active_tab"], result)

  for msg in result["warnings"]:
    st.warning(msg)

  st.divider()

  # 4. 四個分頁圖樣按鈕（總學分 / 必修 / 通識 / 選修）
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

  # 5. 下方：對應分頁的操作內容
  render_tab_content(
      st.session_state["active_tab"],
      db,
      dept_data,
      active_tracks,
      result,
      grade_label,
      max_grade_level,
  )


if __name__ == "__main__":
  main()