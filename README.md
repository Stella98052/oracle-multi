# Oracle Multi · 個人化十二宮位占星週報 2027

> Personalized Weekly Astrology · 12-House Oracle for 2027 https://stella98052.github.io/oracle-multi/

中英雙語、手機優先的占星週報網頁。輸入出生日期、時間與城市，依**上升星座**與**整宮制（Whole Sign）**顯示 2027 年每一週的十二宮位與每日天象。

A bilingual (ZH/EN), mobile-first weekly astrology page for 2027, based on your rising sign and **Whole Sign houses**.

## 功能 · Features

| 功能 | 內容 | 依據 |
|---|---|---|
| 今天 | 主要天象、宜忌、月相圖、月亮所在宮位、逆行提醒 | 行星位置 |
| 本週 | 十二張可翻面的宮位牌：正面是星等與經過的行星，背面是每顆行星在這一宮的影響；另有七天天象 | 行星位置＋自訂規則 |
| 今年 | 今年重點（四條主線）→ 全景圖（12 宮 × 12 個月，含逆行與日月食）→ 每月星等圖 → 十二宮（先結論後細節）→ 互相影響與四季節奏；可直接列印成 PDF | 星曆、`data/year.json`；星等規則 `data/seed/score_rule.csv` 為自訂 |
| 本命與流年 | 「今天」「本週」「今年」列出流年行星走到本命行星的時間；「我的星盤」有可選日期的雙圈星盤 | JPL 星曆內插；容許 1 度（`data/seed/setting.csv`）；文字 `TN_*` 為本站撰寫 |
| 我的星盤 | 本命星盤圖與表格：十顆行星、凱龍星、平均北交點、上升；點行星或宮位看解讀，最後是「整張星盤合起來看」 | JPL 1920–2027 星曆；解讀文字為自寫（`data/seed/interpretation.csv`），不是官方資料 |
| 八字 | 「我的星盤」列出四柱、藏干、十神、日主與五行數量；「今年」列出流年十神、合起來看（八字點主題、星盤看時機）與 12 個月安排；「某一天（行運）」列所選日期中午 12:00 的流年與流月，可和「今年」的月份互相點開。和星等分開，不互相加減 | 節氣用 JPL 太陽黃經；文字 `BZ_*` 為自寫 |
| 個人資料 | 太陽、月亮、上升與度數；選城市自動帶入經緯度與歷史時區；可選「不知道出生時間」 | 天文公式；GeoNames |
| 幸運日 | 當週標示「順利」的日子，最多兩天 | 每日天象 |
| 幸運色、幸運數字、關鍵詞 | 趣味參考，和行星位置無關 | 日期換算 |
| 儲存與分享 | 文字檔、分享圖 | 與畫面同一份資料 |

出生資料只存在使用者自己的瀏覽器（`localStorage`），不會上傳。

## 計算方式 · Method

- **範圍**：2026-12-28 到 2028-01-02，共 53 週；含 1/1 的那一週是第 1 週。日期為台北時間。
- **行星位置**：NASA JPL Horizons 地心視黃經（DE441），每日一筆，內插到所需時刻。
- **每日天象**：一天選一件，順序是月相 → 順逆行轉換 → 行星換座 → 最接近台北中午的月亮相位。
- **星等**：每宮 3 顆起算，依 `data/seed/score_rule.csv` 加減，七天平均後四捨五入，限 1–5 顆。加減分是**本站自訂規則**，不是官方或學術標準。月亮、天王星、海王星、冥王星不計分；相位只比星座，不使用本命行星。
- **本命星盤**：出生日期 1920–2027；位置由 JPL 星曆內插，抽查 7 顆星 × 5 個時刻，和官方值最多差 0.0009 度。相位容許 6 度。
- **八字**：立春（太陽黃經 315 度）換年，每 30 度換月；23:00 換日；時柱用出生地標準時間（先扣夏令時間）。真太陽時或午夜換日會得到不同結果、或出生在交界附近時，畫面會提醒。五行只數表面的字；不判斷強弱、用神，也不算大運。
- **不知道出生時間**：不算上升星座，以太陽星座當第 1 宮；月亮位置誤差約 7 度。
- **限制**：緯度限 ±66 度內；宮位只提供整宮制；影響與宜忌文字是本站撰寫的占星解讀，不是科學預測。

## 資料來源 · Data sources

| 來源 | 用途 |
|---|---|
| [NASA JPL Horizons](https://ssd.jpl.nasa.gov/horizons/) | 行星與月亮位置 |
| [GeoNames](https://www.geonames.org/)（CC BY 4.0） | 城市、經緯度、時區 |
| [U.S. Naval Observatory](https://aa.usno.navy.mil/data/api) | 日食日期；核對月相與二分二至 |
| [日本國立天文台](https://eco.mtk.nao.ac.jp/cgi-bin/koyomi/caldb.cgi)、[香港天文台](https://www.hko.gov.hk/tc/gts/astronomy/Solar_Term.htm) | 只用來核對日干支與節氣 |
| [NASA GSFC](https://eclipse.gsfc.nasa.gov/LEdecade/LEdecade2021.html) | 月食日期 |

## 檔案 · Structure

```text
index.html                 網頁
data/oracle.db             資料庫（含來源與欄位定義；檔案較大，不在此 repo）
data/*.json                由資料庫產生，網頁讀取
data/seed/                 解讀文字、星等規則、欄位定義（要改內容改這裡）
data/natal/                本命星曆，每十年一檔，用到才載入
data/raw/                  官方原始檔（檔案較大，不在此 repo；重建資料庫時需要）
tools/build_db.py          重建資料庫與 JSON（不連網）
tools/check_sky.py         核對天象、星等與完整性
tools/check.js             核對太陽、上升、時區與週次（macOS）
tools/check_natal.js       核對本命星盤位置（macOS）
tools/check_bazi.py        核對八字：日干支、節氣、四柱、十神
```

## 本機執行 · Run locally

```bash
python3 -m http.server 8000      # http://localhost:8000

# 有 data/raw/ 時才能重建與核對
python3 tools/build_db.py
python3 tools/check_sky.py
```

換年份：補抓 `data/raw/jpl/` 的原始檔，修改 `tools/build_db.py` 的 `WEEK_FROM`、`WEEK_TO`，再重建。

## 聲明 · Disclaimer

僅供占星文化參考與自我覺察，不構成財務、醫療或法律建議。For reflection and entertainment only; not financial, medical or legal advice.
