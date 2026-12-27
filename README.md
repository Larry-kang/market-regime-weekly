# Larry 市場觀測站

台股、美股與加密市場的每日數據。

公開市場週報與共用 Market Data Hub。

網站：<https://market.larrykang.com/>

Android Chrome 可從選單選「安裝應用程式」或「加到主畫面」。安裝後從首頁開啟，仍需網路連線；網站不額外離線快取日報、週報、行情或 DCA 資料。

專案文件：[網站結構與資料流](project/site-architecture.md) · [功能規劃](project/market-site-roadmap.md)

本 repo 有兩個明確責任：

1. **Market Data Hub**：定時保存多資產日線歷史與機器可讀的最新市場快照，供 SAR、Finance 衍生報表與其他專案重用。
2. **Public Market Report**：維持精簡的公開週報／日報，只呈現少數核心市場，不因 Data Hub 擴充而無限增加頁面。

首頁與核心標的頁使用 Data Hub 同一版已保存的日線，在網站建置時重算市場摘要、階段及短線指標，不必等日報。判斷附各市場完成收盤日期；缺少有效資料時不輸出新判斷。日報與週報及其歷史比較保留為產出時快照。

## 公開範圍

本 repo 只處理公開市場資訊，資料與報告均來自公開市場行情及公開資料來源。私人持倉、借款、LTV、現金等 Current State 不應寫入本 repo。

## Market Data Hub

### 資料來源與保存

BTC-USD 以 Yahoo Finance 為主；最近 7 個已結束的 UTC 日期有缺值時，Coinbase Exchange 的 BTC-USD 現貨日 K 只用來補缺。備援必須涵蓋所有缺日，且與 Yahoo 的重疊收盤差不超過 1%；不覆寫主來源已確認收盤，也不納入當日未收盤。備援列保留來源、不混用交易所成交量；近 7 日包含備援時，不產生混合來源的量比。既有美股／台股排程只有在 BTC 缺日才順帶補采，不另加排程。

`python scripts/update_market_data.py` 使用 `yfinance` 從 Yahoo Finance 公開行情介面更新日線資料。

- 首次加入標的：下載最多最近 10 年可取得歷史。
- 已有 cache：只重抓最近 45 天並合併校正。
- 新上市產品不再要求至少 1,000 筆歷史才可增量更新；只要已有完整 cache，後續即走增量模式。
- 歷史資料保存於 `data/market_history/`。
- `--full-rebuild` 僅用於 cache 修復或重新建置。
- 每個標的保留自己的 `latest_date`，不得把休市或延遲資料冒充成即時資料。

### 機器可讀資料契約

更新成功後會發布：

- `docs/data/latest.json`：最新價格、1/7/20 日報酬、20/50/200 日均線、RSI(14)、20 日高點與回撤，以及共用 cross-asset beta / correlation。
- `docs/data/universe.json`：Data Universe 與 relationship registry。

GitHub Pages 對應固定路徑：

- `/data/latest.json`
- `/data/universe.json`

下游專案應優先依穩定的 `key` 取值，不要直接依 Yahoo Finance symbol 寫死商業邏輯。任何策略 Authority、持倉、LTV 或買賣決策仍由下游專案負責；Data Hub 只提供描述性市場資料。

### Data Universe

目前共 84 個共享標的。這個清單刻意比公開報表大，但不等同 SAR 的完整 deep-dive universe。

| 類別 | 標的 |
|---|---|
| Crypto | `BTC-USD`, `ETH-USD` |
| 市場基準 | `^TWII`, `^GSPC`, `^NDX`, `QQQ` |
| Macro / FX | `GC=F`, `SI=F`, `^TNX`, `DX-Y.NYB`, `^VIX`, `TWD=X` |
| BTC 股票代理／槓桿／收益 | `IBIT`, `MSTR`, `BITU`, `BITX`, `BTCI` |
| Strategy 資本結構 | `STRC`, `STRD`, `STRF`, `STRK` |
| 台股與目前策略標的 | `0050.TW`, `0056.TW`, `00713.TW`, `00878.TW`, `00662.TW`, `00670L.TW`, `00685L.TW` |
| 現金流／防禦／特殊 ETF | `BOXX`, `QQQI`, `SPYI` |
| 科技／半導體脈絡 | `NVDA`, `TSM`, `TSLA`, `SMH` |
| 台股個股 | `2330.TW`, `2317.TW`, `2454.TW`, `2308.TW` |
| 美股個股 | `AAPL`, `MSFT`, `GOOGL`, `AMZN`, `META`, `SPCX` |
| 市值觀察名單 | 前 50 名參考名單新增 39 檔本幣日線，清單與分類以 `universe.json` 為準 |

其中 `required=true` 的核心市場、目前持倉與主要策略資料若抓取失敗，更新 workflow 會 fail closed；較新的候選工具屬 optional，單一來源暫時缺失時不阻塞整個 Hub，並由快照中的 freshness / status 反映。

### Cross-asset relationship

`latest.json` 目前集中計算：

