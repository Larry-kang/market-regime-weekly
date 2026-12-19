# 網站結構與資料流（已上線）

核對：2026-12-06。主題基準為 PR #17，新增能力依 PR #20（DCA）、PR #18（排行）維護。施工項目與來源見 [功能規劃](market-site-roadmap.md)。

## 入口與現況

| 路徑 | 內容與資料口徑 |
| --- | --- |
| `/` | 市場摘要、8 個核心標的的週期／短線與各自的完成收盤日、日週報入口、兩份已發布週報比較 |
| `/market/{btc,taiex,sp500,qqq,gold,us10y,dxy,vix}/` | 同批完成收盤行情重算的階段、短線、均線、RSI、MACD；資料不足或過舊不顯示新判斷 |
| `/observatory/` | BTC／QQQ 的短中長期描述與風險背景；BTC 情緒用 Alternative.me、QQQ 另顯示 VIX，不是美股恐懼貪婪指數 |
| `/dca/` | 不同標的、每月 vs 每週、單筆 vs 每月定投（附滾動起點）；可試算標的由有效資料檔產生，另有 9 條獨立參考序列；新台幣／美元、快速區間及自訂、含息切換（預設開啟） |
| `/asset-ranking/`、`/data/asset-size.json` | 觀察名單美元規模排行及同批機器可讀快照；按公司、ETF、加密、貴金屬切換；有合格規模才排名，並非全球榜 |
| `/daily/`、`/weekly/` 與日期子頁 | 保留當期產出時的日報／週報，不由最新行情覆寫既有歸檔 |
| `/data/universe.json`、`/data/latest.json` | 供下游重用的標的契約、價格與指標快照；以穩定 key 存取，日期勿視為即時 |
| `/assets/dca-history/*.csv.gz` | 同次網站建置發布的歷史行情；瀏覽器直接從本站讀取，不向行情供應商即時查價格 |

公開入口為 `http://market.larrykang.com/`。GitHub Pages 設定自訂網域，舊 github.io 路徑轉到它；網站設定的 canonical 是 HTTPS，但核對時 Pages 憑證尚未就緒、未開 Enforce HTTPS。不要把 canonical 當成可連線的證據。

