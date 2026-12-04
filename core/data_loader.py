import glob
import json
import os
import re
import unicodedata

def parse_float(val, default=0.0):
  """將字串或數字安全轉成 float（空值或非數字時回傳預設值）"""
  try:
    text = str(val).strip()
    return float(text) if text else default
  except (TypeError, ValueError):
    return default

# 政大常見學院關鍵字與系碼首碼推斷（找不到時歸入「其他學院」）
COLLEGE_KEYWORDS = [
    ("文學院", ("中文", "中國文學", "歷史", "哲學")),
    ("教育學院", ("教育", "幼兒", "華語文教學")),
    ("社會科學學院", ("政治", "社會", "財政", "公共行政", "公行", "地政", "經濟", "民族")),
    ("商學院", ("國際經營", "國貿", "金融", "會計", "統計", "企業管理", "企管", "資訊管理", "資管", "財務管理", "財管", "風險管理", "風管", "商院")),
    ("傳播學院", ("新聞", "廣告", "廣播電視", "廣電", "傳播")),
    ("外國語文學院", ("英國", "英文", "阿拉伯", "阿語", "斯拉夫", "斯語", "俄文", "日本", "日文", "韓國", "韓文", "土耳其", "土文", "歐洲", "歐文", "東南亞")),
    ("法學院", ("法律", "法學")),
    ("理學院", ("應用數學", "應數", "心理", "神經科學")),
    ("資訊學院", ("資訊科學", "資科", "數位內容", "人工智慧")),
    ("國際事務學院", ("外交", "東亞", "國際事務")),
    ("創新國際學院", ("創新國際", "全英語", "全球傳播")),
    ("X實驗學院", ("X實驗", "實驗")),
]

DEPNUM_PREFIX_COLLEGE = {
    "1": "文學院",
    "2": "社會科學學院",
    "3": "商學院",
    "4": "傳播學院",
    "5": "外國語文學院",
    "6": "法學院",
    "7": "理學院",
    "8": "國際事務學院",
    "9": "教育學院",
    "A": "資訊學院",
    "Z": "創新／實驗學院",
}

# 依政大院碼順序排列（1~9），特殊／跨院／NU / ZU 排在最底下
COLLEGE_SORT_ORDER = {
    "文學院": 1,
    "社會科學學院": 2,
    "商學院": 3,
    "傳播學院": 4,
    "外國語文學院": 5,
    "法學院": 6,
    "理學院": 7,
    "國際事務學院": 8,
    "教育學院": 9,
    "資訊學院": 90,
    "創新國際學院": 91,
    "X實驗學院": 92,
    "創新／實驗學院": 93,
    "其他／未分類學院": 99,
}


def sort_colleges(colleges):
  """依院碼 1~9 排序，特殊學院（NU/ZU 等）統一排在最底下"""
  return sorted(colleges, key=lambda c: (COLLEGE_SORT_ORDER.get(c, 95), c))

def infer_college(name_text, depnum=""):
  text = str(name_text or "")
  for college, kws in COLLEGE_KEYWORDS:
    if any(k in text for k in kws):
      return college
  if depnum:
    first = str(depnum).strip()[:1].upper()
    if first in DEPNUM_PREFIX_COLLEGE:
      return DEPNUM_PREFIX_COLLEGE[first]
  return "其他／未分類學院"


def load_gen_ed_rules():
  rules_path = os.path.join("data", "gen_ed_rules.json")
  if os.path.exists(rules_path):
    with open(rules_path, "r", encoding="utf-8") as f:
      return json.load(f)
  return None


def parse_credits(val):
  if val is None:
    return 0.0
  if isinstance(val, (int, float)):
    return float(val)
  text = str(val).strip()
  if not text:
    return 0.0
  if "/" in text:
    nums = re.findall(r"\d+(?:\.\d+)?", text)
    return sum(float(n) for n in nums) if nums else 0.0
  m = re.search(r"\d+(?:\.\d+)?", text)
  return float(m.group()) if m else 0.0


