import re
import streamlit as st
from core import calculator, data_loader

# 不對外招收學士班新生、僅開放雙主修之學位學程代碼
DOUBLE_MAJOR_ONLY_DEPNUMS = {
    "781",  # 781：數位內容與科技學士學位學程
    "783",  # 783：人工智慧應用學士學位學程
}


def _reset_if_invalid(key, options):
    if key in st.session_state and st.session_state[key] not in options:
        st.session_state[key] = options[0]


def _extract_depnum(item):
    """取得 3 碼系所代碼（相容 114_601、114_205_1、115_115-101、115_112-504 等格式）"""
    if not item:
        return ""
    year_str = str(item.get("year", "")).strip()
    depnum = str(item.get("depnum", "")).strip()
    if depnum and depnum != year_str:
        return depnum

    key_str = str(item.get("key", "")).strip()
    rest = re.sub(r"^\d{3}[-_]", "", key_str)
    rest = re.sub(r"^\d{3}[-_]", "", rest)
    m = re.match(r"^([0-9A-Za-z]{3})(?:$|[-_.])", rest)
    return m.group(1).strip() if m else ""


def _get_grade_num(major_year):
    """依入學年度推算目前年級（1=大一, 2=大二, ...），無效回傳 None"""
    if not major_year or major_year == "—":
        return None
    try:
        m_yr = int(str(major_year).strip())
    except ValueError:
        return None
    return calculator.CURRENT_ACADEMIC_YEAR - m_yr + 1


def _format_track_label(item, depnum_title_map):
    """將 112_504.pdf 或 112_504 這類原始檔名標籤，自動對照轉為正式系名（系碼）"""
    raw_label = str(item.get("label", "")).strip()
    depnum = _extract_depnum(item)
    is_raw_file = raw_label.lower().endswith(".pdf") or bool(
        re.fullmatch(r"\d{3}[-_][0-9A-Za-z]{3}(?:[-_][0-9A-Za-z]+)?", raw_label)
    )
    if is_raw_file and depnum in depnum_title_map:
        return f"{depnum_title_map[depnum]}（{depnum}）"
    return raw_label


def _filter_track_years(avail_years, major_year):
    """依入學年度篩選雙主修／輔系課綱年度（需晚於入學年度，如 114 入學 -> 僅 115）"""
    if not major_year or major_year == "—":
        return list(avail_years)
    try:
        m_yr = int(str(major_year).strip())
    except ValueError:
        return list(avail_years)
    return [
        y
        for y in avail_years
        if str(y).strip().isdigit() and int(str(y).strip()) > m_yr
    ]


def _is_freshman_year(major_year, all_years):
    """判斷所選入學年度目前是否仍為大一（大二起才開始雙主修／輔系）"""
    grade_num = _get_grade_num(major_year)
    if grade_num is None:
        return False
    if grade_num <= 1:
        return True
    return len(_filter_track_years(all_years, major_year)) == 0


def _is_valid_track_item(item, track_kind, home_depnum, picked_depnums):
    """過濾不合規定的雙主修／輔系選項"""
    depnum = _extract_depnum(item)
    if home_depnum and depnum == home_depnum:
        return False
    if track_kind != "雙主修" and depnum in DOUBLE_MAJOR_ONLY_DEPNUMS:
        return False
    if depnum and depnum in picked_depnums:
        return False
    return True


