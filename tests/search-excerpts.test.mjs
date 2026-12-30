import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import vm from "node:vm";
import {buildExcerpt, collapseSegments, processArticle, EXCERPT_THRESHOLD} from "../docs/assets/search-excerpts.js";

const joinSegments = segments => (segments || []).map(s => s.text).join("");
const markedText = segments => (segments || []).filter(s => s.mark).map(s => s.text).join("");

// A tiny DOM shim: enough for processArticle, with real node identity so we can assert what stayed untouched.
class Text {
  constructor(value) { this.nodeType = 3; this.nodeValue = value; this.parentNode = null; }
  get textContent() { return this.nodeValue; }
}
class Element {
  constructor(tagName) {
    this.nodeType = 1;
    this.tagName = tagName.toUpperCase();
    this.childNodes = [];
    this.className = "";
    this.attrs = {};
    this.parentNode = null;
  }
  get textContent() { return this.childNodes.map(n => n.textContent).join(""); }
  appendChild(node) { node.parentNode = this; this.childNodes.push(node); return node; }
  removeChild(node) {
    const i = this.childNodes.indexOf(node);
    assert.notEqual(i, -1, "removeChild: not a child");
    this.childNodes.splice(i, 1);
    node.parentNode = null;
    return node;
  }
  insertBefore(node, ref) {
    const i = this.childNodes.indexOf(ref);
    assert.notEqual(i, -1, "insertBefore: reference is not a child");
    node.parentNode = this;
    this.childNodes.splice(i, 0, node);
    return node;
  }
}
class Document {
  createElement(tag) { return new Element(tag); }
  createTextNode(text) { return new Text(text); }
}
function el(tag, className = "", children = []) {
  const node = new Element(tag);
  node.className = className;
  for (const child of children) node.appendChild(typeof child === "string" ? new Text(child) : child);
  return node;
}
function article(children) {
  const doc = new Document();
  const a = el("article", "md-search-result__article md-typeset", children);
  a.ownerDocument = doc;
  return {a, doc};
}

test("long summary keeps the first mark near the middle of a ~140-160 code point excerpt", () => {
  const before = "前".repeat(150);
  const after = "後".repeat(150);
  const result = buildExcerpt([
    {text: before, mark: false},
    {text: "BTC", mark: true},
    {text: after, mark: false},
  ], "BTC");
  assert.equal(result.changed, true);
  const text = joinSegments(result.segments);
  assert.ok(text.includes("BTC"));
  assert.equal(text.startsWith("…"), true);
  assert.equal(text.endsWith("…"), true);
  assert.ok(Array.from(text).length >= 140 && Array.from(text).length <= 160, String(Array.from(text).length));
  assert.equal(markedText(result.segments), "BTC");
  const markIndex = text.indexOf("BTC");
  assert.ok(markIndex > 30 && markIndex < 120, String(markIndex));
});

test("short summaries are left unchanged and below the threshold", () => {
  assert.equal(EXCERPT_THRESHOLD, 180);
  const result = buildExcerpt([
    {text: "短摘要 ", mark: false},
    {text: "BTC", mark: true},
    {text: " 結束", mark: false},
  ], "BTC");
  assert.equal(result.changed, false);
  assert.equal(result.segments, null);
});

test("no mark falls back to the search query, then to the start", () => {
  const text = "甲".repeat(160) + "搜尋關鍵字" + "乙".repeat(160);
  const withQuery = buildExcerpt([{text, mark: false}], "搜尋關鍵字");
  assert.equal(withQuery.changed, true);
  const found = joinSegments(withQuery.segments);
  assert.ok(found.includes("搜尋關鍵字"));
  assert.equal(found.startsWith("…"), true);
  assert.equal(found.endsWith("…"), true);

  const noQueryMatch = buildExcerpt([{text: "開".repeat(200) + "尾", mark: false}], "不存在");
  const start = joinSegments(noQueryMatch.segments);
  assert.equal(start.startsWith("…"), false);
  assert.equal(start.startsWith("開"), true);
  assert.equal(start.endsWith("…"), true);
  assert.ok(Array.from(start).length <= 160);
});

test("block spacing and whitespace are collapsed without losing marks", () => {
  const segments = collapseSegments([
    {text: "  甲\n\n", mark: false},
    {text: "乙", mark: true},
    {text: "\t丙   丁 ", mark: false},
  ]);
  assert.equal(joinSegments(segments), "甲 乙 丙 丁");
  assert.equal(markedText(segments), "乙");
});

