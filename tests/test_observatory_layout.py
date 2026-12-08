"""Layout contract for the 市場觀察室 comparison table, sentiment chart and the CSS fixes it relies on."""
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from runpy import run_path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
layout = run_path(str(ROOT / "scripts/observatory_layout.py"))
CSS = {name: (ROOT / "docs/stylesheets" / name).read_text(encoding="utf-8")
       for name in ("extra.css", "themes.css", "common.css", "pixel.css", "observatory.css") if (ROOT / "docs/stylesheets" / name).exists()}
VOID = {"br", "hr", "img", "input", "meta", "link", "path", "rect", "circle", "polyline"}


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.kids, self.text = tag, dict(attrs), parent, [], []

    def walk(self):
        yield self
        for kid in self.kids:
            yield from kid.walk()

    def find(self, tag, cls=None):
        return [n for n in self.walk() if n.tag == tag and (cls is None or cls in n.attrs.get("class", "").split())]

    def ancestors(self):
        n = self.parent
        while n:
            yield n
            n = n.parent

    def inner(self):
        return "".join(self.text) + "".join(k.inner() for k in self.kids)


class Tree(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = Node("root", [], None)
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.kids.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n and n.tag != tag:
            n = n.parent
        if n and n.parent:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.text.append(data)


def snapshot(short=(-16.8, -17.5), medium=(-9.0, -3.0), long=(-30.2, None), drawdown=-51.1, vol_rank=100.0):
    return {"date": date(2026, 12, 7), "short": short, "medium": medium, "long": long, "drawdown": drawdown, "vol_rank": vol_rank}


def columns(btc=None, qqq=None):
    return [
        {"name": "BTC", "market": "crypto", "day": "2026-12-07", "data": btc or snapshot(),
         "context": '<p class="obs-sub">BTC 恐懼貪婪指數</p>'},
        {"name": "QQQ", "market": "us", "day": "2026-12-07",
         "data": qqq or snapshot(short=(-2.3, 0.3), medium=(1.0, 2.0), long=(8.0, None), drawdown=-15.2, vol_rank=97.0),
         "context": '<p class="obs-sub">VIX：美股波動背景</p>'},
    ]


def series(n=30, today=date(2026, 12, 7)):
    return [(today - timedelta(days=n - 1 - i), (i * 7) % 100, "恐懼") for i in range(n)]


class ComparisonTableTests(unittest.TestCase):
    def setUp(self):
        self.tree = Tree(layout["render_table"](columns()))

    def test_table_is_a_labelled_btc_vs_qqq_grid(self):
        (table,) = self.tree.root.find("table")
        self.assertEqual(len(table.find("caption")), 1)
        heads = [h for h in table.find("th") if h.attrs.get("scope") == "col"]
        self.assertEqual([h.find("h2")[0].inner() for h in heads], ["BTC", "QQQ"])
        rows = [h.inner() for h in table.find("th") if h.attrs.get("scope") == "row"]
        self.assertEqual(rows, ["短期", "中期", "長期", "風險", "背景"])
        self.assertTrue(all(td.attrs.get("data-label") in {"BTC", "QQQ"} for td in table.find("td") if td.attrs.get("data-label")))

    def test_every_direction_glyph_is_a_toggleable_chg_inside_a_market(self):
        glyphs = [n for n in self.tree.root.walk() if any(g in "".join(n.text) for g in "▲▼＝")]
        self.assertGreater(len(glyphs), 8)
        for node in glyphs:
            holder = next((a for a in [node, *node.ancestors()] if a.attrs.get("data-dir")), None)
            self.assertIsNotNone(holder, f"{node.tag}: {''.join(node.text)!r} is not inside .chg[data-dir]")
            self.assertIn("chg", holder.attrs["class"].split())
            market = next((a.attrs["data-market"] for a in holder.ancestors() if a.attrs.get("data-market")), None)
            self.assertIn(market, {"crypto", "us"})

    def test_markets_follow_the_column_not_the_row_label(self):
        for td in self.tree.root.find("td"):
            if td.attrs.get("data-label") == "BTC":
                self.assertEqual(td.attrs["data-market"], "crypto")
            if td.attrs.get("data-label") == "QQQ":
                self.assertEqual(td.attrs["data-market"], "us")

    def test_direction_is_never_colour_only(self):
        html = layout["render_table"](columns())
        self.assertIn("▼ −16.8%", html)
        self.assertIn("▲ +0.3%", html)
        self.assertRegex(html, r'<span class="obs-sr">低於 </span>')
        self.assertRegex(html, r'<span class="obs-sr">高於 </span>')

    def test_signed_text_treats_rounded_zero_as_flat(self):
        self.assertEqual(layout["signed_text"](0.04), "＝ 0.0%")
        self.assertEqual(layout["signed_text"](None), "＝ 0.0%")
        self.assertEqual(layout["signed_text"](-0.06), "▼ −0.1%")

    def test_missing_data_stays_readable_and_has_no_bars(self):
        cols = columns()
        cols[1]["data"] = None
        html = layout["render_table"](cols)
        self.assertIn("資料不足或未更新", html)
        partial = Tree(layout["render_table"](columns(btc=snapshot(drawdown=None, vol_rank=None))))
        self.assertIn("資料不足", partial.root.inner())

    def test_bars_clip_at_forty_percent_and_say_so(self):
        html = layout["render_table"](columns(btc=snapshot(short=(-85.0, 3.0))))
        self.assertIn('data-clip="1"', html)
        self.assertIn("--w:50.0%", html)
        self.assertIn("±40%", html)

    def test_tool_section_replaces_the_placeholder_only_on_the_observatory_page(self):
        self.assertNotIn("MRW_OBS_DRAFT", (ROOT / "scripts/observatory_layout.py").read_text(encoding="utf-8"))
        self.assertNotIn("observatory-card", layout["render_table"](columns()))


class SentimentChartTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 7)
        self.html = layout["fng_chart"](series(), self.today)
        self.tree = Tree(self.html)

    def test_chart_is_a_140px_figure_with_text_alternative(self):
        (fig,) = self.tree.root.find("figure")
        (svg,) = fig.find("svg")
        # html.parser lowercases attribute names, so read it as "viewbox"; the raw markup must keep the SVG camelCase.
        self.assertEqual(svg.attrs["viewbox"].split()[3], "140")
        # Width stays <= the narrowest rendered column (~276px at 1440) so 13px axis text is never scaled below 12px.
        self.assertIn('viewBox="0 0 270 140"', self.html)
        self.assertEqual(svg.attrs["role"], "img")
        title, desc = svg.find("title")[0], svg.find("desc")[0]
        self.assertEqual(svg.attrs["aria-labelledby"], f'{title.attrs["id"]} {desc.attrs["id"]}')
        for needle in ("最新", "最低", "最高", "最近 7 天均值"):
            self.assertIn(needle, desc.inner())
        self.assertTrue(fig.find("figcaption")[0].inner().strip())
        # Material sets `.md-typeset svg {height:auto}` (0,1,1); the selector must out-rank it or the chart renders ~113px.
        self.assertRegex(CSS.get("observatory.css", ""), r"\.md-typeset \.obs-chart\s*\{[^}]*height:\s*140px")

    def test_axes_have_ticks_and_date_labels(self):
        labels = [t.inner() for t in self.tree.root.find("svg")[0].find("text")]
        for tick in ("0", "25", "50", "75", "100"):
            self.assertIn(tick, labels)
        self.assertIn("恐懼", labels)
        self.assertIn("貪婪", labels)
        self.assertIn("11-08", labels)
        self.assertIn("12-07", labels)

    def test_daily_values_table_has_one_row_per_sample(self):
        (details,) = self.tree.root.find("details")
        (table,) = details.find("table")
        self.assertEqual(len(table.find("caption")), 1)
        self.assertTrue(all(th.attrs.get("scope") == "col" for th in table.find("th")))
        body = table.find("tbody")[0]
        rows = body.find("tr")
        self.assertEqual(len(rows), 30)
        self.assertEqual(rows[0].find("td")[0].inner(), "12-07")  # newest first

    def test_stale_or_missing_series_has_no_chart(self):
        for stale in ([], series(5, today=self.today - timedelta(days=9))):
            html = layout["fng_chart"](stale, self.today)
            self.assertNotIn("<svg", html)
            self.assertIn("暫無最新資料", html)

    def test_sparse_series_still_draws_points(self):
        sparse = [(self.today - timedelta(days=d), v, "恐懼") for d, v in ((6, 20), (3, 25), (0, 7))]
        tree = Tree(layout["fng_chart"](sparse, self.today))
        self.assertEqual(len(tree.root.find("tbody")[0].find("tr")), 3)
        self.assertTrue(tree.root.find("svg")[0].find("rect"))


