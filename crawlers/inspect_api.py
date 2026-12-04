import json
import requests

URL = "https://es.nccu.edu.tw/course/zh-TW/:sem=1142%20/"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://qrysub.nccu.edu.tw/",
}

res = requests.get(URL, headers=HEADERS, timeout=20)
print("HTTP Status:", res.status_code)
data = res.json()
print("回傳總筆數:", len(data))

if data:
  print("\n=== 第 1 筆課程完整欄位 ===")
  print(json.dumps(data[0], ensure_ascii=False, indent=2))

  print("\n=== 尋找前 2 筆核心通識或含『通識』字樣的樣本 ===")
  shown = 0
  for item in data:
    raw_str = json.dumps(item, ensure_ascii=False)
    if item.get("core") == "是" or "通識" in raw_str:
      print(json.dumps(item, ensure_ascii=False, indent=2))
      shown += 1
      if shown >= 2:
        break