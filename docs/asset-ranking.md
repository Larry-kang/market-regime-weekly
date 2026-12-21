# 資產規模排行

比較本站觀察名單中已核實的資產規模，按美元由大到小排序。這不是全球榜，也不是報酬率排行。

{{ asset-ranking }}

## 資料來源與算法

- **貴金屬（黃金）**：採用世界黃金協會（World Gold Council）季度地上存量估計（224,200 公噸，換算每公噸 32,150.7466 金衡盎司）× 本站已採集之黃金期貨（`GC=F`）最新收盤價。白銀因尚無穩定更新的現行存量基準，暫列「規模待補」；鉑（`PL=F`）、鈀（`PA=F`）、銅（`HG=F`）僅提供日線價格，不列入規模排行。
- **台股普通股（上市＋上櫃前 100 大）**：證交所（TWSE）與櫃買中心（TPEx）公布的收盤價 × 普通股發行股數，再用收盤日前最近可用的 USD/TWD 歷史匯率換算。股數與收盤可能不是同一天，股數基準日見下方來源明細。台積電股票和 ADR 不重複列入。
- **美股（S&P 500 ＋ Nasdaq-100 全量宇宙）**：已收盤的價格 × SEC EDGAR（10-K／10-Q `dei:EntityCommonStockSharesOutstanding`）經核實的流通在外普通股數，不用含息還原價。同公司多股別（如 `GOOG`/`GOOGL`、`FOX`/`FOXA`、`NWS`/`NWSA`）僅保留主股別不重複計入；台積電 ADR（`TSM`）不與 `2330.TW` 重複計算。外國發行人（20-F 如 `ASML`、`ARM`、`PDD`、`SHOP`）或 SEC 封面未提供單一合計總股數之多股別公司不捏造數值，清楚標示於「規模待補」；股數超過 120 天、拆股後股數基礎尚未更新或行情過舊時，暫停排名。
- **ETF（美股 46 檔＋台股 23 檔＝69 檔）**：美股 ETF 優先讀取發行商官方頁（SSGA SPY、iShares IVV、NEOS BTCI）與 Yahoo Finance 公布的美元總資產規模（`totalAssets`／`netAssets`；註：Vanguard 多股別基金如 `VOO`、`VTI` 等在 Yahoo Finance 呈現整體基金淨資產）；台股上市（`.TW`）與上櫃（`.TWO`）ETF 採用證交所／櫃買中心官方 ETF 發行受益權單位數 × 淨值（備援：證交所 `t187ap47_L` 發行單位數 × 收盤價），並依收盤日前最近可用的 USD/TWD 匯率換算美元。每日建置自動更新並附本機快照備援；無可核實規模者放「規模待補」，不捏造數值。
- **加密資產（前 20 大，排除穩定幣與代幣化／封裝資產）**：採用 CoinGecko 公布的美元流通市值（市場即時口徑，附 UTC 更新日期）；若 CoinGecko 暫時無法連線，則以 Coin Metrics Community Data 作為 BTC／ETH 的備援來源。
- 股票休市日沿用最近交易日。不同市場資料不保證同時間；缺值或過舊就不排名，沒有補零。缺規模就留在「規模待補」。

資料來源：[World Gold Council](https://www.gold.org/goldhub/data/how-much-gold)、[證交所上市公司基本資料](https://data.gov.tw/dataset/18419)、[證交所個股日成交資訊](https://data.gov.tw/dataset/11549)、[櫃買中心上櫃公司基本資料與收盤行情](https://www.tpex.org.tw/openapi/)、本站已採集的 USD/TWD，以及 [CoinGecko](https://www.coingecko.com/)（備援：[Coin Metrics Community Data](https://docs.coinmetrics.io/packages/coin-metrics-community-data)，[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)）。

{{ asset-ranking-sources }}
