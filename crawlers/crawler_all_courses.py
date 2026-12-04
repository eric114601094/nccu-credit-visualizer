import json
import os
import time
import requests

# 目標學期（112-1 到 115-1）
SEMESTERS = ["1121", "1122", "1131", "1132", "1141", "1142", "1151"]

# 完整有效的學院／單位代碼（已排除 00 並補入 A0、C0、D0）
DP1_CODES = [
    "01", "02", "03",
    "10", "20", "23", "30", "40", "50", "60", "70", "80", "90",
    "A0", "C0", "D0",
]

OUT_DIR = os.path.join("data", "processed")
SEM_OUT_DIR = os.path.join(OUT_DIR, "semesters")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://qrysub.nccu.edu.tw/",
}

DIM_KEYWORDS = [
    ("人文", "人文通識"),
    ("社會", "社會通識"),
    ("自然", "自然通識"),
    ("資訊", "資訊通識"),
    ("中文", "中文通識"),
    ("外文", "外文通識"),
    ("書院", "書院通識"),
    ("跨領域", "跨領域通識"),
]


def parse_credits(val):
  try:
    num = float(str(val).strip())
    return int(num) if num.is_integer() else num
  except (ValueError, TypeError):
    return 0


def extract_dimensions(item):
  """從 API 的 core 與 lmtKind 欄位抽出標準化通識標籤"""
  is_core = str(item.get("core", "")).strip() == "是"
  lmt_kind = str(item.get("lmtKind", "")).strip()
  sub_gde = str(item.get("subGde", "")).strip()

  is_gen_ed = is_core or bool(lmt_kind) or ("通識" in sub_gde)
  if not is_gen_ed:
    return False, False, []

  dims = []
  if is_core:
    dims.append("核心通識")

  for kw, label in DIM_KEYWORDS:
    if kw in lmt_kind and label not in dims:
      dims.append(label)

  if not dims:
    dims.append("一般通識")

  return True, is_core, dims


def fetch_json(session, url, label=""):
  try:
    res = session.get(url, timeout=20)
    if res.status_code != 200:
      return []
    data = res.json()
    return data if isinstance(data, list) else []
  except Exception as err:
    print(f"  [錯誤] {label}: {err}")
    time.sleep(1.0)
    return []


def merge_courses(sem_dedup_map, data, sem, source_tag):
  """將單次查詢結果依 9 碼科目代號合併去重"""
  for item in data:
    raw_code = str(item.get("subNum", "")).strip()
    name = str(item.get("subNam", "")).strip()
    if not raw_code or not name:
      continue

    is_gen_ed, is_core, dims = extract_dimensions(item)

    if raw_code not in sem_dedup_map:
      sem_dedup_map[raw_code] = {
          "semester": sem,
          "dp1_list": [source_tag],
          "code": raw_code,
          "code6": raw_code[:6],
          "name": name,
          "credits": parse_credits(item.get("subPoint")),
          "department": str(item.get("subGde", "")).strip(),
          "teacher": str(item.get("teaNam", "")).strip(),
          "time": str(item.get("subTime", "")).strip(),
          "classroom": str(item.get("subClassroom", "")).strip(),
          "credit_type": str(item.get("subKind", "")).strip(),
          "language": str(item.get("langTpe", "")).strip(),
          "is_gen_ed": is_gen_ed,
          "is_core": is_core,
          "dimensions": dims,
          "raw_lmt_kind": str(item.get("lmtKind", "")).strip(),
          "note": str(item.get("note", "")).strip(),
      }
    else:
      existing = sem_dedup_map[raw_code]
      if source_tag not in existing["dp1_list"]:
        existing["dp1_list"].append(source_tag)
      if is_gen_ed:
        existing["is_gen_ed"] = True
      if is_core:
        existing["is_core"] = True
      for d in dims:
        if d not in existing["dimensions"]:
          existing["dimensions"].append(d)


