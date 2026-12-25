---
hide:
  - toc
---

# 歷史績效排行

依掛牌市場、類別與期間比較歷史報酬。切到定期定額並勾選兩檔，可帶回 DCA 試算。

<nav class="performance-subnav" aria-label="DCA 工具">
  <a href="../">歷史試算</a>
  <a href="./" aria-current="page">歷史績效排行</a>
  <div class="dca-wake" data-dca-wake hidden>
    <button type="button" aria-pressed="false" aria-describedby="dca-wake-status">螢幕常亮</button>
    <span id="dca-wake-status" data-wake-status role="status" aria-live="polite">已關閉</span>
  </div>
</nav>

<section class="performance-ranking" data-performance-ranking aria-label="歷史績效排行工具">

<section class="perf-panel perf-controls" aria-labelledby="perf-controls-heading">
  <h2 id="perf-controls-heading" class="perf-visually-hidden">檢視條件</h2>
  <form data-ranking-form class="perf-tool-form" aria-label="排行檢視條件">
    <div class="perf-tool-row perf-tool-primary">
      <fieldset class="perf-fieldset perf-tool-group">
        <legend>市場</legend>
        <span class="perf-tool-label" aria-hidden="true">市場</span>
        <div class="perf-options">
          <label class="perf-choice"><input type="radio" name="market" value="tw" checked><span>台股</span></label>
          <label class="perf-choice"><input type="radio" name="market" value="us"><span>美股</span></label>
        </div>
      </fieldset>
      <button type="button" class="perf-tool-toggle" data-filter-toggle aria-expanded="false" aria-controls="perf-tool-types perf-tool-secondary">
        <span data-filter-toggle-label>篩選</span><span aria-hidden="true"> ▾</span>
      </button>
      <fieldset class="perf-fieldset perf-tool-group perf-tool-types" id="perf-tool-types">
        <legend>類別</legend>
        <span class="perf-tool-label" aria-hidden="true">類別</span>
        <div class="perf-options">
          <label class="perf-choice"><input type="radio" name="type" value="etf" checked><span>非槓桿 ETF</span></label>
          <label class="perf-choice"><input type="radio" name="type" value="stock"><span>個股</span></label>
          <label class="perf-choice"><input type="radio" name="type" value="leveraged"><span>每日槓桿 ETF</span></label>
        </div>
      </fieldset>
    </div>
    <p class="perf-tool-summary" data-current-view aria-live="polite"></p>
    <div class="perf-tool-row perf-tool-secondary" id="perf-tool-secondary">
      <fieldset class="perf-fieldset perf-tool-group">
        <legend>投資方式</legend>
        <span class="perf-tool-label" aria-hidden="true">投資方式</span>
        <div class="perf-options">
          <label class="perf-choice"><input type="radio" name="mode" value="lump" checked><span>單筆持有</span></label>
          <label class="perf-choice"><input type="radio" name="mode" value="dca"><span>定期定額</span></label>
        </div>
      </fieldset>
      <fieldset class="perf-fieldset perf-tool-group">
        <legend>期間（年）</legend>
        <span class="perf-tool-label" aria-hidden="true">期間</span>
        <div class="perf-options">
          <label class="perf-choice"><input type="radio" name="years" value="1"><span>1 年</span></label>
          <label class="perf-choice"><input type="radio" name="years" value="3" checked><span>3 年</span></label>
          <label class="perf-choice"><input type="radio" name="years" value="5"><span>5 年</span></label>
          <label class="perf-choice"><input type="radio" name="years" value="10"><span>10 年</span></label>
        </div>
      </fieldset>
      <fieldset class="perf-fieldset perf-tool-group" data-subtype-field>
        <legend>ETF 子類別</legend>
        <span class="perf-tool-label" aria-hidden="true">ETF 子類</span>
        <div class="perf-options">
          <label class="perf-select-label">
            <span class="perf-visually-hidden">ETF 子類別</span>
            <select data-subtype-select name="subtype" aria-label="ETF 子類別">
              <option value="all" selected>全部</option>
            </select>
          </label>
        </div>
      </fieldset>
      <details class="perf-advanced perf-tool-more">
        <summary>更多設定 <span aria-hidden="true">&nbsp;▾</span></summary>
        <div class="perf-advanced-body">
          <fieldset class="perf-fieldset perf-tool-group">
            <legend>計價幣別</legend>
        <span class="perf-tool-label" aria-hidden="true">計價幣別</span>
            <div class="perf-options">
              <label class="perf-choice"><input type="radio" name="currency" value="auto" checked><span>自動（依市場）</span></label>
              <label class="perf-choice"><input type="radio" name="currency" value="TWD"><span>TWD</span></label>
              <label class="perf-choice"><input type="radio" name="currency" value="USD"><span>USD</span></label>
            </div>
          </fieldset>
          <fieldset class="perf-fieldset perf-tool-group">
            <legend>配息處理</legend>
        <span class="perf-tool-label" aria-hidden="true">配息處理</span>
            <div class="perf-options">
              <label class="perf-choice"><input type="radio" name="basis" value="adjusted" checked><span>含息（調整後價格）</span></label>
              <label class="perf-choice"><input type="radio" name="basis" value="price"><span>不含息（價格）</span></label>
            </div>
          </fieldset>
        </div>
      </details>
    </div>
  </form>
</section>

