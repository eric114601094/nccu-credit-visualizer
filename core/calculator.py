import re

# 目前學期基準（換新學期時只要改這兩個數字）
CURRENT_ACADEMIC_YEAR = 115
CURRENT_SEMESTER = 1  # 1 = 上學期, 2 = 下學期

SEMESTER_ORDER = {
    "1-1": 1,
    "1-2": 2,
    "2-1": 3,
    "2-2": 4,
    "3-1": 5,
    "3-2": 6,
    "4-1": 7,
    "4-2": 8,
}

SEMESTER_DISPLAY_NAMES = {
    "1-1": "第一學年上",
    "1-2": "第一學年下",
    "2-1": "第二學年上",
    "2-2": "第二學年下",
    "3-1": "第三學年上",
    "3-2": "第三學年下",
    "4-1": "第四學年上",
    "4-2": "第四學年下",
}

LEVEL_TO_GRADE_LABEL = {
    1: "大一上",
    2: "大一下",
    3: "大二上",
    4: "大二下",
    5: "大三上",
    6: "大三下",
    7: "大四上",
    8: "大四下（含延畢）",
}

PE_SLOTS = ["體育（一）", "體育（二）", "體育（三）", "體育（四）"]

# 各通識領域小圓餅圖的參考目標學分
DEFAULT_GEN_ED_RULES = {
    "total_cap": 28.0,
    "core_min_count": 2,
    "core_eligible_domains": ["人文通識", "社會通識", "自然通識"],
    "domains": {
        "中文通識": {"short": "中文", "min": 3.0, "max": 6.0},
        "外文通識": {"short": "外文", "min": 6.0, "max": 6.0},
        "人文通識": {"short": "人文", "min": 3.0, "max": 7.0},
        "社會通識": {"short": "社會", "min": 3.0, "max": 7.0},
        "自然通識": {"short": "自然", "min": 3.0, "max": 7.0},
        "資訊通識": {"short": "資訊", "min": 2.0, "max": 3.0},
        "書院通識": {"short": "書院", "min": 0.0, "max": 3.0},
    },
    "info_exempt_keywords": [
        "統計",
        "資訊管理",
        "土地測量與資訊",
        "應用數學",
        "資訊科學",
    ],
}

# 供通識分頁搜尋篩選列使用（保留「跨領域通識」方便找課）
GEN_ED_FILTER_DOMAINS = [
    "中文通識",
    "外文通識",
    "人文通識",
    "社會通識",
    "自然通識",
    "資訊通識",
    "書院通識",
    "跨領域通識",
]

# 若想把「核心通識課程本身學分」也排除在 28 通識與 128 總學分之外，請改為 True
EXCLUDE_CORE_CREDITS_FROM_TOTAL = False



def is_military_course(name, department=""):
  """判斷是否為全民國防教育軍事訓練／軍訓類課程"""
  text = f"{name} {department}"
  return any(kw in text for kw in ("全民國防", "軍事訓練", "軍訓"))


def get_cross_domain_options(course, gen_ed_rules=None):
  """
  若課程為跨領域通識（或同時具備多個官方領域標籤），回傳可選擇採計的領域清單；
  若為單一領域通識，回傳空清單 []。
  """
  rules = gen_ed_rules or DEFAULT_GEN_ED_RULES
  domain_cfg = rules.get("domains", DEFAULT_GEN_ED_RULES["domains"])
  dims = course.get("dimensions", []) or []

  official_dims = [d for d in dims if d in domain_cfg]
  is_cross = "跨領域通識" in dims

  if len(official_dims) >= 2:
    return official_dims
  if is_cross:
    fallback = ["人文通識", "社會通識", "自然通識", "資訊通識"]
    return [d for d in fallback if d in domain_cfg]
  return []

def get_grade_from_admission_year(
    admission_year,
    current_year=CURRENT_ACADEMIC_YEAR,
    current_semester=CURRENT_SEMESTER,
):
  """依入學年度推算目前年級標籤與預勾層級 (1~8)"""
  try:
    yr = int(str(admission_year).strip())
  except (TypeError, ValueError):
    return "大二上", 3

  grade_num = current_year - yr + 1
  level = (grade_num - 1) * 2 + current_semester

  if level <= 0:
    return "尚未入學", 0
  if level > 8:
    level = 8

  return LEVEL_TO_GRADE_LABEL[level], level


