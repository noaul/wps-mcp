// WPS MCP gateway admin console. Layout and components follow the
// weknora-mcp console. All dynamic text uses textContent (client names come
// from third parties).

const CONFIG_FORMATS = [
  ["http", "HTTP 配置"],
  ["mcpServers", "mcpServers"],
  ["codex", "Codex"],
  ["fields", "表单字段"],
];

const EXAMPLE_KEY = "wpsk_xxxxxxxxxxxxxxxx";
const AUDIT_LIMIT = 300;
const THEME_STORAGE_KEY = "wps-mcp-theme";

const AUDIT_FILTERS = [
  ["all", "全部"],
  ["mcp", "MCP 调用"],
  ["admin", "管理操作"],
  ["failed", "仅失败"],
];

const ICONS = {
  copy: "M9 9h10v10H9zM5 15V5h10",
  chevron: "M9 6l6 6-6 6",
  connection:
    "M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1",
  key: "M7 15a4 4 0 1 1 3.87-5H21v3h-2v2h-3v-2h-5.13A4 4 0 0 1 7 15zM7 11.5v.01",
  plus: "M12 5v14M5 12h14",
  edit: "M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4",
  expand: "M6 9l6 6 6-6",
  folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 12h10l1-12M9 7V4h6v3",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
  up: "M12 19V5M5 12l7-7 7 7",
  lock: "M6 11h12v9H6zM8.5 11V7.5a3.5 3.5 0 0 1 7 0V11",
  activity: "M22 12h-4l-3 9L9 3l-3 9H2",
  cloud: "M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z",
  clock: "M12 6v6l4 2M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z",
  sun: "M12 3v2M12 19v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M3 12h2M19 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
  moon: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
};

const SYSTEM_VIEWS = ["overview", "audit", "security"];

const INTEGRATIONS = [
  { id: "chatgpt", label: "ChatGPT", kind: "oauth", initial: "G", creatable: true },
  { id: "claude", label: "Claude", kind: "oauth", initial: "C", creatable: true },
  { id: "gemini", label: "Gemini", kind: "oauth", initial: "✦", creatable: true },
  { id: "other", label: "其他 OAuth 客户端", kind: "oauth", initial: "O", creatable: false, hideEmpty: true },
  { id: "apikey", label: "API Key", kind: "apikey", initial: "K" },
];

const state = {
  csrf: "",
  sessionExpiresAt: 0,
  overview: null,
  creds: null,
  audit: [],
  drafts: new Map(),
  view: "overview",
  tab: "connection",
  revealed: new Map(),
  configFormat: "http",
  connectionExpanded: false,
  auditFilter: "all",
  auditSearch: "",
  pendingAction: null,
  pendingCancel: null,
  pollTimer: null,
};

const $ = (sel) => document.querySelector(sel);
const elements = {
  shell: $(".shell"),
  list: $("#integration-list"),
  navOverview: $("#nav-overview"),
  navAudit: $("#nav-audit"),
  navSecurity: $("#nav-security"),
  refresh: $("#refresh"),
  title: $("#view-title"),
  desc: $("#view-desc"),
  syncTime: $("#sync-time"),
  view: $("#view"),
  toast: $("#app-status"),
  logout: $("#logout"),
  themeToggle: $("#theme-toggle"),
  themeIcon: $("#theme-icon"),
  themeLabel: $("#theme-label"),
  sidebarDot: $("#sidebar-wps-dot"),
  sidebarLabel: $("#sidebar-wps-label"),
  openSidebar: $("#open-sidebar"),
  closeSidebar: $("#close-sidebar"),
  scrim: $("#sidebar-scrim"),
  confirmDialog: $("#confirm-dialog"),
  confirmTitle: $("#confirm-title"),
  confirmSummary: $("#confirm-summary"),
  confirmAction: $("#confirm-action"),
  promptDialog: $("#prompt-dialog"),
  promptTitle: $("#prompt-title"),
  promptLabel: $("#prompt-label"),
  promptValue: $("#prompt-value"),
  folderDialog: $("#folder-dialog"),
  folderPath: $("#folder-path"),
  folderBrowser: $("#folder-browser"),
  folderManual: $("#folder-manual"),
  folderManualAdd: $("#folder-manual-add"),
  folderTitle: $("#folder-title"),
  folderSelected: $("#folder-selected"),
  folderConfirm: $("#folder-confirm"),
  folderSelectAll: $("#folder-select-all"),
  folderSelectNone: $("#folder-select-none"),
};

function getInitialTheme() {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Ignore storage errors.
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function applyTheme(mode, persist = false) {
  document.documentElement.setAttribute("data-theme", mode);
  if (persist) {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, mode);
    } catch {
      // Ignore storage errors.
    }
  }
  const dark = mode === "dark";
  if (elements.themeIcon) {
    const path = elements.themeIcon.querySelector("path");
    if (path) path.setAttribute("d", dark ? ICONS.sun : ICONS.moon);
  }
  if (elements.themeLabel) {
    elements.themeLabel.textContent = dark ? "切换浅色主题" : "切换深色主题";
  }
  if (elements.themeToggle) {
    elements.themeToggle.setAttribute("aria-label", dark ? "切换浅色主题" : "切换深色主题");
  }
}

applyTheme(getInitialTheme());

/* Utilities */

async function request(path, options = {}) {
  const response = await fetch(path, { credentials: "same-origin", ...options });
  if (response.status === 401) {
    window.location.assign("/admin");
    throw new Error("authentication_required");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

function mutate(path, method, body) {
  return request(`/admin/api${path}`, {
    method,
    headers: { "content-type": "application/json", "x-csrf-token": state.csrf },
    body: JSON.stringify(body || {}),
  });
}

function showStatus(message, error = false) {
  elements.toast.textContent = message;
  elements.toast.className = error ? "toast error" : "toast";
  elements.toast.hidden = false;
  window.clearTimeout(showStatus.timer);
  showStatus.timer = window.setTimeout(() => (elements.toast.hidden = true), error ? 6000 : 2600);
}

function formatDate(value) {
  if (!value) return "-";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  }).format(new Date(value * 1000));
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function appendText(parent, tag, className, value) {
  const node = el(tag, className, value);
  parent.append(node);
  return node;
}

function icon(path) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const shape = document.createElementNS("http://www.w3.org/2000/svg", "path");
  shape.setAttribute("d", path);
  svg.append(shape);
  return svg;
}

function button(label, variant = "secondary", onClick, iconPath) {
  const node = el("button", `button button-${variant}`);
  node.type = "button";
  if (iconPath) node.append(icon(iconPath));
  node.append(document.createTextNode(label));
  if (onClick) node.addEventListener("click", onClick);
  return node;
}

// Disables the button and swaps its label while an async action runs.
async function withBusy(node, busyLabel, action) {
  const label = node.lastChild.textContent;
  node.disabled = true;
  node.lastChild.textContent = busyLabel;
  try {
    await action();
  } catch (error) {
    showStatus(error.message || "操作失败", true);
  } finally {
    node.disabled = false;
    node.lastChild.textContent = label;
  }
}

function smallButton(...args) {
  const node = button(...args);
  node.classList.add("button-small");
  return node;
}

async function copyText(value, label) {
  await navigator.clipboard.writeText(value);
  showStatus(`${label} 已复制`);
}

function copyButton(value, label) {
  const copy = el("button", "icon-button copy-button");
  copy.type = "button";
  copy.title = `复制 ${label}`;
  copy.setAttribute("aria-label", `复制 ${label}`);
  copy.append(icon(ICONS.copy));
  copy.addEventListener("click", () => copyText(value, label));
  return copy;
}

function group(title, note) {
  const section = el("section", "group");
  const heading = el("div", "group-heading");
  appendText(heading, "h2", "", title);
  if (note) appendText(heading, "span", "muted", note);
  const body = el("div", "group-body");
  section.append(heading, body);
  return { section, body };
}

function row(title, description, trailing, className = "") {
  const node = el("div", `row ${className}`.trim());
  const main = el("div", "row-main");
  appendText(main, "span", "row-title", title);
  if (description) appendText(main, "span", "row-description", description);
  node.append(main);
  if (trailing) node.append(trailing);
  return node;
}

function valueRow(title, value, copyable = false) {
  const node = el("div", "row wrap-mobile");
  const main = el("div", "row-main");
  appendText(main, "span", "row-title", title);
  appendText(main, "span", "row-value", value || "-");
  node.append(main);
  if (copyable && value) node.append(copyButton(value, title));
  return node;
}

