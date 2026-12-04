import unicodedata
import html as html_lib
import json
import os
import re
import time
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup
import requests

BASE_URL = "https://moltke.nccu.edu.tw/tsreqsub_SSO/"
# Replace with the working MAIN_URL you used for 115


MAIN_URL = "https://moltke.nccu.edu.tw/tsreqsub_SSO/login.tsreqsub?selyy=115"

COLLEGE_URL = BASE_URL + "colnum.tsreqsub"
ENTRY_URL = BASE_URL + "reqsub.tsreqsub"
TABLE_URL = BASE_URL + "tsreqsub.jsp"

# 1. List all academic years you want to scrape (oldest or newest first)
TARGET_YEARS = ["115","114", "113", "112", "111"]

# 2. Starting college code (1 = Liberal Arts, exists in all years)
COLNUM_LIST = ["1"]
AUTO_DISCOVER_COLLEGES = True

# 3. "1" = Bachelor's only; set "" to include Master's / PhD
TARGET_GDETPE = "1"

# 4. Set an integer (e.g. 3) to test first; set None to scrape all departments
TEST_LIMIT = None

SEMESTER_LABELS = ["1-1", "1-2", "2-1", "2-2", "3-1", "3-2", "4-1", "4-2"]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    ),
    "Referer": MAIN_URL,
}


def safe_get(session, url, params=None, max_redirects=5):
  """Follow redirects on moltke.nccu.edu.tw, but block Logout/webapp timeouts."""
  current_url = url
  current_params = params
  res = None

  for _ in range(max_redirects):
    res = session.get(
        current_url,
        params=current_params,
        allow_redirects=False,
        timeout=15,
    )
    if res.status_code in (301, 302, 303, 307, 308):
      loc = res.headers.get("Location", "")
      if (
          not loc
          or "webapp.nccu.edu.tw" in loc.lower()
          or "logout" in loc.lower()
      ):
        return res
      current_url = urljoin(current_url, loc)
      current_params = None
      continue
    return res

  return res


def get_html(session, url, params=None):
  res = safe_get(session, url, params=params)
  return res, res.content.decode("cp950", errors="replace")


def discover_colleges(session, start_url, target_yy):
  _, page_html = get_html(session, start_url)
  unescaped = html_lib.unescape(page_html)
  matches = re.findall(r"colnum\.tsreqsub\?[^\s\"'<>);]+", unescaped)

  urls = [start_url]
  seen = {start_url}
  for match in matches:
    full_url = urljoin(BASE_URL, match)
    qs = parse_qs(urlparse(full_url).query)
    if qs.get("yy", [""])[0] == target_yy and full_url not in seen:
      seen.add(full_url)
      urls.append(full_url)
  return urls


def extract_dept_params(page_html, target_yy):
  unescaped = html_lib.unescape(page_html)
  matches = re.findall(
      r"[^\s\"'<>);]*\?[^\s\"'<>);]*depnum=[^\s\"'<>);]+", unescaped
  )

  param_list = []
  seen = set()

  for match in matches:
    qs = parse_qs(urlparse(match).query, keep_blank_values=True)
    gdetpe = qs.get("gdetpe", [""])[0]
    yy = qs.get("yy", [""])[0]
    gopnum = qs.get("gopnum", [""])[0]
    depnum = qs.get("depnum", [""])[0]

    if not depnum or yy != target_yy:
      continue
    if TARGET_GDETPE and gdetpe != TARGET_GDETPE:
      continue

    key = (gdetpe, yy, gopnum, depnum)
    if key not in seen:
      seen.add(key)
      param_list.append({
          "gdetpe": gdetpe,
          "yy": yy,
          "gopnum": gopnum,
          "depnum": depnum,
      })

  return param_list


def fetch_dept_courses(session, params):
  res, page_html = get_html(session, ENTRY_URL, params=params)
  if "tsreqsub.jsp" not in res.url:
    res, page_html = get_html(session, TABLE_URL)

  soup = BeautifulSoup(page_html, "html.parser")

  full_text = soup.get_text(" ", strip=True)
  norm_text = re.sub(r"\s+", " ", full_text)
  title_text = ""

  m_title = re.search(r"資料匯出\s+(.{2,100}?)\s*專業必修科目表", norm_text)
  if m_title:
    raw_t = re.sub(r"【學士班】", " ", m_title.group(1))
    raw_t = raw_t.replace("【", " ").replace("】", " ")
    title_text = re.sub(r"\s+", " ", raw_t).strip()