def render_header(db):
    """
    頂部列：
    - 左側：入學年度 | 學院 | 學系（傳院大一大二預選不分系；法學院／資訊學院等單一學系自動預選）
    - 右側：動態雙輔格（雙/輔 | 年度 | 學院 | 學系），最多 1 雙 2 輔
    """
    left_col, right_col = st.columns([4.3, 5.7], gap="large")

    depnum_title_map = {}
    for d in db["depts"].values():
        dn = _extract_depnum(d)
        title = str(d.get("title", "")).strip()
        if (
            dn
            and title
            and not title.lower().endswith(".pdf")
            and dn not in depnum_title_map
        ):
            depnum_title_map[dn] = title

    # === 左側：主修 ===
    dept_data = None
    auto_select_note = None

    with left_col:
        st.caption("主修設定")
        c_y, c_col, c_dept = st.columns([1.0, 1.4, 1.8])

        year_opts = ["—"] + db["dept_years"]
        _reset_if_invalid("major_year", year_opts)
        with c_y:
            major_year = st.selectbox("入學年度", year_opts, key="major_year")

        if major_year == "—":
            st.session_state["last_auto_major_context"] = None
            with c_col:
                st.selectbox("學院", ["—"], key="major_college_empty", disabled=True)
            with c_dept:
                st.selectbox("系所", ["—"], key="major_dept_empty", disabled=True)
        else:
            year_depts = [
                d
                for d in db["depts"].values()
                if d["year"] == major_year
                and _extract_depnum(d) not in DOUBLE_MAJOR_ONLY_DEPNUMS
            ]
            colleges = ["—"] + data_loader.sort_colleges(
                {d["college"] for d in year_depts}
            )
            _reset_if_invalid("major_college", colleges)
            with c_col:
                major_college = st.selectbox("學院", colleges, key="major_college")

            if major_college == "—":
                st.session_state["last_auto_major_context"] = None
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

                # 偵測特定（年度, 學院）自動預選（僅在切換年度或學院時觸發，保留手動切換空間）
                auto_ctx = (major_year, major_college)
                grade_num = _get_grade_num(major_year)
                if st.session_state.get("last_auto_major_context") != auto_ctx:
                    st.session_state["last_auto_major_context"] = auto_ctx
                    target_depnum = None
                    if major_college == "傳播學院" and grade_num in (1, 2):
                        target_depnum = "405"
                    elif major_college == "法學院":
                        target_depnum = "601"

                    if target_depnum:
                        matched = next(
                            (
                                d["label"]
                                for d in col_depts
                                if _extract_depnum(d) == target_depnum
                            ),
                            None,
                        )
                        if matched:
                            st.session_state["major_dept"] = matched
                    elif len(col_depts) == 1:
                        # 該學院僅設單一學系（如資訊學院 -> 資訊科學系），自動填入
                        st.session_state["major_dept"] = col_depts[0]["label"]

                with c_dept:
                    major_dept_label = st.selectbox(
                        "系所", dept_labels, key="major_dept"
                    )

                if major_dept_label != "—":
                    dept_data = db["depts"][dept_label_map[major_dept_label]]
                    cur_dn = _extract_depnum(dept_data)
                    if (
                        major_college == "傳播學院"
                        and cur_dn == "405"
                        and grade_num in (1, 2)
                    ):
                        auto_select_note = (
                            f"💡 傳播學院大{'一' if grade_num == 1 else '二'}為不分系，"
                            f"已自動預選「{major_dept_label}」（亦可手動切換分流學系）。"
                        )
                    elif len(col_depts) == 1:
                        auto_select_note = (
                            f"💡 {major_college}學士班僅設單一學系，已自動預選「{major_dept_label}」。"
                        )

        if auto_select_note:
            st.caption(auto_select_note)

    major_depnum = _extract_depnum(dept_data)

    # === 右側：動態雙輔設定（最多 1 雙 2 輔）===
    active_tracks = []
    selected_depnums = set()

    with right_col:
        st.caption("雙主修／輔系設定（最多 1 雙 2 輔，填完自動新增下一排）")

        all_avail_years = list(db.get("dept_years", [])) + list(
            db.get("minor_years", [])
        )
        if _is_freshman_year(major_year, all_avail_years):
            for s in range(3):
                for prefix in ("tr_kind", "tr_year", "tr_col", "tr_dept"):
                    if f"{prefix}_{s}" in st.session_state:
                        st.session_state[f"{prefix}_{s}"] = "—"

            r1, r2, r3, r4 = st.columns([1.0, 1.0, 1.3, 1.7])
            with r1:
                st.selectbox("雙/輔", ["—"], key="tr_kind_0_locked", disabled=True)
            with r2:
                st.selectbox("年度", ["—"], key="tr_year_0_locked", disabled=True)
            with r3:
                st.selectbox("學院", ["—"], key="tr_col_0_locked", disabled=True)
            with r4:
                st.selectbox("學系", ["—"], key="tr_dept_0_locked", disabled=True)

            st.caption(f"💡 {major_year} 學年度入學（目前大一）至少大二才開始雙輔。")
            return dept_data, active_tracks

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
                kind = st.selectbox(
                    "雙/輔", kind_options, key=k_kind, label_visibility=label_vis
                )

            if kind == "—":
                with r2:
                    st.selectbox(
                        "年度",
                        ["—"],
                        key=f"{k_year}_empty",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                with r3:
                    st.selectbox(
                        "學院",
                        ["—"],
                        key=f"{k_col}_empty",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                with r4:
                    st.selectbox(
                        "學系",
                        ["—"],
                        key=f"{k_dept}_empty",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                break

            pool = db["depts"] if kind == "雙主修" else db["minors"]
            avail_years = db["dept_years"] if kind == "雙主修" else db["minor_years"]

            if not avail_years:
                st.warning(f"尚未載入{kind}資料")
                break

            valid_years = _filter_track_years(avail_years, major_year)
            if not valid_years:
                if k_year in st.session_state:
                    st.session_state[k_year] = "—"
                with r2:
                    st.selectbox(
                        "年度",
                        ["—"],
                        key=f"{k_year}_none",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                with r3:
                    st.selectbox(
                        "學院",
                        ["—"],
                        key=f"{k_col}_none",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                with r4:
                    st.selectbox(
                        "學系",
                        ["—"],
                        key=f"{k_dept}_none",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                st.caption(
                    f"💡 {major_year} 學年度入學（目前大一）至少大二才開始雙輔。"
                )
                break

            year_opts = ["—"] + valid_years
            _reset_if_invalid(k_year, year_opts)
            with r2:
                tyear = st.selectbox(
                    "年度", year_opts, key=k_year, label_visibility=label_vis
                )

            if tyear == "—":
                with r3:
                    st.selectbox(
                        "學院",
                        ["—"],
                        key=f"{k_col}_wait",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                with r4:
                    st.selectbox(
                        "學系",
                        ["—"],
                        key=f"{k_dept}_wait",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                break

            year_items = [
                x
                for x in pool.values()
                if x["year"] == tyear
                and _is_valid_track_item(x, kind, major_depnum, selected_depnums)
            ]
            col_opts = ["—"] + data_loader.sort_colleges(
                {x["college"] for x in year_items}
            )
            _reset_if_invalid(k_col, col_opts)
            with r3:
                tcol = st.selectbox(
                    "學院", col_opts, key=k_col, label_visibility=label_vis
                )

            if tcol == "—":
                with r4:
                    st.selectbox(
                        "學系",
                        ["—"],
                        key=f"{k_dept}_wait",
                        disabled=True,
                        label_visibility=label_vis,
                    )
                break

            col_items = sorted(
                [x for x in year_items if x["college"] == tcol],
                key=lambda x: x["key"],
            )
            item_map = {}
            for x in col_items:
                clean_lbl = _format_track_label(x, depnum_title_map)
                if clean_lbl not in item_map:
                    item_map[clean_lbl] = x["key"]

            dept_opts = ["—"] + list(item_map.keys())
            _reset_if_invalid(k_dept, dept_opts)
            with r4:
                tdept_label = st.selectbox(
                    "學系", dept_opts, key=k_dept, label_visibility=label_vis
                )

            if tdept_label == "—":
                break

            chosen_item = pool[item_map[tdept_label]]
            active_tracks.append({
                "slot": slot,
                "kind": kind,
                "data": chosen_item,
            })
            chosen_dn = _extract_depnum(chosen_item)
            if chosen_dn:
                selected_depnums.add(chosen_dn)

            if kind == "雙主修":
                dm_used += 1
            else:
                minor_used += 1

    return dept_data, active_tracks