function switchControl(checked, label, disabled, onChange) {
  const control = el("label", "switch");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.checked = checked;
  input.disabled = disabled;
  input.setAttribute("aria-label", label);
  input.addEventListener("change", () => onChange(input.checked, input));
  control.append(input, el("span", "switch-track"));
  return control;
}

function createSegment(name, value, label, checked, disabled, onChange) {
  const control = el("label", "segment");
  const input = document.createElement("input");
  input.type = "radio";
  input.name = name;
  input.value = value;
  input.checked = checked;
  input.disabled = disabled;
  input.addEventListener("change", () => {
    if (input.checked) onChange(value);
  });
  control.append(input);
  appendText(control, "span", "", label);
  return control;
}

function badge(text, tone = "") {
  return el("span", `badge ${tone}`.trim(), text);
}

/* Model */

function capabilities() {
  return state.overview?.capabilities || [];
}

function credentialsOf(id) {
  if (!state.creds) return [];
  if (id === "apikey") {
    return state.creds.keys.map((k) => ({
      kind: "apikey", id: k.id, label: k.name, enabled: k.enabled, access: k.access,
      createdAt: k.created_at, rotatedAt: k.rotated_at, lastUsedAt: k.last_used_at,
    }));
  }
  return state.creds.oauth
    .filter((c) => (c.provider || "other") === id)
    .map((c) => ({
      kind: "oauth", id: c.client_id, label: c.name, enabled: c.enabled, access: c.access,
      provider: c.provider || "other", managed: Boolean(c.managed), redirectUris: c.redirect_uris || [],
      createdAt: c.created_at, rotatedAt: c.rotated_at, firstSeen: c.first_seen, lastUsedAt: c.last_used_at,
    }));
}

function integrations() {
  const oauthOn = state.overview?.oauth_enabled !== false;
  return INTEGRATIONS.filter(({ kind }) => kind !== "oauth" || oauthOn)
    .map((integration) => ({ ...integration, credentials: credentialsOf(integration.id) }))
    .filter((integration) => !integration.hideEmpty || integration.credentials.length || state.view === integration.id);
}

function currentIntegration() {
  return integrations().find(({ id }) => id === state.view);
}

function credentialStatus(credential) {
  return credential.enabled ? badge("已启用", "ok") : badge("已停用", "off");
}

function capabilityLabel(id) {
  return capabilities().find((c) => c.id === id)?.label || id;
}

function accessSummary(access) {
  const mode = access.mode === "full" ? "全权限" : `${access.capabilities.length} 项能力`;
  const scope = access.write_scope === "selected" ? `写入限 ${access.write_folders.length} 个文件夹` : "整个云盘可写";
  const read = access.read_scope === "selected" ? `读取限 ${access.read_folders.length} 个文件夹` : "读取不限制目录";
  return `${mode} · ${read} · ${scope}`;
}

function initialDraft(access) {
  return {
    mode: access.mode,
    capabilities: new Set(access.capabilities),
    readScope: access.read_scope || "all",
    readFolders: (access.read_folders || []).map((f) => ({ ...f })),
    writeScope: access.write_scope,
    folders: access.write_folders.map((f) => ({ ...f })),
  };
}

function draftKey(credential) {
  return `${credential.kind}:${credential.id}`;
}

function draftFor(credential) {
  const key = draftKey(credential);
  if (!state.drafts.has(key)) state.drafts.set(key, initialDraft(credential.access));
  return state.drafts.get(key);
}

function policyPayload(draft) {
  return {
    mode: draft.mode,
    capabilities: draft.mode === "full" ? [] : [...draft.capabilities].sort(),
    read_scope: draft.readScope,
    read_folders: draft.readScope === "selected" ? draft.readFolders : [],
    write_scope: draft.writeScope,
    write_folders: draft.writeScope === "selected" ? draft.folders : [],
  };
}

function policyIsDirty(access, draft) {
  const a = policyPayload(initialDraft(access));
  const b = policyPayload(draft);
  return JSON.stringify(a) !== JSON.stringify(b);
}

function policyIsValid(draft) {
  if (draft.mode === "capabilities" && draft.capabilities.size === 0) return false;
  if (draft.readScope === "selected" && draft.readFolders.length === 0) return false;
  if (draft.writeScope === "selected" && draft.folders.length === 0) return false;
  return true;
}

function mcpConfigText(format, secret) {
  const token = secret || EXAMPLE_KEY;
  const url = state.overview.mcp_url;
  if (format === "fields") {
    return [`名称: wps`, `服务器 URL: ${url}`, `Auth Token: Bearer ${token}`].join("\n");
  }
  if (format === "codex") {
    return [
      "# ~/.codex/config.toml",
      "[mcp_servers.wps]",
      `url = "${url}"`,
      'bearer_token_env_var = "WPS_MCP_TOKEN"',
      "tool_timeout_sec = 180",
      "",
      `# 运行前: export WPS_MCP_TOKEN=${token}`,
    ].join("\n");
  }
  const server = { type: "http", url, headers: { Authorization: `Bearer ${token}` } };
  return JSON.stringify(format === "mcpServers" ? { mcpServers: { wps: server } } : server, null, 2);
}

/* Actions */

function confirmAction(title, summary, actionLabel, action, options = {}) {
  state.pendingAction = action;
  state.pendingCancel = options.onCancel || null;
  elements.confirmTitle.textContent = title;
  elements.confirmSummary.textContent = summary;
  elements.confirmAction.textContent = actionLabel;
  elements.confirmAction.className = `button ${options.danger ? "button-danger-solid" : "button-primary"}`;
  elements.confirmDialog.returnValue = "";
  elements.confirmDialog.showModal();
}

function promptText(title, label, value) {
  elements.promptTitle.textContent = title;
  elements.promptLabel.textContent = label;
  elements.promptValue.value = value || "";
  elements.promptDialog.returnValue = "";
  elements.promptDialog.showModal();
  elements.promptValue.select();
  return new Promise((resolve) => {
    elements.promptDialog.addEventListener(
      "close",
      () => resolve(elements.promptDialog.returnValue === "confirm" ? elements.promptValue.value.trim() : null),
      { once: true },
    );
  });
}

function credentialUpdate(credential, body) {
  return credential.kind === "apikey"
    ? mutate(`/keys/${encodeURIComponent(credential.id)}`, "PATCH", body)
    : mutate("/oauth", "PATCH", { client_id: credential.id, ...body });
}

async function updateCredential(credential, body, message) {
  await credentialUpdate(credential, body);
  await loadAll();
  showStatus(message);
}

async function saveAccessPolicy(credential, draft) {
  await credentialUpdate(credential, { access: policyPayload(draft) });
  state.drafts.delete(draftKey(credential));
  await loadAll();
  showStatus("权限已应用，立即生效");
}

async function rotateCredential(credential) {
  if (credential.kind === "apikey") {
    const result = await mutate(`/keys/${encodeURIComponent(credential.id)}/rotate`, "POST");
    state.revealed.set(credential.id, { kind: "token", secret: result.token });
    await loadAll();
    showStatus("已生成新 Key，旧 Key 已失效");
  } else {
    const result = await mutate("/oauth/rotate", "POST", { client_id: credential.id });
    state.revealed.set(credential.id, { kind: "secret", secret: result.client_secret });
    await loadAll();
    showStatus("已生成新 Client Secret，旧 Secret 已失效");
  }
}

async function deleteCredential(credential) {
  if (credential.kind === "apikey") await mutate(`/keys/${encodeURIComponent(credential.id)}`, "DELETE");
  else await mutate("/oauth", "DELETE", { client_id: credential.id });
  state.drafts.delete(draftKey(credential));
  state.tab = "connection";
  await loadAll();
  showStatus(`「${credential.label}」已删除`);
}

async function startWpsLogin() {
  await mutate("/wps-login", "POST");
  await loadAll();
}

/* Folder picker */

