import streamlit as st
from core import data_loader


def _reset_if_invalid(key, options):
  if key in st.session_state and st.session_state[key] not in options:
    st.session_state[key] = options[0]


def render_header(db):
  """
  頂部列：
  - 左側：入學年度 | 學院 | 學系（預設皆為 "—"，需手動依序選擇）
  - 右側：動態雙輔格（雙/輔 | 年度 | 學院 | 學系），最多 1 雙 2 輔
  """
  left_col, right_col = st.columns([4.3, 5.7], gap="large")

  # === 左側：主修（預設為空，依序解鎖）===
  dept_data = None
  with left_col:
    st.caption("主修設定")
    c_y, c_col, c_dept = st.columns([1.0, 1.4, 1.8])

    year_opts = ["—"] + db["dept_years"]
    _reset_if_invalid("major_year", year_opts)
    with c_y:
      major_year = st.selectbox("入學年度", year_opts, key="major_year")

    if major_year == "—":
      with c_col:
        st.selectbox("學院", ["—"], key="major_college_empty", disabled=True)
      with c_dept:
        st.selectbox("系所", ["—"], key="major_dept_empty", disabled=True)
    else:
      year_depts = [d for d in db["depts"].values() if d["year"] == major_year]
      colleges = ["—"] + data_loader.sort_colleges({d["college"] for d in year_depts})
      _reset_if_invalid("major_college", colleges)
      with c_col:
        major_college = st.selectbox("學院", colleges, key="major_college")

      if major_college == "—":
        with c_dept:
          st.selectbox("系所", ["—"], key="major_dept_wait", disabled=True)
      else:
        col_depts = sorted(
            [d for d in year_depts if d["college"] == major_college],
            key=lambda x: x["key"],
        )
        dept_label_map = {d["label"]: d["key"] for d in col_depts}
        dept_labels = ["—"] + list(dept_label_map.keys())
        _reset_if_invalid("major_dept", dept_labels)
        with c_dept:
          major_dept_label = st.selectbox("系所", dept_labels, key="major_dept")

        if major_dept_label != "—":
          dept_data = db["depts"][dept_label_map[major_dept_label]]

  # === 右側：動態雙輔設定（最多 1 雙 2 輔）===
  active_tracks = []
  with right_col:
    st.caption("雙主修／輔系設定（最多 1 雙 2 輔，填完自動新增下一排）")

    dm_used = 0
    minor_used = 0

    for slot in range(3):
      kind_options = ["—"]
      if dm_used < 1:
        kind_options.append("雙主修")
      if minor_used < 2:
        kind_options.append("輔系")

      if len(kind_options) == 1:
        break

      k_kind = f"tr_kind_{slot}"
      k_year = f"tr_year_{slot}"
      k_col = f"tr_col_{slot}"
      k_dept = f"tr_dept_{slot}"

      _reset_if_invalid(k_kind, kind_options)

      r1, r2, r3, r4 = st.columns([1.0, 1.0, 1.3, 1.7])
      label_vis = "visible" if slot == 0 else "collapsed"

      with r1:
        kind = st.selectbox("雙/輔", kind_options, key=k_kind, label_visibility=label_vis)

      if kind == "—":
        with r2:
          st.selectbox("年度", ["—"], key=f"{k_year}_empty", disabled=True, label_visibility=label_vis)
        with r3:
          st.selectbox("學院", ["—"], key=f"{k_col}_empty", disabled=True, label_visibility=label_vis)
        with r4:
          st.selectbox("學系", ["—"], key=f"{k_dept}_empty", disabled=True, label_visibility=label_vis)
        break

      pool = db["depts"] if kind == "雙主修" else db["minors"]
      avail_years = db["dept_years"] if kind == "雙主修" else db["minor_years"]

      if not avail_years:
        st.warning(f"尚未載入{kind}資料")
        break

      year_opts = ["—"] + avail_years
      _reset_if_invalid(k_year, year_opts)
      with r2:
        tyear = st.selectbox("年度", year_opts, key=k_year, label_visibility=label_vis)

      if tyear == "—":
        with r3:
          st.selectbox("學院", ["—"], key=f"{k_col}_wait", disabled=True, label_visibility=label_vis)
        with r4:
          st.selectbox("學系", ["—"], key=f"{k_dept}_wait", disabled=True, label_visibility=label_vis)
        break

      year_items = [x for x in pool.values() if x["year"] == tyear]
      col_opts = ["—"] + data_loader.sort_colleges({x["college"] for x in year_items})
      _reset_if_invalid(k_col, col_opts)
      with r3:
        tcol = st.selectbox("學院", col_opts, key=k_col, label_visibility=label_vis)

      if tcol == "—":
        with r4:
          st.selectbox("學系", ["—"], key=f"{k_dept}_wait", disabled=True, label_visibility=label_vis)
        break

      col_items = sorted([x for x in year_items if x["college"] == tcol], key=lambda x: x["key"])
      item_map = {x["label"]: x["key"] for x in col_items}
      dept_opts = ["—"] + list(item_map.keys())
      _reset_if_invalid(k_dept, dept_opts)
      with r4:
        tdept_label = st.selectbox("學系", dept_opts, key=k_dept, label_visibility=label_vis)

      if tdept_label == "—":
        break

      active_tracks.append({
          "slot": slot,
          "kind": kind,
          "data": pool[item_map[tdept_label]],
      })
      if kind == "雙主修":
        dm_used += 1
      else:
        minor_used += 1

  return dept_data, active_tracks