Material for MkDocs 每個頁面共用主題與導覽。主題預設跟隨作業系統，頁首可切亮色、暗色並記住手動選擇；外觀不影響任何資料或試算。日報與週報歸入「報告歸檔」，原路徑保留。首頁與全站導覽有 [Larry Lab 工具大全](https://lab.larrykang.com/tools/) 的站外入口；Larry Lab 的首頁與工具大全也提供回到市場週報的入口。

## 程式與資料責任

| 層 | 檔案 | 責任 |
| --- | --- | --- |
| 資料蒐集 | `scripts/update_market_data.py`、`market_universe.py`、`market_snapshot.py` | Yahoo Finance 日線公開行情分發；更新並保存 gzip 歷史、產生 manifest／最新快照 |
| 保存層 | `data/market_history/`、`docs/data/` | 日線欄位 Date、OHLC、Adj Close、Volume；不含逐筆配息、股數、流通量、基金淨資產或金屬存量 |
| 歷史報表 | `scripts/generate_site.py`、`site_ext.py`、`validate_generated_site.py` | 按日／週從 cache 產生並驗證歷史快照；模板不授權交易 |
| 網站建置 | `mkdocs.yml`、`scripts/live_market_layout.py`、`close_date_layout.py`、`report_layout.py` | 依已保存且完成收盤的日線重算首頁與標的頁；不改回原始報表或採集 |
| 規模排行 | `scripts/asset_ranking_layout.py` | 建置時讀可選的證交所、Coin Metrics 與已保存的前一有效匯率；不寫回 Data Hub，沒有歷史排名封存，第三方來源故障只影響排行 |
| 觀察室 | `scripts/observatory.py`、`observatory_layout.py` | 共用收盤截點，情緒資料在 Pages 建置時可選抓取，失敗仍能發布其他內容 |
| 試算 | `scripts/dca_universe_layout.py`、`docs/assets/dca-core.js`、`dca-ui.js` | 動態選項、資料封裝、瀏覽器內計算與繪圖；參考圖不當成可交易標的 |

標的清單由 84 增至 147 條（含 63 條試算擴充）；實際有有效快取的項目才會顯示於 DCA，下游以各系列資料日期為準。非 TWD/USD 的跨市場個股目前只追蹤本幣日線，不允許用錯誤幣別進入 DCA。公開核心市場頁維持 8 個。週期與短線皆是描述性規則，不是經驗證的買入／賣出訊號。[#10](https://github.com/Larry-kang/market-regime-weekly/pull/10) 僅研究草稿。

## 例行更新

| 台灣時間 | Workflow | 更新 |
| --- | --- | --- |
| 週二至週六 07:17 | `update-market-data.yml` | 美股及背景序列；GLD／SLV 依美股收盤，不取代原本的期貨參考線 |
| 每日 08:27 | `update-market-data.yml` | 加密；所有幣只保存已完成的 UTC 日線 |
| 平日 13:53 | `update-market-data.yml` | 台股與上櫃 ETF（.TW／.TWO）依台灣交易日與台幣計價 |
| 上述 data refresh 成功後；平日 14:10 備援 | `generate-daily.yml` | 用 cache 產生所涵蓋台北交易日的日報；核心標的落後超過 1 個交易日則失敗 |
| 週一 09:05 | `generate-weekly.yml` | 用 cache 產生週報 |
| main push、成功的上述工作之後或手動 | `deploy.yml` | checkout main → MkDocs strict build → Pages；不保證與排程同分鐘上線 |
| PR 或手動 | `ci.yml` | Python、Node、strict build、連結／錨點檢查 |

三個時段共用同一個序列化 workflow，每次只查相應分組，但以所有舊有及新快取重新產生同一份快照。手動可選組別；既有限期備援仍可做全組增量刷新、有效期不變。新增標的為選配，單一來源暫時失敗時保留最近有效快取，不封鎖其他系列；必須看各標的的最後報價日期，不把 workflow 成功當成全部準時。
日線依市場區分完成時間；加密 UTC 日線在台灣 08:00 完成前一日。首頁與行情日期可以先前進，史料日期不會因此重寫。勿拿盤中 bar、休市日或缺值補做最新判斷。GitHub repo 公開但 Pages 由 main 部署；核對時 main 尚未設保護，不能假設所有更新都經 PR gate。規則若調整須保留採集存檔。

## 本次核對發現

- 舊 README 已寫 45 條，但清單漏列新增的 4 檔台股及 5 檔美股；本次補齊。
- 舊描述只提到日報和週報，漏列 DCA、觀察室、最新行情驅動的頁面、含息切換和主題；本文件列出。
- 舊部署描述把所有產物都當成 Git 提交；歷史、快照和報表有提交，Pages HTML 與打包行情是建置產物，不提交。
- 單筆 vs 定投和滾動起點位於原 DCA 頁；規模排行為單獨一頁；組合再平衡仍在規格階段。
- DCA 結果有餘額時才顯示「期末待買入現金」；指已計入累計投入、截至回測期末尚未買入的現金，納入期末價值且不計息。

### 頁首返回首頁與最新報告的圖文對比

- 將所有頁首的「Larry 市場觀測站」站名提供為普通首頁連結，保留相對網址與 Material 即時導覽；手機不必先開選單，鍵盤可用 Tab 與 Enter，捲動後入口仍可見。
- 首頁最新日報／週報卡片使用隨主題切換的正文顏色，不複用深色頁首背景變數。亮色與暗色均驗證文字與卡片背景至少 4.5:1，並確認日報及週報連結正常。
- 不改頁面結構、行情、排行搜尋、報表、試算、網址或部署設定。

## 主題切換

- `html[data-theme="classic|pixel"]` 控制主題，預設經典（無 JS 時無 `data-theme`，fallback 為經典）。
- 使用者選擇存於 `localStorage.mrw-theme`，跨分頁同步。
- `themes.css` 是**唯一**放置主題變數（`--th-*`）的檔案；每個主題對應一個 `html[data-theme="<id>"] body` 區塊，裸 `body` 即經典預設。
- 新增主題三步驟：① `themes.css` 加區塊 ② `mkdocs.yml` 的 `extra.theme_switch.themes` 註冊 ③ 若需裝飾另加 `<id>.css` 並**全部**限定在 `html[data-theme="<id>"]`。
- 像素字型 `@font-face` 只在 `pixel.css` 宣告，字體變數只在像素主題區塊使用 → 經典不會請求 woff2。
- a11y 規則（44px 觸控目標、焦點環、暗色連結對比、¶ 錨點等）集中在 `common.css`，兩主題共用。


## 響應式版面

- 所有內容頁共用固定頁首；桌機在同列顯示五個主要入口並標出目前頁面，窄螢幕使用既有選單。日報歸檔、各市場標的與 Larry Lab 仍可從首頁與選單進入。
- 所有內容頁使用首頁的同一個內容寬度和左右留白，包括日報與週報的入口、歷史歸檔、單篇報告、各標的頁和工具頁。不為左右側欄保留空間；多欄表有需要時可在表格內捲動，原有手機比較卡片照常顯示。
- 由 `scripts/rwd_preview_layout.py` 在建置時套用，`daily/`、`weekly/`、`market/` 會保留可收合目錄及報告樣式，但不使用另一個內容寬度；新報告自動沿用，無須修改生成器或逐頁加設定。不改資料、計算、排程或網址。

- 瀏覽器寬度回歸：先建置並把 `site/` 以本機 HTTP 伺服器（8250 埠）開啟，再執行 `python scripts/check_responsive_layout.py`（需要 Python Playwright 與 Chromium，可用 `--chromium` 指定執行檔）。逐頁比對首頁邊界，檢查固定頂欄／選單、表格捲動與手機卡片；可用 `--widths`、`--themes` 縮小範圍。


## 歷史績效排行（DCA 子頁）

- `/dca/ranking/` 不加主導覽。MkDocs 從現有 gzip 快取建置 8 個市場／期別 JSON，前端每次只載一片；不呼叫行情供應商、不改排程。
- 分類採明列的掛牌白名單；單筆與每月定額共用首個可交易收盤、最後估值日，日線缺漏或匯率過舊即排除。標的最大回撤不是帳戶回撤。
- 日曆沿用既有交易所規則，另記錄已查證的歷史特殊休市（[2023/08/03 證交所](https://www.twse.com.tw/staticFiles/news/news/tsecnews/ff80808189aab60c0189b66d9ae4008e.pdf)、[2024/07/24–25](https://www.taifex.com.tw/enl/eng11/newsDetail?idx=8785&newsType=1)、[2024/10/02–03](https://www.taifex.com.tw/enl/eng11/newsDetail.do?idx=8925&thetype=2)、[2024/10/31 證交所](https://www.twse.com.tw/staticFiles/news/news/tsecnews/8a8216d69236c2e30192dd523eb10329.pdf)、[2026/07/10 期交所](https://www.taifex.com.tw/cht/11/announcement?show=m4)）。如 [2025/08/01](https://wwwc.twse.com.tw/staticFiles/news/news/tsecnews/8a8216d697fc438f01986509bb4201e6.pdf) 確實交易但個股的快取與 Yahoo 回抓都缺日，不可當休市。
- 資料擴充由獨立 PR 驗新標的，分組繼續沿用既有採集；僅收錄經確認的日線，不以合成歷史墊排名。