// Multi-select folder picker. Checked folders persist while browsing; the
// promise resolves with the full selection, or null when cancelled.
function pickFolders(title, initial) {
  const selected = new Map(initial.map((f) => [f.id, { ...f }]));
  const parents = {};
  let current = "0";
  let listed = [];

  function summarize() {
    const names = [...selected.values()].map((f) => f.name || f.id);
    elements.folderSelected.textContent = names.length
      ? `已选 ${names.length} 个：${names.slice(0, 3).join("、")}${names.length > 3 ? " 等" : ""}`
      : "尚未选择";
    elements.folderSelected.title = names.join("\n");
    elements.folderConfirm.textContent = names.length ? `确定（${names.length}）` : "确定";
    elements.folderConfirm.disabled = false;
    elements.folderSelectAll.disabled = !listed.length || listed.every((f) => selected.has(f.id));
    elements.folderSelectNone.disabled = !names.length;
  }

  function syncChecks() {
    for (const input of elements.folderBrowser.querySelectorAll("input[type=checkbox]")) {
      input.checked = selected.has(input.dataset.id);
    }
    summarize();
  }

  function checkbox(folder, label) {
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = selected.has(folder.id);
    input.dataset.id = folder.id;
    input.setAttribute("aria-label", `选择 ${label}`);
    input.addEventListener("change", () => {
      if (input.checked) selected.set(folder.id, folder);
      else selected.delete(folder.id);
      summarize();
    });
    return input;
  }

  function folderRow(folder, { openable = true, title } = {}) {
    const label = title || folder.name || folder.id;
    const node = el("label", "row folder-row");
    const main = el("div", "row-main");
    if (openable) {
      const open = el("button", "link-button", label);
      open.type = "button";
      open.title = "打开文件夹";
      open.addEventListener("click", (event) => {
        event.preventDefault();
        load(folder.id);
      });
      main.append(open);
    } else appendText(main, "span", "row-title", label);
    appendText(main, "span", "row-value", folder.id);
    node.append(checkbox(folder, label), icon(ICONS.folder), main);
    if (openable) {
      const chevron = el("span", "chevron");
      chevron.append(icon(ICONS.chevron));
      node.append(chevron);
    }
    return node;
  }

  async function load(parent) {
    listed = [];
    summarize();
    elements.folderBrowser.replaceChildren(row("加载中…"));
    try {
      const data = await request(`/admin/api/folders?parent=${encodeURIComponent(parent)}`);
      current = parent;
      if (data.parent) parents[parent] = data.parent;
      elements.folderPath.textContent =
        parent === "0" ? "我的云文档（根目录）" : `当前：${data.parent?.name || parent}`;
      const rows = [];
      if (parent !== "0") {
        const up = smallButton("上一级", "ghost", () => load(parents[parent]?.parent_id || "0"), ICONS.up);
        const here = { id: parent, name: data.parent?.name || "" };
        const self = folderRow(here, { openable: false, title: `当前文件夹：${here.name || parent}` });
        self.append(up);
        self.classList.add("folder-current");
        rows.push(self);
      }
      listed = data.folders.map((folder) => ({ id: folder.id, name: folder.name || "" }));
      for (const folder of listed) rows.push(folderRow(folder));
      if (!data.folders.length) rows.push(row("没有子文件夹", ""));
      elements.folderBrowser.replaceChildren(...rows);
      summarize();
    } catch (error) {
      elements.folderBrowser.replaceChildren(row("无法列出文件夹", `${error.message}；可直接填写文件夹 ID`));
    }
  }

  function addManual() {
    const id = elements.folderManual.value.trim();
    if (!id) return;
    if (!selected.has(id)) selected.set(id, { id, name: "" });
    elements.folderManual.value = "";
    summarize();
    showStatus("已添加文件夹 ID");
  }

  elements.folderSelectAll.onclick = () => {
    for (const folder of listed) selected.set(folder.id, folder);
    syncChecks();
  };
  elements.folderSelectNone.onclick = () => {
    selected.clear();
    syncChecks();
  };
  elements.folderTitle.textContent = title;
  elements.folderManual.value = "";
  elements.folderManualAdd.onclick = addManual;
  elements.folderManual.onkeydown = (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      addManual();
    }
  };
  summarize();
  elements.folderDialog.returnValue = "";
  elements.folderDialog.showModal();
  load(current);
  return new Promise((resolve) => {
    elements.folderDialog.addEventListener(
      "close",
      () => resolve(elements.folderDialog.returnValue === "confirm" ? [...selected.values()] : null),
      { once: true },
    );
  });
}

/* Navigation */

function setSidebar(open) {
  elements.shell.classList.toggle("sidebar-visible", open);
  elements.scrim.hidden = !open;
}

function writeHash() {
  const hash = SYSTEM_VIEWS.includes(state.view) ? state.view : `${state.view}/${state.tab}`;
  if (location.hash.slice(1) !== hash) history.replaceState(null, "", `#${hash}`);
}

function readHash() {
  const [view = "overview", ...rest] = decodeURIComponent(location.hash.slice(1)).split("/");
  return { view: view || "overview", tab: rest.join("/") || "connection" };
}

function selectView(view, tab = "connection") {
  state.view = view;
  state.tab = tab;
  setSidebar(false);
  render();
  window.scrollTo(0, 0);
}

function selectTab(tab) {
  state.tab = tab;
  render();
}

function integrationAvatar(integration, large = false) {
  return el("span", `client-avatar avatar-${integration.id}${large ? " large" : ""}`, integration.initial);
}

function renderNav() {
  elements.list.replaceChildren();
  for (const [node, id] of [[elements.navOverview, "overview"], [elements.navAudit, "audit"], [elements.navSecurity, "security"]]) {
    if (state.view === id) node.setAttribute("aria-current", "page");
    else node.removeAttribute("aria-current");
  }
  for (const integration of integrations()) {
    const item = el("button", "nav-item");
    item.type = "button";
    if (state.view === integration.id) item.setAttribute("aria-current", "page");
    item.append(integrationAvatar(integration), el("span", "nav-name", integration.label));
    const enabled = integration.credentials.filter(({ enabled }) => enabled).length;
    appendText(item, "span", "nav-count", String(integration.credentials.length));
    item.title = `${enabled} / ${integration.credentials.length} 个凭据已启用`;
    item.addEventListener("click", () => selectView(integration.id));
    elements.list.append(item);
  }
  elements.list.setAttribute("aria-busy", "false");
}

function renderSidebarStatus() {
  const ok = state.overview?.kdocs?.ok;
  if (elements.sidebarDot) {
    elements.sidebarDot.className = `status-dot ${ok ? "on" : ok === false ? "off" : "warn"}`;
  }
  if (elements.sidebarLabel) {
    elements.sidebarLabel.textContent = ok ? "WPS 云文档已连接" : ok === false ? "WPS 需要重新授权" : "WPS 状态未检测";
  }
}

/* Overview */

