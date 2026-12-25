// Mail Hub MCP Unified Admin Console for WPS MCP
const THEME_KEY = 'wps-mcp-theme';
const ACCENT_KEY = 'wps-mcp.accent';
const GLASS_KEY = 'wps-mcp.glass';
const AUDIT_LIMIT = 300;
const EXAMPLE_KEY = 'wpsk_xxxxxxxxxxxxxxxx';

const ACCENT_PRESETS = [
  { key: 'blue', label: '拂晓蓝' },
  { key: 'indigo', label: '靛蓝' },
  { key: 'purple', label: '酱紫' },
  { key: 'pink', label: '品红' },
  { key: 'orange', label: '日暮橙' },
  { key: 'green', label: '极光绿' },
  { key: 'cyan', label: '明青' },
  { key: 'slate', label: '石板灰' }
];

const DANGER_CAPS = new Set(['files.overwrite', 'files.share', 'advanced.call']);

const PROVIDER_LABELS = {
  chatgpt: 'ChatGPT',
  claude: 'Claude',
  gemini: 'Gemini',
  other: 'OAuth 客户端'
};

const AUDIT_LABELS = {
  'admin.login': '管理员登录',
  'admin.key.create': '创建客户端令牌',
  'admin.key.update': '更新客户端令牌',
  'admin.key.rotate': '重置客户端令牌',
  'admin.key.delete': '删除客户端令牌',
  'admin.oauth.create': '预建 OAuth 凭据',
  'admin.oauth.rotate': '轮换 Client Secret',
  'admin.oauth.update': '更新 OAuth 客户端',
  'admin.oauth.delete': '移除 OAuth 客户端',
  'admin.defaults.update': '更新默认 OAuth 权限',
  'admin.wps.reauthorize': '发起 WPS 网页续期授权',
  'admin.password.change': '修改网关管理员密码'
};

const SVG = {
  brand: '<path d="M7 4.5h6.8L18.5 9.2v10.3a1.5 1.5 0 0 1-1.5 1.5H7a1.5 1.5 0 0 1-1.5-1.5V6A1.5 1.5 0 0 1 7 4.5z"/><path d="M13.5 4.5V9.5h5M8.5 13.5h7M8.5 17h4.5"/>',
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  cloud: '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
  folder: '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
  key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m21 2-9.6 9.6M15.5 7.5l3 3L22 7l-3-3"/>',
  book: '<path d="M2 4h6a4 4 0 0 1 4 4v12a3 3 0 0 0-3-3H2zm20 0h-6a4 4 0 0 0-4 4v12a3 3 0 0 1 3-3h7z"/>',
  logs: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  palette: '<circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.93 0 1.5-.67 1.5-1.5 0-.39-.15-.74-.39-1.01-.23-.26-.38-.61-.38-.99 0-.83.67-1.5 1.5-1.5H16c3.31 0 6-2.69 6-6 0-4.96-4.49-9-10-9z"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36M21 3v6h-6"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  edit: '<path d="M17 3a2.83 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
  trash: '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  close: '<path d="M18 6 6 18M6 6l12 12"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  flask: '<path d="M10 2v7.31l-4.79 8.38A2 2 0 0 0 6.94 21h10.12a2 2 0 0 0 1.73-3.31L14 9.31V2M8.5 2h7M7 16h10"/>',
  arrow: '<path d="M7 17 17 7M7 7h10v10"/>',
  up: '<path d="M12 19V5M5 12l7-7 7 7"/>'
};

const NAV_GROUPS = [
  { items: [{ id: 'dashboard', label: '仪表盘', icon: 'dashboard' }] },
  { title: '云盘与连接', items: [{ id: 'wps', label: 'WPS 授权与连接', icon: 'cloud' }] },
  { title: '授权与接入', items: [
    { id: 'clients', label: '客户端授权', icon: 'key' },
    { id: 'guide', label: '接入说明', icon: 'book' }
  ]},
  { title: '系统', items: [
    { id: 'logs', label: '调用日志', icon: 'logs' },
    { id: 'settings', label: '系统设置', icon: 'settings' }
  ]}
];
const ALL_TABS = NAV_GROUPS.flatMap(g => g.items);

const app = {
  theme: 'light',
  accent: 'blue',
  glass: true,
  csrf: '',
  sessionExpiresAt: 0,
  overview: null,
  creds: null,
  audit: [],
  tab: 'dashboard',
  sidebarOpen: false,
  appearanceOpen: false,
  clientFilter: 'all',
  guideTab: 'oauth',
  configFormat: 'mcpServers',
  auditFilter: 'all',
  auditQuery: '',
  checking: false,
  reauthing: false,
  pollTimer: null,
  defaultsDraft: null,
  savingDefaults: false,
  pwForm: { current: '', next: '', confirm: '', saving: false, error: '' },
  modal: null,
  folderPicker: null,
  lastSync: null
};

function initAppearance() {
  try {
    const t = localStorage.getItem(THEME_KEY);
    app.theme = (t === 'light' || t === 'dark') ? t : (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    const a = localStorage.getItem(ACCENT_KEY);
    if (a && ACCENT_PRESETS.some(p => p.key === a)) app.accent = a;
    app.glass = localStorage.getItem(GLASS_KEY) !== 'off';
  } catch {}
  syncRootAttrs();
}

function syncRootAttrs() {
  const root = document.documentElement;
  root.setAttribute('data-theme', app.theme);
  root.setAttribute('data-accent', app.accent);
  root.setAttribute('data-glass', app.glass ? 'on' : 'off');
}

function readInitialTab() {
  const raw = location.hash.replace(/^#\/?/, '').split('/')[0].trim();
  if (raw === 'overview') return 'dashboard';
  if (raw === 'audit') return 'logs';
  if (raw === 'security') return 'settings';
  return ALL_TABS.some(t => t.id === raw) ? raw : 'dashboard';
}

function svgEl(name) {
  const wrap = document.createElement('span');
  wrap.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (SVG[name] || '') + '</svg>';
  return wrap.firstElementChild;
}

function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2).toLowerCase(), v);
    else if (v === true) node.setAttribute(k, '');
    else node.setAttribute(k, String(v));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function toast(msg, kind = '') {
  const root = document.getElementById('toast-root');
  if (!root) return;
  const item = h('div', { class: 'toast-item ' + kind }, msg);
  root.append(item);
  setTimeout(() => item.remove(), kind === 'error' ? 4500 : 2800);
}

async function copyText(text, label = '内容') {
  try {
    await navigator.clipboard.writeText(text);
    toast('已复制' + label, 'success');
  } catch {
    toast('复制失败，请手动选中复制', 'error');
  }
}

function fmtSec(sec) {
  if (!sec) return '—';
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(new Date(sec * 1000));
}

async function request(path, options = {}) {
  const res = await fetch(path, {
    credentials: 'same-origin',
    ...options,
    headers: { Accept: 'application/json', ...(options.headers || {}) }
  });
  if (res.status === 401) {
    location.assign('/admin');
    throw new Error('authentication_required');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ('请求失败 (' + res.status + ')'));
  return data;
}

function mutate(path, method, body) {
  return request('/admin/api' + path, {
    method,
    headers: {
      'Content-Type': 'application/json',
      'x-csrf-token': app.csrf
    },
    body: JSON.stringify(body || {})
  });
}

function cloneAccessDraft(acc) {
  const src = acc || {};
  const caps = Array.isArray(src.capabilities) && src.capabilities.length ? [...src.capabilities] : ['files.read'];
  return {
    mode: src.mode === 'full' ? 'full' : 'capabilities',
    capabilities: caps,
    readScope: src.read_scope === 'selected' ? 'selected' : 'all',
    readFolders: Array.isArray(src.read_folders) ? src.read_folders.map(f => ({ id: String(f.id), name: f.name || '' })) : [],
    writeScope: src.write_scope === 'selected' ? 'selected' : 'all',
    writeFolders: Array.isArray(src.write_folders) ? src.write_folders.map(f => ({ id: String(f.id), name: f.name || '' })) : []
  };
}

function buildAccessPayload(draft) {
  return {
    mode: draft.mode,
    capabilities: draft.mode === 'full' ? [] : [...draft.capabilities].sort(),
    read_scope: draft.readScope,
    read_folders: draft.readScope === 'selected' ? draft.readFolders : [],
    write_scope: draft.writeScope,
    write_folders: draft.writeScope === 'selected' ? draft.writeFolders : []
  };
}

function validateAccessDraft(draft) {
  if (draft.mode === 'capabilities' && draft.capabilities.length === 0) return '按能力授权时请至少勾选一项功能能力';
  if (draft.readScope === 'selected' && draft.readFolders.length === 0) return '可读目录选择「指定文件夹」时请至少选择一个文件夹';
  if (draft.writeScope === 'selected' && draft.writeFolders.length === 0) return '可写目录选择「指定文件夹」时请至少选择一个文件夹';
  return '';
}

async function loadAll(silent = false) {
  try {
    const [session, overview, creds, audit] = await Promise.all([
      request('/admin/api/session'),
      request('/admin/api/overview'),
      request('/admin/api/credentials'),
      request('/admin/api/audit?limit=' + AUDIT_LIMIT)
    ]);
    app.csrf = session.csrf || '';
    app.sessionExpiresAt = session.expires_at || 0;
    app.overview = overview;
    app.creds = creds;
    app.audit = Array.isArray(audit.entries) ? audit.entries : [];
    app.lastSync = Math.floor(Date.now() / 1000);
    if (!app.defaultsDraft && creds?.defaults) {
      app.defaultsDraft = {
        enabled: creds.defaults.oauth_enabled !== false,
        ...cloneAccessDraft(creds.defaults.oauth_access)
      };
    }
    scheduleLoginPoll();
    render();
  } catch (err) {
    if (!silent && err.message !== 'authentication_required') {
      toast(err.message || '加载管理数据失败', 'error');
    }
  }
}