def clean_dept_display_name(title, depnum, gopnum):
  """把標題簡化成下拉選單好讀的系名"""
  if not title:
    return f"系碼 {depnum}" + (f"-{gopnum}" if gopnum else "")
  t = re.sub(r"^\d{2,3}學年度", "", title)
  t = re.sub(r"(學士班)?(必修)?科目(一覽)?表$", "", t).strip()
  return t or title


def classify_required_course(course_type, dept_rule, note):
  """區分『必修』與『群修』，並從修別／備註抽出 群A、群B、群C 等明確標籤"""
  t = unicodedata.normalize("NFKC", str(course_type or "")).strip()
  rule = unicodedata.normalize("NFKC", str(dept_rule or "")).strip()
  nt = unicodedata.normalize("NFKC", str(note or "")).strip()

  if "群" in t or "群修" in rule or "選" in t:
    # 1. 優先從「修別 (type)」抽出 群A、群修A、群修(A)、群修一、群1 等
    for source in (t, rule, nt):
      # 情況 A：群在前面，例如 群A、群修A、群修(B)、群修一、群1
      m1 = re.search(r"群(?:修)?[\s()\[\]\-]*([A-Za-z0-9一二三四五六七八九十甲乙丙丁戊己]+)", source)
      if m1:
        code = m1.group(1).upper()
        return "群修", f"群{code}"

      # 情況 B：代號在前面，例如 A群、第一類、甲組
      m2 = re.search(r"([A-Za-z0-9一二三四五六七八九十甲乙丙丁戊]+)[\s()\[\]\-]*(?:群|類|組|領域)", source)
      if m2:
        code = m2.group(1).upper()
        return "群修", f"群{code}"

    # 2. 若真的沒有分群代號，統一歸為「群修」（不再誤抓『需為本系開課』）
    return "群修", "群修"

  return "必修", "必修"


COMM_FOUNDATION_DEPNUM = "405"
COMM_SPLIT_DEPNUMS = {"401", "402", "403"}  # 新聞、廣告、廣電


def _merge_comm_foundation(depts):
  """將同年度「傳播學院大一大二不分系 (405)」的必修與學分，自動併入新聞/廣告/廣電"""
  # 找出各年度的 405 不分系資料
  foundation_by_year = {
      d["year"]: d
      for d in depts.values()
      if d.get("depnum") == COMM_FOUNDATION_DEPNUM and not d.get("gopnum")
  }

  for key, d in depts.items():
    if d.get("depnum") not in COMM_SPLIT_DEPNUMS:
      continue
    foundation = foundation_by_year.get(d["year"])
    if not foundation:
      continue

    existing_names = {c["name"] for c in d["courses"]}
    merged_foundation_courses = []

    for idx, fc in enumerate(foundation["courses"]):
      if fc["name"] in existing_names:
        continue
      # 複製一份並給獨立 uid，避免與 405 或其他分流系的勾選狀態打架
      c_copy = dict(fc)
      c_copy["uid"] = f"{key}_comm405_{idx}"
      merged_foundation_courses.append(c_copy)

    # 不分系（大一大二）排在前面，接續各系（大三大四）
    d["courses"] = merged_foundation_courses + d["courses"]

    # 合併官方規定必修學分（24 + 18 = 42）
    if d.get("required_credits") is not None and foundation.get("required_credits") is not None:
      d["required_credits"] = float(d["required_credits"]) + float(foundation["required_credits"])

    # 合併群修條件說明文字
    f_rules = str(foundation.get("group_rules_text", "")).strip()
    d_rules = str(d.get("group_rules_text", "")).strip()
    if f_rules and f_rules not in d_rules:
      d["group_rules_text"] = f"{f_rules}\n{d_rules}".strip()


