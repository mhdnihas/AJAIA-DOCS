import { api, el, toast, initials, ROLE_LABEL } from "/common.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const docId = params.get("id");

let doc = null;        // last document state from the server
let me = null;
let quill = null;
let dirtyContent = false;
let dirtyTitle = false;
let saving = null;     // in-flight save promise
let saveTimer = null;
let conflicted = false;

const canEdit = () => doc && (doc.role === "owner" || doc.role === "editor");

async function init() {
  if (!docId) return (location.href = "/");
  try {
    ({ user: me } = await api("/api/me"));
    ({ document: doc } = await api(`/api/documents/${encodeURIComponent(docId)}`));
  } catch (e) {
    if (e.status === 401) return (location.href = "/");
    document.querySelector(".editor-wrap").replaceChildren(
      el("div", { class: "empty" }, e.message + " ", el("a", { href: "/" }, "Back to documents")),
    );
    return;
  }
  setupEditor();
  setupTitle();
  setupHeader();
  window.addEventListener("beforeunload", (e) => {
    if (dirtyContent || dirtyTitle || saving) e.preventDefault();
  });
}

function setupEditor() {
  quill = new Quill("#editor", {
    theme: "snow",
    readOnly: !canEdit(),
    placeholder: canEdit() ? "Start writing…" : "",
    modules: {
      toolbar: canEdit()
        ? [
            [{ header: [1, 2, 3, false] }],
            ["bold", "italic", "underline", "strike"],
            [{ list: "ordered" }, { list: "bullet" }],
            ["blockquote", "link"],
            ["clean"],
          ]
        : false,
    },
  });
  if (!canEdit()) $("editor-wrap").classList.add("read-only");

  loadContent(doc);

  // Imported docs arrive as HTML; convert once to the canonical Delta format.
  if (doc.content_format === "html" && canEdit()) {
    dirtyContent = true;
    scheduleSave(0);
  }

  quill.on("text-change", (_delta, _old, source) => {
    if (source !== "user") return;
    dirtyContent = true;
    scheduleSave();
  });
  if (params.get("new")) $("title").select();
  else if (canEdit()) quill.focus();
}

function loadContent(d) {
  if (!d.content) return quill.setContents([], "silent");
  if (d.content_format === "html") {
    quill.setContents(quill.clipboard.convert({ html: d.content }), "silent");
  } else {
    try {
      quill.setContents(JSON.parse(d.content), "silent");
    } catch {
      toast("This document's content could not be read.", true);
    }
  }
}

function setupTitle() {
  const input = $("title");
  input.value = doc.title;
  document.title = `${doc.title} · Ajaia Docs`;
  if (!canEdit()) {
    input.readOnly = true;
    return;
  }
  input.addEventListener("input", () => {
    dirtyTitle = true;
    scheduleSave(1200);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      quill.focus();
    }
  });
  input.addEventListener("blur", () => {
    if (!input.value.trim()) input.value = doc.title; // don't allow an empty title
    if (dirtyTitle) scheduleSave(0);
  });
}

function setupHeader() {
  if (doc.role === "owner") {
    $("share-btn").hidden = false;
    $("share-btn").onclick = openShareDialog;
  } else {
    $("access-info").textContent = `Shared by ${doc.owner_name} · ${ROLE_LABEL[doc.role]}`;
  }
  setStatus(canEdit() ? `Saved` : "View only", canEdit() ? "ok" : "");
  $("reload-btn").onclick = () => location.reload();
}

// ---- saving ------------------------------------------------------------
function setStatus(text, kind = "") {
  const s = $("save-status");
  s.textContent = text;
  s.className = "save-status " + kind;
}

function scheduleSave(delay = 800) {
  if (conflicted) return;
  setStatus("Unsaved changes…");
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, delay);
}