<section aria-labelledby="perf-results-heading">
  <div class="perf-panel perf-toolbar-panel">
    <div class="perf-toolbar">
      <div>
        <h2 id="perf-results-heading" data-results-heading tabindex="-1">排行結果</h2>
        <p class="perf-selection-hint" data-selection-hint aria-live="polite" hidden></p>
      </div>
      <div class="perf-tool-result-meta">
        <span class="perf-tool-quote" data-quote-summary></span>
        <label class="perf-sort">排序 <select data-ranking-sort><option value="return">累計報酬</option><option value="drawdown">最大回撤較小</option></select></label>
      </div>
      <a class="perf-btn-primary" data-compare-link href="../" hidden>前往 DCA 比較 <span aria-hidden="true">→</span></a>
    </div>
    <div class="perf-compare-msg" data-compare-msg role="status" hidden>
      <p data-compare-text></p>
    </div>
  </div>

  <p class="perf-bench" data-market="tw" data-benchmark hidden>
    <span class="perf-bench-label">參考基準：</span>
    <strong data-benchmark-name></strong>
    <span class="perf-bench-val" data-benchmark-value></span>
    <span class="perf-bench-note">基準採與排行相同的期間、投資方式與口徑計算，不是績效保證。</span>
  </p>

  <p class="perf-coverage-line" data-coverage>正在載入涵蓋期間…</p>

  <p class="perf-status" data-status role="status" aria-live="polite">正在載入排行資料…</p>

  <div class="perf-state perf-error" data-error hidden role="alert">
    <h3>排行資料載入失敗</h3>
    <p data-error-text>暫時無法載入排行資料。</p>
    <button type="button" class="perf-btn-ghost" data-retry>重試</button>
  </div>

  <div class="perf-state perf-empty" data-empty hidden>
    <h3>此組合尚無可顯示的標的</h3>
    <p>目前選擇的市場、類別、期間與口徑組合沒有可顯示的標的。請改選其他條件，或回到預設檢視。</p>
    <button type="button" class="perf-btn-ghost" data-shorter hidden>同一分類，改看 1 年</button>
    <button type="button" class="perf-btn-ghost" data-reset>回到預設檢視（台股・非槓桿 ETF・3 年）</button>
  </div>

  <div class="perf-table-card" data-table-card hidden>
    <table class="perf-table">
      <caption data-caption>依累計報酬排序</caption>
      <thead>
        <tr>
          <th scope="col">排名</th>
          <th scope="col">標的</th>
          <th scope="col" class="perf-num" data-return-heading>累計報酬</th>
          <th scope="col" class="perf-dd">標的最大回撤</th>
          <th scope="col" class="perf-compare-head">加入比較</th>
        </tr>
      </thead>
      <tbody data-ranking-body class="perf-ranking-body"></tbody>
    </table>
  </div>

  <button type="button" class="perf-btn-ghost perf-show-more" data-show-more hidden>顯示更多</button>

  <details class="perf-panel perf-coverage-details" data-coverage-details>
    <summary>涵蓋範圍與未納入清單</summary>
    <div class="perf-foldout-body">
      <dl class="perf-coverage-grid">
        <div>
          <dt>資料期間</dt>
          <dd data-coverage-period>—</dd>
        </div>
        <div>
          <dt>估值日</dt>
          <dd data-coverage-valuation>—</dd>
        </div>
        <div>
          <dt>本組合標的</dt>
          <dd data-coverage-count>—</dd>
        </div>
        <div>
          <dt>未納入（此類別）</dt>
          <dd data-coverage-excluded>—</dd>
        </div>
      </dl>
      <div data-excluded-wrap hidden>
        <h3>未納入標的</h3>
        <ul class="perf-excluded-list" data-excluded-list></ul>
      </div>
      <p data-excluded-empty>此類別沒有未納入的標的。</p>
    </div>
  </details>
</section>

<noscript><p>排行需要在瀏覽器執行，請啟用 JavaScript。</p></noscript>

</section>

## 口徑與注意事項

- 「累計報酬」為所選期間與投資方式（單筆持有或定期定額）下的歷史結果；「標的最大回撤」是標的本身在期間內的最大跌幅，不是定期投入後帳戶價值的跌幅。過去報酬不代表未來結果，本頁也不是投資建議。
- 計價幣別預設「自動（依市場）」：台股以 TWD、美股以 USD 計價；手動指定幣別時，排行改用該幣別的資料組。配息處理預設含息（調整後價格），切換為不含息時改用價格資料組。
- 參考基準是中性對照線，採與排行相同的期間、投資方式與口徑計算；沒有基準資料的組合不會顯示基準數字。
- 未納入清單只列所選類別中因歷史不足（history）、缺少交易日日線（missing_session）或缺少匯率（fx）而未列入排行的標的。
- 勾選恰好 2 檔且投資方式為定期定額時，可前往 DCA 歷史試算比較；單筆持有的兩檔比較尚未支援。
- 每頁先顯示 20 檔，其餘標的可按「顯示更多」逐頁展開。資料期間與估值日以排行上方的涵蓋範圍為準。

- 同市場所有標的共用已完成的月份與估值日。單筆在首月首個交易日投入，定期定額在每月首個交易日買入同額。缺報價不往前補，不將休市當成一筆交易。
- 匯率採早於交易日且不超過 7 天的最近收盤；含息以調整收盤估算。回測不含個人稅、費用及滑價。非歷史成分股名單，可能有存續者偏差，也不是全市場排名。
- 排行沿用本站日線快取；掛牌市場不等於成分市場。反向、混合槓桿、商品及加密商品不與這三個主榜混排。
