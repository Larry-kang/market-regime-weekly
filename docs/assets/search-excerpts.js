// Keep Material's search result summaries short without touching the search index or result metadata.
// Material renders the whole section block as an excerpt; long sections can make one result tens of thousands
// of characters. This module rebuilds only the summary node(s) of `.md-search-result__article`, preserving the
// heading, tags, missing-term notice, link, and <mark> highlights.

export const EXCERPT_THRESHOLD = 180;
export const EXCERPT_TARGET = 150;

const BLOCK_TAGS = new Set([
  "address", "article", "aside", "blockquote", "dd", "div", "dl", "dt", "fieldset", "figcaption", "figure",
  "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre",
  "section", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul",
]);

// Collapse every whitespace run to one space, trim the ends, and keep each code point with its mark flag.
function normalizeChars(segments) {
  const chars = [];
  let pendingSpace = false;
  let pendingSpaceMark = false;
  for (const segment of segments || []) {
    const marked = Boolean(segment && segment.mark);
    for (const ch of Array.from(String((segment && segment.text) || ""))) {
      if (/\s/u.test(ch)) {
        if (chars.length) {
          pendingSpace = true;
          pendingSpaceMark = pendingSpaceMark || marked;
        }
      } else {
        if (pendingSpace && chars.length) chars.push({ch: " ", mark: pendingSpaceMark});
        pendingSpace = false;
        pendingSpaceMark = false;
        chars.push({ch, mark: marked});
      }
    }
  }
  return chars;
}

function charsToSegments(chars) {
  const segments = [];
  for (const item of chars) {
    const last = segments[segments.length - 1];
    if (last && last.mark === item.mark) last.text += item.ch;
    else segments.push({text: item.ch, mark: item.mark});
  }
  return segments;
}

export function collapseSegments(segments) {
  return charsToSegments(normalizeChars(segments));
}

function findAnchor(chars, query) {
  const firstMark = chars.findIndex(item => item.mark);
  if (firstMark !== -1) return firstMark;

  const text = chars.map(item => item.ch).join("");
  const lowered = text.toLowerCase();
  const trimmed = String(query || "").trim();
  if (!trimmed) return 0;

  const candidates = [...new Set([trimmed, ...trimmed.split(/\s+/u).filter(Boolean)])];
  for (const candidate of candidates) {
    const units = lowered.indexOf(candidate.toLowerCase());
    if (units === -1) continue;
    let seen = 0;
    for (let i = 0; i < chars.length; i++) {
      if (seen >= units) return i;
      seen += chars[i].ch.length;
    }
  }
  return 0;
}

// Pure excerpt builder over {text, mark} segments. Returns {changed: false, segments: null} for short text.
export function buildExcerpt(segments, query = "", options = {}) {
  const threshold = options.threshold ?? EXCERPT_THRESHOLD;
  const target = options.target ?? EXCERPT_TARGET;
  const chars = normalizeChars(segments);
  if (chars.length <= threshold) return {changed: false, segments: null};

  const anchor = findAnchor(chars, query);
  let start = anchor - Math.floor(target / 2);
  let end = start + target;
  if (start < 0) {
    start = 0;
    end = Math.min(chars.length, target);
  }
  if (end > chars.length) {
    end = chars.length;
    start = Math.max(0, chars.length - target);
  }

  const output = [];
  if (start > 0) output.push({ch: "…", mark: false});
  for (const item of chars.slice(start, end)) output.push(item);
  if (end < chars.length) output.push({ch: "…", mark: false});
  return {changed: true, segments: charsToSegments(output)};
}

function hasClass(node, name) {
  if (node.classList && typeof node.classList.contains === "function") return node.classList.contains(name);
  return String(node.className || "").split(/\s+/).includes(name);
}

function isSummaryNode(node) {
  if (node.nodeType === 3) return true;
  if (node.nodeType !== 1) return false;
  const tag = String(node.tagName || "").toLowerCase();
  if (/^h[1-6]$/.test(tag)) return false;
  return !(hasClass(node, "md-search-result__icon") || hasClass(node, "md-tags") ||
    hasClass(node, "md-search-result__terms"));
}

function collectSegments(nodes) {
  const segments = [];
  const push = (text, mark) => {
    if (text) segments.push({text, mark});
  };
  const space = () => push(" ", false);

  function walk(node, marked) {
    if (node.nodeType === 3) {
      push(node.nodeValue || "", marked);
      return;
    }
    if (node.nodeType !== 1) return;
    const tag = String(node.tagName || "").toLowerCase();
    if (tag === "br") {
      space();
      return;
    }
    const block = BLOCK_TAGS.has(tag);
    if (block) space();
    const nextMarked = marked || tag === "mark";
    for (const child of Array.from(node.childNodes || [])) walk(child, nextMarked);
    if (block) space();
  }

  for (const node of nodes) walk(node, false);
  return segments;
}

function renderExcerpt(doc, segments) {
  const paragraph = doc.createElement("p");
  for (const segment of segments) {
    if (segment.mark) {
      const mark = doc.createElement("mark");
      mark.appendChild(doc.createTextNode(segment.text));
      paragraph.appendChild(mark);
    } else {
      paragraph.appendChild(doc.createTextNode(segment.text));
    }
  }
  return paragraph;
}

export function processArticle(article, query = "") {
  if (!article || !article.childNodes) return false;
  const summaryNodes = Array.from(article.childNodes).filter(isSummaryNode);
  if (!summaryNodes.length) return false;

  const excerpt = buildExcerpt(collectSegments(summaryNodes), query);
  if (!excerpt.changed) return false;

  const doc = article.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!doc) return false;
  const replacement = renderExcerpt(doc, excerpt.segments);
  article.insertBefore(replacement, summaryNodes[0]);
  for (const node of summaryNodes) {
    if (node.parentNode === article) article.removeChild(node);
  }
  return true;
}

function currentQuery(doc) {
  if (!doc || !doc.querySelectorAll) return "";
  const inputs = Array.from(doc.querySelectorAll('input[data-md-component="search-query"], input.md-search__input'));
  for (const input of inputs) {
    const value = input && typeof input.value === "string" ? input.value.trim() : "";
    if (value) return value;
  }
  return "";
}

export function processDocument(doc = document, query = currentQuery(doc)) {
  if (!doc || !doc.querySelectorAll) return 0;
  let changed = 0;
  for (const article of Array.from(doc.querySelectorAll(".md-search-result__article"))) {
    if (processArticle(article, query)) changed++;
  }
  return changed;
}

let scheduled = false;
function schedule() {
  if (scheduled) return;
  scheduled = true;
  const run = () => {
    scheduled = false;
    processDocument(document);
  };
  if (typeof queueMicrotask === "function") queueMicrotask(run);
  else Promise.resolve().then(run);
}

function start() {
  if (typeof document === "undefined" || typeof MutationObserver === "undefined") return;
  const root = document.documentElement;
  if (!root) return;
  // documentElement survives Material's instant navigation, so new search results are picked up automatically.
  new MutationObserver(schedule).observe(root, {childList: true, subtree: true, characterData: true});
  schedule();
}

start();