def get_course_semester_group(course):
  """依建議修課學期回傳 (排序值, 中文分組名稱)，例如 (1, '第一學年上')"""
  sems = course.get("recommended_semesters", [])
  valid = [s for s in sems if s in SEMESTER_ORDER]
  if not valid:
    return 99, "未指定學期／其他"
  first_sem = min(valid, key=lambda s: SEMESTER_ORDER[s])
  return SEMESTER_ORDER[first_sem], SEMESTER_DISPLAY_NAMES[first_sem]

def get_course_grade_and_term(course):
  """回傳 (年級 1~4, '上'或'下', 是否全學年)；無效學期回傳 (None, None, False)"""
  sems = [str(s).strip() for s in course.get("recommended_semesters", [])]
  valid = [s for s in sems if s in SEMESTER_ORDER]
  if not valid:
    return None, None, False
  first_sem = min(valid, key=lambda s: SEMESTER_ORDER[s])
  grade_str, term_str = first_sem.split("-")
  grade_num = int(grade_str)
  term_label = "上" if term_str == "1" else "下"
  is_full_year = f"{grade_num}-1" in valid and f"{grade_num}-2" in valid
  return grade_num, term_label, is_full_year


def should_precheck_required(course, max_level):
  """必修與群修皆依最早建議修課學期與目前層級決定是否預設打勾"""
  if max_level <= 0:
    return False
  sems = course.get("recommended_semesters", [])
  levels = [SEMESTER_ORDER[s] for s in sems if s in SEMESTER_ORDER]
  return bool(levels) and min(levels) <= max_level

CN_NUM_MAP = {
    "零": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}


def _parse_cn_or_int(token):
    token = str(token).strip()
    if not token:
        return None
    if token.isdigit():
        return int(token)
    if token in CN_NUM_MAP:
        return CN_NUM_MAP[token]
    if token.startswith("十") and len(token) == 2 and token[1] in CN_NUM_MAP:
        return 10 + CN_NUM_MAP[token[1]]
    if token.endswith("十") and len(token) == 2 and token[0] in CN_NUM_MAP:
        return CN_NUM_MAP[token[0]] * 10
    if len(token) == 3 and token[1] == "十" and token[0] in CN_NUM_MAP and token[2] in CN_NUM_MAP:
        return CN_NUM_MAP[token[0]] * 10 + CN_NUM_MAP[token[2]]
    return None


def _match_unit_and_target(text):
    """從單段規則文字解析 ('學分' 或 '門', 目標數值)，找不到回傳 None"""
    if not text:
        return None

    # 1. 優先比對明確標示的學分數（避免誤判「三軌三選二/共15學分」「共修習三門課9學分」）
    m_cred = re.search(
        r"(?:至少|須|應|需|任選|選修|修習|修畢|修滿|選|共)[^。\n\d]{0,10}(\d+(?:\.\d+)?)\s*學分",
        text,
    )
    if m_cred:
        return "學分", float(m_cred.group(1))

    # 2. 比對明確標示的門數／科數（支援中文數字，如：應至少修習3門、至少修一門、選一門課）
    m_cnt = re.search(
        r"(?:至少|須|應|需|任選|選修|修習|修畢|修滿|選)\s*(?:修習|修畢|修滿|修|選)?\s*([0-9一二兩三四五六七八九十]+)\s*[門科種]",
        text,
    )
    if m_cnt:
        val = _parse_cn_or_int(m_cnt.group(1))
        if val is not None:
            return "門", float(val)

    # 3. 比對「N選M / N科選M」簡寫（如：10科選7、群A四選二、三選一、9選3）
    m_pick = re.search(
        r"(?<!軌)([0-9一二兩三四五六七八九十]+)\s*(?:門課|門|科)?\s*選\s*([0-9一二兩三四五六七八九十]+)(?!\s*學群)",
        text,
    )
    if m_pick:
        val = _parse_cn_or_int(m_pick.group(2))
        if val is not None:
            return "門", float(val)

    return None


