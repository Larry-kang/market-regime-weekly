# 資產規模排行

把觀察名單中的上市公司和加密資產換成美元，放在同一張表看規模。這不是全球榜，也不是報酬率排行。可切換公司、ETF、加密資產或貴金屬。

{{ asset-ranking }}

## 怎麼算

- **台股普通股**：證交所公布的收盤價 × 普通股發行股數，再用收盤日前最近可用的 USD/TWD 歷史匯率換算。股數與收盤可能不是同一天，兩種日期都可展開查看。台積電股票和 ADR 不重複列入。
- **美股**：有核實的發行商普通股數才用完成收盤估算。股數依財報日期，不是即時股數，超過 120 天停排。
- **ETF**：從發行商讀 IVV 基金淨資產、SPY 資產管理規模（AUM）；兩者依來源日期公開。
- **加密資產**：Coin Metrics 公布的美元流通市值（CapMrktCurUSD）。保留來源的 UTC 日期，不使用未完成日線。
- 股票休市日沿用最近交易日。不同市場資料不保證同時間；缺值或過舊就不排名，沒有補零。金銀需可驗證的現貨與存量估計，不能用期貨價格代替。缺規模就留在「規模待補」。

資料來源：[證交所上市公司基本資料](https://data.gov.tw/dataset/18419)、[證交所個股日成交資訊](https://data.gov.tw/dataset/11549)、本站已採集的 USD/TWD，以及 [Coin Metrics Community Data](https://docs.coinmetrics.io/packages/coin-metrics-community-data)（[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)，用於非商業研究展示）。
