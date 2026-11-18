"use strict";

const view = document.querySelector("#view");
const notice = document.querySelector("#notice");
const retry = document.querySelector("#retry");
const editor = document.querySelector("#editor");
const form = document.querySelector("#editor-form");
const fields = document.querySelector("#fields");
const errorBox = document.querySelector("#form-error");
const save = document.querySelector("#save");
const logButton = document.querySelector("#log-button");
const statusNames = { "to-read": "To read", reading: "Reading", completed: "Completed" };
const number = new Intl.NumberFormat();
const shortMonth = new Intl.DateTimeFormat(undefined, { month: "short", year: "2-digit", timeZone: "UTC" });
const fullMonth = new Intl.DateTimeFormat(undefined, { month: "long", year: "numeric", timeZone: "UTC" });
let journal;
let bookFilter = "all";
let editAction;
let focusAfterSave;

function node(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "click") el.addEventListener("click", value);
    else el.setAttribute(key, value);
  }
  el.append(...children);
  return el;
}

function button(label, click, attrs = {}) {
  return node("button", { type: "button", click, ...attrs }, label);
}

function today() {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(value => String(value).padStart(2, "0")).join("-");
}

function monthLabel(month, format = fullMonth) {
  return format.format(new Date(month + "-01T00:00:00Z"));
}

function empty(message) {
  return node("p", { class: "empty" }, message);
}

function heading(title, description = "", action = null) {
  const content = node("div", {}, node("h2", {}, title));
  if (description) content.append(node("p", {}, description));
  return node("div", { class: "section-head" }, content, ...(action ? [action] : []));
}

function intro(title, description, action = null) {
  return node("div", { class: "intro" }, node("div", {}, node("h1", {}, title), node("p", {}, description)),
    ...(action ? [action] : []));
}

function bookLine(book, showProgress = false) {
  const color = ["blue", "gold", "rose", "green"][book.id % 4];
  const cover = node("span", { class: "cover " + color, "aria-hidden": "true" },
    Array.from(book.title)[0].toUpperCase());
  const info = node("div", { class: "book-info" }, node("h3", {}, book.title), node("p", {}, book.author));
  if (showProgress) {
    info.append(node("progress", { max: book.pages, value: Math.min(book.pages_read, book.pages),
      "aria-label": "Logged pages for " + book.title }),
    node("p", { class: "progress-label" }, number.format(book.pages_read) + " of " + number.format(book.pages) + " pages logged"));
  }
  return node("div", { class: "reading-row" }, cover, info);
}

function stats() {
  const currentMonth = today().slice(0, 7);
  const current = journal.months.find(item => item.month === currentMonth);
  const reading = journal.books.filter(book => book.status === "reading").length;
  const rows = [
    ["Pages this month", current?.pages ?? 0, monthLabel(currentMonth)],
    ["Reading now", reading, "Books in progress"],
    ["Books completed", journal.completed.length, "All time"],
    ["Reading sessions", journal.sessions.length, "All time"],
  ];
  return node("div", { class: "stats" }, ...rows.map(([label, value, detail]) =>
    node("div", { class: "stat" }, node("p", {}, label), node("strong", {}, number.format(value)), node("small", {}, detail))));
}

function activity(sessions) {
  if (!sessions.length) return empty("No reading sessions have been logged yet.");
  return node("div", { class: "table-wrap" }, node("table", { "aria-label": "Reading sessions" },
    node("thead", {}, node("tr", {}, ...["Date", "Book", "Pages"].map(label => node("th", { scope: "col" }, label)))),
    node("tbody", {}, ...sessions.map(session => node("tr", {},
      node("td", {}, node("time", { datetime: session.date }, session.date)),
      node("td", {}, session.title), node("td", {}, number.format(session.pages)))))));
}

function monthly(months) {
  const peak = months.reduce((max, month) => Math.max(max, month.pages), 1);
  if (!months.length) return empty("Monthly totals appear after your first session.");
  return node("ol", { class: "chart" }, ...months.map(month => node("li", {},
    node("span", {}, monthLabel(month.month, shortMonth)),
    node("meter", { max: peak, value: month.pages, "aria-label": monthLabel(month.month) + " pages" }),
    node("strong", {}, number.format(month.pages)))));
}

