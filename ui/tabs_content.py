import pandas as pd
import streamlit as st
import re, unicodedata
from core import calculator
from core.calculator import GEN_ED_FILTER_DOMAINS, PE_SLOTS

GRADE_CN = {1: "一", 2: "二", 3: "三", 4: "四"}


def _add_item(state_key, cid):
  if cid not in st.session_state[state_key]:
    st.session_state[state_key].append(cid)


def _remove_item(state_key, cid):
  if cid in st.session_state[state_key]:
    st.session_state[state_key].remove(cid)
  if state_key == "selected_gen_ed_ids":
    st.session_state.get("gen_ed_domain_choices", {}).pop(cid, None)
    st.session_state.pop(f"ge_dom_sel_{cid}", None)


def _set_ge_domain(cid, w_key):
  st.session_state["gen_ed_domain_choices"][cid] = st.session_state[w_key]


def _toggle_req_uid(uid, w_key):
  checked_set = st.session_state["checked_req_uids"]
  if st.session_state.get(w_key, False):
    checked_set.add(uid)
  else:
    checked_set.discard(uid)


def _toggle_pe(idx, w_key):
  checked_set = st.session_state["checked_pe_indices"]
  if st.session_state.get(w_key, False):
    checked_set.add(idx)
  else:
    checked_set.discard(idx)


def _toggle_track_uid(slot, uid, w_key):
  checked_set = st.session_state["checked_track_uids"].setdefault(slot, set())
  if st.session_state.get(w_key, False):
    checked_set.add(uid)
  else:
    checked_set.discard(uid)


def _set_all_required(courses, value):
  st.session_state["checked_req_uids"] = (
      {c["uid"] for c in courses} if value else set()
  )
  for c in courses:
    w_key = f"req_cb_{c['uid']}"
    if w_key in st.session_state:
      st.session_state[w_key] = value


def _reset_by_admission_year(courses, max_grade_level):
  new_set = set()
  for c in courses:
    flag = calculator.should_precheck_required(c, max_grade_level)
    if flag:
      new_set.add(c["uid"])
    w_key = f"req_cb_{c['uid']}"
    if w_key in st.session_state:
      st.session_state[w_key] = flag
  st.session_state["checked_req_uids"] = new_set


def _render_course_checkbox(c, is_full_year=False):
  sem_str = (
      "、".join(c["recommended_semesters"])
      if c["recommended_semesters"]
      else "未註明"
  )
  year_tag = "｜全學年" if is_full_year else ""
  kind_tag = f"[{c['group_label']}] " if c.get("req_kind") == "群修" else ""
  label = f"{kind_tag}{c['name']}（{c['credits']:g} 學分{year_tag}）"
  hint = "｜".join(
      x
      for x in [f"建議學期：{sem_str}", c.get("dept_rule"), c.get("note")]
      if x
  )

  uid = c["uid"]
  w_key = f"req_cb_{uid}"
  if w_key not in st.session_state:
    st.session_state[w_key] = uid in st.session_state["checked_req_uids"]

  st.checkbox(
      label,
      key=w_key,
      on_change=_toggle_req_uid,
      args=(uid, w_key),
      help=hint or None,
  )