- MSTR vs IBIT：30/90 日 beta、correlation、20 日相對報酬。
- MSTR vs BTC：日曆日期對齊的描述性比較；BTC 為 24/7 市場，使用時必須保留這個限制。
- BITU / BITX vs IBIT：監測 daily-leverage 實際 beta 漂移。
- 00670L vs 00662：同市場的 Nasdaq 2x / 1x 代理比較。
- 00685L vs 0050：同市場的台股 2x / 1x 代理比較。

這些統計只描述市場關係，不直接授權槓桿或輪動。

## Public Report Universe

公開網站維持原本 8 個核心市場：

| 標的 | Ticker | 用途 |
|---|---|---|
| BTC | `BTC-USD` | Bitcoin 現貨價格代理 |
| TAIEX | `^TWII` | 台灣加權指數 |
| S&P 500 | `^GSPC` | 美國主要基準 |
| QQQ | `QQQ` | 可交易的高 beta 成長 ETF |
| 黃金 | `GC=F` | 黃金期貨代理 |
| 美國 10Y | `^TNX` | 美國十年期殖利率代理 |
| DXY | `DX-Y.NYB` | 美元指數代理 |
| VIX | `^VIX` | 波動率指數 |

Data Universe 的增加不會自動增加公開標的頁。

## 判斷邏輯

公開報表中的每個標的同時提供兩層訊號：

1. **週期階段**：20／50／200 日與週均線、RSI(14)、MACD、距離 200W 均線，用於熊底／過渡／復甦／牛初／過熱分類。
2. **日報式短線 overlay**：最近 7 日報酬、3／5／7 日均線、短樣本 RSI(6)、最近 7 日高低區間、成交量相對 7 日均值、短線支撐／壓力與資料限制。

短線 overlay 是輔助層，不會覆蓋週期階段。

## 排程與部署

- **08:27 台灣時間，每日（08:43 備援）**：更新 BTC、Crypto 與前一個美股交易日資料；也讓週一 09:05 週報可使用較新的資料。
- **13:53 台灣時間，週一至週五（14:07 備援）**：台股收盤後再次刷新整個 Data Hub。
- **日報**：每次 data refresh 成功後接著產生（`workflow_run`），平日 14:10 台灣時間排程為備援。報告日期是所涵蓋的台北交易日（最近一個已過 14:00 的週一至週五），不是實際執行時間；只用該日 14:00 已完成的收盤（台股當日、BTC 前一 UTC 日、美股前一交易日）。同一日期重跑結果相同，沒有變更就不提交。BTC、TAIEX、S&P 500、QQQ 任一落後超過 1 個交易日（依台股／美股休市日）時 job 失敗且不寫入；補產舊日期可手動執行並填 `report_date`，只新增歸檔、不改首頁。
- **每週一 09:05 台灣時間**：產生公開週報。
- 價格更新、日報與週報均保留 `workflow_dispatch`。
- GitHub Pages 在 main push 或資料／日週報 workflow 成功後建置發布，亦可手動執行。

Yahoo Finance 是資料分發來源；不同標的可能有交易所延遲、休市、代理商品與資料缺漏限制。資料層保留 `status`、`latest_date` 與 `generated_at`，下游必須檢查 freshness，不得把 stale value 當即時值。

## 本地驗證

```bash
python -m unittest discover -s tests -p "test_*.py"
python scripts/update_market_data.py
python scripts/generate_site.py --mode weekly --cached-only
python scripts/validate_generated_site.py
python scripts/generate_site.py --mode daily --cached-only
python scripts/validate_generated_site.py "$(TZ=Asia/Taipei date +%F)" . daily
mkdocs build --strict
```

## 部署

行情快照、歷史行情及報表由 GitHub Actions 更新並提交；Pages HTML 和發布用的歷史檔屬建置產物，不提交。Data Hub 與報表分離，讓其他專案只依賴行情，不必觸發或解析公開報表。

## Optional AI report digest (Phase 1, inactive by default)

Daily and weekly publication remains deterministic. The optional generation step
runs only on the main workflow, never in a visitor's browser. It requires both
the repository variable `MARKET_AI_DIGEST_ENABLED=true` and the Actions secret
`MARKET_CI_TOKEN`. Leave the variable off and the secret unset until the gateway
is formally approved, deployed and tested. No secret is needed for PR CI or a
local build.

The optional step sends only the dated public report source to the gateway
contract's logical `/reports/{group}/{date}/` identity. Site routes remain
`/daily/{date}/` and `/weekly/{date}/`. Successful schema-checked replies are
saved as static JSON in `docs/data/ai-digest/{group}/{date}.json`; the matching
report's source SHA-256 is checked at build time to prevent stale summaries.
The report build inserts escaped HTML with native expandable glossary terms and
requires no new visitor JavaScript, authentication or network request.

Disabled, missing-secret, timeout, malformed or unsuccessful responses emit a
fixed warning and do not block the report. Never run a real gateway request
before approval. Offline tests use synthetic responses; real model output
still needs editorial review for source accuracy, Taiwan Traditional Chinese and
absence of recommendations or predictions before activation.
