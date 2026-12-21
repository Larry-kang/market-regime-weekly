# 2026-12-18 TWSE open-data backfill

Scope: three raw daily rows for 0051.TW, 0052.TW and 00692.TW, traded 2026-12-18 Taipei.

Original information: Taiwan Stock Exchange Corporation, from the Financial Supervisory Commission Securities and Futures Bureau [listed stock daily trades dataset](https://data.gov.tw/dataset/11549), [TWSE OpenAPI](https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL), provider date 1151218, retrieved on 2026-12-21 Taipei. These three raw rows are used under the [Open Government Data License v1.0](https://data.gov.tw/license). Adaptation by Larry Market Observation Station; no affiliation or endorsement.

The TWSE [corporate actions table](https://www.twse.com.tw/rwd/zh/exRight/TWT49U?endDate=20261218&response=html&startDate=20261218) lists none of the three symbols. For each, official closing price less the reported change equals the preceding session close, and the existing preceding adjusted close equals its close to market cent precision. The new terminal adjusted close is thus set to its raw close. Prior rows were not changed, and the sixteen 2025-08-01 gaps remain unfilled.