function overview() {
  const reading = journal.books.filter(book => book.status === "reading");
  const hero = node("section", { class: "hero" },
    node("div", { class: "hero-art", "aria-hidden": "true" }, node("span"), node("i"), node("i"), node("i")),
    node("div", {}, node("p", { class: "kicker" }, "Personal reading journal"), node("h1", {}, "Your reading room"),
      node("p", {}, "Keep track of what you read and how your reading adds up over time.")));
  const shelf = node("section", { class: "panel" }, heading("Currently reading", "",
    node("a", { href: "#library", class: "arrow-link" }, "Open library →")));
  for (const book of reading.slice(0, 3)) {
    const row = bookLine(book, true);
    row.append(button("Log", () => showSession(book.id), { "aria-label": "Log session for " + book.title }));
    shelf.append(row);
  }
  if (!reading.length) shelf.append(empty("Books marked Reading appear here."),
    button("Add book", () => showBook(), { id: "overview-add" }));
  const trend = node("section", { class: "panel" }, heading("Monthly pages", "Last six months with reading activity"),
    monthly(journal.months.slice(0, 6).reverse()));
  view.append(hero, stats(), node("div", { class: "dashboard-grid" }, shelf, trend),
    node("section", { class: "panel activity" }, heading("Recent sessions", "",
      node("a", { href: "#history", class: "arrow-link" }, "View history →")), activity(journal.sessions.slice(0, 4))));
}

function library() {
  const add = button("＋ Add book", () => showBook(), { class: "primary", id: "add-book" });
  view.append(intro("Library", "Manage your books, reading status, and tags.", add));
  const filter = node("div", { class: "filter", role: "group", "aria-label": "Book status" });
  for (const [value, label] of Object.entries({ all: "All books", ...statusNames })) {
    filter.append(button(label, () => {
      bookFilter = value;
      render();
      document.querySelector("#filter-" + value).focus();
    }, { id: "filter-" + value, "aria-pressed": String(bookFilter === value) }));
  }
  view.append(filter);
  const books = bookFilter === "all" ? journal.books : bookFilter === "completed" ?
    journal.completed : journal.books.filter(book => book.status === bookFilter);
  const tags = new Map(journal.tags.map(tag => [tag.id, tag.name]));
  const grid = node("div", { class: "book-grid" });
  for (const book of books) {
    grid.append(node("article", { class: "book-card" }, bookLine(book, true),
      node("p", { class: "state" }, statusNames[book.status]),
      node("div", { class: "pills" }, ...book.tags.map(id => node("span", { class: "pill" }, tags.get(id)))),
      node("div", { class: "card-actions" },
        button("Edit", () => showBook(book), { id: "edit-book-" + book.id, "aria-label": "Edit " + book.title }),
        button("Log session", () => showSession(book.id), { "aria-label": "Log session for " + book.title }))));
  }
  view.append(books.length ? grid : empty(bookFilter === "all" ? "Your library is empty. Add a book to get started." : "No books have this status."));
}

function history() {
  view.append(intro("History", "Reading sessions are shown newest first."),
    node("section", { class: "panel" }, heading("Monthly totals", "Pages and sessions by calendar month"),
      journal.months.length ? node("div", { class: "table-wrap" }, node("table", { "aria-label": "Monthly totals" },
        node("thead", {}, node("tr", {}, ...["Month", "Sessions", "Pages"].map(label => node("th", { scope: "col" }, label)))),
        node("tbody", {}, ...journal.months.map(month => node("tr", {}, node("td", {}, monthLabel(month.month)),
          node("td", {}, number.format(month.sessions)), node("td", {}, number.format(month.pages))))))) : empty("No monthly totals yet.")),
    node("section", { class: "panel activity" }, heading("Session history"), activity(journal.sessions)));
}

function tagsView() {
  const add = button("＋ Add tag", () => showTag(), { class: "primary", id: "add-tag" });
  view.append(intro("Tags", "Create reusable tags and assign them when editing a book.", add));
  if (!journal.tags.length) view.append(empty("No tags yet."));
  for (const tag of journal.tags) {
    const count = journal.books.filter(book => book.tags.includes(tag.id)).length;
    view.append(node("div", { class: "tag-row" }, node("div", { class: "book-info" },
      node("h2", { class: "tag-name" }, tag.name), node("p", {}, number.format(count) + (count === 1 ? " book" : " books"))),
    button("Rename", () => showTag(tag), { id: "rename-tag-" + tag.id, "aria-label": "Rename " + tag.name })));
  }
}

const routes = { "#overview": overview, "#library": library, "#history": history, "#tags": tagsView };

function render() {
  const route = Object.hasOwn(routes, location.hash) ? location.hash : "#overview";
  for (const item of document.querySelectorAll("nav a")) {
    if (item.hash === route) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  view.replaceChildren();
  if (journal) routes[route]();
  logButton.disabled = !journal?.books.length;
}

async function request(path, options) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error?.message || "The journal could not be loaded.");
  return body;
}

async function load() {
  retry.hidden = true;
  view.setAttribute("aria-busy", "true");
  if (!journal) view.replaceChildren(empty("Loading your journal…"));
  try {
    journal = await request("/api/journal");
    render();
    return true;
  } catch (error) {
    if (!journal) view.replaceChildren();
    notice.textContent = "Could not load the journal. Check that the local server is running, then reload.";
    retry.hidden = false;
    return false;
  } finally {
    view.setAttribute("aria-busy", "false");
  }
}

