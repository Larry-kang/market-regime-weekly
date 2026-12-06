"""Render only the signal research page; leave official report pages untouched."""
from html import escape
from pathlib import Path
from runpy import run_path

model = run_path(str(Path(__file__).with_name("signal_lab.py")))


def pct(number):
    return "—" if number is None else f"{number:+.1f}%"


def on_page_content(html, page, config, files):
    if page.file.src_uri != "signal-lab.md":
        return html
    body = []
    for asset, data in model["evaluate"]().items():
        risk = data["risk"]
        vol = risk["20d_vol_percentile"]
        vol_label = "—" if vol is None else f"{vol:.0f}"
        risk_label = ("行情過期，暫停顯示風險摘要" if data["is_stale"] else
                      f"52 週回撤：{pct(risk['52w_drawdown'])}；20 筆波動百分位：{vol_label}")
        body.append(f'<section class="signal-lab-asset" aria-label="{asset} 訊號"><h2>{asset}</h2>'
                    f'<p>最近可用資料：{data["date"] or "—"}｜{risk_label}</p><div class="signal-lab-grid">')
        for horizon, values in data["horizons"].items():
            _, title = model["HORIZONS"][horizon]
            key, reason = values["signal"]
            name = model["LABELS"][key] if key != "unavailable" else "暫無訊號"
            prefix = "候選：" if key != "unavailable" else ""
            body.append(f'<section class="signal-lab-card"><h3>{title}</h3><strong>{prefix}{name}</strong>'
                        f'<p>{escape(reason)}</p><details><summary>歷史報酬與回撤</summary><dl>')
            for key, label in (("buy", "買入"), ("hold", "持有／觀望"), ("sell", "賣出"), ("baseline", "所有期間")):
                v = values["history"].get(key)
                if not v:
                    body.append(f"<dt>{label}</dt><dd>0 筆</dd>")
                    continue
                thin = "（樣本少）" if v["n"] < 20 else ""
                spread = f"；中間 50% {pct(v['iqr'][0])} 至 {pct(v['iqr'][1])}" if v["iqr"] else ""
                body.append(f"<dt>{label}</dt><dd>{v['n']} 筆{thin}，報酬中位數 {pct(v['median_return'])}{spread}；"
                            f"最大回撤中位數 {pct(v['median_drawdown'])}</dd>")
            body.append("</dl></details></section>")
        body.append("</div></section>")
    return html.replace("<p>{{ signal_lab }}</p>", "\n".join(body))