function scheduleLoginPoll() {
  clearTimeout(app.pollTimer);
  const job = app.overview?.wps_login;
  if (job && !job.done) {
    app.pollTimer = setTimeout(async () => {
      try {
        const res = await request('/admin/api/wps-login');
        if (res.job?.done) {
          await request('/admin/api/overview?check=1').catch(() => {});
          await loadAll(true);
          if (res.job.ok) toast('WPS 云文档网页授权已完成', 'success');
        } else {
          if (app.overview) app.overview.wps_login = res.job;
          render();
          scheduleLoginPoll();
        }
      } catch {}
    }, 2500);
  }
}

function allClients() {
  const out = [];
  for (const c of (app.creds?.oauth || [])) {
    out.push({
      kind: 'oauth',
      id: c.client_id,
      label: c.name || c.client_id,
      provider: c.provider || 'other',
      providerLabel: PROVIDER_LABELS[c.provider] || 'OAuth 客户端',
      managed: Boolean(c.managed),
      redirectUris: Array.isArray(c.redirect_uris) ? c.redirect_uris : [],
      enabled: c.enabled !== false,
      access: c.access || { mode: 'capabilities', capabilities: ['files.read'], read_scope: 'all', read_folders: [], write_scope: 'all', write_folders: [] },
      createdAt: c.created_at || c.first_seen || 0,
      lastUsedAt: c.last_used_at || 0
    });
  }
  for (const k of (app.creds?.keys || [])) {
    out.push({
      kind: 'token',
      id: k.id,
      label: k.name || k.id,
      provider: 'apikey',
      providerLabel: 'Bearer 令牌',
      managed: true,
      redirectUris: [],
      enabled: k.enabled !== false,
      access: k.access || { mode: 'capabilities', capabilities: ['files.read'], read_scope: 'all', read_folders: [], write_scope: 'all', write_folders: [] },
      createdAt: k.created_at || 0,
      lastUsedAt: k.last_used_at || 0
    });
  }
  return out;
}

function navigate(tab) {
  app.tab = tab;
  app.sidebarOpen = false;
  app.appearanceOpen = false;
  history.replaceState(null, '', location.pathname + '#/' + tab);
  render();
}

function toggleTheme() {
  app.theme = app.theme === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem(THEME_KEY, app.theme); } catch {}
  syncRootAttrs();
  render();
}

function setAccent(key) {
  app.accent = key;
  try { localStorage.setItem(ACCENT_KEY, key); } catch {}
  syncRootAttrs();
  render();
}

function setGlass(on) {
  app.glass = on;
  try { if (on) localStorage.removeItem(GLASS_KEY); else localStorage.setItem(GLASS_KEY, 'off'); } catch {}
  syncRootAttrs();
  render();
}

async function runWpsCheck() {
  app.checking = true;
  render();
  try {
    await request('/admin/api/overview?check=1');
    await loadAll(true);
    if (app.overview?.kdocs?.ok) toast('WPS 云文档连接正常', 'success');
    else toast(app.overview?.kdocs?.error || 'WPS 授权不可用，请重新授权', 'error');
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    app.checking = false;
    render();
  }
}

async function startWpsReauth() {
  app.reauthing = true;
  render();
  try {
    await mutate('/wps-login', 'POST', {});
    await loadAll(true);
    toast('已启动 WPS 官方授权流程，请点击授权链接完成登录', 'success');
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    app.reauthing = false;
    render();
  }
}

function openCreateTokenModal() {
  app.modal = {
    type: 'client',
    mode: 'create-token',
    label: '',
    provider: 'apikey',
    redirectUris: '',
    enabled: true,
    ...cloneAccessDraft({ mode: 'capabilities', capabilities: ['files.read'] }),
    submitting: false
  };
  render();
}

function openCreateOAuthModal() {
  const defaults = app.overview?.oauth?.default_redirects || {};
  app.modal = {
    type: 'client',
    mode: 'create-oauth',
    label: '',
    provider: 'gemini',
    redirectUris: (defaults.gemini || []).join(' '),
    enabled: true,
    ...cloneAccessDraft({ mode: 'capabilities', capabilities: ['files.read'] }),
    submitting: false
  };
  render();
}

function openEditModal(client) {
  app.modal = {
    type: 'client',
    mode: 'edit',
    client,
    label: client.label,
    provider: client.provider,
    redirectUris: (client.redirectUris || []).join(' '),
    enabled: client.enabled,
    ...cloneAccessDraft(client.access),
    submitting: false
  };
  render();
}

function openFolderPicker(title, initialFolders, onConfirm) {
  const selected = new Map((initialFolders || []).map(f => [String(f.id), { id: String(f.id), name: f.name || '' }]));
  app.folderPicker = {
    title,
    selected,
    parents: {},
    current: '0',
    pathLabel: '我的云文档（根目录）',
    currentInfo: null,
    listed: [],
    loading: true,
    error: '',
    manualInput: '',
    onConfirm
  };
  render();
  loadFolderList('0');
}

async function loadFolderList(parent) {
  const fp = app.folderPicker;
  if (!fp) return;
  fp.loading = true;
  fp.error = '';
  fp.listed = [];
  render();
  try {
    const data = await request('/admin/api/folders?parent=' + encodeURIComponent(parent));
    if (app.folderPicker !== fp) return;
    fp.current = parent;
    if (data.parent) fp.parents[parent] = data.parent;
    fp.currentInfo = data.parent || null;
    fp.pathLabel = parent === '0' ? '我的云文档（根目录）' : ('当前：' + (data.parent?.name || parent));
    fp.listed = (data.folders || []).map(item => ({ id: String(item.id), name: item.name || '' }));
  } catch (err) {
    if (app.folderPicker !== fp) return;
    fp.error = err.message || '无法列出文件夹';
  } finally {
    if (app.folderPicker === fp) {
      fp.loading = false;
      render();
    }
  }
}

function renderLoginJobBanner() {
  const job = app.overview?.wps_login;
  if (!job) return null;
  if (!job.done) {
    return h('section', { class: 'card status-strip' },
      h('div', { class: 'status-strip-left' },
        h('div', { class: 'status-badges' },
          h('span', { class: 'badge badge-accent' }, h('span', { class: 'status-dot on' }), 'WPS 官方授权进行中')
        ),
        h('span', { class: 'card-subtitle' }, '请在打开的金山文档官方页面登录个人 WPS 账号并确认授权（5 分钟内有效，完成后自动刷新）')
      ),
      job.url ? h('div', { class: 'status-strip-actions' },
        h('a', { class: 'btn btn-primary', href: job.url, target: '_blank', rel: 'noopener noreferrer' },
          h('span', {}, '打开 WPS 官方授权页'), svgEl('arrow')
        ),
        h('button', { type: 'button', class: 'btn btn-sm', onClick: () => copyText(job.url, ' WPS 授权链接') },
          svgEl('copy'), h('span', {}, '复制链接')
        )
      ) : null
    );
  }
  if (!job.ok && job.message) {
    return h('div', { class: 'callout warning' }, '上次 WPS 授权未完成：' + job.message);
  }
  return null;
}

function renderScopeEditor(draft) {
  const gPolicy = app.overview?.global_policy || {};
  return ['read', 'write'].map(dir => {
    const isRead = dir === 'read';
    const scopeKey = isRead ? 'readScope' : 'writeScope';
    const foldersKey = isRead ? 'readFolders' : 'writeFolders';
    const title = isRead ? '可读目录' : '可写目录';
    const all = draft[scopeKey] === 'all';
    const folders = draft[foldersKey];
    const globalRoots = gPolicy[isRead ? 'read_root_folder_ids' : 'write_root_folder_ids'] || [];

    return h('section', { class: 'scope-card' },
      h('div', { class: 'scope-head' },
        h('div', {},
          h('h3', { class: 'scope-title' }, title),
          h('span', { class: 'field-hint' }, isRead ? '限制搜索、列表、读取正文和下载范围' : '限制新建、编辑、移动与上传范围（与读取范围相互独立）')
        ),
        h('div', { class: 'segmented' },
          h('button', {
            type: 'button',
            class: 'segmented-btn' + (all ? ' active' : ''),
            onClick: () => { draft[scopeKey] = 'all'; render(); }
          }, '整个云盘'),
          h('button', {
            type: 'button',
            class: 'segmented-btn' + (!all ? ' active' : ''),
            onClick: () => { draft[scopeKey] = 'selected'; render(); }
          }, '指定文件夹')
        )
      ),
      !all ? h('div', { class: 'toolbar' },
        folders.length > 0
          ? h('div', { class: 'folder-tags' },
              folders.map((f, idx) => h('span', { class: 'folder-tag' },
                svgEl('folder'),
                h('span', {}, f.name || f.id),
                h('code', { class: 'mono field-hint' }, f.id),
                h('button', {
                  type: 'button',
                  'aria-label': '移除 ' + (f.name || f.id),
                  onClick: () => { folders.splice(idx, 1); render(); }
                }, '×')
              ))
            )
          : h('span', { class: 'field-hint' }, '尚未选择文件夹（包含所选文件夹及其全部子目录）'),
        h('button', {
          type: 'button',
          class: 'btn btn-sm',
          onClick: () => openFolderPicker(isRead ? '选择可读目录' : '选择可写目录', folders, (picked) => {
            draft[foldersKey] = picked;
          })
        }, folders.length > 0 ? '修改选择' : '选择文件夹')
      ) : null,
      globalRoots.length > 0
        ? h('span', { class: 'field-hint' }, '同时受服务器全局白名单取交集约束：' + globalRoots.join(', '))
        : null
    );
  });
}

