"use strict";

// Выполняется внутри редактируемой страницы. Связь с окном ревью идёт через сообщения.
function reviewPage(token, fragment) {
  const send = (action, data = {}) => parent.postMessage({action, token, ...data}, "*");
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = "Комментировать";
  button.hidden = true;
  Object.assign(button.style, {
    position: "fixed", zIndex: "2147483647", padding: "7px 11px", border: "0",
    borderRadius: "5px", font: "14px system-ui", cursor: "pointer",
    background: "#244e80", color: "#fff", boxShadow: "0 2px 9px #0005",
  });
  document.body.append(button);

  let excerpt;
  function showButton() {
    const selection = window.getSelection();
    const quote = selection?.toString().trim();
    button.hidden = true;
    excerpt = null;
    if (!quote || !selection.rangeCount) return;

    const range = selection.getRangeAt(0);
    const element = range.startContainer.parentElement;
    if (!element || element.closest("input, textarea, button, select")) return;
    const block = element.closest("p, li, td, th, blockquote, figcaption, h1, h2, h3, h4");
    const before = document.createRange();
    const after = document.createRange();
    if (block) {
      before.selectNodeContents(block);
      before.setEnd(range.startContainer, range.startOffset);
    }
    const endBlock = range.endContainer.parentElement?.closest("p, li, td, th, blockquote, figcaption, h1, h2, h3, h4");
    if (endBlock) {
      after.selectNodeContents(endBlock);
      after.setStart(range.endContainer, range.endOffset);
    }

    const headings = Array.from(document.querySelectorAll("h1, h2, h3, h4"))
      .filter(heading => heading.contains(range.startContainer) ||
        (heading.compareDocumentPosition(range.startContainer) & Node.DOCUMENT_POSITION_FOLLOWING));
    const heading = headings.at(-1) ?? null;
    excerpt = {
      quote,
      section: heading?.textContent.trim() || "",
      anchor: heading?.id || "",
      before: block ? before.toString().trim().slice(-120) : "",
      after: endBlock ? after.toString().trim().slice(0, 120) : "",
    };

    button.hidden = false;
    const rect = Array.from(range.getClientRects()).findLast(r => r.bottom > 0 && r.top < innerHeight);
    if (!rect) {
      button.hidden = true;
      return;
    }
    const left = Math.min(rect.left, innerWidth - button.offsetWidth - 8);
    const top = rect.bottom + button.offsetHeight + 12 < innerHeight
      ? rect.bottom + 6 : rect.top - button.offsetHeight - 6;
    button.style.left = Math.max(8, left) + "px";
    button.style.top = Math.max(8, top) + "px";
  }

  document.addEventListener("selectionchange", showButton);
  document.addEventListener("scroll", showButton, true);
  button.addEventListener("pointerdown", event => event.preventDefault());
  button.addEventListener("click", () => {
    if (excerpt) send("comment", {excerpt});
    button.hidden = true;
  });

  function jump(hash) {
    if (!hash) return;
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView();
  }

  document.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!link) return;
    const href = link.getAttribute("href");
    if (href.startsWith("#")) {
      event.preventDefault();
      jump(href);
    } else if (/^[a-z_0-9]+\.html(?:#.*)?$/.test(href)) {
      event.preventDefault();
      send("navigate", {href});
    } else if (/^https?:\/\//.test(href)) {
      link.target = "_blank";
      link.rel = "noopener noreferrer";
    }
  });
  if (fragment) requestAnimationFrame(() => jump(fragment));
}

const pages = JSON.parse(document.getElementById("review-pages").textContent);
const select = document.getElementById("page");
const frame = document.getElementById("preview");
const editor = document.getElementById("editor");
const notes = document.getElementById("notes");
const text = document.getElementById("comment");
const quote = document.getElementById("quote");
const openNotes = document.getElementById("open-notes");
const download = document.getElementById("download");
const status = document.getElementById("status");
const storageKey = "history-and-roads:review-comments:v1";

let comments = [];
try {
  const saved = JSON.parse(localStorage.getItem(storageKey));
  if (Array.isArray(saved)) comments = saved;
} catch {
  status.textContent = "Скачайте замечания перед закрытием страницы, чтобы их сохранить.";
}

let file;
let displayedHref;
let revision = 0;
let pending;

function showPage(href) {
  const target = href.split("#")[0];
  if (!Object.hasOwn(pages, target)) return;
  if (displayedHref === href) return;
  displayedHref = href;
  file = target;
  select.value = target;
  revision += 1;
  const fragment = JSON.stringify(href.slice(target.length)).replace(/</g, "\\u003c");
  const client = "<script>(" + reviewPage.toString() + ")(" + revision + "," + fragment + ");</" + "script>";
  frame.srcdoc = pages[target].html.replace(/<\/body>/i, () => client + "</body>");
  frame.title = pages[target].title;
  if (location.hash.slice(1) !== href) location.hash = href;
}

function updateCount() {
  openNotes.textContent = "Замечания (" + comments.length + ")";
  download.disabled = comments.length === 0;
}

function showComments() {
  const list = document.getElementById("saved-comments");
  list.replaceChildren();
  for (const entry of comments) {
    const item = document.createElement("article");
    const source = document.createElement("a");
    const target = entry.file + (entry.anchor ? "#" + encodeURIComponent(entry.anchor) : "");
    source.href = "#" + target;
    source.textContent = [pages[entry.file]?.title || entry.file, entry.section].filter(Boolean).join(" — ");
    source.onclick = event => {
      event.preventDefault();
      notes.close();
      showPage(target);
    };
    const passage = document.createElement("blockquote");
    passage.textContent = entry.quote;
    const remark = document.createElement("p");
    remark.textContent = entry.comment;
    item.append(source, passage, remark);
    list.append(item);
  }
  if (!comments.length) list.textContent = "Замечаний пока нет.";
  notes.showModal();
}

window.addEventListener("message", event => {
  const message = event.data;
  if (event.source !== frame.contentWindow || !message || message.token !== revision) return;
  if (message.action === "navigate") showPage(message.href);
  if (message.action === "comment") {
    pending = {file, ...message.excerpt};
    quote.textContent = pending.quote;
    text.value = "";
    editor.showModal();
    text.focus();
  }
});

document.getElementById("comment-form").addEventListener("submit", event => {
  event.preventDefault();
  if (!pending || !text.value.trim()) return;
  comments.push({...pending, comment: text.value.trim(), created_at: new Date().toISOString()});
  try {
    localStorage.setItem(storageKey, JSON.stringify(comments));
    status.textContent = "Замечание сохранено";
  } catch {
    status.textContent = "Замечание добавлено. Скачайте файл перед закрытием страницы.";
  }
  pending = null;
  editor.close();
  updateCount();
});

document.getElementById("cancel").onclick = () => editor.close();
document.getElementById("close-notes").onclick = () => notes.close();
openNotes.onclick = showComments;
download.onclick = () => {
  const data = JSON.stringify({version: 1, comments}, null, 2) + "\n";
  const url = URL.createObjectURL(new Blob([data], {type: "application/json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "istorik_kommentarii.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

for (const [name, page] of Object.entries(pages)) {
  select.add(new Option(page.title, name));
}
select.onchange = () => showPage(select.value);
window.addEventListener("hashchange", () => showPage(location.hash.slice(1) || "index.html"));
showPage(location.hash.slice(1) || "index.html");
if (!file) showPage("index.html");
updateCount();