def render_tab_content(
    active_tab,
    db,
    dept_data,
    active_tracks,
    result,
    grade_label,
    max_grade_level,
):
  # === 分頁 1：總學分（全部修過的課彙整表）===
  if active_tab == "總學分":
    st.subheader("📋 已修課程總表")
    if result["completed_rows"]:
      df = pd.DataFrame(result["completed_rows"])
      st.dataframe(df, use_container_width=True, hide_index=True)
    else:
      st.info("目前尚未勾選或加入任何課程。")

  # === 分頁 2：必修（必修與群修皆依最早開課學期併入 大一 / 大二 / 大三 / 大四）===
  elif active_tab == "必修":
    c_title, c_btn0, c_btn1, c_btn2 = st.columns([3.4, 1.4, 1.0, 1.0])
    with c_title:
      st.subheader(f"📚 {dept_data['title']}")
      st.caption(
          f"依 **{dept_data['year']} 學年度** 入學推算（目前 {calculator.CURRENT_ACADEMIC_YEAR}-{calculator.CURRENT_SEMESTER} 為「**{grade_label}**」），"
          f"已自動預勾目前學期（含）以前的必修與群修；若有未修或未通過直接取消勾選即可。"
      )
    with c_btn0:
      st.button(
          "🔄 依入學年度重設",
          on_click=_reset_by_admission_year,
          args=(dept_data["courses"], max_grade_level),
          use_container_width=True,
      )
    with c_btn1:
      st.button(
          "全部打勾",
          on_click=_set_all_required,
          args=(dept_data["courses"], True),
          use_container_width=True,
      )
    with c_btn2:
      st.button(
          "全部取消",
          on_click=_set_all_required,
          args=(dept_data["courses"], False),
          use_container_width=True,
      )

    # 必修與群修統一依「最早開課學期」分進 大一~大四（上/下學期）
    by_grade = {g: {"上": [], "下": []} for g in (1, 2, 3, 4)}
    unassigned_courses = []

    for c in dept_data["courses"]:
      grade_num, term_label, is_full_year = (
          calculator.get_course_grade_and_term(c)
      )
      if grade_num in by_grade:
        by_grade[grade_num][term_label].append((c, is_full_year))
      else:
        unassigned_courses.append(c)

    # 同一學期內讓「必修」排在前面、「群修」緊接在後面
    for g in (1, 2, 3, 4):
      for term in ("上", "下"):
        by_grade[g][term].sort(
            key=lambda item: 0 if item[0].get("req_kind") == "必修" else 1
        )

    sub_tab_labels = ["大一", "大二", "大三", "大四"]
    if unassigned_courses:
      sub_tab_labels.append(f"未指定學期（{len(unassigned_courses)}）")

    sub_tabs = st.tabs(sub_tab_labels)

    for idx, g in enumerate((1, 2, 3, 4)):
      with sub_tabs[idx]:
        cn = GRADE_CN[g]
        fall_courses = by_grade[g]["上"]
        spring_courses = by_grade[g]["下"]

        if not fall_courses and not spring_courses:
          st.caption(f"第{cn}學年無表列必修或群修科目。")
          continue

        col_fall, col_spring = st.columns(2, gap="large")
        with col_fall:
          fall_level = (g - 1) * 2 + 1
          fall_badge = "（預設已勾）" if fall_level <= max_grade_level else ""
          st.markdown(f"##### 第{cn}學年上 {fall_badge}")
          if fall_courses:
            for c, is_fy in fall_courses:
              _render_course_checkbox(c, is_fy)
          else:
            st.caption("本學期無必修或群修科目")

        with col_spring:
          spring_level = (g - 1) * 2 + 2
          spring_badge = "（預設已勾）" if spring_level <= max_grade_level else ""
          st.markdown(f"##### 第{cn}學年下 {spring_badge}")
          if spring_courses:
            for c, is_fy in spring_courses:
              _render_course_checkbox(c, is_fy)
          else:
            st.caption("本學期無必修或群修科目")

    if unassigned_courses:
      with sub_tabs[4]:
        st.warning("以下科目在原始必修表中未標註建議修課學期。")
        cols = st.columns(2)
        for i, c in enumerate(unassigned_courses):
          with cols[i % 2]:
            _render_course_checkbox(c)

  # === 分頁 3：通識（依各領域分類輸入 ＋ 體育 4 格）===
  elif active_tab == "通識":
    st.subheader("🌍 通識課程與體育必修")

    st.markdown("**🏃 體育必修（4 學期，不計入畢業學分）**")
    pe_cols = st.columns(4)
    for i, slot_name in enumerate(PE_SLOTS):
      w_key = f"pe_cb_{i}"
      if w_key not in st.session_state:
        st.session_state[w_key] = i in st.session_state["checked_pe_indices"]
      with pe_cols[i]:
        st.checkbox(slot_name, key=w_key, on_change=_toggle_pe, args=(i, w_key))

    st.divider()

    selected_ids = st.session_state["selected_gen_ed_ids"]
    if selected_ids:
      st.markdown("**✅ 已加入通識課程**")
      choices_map = st.session_state["gen_ed_domain_choices"]

      for cid in list(selected_ids):
        c = db["gen_ed_map"].get(cid)
        if not c:
          continue

        badge = "⭐ 核心｜" if c["is_core"] else ""
        dims = "、".join(c["dimensions"])
        cross_opts = calculator.get_cross_domain_options(
            c, db.get("gen_ed_rules")
        )

        if cross_opts:
          if choices_map.get(cid) not in cross_opts:
            choices_map[cid] = cross_opts[0]
          w_key = f"ge_dom_sel_{cid}"
          if (
              w_key not in st.session_state
              or st.session_state[w_key] not in cross_opts
          ):
            st.session_state[w_key] = choices_map[cid]

          r_l, r_mid, r_r = st.columns(
              [3.8, 1.7, 1.0], vertical_alignment="center"
          )
          with r_l:
            st.write(
                f"- **{c['name']}**（{c['credits']:g} 學分｜{badge}{dims}）"
            )
          with r_mid:
            st.selectbox(
                "列入領域",
                options=cross_opts,
                key=w_key,
                on_change=_set_ge_domain,
                args=(cid, w_key),
                label_visibility="collapsed",
            )
          with r_r:
            st.button(
                "移除",
                key=f"rm_ge_{cid}",
                on_click=_remove_item,
                args=("selected_gen_ed_ids", cid),
                use_container_width=True,
            )
        else:
          r_l, r_r = st.columns([5.5, 1])
          with r_l:
            st.write(
                f"- **{c['name']}**（{c['credits']:g} 學分｜{badge}{dims}）"
            )
          with r_r:
            st.button(
                "移除",
                key=f"rm_ge_{cid}",
                on_click=_remove_item,
                args=("selected_gen_ed_ids", cid),
                use_container_width=True,
            )
      st.divider()

    domain_list = GEN_ED_FILTER_DOMAINS
    selected_domain = st.segmented_control(
        "選擇通識領域分類", options=domain_list, default=domain_list[0]
    )
    kw = (
        st.text_input(
            "關鍵字搜尋該領域課程（課名或課號前 6 碼）",
            key="ge_kw",
            placeholder="例如：心理、憲法、AI",
        )
        .strip()
        .lower()
    )

    filtered = [
        c
        for c in db["gen_ed_catalog"]
        if (not selected_domain or selected_domain in c["dimensions"])
        and (not kw or kw in c["name"].lower() or kw in c["code6"].lower())
    ]

    st.caption(
        f"「{selected_domain}」符合課程共 {len(filtered)} 門（顯示前 25 筆）"
    )
    for c in filtered[:25]:
      cid = c["id"]
      is_added = cid in selected_ids
      core_tag = "⭐ " if c["is_core"] else ""
      c_l, c_r = st.columns([5.5, 1])
      with c_l:
        st.write(
            f"{core_tag}**{c['name']}**（{c['credits']:g} 學分）— {' / '.join(c['dimensions'])}｜`{c['code6']}`"
        )
      with c_r:
        if is_added:
          st.button(
              "已加入 ✓",
              key=f"ge_btn_{cid}",
              on_click=_remove_item,
              args=("selected_gen_ed_ids", cid),
              use_container_width=True,
          )
        else:
          st.button(
              "＋ 加入",
              key=f"ge_btn_{cid}",
              on_click=_add_item,
              args=("selected_gen_ed_ids", cid),
              use_container_width=True,
          )

  # === 分頁 4：選修（雙輔專屬打勾區 ＋ 分類搜尋輸入）===
  elif active_tab == "選修":
    st.subheader("🎯 選修與雙主修／輔系")

    def _norm_course_name(name):
      s = unicodedata.normalize("NFKC", str(unicodedata.name or "")).strip()
      return re.sub(r"\((?:上|下|全|一|二|三|四)\)$", "", s).strip()
    if active_tracks:
      for tr in active_tracks:
        slot = tr["slot"]
        kind = tr["kind"]
        tdata = tr["data"]
        overlaps = next(
            (s["overlaps"] for s in result["track_stats"] if s["slot"] == slot),
            [],
        )
        with st.expander(
            f"**{kind}｜{tdata['name']}**（共 {len(tdata['courses'])} 門）",
            expanded=True,
        ):
          cols = st.columns(2)
          for idx, c in enumerate(tdata["courses"]):
            tag = " ⚠️與本系重疊" if c["name"] in overlaps else ""
            label = f"{c['name']}（{c['credits']:g} 學分）{tag}"
            uid = c["uid"]
            w_key = f"trc_cb_{slot}_{uid}"
            if w_key not in st.session_state:
              st.session_state[w_key] = uid in st.session_state[
                  "checked_track_uids"
              ].get(slot, set())
            with cols[idx % 2]:
              st.checkbox(
                  label,
                  key=w_key,
                  on_change=_toggle_track_uid,
                  args=(slot, uid, w_key),
                  help=c.get("note") or None,
              )
      st.divider()

    selected_ids = st.session_state["selected_elective_ids"]
    if selected_ids:
      st.markdown("**✅ 已加入一般選修課程**")
      for cid in list(selected_ids):
        c = db["elective_map"].get(cid)
        if not c:
          continue
        r_l, r_r = st.columns([5.5, 1])
        with r_l:
          st.write(
              f"- **{c['name']}**（{c['credits']:g} 學分｜{c['department']}｜`{c['code6']}`）"
          )
        with r_r:
          st.button(
              "移除",
              key=f"rm_el_{cid}",
              on_click=_remove_item,
              args=("selected_elective_ids", cid),
              use_container_width=True,
          )
      st.divider()

    st.markdown("**🔍 搜尋並加入全校選修課程**")
    f1, f2 = st.columns([1.8, 2.5])
    all_depts = ["全部開課單位"] + sorted(
        {c["department"] for c in db["elective_catalog"]}
    )
    with f1:
      chosen_unit = st.selectbox(
          "開課單位分類", all_depts, key="el_unit_filter"
      )
    with f2:
      kw = (
          st.text_input(
              "關鍵字搜尋（課名或課號前 6 碼）",
              key="el_kw",
              placeholder="例如：資料結構、經濟、Python",
          )
          .strip()
          .lower()
      )

    # 建立「本系必群修／雙主修／輔系」課程名稱對照表，避免在一般選修重複加入
    existing_course_source = {}
    if dept_data:
      for dc in dept_data.get("courses", []):
        cname = str(dc.get("name", "")).strip()
        if cname:
          existing_course_source[cname] = f"本系{dc.get('req_kind', '必修')}"
    for tr in active_tracks:
      tkind = tr["kind"]
      for tc in tr["data"].get("courses", []):
        cname = str(tc.get("name", "")).strip()
        if cname and cname not in existing_course_source:
          existing_course_source[cname] = tkind

    if chosen_unit != "全部開課單位" or kw:
      filtered = [
          c
          for c in db["elective_catalog"]
          if (chosen_unit == "全部開課單位" or c["department"] == chosen_unit)
          and (not kw or kw in c["name"].lower() or kw in c["code6"].lower())
      ]
      st.caption(f"符合條件共 {len(filtered)} 門（顯示前 25 筆）")
      for c in filtered[:25]:
        cid = c["id"]
        is_added = cid in selected_ids
        dup_source = existing_course_source.get(str(c["name"]).strip())
        c_l, c_r = st.columns([5.3, 1.2])
        with c_l:
          st.write(
              f"**{c['name']}**（{c['credits']:g} 學分）— {c['department']}｜`{c['code6']}`"
          )
        with c_r:
          if is_added:
            st.button(
                "移除",
                key=f"el_btn_{cid}",
                on_click=_remove_item,
                args=("selected_elective_ids", cid),
                use_container_width=True,
            )
          elif dup_source:
            st.button(
                f"已列於{dup_source}",
                key=f"el_btn_dup_{cid}",
                disabled=True,
                use_container_width=True,
            )
          else:
            st.button(
                "＋ 加入",
                key=f"el_btn_{cid}",
                on_click=_add_item,
                args=("selected_elective_ids", cid),
                use_container_width=True,
            )
    else:
      st.caption("請選擇開課單位或輸入關鍵字篩選全校選修課程。")