function renderPermissionFields(draft) {
  const caps = app.overview?.capabilities || [];
  return h('div', { class: 'view-stack' },
    h('div', { class: 'field' },
      h('label', { class: 'field-label' }, '功能授权模式'),
      h('div', { class: 'segmented' },
        h('button', {
          type: 'button',
          class: 'segmented-btn' + (draft.mode === 'capabilities' ? ' active' : ''),
          onClick: () => {
            draft.mode = 'capabilities';
            if (draft.capabilities.length === 0) draft.capabilities = ['files.read'];
            render();
          }
        }, '按能力授权（推荐）'),
        h('button', {
          type: 'button',
          class: 'segmented-btn' + (draft.mode === 'full' ? ' active' : ''),
          onClick: () => { draft.mode = 'full'; render(); }
        }, '全权限')
      )
    ),
    draft.mode === 'capabilities' ? h('div', { class: 'field' },
      h('label', { class: 'field-label' }, '可调用的工具能力组'),
      h('div', { class: 'perm-grid' },
        caps.map(cap => {
          const checked = draft.capabilities.includes(cap.id);
          const danger = DANGER_CAPS.has(cap.id);
          return h('label', { class: 'perm-option' + (checked ? ' checked' : '') + (danger ? ' danger' : '') },
            h('input', {
              type: 'checkbox',
              checked,
              onChange: (e) => {
                if (e.target.checked) draft.capabilities = [...new Set([...draft.capabilities, cap.id])];
                else draft.capabilities = draft.capabilities.filter(x => x !== cap.id);
                render();
              }
            }),
            h('div', { class: 'perm-option-body' },
              h('span', { class: 'perm-option-title' }, cap.label + ' (' + cap.id + ')'),
              h('span', { class: 'perm-option-desc' }, cap.description)
            )
          );
        })
      )
    ) : h('div', { class: 'callout warning' }, '全权限将开放新建、编辑、整份覆盖、分享与高级调用（仍受全局不可逆删除/公开分享开关及下方目录白名单限制）。'),
    ...renderScopeEditor(draft)
  );
}

function renderDashboard() {
  const o = app.overview || {};
  const kdocs = o.kdocs || {};
  const clients = allClients();
  const enabledClients = clients.filter(c => c.enabled);
  const mcpUrl = o.mcp_url || (location.origin + '/mcp');
  const since = Date.now() / 1000 - 86400;
  const recentCalls = app.audit.filter(e => !String(e.tool || '').startsWith('admin.') && (e.ts || 0) >= since);
  const failedCalls = recentCalls.filter(e => !e.ok).length;
  const g = o.global_policy || {};
  const job = o.wps_login;

  return h('div', { class: 'view-stack overview-grid' },
    o.env_token_set ? h('div', { class: 'callout warning' }, '.env 中配置了 WPS_MCP_KDOCS_TOKEN，优先级高于网页续期授权；如需完全使用网页续期授权，请移除该环境变量并重启容器。') : null,
    renderLoginJobBanner(),

    h('section', { class: 'card status-strip' },
      h('div', { class: 'status-strip-left' },
        h('div', { class: 'status-badges' },
          h('span', { class: 'badge badge-success' }, h('span', { class: 'status-dot on' }), 'MCP 网关运行中'),
          h('span', { class: 'badge ' + (kdocs.ok ? 'badge-success' : (kdocs.ok === false ? 'badge-danger' : 'badge-warning')) },
            h('span', { class: 'status-dot ' + (kdocs.ok ? 'on' : (kdocs.ok === false ? 'off' : 'warn')) }),
            kdocs.ok ? 'WPS 云文档已授权' : (kdocs.ok === false ? 'WPS 授权需续期' : 'WPS 状态待检测')
          ),
          o.oauth_enabled !== false ? h('span', { class: 'badge badge-accent' }, 'OAuth 2.1 (DCR + PKCE S256) 免密直连已启用') : null
        ),
        h('div', { class: 'endpoint-inline' },
          h('span', { class: 'endpoint-label' }, '服务地址'),
          h('code', { class: 'mono endpoint-value' }, mcpUrl),
          h('button', { type: 'button', class: 'btn btn-ghost btn-sm', onClick: () => copyText(mcpUrl, ' MCP 地址') },
            svgEl('copy'), h('span', {}, '复制地址')
          )
        )
      ),
      h('div', { class: 'status-strip-actions' },
        h('button', { type: 'button', class: 'btn btn-sm', disabled: app.checking, onClick: runWpsCheck },
          svgEl('flask'), h('span', {}, app.checking ? '检测中...' : '立即检测')
        ),
        h('button', { type: 'button', class: 'btn btn-sm', disabled: app.reauthing || Boolean(job && !job.done), onClick: startWpsReauth },
          svgEl('cloud'), h('span', {}, '重新授权 WPS')
        ),
        h('button', { type: 'button', class: 'btn btn-primary btn-sm', onClick: () => { navigate('clients'); openCreateTokenModal(); } },
          svgEl('plus'), h('span', {}, '新建客户端令牌')
        )
      )
    ),

    h('section', { class: 'kpi-grid' },
      h('div', { class: 'kpi-card clickable', onClick: () => navigate('clients') },
        h('div', { class: 'kpi-head' }, h('span', {}, '有效客户端授权'), svgEl('key')),
        h('div', { class: 'kpi-value' }, enabledClients.length + ' / ' + clients.length),
        h('div', { class: 'kpi-meta' }, 'OAuth ' + clients.filter(c => c.kind === 'oauth').length + ' · Bearer 令牌 ' + clients.filter(c => c.kind === 'token').length)
      ),
      h('div', { class: 'kpi-card clickable', onClick: () => navigate('wps') },
        h('div', { class: 'kpi-head' }, h('span', {}, 'WPS 云盘连接'), svgEl('cloud')),
        h('div', { class: 'kpi-value' }, kdocs.ok ? '已连接' : (kdocs.ok === false ? '需续期' : '待检测')),
        h('div', { class: 'kpi-meta' }, '凭据来源：' + (o.token_source || 'cli-store'))
      ),
      h('div', { class: 'kpi-card clickable', onClick: () => navigate('logs') },
        h('div', { class: 'kpi-head' }, h('span', {}, '近 24 小时调用'), svgEl('activity')),
        h('div', { class: 'kpi-value' }, String(recentCalls.length)),
        h('div', { class: 'kpi-meta' }, failedCalls > 0 ? ('含 ' + failedCalls + ' 次拒绝或失败') : '全部调用均正常完成')
      ),
      h('div', { class: 'kpi-card clickable', onClick: () => navigate('logs') },
        h('div', { class: 'kpi-head' }, h('span', {}, '审计记录总数'), svgEl('shield')),
        h('div', { class: 'kpi-value' }, String(app.audit.length)),
        h('div', { class: 'kpi-meta' }, '不记录文档正文与任何密钥')
      )
    ),

    h('section', { class: 'grid-2' },
      h('div', { class: 'card' },
        h('div', { class: 'card-header' },
          h('div', {},
            h('h2', { class: 'card-title' }, svgEl('key'), h('span', {}, '已授权客户端概览')),
            h('p', { class: 'card-subtitle' }, '按客户端独立控制 7 类文档能力与可读/可写文件夹范围')
          ),
          h('button', { type: 'button', class: 'btn btn-ghost btn-sm', onClick: () => navigate('clients') }, h('span', {}, '管理全部'), svgEl('arrow'))
        ),
        clients.length === 0
          ? h('div', { class: 'empty-state' },
              h('div', { class: 'empty-state-icon' }, svgEl('key')),
              h('div', { class: 'empty-state-title' }, '暂无客户端凭据'),
              h('div', { class: 'empty-state-desc' }, '在 ChatGPT / Claude / Gemini 填写 /mcp 地址直接免密登录，或新建客户端令牌。')
            )
          : h('div', { class: 'list-rows' },
              clients.slice(0, 6).map(c => h('div', { class: 'list-row' },
                h('div', { class: 'list-row-main' },
                  h('div', { class: 'list-row-title truncate' }, c.label),
                  h('div', { class: 'list-row-meta' },
                    h('span', {}, c.kind === 'oauth' ? ('OAuth · ' + c.providerLabel) : 'Bearer 令牌'),
                    h('span', {}, '·'),
                    h('span', {}, c.access.mode === 'full' ? '全权限' : ((c.access.capabilities || []).length + ' 项能力')),
                    h('span', {}, '·'),
                    h('span', {}, c.access.write_scope === 'selected' ? ('可写 ' + (c.access.write_folders?.length || 0) + ' 个目录') : '全盘可写')
                  )
                ),
                h('div', { class: 'list-row-right' },
                  h('span', { class: 'badge ' + (c.enabled ? 'badge-success' : 'badge-warning') }, c.enabled ? '已启用' : '已停用')
                )
              ))
            )
      ),
      h('div', { class: 'card' },
        h('div', { class: 'card-header' },
          h('div', {},
            h('h2', { class: 'card-title' }, svgEl('logs'), h('span', {}, '最近调用与管理审计')),
            h('p', { class: 'card-subtitle' }, '实时记录工具调用、目录越权拦截与控制台变更')
          ),
          h('button', { type: 'button', class: 'btn btn-ghost btn-sm', onClick: () => navigate('logs') }, h('span', {}, '查看全部'), svgEl('arrow'))
        ),
        app.audit.length === 0
          ? h('div', { class: 'empty-state' },
              h('div', { class: 'empty-state-icon' }, svgEl('logs')),
              h('div', { class: 'empty-state-title' }, '暂无审计日志'),
              h('div', { class: 'empty-state-desc' }, '连接 MCP 客户端并发起查询后会自动记录工具调用摘要。')
            )
          : h('div', { class: 'list-rows' },
              app.audit.slice(0, 6).map(e => h('div', { class: 'list-row' },
                h('div', { class: 'list-row-main' },
                  h('div', { class: 'list-row-title mono truncate' }, AUDIT_LABELS[e.tool] || e.tool),
                  h('div', { class: 'list-row-meta truncate' }, '调用方：' + (e.caller || 'admin') + (e.error ? (' · ' + e.error) : ''))
                ),
                h('div', { class: 'list-row-right' },
                  h('span', { class: 'badge ' + (e.ok ? 'badge-success' : 'badge-danger') }, e.ok ? '成功' : '拦截'),
                  h('span', { class: 'row-time num' }, fmtSec(e.ts))
                )
              ))
            )
      )
    ),

    h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('h2', { class: 'card-title' }, '全局安全边界与运行参数'),
        h('span', { class: 'badge badge-info mono' }, 'v' + (o.version || '0.1.0') + ' · Scope: ' + (o.oauth?.scope || 'wps'))
      ),
      h('div', { class: 'policy-grid' },
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, '全局读取根目录'),
          h('span', { class: 'policy-val mono' }, (g.read_root_folder_ids || []).length ? g.read_root_folder_ids.join(', ') : '不限制（按凭据控制）')
        ),
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, '全局写入根目录'),
          h('span', { class: 'policy-val mono' }, (g.write_root_folder_ids || []).length ? g.write_root_folder_ids.join(', ') : '不限制（按凭据控制）')
        ),
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, '不可逆删除 / 整份覆盖'),
          h('span', { class: 'policy-val' }, g.allow_destructive ? '已允许' : '默认强制拦截')
        ),
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, '公开分享 (anyone)'),
          h('span', { class: 'policy-val' }, g.allow_public_share ? '已允许' : '默认强制禁止')
        )
      )
    )
  );
}

