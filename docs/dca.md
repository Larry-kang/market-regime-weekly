---
hide:
  - toc
---

# DCA 歷史試算

<nav class="performance-subnav" aria-label="DCA 工具">
  <a href="./" aria-current="page">歷史試算</a>
  <a href="./ranking/">歷史績效排行</a>
  <div class="dca-wake" data-dca-wake hidden>
    <button type="button" aria-pressed="false" aria-describedby="dca-wake-status">螢幕常亮</button>
    <span id="dca-wake-status" data-wake-status role="status" aria-live="polite">已關閉</span>
  </div>
</nav>

同一筆預算，標的 A 與標的 B 各自可選每月、每週或單筆投入，看看換標的或換投入方式，歷史結果會差多少。

<section class="dca-tool" data-dca data-tw-closures="{{ DCA_TW_CLOSURES }}" aria-label="定期定額歷史試算">
<form class="dca-controls" aria-label="比較設定">
  <fieldset class="dca-ranges">
    <legend>一鍵比較</legend>
    <div class="dca-presets">
      <button type="button" data-pair="2330.TW,TSM">台積電 vs ADR</button>
      <button type="button" data-pair="2330.TW,NVDA">台積電 vs 輝達</button>
      <button type="button" data-pair="AAPL,MSFT">Apple vs Microsoft</button>
      <button type="button" data-pair="0050.TW,QQQ">0050 vs QQQ</button>
      <button type="button" data-pair="BTC-USD,QQQ">BTC vs QQQ</button>
      <button type="button" data-same-lump>同一標的：單筆 vs 定投</button>
      <button type="button" data-same-weekly>同一標的：每月 vs 每週</button>
    </div>
  </fieldset>
  <fieldset class="dca-ranges" aria-describedby="dca-coverage">
    <legend>比較區間</legend>
    <div class="dca-presets">
      <button type="button" data-range="ytd" aria-pressed="false" disabled>YTD</button>
      <button type="button" data-range="1y" aria-pressed="false" disabled>1 年</button>
      <button type="button" data-range="3y" aria-pressed="false" disabled>3 年</button>
      <button type="button" data-range="5y" aria-pressed="false" disabled>5 年</button>
      <button type="button" data-range="10y" aria-pressed="false" disabled>10 年</button>
      <button type="button" data-range="max" aria-pressed="false" disabled>最長</button>
    </div>
    <p class="dca-coverage" id="dca-coverage">正在確認所選標的有資料的月份。</p>
  </fieldset>
  <div class="dca-fields">
    <div class="dca-asset-field"><span>標的 A</span><input type="search" data-filter="assetA" aria-label="搜尋標的 A" aria-describedby="assetA-search-hint" placeholder="搜尋代號或名稱"><button type="button" class="dca-clear-search" data-clear="assetA" aria-label="清除搜尋標的 A" hidden>清除搜尋</button><label for="dca-assetA" class="dca-selected-label">目前選定</label><select id="dca-assetA" name="assetA" aria-label="目前選定標的 A">{{ DCA_OPTIONS_A }}</select><small id="assetA-search-hint" class="dca-search-hint" data-hint role="status" aria-live="polite"></small><div class="dca-style-toggle" data-style-group role="radiogroup" aria-label="標的 A 投入方式"><label><input type="radio" name="styleA" value="monthly" checked><span>每月</span></label><label><input type="radio" name="styleA" value="weekly"><span>每週</span></label><label><input type="radio" name="styleA" value="lump"><span>單筆</span></label></div></div>
    <div class="dca-asset-field" data-second><span>標的 B</span><input type="search" data-filter="assetB" aria-label="搜尋標的 B" aria-describedby="assetB-search-hint" placeholder="搜尋代號或名稱"><button type="button" class="dca-clear-search" data-clear="assetB" aria-label="清除搜尋標的 B" hidden>清除搜尋</button><label for="dca-assetB" class="dca-selected-label">目前選定</label><select id="dca-assetB" name="assetB" aria-label="目前選定標的 B">{{ DCA_OPTIONS_B }}</select><small id="assetB-search-hint" class="dca-search-hint" data-hint role="status" aria-live="polite"></small><div class="dca-style-toggle" data-style-group role="radiogroup" aria-label="標的 B 投入方式"><label><input type="radio" name="styleB" value="monthly" checked><span>每月</span></label><label><input type="radio" name="styleB" value="weekly"><span>每週</span></label><label><input type="radio" name="styleB" value="lump"><span>單筆</span></label></div></div>
    <label>比較幣別<select name="currency"><option value="TWD">新台幣（TWD）</option><option value="USD">美元（USD）</option></select></label>
    <label><span data-budget-label>每月預算（TWD）</span><input name="budget" type="number" inputmode="decimal" min="0.05" max="1000000" step="0.01" value="10000" required><small class="dca-lump-hint" data-lump-budget hidden></small></label>
  </div>
  <div class="dca-dividend">
    <label><input type="checkbox" name="includeDividends" checked aria-describedby="dca-dividend-hint"><span>含息再投入</span></label>
    <p id="dca-dividend-hint">取消後只看價格變動，不計配息；BTC 等無配息標的通常不受影響。</p>
  </div>
  <details class="dca-custom">
    <summary>自訂起訖月份</summary>
    <div class="dca-fields">
      <label>開始月份<input name="from" type="month" required></label>
      <label>結束月份<input name="to" type="month" required></label>
    </div>
  </details>
  <button class="dca-submit" type="submit">更新比較 <span aria-hidden="true">→</span></button>
