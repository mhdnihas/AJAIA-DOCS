import { api, el, toast, timeAgo, initials, ROLE_LABEL, logout } from "/common.js";

const $ = (id) => document.getElementById(id);

async function init() {
  try {
    const { user } = await api("/api/me");
    showDashboard(user);
  } catch (e) {
    if (e.status === 401) showLogin();
    else toast(e.message, true);
  }
}

async function showLogin() {
  $("login-view").hidden = false;
  const { users } = await api("/api/users");
  $("user-options").replaceChildren(
    ...users.map((u) =>
      el("button", { class: "user-option", onclick: () => login(u.email) },
        el("span", { class: "avatar" }, initials(u.name)),
        el("span", {}, el("strong", {}, u.name), el("br"), el("span", { class: "hint" }, u.email)),
      ),
    ),
  );
}

async function login(email) {
  try {
    await api("/api/login", { method: "POST", json: { email } });
    location.reload();
  } catch (e) {
    toast(e.message, true);
  }
}

function showDashboard(user) {
  $("dash-view").hidden = false;
  $("logout-btn").hidden = false;
  $("user-chip").textContent = `${user.name} · ${user.email}`;
  $("logout-btn").onclick = logout;
  $("new-doc-btn").onclick = createDoc;
  $("import-input").onchange = importFile;
  loadDocs();
}

async function loadDocs() {
  const { owned, shared } = await api("/api/documents");
  $("owned-count").textContent = owned.length;
  $("shared-count").textContent = shared.length;
  renderList($("owned-list"), owned, true, "No documents yet — create one or import a file.");
  renderList($("shared-list"), shared, false, "Nothing has been shared with you yet.");
}

function renderList(container, docs, owned, emptyText) {
  if (!docs.length) return container.replaceChildren(el("div", { class: "empty" }, emptyText));
  container.replaceChildren(
    ...docs.map((d) => {
      const meta = owned
        ? `Edited ${timeAgo(d.updated_at)}` + (d.share_count ? ` · Shared with ${d.share_count}` : " · Private")
        : `Owned by ${d.owner_name} · Edited ${timeAgo(d.updated_at)}`;
      return el("div", { class: "doc-row" },
        el("span", { class: "doc-icon" + (owned ? "" : " shared") }, "DOC"),
        el("div", { class: "doc-main" },
          el("a", { class: "doc-title", href: `/doc.html?id=${encodeURIComponent(d.id)}` }, d.title),
          el("div", { class: "doc-meta" }, meta),
        ),
        el("span", { class: `badge ${d.role}` }, ROLE_LABEL[d.role]),
        owned ? el("button", { class: "danger", title: "Delete document", onclick: () => deleteDoc(d) }, "Delete") : null,
      );
    }),
  );
}

async function createDoc() {
  try {
    const { document } = await api("/api/documents", { method: "POST", json: { title: "Untitled document" } });
    location.href = `/doc.html?id=${document.id}&new=1`;
  } catch (e) {
    toast(e.message, true);
  }
}

async function importFile(evt) {
  const file = evt.target.files[0];
  evt.target.value = "";
  if (!file) return;
  if (file.size > 2 * 1024 * 1024) return toast("File is larger than 2 MB.", true);
  const form = new FormData();
  form.append("file", file);
  try {
    toast(`Importing ${file.name}…`);
    const { document } = await api("/api/documents/import", { method: "POST", form });
    location.href = `/doc.html?id=${document.id}`;
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteDoc(doc) {
  if (!confirm(`Delete "${doc.title}"? This removes it for everyone it's shared with.`)) return;
  try {
    await api(`/api/documents/${doc.id}`, { method: "DELETE" });
    toast("Document deleted.");
    loadDocs();
  } catch (e) {
    toast(e.message, true);
  }
}

init();