test("HTML special characters stay plain text", () => {
  const raw = "<script>alert('&')</script>" + "字".repeat(200);
  const result = buildExcerpt([{text: raw, mark: false}], "不存在");
  const text = joinSegments(result.segments);
  assert.ok(text.includes("<script>alert('&')</script>"));
  const source = readFileSync(new URL("../docs/assets/search-excerpts.js", import.meta.url), "utf8");
  for (const forbidden of ["innerHTML", "outerHTML", "insertAdjacentHTML", "eval("]) {
    assert.equal(source.includes(forbidden), false, `must not use ${forbidden}`);
  }
});

test("code point slicing never splits surrogate pairs", () => {
  const result = buildExcerpt([{text: "😀".repeat(220), mark: false}], "");
  const text = joinSegments(result.segments);
  assert.equal(text.isWellFormed(), true);
  assert.equal(Array.from(text).length <= 160, true);
  assert.equal([...text].some(ch => ch.length === 1 && /[\uD800-\uDFFF]/.test(ch)), false);
});

test("DOM glue only rebuilds the summary, keeping title, tags, terms and link intact", () => {
  const createdAt = [];
  const doc = new Document();
  const originalCreateElement = doc.createElement.bind(doc);
  const originalCreateTextNode = doc.createTextNode.bind(doc);
  doc.createElement = tag => { const n = originalCreateElement(tag); createdAt.push(["element", tag, n]); return n; };
  doc.createTextNode = text => { const n = originalCreateTextNode(text); createdAt.push(["text", text, n]); return n; };

  const icon = el("div", "md-search-result__icon md-icon");
  const h1 = el("h1", "", ["標題"]);
  const tags = el("nav", "md-tags", [el("span", "md-tag", ["BTC"])]);
  const terms = el("p", "md-search-result__terms", ["缺少: ETH"]);
  const a = el("article", "md-search-result__article md-typeset", [
    icon, h1,
    new Text("長".repeat(220)), new Text(" <b>&"), el("mark", "", ["BTC"]), new Text(" 尾".repeat(80)),
    tags, terms,
  ]);
  a.ownerDocument = doc;
  const titleBefore = h1.childNodes[0];
  const tagsBefore = tags.childNodes[0];
  const termsBefore = terms.childNodes[0];

  assert.equal(processArticle(a, "BTC"), true);
  assert.equal(a.childNodes[0], icon);
  assert.equal(a.childNodes[1], h1);
  assert.equal(a.childNodes[2].tagName, "P");
  assert.equal(a.childNodes[3], tags);
  assert.equal(a.childNodes[4], terms);
  assert.equal(h1.childNodes[0], titleBefore);
  assert.equal(tags.childNodes[0], tagsBefore);
  assert.equal(terms.childNodes[0], termsBefore);
  assert.equal(h1.textContent, "標題");
  assert.equal(tags.textContent, "BTC");
  assert.equal(terms.textContent, "缺少: ETH");
  // HTML characters in the rebuilt summary are represented as text nodes, never markup.
  const summary = a.childNodes[2];
  assert.ok(summary.textContent.includes("<b>&"));
  assert.ok(createdAt.some(([kind, value]) => kind === "text" && value.includes("<b>&")));
  assert.ok(summary.childNodes.every(n => n.nodeType === 3 || (n.nodeType === 1 && n.tagName === "MARK")));
});

test("processing is idempotent and a rebuilt short summary is not touched again", () => {
  const {a} = article([new Text("長".repeat(120)), el("mark", "", ["BTC"]), new Text("尾".repeat(120))]);
  assert.equal(processArticle(a, "BTC"), true);
  const rebuilt = a.childNodes[0];
  const snapshot = rebuilt.childNodes.map(n => ({node: n, text: n.textContent}));
  assert.equal(processArticle(a, "BTC"), false);
  assert.equal(a.childNodes[0], rebuilt);
  assert.deepEqual(rebuilt.childNodes.map(n => ({node: n, text: n.textContent})), snapshot);
  assert.equal(buildExcerpt(
    [{text: joinSegments(buildExcerpt([{text: "長".repeat(120)}, {text: "BTC", mark: true}, {text: "尾".repeat(120)}], "BTC").segments)}],
    "BTC"
  ).changed, false);
});

test("short DOM summary is not rebuilt", () => {
  const {a} = article([el("h2", "", ["標題"]), new Text("簡短 "), el("mark", "", ["BTC"])]);
  const before = [...a.childNodes];
  assert.equal(processArticle(a, "BTC"), false);
  assert.deepEqual([...a.childNodes], before);
});

test("block elements get spaces between their text", () => {
  const {a} = article([
    el("h2", "", ["標題"]),
    el("ul", "", [el("li", "", ["甲"]), el("li", "", ["乙"]), el("li", "", [el("mark", "", ["BTC"])])]),
    el("p", "", ["丙".repeat(200)]),
  ]);
  assert.equal(processArticle(a, "BTC"), true);
  const text = a.childNodes[1].textContent;
  assert.ok(text.includes("甲 乙 BTC 丙"), text.slice(0, 60));
});
