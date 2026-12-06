---
hide:
  - toc
---

# DCA 歷史試算

同一筆預算，看看買不同標的，或改成每週扣款，歷史結果會差多少。

<section class="dca-tool" data-dca aria-label="定期定額歷史試算">
<form class="dca-controls" aria-label="比較設定">
  <fieldset class="dca-modes">
    <legend>比較方式</legend>
    <label><input type="radio" name="mode" value="assets" checked><span>不同標的</span></label>
    <label><input type="radio" name="mode" value="frequency"><span>每月 vs 每週</span></label>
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
    <label><span data-first-label>標的 A</span><select name="assetA"><option value="BTC-USD">BTC</option><option value="ETH-USD">ETH</option><option value="QQQ">QQQ</option><option value="IBIT">IBIT</option></select></label>
    <label data-second>標的 B<select name="assetB"><option value="QQQ">QQQ</option><option value="BTC-USD">BTC</option><option value="ETH-USD">ETH</option><option value="IBIT">IBIT</option></select></label>
    <label>每月預算（USD）<input name="budget" type="number" inputmode="decimal" min="0.05" max="1000000" step="0.01" value="300" required></label>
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
    <h2 id="dca-results">比較結果</h2>
    <p data-period></p>
  </header>
  <div data-metrics class="dca-metrics"></div>
  <figure class="dca-figure">
    <figcaption>資產價值與累計投入 <small>USD</small></figcaption>
    <ul data-legend class="dca-legend"></ul>
    <div data-chart></div>
  </figure>
</section>
</section>

## 試算口徑

- 全部標的以美元比較，採歷史調整後收盤價，允許零股。不納入手續費、稅、滑價、匯率或現金利息；ETF 的除權息調整已反映在報價，沒有另加配息。來源：[本專案已公開的歷史日線](https://github.com/Larry-kang/market-regime-weekly/tree/main/data/market_history)，[調整後收盤價說明](https://help.yahoo.com/kb/SLN28256.html)。
- 月扣以每月 1 日為排程日；週扣將同一月預算平均分在該月各星期一，尾差以美分分配。兩者都在排程當日或當月下一個可用收盤價買入；當月不再有報價時，該筆保留為現金。週扣與月扣的期末累計投入相同。
- 計算只接受已結束的月份。YTD 從今年 1 月算到最新一個可比較的完整月份；「最長」使用兩組設定共用的最新連續歷史期間。期末估值沿用各標的於該期最後可用報價，結果會標示報價日。最大回撤用標的的調整後收盤序列計算，不拿未扣款的時間或追加投入影響回撤。
- 這是歷史情境試算，不是預測或投資建議。投入金額與試算結果只留在瀏覽器；下載歷史報價時，GitHub 會收到所選標的的檔案請求。