function renderOverview(view) {
  const o = state.overview;
  const all = integrations().flatMap(({ credentials }) => credentials);
  const enabled = all.filter(({ enabled }) => enabled).length;
  const login = o.wps_login;

  // Status & endpoint strip
  const strip = el("section", "card status-strip");
  const stripLeft = el("div", "status-strip-left");
  const badges = el("div", "status-badges");
  const gwBadge = el("span", "badge ok");
  gwBadge.append(el("span", "status-dot on"), document.createTextNode("MCP 网关运行中"));
  const wpsBadge = el("span", `badge ${o.kdocs.ok ? "ok" : o.kdocs.ok === false ? "off" : "warn"}`);
  wpsBadge.append(
    el("span", `status-dot ${o.kdocs.ok ? "on" : o.kdocs.ok === false ? "off" : "warn"}`),
    document.createTextNode(o.kdocs.ok ? "WPS 云文档已授权" : o.kdocs.ok === false ? "WPS 授权异常" : "WPS 未检测"),
  );
  badges.append(gwBadge, wpsBadge);
  if (o.global_policy?.allow_destructive) badges.append(badge("删除/覆盖：已允许", "warn"));
  const endpointLine = el("div", "endpoint-inline");
  appendText(endpointLine, "span", "endpoint-label", "服务地址");
  appendText(endpointLine, "code", "endpoint-value", o.mcp_url);
  endpointLine.append(smallButton("复制", "ghost", () => copyText(o.mcp_url, "MCP 地址"), ICONS.copy));
  stripLeft.append(badges, endpointLine);

  const stripActions = el("div", "status-strip-actions");
  const quickCheck = smallButton("立即检测", "secondary", () =>
    withBusy(quickCheck, "检测中…", async () => {
      await request("/admin/api/overview?check=1");
      await loadAll();
      showStatus("已检测");
    }),
  );
  const quickReauth = smallButton("重新授权", "primary", () => withBusy(quickReauth, "启动中…", startWpsLogin));
  quickReauth.disabled = Boolean(login && !login.done);
  stripActions.append(quickCheck, quickReauth);
  strip.append(stripLeft, stripActions);
  view.append(strip);

  const stats = el("div", "stat-grid");
  const stat = (label, value, meta, iconPath, { text = false, tone = "" } = {}) => {
    const node = el("div", "stat");
    const head = el("div", "stat-head");
    appendText(head, "span", "stat-label", label);
    head.append(icon(iconPath));
    const val = appendText(node, "strong", `${text ? "stat-text" : "num"}${tone ? ` tone-${tone}` : ""}`.trim(), value);
    node.prepend(head);
    appendText(node, "span", "stat-meta", meta);
    stats.append(node);
    return val;
  };
  const since = Date.now() / 1000 - 86400;
  const calls = state.audit.filter((e) => !e.tool.startsWith("admin.") && e.ts >= since);
  const failedCalls = calls.filter((e) => !e.ok).length;
  const saturated = state.audit.length >= AUDIT_LIMIT && state.audit.at(-1).ts >= since;
  stat("已启用凭据", `${enabled} / ${all.length}`, "OAuth 客户端与 API Key", ICONS.key);
  stat(
    "WPS 连接",
    o.kdocs.ok ? "正常" : o.kdocs.ok === false ? "异常" : "未检测",
    `Token 来源：${o.token_source}`,
    ICONS.cloud,
    { text: true, tone: o.kdocs.ok ? "ok" : o.kdocs.ok === false ? "off" : "" },
  );
  stat(
    "近 24 小时调用",
    `${calls.length}${saturated ? "+" : ""}`,
    failedCalls ? `其中 ${failedCalls} 次失败` : "全部工具调用正常",
    ICONS.activity,
  );
  stat("审计记录", String(state.audit.length), `保留最近 ${AUDIT_LIMIT} 条调用与变更`, ICONS.clock);
  view.append(stats);

  if (o.env_token_set) {
    appendText(view, "div", "callout warning", ".env 中设置了 WPS_MCP_KDOCS_TOKEN，它的优先级高于网页授权结果；使用网页授权请删除该变量并重启。");
  }
  if (login && !login.done) {
    const card = el("section", "card reveal");
    const header = el("div", "card-header");
    const title = el("div", "card-title");
    appendText(title, "h2", "", "WPS 授权进行中");
    appendText(title, "span", "muted", "用个人 WPS 账号登录并确认授权，5 分钟内有效；完成后本页自动更新");
    header.append(title);
    card.append(header);
    if (login.url) {
      const link = el("a", "button button-primary", "打开 WPS 授权页");
      link.href = login.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      const actions = el("div", "secret-row");
      actions.append(link);
      card.append(actions);
    }
    view.append(card);
    window.clearTimeout(state.pollTimer);
    state.pollTimer = window.setTimeout(() => state.view === "overview" && loadAll(), 3000);
  } else if (login?.done && !login.ok) {
    appendText(view, "div", "callout warning", `上次授权未完成：${login.message || "已取消或超时"}`);
  }

  const grid = el("div", "overview-grid");
  const leftCol = el("div", "overview-col");
  const rightCol = el("div", "overview-col");

  // Integrations
  const clients = group("接入方式", "每个凭据单独配置权限与目录范围");
  for (const integration of integrations()) {
    const node = el("div", "row clickable");
    node.tabIndex = 0;
    node.setAttribute("role", "button");
    const main = el("div", "row-main");
    appendText(main, "span", "row-title", integration.label);
    const names = integration.credentials.map(({ label }) => label).join("、");
    appendText(
      main,
      "span",
      "row-description",
      `${integration.kind === "oauth" ? "OAuth 授权" : "API Key"} · ${integration.credentials.length} 个凭据${names ? `：${names}` : ""}`,
    );
    const chevron = el("span", "chevron");
    chevron.append(icon(ICONS.chevron));
    node.append(integrationAvatar(integration), main, chevron);
    node.addEventListener("click", () => selectView(integration.id));
    node.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectView(integration.id);
      }
    });
    clients.body.append(node);
  }
  leftCol.append(clients.section);

  // Service status
  const service = group("服务状态", `检测于 ${formatDate(o.kdocs.checked_at)}`);
  service.body.append(row("MCP 网关", `统一入口 ${o.mcp_url}`, badge("正常", "ok")));
  const wpsActions = el("div", "row-actions");
  const check = smallButton("立即检测", "secondary", () =>
    withBusy(check, "检测中…", async () => {
      await request("/admin/api/overview?check=1");
      await loadAll();
      showStatus("已检测");
    }),
  );
  const reauth = smallButton("重新授权", "primary", () => withBusy(reauth, "启动中…", startWpsLogin));
  reauth.disabled = Boolean(login && !login.done);
  wpsActions.append(check, reauth);
  service.body.append(
    row(
      "WPS 云文档",
      `${o.kdocs.ok ? "已授权" : o.kdocs.error || "尚未授权"} · token 来源 ${o.token_source}`,
      o.kdocs.ok ? badge("可用", "ok") : badge("不可用", "off"),
      "wrap-mobile",
    ),
  );
  service.body.append(row("授权操作", "通过官方 kdocs-cli 浏览器授权；token 过期时在此续期", wpsActions, "wrap-mobile"));
  leftCol.append(service.section);

  // Global policy
  const policy = group("全局安全开关", "服务器 .env 配置，对所有凭据生效");
  const g = o.global_policy;
  policy.body.append(
    row("全局读取目录", g.read_root_folder_ids.length ? g.read_root_folder_ids.join(", ") : "不限制", null),
    row("全局写入目录", g.write_root_folder_ids.length ? g.write_root_folder_ids.join(", ") : "不限制", null),
    row("删除 / 覆盖类操作", "kdocs_call 中的删除、关闭、覆盖类调用", g.allow_destructive ? badge("允许", "warn") : badge("禁止", "ok")),
    row("公开分享", "scope=anyone 的分享链接", g.allow_public_share ? badge("允许", "warn") : badge("禁止", "ok")),
    row("通用调用 kdocs_call", "高级能力的总开关", g.generic_call ? badge("开启", "info") : badge("关闭")),
  );
  rightCol.append(policy.section);

  // Recent changes
  const audit = group("变更记录", "最近 12 条管理操作");
  const list = el("ol", "group-body audit-list");
  audit.body.replaceWith(list);
  const changes = state.audit.filter((e) => e.tool.startsWith("admin.")).slice(0, 12);
  if (!changes.length) {
    const empty = el("li", "row");
    appendText(empty, "span", "muted", "暂无变更记录");
    list.append(empty);
  }
  for (const record of changes) {
    const item = el("li", "row");
    const main = el("div", "row-main");
    appendText(main, "span", "row-title", auditLabel(record));
    appendText(main, "span", "row-description", auditDetail(record));
    item.append(main, el("span", "muted num", formatDate(record.ts)));
    list.append(item);
  }
  rightCol.append(audit.section);

  grid.append(leftCol, rightCol);
  view.append(grid);
}

const AUDIT_LABELS = {
  "admin.login": "管理员登录",
  "admin.key.create": "创建 API Key",
  "admin.key.update": "更新 API Key",
  "admin.key.rotate": "轮换 API Key",
  "admin.key.delete": "删除 API Key",
  "admin.oauth.create": "创建 OAuth 凭据",
  "admin.oauth.rotate": "轮换 Client Secret",
  "admin.oauth.update": "更新 OAuth 客户端",
  "admin.oauth.delete": "移除 OAuth 客户端",
  "admin.defaults.update": "更新默认权限",
  "admin.wps.reauthorize": "发起 WPS 授权",
  "admin.password.change": "修改网关密码",
};

function auditLabel(record) {
  return AUDIT_LABELS[record.tool] || record.tool;
}

function auditDetail(record) {
  const p = record.params || {};
  const parts = [];
  if (p.name) parts.push(p.name);
  if (p.changes?.length) parts.push(`修改：${p.changes.join("、")}`);
  if (p.enabled !== undefined) parts.push(p.enabled ? "已启用" : "已停用");
  if (p.ip) parts.push(p.ip);
  if (!record.ok) parts.push("失败");
  return parts.join(" · ") || "管理员";
}

/* Audit view */

