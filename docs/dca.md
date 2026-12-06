# DCA 歷史試算

用相同期間和每月預算，比較不同標的，或看同一標的每週扣款和每月扣款的差別。

<section class="dca-tool" data-dca aria-label="定期定額歷史試算">
<form>
  <fieldset>
    <legend>比較方式</legend>
    <label><input type="radio" name="mode" value="assets" checked> 不同標的，同樣每月投入</label>
    <label><input type="radio" name="mode" value="frequency"> 同一標的，每週 vs 每月</label>
  </fieldset>
  <div class="dca-fields">
    <label>標的 A<select name="assetA"><option value="BTC-USD">BTC</option><option value="ETH-USD">ETH</option><option value="QQQ">QQQ</option><option value="IBIT">IBIT</option></select></label>
    <label data-second>標的 B<select name="assetB"><option value="QQQ">QQQ</option><option value="BTC-USD">BTC</option><option value="ETH-USD">ETH</option><option value="IBIT">IBIT</option></select></label>
    <label>開始月份<input name="from" type="month" required></label>
    <label>結束月份<input name="to" type="month" required></label>
    <label>每月投入（美元）<input name="budget" type="number" inputmode="decimal" min="0.05" max="1000000" step="0.01" value="300" required></label>
  </div>
  <button type="submit">執行模擬</button>
</form>
<p data-status role="status" aria-live="polite"></p>
<noscript><p>試算在瀏覽器執行，請啟用 JavaScript。</p></noscript>
<section data-results hidden aria-labelledby="dca-results">
  <h2 id="dca-results">比較結果</h2>
  <p data-period></p>
  <div data-metrics class="dca-metrics"></div>
  <figure class="dca-figure">
    <figcaption>資產價值（含未投入現金）與累計投入</figcaption>
    <div data-chart></div><ul data-legend class="dca-legend"></ul>
  </figure>
</section>
</section>

## 試算口徑

- 全部標的以美元比較，採歷史調整後收盤價，允許零股。不納入手續費、稅、滑價、匯率或現金利息；ETF 的除權息調整已反映在報價，沒有另加配息。來源：[本專案已公開的歷史日線](https://github.com/Larry-kang/market-regime-weekly/tree/main/data/market_history)，[調整後收盤價說明](https://help.yahoo.com/kb/SLN28256.html)。
- 月扣以每月 1 日為排程日；週扣將同一月預算平均分在該月各星期一，尾差以美分分配。兩者都在排程當日或當月下一個可用收盤價買入；當月不再有報價時，該筆保留為現金。週扣與月扣的期末累計投入相同。
- 計算只接受已結束的月份。期末估值沿用各標的於該期最後可用報價，結果會標示報價日。最大回撤用標的的調整後收盤序列計算，不拿未扣款的時間或追加投入影響回撤。
- 這是歷史情境試算，不是預測或投資建議。投入金額與試算結果只留在瀏覽器；下載歷史報價時，GitHub 會收到所選標的的檔案請求。
