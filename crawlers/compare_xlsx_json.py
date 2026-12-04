from collections import Counter
import json
import os
from openpyxl import load_workbook

XLSX_PATH = os.path.join("data", "raw", "courses", "1151course.xlsx")
JSON_PATH = os.path.join("data", "processed", "semesters", "1151.json")

# 1. 讀取 Excel 所有 9 碼科目代號
wb = load_workbook(XLSX_PATH, read_only=True, data_only=True)
ws = wb[wb.sheetnames[0]]

xlsx_rows = []
for row in ws.iter_rows(min_row=3, values_only=True):
  if not row or row[0] is None:
    continue
  code = str(row[0]).strip()
  name = "" if len(row) <= 2 or row[2] is None else str(row[2]).strip()
  dept = "" if len(row) <= 6 or row[6] is None else str(row[6]).strip()
  if code:
    xlsx_rows.append((code, name, dept))
wb.close()

xlsx_counter = Counter(c for c, _, _ in xlsx_rows)
xlsx_dups = {c: cnt for c, cnt in xlsx_counter.items() if cnt > 1}

print(f"=== 1. Excel ({os.path.basename(XLSX_PATH)}) 檢查 ===")
print(f"總筆數：{len(xlsx_rows)}")
print(f"不重複代碼數：{len(xlsx_counter)}")
print(f"有重複的代碼種類數：{len(xlsx_dups)}")
if xlsx_dups:
  print("重複代碼範例（前 10 筆）：")
  for code, cnt in list(xlsx_dups.items())[:10]:
    matched = [(n, d) for c, n, d in xlsx_rows if c == code]
    print(f"  {code} (出現 {cnt} 次): {matched}")

# 2. 讀取去重後的 1151.json 並做差集比對
with open(JSON_PATH, "r", encoding="utf-8") as f:
  json_data = json.load(f)

json_codes = {item["code"] for item in json_data}
xlsx_code_map = {c: (n, d) for c, n, d in xlsx_rows}
xlsx_codes = set(xlsx_code_map.keys())

only_in_xlsx = sorted(xlsx_codes - json_codes)
only_in_json = sorted(json_codes - xlsx_codes)

print(f"\n=== 2. Excel vs. 1151.json 差異比對 ===")
print(f"1151.json 筆數：{len(json_codes)}")
print(f"只在 Excel 有、JSON 漏抓的筆數：{len(only_in_xlsx)}")
print(f"只在 JSON 有、Excel 沒有的筆數：{len(only_in_json)}")

if only_in_xlsx:
  print("\n只在 Excel 出現的課程範例（前 15 筆）：")
  for code in only_in_xlsx[:15]:
    name, dept = xlsx_code_map[code]
    print(f"  {code} | {dept} | {name}")