# 抽取「規定必修學分」、「最低畢業總學分」與「群修條件說明」
  full_text = soup.get_text(" ", strip=True)
  req_m = re.search(r"規定必修[：:]\s*(\d+(?:\.\d+)?)\s*學分", full_text)
  grad_m = re.search(r"最低畢業總學分數[：:]\s*(\d+(?:\.\d+)?)\s*學分", full_text)

  group_rules_text = ""
  for tr in soup.find_all("tr"):
    cells = [td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"], recursive=False)]
    if len(cells) < 17:
      row_text = " ".join(cells)
      if "群修條件說明" in row_text:
        group_rules_text = row_text
        break

  meta = {
      "required_credits": float(req_m.group(1)) if req_m else None,
      "min_graduation_credits": float(grad_m.group(1)) if grad_m else 128.0,
      "group_rules_text": group_rules_text,
  }

  courses = []
  for tr in soup.find_all("tr"):
    # 只抓這一列直接包含的 td，徹底避開外層包裝表格
    cells = [td.get_text(strip=True) for td in tr.find_all("td", recursive=False)]
    if len(cells) < 17 or not cells[0]:
      continue
    if "科目名稱" in cells[0] or "資料匯出" in cells[0]:
      continue

    semesters = []
    for i in range(8):
      # 將全形 ｖ 自動正規化成半形 v
      mark = unicodedata.normalize("NFKC", cells[4 + i]).strip().lower()
      if mark in ("v", "y", "1", "✓", "✔", "●", "○"):
        semesters.append(SEMESTER_LABELS[i])

    courses.append({
        "name": cells[0],
        "type": cells[1],
        "credits": cells[2],
        "semester_count": cells[3],
        "recommended_semesters": semesters,
        "dept_rule": cells[12],
        "course_code_req": cells[13],
        "double_major_rule": cells[14],
        "double_major_code_req": cells[15],
        "note": cells[16],
    })

  return title_text, meta, courses


def scrape_year(session, year):
  print(f"\n========== YEAR {year} ==========")

  if AUTO_DISCOVER_COLLEGES:
    start_url = f"{COLLEGE_URL}?colnum={COLNUM_LIST[0]}&yy={year}"
    college_urls = discover_colleges(session, start_url, year)
  else:
    college_urls = [
        f"{COLLEGE_URL}?colnum={c}&yy={year}" for c in COLNUM_LIST
    ]

  print(f"[Year {year}] Scanning {len(college_urls)} college page(s)...")

  all_params = []
  seen_keys = set()

  for col_url in college_urls:
    try:
      _, col_html = get_html(session, col_url)
    except requests.RequestException as err:
      print(f"[Year {year}] Failed college URL {col_url}: {err}")
      continue

    for p in extract_dept_params(col_html, year):
      key = (p["gdetpe"], p["yy"], p["gopnum"], p["depnum"])
      if key not in seen_keys:
        seen_keys.add(key)
        all_params.append(p)
    time.sleep(1.0)

  print(f"[Year {year}] Found {len(all_params)} department entries.")
  if not all_params:
    return

  targets = all_params[:TEST_LIMIT] if TEST_LIMIT else all_params
  os.makedirs("data/raw", exist_ok=True)

  for i, params in enumerate(targets, start=1):
    suffix = f"_{params['gopnum']}" if params["gopnum"] else ""
    filename = f"dept_{params['yy']}_{params['depnum']}{suffix}.json"
    output_path = os.path.join("data", "raw", filename)

    if os.path.exists(output_path):
      print(f"[{year} | {i}/{len(targets)}] Skip existing: {filename}")
      continue

    print(f"[{year} | {i}/{len(targets)}] Fetching {filename} ...")
    try:
      title, meta, courses = fetch_dept_courses(session, params)
    except requests.RequestException as err:
      print(f"  [ERROR] {filename}: {err}")
      time.sleep(2.0)
      continue

    if not courses:
      print(f"  [WARN] 0 courses extracted for {filename}")

    payload = {
        "title": title,
        "params": params,
        "required_credits": meta["required_credits"],
        "min_graduation_credits": meta["min_graduation_credits"],
        "group_rules_text": meta["group_rules_text"],
        "course_count": len(courses),
        "courses": courses,
    }
    with open(output_path, "w", encoding="utf-8") as f:
      json.dump(payload, f, ensure_ascii=False, indent=2)

    time.sleep(1.5)


def main():
  session = requests.Session()
  session.headers.update(HEADERS)

  init_res = safe_get(session, MAIN_URL)
  print(
      "Init status:",
      init_res.status_code,
      "| Cookies:",
      session.cookies.get_dict(),
  )

  for year in TARGET_YEARS:
    scrape_year(session, year)

  print("\nAll target years completed! Check data/raw/ for results.")


if __name__ == "__main__":
  main()