function renderAudit(view) {
  const toolbar = el("div", "audit-toolbar");
  const filters = el("div", "segmented-control");
  for (const [value, label] of AUDIT_FILTERS) {
    filters.append(
      createSegment("audit-filter", value, label, state.auditFilter === value, false, () => {
        state.auditFilter = value;
        renderAuditRows();
      }),
    );
  }
  const search = el("input", "text-input audit-search");
  search.type = "search";
  search.placeholder = "搜索工具名、调用方或参数…";
  search.value = state.auditSearch;
  search.setAttribute("aria-label", "搜索审计日志");
  search.addEventListener("input", () => {
    state.auditSearch = search.value;
    renderAuditRows();
  });
  toolbar.append(filters, search);
  view.append(toolbar);

  const { section, body } = group("审计日志", `最近 ${AUDIT_LIMIT} 条 · 不记录文档正文和 token`);
  section.classList.add("audit-table");
  const noteEl = section.querySelector(".group-heading .muted");

  function renderAuditRows() {
    body.replaceChildren();
    const query = state.auditSearch.trim().toLowerCase();
    const items = state.audit.filter((e) => {
      if (state.auditFilter === "mcp" && e.tool.startsWith("admin.")) return false;
      if (state.auditFilter === "admin" && !e.tool.startsWith("admin.")) return false;
      if (state.auditFilter === "failed" && e.ok) return false;
      if (!query) return true;
      const haystack = `${e.tool} ${auditLabel(e)} ${e.caller || ""} ${e.error || ""} ${JSON.stringify(e.params || {})}`.toLowerCase();
      return haystack.includes(query);
    });
    if (noteEl) {
      noteEl.textContent = `显示 ${items.length} / ${state.audit.length} 条 · 不记录文档正文和 token`;
    }
    if (!items.length) {
      body.append(row("暂无匹配记录", query ? "可清空筛选条件查看全部日志" : ""));
      return;
    }
    for (const e of items) {
      const params = Object.entries(e.params || {})
        .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`)
        .join("  ");
      const node = row(
        e.tool.startsWith("admin.") ? auditLabel(e) : e.tool,
        `${formatDate(e.ts)} · ${e.caller}${e.error ? ` · ${e.error}` : ""}`,
        e.ok ? badge("成功", "ok") : badge("失败", "off"),
        "wrap-mobile",
      );
      if (params) appendText(node.querySelector(".row-main"), "span", "row-value", params);
      body.append(node);
    }
  }

  renderAuditRows();
  view.append(section);
}

/* Security view */

function passwordField(label, autocomplete, hint) {
  const field = el("label", "field");
  appendText(field, "span", "field-label", label);
  const input = el("input", "text-input");
  input.type = "password";
  input.required = true;
  input.autocomplete = autocomplete;
  input.maxLength = 256;
  field.append(input);
  if (hint) appendText(field, "span", "field-hint", hint);
  return { field, input };
}

function renderSecurity(view) {
  const info = state.overview.password;
  const status = group("网关密码", "用于登录本控制台，以及 ChatGPT 等客户端的 OAuth 授权");
  status.body.append(
    row(
      "当前密码",
      info.source === "console"
        ? `已在控制台修改 · ${formatDate(info.changed_at)}；保存在服务器 data/admin_password_hash，优先于 .env`
        : "来自服务器 .env（WPS_MCP_ADMIN_PASSWORD / WPS_MCP_ADMIN_PASSWORD_HASH）",
      badge(info.source === "console" ? "控制台" : ".env"),
      "wrap-mobile",
    ),
    row("当前会话", `到期时间 ${formatDate(state.sessionExpiresAt)}；会话最长 8 小时`),
  );
  view.append(status.section);

  const card = el("section", "card");
  const header = el("div", "card-header");
  const title = el("div", "card-title");
  appendText(title, "h2", "", "修改密码");
  appendText(title, "span", "muted", "修改后其他浏览器中的管理会话立即退出；已授权的客户端不受影响");
  header.append(title);
  const form = el("form", "card-body form");
  const current = passwordField("当前密码", "current-password");
  const next = passwordField("新密码", "new-password", `至少 ${info.min_length} 个字符，建议使用密码管理器生成`);
  const confirm = passwordField("确认新密码", "new-password");
  next.input.minLength = info.min_length;
  const error = el("div", "callout error");
  error.setAttribute("role", "alert");
  error.hidden = true;
  const actions = el("div", "form-actions");
  const submit = el("button", "button button-primary", "修改密码");
  submit.type = "submit";
  actions.append(submit);
  form.append(current.field, next.field, confirm.field, error, actions);

  const fail = (message, input) => {
    error.textContent = message;
    error.hidden = false;
    input?.focus();
  };
  form.addEventListener("input", () => (error.hidden = true));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (next.input.value.length < info.min_length) return fail(`新密码至少 ${info.min_length} 个字符`, next.input);
    if (next.input.value !== confirm.input.value) return fail("两次输入的新密码不一致", confirm.input);
    if (next.input.value === current.input.value) return fail("新密码不能与当前密码相同", next.input);
    submit.disabled = true;
    try {
      const result = await mutate("/password", "POST", { current: current.input.value, new: next.input.value });
      state.csrf = result.csrf;
      form.reset();
      await loadAll();
      showStatus("密码已修改，其他管理会话已退出");
    } catch (err) {
      fail(err.message, err.message.includes("当前密码") ? current.input : null);
    } finally {
      submit.disabled = false;
    }
  });
  card.append(header, form);
  view.append(card);

  appendText(
    view,
    "div",
    "callout",
    "忘记密码时：在服务器上删除 data/admin_password_hash 并重启容器，即恢复为 .env 中配置的密码。",
  );
}

/* Integration view */

function renderTabs(parent, integration) {
  const bar = el("div", "tabs");
  bar.setAttribute("role", "tablist");
  const tab = (id, label, iconPath, extra) => {
    const node = el("button", "tab");
    node.type = "button";
    node.setAttribute("role", "tab");
    node.setAttribute("aria-selected", String(state.tab === id));
    node.append(icon(iconPath), el("span", "tab-label", label));
    if (extra) node.append(extra);
    node.addEventListener("click", () => selectTab(id));
    bar.append(node);
    return node;
  };
  tab("connection", "连接信息", ICONS.connection);
  for (const credential of integration.credentials) {
    tab(credential.id, credential.label, ICONS.key, el("span", `status-dot${credential.enabled ? " on" : ""}`));
  }
  if (integration.kind === "apikey") tab("new", "新增 Key", ICONS.plus).classList.add("tab-add");
  else {
    if (integration.creatable) tab("new", "新增凭据", ICONS.plus).classList.add("tab-add");
    tab("defaults", "默认权限", ICONS.shield).classList.add("tab-add");
  }
  parent.append(bar);
}

function renderConfigBlock(secret, note) {
  const wrapper = el("div", "config");
  const toolbar = el("div", "config-toolbar");
  const formats = el("div", "segmented-control");
  for (const [value, label] of CONFIG_FORMATS) {
    formats.append(
      createSegment("config-format", value, label, state.configFormat === value, false, () => {
        state.configFormat = value;
        render();
      }),
    );
  }
  const text = mcpConfigText(state.configFormat, secret);
  toolbar.append(formats, el("span", "spacer"), smallButton("复制", "secondary", () => copyText(text, "MCP 配置"), ICONS.copy));
  wrapper.append(toolbar);
  if (note) appendText(wrapper, "p", "config-note", note);
  wrapper.append(el("pre", "config-block", text));
  return wrapper;
}

function oauthSteps(integration) {
  if (integration.id === "gemini") {
    return [
      "Gemini 网页版 → 设置 → 已关联的应用（Connected Apps）→ 添加自定义应用（菜单名称以当前界面为准）",
      "在「Connect to an MCP server」中，将上方 HTTPS 地址填入「MCP Server URL」",
      "如需手动配置：在本页「新增凭据」中填写 Gemini 实际提供的回调 URL 并创建凭据，再将 Client ID 与 Client Secret 填入「Additional settings」的同名字段；不要使用 ChatGPT 或 Claude 的回调地址",
      "如 Gemini 支持自动注册，可留空 Client ID 和 Client secret 后点击 Next；连接后凭据会自动出现在本页，按「默认权限」获得初始权限",
      "跳转到网关后确认授权并输入网关密码，返回 Gemini 完成连接；可在凭据页配置能力与目录范围",
    ];
  }
  if (integration.id === "chatgpt") {
    return [
      "ChatGPT → 设置 → 应用（Apps）→ 高级设置中开启开发者模式（工作区需管理员允许）",
      "创建应用 / 连接器：MCP 服务器 URL 填上方地址，认证选 OAuth",
      "方式 A（推荐）：在本页「新增凭据」创建凭据，在连接器的高级 OAuth 设置中填写 Client ID 与 Client Secret",
      "方式 B：不填 Client ID，ChatGPT 自动注册；授权完成后客户端会自动出现在本页，按「默认权限」获得初始权限",
      "跳转到网关时确认授权并输入网关密码，然后在凭据页配置能力与写入范围",
    ];
  }
  if (integration.id === "claude") {
    return [
      "Claude → 设置 → 连接器（Connectors）→ 添加自定义连接器",
      "远程 MCP 服务器 URL 填上方地址",
      "方式 A（推荐）：在本页「新增凭据」创建凭据，在「高级设置」中填写 OAuth Client ID 与 Client Secret",
      "方式 B：留空 Client ID，Claude 自动注册；连接后客户端会自动出现在本页",
      "点击连接，跳转到网关后确认授权并输入网关密码，然后在凭据页配置能力与写入范围",
    ];
  }
  return [
    "其他支持 OAuth 的 MCP 客户端（Cursor、VS Code、mcp-remote 等）连接上方地址时会自动注册",
    "完成网关密码登录后会出现在本页，按「默认权限」获得初始权限，可随时停用或调整",
  ];
}

function renderConnectionTab(parent, integration) {
  const o = state.overview;
  const oauth = integration.kind === "oauth";
  const card = el("section", "card");
  const header = el("div", "card-header");
  const title = el("div", "card-title");
  appendText(title, "h2", "", "连接信息");
  appendText(
    title,
    "span",
    "muted",
    oauth
      ? `所有 ${integration.label} 凭据共用以下地址，每个凭据有独立的 Client ID 和权限`
      : "所有 API Key 共用以下地址，每个 Key 有独立的权限",
  );
  const toggle = smallButton(state.connectionExpanded ? "收起" : "展开详情", "ghost", () => {
    state.connectionExpanded = !state.connectionExpanded;
    render();
  }, ICONS.expand);
  toggle.classList.add("expand-toggle");
  toggle.setAttribute("aria-expanded", String(state.connectionExpanded));
  header.append(title, toggle);
  card.append(header);

  const body = el("div", "card-body");
  body.append(
    valueRow("MCP 地址", o.mcp_url, true),
    row(
      "认证方式",
      oauth
        ? `OAuth 2.1 授权码 + PKCE，Scope ${o.oauth.scope}；支持预创建凭据或自动注册（DCR / CIMD）`
        : "Bearer API Key（请求头 Authorization: Bearer <Key>）",
    ),
  );
  if (state.connectionExpanded) {
    if (oauth) {
      body.append(
        valueRow("Scope", o.oauth.scope, true),
        valueRow("Issuer", o.oauth.issuer, true),
        valueRow("Authorization URL", o.oauth.authorize, true),
        valueRow("Token URL", o.oauth.token, true),
        valueRow("Registration URL（DCR）", o.oauth.register, true),
      );
      const defaults = o.oauth.default_redirects[integration.id];
      if (defaults?.length) body.append(valueRow("默认回调 URL", defaults.join("\n"), true));
    } else {
      if (o.sse_url) body.append(valueRow("SSE 地址（旧客户端）", o.sse_url, true));
      const configRow = el("div", "row row-block");
      configRow.append(renderConfigBlock(undefined, "示例配置：将 Key 替换为对应凭据的 Key"));
      body.append(configRow);
    }
  }
  card.append(body);
  parent.append(card);

  const guide = el("section", "card subtle");
  appendText(guide, "h3", "card-subtitle", "接入步骤");
  const steps = el("ol", "steps");
  const items = oauth
    ? oauthSteps(integration)
    : [
        "在「新增 Key」中为每个应用（LobeHub、Codex、Cursor……）创建一个 Key",
        "创建后复制带 Key 的配置，粘贴到对应应用",
        "在 Key 页配置能力与写入范围，可随时停用、轮换或删除",
      ];
  for (const text of items) appendText(steps, "li", "", text);
  guide.append(steps);
  parent.append(guide);

  if (!oauth && state.creds.env_keys.length) {
    const env = group(".env 中配置的 Key", "只读 · 全权限");
    for (const key of state.creds.env_keys) {
      env.body.append(row(key.name, "来自 WPS_MCP_STATIC_KEYS；在服务器 .env 中删除并重启后停用", badge("全权限", "warn")));
    }
    parent.append(env.section);
  }
}

function renderRevealed(parent, credential) {
  const revealed = state.revealed.get(credential.id);
  if (!revealed) return;
  const token = revealed.kind === "token";
  const card = el("section", "card reveal");
  const header = el("div", "card-header");
  const title = el("div", "card-title");
  appendText(title, "h2", "", token ? "新 API Key" : "新 Client Secret");
  appendText(title, "span", "muted", "只显示这一次，刷新或离开页面后无法再次查看");
  header.append(title, smallButton("我已保存", "ghost", () => {
    state.revealed.delete(credential.id);
    render();
  }));
  const secretRow = el("div", "secret-row");
  secretRow.append(el("code", "secret-value", revealed.secret), copyButton(revealed.secret, token ? "API Key" : "Client Secret"));
  card.append(header, secretRow);
  if (token) {
    card.append(renderConfigBlock(revealed.secret, "已填入该 Key，可直接粘贴"));
  } else {
    const fields = el("div", "card-body");
    fields.append(
      valueRow("Client ID", credential.id, true),
      valueRow("MCP 地址", state.overview.mcp_url, true),
      valueRow("回调 URL", credential.redirectUris.join("\n"), true),
    );
    card.append(fields);
  }
  parent.append(card);
}

function renderCredentialHeader(parent, integration, credential) {
  const header = el("div", "credential-header");
  const text = el("div", "credential-title");
  const titleRow = el("div", "credential-title-row");
  appendText(titleRow, "h2", "", credential.label);
  const rename = el("button", "icon-button icon-button-small");
  rename.type = "button";
  rename.title = "重命名";
  rename.setAttribute("aria-label", "重命名");
  rename.append(icon(ICONS.edit));
  rename.addEventListener("click", async () => {
    const name = await promptText("重命名", "凭据名称（用途）", credential.label);
    if (name && name !== credential.label) {
      updateCredential(credential, { name }, "名称已更新").catch((e) => showStatus(e.message, true));
    }
  });
  titleRow.append(rename, credentialStatus(credential));
  const meta = el("div", "credential-meta");
  appendText(meta, "code", "", credential.id);
  meta.append(copyButton(credential.id, credential.kind === "oauth" ? "Client ID" : "凭据 ID"));
  appendText(meta, "span", "muted", accessSummary(credential.access));
  text.append(titleRow, meta);

  const toggle = switchControl(credential.enabled, `启用 ${credential.label}`, false, (checked, input) =>
    confirmAction(
      `${checked ? "启用" : "停用"}「${credential.label}」`,
      checked
        ? "该凭据将重新可用。"
        : credential.kind === "apikey"
          ? "停用后使用该 Key 的请求会被拒绝，可随时重新启用。"
          : "停用后该客户端的工具列表为空、所有调用被拒绝，可随时重新启用。",
      checked ? "确认启用" : "确认停用",
      () => updateCredential(credential, { enabled: checked }, `「${credential.label}」已${checked ? "启用" : "停用"}`),
      { danger: !checked, onCancel: () => (input.checked = credential.enabled) },
    ),
  );
  header.append(integrationAvatar(integration, true), text, toggle);
  parent.append(header);
}

function renderCredentialSettings(parent, credential) {
  if (credential.kind === "oauth") {
    const { section, body } = group("OAuth 凭据", credential.managed ? "预创建" : "客户端自动注册");
    body.append(valueRow("Client ID", credential.id, true));
    if (credential.managed) {
      body.append(
        row(
          "Client Secret",
          `现有 Secret 不可查看，轮换后旧 Secret 立即失效${credential.rotatedAt ? ` · 上次轮换 ${formatDate(credential.rotatedAt)}` : ""}`,
          button("轮换 Secret", "secondary", () =>
            confirmAction(`轮换「${credential.label}」的 Client Secret`, "现有 Client Secret 将立即失效，需要在客户端中更新。",
              "确认轮换", () => rotateCredential(credential)),
          ),
          "wrap-mobile",
        ),
      );
      const redirectRow = el("div", "row row-stack");
      const main = el("div", "row-main");
      appendText(main, "span", "row-title", "回调 URL");
      appendText(main, "span", "row-description", "必须与客户端显示的回调地址完全一致；多个地址用空格分隔");
      const input = el("input", "text-input");
      input.type = "text";
      input.value = credential.redirectUris.join(" ");
      input.spellcheck = false;
      input.setAttribute("aria-label", `${credential.label} 回调 URL`);
      const save = button("保存", "primary", () =>
        updateCredential(credential, { redirect_uris: input.value }, "回调 URL 已更新").catch((e) => showStatus(e.message, true)),
      );
      save.disabled = true;
      input.addEventListener("input", () => {
        save.disabled = input.value.trim() === credential.redirectUris.join(" ");
      });
      redirectRow.append(main, input, save);
      body.append(redirectRow, row("创建时间", formatDate(credential.createdAt)));
    } else {
      body.append(
        row("来源", credential.id.startsWith("https://") ? "客户端元数据文档（CIMD）" : "动态客户端注册（DCR）"),
        row("首次连接", formatDate(credential.firstSeen)),
      );
    }
    body.append(row("最近使用", formatDate(credential.lastUsedAt)));
    parent.append(section);
    return;
  }
  const { section, body } = group("API Key");
  body.append(
    row("创建时间", formatDate(credential.createdAt)),
    row("最近使用", formatDate(credential.lastUsedAt)),
    row(
      "Key",
      `旧 Key 不可查看；丢失时轮换生成新 Key，权限保持不变${credential.rotatedAt ? ` · 上次轮换 ${formatDate(credential.rotatedAt)}` : ""}`,
      button("轮换 Key", "secondary", () =>
        confirmAction(`轮换「${credential.label}」`, "旧 Key 将立即失效，新 Key 只显示一次。", "确认轮换", () => rotateCredential(credential)),
      ),
      "wrap-mobile",
    ),
  );
  parent.append(section);
}

function renderCapabilityControls(parent, idPrefix, draft) {
  const full = draft.mode === "full";
  const { section, body } = group("MCP 权限", full ? "可调用全部工具（仍受全局安全开关约束）" : "仅暴露已开启能力对应的工具");
  const modes = el("div", "segmented-control");
  modes.append(
    createSegment(`${idPrefix}-access`, "capabilities", "按能力授权", !full, false, () => {
      draft.mode = "capabilities";
      if (draft.capabilities.size === 0) draft.capabilities.add("files.read");
      render();
    }),
    createSegment(`${idPrefix}-access`, "full", "全权限", full, false, () => {
      draft.mode = "full";
      render();
    }),
  );
  body.append(row("授权方式", full ? "包含新建、编辑、覆盖、分享与高级调用" : "按能力逐项开启", modes, "wrap-mobile"));
  for (const capability of capabilities()) {
    const node = row(
      capability.label,
      `${capability.description} · ${capability.tools.join(", ")}`,
      switchControl(full || draft.capabilities.has(capability.id), capability.label, full, (checked) => {
        if (checked) draft.capabilities.add(capability.id);
        else draft.capabilities.delete(capability.id);
        render();
      }),
      full ? "disabled" : "",
    );
    appendText(node.querySelector(".row-title"), "code", "capability-id", capability.id);
    body.append(node);
  }
  body.append(row("始终可用", state.overview.always_allowed.join(", "), badge("内置"), "disabled"));
  body.append(row("删除文件", "kdocs 不提供删除接口，网关也禁止删除类调用", badge("不支持"), "disabled"));
  parent.append(section);
  if (full) {
    appendText(parent, "div", "callout warning", "全权限会开放新建、编辑、整份覆盖、分享和高级调用，只应授予可信客户端。");
  }
}

function renderScopeControls(parent, idPrefix, draft) {
  renderDirectoryScope(parent, idPrefix, draft, "read");
  renderDirectoryScope(parent, idPrefix, draft, "write");
}

function renderDirectoryScope(parent, idPrefix, draft, direction) {
  const reading = direction === "read";
  const scopeKey = reading ? "readScope" : "writeScope";
  const folders = reading ? draft.readFolders : draft.folders;
  const label = reading ? "可读目录" : "可写目录";
  const all = draft[scopeKey] === "all";
  const { section, body } = group(label, all ? "整个云盘" : `已选择 ${folders.length} 个文件夹`);
  const scope = el("div", "segmented-control");
  scope.append(
    createSegment(`${idPrefix}-${direction}-scope`, "selected", "指定文件夹", !all, false, () => {
      draft[scopeKey] = "selected";
      render();
    }),
    createSegment(`${idPrefix}-${direction}-scope`, "all", "整个云盘", all, false, () => {
      draft[scopeKey] = "all";
      render();
    }),
  );
  body.append(row("访问范围", reading ? "限制搜索、列表、正文、链接和下载；范围外文件不可读取" : "限制新建、修改、移动等写操作；不会自动授予读取权限", scope, "wrap-mobile"));
  if (!all) {
    for (const [index, folder] of folders.entries()) {
      const remove = el("button", "icon-button icon-button-small");
      remove.type = "button";
      remove.title = "移除";
      remove.setAttribute("aria-label", `移除 ${folder.name || folder.id}`);
      remove.append(icon(ICONS.trash));
      remove.addEventListener("click", () => {
        folders.splice(index, 1);
        render();
      });
      const node = el("div", "row");
      const main = el("div", "row-main");
      appendText(main, "span", "row-title", folder.name || "（未命名文件夹）");
      appendText(main, "span", "row-value", folder.id);
      node.append(icon(ICONS.folder), main, remove);
      body.append(node);
    }
    body.append(
      row(
        folders.length ? `已选择 ${folders.length} 个文件夹` : "尚未选择文件夹",
        "可一次勾选多个；包含所选文件夹的全部子文件夹",
        button(folders.length ? "修改选择" : "选择文件夹", "secondary", async () => {
          const picked = await pickFolders(reading ? "选择可读目录" : "选择可写目录", folders);
          if (picked) {
            folders.splice(0, folders.length, ...picked);
            render();
          }
        }, ICONS.plus),
        "wrap-mobile",
      ),
    );
  }
  const g = state.overview.global_policy[`${direction}_root_folder_ids`] || [];
  if (g.length) body.append(row(`全局${label}`, `同时受 .env 限制：${g.join(", ")}`, badge("取交集", "warn"), "disabled"));
  parent.append(section);
}

function renderDangerZone(parent, credential) {
  const oauth = credential.kind === "oauth";
  const { section, body } = group("危险操作");
  section.classList.add("danger-zone");
  body.append(
    row(
      oauth ? (credential.managed ? "删除凭据" : "移除客户端") : "删除 Key",
      oauth
        ? credential.managed
          ? "删除该 Client ID，使用它的客户端将无法再授权，且无法恢复"
          : "清除该客户端的权限设置；它再次连接时会按默认权限重新登记。要立即阻止访问请使用停用"
        : "删除后使用该 Key 的客户端立即无法访问，且无法恢复",
      button(oauth && !credential.managed ? "移除" : "删除", "danger", () =>
        confirmAction(`删除「${credential.label}」`, "该操作无法撤销，凭据的权限设置也会一并删除。", "确认删除",
          () => deleteCredential(credential), { danger: true }),
      ),
      "wrap-mobile",
    ),
  );
  parent.append(section);
}

function renderSaveBar(parent, access, draft, label, onSave, { always = false } = {}) {
  if (!always && !policyIsDirty(access, draft)) return;
  const valid = policyIsValid(draft);
  const bar = el("div", "save-bar");
  const summary = accessSummary(policyPayload(draft));
  appendText(bar, "span", "", valid ? `${summary} · 有未保存的更改` : `${summary} · 配置不完整`);
  const actions = el("div", "bar-actions");
  actions.append(
    button("撤销更改", "ghost", () => onSave(null)),
    Object.assign(
      button("应用权限", "primary", () =>
        confirmAction(
          `更新「${label}」的权限`,
          draft.mode === "full" ? "该凭据将可调用全部工具。" : `该凭据将启用 ${draft.capabilities.size} 项能力。`,
          "确认应用",
          () => onSave(draft),
          { danger: draft.mode === "full" },
        ),
      ),
      { disabled: !valid },
    ),
  );
  bar.append(actions);
  parent.append(bar);
}

function renderNewTab(parent, integration) {
  const oauth = integration.kind === "oauth";
  const card = el("section", "card");
  const header = el("div", "card-header");
  const title = el("div", "card-title");
  appendText(title, "h2", "", oauth ? `新增 ${integration.label} 凭据` : "新增 API Key");
  appendText(
    title,
    "span",
    "muted",
    oauth
      ? "生成独立的 Client ID 与 Client Secret；默认只读，创建后可调整权限"
      : "为一个应用或用途创建独立的 Key；默认只读，创建后可调整权限",
  );
  header.append(title);
  const form = el("form", "card-body form");
  const nameField = el("label", "field");
  appendText(nameField, "span", "field-label", "名称（用途）");
  const name = el("input", "text-input");
  name.required = true;
  name.maxLength = 60;
  name.placeholder = oauth ? "例如：工作账号" : "例如：LobeHub";
  nameField.append(name);
  form.append(nameField);
  let redirect;
  if (oauth) {
    const redirectField = el("label", "field");
    appendText(redirectField, "span", "field-label", "回调 URL");
    redirect = el("input", "text-input");
    redirect.type = "text";
    redirect.required = true;
    redirect.spellcheck = false;
    const defaults = state.overview.oauth.default_redirects[integration.id] || [];
    redirect.value = defaults.join(" ");
    if (!defaults.length) redirect.placeholder = "填写客户端实际提供的 HTTPS 回调 URL";
    redirectField.append(redirect);
    appendText(redirectField, "span", "field-hint", defaults.length
      ? `${integration.label} 的默认回调地址；多个用空格分隔，创建后也可修改`
      : `请填写 ${integration.label} 实际提供的回调地址，必须完全一致；多个用空格分隔，创建后也可修改`);
    form.append(redirectField);
  }
  const actions = el("div", "form-actions");
  const submit = el("button", "button button-primary", oauth ? "创建凭据" : "创建 Key");
  submit.type = "submit";
  actions.append(submit);
  form.append(actions);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    const readOnly = { mode: "capabilities", capabilities: ["files.read"], read_scope: "all", read_folders: [], write_scope: "all", write_folders: [] };
    try {
      if (oauth) {
        const result = await mutate("/oauth", "POST", {
          provider: integration.id, name: name.value.trim(), redirect_uris: redirect.value, access: readOnly,
        });
        state.revealed.set(result.client.client_id, { kind: "secret", secret: result.client_secret });
        state.tab = result.client.client_id;
      } else {
        const result = await mutate("/keys", "POST", { name: name.value.trim(), access: readOnly });
        state.revealed.set(result.key.id, { kind: "token", secret: result.token });
        state.tab = result.key.id;
      }
      await loadAll();
      showStatus(oauth ? "凭据已创建" : "Key 已创建");
    } catch (error) {
      showStatus(error.message, true);
      submit.disabled = false;
    }
  });
  card.append(header, form);
  parent.append(card);
  window.setTimeout(() => name.focus(), 0);
}

function renderDefaultsTab(parent) {
  const defaults = state.creds.defaults;
  const key = "defaults";
  if (!state.drafts.has(key)) state.drafts.set(key, { ...initialDraft(defaults.oauth_access), enabled: defaults.oauth_enabled });
  const draft = state.drafts.get(key);
  const { section, body } = group("新客户端", "只影响之后首次连接的客户端");
  body.append(
    row(
      "登录后立即可用",
      draft.enabled ? "新客户端完成网关密码登录后即可使用" : "新客户端默认停用，需在本页手动启用",
      switchControl(draft.enabled, "新客户端立即可用", false, (checked) => {
        draft.enabled = checked;
        render();
      }),
    ),
  );
  parent.append(section);
  renderCapabilityControls(parent, "defaults", draft);
  renderScopeControls(parent, "defaults", draft);
  const dirty = policyIsDirty(defaults.oauth_access, draft) || draft.enabled !== defaults.oauth_enabled;
  if (dirty) {
    renderSaveBar(parent, defaults.oauth_access, draft, "新 OAuth 客户端默认", async (value) => {
      if (value) {
        await mutate("/defaults", "PUT", { oauth_access: policyPayload(value), oauth_enabled: value.enabled });
        showStatus("默认权限已保存");
      }
      state.drafts.delete(key);
      await loadAll();
    }, { always: true });
  }
}

function renderIntegration(view, integration) {
  const known = ["connection", "new", "defaults", ...integration.credentials.map(({ id }) => id)];
  if (!known.includes(state.tab)) state.tab = "connection";

  const header = el("div", "page-header");
  const text = el("div", "page-header-text");
  appendText(text, "h2", "", integration.label);
  appendText(text, "span", "muted", `${integration.kind === "oauth" ? "OAuth 授权" : "API Key"} · ${integration.credentials.length} 个凭据 · 权限按凭据单独管理`);
  header.append(integrationAvatar(integration, true), text);
  view.append(header);
  renderTabs(view, integration);

  const panel = el("div", "tab-panel");
  panel.setAttribute("role", "tabpanel");
  view.append(panel);
  if (state.tab === "connection") return renderConnectionTab(panel, integration);
  if (state.tab === "new") return renderNewTab(panel, integration);
  if (state.tab === "defaults") {
    appendText(panel, "div", "callout", "默认权限适用于所有自动注册（未使用预创建凭据）的 OAuth 客户端，包括 ChatGPT、Claude、Gemini 和其他客户端；只影响之后首次连接的客户端。");
    return renderDefaultsTab(panel);
  }
  const credential = integration.credentials.find(({ id }) => id === state.tab);
  const draft = draftFor(credential);
  renderCredentialHeader(panel, integration, credential);
  renderRevealed(panel, credential);
  renderCredentialSettings(panel, credential);
  renderCapabilityControls(panel, credential.id, draft);
  renderScopeControls(panel, credential.id, draft);
  renderDangerZone(panel, credential);
  renderSaveBar(panel, credential.access, draft, credential.label, async (value) => {
    if (value) await saveAccessPolicy(credential, value);
    else {
      state.drafts.delete(draftKey(credential));
      render();
    }
  });
}

function render() {
  renderNav();
  renderSidebarStatus();
  const view = elements.view;
  view.replaceChildren();
  view.classList.remove("integration-view");
  const integration = currentIntegration();
  if (integration) {
    view.classList.add("integration-view");
    elements.title.textContent = integration.label;
    if (elements.desc) {
      elements.desc.textContent = `${integration.kind === "oauth" ? "OAuth 2.1 客户端" : "Bearer API Key"} · 能力与读写目录范围控制`;
    }
    document.title = `${integration.label} · WPS MCP 管理`;
    renderIntegration(view, integration);
  } else if (state.view === "security") {
    elements.title.textContent = "安全设置";
    if (elements.desc) elements.desc.textContent = "网关管理密码与当前登录会话";
    document.title = "安全设置 · WPS MCP 管理";
    renderSecurity(view);
  } else if (state.view === "audit") {
    elements.title.textContent = "审计日志";
    if (elements.desc) elements.desc.textContent = "MCP 工具调用与控制台管理操作记录";
    document.title = "审计日志 · WPS MCP 管理";
    renderAudit(view);
  } else {
    state.view = "overview";
    elements.title.textContent = "概览";
    if (elements.desc) elements.desc.textContent = "WPS 连接健康、凭据权限与调用审计";
    document.title = "WPS MCP 管理";
    renderOverview(view);
  }
  writeHash();
}

async function loadAll(showMessage = false) {
  elements.refresh.disabled = true;
  elements.refresh.querySelector("svg")?.classList.add("spin");
  try {
    const [session, overview, creds, audit] = await Promise.all([
      request("/admin/api/session"),
      request("/admin/api/overview"),
      request("/admin/api/credentials"),
      request(`/admin/api/audit?limit=${AUDIT_LIMIT}`),
    ]);
    state.csrf = session.csrf;
    state.sessionExpiresAt = session.expires_at;
    state.overview = overview;
    state.creds = creds;
    state.audit = audit.entries;
    if (elements.syncTime) {
      elements.syncTime.textContent = `同步于 ${new Intl.DateTimeFormat("zh-CN", {
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date())}`;
    }
    render();
    if (showMessage) showStatus("状态已刷新");
  } catch (error) {
    if (error.message !== "authentication_required") showStatus("管理数据加载失败", true);
  } finally {
    elements.refresh.disabled = false;
    elements.refresh.querySelector("svg")?.classList.remove("spin");
  }
}

elements.navOverview.addEventListener("click", () => selectView("overview"));
elements.navAudit.addEventListener("click", () => selectView("audit"));
elements.navSecurity.addEventListener("click", () => selectView("security"));
elements.themeToggle?.addEventListener("click", () => {
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  applyTheme(next, true);
});
// Cancel buttons are type="button" so Enter in a dialog field submits the
// primary action instead of cancelling.
for (const node of document.querySelectorAll("dialog [data-close]")) {
  node.addEventListener("click", () => node.closest("dialog").close("cancel"));
}
elements.openSidebar.addEventListener("click", () => setSidebar(true));
elements.closeSidebar.addEventListener("click", () => setSidebar(false));
elements.scrim.addEventListener("click", () => setSidebar(false));
window.addEventListener("hashchange", () => {
  const { view, tab } = readHash();
  if (view !== state.view || tab !== state.tab) selectView(view, tab);
});
elements.refresh.addEventListener("click", () => {
  state.drafts.clear();
  loadAll(true);
});
elements.logout.addEventListener("click", async () => {
  await fetch("/admin/logout", { method: "POST", credentials: "same-origin" });
  window.location.assign("/admin");
});
elements.confirmDialog.addEventListener("close", async () => {
  const action = state.pendingAction;
  const cancel = state.pendingCancel;
  state.pendingAction = null;
  state.pendingCancel = null;
  if (elements.confirmDialog.returnValue !== "confirm" || !action) {
    cancel?.();
    return;
  }
  elements.confirmAction.disabled = true;
  try {
    await action();
  } catch (error) {
    cancel?.();
    showStatus(error.message || "操作失败", true);
  } finally {
    elements.confirmAction.disabled = false;
  }
});

({ view: state.view, tab: state.tab } = readHash());
loadAll();