function renderWpsConnection() {
  const o = app.overview || {};
  const kdocs = o.kdocs || {};
  const g = o.global_policy || {};
  const job = o.wps_login;

  return h('div', { class: 'view-stack' },
    renderLoginJobBanner(),
    h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, svgEl('cloud'), h('span', {}, '金山文档 / WPS 个人云盘授权状态')),
          h('p', { class: 'card-subtitle' }, '底层通过官方 kdocs-cli 加密保存登录态，无需手动复制粘贴 Token 即可随时网页续期')
        ),
        h('div', { class: 'toolbar-group' },
          h('button', { type: 'button', class: 'btn', disabled: app.checking, onClick: runWpsCheck },
            svgEl('flask'), h('span', {}, app.checking ? '检测中...' : '立即检测')
          ),
          h('button', { type: 'button', class: 'btn btn-primary', disabled: app.reauthing || Boolean(job && !job.done), onClick: startWpsReauth },
            svgEl('cloud'), h('span', {}, '重新授权 WPS')
          )
        )
      ),
      h('div', { class: 'policy-grid' },
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, '当前连通状态'),
          h('span', { class: 'policy-val' }, kdocs.ok ? '已授权且可正常读写' : (kdocs.error || '未授权或已过期'))
        ),
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, 'Token 存储来源'),
          h('span', { class: 'policy-val mono' }, o.token_source || 'cli-store')
        ),
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, '最近检测时间'),
          h('span', { class: 'policy-val num' }, fmtSec(kdocs.checked_at))
        ),
        h('div', { class: 'policy-item' },
          h('span', { class: 'policy-label' }, '深度健康检查端点'),
          h('span', { class: 'policy-val mono' }, '/healthz?deep=1')
        )
      )
    ),

    h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, svgEl('shield'), h('span', {}, '服务器全局安全开关（.env 级硬边界）')),
          h('p', { class: 'card-subtitle' }, '对所有 OAuth 客户端与 Bearer 令牌强制生效，包含授予「全权限」的客户端')
        )
      ),
      h('div', { class: 'table-wrap' },
        h('table', { class: 'data-table' },
          h('thead', {}, h('tr', {}, h('th', {}, '策略项'), h('th', {}, '当前状态'), h('th', {}, '安全作用'))),
          h('tbody', {},
            h('tr', {},
              h('td', {}, h('strong', {}, '全局可读根目录')),
              h('td', { class: 'mono' }, (g.read_root_folder_ids || []).length ? g.read_root_folder_ids.join(', ') : '不限制'),
              h('td', {}, '与单个凭据的「可读目录」取交集')
            ),
            h('tr', {},
              h('td', {}, h('strong', {}, '全局可写根目录')),
              h('td', { class: 'mono' }, (g.write_root_folder_ids || []).length ? g.write_root_folder_ids.join(', ') : '不限制'),
              h('td', {}, '与单个凭据的「可写目录」取交集，新建与修改仅允许落在该白名单内')
            ),
            h('tr', {},
              h('td', {}, h('strong', {}, '删除 / 整份覆盖类操作')),
              h('td', {}, h('span', { class: 'badge ' + (g.allow_destructive ? 'badge-warning' : 'badge-success') }, g.allow_destructive ? '已开启' : '已拦截')),
              h('td', {}, '默认拦截 block_delete、delete_range_data、replace_file_content 等不可逆覆盖')
            ),
            h('tr', {},
              h('td', {}, h('strong', {}, '公开分享链接 (anyone)')),
              h('td', {}, h('span', { class: 'badge ' + (g.allow_public_share ? 'badge-warning' : 'badge-success') }, g.allow_public_share ? '已允许' : '已禁止')),
              h('td', {}, '防止 AI 客户端将私有云文档生成互联网任何人可访问的分享链接')
            ),
            h('tr', {},
              h('td', {}, h('strong', {}, '通用原子接口 kdocs_call')),
              h('td', {}, h('span', { class: 'badge ' + (g.generic_call ? 'badge-info' : '') }, g.generic_call ? '已启用' : '已关闭')),
              h('td', {}, '允许具备 advanced.call 权限的客户端调用 600+ 官方原子排版与多维表能力')
            )
          )
        )
      )
    )
  );
}

function renderClients() {
  const clients = allClients();
  const list = clients.filter(c => app.clientFilter === 'all' || c.kind === app.clientFilter);
  const counts = {
    all: clients.length,
    oauth: clients.filter(c => c.kind === 'oauth').length,
    token: clients.filter(c => c.kind === 'token').length
  };
  const envKeys = app.creds?.env_keys || [];

  return h('div', { class: 'view-stack' },
    h('div', { class: 'toolbar' },
      h('div', { class: 'toolbar-group' },
        h('div', { class: 'segmented', role: 'tablist', 'aria-label': '客户端类型筛选' },
          [['all', '全部', counts.all], ['oauth', 'OAuth 授权', counts.oauth], ['token', 'Bearer 令牌', counts.token]].map(([id, label, cnt]) =>
            h('button', {
              type: 'button',
              class: 'segmented-btn' + (app.clientFilter === id ? ' active' : ''),
              onClick: () => { app.clientFilter = id; render(); }
            }, h('span', {}, label), h('span', { class: 'segmented-count' }, String(cnt)))
          )
        )
      ),
      h('div', { class: 'toolbar-group' },
        h('button', { type: 'button', class: 'btn', onClick: () => navigate('settings') },
          svgEl('shield'), h('span', {}, '默认 OAuth 权限')
        ),
        app.overview?.oauth_enabled !== false ? h('button', { type: 'button', class: 'btn', onClick: openCreateOAuthModal },
          svgEl('plus'), h('span', {}, '预建 OAuth 凭据')
        ) : null,
        h('button', { type: 'button', class: 'btn btn-primary', onClick: openCreateTokenModal },
          svgEl('plus'), h('span', {}, '新建客户端令牌')
        )
      )
    ),

    h('div', { class: 'card' },
      list.length === 0
        ? h('div', { class: 'empty-state' },
            h('div', { class: 'empty-state-icon' }, svgEl('key')),
            h('div', { class: 'empty-state-title' }, '暂无匹配的客户端授权'),
            h('div', { class: 'empty-state-desc' }, '支持在 ChatGPT / Claude / Gemini 中直接通过 OAuth 2.1 免填密钥登录，或点击右上角新建客户端令牌。')
          )
        : h('div', { class: 'client-list' },
            list.map(c => {
              const acc = c.access || {};
              const isPublicOAuth = c.kind === 'oauth' && !c.managed;
              return h('div', { class: 'client-row' + (c.enabled ? '' : ' disabled') },
                h('div', { class: 'client-main' },
                  h('div', { class: 'client-title-line' },
                    h('span', { class: 'client-name' }, c.label),
                    h('span', { class: 'badge ' + (c.kind === 'oauth' ? 'badge-info' : 'badge-accent') },
                      c.kind === 'oauth' ? ('OAuth · ' + c.providerLabel) : 'Bearer 令牌'
                    ),
                    isPublicOAuth ? h('span', { class: 'badge' }, 'DCR 免密直连') : null,
                    c.kind === 'oauth' && c.managed ? h('span', { class: 'badge' }, '预建机密凭据') : null,
                    h('span', { class: 'badge ' + (c.enabled ? 'badge-success' : 'badge-warning') }, c.enabled ? '已启用' : '已停用'),
                    h('span', { class: 'badge ' + (acc.mode === 'full' ? 'badge-warning' : 'badge-accent') }, acc.mode === 'full' ? '全权限' : '按能力授权'),
                    h('span', { class: 'badge' }, acc.read_scope === 'selected' ? ('可读 ' + (acc.read_folders?.length || 0) + ' 个文件夹') : '全盘可读'),
                    h('span', { class: 'badge' }, acc.write_scope === 'selected' ? ('可写 ' + (acc.write_folders?.length || 0) + ' 个文件夹') : '全盘可写')
                  ),
                  h('div', { class: 'client-perms' },
                    acc.mode === 'full'
                      ? h('span', { class: 'badge badge-warning' }, '已授权全部精选工具与高级调用')
                      : (acc.capabilities || []).map(capId => {
                          const meta = (app.overview?.capabilities || []).find(x => x.id === capId);
                          return h('span', { class: 'badge ' + (DANGER_CAPS.has(capId) ? 'badge-danger' : '') },
                            h('span', { class: 'mono' }, capId),
                            meta ? h('span', {}, meta.label) : null
                          );
                        }),
                    acc.read_scope === 'selected' ? (acc.read_folders || []).slice(0, 3).map(f => h('span', { class: 'badge badge-info' }, '读: ' + (f.name || f.id))) : null,
                    acc.write_scope === 'selected' ? (acc.write_folders || []).slice(0, 3).map(f => h('span', { class: 'badge badge-accent' }, '写: ' + (f.name || f.id))) : null
                  ),
                  h('div', { class: 'client-meta' },
                    h('span', { class: 'mono' }, 'ID: ' + c.id),
                    c.lastUsedAt ? h('span', {}, '· 最近调用 ' + fmtSec(c.lastUsedAt)) : null,
                    c.redirectUris?.length ? h('span', { class: 'truncate' }, '· 回调 ' + c.redirectUris[0]) : null
                  )
                ),
                h('div', { class: 'client-actions' },
                  h('button', { type: 'button', class: 'btn btn-sm', onClick: () => openEditModal(c) }, svgEl('edit'), h('span', {}, '编辑权限')),
                  h('button', {
                    type: 'button',
                    class: 'btn btn-sm',
                    onClick: async () => {
                      try {
                        if (c.kind === 'token') await mutate('/keys/' + encodeURIComponent(c.id), 'PATCH', { enabled: !c.enabled });
                        else await mutate('/oauth', 'PATCH', { client_id: c.id, enabled: !c.enabled });
                        toast(c.enabled ? '已停用凭据' : '已启用凭据', 'success');
                        await loadAll(true);
                      } catch (err) { toast(err.message, 'error'); }
                    }
                  }, h('span', {}, c.enabled ? '停用' : '启用')),
                  (c.kind === 'token' || c.managed) ? h('button', {
                    type: 'button',
                    class: 'btn btn-sm',
                    onClick: async () => {
                      if (!confirm('旧密钥将立即失效，确认轮换「' + c.label + '」的密钥？')) return;
                      try {
                        if (c.kind === 'token') {
                          const res = await mutate('/keys/' + encodeURIComponent(c.id) + '/rotate', 'POST', {});
                          app.modal = { type: 'secret', kind: 'token', label: c.label, clientId: c.id, secret: res.token };
                        } else {
                          const res = await mutate('/oauth/rotate', 'POST', { client_id: c.id });
                          app.modal = { type: 'secret', kind: 'oauth', label: c.label, clientId: c.id, secret: res.client_secret };
                        }
                        toast('已生成新密钥', 'success');
                        await loadAll(true);
                      } catch (err) { toast(err.message, 'error'); }
                    }
                  }, svgEl('refresh'), h('span', {}, c.kind === 'token' ? '重置令牌' : '轮换密钥')) : null,
                  h('button', {
                    type: 'button',
                    class: 'btn btn-danger-ghost btn-sm',
                    onClick: () => { app.modal = { type: 'revoke', client: c, submitting: false }; render(); }
                  }, svgEl('trash'), h('span', {}, '吊销'))
                )
              );
            })
          )
    ),

    envKeys.length > 0 ? h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, '环境变量静态密钥 (.env WPS_MCP_STATIC_KEYS)'),
          h('p', { class: 'card-subtitle' }, '在服务器 .env 中只读配置，默认拥有全权限')
        )
      ),
      h('div', { class: 'list-rows' },
        envKeys.map(k => h('div', { class: 'list-row' },
          h('div', { class: 'list-row-main' },
            h('div', { class: 'list-row-title mono' }, k.name),
            h('div', { class: 'list-row-meta' }, '修改或停用请编辑服务器 .env 后重启容器')
          ),
          h('span', { class: 'badge badge-warning' }, '静态全权限')
        ))
      )
    ) : null
  );
}

