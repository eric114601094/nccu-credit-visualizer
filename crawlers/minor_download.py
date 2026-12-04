import json
import os
import re
import time
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from bs4 import BeautifulSoup
import requests

# 1. 目標學年度
TARGET_YEARS = ["115", "114", "113", "112"]

# 2. 輔系科目表主頁
START_URL = (
    "https://aca.nccu.edu.tw/zh/%E6%9C%8D%E5%8B%99%E9%A0%85%E7%9B%AE/%E8%AA"
    "%B2%E7%A8%8B%E7%9B%B8%E9%97%9C%E8%B3%87%E8%A8%8A/%E8%BC%94%E7%B3%BB"
    "%E7%A7%91%E7%9B%AE%E8%A1%A8%E6%9F%A5%E8%A9%A22?view=default"
)

# 3. True = 只先預覽各年度抓到的清單；確認無誤後改成 False 正式下載
DRY_RUN = False

# 4. 每個年度的測試下載上限（正式全部下載請設為 None）
TEST_LIMIT_PER_YEAR = None

BASE_OUT_DIR = os.path.join("data", "raw", "minor_pdfs")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    ),
    "Referer": "https://aca.nccu.edu.tw/",
}


def get_soup(session, url):
  res = session.get(url, timeout=15)
  res.encoding = res.apparent_encoding
  return res, BeautifulSoup(res.text, "html.parser")


def normalize_pdf_url(raw_url, base_url):
  """把相對路徑或 pdfjs viewer 網址轉成真正的 PDF 直連網址"""
  full_url = urljoin(base_url, raw_url.strip())
  parsed = urlparse(full_url)
  qs = parse_qs(parsed.query)
  if "file" in qs and qs["file"]:
    return urljoin(base_url, unquote(qs["file"][0]))
  return full_url


def find_year_list_urls(soup, base_url):
  """從主頁的 joomla-modal data-url 找出 112~115 年的輔系科目一覽表網址"""
  year_urls = {}
  for div in soup.find_all("div", attrs={"data-url": True}):
    data_url = unquote(div["data-url"])
    if "輔系科目一覽表" not in data_url:
      continue
    for y in TARGET_YEARS:
      if f"{y}學年度" in data_url or f"{y}輔系科目一覽表" in data_url:
        if y not in year_urls:
          year_urls[y] = urljoin(base_url, div["data-url"])
  return year_urls


def extract_dept_pdfs(soup, base_url, year):
  """從單一年度的一覽表頁面抽出所有系所的 PDF（相容直連與內層 Modal）"""
  items = []
  seen = set()

  # 建立 modal_id -> 按鈕文字（系名）的對照表
  trigger_map = {}
  for a in soup.find_all(["a", "button"]):
    target = a.get("href") or a.get("data-bs-target") or ""
    if target.startswith("#"):
      text = a.get_text(" ", strip=True).strip("- ").strip()
      if text:
        trigger_map[target[1:]] = text

  # 來源 A：內層嵌套的 joomla-modal（data-url 指向 PDF）
  for div in soup.find_all("div", attrs={"data-url": True}):
    raw_url = div["data-url"]
    if ".pdf" not in raw_url.lower():
      continue
    pdf_url = normalize_pdf_url(raw_url, base_url)
    if "注意事項" in unquote(pdf_url) or pdf_url in seen:
      continue
    seen.add(pdf_url)
    modal_id = div.get("id", "")
    dept_name = trigger_map.get(modal_id) or os.path.basename(
        unquote(urlparse(pdf_url).path)
    )
    items.append({"year": year, "department": dept_name, "url": pdf_url})

  # 來源 B：直接寫在 <a href="..."> 的 PDF 連結
  for a in soup.find_all("a", href=True):
    href = a["href"].strip()
    if ".pdf" not in href.lower():
      continue
    pdf_url = normalize_pdf_url(href, base_url)
    if "注意事項" in unquote(pdf_url) or pdf_url in seen:
      continue
    seen.add(pdf_url)
    dept_name = a.get_text(" ", strip=True).strip("- ").strip()
    if not dept_name:
      dept_name = os.path.basename(unquote(urlparse(pdf_url).path))
    items.append({"year": year, "department": dept_name, "url": pdf_url})

  return items


