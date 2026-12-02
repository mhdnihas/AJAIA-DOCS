// Shared helpers for both pages.

export async function api(path, { method = "GET", json, form } = {}) {
  const opts = { method, credentials: "same-origin", headers: {} };
  if (json !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(json);
  } else if (form) {
    opts.body = form;
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw Object.assign(new Error("Network error — check your connection."), { status: 0 });
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw Object.assign(new Error(errorMessage(data) || `Request failed (${res.status})`), { status: res.status });
  }
  return data;
}

function errorMessage(data) {
  if (typeof data.error === "string") return data.error;
  // FastAPI validation errors: { detail: [{ msg, loc }] }
  if (Array.isArray(data.detail)) return data.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(" ");
  return data.detail;
}

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined) node.append(c);
  return node;
}

export function toast(message, isError = false) {
  const t = el("div", { class: "toast" + (isError ? " error" : ""), role: "status" }, message);
  document.body.append(t);
  setTimeout(() => t.remove(), 3500);
}

export function timeAgo(iso) {
  const secs = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (secs < 60) return "just now";
  if (secs < 3600) return `${Math.floor(secs / 60)} min ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)} h ago`;
  return new Date(iso).toLocaleDateString();
}

export const initials = (name) => name.split(/\s+/).map((p) => p[0]).join("").slice(0, 2).toUpperCase();

export const ROLE_LABEL = { owner: "Owner", editor: "Can edit", viewer: "Can view" };

export async function logout() {
  await api("/api/logout", { method: "POST" });
  location.href = "/";
}