function buildBearerSnippet(format, token) {
  const secret = token || EXAMPLE_KEY;
  const url = app.overview?.mcp_url || (location.origin + '/mcp');
  if (format === 'codex') {
    return [
      '# ~/.codex/config.toml',
      '[mcp_servers.wps]',
      'url = "' + url + '"',
      'bearer_token_env_var = "WPS_MCP_TOKEN"',
      'tool_timeout_sec = 180',
      '',
      '# 运行前设置环境变量: export WPS_MCP_TOKEN=' + secret
    ].join('\n');
  }
  const server = { type: 'http', url, headers: { Authorization: 'Bearer ' + secret } };
  if (format === 'http') return JSON.stringify(server, null, 2);
  return JSON.stringify({ mcpServers: { wps: server } }, null, 2);
}

function renderGuide() {
  const o = app.overview || {};
  const mcpUrl = o.mcp_url || (location.origin + '/mcp');
  const oauthJson = JSON.stringify({ mcpServers: { wps: { url: mcpUrl } } }, null, 2);
  const caps = o.capabilities || [];

  return h('div', { class: 'view-stack' },
    h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, svgEl('flask'), h('span', {}, 'MCP 服务端点与连通性检测')),
          h('p', { class: 'card-subtitle' }, '支持 OAuth 2.1 (DCR / CIMD + PKCE S256) 免密直连与按客户端独立签发的 Bearer 令牌')
        ),
        h('button', { type: 'button', class: 'btn btn-primary', disabled: app.checking, onClick: runWpsCheck },
          svgEl('flask'), h('span', {}, app.checking ? '检测中...' : '立即检测 WPS 连通性')
        )
      ),
      h('div', { class: 'card-body view-stack' },
        h('div', { class: 'endpoint-box' },
          h('span', { class: 'endpoint-tag' }, 'Streamable HTTP'),
          h('code', { class: 'mono endpoint-url' }, mcpUrl),
          h('button', { type: 'button', class: 'btn btn-sm', onClick: () => copyText(mcpUrl, ' MCP 地址') }, svgEl('copy'), h('span', {}, '复制地址'))
        ),
        o.sse_url ? h('div', { class: 'endpoint-box' },
          h('span', { class: 'endpoint-tag' }, 'Legacy SSE'),
          h('code', { class: 'mono endpoint-url' }, o.sse_url),
          h('button', { type: 'button', class: 'btn btn-sm', onClick: () => copyText(o.sse_url, ' SSE 地址') }, svgEl('copy'), h('span', {}, '复制 SSE'))
        ) : null
      )
    ),

    h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, '客户端接入配置'),
          h('p', { class: 'card-subtitle' }, 'ChatGPT 网页版、Claude、Gemini、Codex CLI 推荐使用 OAuth 2.1 免填密钥直接登录')
        ),
        h('div', { class: 'segmented' },
          h('button', { type: 'button', class: 'segmented-btn' + (app.guideTab === 'oauth' ? ' active' : ''), onClick: () => { app.guideTab = 'oauth'; render(); } }, 'OAuth 2.1（免密钥推荐）'),
          h('button', { type: 'button', class: 'segmented-btn' + (app.guideTab === 'bearer' ? ' active' : ''), onClick: () => { app.guideTab = 'bearer'; render(); } }, 'Bearer Token')
        )
      ),
      app.guideTab === 'oauth'
        ? h('div', { class: 'card-body view-stack' },
            h('ol', { class: 'steps-list' },
              h('li', {}, '在 ChatGPT 网页版、Claude、Gemini 网页版或 Codex CLI 中，直接填写远程 MCP 地址 ', h('code', { class: 'mono' }, mcpUrl), '，认证方式选择 OAuth（Client ID 与 Client Secret 留空即可）。'),
              h('li', {}, '浏览器会自动发现授权端点并弹出本网关登录页，输入管理员网关密码确认授权。'),
              h('li', {}, '首次连接后，凭据会自动出现在 ', h('button', { type: 'button', class: 'inline-link', onClick: () => navigate('clients') }, '「客户端授权」'), ' 列表中，可随时调整功能能力与可读/可写文件夹白名单。')
            ),
            h('div', { class: 'code-block' },
              h('div', { class: 'code-block-header' },
                h('span', {}, 'OAuth 2.1 自动发现配置 (Scope: ' + (o.oauth?.scope || 'wps') + ')'),
                h('button', { type: 'button', class: 'btn btn-ghost btn-sm', onClick: () => copyText(oauthJson, ' OAuth 配置') }, svgEl('copy'), h('span', {}, '复制'))
              ),
              h('pre', {}, oauthJson)
            )
          )
        : h('div', { class: 'card-body view-stack' },
            h('div', { class: 'toolbar' },
              h('span', { class: 'field-hint' }, '适用于小米手机、LobeHub、Cursor 或脚本；在「客户端授权」点击「新建客户端令牌」生成 wpsk_ 令牌'),
              h('div', { class: 'segmented' },
                [['mcpServers', 'mcpServers'], ['http', 'HTTP 配置'], ['codex', 'Codex CLI']].map(([k, lbl]) =>
                  h('button', { type: 'button', class: 'segmented-btn' + (app.configFormat === k ? ' active' : ''), onClick: () => { app.configFormat = k; render(); } }, lbl)
                )
              )
            ),
            h('div', { class: 'code-block' },
              h('div', { class: 'code-block-header' },
                h('span', {}, app.configFormat),
                h('button', { type: 'button', class: 'btn btn-ghost btn-sm', onClick: () => copyText(buildBearerSnippet(app.configFormat), '配置') }, svgEl('copy'), h('span', {}, '复制'))
              ),
              h('pre', {}, buildBearerSnippet(app.configFormat))
            )
          )
    ),

    h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, 'WPS 云文档能力分组矩阵'),
          h('p', { class: 'card-subtitle' }, '未授权能力对应的工具会自动从 tools/list 隐藏，并在每次调用时校验可读/可写目录白名单')
        )
      ),
      h('div', { class: 'table-wrap' },
        h('table', { class: 'data-table' },
          h('thead', {}, h('tr', {}, h('th', {}, '能力 ID'), h('th', {}, '名称'), h('th', {}, '说明与包含工具'))),
          h('tbody', {}, caps.map(c => h('tr', {},
            h('td', {}, h('span', { class: 'badge mono ' + (DANGER_CAPS.has(c.id) ? 'badge-danger' : 'badge-accent') }, c.id)),
            h('td', {}, h('strong', {}, c.label)),
            h('td', {}, c.description + '（' + (c.tools || []).join(', ') + '）')
          )))
        )
      )
    )
  );
}