async function save() {
  if (saving) {
    // A save is already running: queue another once it finishes.
    await saving.catch(() => {});
    if (dirtyContent || dirtyTitle) return save();
    return;
  }
  if (!dirtyContent && !dirtyTitle) return;

  const body = { version: doc.version };
  const title = $("title").value.trim();
  if (dirtyTitle && title) body.title = title;
  if (dirtyContent) body.content = JSON.stringify(quill.getContents());
  if (!body.title && !body.content) {
    dirtyTitle = false;
    return;
  }
  dirtyTitle = dirtyContent = false;
  setStatus("Saving…");

  saving = api(`/api/documents/${doc.id}`, { method: "PATCH", json: body });
  try {
    const { document: updated } = await saving;
    doc = { ...doc, ...updated, role: doc.role };
    document.title = `${doc.title} · Ajaia Docs`;
    setStatus(dirtyContent || dirtyTitle ? "Unsaved changes…" : "Saved", dirtyContent || dirtyTitle ? "" : "ok");
  } catch (e) {
    // Restore dirty flags so nothing is lost if the user retries.
    if (body.content) dirtyContent = true;
    if (body.title) dirtyTitle = true;
    if (e.status === 409) {
      conflicted = true;
      $("conflict-text").textContent = e.message + " (Copy any unsaved text before reloading.)";
      $("conflict-banner").hidden = false;
      setStatus("Not saved — conflict", "error");
    } else if (e.status === 403 || e.status === 404) {
      setStatus("Not saved — access changed", "error");
      toast(e.message, true);
      quill.disable();
    } else {
      setStatus("Not saved — retrying…", "error");
      setTimeout(() => scheduleSave(0), 3000);
    }
  } finally {
    saving = null;
  }
}

// ---- sharing dialog ----------------------------------------------------
async function openShareDialog() {
  $("share-title").textContent = doc.title;
  $("share-error").textContent = "";
  const [{ users }, { shares }] = await Promise.all([
    api("/api/users"),
    api(`/api/documents/${doc.id}/shares`),
  ]);
  const candidates = users.filter((u) => u.id !== me.id);
  $("share-user").replaceChildren(
    el("option", { value: "" }, "Choose a person…"),
    ...candidates.map((u) => el("option", { value: u.email }, `${u.name} (${u.email})`)),
  );
  renderShares(shares);
  $("share-dialog").showModal();
}

function renderShares(shares) {
  const ownerRow = el("li", {},
    el("span", { class: "avatar" }, initials(me.name)),
    el("span", { class: "who" }, `${me.name} (you)`, el("small", {}, me.email)),
    el("span", { class: "badge owner" }, "Owner"),
  );
  $("share-list").replaceChildren(
    ownerRow,
    ...shares.map((s) => {
      const roleSel = el("select", { "aria-label": `Access for ${s.name}` },
        el("option", { value: "viewer", selected: s.role === "viewer" }, "Can view"),
        el("option", { value: "editor", selected: s.role === "editor" }, "Can edit"),
      );
      roleSel.onchange = () => share(s.email, roleSel.value);
      return el("li", {},
        el("span", { class: "avatar" }, initials(s.name)),
        el("span", { class: "who" }, s.name, el("small", {}, s.email)),
        roleSel,
        el("button", { class: "danger", onclick: () => unshare(s) }, "Remove"),
      );
    }),
  );
}

async function share(email, role) {
  $("share-error").textContent = "";
  try {
    const { shares } = await api(`/api/documents/${doc.id}/shares`, { method: "POST", json: { email, role } });
    renderShares(shares);
    toast("Access updated.");
  } catch (e) {
    $("share-error").textContent = e.message;
  }
}

async function unshare(s) {
  try {
    const { shares } = await api(`/api/documents/${doc.id}/shares/${encodeURIComponent(s.user_id)}`, { method: "DELETE" });
    renderShares(shares);
    toast(`${s.name} no longer has access.`);
  } catch (e) {
    $("share-error").textContent = e.message;
  }
}

$("share-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const email = $("share-user").value;
  if (!email) return ($("share-error").textContent = "Choose a person to share with.");
  share(email, $("share-role").value);
});
$("share-close").onclick = () => $("share-dialog").close();

init();