</form>
<p class="dca-status" data-status role="status" aria-live="polite"></p>
<noscript><p>試算在瀏覽器執行，請啟用 JavaScript。</p></noscript>
<section data-results hidden aria-labelledby="dca-results">
  <header class="dca-results-head">
    <h2 id="dca-results" tabindex="-1">比較結果</h2>
    <p data-period></p>
    <p data-lump-note hidden></p>
  </header>
  <div data-metrics class="dca-metrics"></div>
  <figure class="dca-figure">
    <figcaption>資產價值與累計投入 <small data-currency-unit>TWD</small></figcaption>
    <ul data-legend class="dca-legend"></ul>
    <div data-chart></div>
  </figure>
  <details class="dca-custom" data-rolling hidden>
    <summary>換個月開始，結果會不同嗎？</summary>
    <p></p>
  </details>
</section>
</section>


<section class="dca-reference" data-dca-reference aria-labelledby="dca-reference-title">
  <h2 id="dca-reference-title">市場基準與背景走勢</h2>
  <div class="dca-fields">
    <label>觀察序列<select data-reference-picker>{{ DCA_REFERENCE_OPTIONS }}</select></label>
    <label>期間<select data-reference-range><option value="30">近 30 天</option><option value="90" selected>近 90 天</option><option value="365">近 1 年</option></select></label>
  </div>
  <p data-reference-output role="status"></p>
  <div data-reference-chart></div>
  <p>各圖保留序列自身的單位，不計算定投績效。黃金和白銀採期貨報價序列，未模擬換倉；VIX、殖利率和匯率只作為市場背景。</p>
</section>

## 試算口徑

- 兩組都使用同一比較幣別與同一預算（預設 TWD，可切 USD）。外幣標的用報價日期之前最近的 USD/TWD 歷史匯率（最多回看 7 個日曆日）換算買入與估值；缺匯率時縮短可用期間，不用今日匯率補。使用同一幣別且無需換匯的組合不依賴匯率。估值隨各標的下一筆報價重算，休市不假造報價。
- 預設「含息再投入」使用調整後收盤價（Adj Close）近似配息再投入，不另加配息。取消勾選藉收盤價（Close）比較單純的價格變動，保留來源已做的拆股／分割調整。兩種模式使用同一組具備兩種報價的日期，均模擬零股，不含手續費、稅、滑價或現金利息。大盤指數、期貨序列、VIX、DXY、殖利率和匯率不是定投標的。來源：[已公開的歷史日線](https://github.com/Larry-kang/market-regime-weekly/tree/main/data/market_history)。 2026/12/18 的 0051、0052、00692 三筆補檔，原始資料由臺灣證券交易所提供，取自金管會證期局[開放資料集](https://data.gov.tw/dataset/11549)，依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)利用。 2010/07/18–2014/09/16 的 BTC 價格採用 Coin Metrics 美元參考價（CC BY-NC 4.0，僅供非商業研究展示，不代表當時實際成交價）；2014/09/17 起接軌 Yahoo Finance 日線。
- 月扣以每月 1 日為排程日；週扣將同一月預算平均分在該月各星期一，尾差以所選幣別的最小試算單位（0.01）分配。兩者都在排程當日或當月下一個可用收盤價買入；當月不再有報價時，該筆保留為現金。期末有餘額才顯示「期末待買入現金」；它已計入累計投入和期末價值，不計息。週扣與月扣的期末累計投入相同。
- 標的 A 與標的 B 各自可選每月、每週或單筆；單筆在起始月第一個可用收盤投入「完整月數 × 月預算」，兩組期末累計投入相同。A、B 可選同一標的，但投入方式必須不同，例如同一標的的單筆 vs 每月、單筆 vs 每週或每月 vs 每週。投入方式不同時，圖上分別畫出兩組累計投入。同一標的且一邊為單筆、另一邊為每月或每週時，提供滾動起點統計；滾動起點只計相同長度的有效歷史視窗，單筆領先比例不是未來勝率。
- 計算只接受已結束的月份。YTD 從今年 1 月算到最新一個可比較的完整月份；「最長」使用兩組設定共用的最新連續歷史期間。期末估值沿用各標的於該期最後可用報價，結果會標示報價日。最大回撤用換成比較幣別後、所選口徑的收盤序列計算，不拿未扣款的時間或追加投入影響回撤。
- 這是歷史情境試算，不是預測或投資建議。投入金額與試算結果只留在瀏覽器；歷史報價只從本站下載。