function renderLogs() {
  const q = app.auditQuery.trim().toLowerCase();
  const filtered = app.audit.filter(e => {
    const tool = String(e.tool || '');
    if (app.auditFilter === 'mcp' && tool.startsWith('admin.')) return false;
    if (app.auditFilter === 'admin' && !tool.startsWith('admin.')) return false;
    if (app.auditFilter === 'failed' && e.ok) return false;
    if (!q) return true;
    const hay = [tool, AUDIT_LABELS[tool] || '', e.caller || '', e.error || '', JSON.stringify(e.params || {})].join(' ').toLowerCase();
    return hay.includes(q);
  });

  return h('div', { class: 'view-stack' },
    h('div', { class: 'toolbar' },
      h('div', { class: 'toolbar-group' },
        h('div', { class: 'segmented' },
          [['all', '全部'], ['mcp', 'MCP 调用'], ['admin', '管理操作'], ['failed', '仅失败']].map(([id, lbl]) =>
            h('button', {
              type: 'button',
              class: 'segmented-btn' + (app.auditFilter === id ? ' active' : ''),
              onClick: () => { app.auditFilter = id; render(); }
            }, lbl)
          )
        ),
        h('div', { class: 'search-box' },
          svgEl('search'),
          h('input', {
            type: 'search',
            class: 'input',
            placeholder: '搜索工具名、调用方或文件 ID...',
            value: app.auditQuery,
            onInput: (e) => { app.auditQuery = e.target.value; render(); }
          })
        )
      ),
      h('span', { class: 'badge num' }, '显示 ' + filtered.length + ' / ' + app.audit.length + ' 条')
    ),

    h('div', { class: 'card' },
      filtered.length === 0
        ? h('div', { class: 'empty-state' },
            h('div', { class: 'empty-state-icon' }, svgEl('logs')),
            h('div', { class: 'empty-state-title' }, '暂无匹配的日志记录'),
            h('div', { class: 'empty-state-desc' }, '日志仅记录调用元数据，不保存文档正文内容或访问令牌。')
          )
        : h('div', { class: 'table-wrap' },
            h('table', { class: 'data-table' },
              h('thead', {}, h('tr', {}, h('th', {}, '时间'), h('th', {}, '工具 / 操作'), h('th', {}, '调用方'), h('th', {}, '参数摘要 / 错误'), h('th', {}, '状态'))),
              h('tbody', {}, filtered.map(e => {
                const summary = Object.entries(e.params || {}).map(([k, v]) => k + '=' + (typeof v === 'string' ? v : JSON.stringify(v))).join(' ');
                return h('tr', {},
                  h('td', { class: 'num' }, fmtSec(e.ts)),
                  h('td', {}, h('code', { class: 'mono' }, AUDIT_LABELS[e.tool] || e.tool)),
                  h('td', { class: 'mono' }, e.caller || 'admin'),
                  h('td', { class: 'mono' }, [summary, e.error || ''].filter(Boolean).join(' · ') || '—'),
                  h('td', {}, h('span', { class: 'badge ' + (e.ok ? 'badge-success' : 'badge-danger') }, e.ok ? '成功' : '拦截'))
                );
              }))
            )
          )
    )
  );
}

function renderSettings() {
  const pwInfo = app.overview?.password || { source: 'env', min_length: 10 };
  if (!app.defaultsDraft && app.creds?.defaults) {
    app.defaultsDraft = {
      enabled: app.creds.defaults.oauth_enabled !== false,
      ...cloneAccessDraft(app.creds.defaults.oauth_access)
    };
  }
  const d = app.defaultsDraft;

  return h('div', { class: 'view-stack' },
    d ? h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, svgEl('shield'), h('span', {}, '新 OAuth 客户端默认权限')),
          h('p', { class: 'card-subtitle' }, '适用于通过 OAuth 2.1 自动注册（DCR / CIMD）首次接入的客户端，不影响已有凭据')
        ),
        h('button', {
          type: 'button',
          class: 'btn btn-primary',
          disabled: app.savingDefaults,
          onClick: async () => {
            const err = validateAccessDraft(d);
            if (err) { toast(err, 'error'); return; }
            app.savingDefaults = true;
            render();
            try {
              await mutate('/defaults', 'PUT', {
                oauth_enabled: d.enabled,
                oauth_access: buildAccessPayload(d)
              });
              toast('默认 OAuth 权限已保存', 'success');
              app.defaultsDraft = null;
              await loadAll(true);
            } catch (e) {
              toast(e.message, 'error');
            } finally {
              app.savingDefaults = false;
              render();
            }
          }
        }, app.savingDefaults ? '保存中...' : '保存默认权限')
      ),
      h('div', { class: 'card-body view-stack' },
        h('div', { class: 'appearance-row-switch' },
          h('span', {}, '新客户端完成网关密码登录后立即可用（关闭则默认停用，需管理员手动启用）'),
          h('button', {
            type: 'button',
            role: 'switch',
            class: 'switch',
            'aria-checked': String(d.enabled),
            onClick: () => { d.enabled = !d.enabled; render(); }
          })
        ),
        renderPermissionFields(d)
      )
    ) : null,

    h('section', { class: 'card' },
      h('div', { class: 'card-header' },
        h('div', {},
          h('h2', { class: 'card-title' }, svgEl('settings'), h('span', {}, '修改网关管理员密码')),
          h('p', { class: 'card-subtitle' },
            pwInfo.source === 'console'
              ? ('当前使用控制台修改后的密码（更新于 ' + fmtSec(pwInfo.changed_at) + '）；修改后其他管理会话立即退出，已授权客户端不受影响')
              : '当前使用服务器 .env 中的密码；修改后将保存 Argon2 哈希至 data/admin_password_hash'
          )
        ),
        h('span', { class: 'badge badge-info' }, '当前会话到期 ' + fmtSec(app.sessionExpiresAt))
      ),
      h('form', {
        class: 'card-body view-stack',
        onSubmit: async (e) => {
          e.preventDefault();
          const f = app.pwForm;
          f.error = '';
          if (f.next.length < (pwInfo.min_length || 10)) {
            f.error = '新密码长度至少 ' + (pwInfo.min_length || 10) + ' 个字符';
            render();
            return;
          }
          if (f.next !== f.confirm) {
            f.error = '两次输入的新密码不一致';
            render();
            return;
          }
          f.saving = true;
          render();
          try {
            const res = await mutate('/password', 'POST', { current: f.current, new: f.next });
            app.csrf = res.csrf || app.csrf;
            app.pwForm = { current: '', next: '', confirm: '', saving: false, error: '' };
            toast('网关密码已更新，其他浏览器会话已退出', 'success');
            await loadAll(true);
          } catch (err) {
            f.saving = false;
            f.error = err.message;
            render();
          }
        }
      },
        app.pwForm.error ? h('div', { class: 'callout error', role: 'alert' }, app.pwForm.error) : null,
        h('div', { class: 'grid-2' },
          h('div', { class: 'field' },
            h('label', { class: 'field-label' }, '当前密码'),
            h('input', {
              type: 'password',
              class: 'input',
              required: true,
              autocomplete: 'current-password',
              value: app.pwForm.current,
              onInput: (e) => { app.pwForm.current = e.target.value; }
            })
          ),
          h('div', { class: 'field' },
            h('label', { class: 'field-label' }, '新密码（至少 ' + (pwInfo.min_length || 10) + ' 位）'),
            h('input', {
              type: 'password',
              class: 'input',
              required: true,
              autocomplete: 'new-password',
              value: app.pwForm.next,
              onInput: (e) => { app.pwForm.next = e.target.value; }
            })
          )
        ),
        h('div', { class: 'field' },
          h('label', { class: 'field-label' }, '确认新密码'),
          h('input', {
            type: 'password',
            class: 'input',
            required: true,
            autocomplete: 'new-password',
            value: app.pwForm.confirm,
            onInput: (e) => { app.pwForm.confirm = e.target.value; }
          })
        ),
        h('div', {},
          h('button', { type: 'submit', class: 'btn btn-primary', disabled: app.pwForm.saving }, app.pwForm.saving ? '修改中...' : '修改密码')
        )
      )
    )
  );
}

