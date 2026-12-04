import glob
import json
import os
import re
import pdfplumber

PDF_ROOT = os.path.join("data", "raw", "minor_pdfs")
OUT_ROOT = os.path.join("data", "processed", "minor_json")

# 跳過非課程列的關鍵字（表頭、底部總學分與備註列）
SKIP_KEYWORDS = (
    "科目名稱",
    "開課狀態",
    "另行開課",
    "隨系附修",
    "應修總學分",
    "總學分",
    "修業規定",
    "備註",
    "聯絡電話",
    "合計",
)


def clean_cell(cell):
  if cell is None:
    return ""
  lines = [line.strip() for line in str(cell).splitlines() if line.strip()]
  return " / ".join(lines)


def extract_min_credits(full_text):
  """從全文抓取應修總學分（例如：應修總學分：36 學分 -> 36）"""
  patterns = [
      r"應修總學分[^\d]{0,8}(\d+)",
      r"修習總學分[^\d]{0,8}(\d+)",
      r"最低應修學分[^\d]{0,8}(\d+)",
      r"至少應修[^\d]{0,8}(\d+)\s*學分",
      r"總計[^\d]{0,8}(\d+)\s*學分",
  ]
  for pat in patterns:
    m = re.search(pat, full_text)
    if m:
      return int(m.group(1))
  return None


def parse_courses_from_tables(tables):
  """將標準輔系表格列轉換為結構化課程清單"""
  courses = []
  for table in tables:
    for row in table["rows"]:
      if len(row) < 3:
        continue

      name = row[0].strip()
      credits = row[1].strip()
      course_type = row[2].strip()

      if not name or any(k in name for k in SKIP_KEYWORDS):
        continue
      # 濾掉看起來像長段修業規定的合併儲存格
      if len(name) > 50 and not credits:
        continue

      # 最後一欄通常是抵免科目/備註
      substitute = row[-1].strip() if len(row) >= 4 else ""
      # 如果倒數欄位只是打勾符號，就不當成抵免科目
      if substitute in ("✓", "✔", "v", "V", "ˇ", "○", "●"):
        substitute = ""

      courses.append({
          "name": name,
          "credits": credits,
          "type": course_type,
          "substitute": substitute,
      })
  return courses


def parse_single_pdf(pdf_path):
  all_tables = []
  page_texts = []

  with pdfplumber.open(pdf_path) as pdf:
    for page_idx, page in enumerate(pdf.pages, start=1):
      text = page.extract_text() or ""
      page_texts.append(text)

      tables = page.extract_tables() or []
      for table in tables:
        cleaned_rows = []
        for row in table:
          cleaned = [clean_cell(c) for c in row]
          if any(cleaned):
            cleaned_rows.append(cleaned)
        if cleaned_rows:
          all_tables.append({"page": page_idx, "rows": cleaned_rows})

  full_text = "\n\n".join(page_texts).strip()
  courses = parse_courses_from_tables(all_tables)
  min_credits = extract_min_credits(full_text)

  return {
      "min_credits": min_credits,
      "course_count": len(courses),
      "courses": courses,
      "table_count": len(all_tables),
      "tables": all_tables,
      "full_text": full_text,
  }


def main():
  os.makedirs(OUT_ROOT, exist_ok=True)

  # 讀取下載時建立的索引檔（取得年度、系名與來源網址）
  index_map = {}
  index_path = os.path.join(PDF_ROOT, "minor_index.json")
  if os.path.exists(index_path):
    with open(index_path, "r", encoding="utf-8") as f:
      for rec in json.load(f):
        norm_rel = os.path.normpath(rec["file"])
        index_map[norm_rel] = rec

  pdf_files = sorted(glob.glob(os.path.join(PDF_ROOT, "**", "*.pdf"), recursive=True))
  print(f"共找到 {len(pdf_files)} 份 PDF，開始轉換...")

  summary = {
      "total": len(pdf_files),
      "success": 0,
      "no_text_or_scanned": [],
      "no_courses_detected": [],
      "errors": [],
  }

  for idx, pdf_path in enumerate(pdf_files, start=1):
    rel_path = os.path.normpath(os.path.relpath(pdf_path, PDF_ROOT))
    parts = rel_path.split(os.sep)
    year = parts[0] if len(parts) > 1 else "unknown"
    filename = os.path.basename(pdf_path)

    meta = index_map.get(rel_path, {})
    dept_name = meta.get("department", os.path.splitext(filename)[0])

    try:
      parsed = parse_single_pdf(pdf_path)
    except Exception as err:
      print(f"[{idx}/{len(pdf_files)}] [錯誤] {rel_path}: {err}")
      summary["errors"].append({"file": rel_path, "error": str(err)})
      continue

    payload = {
        "year": meta.get("year", year),
        "department": dept_name,
        "file": rel_path,
        "source_url": meta.get("url", ""),
        **parsed,
    }

    year_out_dir = os.path.join(OUT_ROOT, payload["year"])
    os.makedirs(year_out_dir, exist_ok=True)
    out_name = os.path.splitext(filename)[0] + ".json"
    out_path = os.path.join(year_out_dir, out_name)

    with open(out_path, "w", encoding="utf-8") as f:
      json.dump(payload, f, ensure_ascii=False, indent=2)

    summary["success"] += 1

    if not parsed["full_text"]:
      summary["no_text_or_scanned"].append(rel_path)
    elif parsed["course_count"] == 0:
      summary["no_courses_detected"].append(rel_path)

    if idx % 20 == 0 or idx == len(pdf_files):
      print(f"進度：{idx}/{len(pdf_files)}（最新：{rel_path} -> {parsed['course_count']} 門課）")

  summary_path = os.path.join(OUT_ROOT, "_parse_summary.json")
  with open(summary_path, "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)

  print("\n=== 轉換完成統計 ===")
  print(f"成功轉換：{summary['success']} / {summary['total']}")
  print(f"無文字（可能為掃描圖檔）：{len(summary['no_text_or_scanned'])} 份")
  print(f"有文字但未抽到課程列：{len(summary['no_courses_detected'])} 份")
  print(f"發生錯誤：{len(summary['errors'])} 份")
  print(f"詳細清單已存至：{summary_path}")


if __name__ == "__main__":
  main()