def estimate_group_rule(gname, courses, group_rules_text=""):
    """回傳 (單位 '門'或'學分', 目標數值)"""
    # 1. 優先從該群課程自身的備註與認定方式解析
    for c in courses:
        for field in (c.get("note", ""), c.get("dept_rule", "")):
            res = _match_unit_and_target(field)
            if res:
                return res

    # 2. 其次從全系「群修條件說明」中鎖定該群名稱後的說明段落
    if group_rules_text:
        m_seg = re.search(rf"{re.escape(gname)}[^。\n]{{0,35}}", group_rules_text)
        if m_seg:
            res = _match_unit_and_target(m_seg.group(0))
            if res:
                return res

    return "學分", sum(c.get("credits", 0.0) for c in courses)


def calculate_all(
    dept_data,
    checked_req_uids,
    selected_gen_ed_courses,
    pe_checked_slots,
    selected_elective_courses,
    active_tracks,
    track_checked_map,
    total_grad_target=128.0,
    gen_ed_cap=28.0,
    gen_ed_rules=None,
    gen_ed_domain_choices=None,
):
  """純 Python 計算引擎：回傳全部圓餅圖數值、小點狀態、總課表與提醒"""
  warnings = []
  completed_rows = []

  # 1. 本系必修（拆出『必修』與各『群修』領域）
  fixed_req_courses = []
  group_courses_map = {}

  for c in dept_data["courses"]:
    if c["req_kind"] == "必修":
      fixed_req_courses.append(c)
    else:
      group_courses_map.setdefault(c["group_label"], []).append(c)

  fixed_req_earned = 0.0
  fixed_req_target = sum(c["credits"] for c in fixed_req_courses)
  checked_req_names = set()

  for c in fixed_req_courses:
    if c["uid"] in checked_req_uids:
      fixed_req_earned += c["credits"]
      checked_req_names.add(c["name"])
      completed_rows.append({
          "大類": "必修",
          "細項": "必修",
          "科目名稱": c["name"],
          "學分": c["credits"],
          "備註": "/".join(c.get("recommended_semesters", [])),
      })

  group_stats = []
  total_group_earned = 0.0
  total_group_target = 0.0

  for gname, gcourses in sorted(group_courses_map.items(), key=lambda x: x[0]):
    g_earned_credits = 0.0
    g_earned_count = 0
    unit, g_target = estimate_group_rule(gname, gcourses, dept_data.get("group_rules_text", ""))

    for c in gcourses:
      if c["uid"] in checked_req_uids:
        g_earned_credits += c["credits"]
        g_earned_count += 1
        checked_req_names.add(c["name"])
        completed_rows.append({
            "大類": "必修",
            "細項": gname,
            "科目名稱": c["name"],
            "學分": c["credits"],
            "備註": c.get("dept_rule", ""),
        })

    total_group_earned += g_earned_credits
    total_group_target += g_target if unit == "學分" else 0.0
    group_stats.append({
        "label": f"{gname}（門）" if unit == "門" else gname,
        "earned": float(g_earned_count) if unit == "門" else g_earned_credits,
        "target": g_target,
    })

  req_earned = fixed_req_earned + total_group_earned
  # 優先使用官方「規定必修」學分（例如法律系 49）；若無才退回加總
  official_req = dept_data.get("required_credits")
  req_target = float(official_req) if official_req is not None else (fixed_req_target + total_group_target)

  # 優先使用官方「本系最低畢業總學分數」（預設 128）
  official_grad = dept_data.get("min_graduation_credits")
  if official_grad:
    total_grad_target = float(official_grad)

  # 2. 通識（依官方架構表 7 大領域上下限 + 2 不同領域核通點 + 4 體育點）
  rules = gen_ed_rules or DEFAULT_GEN_ED_RULES
  gen_ed_cap = float(rules.get("total_cap", gen_ed_cap))
  domain_cfg = rules.get("domains", DEFAULT_GEN_ED_RULES["domains"])
  core_eligible = set(rules.get("core_eligible_domains", ["人文通識", "社會通識", "自然通識"]))

  dept_identity = f"{dept_data.get('name', '')} {dept_data.get('title', '')}"
  is_info_exempt = any(kw in dept_identity for kw in rules.get("info_exempt_keywords", []))

  domain_earned = {d: 0.0 for d in domain_cfg}
  unclassified_gen_ed = 0.0
  raw_gen_ed = 0.0

  core_courses_eligible = []
  core_domains_covered = set()

  domain_choices = gen_ed_domain_choices or {}

  for c in selected_gen_ed_courses:
    cred = float(c["credits"])
    is_core = bool(c.get("is_core"))
    dims = [d for d in c.get("dimensions", []) if d != "核心通識"]
    official_dims = [d for d in dims if d in domain_cfg]
    cross_opts = get_cross_domain_options(c, rules)

    counts_in_28 = not (EXCLUDE_CORE_CREDITS_FROM_TOTAL and is_core)
    assigned_domain = None

    if counts_in_28:
      raw_gen_ed += cred
      chosen = domain_choices.get(c.get("id"))
      if cross_opts:
        assigned_domain = chosen if chosen in cross_opts else cross_opts[0]
        domain_earned[assigned_domain] += cred
      elif official_dims:
        assigned_domain = official_dims[0]
        domain_earned[assigned_domain] += cred
      else:
        unclassified_gen_ed += cred

    # 註 1：核通須屬於人文、社會、自然領域（若為跨領域核通，依使用者選擇列入的領域判斷）
    if is_core:
      if assigned_domain and assigned_domain in core_eligible:
        c_core_dims = [assigned_domain]
      else:
        c_core_dims = [d for d in official_dims if d in core_eligible]
      if c_core_dims:
        core_courses_eligible.append(c)
        core_domains_covered.update(c_core_dims)

    dim_display = "、".join(c.get("dimensions", [])) or "一般通識"
    note_parts = []
    if is_core:
      note_parts.append("⭐ 核心通識")
    if assigned_domain and cross_opts:
      note_parts.append(f"列入{domain_cfg[assigned_domain]['short']}通識")
    elif c.get("code6"):
      note_parts.append(c["code6"])

    completed_rows.append({
        "大類": "通識",
        "細項": dim_display,
        "科目名稱": c["name"],
        "學分": cred if counts_in_28 else 0.0,
        "備註": "｜".join(note_parts),
    })

  # 註 3：先套用各領域採計上限，再加總套用 28 學分總上限
  gen_ed_after_domain_caps = unclassified_gen_ed
  gen_ed_domain_stats = []

  for d, cfg in domain_cfg.items():
    earned_d = domain_earned[d]
    short_name = cfg.get("short", d.replace("通識", ""))

    if d == "資訊通識" and is_info_exempt:
      if earned_d > 0:
        warnings.append(f"【免修資訊通識】{dept_data['name']}免修資訊通識，已修之 {earned_d:g} 學分請確認是否改採計為其他一般通識。")
      gen_ed_domain_stats.append({
          "label": f"{short_name}（免修）",
          "full_label": d,
          "earned": earned_d,
          "target": 0.0,
      })
      continue

    d_min = float(cfg["min"])
    d_max = float(cfg["max"])
    counted_d = min(earned_d, d_max)
    gen_ed_after_domain_caps += counted_d

    if earned_d > d_max:
      warnings.append(
          f"【{d}超修提醒】實修 {earned_d:g} 學分，超過該領域上限 {d_max:g} 學分，超出之 {earned_d - d_max:g} 學分不計入畢業學分。"
      )

    range_str = f"{d_min:g}" if d_min == d_max else f"{d_min:g}-{d_max:g}"
    # 書院通識下限為 0，圖表分母改顯示上限 3（較直覺）；其餘以最低應修學分為達標分母
    chart_target = d_max if d_min == 0 else d_min
    gen_ed_domain_stats.append({
        "label": f"{short_name}（{range_str}）",
        "full_label": d,
        "earned": counted_d,
        "target": chart_target,
    })

  gen_ed_counted = min(gen_ed_after_domain_caps, gen_ed_cap)
  if gen_ed_after_domain_caps > gen_ed_cap:
    warnings.append(
        f"通識各領域採計加總 {gen_ed_after_domain_caps:g} 學分，超過 28 學分總上限之 {gen_ed_after_domain_caps - gen_ed_cap:g} 學分不計入總學分。"
    )

  # 核通點數（必須為人文／社會／自然至少 2 門不同領域）
  if len(core_courses_eligible) >= 2 and len(core_domains_covered) < 2:
    core_count = 1
    covered_str = "、".join(core_domains_covered)
    warnings.append(
        f"【核心通識領域提醒】已修 {len(core_courses_eligible)} 門核心通識，但皆屬於「{covered_str}」；"
        f"依規定須於人文、社會、自然領域至少修讀 2 門「不同領域」核心通識。"
    )
  else:
    core_count = min(len(core_courses_eligible), len(core_domains_covered))

  pe_count = len(pe_checked_slots)
  for pe_name in pe_checked_slots:
    completed_rows.append({
        "大類": "體育（不計學分）",
        "細項": "體育必修",
        "科目名稱": pe_name,
        "學分": 0.0,
        "備註": "畢業門檻檢核",
    })
  # 3. 雙主修／輔系（最多 1 雙 2 輔）
  track_stats = []
  tracks_non_overlap_credits = 0.0

  for tr in active_tracks:
    slot_id = tr["slot"]
    kind = tr["kind"]
    tdata = tr["data"]
    checked_uids = track_checked_map.get(slot_id, set())
    target = 40.0 if kind == "雙主修" else float(tdata.get("min_credits", 20.0))

    earned = 0.0
    overlaps = []
    for c in tdata["courses"]:
      if c["uid"] in checked_uids:
        cred = c["credits"]
        earned += cred
        is_overlap = c["name"] in checked_req_names
        if is_overlap:
          overlaps.append(c["name"])
        else:
          tracks_non_overlap_credits += cred

        completed_rows.append({
            "大類": f"選修（{kind}）",
            "細項": tdata["name"],
            "科目名稱": c["name"],
            "學分": 0.0 if is_overlap else cred,
            "備註": "⚠️與本系重疊（總學分不重複計）" if is_overlap else "",
        })

    if overlaps:
      warnings.append(
          f"【{kind}－{tdata['name']} 撞課提醒】與本系已修必修重疊：{', '.join(overlaps)}。"
          f"總學分已自動防重複加計，請確認扣除重疊後是否仍達 {target:g} 學分下限。"
      )

    track_stats.append({
        "slot": slot_id,
        "kind": kind,
        "label": f"{kind}｜{tdata['name']}",
        "earned": earned,
        "target": target,
        "overlaps": overlaps,
    })

  # 4. 一般選修 ＋ 選修總目標（100 - 必修總學分）
  free_elective_earned = 0.0
  for c in selected_elective_courses:
    if is_military_course(c.get("name", ""), c.get("department", "")):
      warnings.append(
          f"【全民國防不計學分】「{c['name']}」屬全民國防教育軍事訓練課程，依規定不納入選修與畢業學分。"
      )
      completed_rows.append({
          "大類": "全民國防（不計學分）",
          "細項": c.get("department", "軍訓室"),
          "科目名稱": c["name"],
          "學分": 0.0,
          "備註": "依規定不納入畢業學分",
      })
      continue

    cred = float(c["credits"])
    free_elective_earned += cred
    completed_rows.append({
        "大類": "選修",
        "細項": c.get("department", "一般選修"),
        "科目名稱": c["name"],
        "學分": cred,
        "備註": c.get("code6", ""),
    })

  elective_earned = free_elective_earned + tracks_non_overlap_credits
  elective_target = max(0.0, (total_grad_target - gen_ed_cap) - req_target)

  # 5. 總學分結算
  total_earned = req_earned + gen_ed_counted + elective_earned

  return {
      "total_earned": total_earned,
      "total_target": total_grad_target,
      "req_earned": req_earned,
      "req_target": req_target,
      "fixed_req_earned": fixed_req_earned,
      "fixed_req_target": fixed_req_target,
      "group_stats": group_stats,
      "elective_earned": elective_earned,
      "elective_target": elective_target,
      "gen_ed_raw": raw_gen_ed,
      "gen_ed_counted": gen_ed_counted,
      "gen_ed_target": gen_ed_cap,
      "gen_ed_domain_stats": gen_ed_domain_stats,
      "core_count": core_count,
      "pe_count": pe_count,
      "track_stats": track_stats,
      "completed_rows": completed_rows,
      "warnings": warnings,
  }