def fetch_070_supplement(session, sem, hit_500_warnings):
  """補抓不在一般學院代碼下的 070xxx 跨院學程／微學程課程"""
  url = f"https://es.nccu.edu.tw/course/zh-TW/:sem={sem}%20070%20/"
  data = fetch_json(session, url, label=f"sem={sem}, q=070")
  used_wildcard = False

  if not data:
    url = f"https://es.nccu.edu.tw/course/zh-TW/:sem={sem}%20070*%20/"
    data = fetch_json(session, url, label=f"sem={sem}, q=070*")
    used_wildcard = True

  # 若單查 070 觸及 500 筆上限，自動拆成 0700~0709 分批抓取
  if len(data) >= 500:
    sub_results = []
    suffix = "*" if used_wildcard else ""
    for d in range(10):
      sub_q = f"070{d}{suffix}"
      sub_url = f"https://es.nccu.edu.tw/course/zh-TW/:sem={sem}%20{sub_q}%20/"
      chunk = fetch_json(session, sub_url, label=f"sem={sem}, q={sub_q}")
      if len(chunk) >= 500:
        hit_500_warnings.append((sem, sub_q, len(chunk)))
        print(f"  [警告] sem={sem}, q={sub_q} 回傳 {len(chunk)} 筆（觸及上限）")
      sub_results.extend(chunk)
      time.sleep(0.25)
    return sub_results

  return data


def main():
  session = requests.Session()
  session.headers.update(HEADERS)
  os.makedirs(SEM_OUT_DIR, exist_ok=True)

  all_gen_ed = []
  all_electives = []
  hit_500_warnings = []

  for sem in SEMESTERS:
    sem_dedup_map = {}
    raw_count = 0

    # 1. 依學院代碼抓取
    for dp1 in DP1_CODES:
      url = f"https://es.nccu.edu.tw/course/zh-TW/:sem={sem}%20:dp1={dp1}%20/"
      data = fetch_json(session, url, label=f"sem={sem}, dp1={dp1}")
      if not data:
        continue

      raw_count += len(data)
      if len(data) >= 500:
        hit_500_warnings.append((sem, dp1, len(data)))
        print(f"  [警告] sem={sem}, dp1={dp1} 回傳 {len(data)} 筆（觸及上限）")

      merge_courses(sem_dedup_map, data, sem, source_tag=dp1)
      time.sleep(0.3)

    # 2. 補抓 070xxx 微學程／校級特殊學程
    extra_070 = fetch_070_supplement(session, sem, hit_500_warnings)
    before_extra = len(sem_dedup_map)
    if extra_070:
      raw_count += len(extra_070)
      merge_courses(sem_dedup_map, extra_070, sem, source_tag="extra:070")
    added_070 = len(sem_dedup_map) - before_extra
    time.sleep(0.3)

    sem_courses = sorted(sem_dedup_map.values(), key=lambda x: x["code"])
    sem_path = os.path.join(SEM_OUT_DIR, f"{sem}.json")
    with open(sem_path, "w", encoding="utf-8") as f:
      json.dump(sem_courses, f, ensure_ascii=False, indent=2)

    for rec in sem_courses:
      if rec["is_gen_ed"]:
        all_gen_ed.append(rec)
      else:
        all_electives.append(rec)

    print(
        f"學期 {sem} 完成：9碼去重後 {len(sem_courses)} 筆（070 補進 {added_070} 筆）"
        f" -> {sem_path}"
    )

  gen_ed_path = os.path.join(OUT_DIR, "gen_ed_all.json")
  electives_path = os.path.join(OUT_DIR, "electives_all.json")

  with open(gen_ed_path, "w", encoding="utf-8") as f:
    json.dump(all_gen_ed, f, ensure_ascii=False, indent=2)

  with open(electives_path, "w", encoding="utf-8") as f:
    json.dump(all_electives, f, ensure_ascii=False, indent=2)

  dim_counts = {}
  for c in all_gen_ed:
    for d in c["dimensions"]:
      dim_counts[d] = dim_counts.get(d, 0) + 1

  print("\n=== 歷年全課程重抓完成 ===")
  print(f"通識開課總筆數：{len(all_gen_ed)} 筆 -> {gen_ed_path}")
  print(f"一般／選修開課總筆數：{len(all_electives)} 筆 -> {electives_path}")
  print(f"觸及 500 筆上限次數：{len(hit_500_warnings)}")
  print("\n=== 通識向度標籤統計（依歷年開課總筆數）===")
  for d, cnt in sorted(dim_counts.items(), key=lambda x: -x[1]):
    print(f"  {d}: {cnt} 筆")


if __name__ == "__main__":
  main()