function field(label, input) {
  input.id = "field-" + input.name;
  return node("div", { class: "field" }, node("label", { for: input.id }, label), input);
}

function input(name, value, attrs = {}) {
  return node("input", { name, value, required: "", ...attrs });
}

function selection(name, options, selected) {
  const select = node("select", { name, required: "" }, ...options.map(([value, label]) =>
    node("option", { value }, label)));
  if (selected != null) select.value = selected;
  return select;
}

function openEditor(title, formFields, action, focusId) {
  document.querySelector("#editor-title").textContent = title;
  errorBox.textContent = "";
  fields.replaceChildren(...formFields);
  editAction = action;
  focusAfterSave = focusId;
  editor.showModal();
}

function showBook(book) {
  const tagSet = node("fieldset", {}, node("legend", {}, "Book tags"));
  for (const tag of journal.tags) {
    const checkbox = node("input", { type: "checkbox", name: "tag", value: tag.id });
    checkbox.checked = Boolean(book?.tags.includes(tag.id));
    tagSet.append(node("label", {}, checkbox, " " + tag.name));
  }
  if (!journal.tags.length) tagSet.append(node("p", {}, "Create tags on the Tags page to assign them here."));
  openEditor(book ? "Edit book" : "Add book", [
    field("Title", input("title", book?.title ?? "", { maxlength: 200 })),
    field("Author", input("author", book?.author ?? "", { maxlength: 120 })),
    field("Page count", input("pages", book?.pages ?? "", { type: "number", min: 1, max: 100000 })),
    field("Status", selection("status", Object.entries(statusNames), book?.status)),
    tagSet,
  ], data => ({
    path: book ? "/api/books/" + book.id : "/api/books", method: book ? "PUT" : "POST",
    payload: { title: data.get("title"), author: data.get("author"), pages: Number(data.get("pages")),
      status: data.get("status"), tag_ids: data.getAll("tag").map(Number) },
    message: book ? "Book updated." : "Book added.",
  }), book ? "edit-book-" + book.id : (location.hash === "#library" ? "add-book" : "log-button"));
}

function showSession(bookId) {
  if (!journal?.books.length) return;
  const select = selection("book_id", journal.books.map(book => [book.id, book.title + " · " + book.author]), bookId);
  const pages = input("pages", "", { type: "number", min: 1 });
  const updateLimit = () => { pages.max = journal.books.find(book => book.id === Number(select.value)).pages; };
  select.addEventListener("change", updateLimit);
  updateLimit();
  openEditor("Log reading session", [
    field("Book", select), field("Reading date", input("date", today(), { type: "date", min: "0001-01-01", max: "9999-12-31" })),
    field("Pages read", pages),
  ], data => ({
    path: "/api/sessions", method: "POST",
    payload: { book_id: Number(data.get("book_id")), date: data.get("date"), pages: Number(data.get("pages")) },
    message: "Reading session logged.",
  }), "log-button");
}

function showTag(tag) {
  openEditor(tag ? "Rename tag" : "Add tag", [field("Tag name", input("name", tag?.name ?? "", { maxlength: 40 }))],
    data => ({
      path: tag ? "/api/tags/" + tag.id : "/api/tags", method: tag ? "PUT" : "POST",
      payload: { name: data.get("name") }, message: tag ? "Tag renamed." : "Tag added.",
    }), tag ? "rename-tag-" + tag.id : "add-tag");
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (save.disabled) return;
  const { path, method, payload, message } = editAction(new FormData(form));
  save.disabled = true;
  save.textContent = "Saving…";
  errorBox.textContent = "";
  try {
    await request(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    editor.close();
    notice.textContent = message;
    if (await load()) (document.getElementById(focusAfterSave) || document.querySelector("#main")).focus();
    else notice.textContent = message + " Reload the journal to see the change.";
  } catch (error) {
    errorBox.textContent = error instanceof TypeError ?
      "The save could not be confirmed. Reload the journal before trying again." : error.message;
  } finally {
    save.disabled = false;
    save.textContent = "Save";
  }
});

for (const id of ["cancel-editor", "close-editor"]) {
  document.getElementById(id).addEventListener("click", () => { if (!save.disabled) editor.close(); });
}
editor.addEventListener("cancel", event => { if (save.disabled) event.preventDefault(); });
logButton.addEventListener("click", () => showSession());
retry.addEventListener("click", async () => { if (await load()) notice.textContent = ""; });
window.addEventListener("hashchange", () => {
  if (!Object.hasOwn(routes, location.hash)) return;
  notice.textContent = "";
  render();
  view.querySelector("h1")?.setAttribute("tabindex", "-1");
  view.querySelector("h1")?.focus({ preventScroll: true });
  window.scrollTo(0, 0);
});
render();
load();