def luminance(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def declarations(selector):
    """Custom properties declared in blocks whose selector is exactly `selector`, in file order."""
    found = {}
    for css in CSS.values():
        for sel, body in re.findall(r"(?m)^([^{}@/]+?)\s*\{([^{}]*)\}", css):
            if sel.strip() == selector:
                found.update(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);?", body))
    return {k: v.strip() for k, v in found.items()}


def resolve(value, env):
    while (m := re.fullmatch(r"var\((--[\w-]+)\)", value)):
        value = env[m.group(1)]
    return value


def tokens(scheme):
    """Computed tokens as the browser sees them: :root resolves var() on <html>, the scheme block on <body>."""
    root = declarations(":root")
    root = {k: resolve(v, root) for k, v in root.items()}
    if scheme == "default":
        return root
    block = declarations('[data-md-color-scheme="slate"]')
    env = {**root, **block}
    return {**root, **{k: resolve(v, env) for k, v in block.items()}}


class ContrastTests(unittest.TestCase):
    SURFACES = ("--report-surface", "--report-soft", "--report-paper", "--report-stripe")

    def assert_ratio(self, scheme, fg, minimum=4.5):
        t = tokens(scheme)
        for bg in self.SURFACES:
            ratio = contrast(t[fg], t[bg])
            self.assertGreaterEqual(ratio, minimum, f"{scheme} {fg} {t[fg]} on {bg} {t[bg]} = {ratio:.2f}")

    def test_flat_tone_is_readable_in_both_schemes(self):
        for scheme in ("default", "slate"):
            self.assert_ratio(scheme, "--c-flat")

    def test_up_down_tones_are_readable_in_both_schemes(self):
        for scheme in ("default", "slate"):
            for tone in ("--c-green", "--c-red"):
                self.assert_ratio(scheme, tone)

    def test_dark_links_use_the_accent_colour_and_outrank_material(self):
        rule = re.search(r'\[data-md-color-scheme="slate"\] \.md-typeset a:not\(\.report-tool-link\)[^{]*\{([^}]*)\}', "".join(CSS.values()))
        self.assertIsNotNone(rule, "dark-mode link rule missing")
        self.assertIn("color:var(--report-accent)", rule.group(1).replace(" ", ""))
        self.assert_ratio("slate", "--report-accent")
        self.assert_ratio("default", "--report-accent")

    def test_dark_link_rule_leaves_filled_buttons_alone(self):
        # Regression: the dark link colour must not recolour white-on-fill links (current market switch, tool links).
        rule = re.search(r'(\[data-md-color-scheme="slate"\] \.md-typeset a:not[^{]*)\{', "".join(CSS.values())).group(1)
        self.assertIn(':not([aria-current="page"])', rule)
        for scheme in ("default", "slate"):
            self.assertGreaterEqual(contrast("#ffffff", tokens(scheme)["--report-action-fill"]), 4.5)

    def test_secondary_text_and_heading_anchor_are_readable(self):
        for scheme in ("default", "slate"):
            self.assert_ratio(scheme, "--report-secondary")
        css = "".join(CSS.values())
        self.assertRegex(css, r"\.md-typeset \.headerlink\s*\{[^}]*color:\s*var\(--report-secondary\)")


class TargetSizeTests(unittest.TestCase):
    def rule(self, selector):
        css = "".join(CSS.values())
        blocks = [body for sel, body in re.findall(r"(?m)^([^{}@/]+?)\s*\{([^{}]*)\}", css) if selector in sel]
        self.assertTrue(blocks, f"no rule for {selector}")
        return "".join(blocks).replace(" ", "")

    def test_header_buttons_are_44px(self):
        body = self.rule(".md-header__button")
        self.assertIn("width:44px", body)
        self.assertIn("height:44px", body)

    def test_edit_button_is_44px(self):
        body = self.rule(".md-content__button")
        self.assertIn("width:44px", body)
        self.assertIn("height:44px", body)

    def test_heading_anchor_is_44px_and_visible_on_touch(self):
        body = self.rule(".md-typeset .headerlink")
        self.assertIn("min-width:44px", body)
        self.assertIn("min-height:44px", body)
        css = "".join(CSS.values()).replace(" ", "")
        self.assertRegex(css, r"@media\(hover:none\)\{[^@]*\.headerlink\{[^}]*opacity:1")


if __name__ == "__main__":
    unittest.main()