function renderModal() {
  const m = app.modal;
  if (!m) return null;

  if (m.type === 'secret') {
    const isToken = m.kind === 'token';
    return h('div', { class: 'modal-backdrop', onClick: (e) => { if (e.target === e.currentTarget) { app.modal = null; render(); } } },
      h('div', { class: 'modal-panel modal-sm', role: 'dialog', 'aria-modal': 'true' },
        h('div', { class: 'modal-header' },
          h('div', {},
            h('h3', { class: 'modal-title' }, isToken ? '请保存客户端令牌' : '请保存 OAuth Client Secret'),
            h('p', { class: 'modal-subtitle' }, '「' + m.label + '」的密钥仅显示一次，服务端只保存 SHA-256 哈希')
          )
        ),
        h('div', { class: 'modal-body' },
          !isToken ? h('div', { class: 'field' },
            h('label', { class: 'field-label' }, 'Client ID'),
            h('div', { class: 'endpoint-box' },
              h('code', { class: 'mono endpoint-url' }, m.clientId),
              h('button', { type: 'button', class: 'btn btn-sm', onClick: () => copyText(m.clientId, ' Client ID') }, svgEl('copy'), h('span', {}, '复制'))
            )
          ) : null,
          h('div', { class: 'field' },
            h('label', { class: 'field-label' }, isToken ? 'Bearer API Key' : 'Client Secret'),
            h('div', { class: 'endpoint-box' },
              h('code', { class: 'mono endpoint-url' }, m.secret),
              h('button', { type: 'button', class: 'btn btn-primary btn-sm', onClick: () => copyText(m.secret, '密钥') }, svgEl('copy'), h('span', {}, '复制'))
            )
          ),
          isToken ? h('div', { class: 'code-block' },
            h('div', { class: 'code-block-header' },
              h('span', {}, 'mcpServers 配置'),
              h('button', { type: 'button', class: 'btn btn-ghost btn-sm', onClick: () => copyText(buildBearerSnippet('mcpServers', m.secret), '配置') }, svgEl('copy'), h('span', {}, '复制配置'))
            ),
            h('pre', {}, buildBearerSnippet('mcpServers', m.secret))
          ) : null
        ),
        h('div', { class: 'modal-footer' },
          h('div', { class: 'modal-footer-right' },
            h('button', { type: 'button', class: 'btn btn-primary', onClick: () => { app.modal = null; render(); } }, '我已保存')
          )
        )
      )
    );
  }

  if (m.type === 'revoke') {
    return h('div', { class: 'modal-backdrop', onClick: (e) => { if (e.target === e.currentTarget) { app.modal = null; render(); } } },
      h('div', { class: 'modal-panel modal-sm', role: 'dialog', 'aria-modal': 'true' },
        h('div', { class: 'modal-header' },
          h('div', {},
            h('h3', { class: 'modal-title' }, '吊销客户端授权'),
            h('p', { class: 'modal-subtitle' }, '确认永久移除「' + m.client.label + '」（' + m.client.id + '）？已有访问令牌与刷新令牌将立即失效。')
          )
        ),
        h('div', { class: 'modal-footer' },
          h('div', { class: 'modal-footer-right' },
            h('button', { type: 'button', class: 'btn', onClick: () => { app.modal = null; render(); } }, '取消'),
            h('button', {
              type: 'button',
              class: 'btn btn-danger',
              disabled: m.submitting,
              onClick: async () => {
                m.submitting = true;
                render();
                try {
                  if (m.client.kind === 'token') await mutate('/keys/' + encodeURIComponent(m.client.id), 'DELETE', {});
                  else await mutate('/oauth', 'DELETE', { client_id: m.client.id });
                  app.modal = null;
                  toast('已吊销客户端「' + m.client.label + '」', 'success');
                  await loadAll(true);
                } catch (err) {
                  m.submitting = false;
                  toast(err.message, 'error');
                  render();
                }
              }
            }, m.submitting ? '吊销中...' : '确认吊销')
          )
        )
      )
    );
  }

  const isEdit = m.mode === 'edit';
  const isOAuthCreate = m.mode === 'create-oauth';
  const defaultRedirects = app.overview?.oauth?.default_redirects || {};

  return h('div', { class: 'modal-backdrop', onClick: (e) => { if (e.target === e.currentTarget && !m.submitting) { app.modal = null; render(); } } },
    h('div', { class: 'modal-panel', role: 'dialog', 'aria-modal': 'true' },
      h('div', { class: 'modal-header' },
        h('div', {},
          h('h3', { class: 'modal-title' }, isEdit ? '客户端授权设置' : (isOAuthCreate ? '预建 OAuth 机密凭据' : '新建客户端令牌')),
          h('p', { class: 'modal-subtitle' }, isEdit ? (m.client.label + ' · ' + m.client.id) : (isOAuthCreate ? '用于需手动填写 Client ID 与 Client Secret 的连接器' : '为手机、桌面客户端或 CLI 签发独立 Bearer 令牌'))
        ),
        h('button', { type: 'button', class: 'btn btn-ghost btn-icon btn-sm', onClick: () => { app.modal = null; render(); } }, svgEl('close'))
      ),
      h('form', {
        onSubmit: async (e) => {
          e.preventDefault();
          if (!m.label.trim()) { toast('请填写客户端名称', 'error'); return; }
          const err = validateAccessDraft(m);
          if (err) { toast(err, 'error'); return; }

          m.submitting = true;
          render();
          try {
            const access = buildAccessPayload(m);
            if (m.mode === 'create-token') {
              const res = await mutate('/keys', 'POST', { name: m.label.trim(), access });
              app.modal = { type: 'secret', kind: 'token', label: res.key.name, clientId: res.key.id, secret: res.token };
              toast('客户端令牌已创建', 'success');
            } else if (m.mode === 'create-oauth') {
              const res = await mutate('/oauth', 'POST', {
                provider: m.provider,
                name: m.label.trim(),
                redirect_uris: m.redirectUris.trim(),
                access
              });
              app.modal = { type: 'secret', kind: 'oauth', label: res.client.name, clientId: res.client.client_id, secret: res.client_secret };
              toast('OAuth 凭据已创建', 'success');
            } else {
              if (m.client.kind === 'token') {
                await mutate('/keys/' + encodeURIComponent(m.client.id), 'PATCH', {
                  name: m.label.trim(),
                  enabled: m.enabled,
                  access
                });
              } else {
                const body = {
                  client_id: m.client.id,
                  name: m.label.trim(),
                  enabled: m.enabled,
                  access
                };
                if (m.client.managed && m.redirectUris.trim() !== (m.client.redirectUris || []).join(' ')) {
                  body.redirect_uris = m.redirectUris.trim();
                }
                await mutate('/oauth', 'PATCH', body);
              }
              app.modal = null;
              toast('权限已应用，立即生效', 'success');
            }
            await loadAll(true);
          } catch (ex) {
            m.submitting = false;
            toast(ex.message, 'error');
            render();
          }
        }
      },
        h('div', { class: 'modal-body' },
          h('div', { class: 'field' },
            h('label', { class: 'field-label' }, '客户端名称'),
            h('input', {
              type: 'text',
              class: 'input',
              required: true,
              maxlength: '60',
              placeholder: '例如：小米手机、ChatGPT 工作区、Codex',
              value: m.label,
              onInput: (e) => { m.label = e.target.value; }
            })
          ),
          isOAuthCreate ? h('div', { class: 'field' },
            h('label', { class: 'field-label' }, '应用类型'),
            h('select', {
              class: 'select',
              onChange: (e) => {
                m.provider = e.target.value;
                m.redirectUris = (defaultRedirects[m.provider] || []).join(' ');
                render();
              }
            },
              [['gemini', 'Gemini 网页版'], ['chatgpt', 'ChatGPT'], ['claude', 'Claude']].map(([id, lbl]) =>
                h('option', { value: id, selected: m.provider === id }, lbl)
              )
            )
          ) : null,
          (isOAuthCreate || (isEdit && m.client.kind === 'oauth' && m.client.managed)) ? h('div', { class: 'field' },
            h('label', { class: 'field-label' }, '回调 URL（多个地址用空格分隔）'),
            h('input', {
              type: 'text',
              class: 'input mono',
              required: true,
              placeholder: 'https://...',
              value: m.redirectUris,
              onInput: (e) => { m.redirectUris = e.target.value; }
            })
          ) : null,
          renderPermissionFields(m)
        ),
        h('div', { class: 'modal-footer' },
          h('div', { class: 'modal-footer-right' },
            h('button', { type: 'button', class: 'btn', onClick: () => { app.modal = null; render(); } }, '取消'),
            h('button', { type: 'submit', class: 'btn btn-primary', disabled: m.submitting }, m.submitting ? '保存中...' : (isEdit ? '保存授权' : '确认创建'))
          )
        )
      )
    )
  );
}

