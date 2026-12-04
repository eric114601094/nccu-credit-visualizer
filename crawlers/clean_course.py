import glob
import json
import os
from openpyxl import load_workbook

RAW_DIR = os.path.join("data", "raw", "courses")
OUT_DIR = os.path.join("data", "processed")

# 依政大 Excel 欄位編號對應（0 起算）
COL_CODE = 0        # 科目代號 (9碼)
COL_CREDITS = 1     # 學分數
COL_NAME_ZH = 2     # 科目名稱（中）
COL_NAME_EN = 3     # 科目名稱（英）
COL_DEPT_ZH = 6     # 開課系級（中）
COL_TYPE = 11       # 修別
COL_LANG = 12       # 授課語文
COL_IS_CORE = 13    # 是否為核心通識
COL_NOTE = 15       # 科目備註說明

# 通識向度關鍵字對照（可依實際印出結果微調）
GEN_ED_KEYWORDS = [
    ("人文", "人文通識"),
    ("社會", "社會通識"),
    ("自然", "自然通識"),
    ("跨領域", "跨領域通識"),
    ("中文", "中文通識"),
    ("外文", "外文通識"),
    ("書院", "書院通識"),
    ("資訊", "資訊通識"),
]


def parse_credits(val):
  text = str(val).strip()
  try:
    num = float(text)
    return int(num) if num.is_integer() else num
  except ValueError:
    return 0


def extract_gen_ed_info(dept, credit_type, is_core_raw):
  """判斷是否為通識課，並回傳 (是否通識, 是否核心, 標籤清單)"""
  combined = f"{dept} {credit_type}"
  is_core = is_core_raw.startswith("是") or "yes" in is_core_raw.lower()
  is_gen_ed = is_core or ("通識" in combined)

  if not is_gen_ed:
    return False, False, []

  dims = []
  if is_core:
    dims.append("核心通識")

  for kw, label in GEN_ED_KEYWORDS:
    if kw in combined and label not in dims:
      dims.append(label)

  if not dims:
    dims.append("一般通識")

  return True, is_core, dims


def main():
  files = sorted(glob.glob(os.path.join(RAW_DIR, "*.xlsx")))
  if not files:
    print(f"在 {RAW_DIR} 找不到任何 .xlsx 檔案。")
    return

  print(f"準備處理 {len(files)} 個 Excel 檔案...")

  gen_ed_map = {}
  elective_map = {}
  raw_gen_ed_depts = set()
  dim_counts = {}

  for fpath in files:
    fname = os.path.basename(fpath)
    wb = load_workbook(fpath, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]

    row_count = 0
    # 略過 Row 0（標題）與 Row 1（表頭），從 Row 2 開始讀
    for row in ws.iter_rows(min_row=3, values_only=True):
      if not row or len(row) <= COL_IS_CORE:
        continue

      raw_code = "" if row[COL_CODE] is None else str(row[COL_CODE]).strip()
      name_zh = "" if row[COL_NAME_ZH] is None else str(row[COL_NAME_ZH]).strip()
      if not raw_code or not name_zh:
        continue

      row_count += 1
      code6 = raw_code[:6]
      credits = parse_credits(row[COL_CREDITS])
      name_en = "" if row[COL_NAME_EN] is None else str(row[COL_NAME_EN]).strip()
      dept = "" if row[COL_DEPT_ZH] is None else str(row[COL_DEPT_ZH]).strip()
      credit_type = "" if row[COL_TYPE] is None else str(row[COL_TYPE]).strip()
      lang = "" if row[COL_LANG] is None else str(row[COL_LANG]).strip()
      is_core_raw = (
          "" if row[COL_IS_CORE] is None else str(row[COL_IS_CORE]).strip()
      )
      note = (
          ""
          if len(row) <= COL_NOTE or row[COL_NOTE] is None
          else str(row[COL_NOTE]).strip()
      )

      is_gen_ed, is_core, dims = extract_gen_ed_info(
          dept, credit_type, is_core_raw
      )
      key = (code6, name_zh)

      if is_gen_ed:
        raw_gen_ed_depts.add(dept)
        if key not in gen_ed_map:
          gen_ed_map[key] = {
              "code": code6,
              "name": name_zh,
              "name_en": name_en,
              "credits": credits,
              "is_core": is_core,
              "dimensions": dims,
              "department": dept,
              "language": lang,
              "note": note,
          }
        else:
          # 若跨學期同門課出現更多向度標籤或核心標記，合併保留
          existing = gen_ed_map[key]
          if is_core:
            existing["is_core"] = True
          for d in dims:
            if d not in existing["dimensions"]:
              existing["dimensions"].append(d)
      else:
        if key not in elective_map:
          elective_map[key] = {
              "code": code6,
              "name": name_zh,
              "name_en": name_en,
              "credits": credits,
              "department": dept,
              "credit_type": credit_type,
              "language": lang,
              "note": note,
          }

    wb.close()
    print(f"  已讀取 {fname}（共 {row_count} 筆原始開課紀錄）")

  gen_ed_list = sorted(gen_ed_map.values(), key=lambda x: (x["code"], x["name"]))
  elective_list = sorted(
      elective_map.values(), key=lambda x: (x["department"], x["code"])
  )

  for item in gen_ed_list:
    for d in item["dimensions"]:
      dim_counts[d] = dim_counts.get(d, 0) + 1

  os.makedirs(OUT_DIR, exist_ok=True)
  gen_ed_path = os.path.join(OUT_DIR, "gen_ed.json")
  electives_path = os.path.join(OUT_DIR, "electives.json")

  with open(gen_ed_path, "w", encoding="utf-8") as f:
    json.dump(gen_ed_list, f, ensure_ascii=False, indent=2)

  with open(electives_path, "w", encoding="utf-8") as f:
    json.dump(elective_list, f, ensure_ascii=False, indent=2)

  print("\n=== 清洗與分流完成 ===")
  print(f"通識課程（去重後）：{len(gen_ed_list)} 門 -> {gen_ed_path}")
  print(f"一般／選修課程（去重後）：{len(elective_list)} 門 -> {electives_path}")
  print("\n=== 通識標籤統計 ===")
  for d, c in sorted(dim_counts.items(), key=lambda x: -x[1]):
    print(f"  {d}: {c} 門")
  print("\n=== 偵測到的通識開課系級原始名稱 ===")
  print(" ", sorted(raw_gen_ed_depts))


if __name__ == "__main__":
  main()