def load_departments(raw_dir="data/raw"):
  depts = {}
  years = set()
  for path in sorted(glob.glob(os.path.join(raw_dir, "dept_*.json"))):
    fname = os.path.splitext(os.path.basename(path))[0]
    parts = fname.split("_")
    if len(parts) < 3:
      continue

    year, depnum = parts[1], parts[2]
    gopnum = parts[3] if len(parts) > 3 else ""
    key = "_".join(parts[1:])

    try:
      with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    except Exception:
      continue

    title = str(raw.get("title", "")).strip() if isinstance(raw, dict) else ""
    raw_courses = raw.get("courses", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    if not raw_courses:
      continue

    courses = []
    for idx, c in enumerate(raw_courses):
      name = str(c.get("name", "")).strip()
      if not name:
        continue
      credits = parse_float(c.get("credits", 0))
      sem_count = parse_float(c.get("semester_count", 1))
      sems = c.get("recommended_semesters", []) or []
      req_kind, group_label = classify_required_course(
          c.get("type"), c.get("dept_rule"), c.get("note")
      )

      base_item = {
          "type": str(c.get("type", "")).strip(),
          "req_kind": req_kind,
          "group_label": group_label,
          "dept_rule": str(c.get("dept_rule", "")).strip(),
          "note": str(c.get("note", "")).strip(),
      }

      # 學年課（semester_count == 2）：自動拆成（上）、（下）兩門，學分平分
      if sem_count == 2 and credits > 0:
        half_cred = credits / 2.0
        fall_sems = [s for s in sems if str(s).endswith("-1")]
        spring_sems = [s for s in sems if str(s).endswith("-2")]

        # 若原始表格沒寫齊上下學期，退回保留原清單避免變成「未指定學期」
        courses.append({
            **base_item,
            "uid": f"{key}_{idx}_1",
            "name": f"{name}（上）",
            "credits": half_cred,
            "recommended_semesters": fall_sems or sems,
        })
        courses.append({
            **base_item,
            "uid": f"{key}_{idx}_2",
            "name": f"{name}（下）",
            "credits": half_cred,
            "recommended_semesters": spring_sems or sems,
        })
      else:
        courses.append({
            **base_item,
            "uid": f"{key}_{idx}",
            "name": name,
            "credits": credits,
            "recommended_semesters": sems,
        })

    display_name = clean_dept_display_name(title, depnum, gopnum)
    college = infer_college(display_name + " " + title, depnum)
    depts[key] = {
        "key": key,
        "year": year,
        "depnum": depnum,
        "gopnum": gopnum,
        "college": college,
        "name": display_name,
        "label": f"{display_name}（{depnum}{'-' + gopnum if gopnum else ''}）",
        "title": title or display_name,
        "required_credits": raw.get("required_credits") if isinstance(raw, dict) else None,
        "min_graduation_credits": (raw.get("min_graduation_credits") or 128.0) if isinstance(raw, dict) else 128.0,
        "group_rules_text": raw.get("group_rules_text", "") if isinstance(raw, dict) else "",
        "courses": courses,
    }
    years.add(year)

  _merge_comm_foundation(depts)
  return depts, sorted(years, reverse=True)


def load_minors(minor_dir="data/processed/minor_json"):
  """遞迴讀取 minor_json/112~115/ 內全部 151 份輔系 JSON"""
  minors = {}
  years = set()
  pattern = os.path.join(minor_dir, "**", "*.json")

  for path in sorted(glob.glob(pattern, recursive=True)):
    base = os.path.basename(path)
    if base.startswith("_"):
      continue
    fname = os.path.splitext(base)[0]

    try:
      with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    except Exception:
      continue

    year = str(raw.get("year") or "").strip()
    if not year:
      ym = re.match(r"(\d{3})", fname)
      year = ym.group(1) if ym else "未分類"

    dept_name = str(raw.get("department", "")).strip() or fname
    depnum_m = re.search(r"-(\d{3})", fname)
    depnum = depnum_m.group(1) if depnum_m else ""
    college = infer_college(dept_name, depnum)
    min_credits = parse_credits(raw.get("min_credits", 20)) or 20.0

    courses = []
    for idx, c in enumerate(raw.get("courses", [])):
      name = str(c.get("name") or "").strip()
      if not name:
        continue
      courses.append({
          "uid": f"m_{year}_{fname}_{idx}",
          "name": name,
          "type": str(c.get("type") or "").strip(),
          "credits": parse_credits(c.get("credits", 0)),
          "note": str(c.get("substitute") or c.get("note") or "").strip(),
      })

    key = f"{year}_{fname}"
    minors[key] = {
        "key": key,
        "year": year,
        "college": college,
        "name": dept_name,
        "label": f"{dept_name}（{fname}）",
        "min_credits": min_credits,
        "courses": courses,
        "full_text": str(raw.get("full_text", "")).strip(),
    }
    years.add(year)

  return minors, sorted(years, reverse=True)


def is_military_course(name, department=""):
  """判斷是否為全民國防教育軍事訓練／軍訓類課程（不納入選修與畢業學分）"""
  text = f"{name} {department}"
  return any(kw in text for kw in ("全民國防", "軍事訓練", "軍訓"))


TERM_SUFFIX_MAP = {"1": "（上）", "2": "（下）", "3": "（三）"}


def _dedup_catalog(records, exclude_military=False):
  # 先掃描歷年紀錄中曾出現第 9 碼為 '2' 的學年課
  full_year_keys = {
      (
          str(r.get("code6") or str(r.get("code", ""))[:6]).strip(),
          str(r.get("name", "")).strip(),
      )
      for r in records
      if str(r.get("code", "")).strip().endswith("2")
  }

  catalog_map = {}
  all_dims = set()

  for r in records:
    code = str(r.get("code", "")).strip()
    code6 = str(r.get("code6") or code[:6]).strip()
    name = str(r.get("name", "")).strip()
    dept = str(r.get("department", "")).strip() or "未分類單位"
    if not code6 or not name:
      continue

    if exclude_military and is_military_course(name, dept):
      continue

    is_full_year = (code6, name) in full_year_keys
    term_digit = (
        code[-1]
        if (is_full_year and code and code[-1] in TERM_SUFFIX_MAP)
        else ""
    )

    cid = f"{code6}_{name}_{term_digit}" if term_digit else f"{code6}_{name}"
    if term_digit and not name.endswith(
        ("（上）", "（下）", "(上)", "(下)", "（三）", "(三)")
    ):
      display_name = f"{name}{TERM_SUFFIX_MAP[term_digit]}"
    else:
      display_name = name

    dims = [d for d in (r.get("dimensions") or []) if d]
    for d in dims:
      all_dims.add(d)

    if cid not in catalog_map:
      catalog_map[cid] = {
          "id": cid,
          "code6": code6,
          "name": display_name,
          "credits": parse_credits(r.get("credits", 0)),
          "department": dept,
          "is_core": bool(r.get("is_core", False)),
          "dimensions": list(dims),
      }
    else:
      ex = catalog_map[cid]
      if r.get("is_core"):
        ex["is_core"] = True
      for d in dims:
        if d not in ex["dimensions"]:
          ex["dimensions"].append(d)

  catalog = sorted(catalog_map.values(), key=lambda x: (x["code6"], x["id"]))
  return catalog, catalog_map, sorted(all_dims)


def load_all_data():
  depts, dept_years = load_departments()
  minors, minor_years = load_minors()

  gen_ed_raw, elec_raw = [], []
  ge_path = os.path.join("data", "processed", "gen_ed_all.json")
  el_path = os.path.join("data", "processed", "electives_all.json")
  if os.path.exists(ge_path):
    with open(ge_path, "r", encoding="utf-8") as f:
      gen_ed_raw = json.load(f)
  if os.path.exists(el_path):
    with open(el_path, "r", encoding="utf-8") as f:
      elec_raw = json.load(f)

  ge_list, ge_map, all_dims = _dedup_catalog(gen_ed_raw)
  el_list, el_map, _ = _dedup_catalog(elec_raw, exclude_military=True)

  return {
      "depts": depts,
      "dept_years": dept_years,
      "minors": minors,
      "minor_years": minor_years,
      "gen_ed_catalog": ge_list,
      "gen_ed_map": ge_map,
      "all_dimensions": all_dims,
      "elective_catalog": el_list,
      "elective_map": el_map,
      "gen_ed_rules": load_gen_ed_rules(),
  }