def make_filename(url, year, idx):
  path_name = os.path.basename(unquote(urlparse(url).path))
  if path_name.lower().endswith(".pdf"):
    safe = re.sub(r"[\\/:*?\"<>|]", "_", path_name)
    if safe and safe != ".pdf":
      return safe
  return f"{year}_minor_{idx:03d}.pdf"


def main():
  session = requests.Session()
  session.headers.update(HEADERS)

  print("正在掃描主頁的各年度輔系清單入口...")
  res, main_soup = get_soup(session, START_URL)
  year_urls = find_year_list_urls(main_soup, res.url)

  print(f"找到 {len(year_urls)} 個目標年度入口：")
  for y in TARGET_YEARS:
    print(f"  {y} 學年度 -> {year_urls.get(y, '未找到')}")

  by_year = {y: [] for y in TARGET_YEARS}
  for y in TARGET_YEARS:
    list_url = year_urls.get(y)
    if not list_url:
      continue
    sub_res, sub_soup = get_soup(session, list_url)
    by_year[y] = extract_dept_pdfs(sub_soup, sub_res.url, y)
    time.sleep(1.0)

  print("\n=== 各年度系所 PDF 統計 ===")
  total = 0
  for y in TARGET_YEARS:
    count = len(by_year[y])
    total += count
    print(f"{y} 學年度：共 {count} 筆")
    for i, item in enumerate(by_year[y][:3], start=1):
      print(f"  [{i}] {item['department']} -> {item['url']}")

  if total == 0:
    print("\n仍未抓到任何 PDF，請檢查單一年度頁面的 HTML 結構。")
    return

  if DRY_RUN:
    print(
        "\n目前為試跑模式（DRY_RUN = True）。確認上方名單正確後，請將 DRY_RUN 改為 False"
        " 並重新執行即可下載！"
    )
    return

  all_records = []
  for y in TARGET_YEARS:
    items = by_year[y]
    if not items:
      continue

    year_dir = os.path.join(BASE_OUT_DIR, y)
    os.makedirs(year_dir, exist_ok=True)
    targets = items[:TEST_LIMIT_PER_YEAR] if TEST_LIMIT_PER_YEAR else items

    for idx, item in enumerate(targets, start=1):
      filename = make_filename(item["url"], y, idx)
      save_path = os.path.join(year_dir, filename)

      if os.path.exists(save_path):
        print(f"[{y} | {idx}/{len(targets)}] 已存在，跳過：{filename}")
        all_records.append({**item, "file": os.path.join(y, filename)})
        continue

      print(f"[{y} | {idx}/{len(targets)}] 下載中：{filename} ({item['department']})")
      try:
        file_res = session.get(item["url"], timeout=20)
      except requests.RequestException as err:
        print(f"  [錯誤] {err}")
        time.sleep(2.0)
        continue

      if file_res.content[:4] != b"%PDF":
        print(
            f"  [警告] 非 PDF 檔案 (Content-Type:"
            f" {file_res.headers.get('Content-Type')}) -> {item['url']}"
        )
        continue

      with open(save_path, "wb") as f:
        f.write(file_res.content)

      all_records.append({**item, "file": os.path.join(y, filename)})
      time.sleep(1.2)

  os.makedirs(BASE_OUT_DIR, exist_ok=True)
  index_path = os.path.join(BASE_OUT_DIR, "minor_index.json")
  with open(index_path, "w", encoding="utf-8") as f:
    json.dump(all_records, f, ensure_ascii=False, indent=2)

  print(f"\n全部完成！共儲存 {len(all_records)} 份 PDF，索引檔位於 {index_path}")


if __name__ == "__main__":
  main()