function renderFolderPickerModal() {
  const fp = app.folderPicker;
  if (!fp) return null;
  const selectedNames = [...fp.selected.values()].map(f => f.name || f.id);
  const allListedChecked = fp.listed.length > 0 && fp.listed.every(f => fp.selected.has(f.id));

  const addManual = () => {
    const id = fp.manualInput.trim();
    if (!id) return;
    if (!fp.selected.has(id)) fp.selected.set(id, { id, name: '' });
    fp.manualInput = '';
    toast('已添加文件夹 ID', 'success');
    render();
  };

  return h('div', { id: 'folder-dialog', class: 'modal-backdrop layer-top', onClick: (e) => { if (e.target === e.currentTarget) { app.folderPicker = null; render(); } } },
    h('div', { class: 'modal-panel modal-md', role: 'dialog', 'aria-modal': 'true' },
      h('div', { class: 'modal-header' },
        h('div', {},
          h('h3', { id: 'folder-title', class: 'modal-title' }, fp.title),
          h('p', { class: 'modal-subtitle' }, '勾选允许访问的云盘文件夹（包含所选目录的全部子目录）')
        ),
        h('button', { type: 'button', class: 'btn btn-ghost btn-icon btn-sm', onClick: () => { app.folderPicker = null; render(); } }, svgEl('close'))
      ),
      h('div', { class: 'modal-body' },
        h('div', { class: 'folder-toolbar' },
          h('p', { id: 'folder-path', class: 'folder-path truncate' }, fp.pathLabel),
          h('div', { class: 'toolbar-group' },
            fp.current !== '0' ? h('button', {
              type: 'button',
              class: 'btn btn-ghost btn-sm',
              onClick: () => loadFolderList(fp.parents[fp.current]?.parent_id || '0')
            }, svgEl('up'), h('span', {}, '上一级')) : null,
            h('button', {
              id: 'folder-select-all',
              type: 'button',
              class: 'btn btn-ghost btn-sm',
              disabled: allListedChecked || fp.listed.length === 0,
              onClick: () => {
                for (const f of fp.listed) fp.selected.set(f.id, f);
                render();
              }
            }, '全选'),
            h('button', {
              id: 'folder-select-none',
              type: 'button',
              class: 'btn btn-ghost btn-sm',
              disabled: fp.selected.size === 0,
              onClick: () => {
                fp.selected.clear();
                render();
              }
            }, '全不选')
          )
        ),
        h('div', { id: 'folder-browser', class: 'folder-browser' },
          fp.loading
            ? h('div', { class: 'folder-row' }, h('span', { class: 'field-hint' }, '正在读取云盘目录...'))
            : fp.error
              ? h('div', { class: 'folder-row' }, h('span', { class: 'field-hint' }, fp.error + '；可在下方直接输入文件夹 ID'))
              : fp.listed.length === 0
                ? h('div', { class: 'folder-row' }, h('span', { class: 'field-hint' }, '当前目录下没有子文件夹'))
                : fp.listed.map(folder => {
                    const checked = fp.selected.has(folder.id);
                    return h('div', { class: 'folder-row row' },
                      h('input', {
                        type: 'checkbox',
                        checked,
                        'aria-label': '选择 ' + (folder.name || folder.id),
                        onChange: (e) => {
                          if (e.target.checked) fp.selected.set(folder.id, folder);
                          else fp.selected.delete(folder.id);
                          render();
                        }
                      }),
                      svgEl('folder'),
                      h('div', { class: 'folder-row-main' },
                        h('button', {
                          type: 'button',
                          class: 'folder-open-btn truncate',
                          title: '打开此子文件夹',
                          onClick: () => loadFolderList(folder.id)
                        }, folder.name || folder.id),
                        h('code', { class: 'mono field-hint' }, folder.id)
                      )
                    );
                  })
        ),
        h('div', { class: 'field' },
          h('label', { class: 'field-label' }, '或直接输入文件夹 ID'),
          h('div', { class: 'folder-manual' },
            h('input', {
              id: 'folder-manual',
              type: 'text',
              class: 'input mono',
              placeholder: '输入 WPS 云盘文件夹 ID',
              value: fp.manualInput,
              onInput: (e) => { fp.manualInput = e.target.value; },
              onKeydown: (e) => { if (e.key === 'Enter') { e.preventDefault(); addManual(); } }
            }),
            h('button', { id: 'folder-manual-add', type: 'button', class: 'btn', onClick: addManual }, '添加')
          )
        )
      ),
      h('div', { class: 'modal-footer' },
        h('span', { id: 'folder-selected', class: 'field-hint truncate' },
          selectedNames.length
            ? ('已选 ' + selectedNames.length + ' 个：' + selectedNames.slice(0, 3).join('、') + (selectedNames.length > 3 ? ' 等' : ''))
            : '尚未选择'
        ),
        h('div', { class: 'modal-footer-right' },
          h('button', { type: 'button', class: 'btn', onClick: () => { app.folderPicker = null; render(); } }, '取消'),
          h('button', {
            id: 'folder-confirm',
            type: 'button',
            class: 'btn btn-primary',
            onClick: () => {
              const out = [...fp.selected.values()];
              const cb = fp.onConfirm;
              app.folderPicker = null;
              if (cb) cb(out);
              render();
            }
          }, selectedNames.length ? ('确定（' + selectedNames.length + '）') : '确定')
        )
      )
    )
  );
}

function renderShell() {
  const currentNav = ALL_TABS.find(t => t.id === app.tab) || ALL_TABS[0];
  const mcpUrl = app.overview?.mcp_url || (location.origin + '/mcp');
  const host = new URL(mcpUrl).host;
  const kdocsOk = app.overview?.kdocs?.ok;
  const clients = allClients();

  let viewNode;
  if (app.tab === 'wps') viewNode = renderWpsConnection();
  else if (app.tab === 'clients') viewNode = renderClients();
  else if (app.tab === 'guide') viewNode = renderGuide();
  else if (app.tab === 'logs') viewNode = renderLogs();
  else if (app.tab === 'settings') viewNode = renderSettings();
  else viewNode = renderDashboard();

  return h('div', { class: 'app-shell' },
    h('div', { class: 'sidebar-backdrop' + (app.sidebarOpen ? ' open' : ''), onClick: () => { app.sidebarOpen = false; render(); } }),
    h('aside', { class: 'sidebar' + (app.sidebarOpen ? ' open' : '') },
      h('div', { class: 'sidebar-brand' },
        h('div', { class: 'brand-identity', role: 'button', tabindex: '0', onClick: () => navigate('dashboard') },
          h('span', { class: 'app-logo-mark' }, svgEl('brand')),
          h('div', { class: 'truncate' },
            h('div', { class: 'brand-title' }, 'WPS 云文档 MCP'),
            h('div', { class: 'brand-sub mono truncate' }, host)
          )
        ),
        h('button', { type: 'button', class: 'btn btn-ghost btn-icon btn-sm mobile-menu-btn', 'aria-label': '关闭侧栏', onClick: () => { app.sidebarOpen = false; render(); } }, svgEl('close'))
      ),
      h('div', { class: 'sidebar-status' },
        h('span', { class: 'status-dot ' + (kdocsOk ? 'on' : (kdocsOk === false ? 'off' : 'warn')) }),
        h('span', { class: 'truncate' }, kdocsOk ? 'WPS 云文档已连接' : (kdocsOk === false ? 'WPS 需重新授权' : 'WPS 状态待检测'))
      ),
      h('nav', { class: 'sidebar-nav', 'aria-label': 'WPS MCP 导航' },
        NAV_GROUPS.map(g => h('div', { class: 'nav-group' },
          g.title ? h('div', { class: 'nav-group-title' }, g.title) : null,
          g.items.map(item => h('button', {
            type: 'button',
            class: 'nav-item' + (app.tab === item.id ? ' active' : ''),
            'aria-current': app.tab === item.id ? 'page' : null,
            onClick: () => navigate(item.id)
          },
            svgEl(item.icon),
            h('span', { class: 'nav-item-label truncate' }, item.label),
            item.id === 'clients' && clients.length > 0 ? h('span', { class: 'nav-badge' }, String(clients.filter(c => c.enabled).length)) : null
          ))
        ))
      ),
      app.appearanceOpen ? h('div', { class: 'appearance-popover' },
        h('div', { class: 'appearance-pop-head' },
          h('span', {}, '外观设置'),
          h('button', { type: 'button', class: 'btn btn-ghost btn-icon btn-sm', 'aria-label': '关闭外观设置', onClick: () => { app.appearanceOpen = false; render(); } }, svgEl('close'))
        ),
        h('div', { class: 'appearance-section' },
          h('span', { class: 'appearance-label' }, '主题色'),
          h('div', { class: 'swatch-row' },
            ACCENT_PRESETS.map(p => h('button', {
              type: 'button',
              class: 'accent-swatch swatch-' + p.key + (app.accent === p.key ? ' on' : ''),
              title: p.label,
              'aria-label': p.label,
              onClick: () => setAccent(p.key)
            }, app.accent === p.key ? svgEl('check') : null))
          )
        ),
        h('div', { class: 'appearance-row-switch' },
          h('span', {}, '毛玻璃效果'),
          h('button', { type: 'button', role: 'switch', class: 'switch', 'aria-checked': String(app.glass), 'aria-label': '毛玻璃效果', onClick: () => setGlass(!app.glass) })
        )
      ) : null,
      h('div', { class: 'sidebar-footer' },
        h('div', { class: 'footer-row' },
          h('button', { type: 'button', class: 'nav-item footer-half', onClick: toggleTheme },
            svgEl(app.theme === 'dark' ? 'sun' : 'moon'),
            h('span', { class: 'nav-item-label truncate' }, app.theme === 'dark' ? '浅色' : '深色')
          ),
          h('button', { type: 'button', class: 'nav-item footer-half' + (app.appearanceOpen ? ' active' : ''), onClick: () => { app.appearanceOpen = !app.appearanceOpen; render(); } },
            svgEl('palette'),
            h('span', { class: 'nav-item-label truncate' }, '外观'),
            h('span', { class: 'accent-dot' })
          )
        ),
        h('button', {
          type: 'button',
          class: 'nav-item logout-btn',
          onClick: async () => {
            await fetch('/admin/logout', { method: 'POST', credentials: 'same-origin' }).catch(() => {});
            location.assign('/admin');
          }
        }, svgEl('logout'), h('span', { class: 'nav-item-label truncate' }, '退出登录'))
      )
    ),
    h('div', { class: 'main-column' },
      h('header', { class: 'topbar' },
        h('div', { class: 'topbar-left' },
          h('button', { type: 'button', class: 'btn btn-ghost btn-icon btn-sm mobile-menu-btn', 'aria-label': '打开导航菜单', onClick: () => { app.sidebarOpen = true; render(); } }, svgEl('menu')),
          h('h1', { class: 'topbar-title truncate' }, currentNav.label)
        ),
        h('div', { class: 'topbar-right' },
          app.lastSync ? h('span', { class: 'sync-time num' }, fmtSec(app.lastSync)) : null,
          h('button', { type: 'button', class: 'btn btn-sm', onClick: () => loadAll(false) }, svgEl('refresh'), h('span', {}, '刷新'))
        )
      ),
      h('div', { class: 'content-scroll' },
        h('main', { class: 'content-container' }, viewNode)
      )
    ),
    renderModal(),
    renderFolderPickerModal()
  );
}

function render() {
  const mount = document.getElementById('app');
  if (!mount) return;
  if (!app.overview || !app.creds) {
    mount.replaceChildren();
    return;
  }
  mount.replaceChildren(renderShell());
}

initAppearance();
app.tab = readInitialTab();
window.addEventListener('hashchange', () => {
  const next = readInitialTab();
  if (next !== app.tab) { app.tab = next; render(); }
});
loadAll(false);
