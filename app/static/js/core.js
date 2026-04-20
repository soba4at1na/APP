const TOKEN_KEY = 'cw_session_token';

const E = {
  loginScreen: document.getElementById('login-screen'),
  app: document.getElementById('app'),
  loginForm: document.getElementById('login-form'),
  loginMsg: document.getElementById('login-msg'),
  logoutBtn: document.getElementById('logout-btn'),
  nav: document.getElementById('nav'),
  postSearch: document.getElementById('post-search'),
  publishWrap: document.getElementById('publish-wrap'),
  publishHint: document.getElementById('publish-hint'),
  postForm: document.getElementById('post-form'),
  postTitle: document.getElementById('post-title'),
  postText: document.getElementById('post-text'),
  postPublished: document.getElementById('post-published'),
  postSubmitBtn: document.getElementById('post-submit-btn'),
  postCancelEdit: document.getElementById('post-cancel-edit'),
  postList: document.getElementById('post-list'),
  profileForm: document.getElementById('profile-form'),
  profileFullname: document.getElementById('profile-fullname'),
  profileRoleInfo: document.getElementById('profile-role-info'),
  profileWorkInfo: document.getElementById('profile-work-info'),
  profileBioView: document.getElementById('profile-bio-view'),
  profileHr: document.getElementById('profile-hr'),
  profileOrgLink: document.getElementById('profile-org-link'),
  profileSaveBtn: document.getElementById('profile-save-btn'),
  profilePostsBlock: document.getElementById('profile-posts-block'),
  profilePostForm: document.getElementById('profile-post-form'),
  profilePostTitle: document.getElementById('profile-post-title'),
  profilePostText: document.getElementById('profile-post-text'),
  profilePostSubmitBtn: document.getElementById('profile-post-submit-btn'),
  profilePostCancelEdit: document.getElementById('profile-post-cancel-edit'),
  profilePostList: document.getElementById('profile-post-list'),
  passwordForm: document.getElementById('password-form'),
  passwordCurrent: document.getElementById('password-current'),
  passwordNew: document.getElementById('password-new'),
  passwordConfirm: document.getElementById('password-confirm'),
  publicProfileCard: document.getElementById('public-profile-card'),
  orgTree: document.getElementById('org-tree'),
  orgUnitDetails: document.getElementById('org-unit-details'),
  orgHeadAdmin: document.getElementById('org-head-admin'),
  orgHeadUnit: document.getElementById('org-head-unit'),
  orgHeadUser: document.getElementById('org-head-user'),
  orgHeadPrevPosition: document.getElementById('org-head-prev-position'),
  orgHeadAssign: document.getElementById('org-head-assign'),
  orgHeadRefresh: document.getElementById('org-head-refresh'),
  orgHeadCurrent: document.getElementById('org-head-current'),
  taskForm: document.getElementById('task-form'),
  taskTitle: document.getElementById('task-title'),
  taskDescription: document.getElementById('task-description'),
  taskAssignee: document.getElementById('task-assignee'),
  taskPriority: document.getElementById('task-priority'),
  taskDue: document.getElementById('task-due'),
  taskList: document.getElementById('task-list'),
  taskFilterUserWrap: document.getElementById('task-filter-user-wrap'),
  taskFilterUser: document.getElementById('task-filter-user'),
  taskFilterStatus: document.getElementById('task-filter-status'),
  taskFilterPriority: document.getElementById('task-filter-priority'),
  taskFilterApply: document.getElementById('task-filter-apply'),
  taskFilterReset: document.getElementById('task-filter-reset'),
  taskArchivedToggle: document.getElementById('task-archived-toggle'),
  taskRequestForm: document.getElementById('task-request-form'),
  taskRequestTarget: document.getElementById('task-request-target'),
  taskRequestTitle: document.getElementById('task-request-title'),
  taskRequestDescription: document.getElementById('task-request-description'),
  taskRequestPriority: document.getElementById('task-request-priority'),
  taskRequestDue: document.getElementById('task-request-due'),
  taskRequestFilterStatus: document.getElementById('task-request-filter-status'),
  taskRequestRefresh: document.getElementById('task-request-refresh'),
  taskRequestList: document.getElementById('task-request-list'),
  docForm: document.getElementById('doc-form'),
  docTitle: document.getElementById('doc-title'),
  docUrl: document.getElementById('doc-url'),
  docFile: document.getElementById('doc-file'),
  docDescription: document.getElementById('doc-description'),
  docsSearch: document.getElementById('docs-search'),
  docList: document.getElementById('doc-list'),
  userForm: document.getElementById('user-form'),
  userHireDate: document.getElementById('user-hire-date'),
  userPosition: document.getElementById('user-position'),
  userDepartment: document.getElementById('user-department'),
  userOrgUnit: document.getElementById('user-org-unit'),
  usersFilterDepartment: document.getElementById('users-filter-department'),
  usersFilterPosition: document.getElementById('users-filter-position'),
  usersFilterRole: document.getElementById('users-filter-role'),
  usersFilterActive: document.getElementById('users-filter-active'),
  usersList: document.getElementById('users-list'),
  optionsOpen: document.getElementById('options-open'),
  optionsModal: document.getElementById('options-modal'),
  optionsClose: document.getElementById('options-close'),
  newPositionName: document.getElementById('new-position-name'),
  addPositionBtn: document.getElementById('add-position-btn'),
  positionsList: document.getElementById('positions-list'),
  newDepartmentName: document.getElementById('new-department-name'),
  addDepartmentBtn: document.getElementById('add-department-btn'),
  departmentsList: document.getElementById('departments-list'),
  auditList: document.getElementById('audit-list'),
  auditFilter: document.getElementById('audit-filter'),
  auditRefresh: document.getElementById('audit-refresh'),
  securityAdminBlock: document.getElementById('security-admin-block'),
  securityForm: document.getElementById('security-form'),
  securitySaveBtn: document.getElementById('security-save-btn'),
  secPasswordMinLength: document.getElementById('sec-password-min-length'),
  secSessionHours: document.getElementById('sec-session-hours'),
  secFailedLimit: document.getElementById('sec-failed-limit'),
  secBlockMinutes: document.getElementById('sec-block-minutes'),
  secLoginWindowStart: document.getElementById('sec-login-window-start'),
  secLoginWindowEnd: document.getElementById('sec-login-window-end'),
  secDlpWarn: document.getElementById('sec-dlp-warn'),
  secDlpBlock: document.getElementById('sec-dlp-block'),
  secRequireUpper: document.getElementById('sec-require-upper'),
  secRequireDigit: document.getElementById('sec-require-digit'),
  secSingleSession: document.getElementById('sec-single-session'),
  secMonitorEnforce: document.getElementById('sec-monitor-enforce'),
  secRefresh: document.getElementById('sec-refresh'),
  secClearAttempts: document.getElementById('sec-clear-attempts'),
  secFeedsUpdate: document.getElementById('sec-feeds-update'),
  secFeedsPreviewCve: document.getElementById('sec-feeds-preview-cve'),
  secFeedsPreviewMitre: document.getElementById('sec-feeds-preview-mitre'),
  secFeedsPreviewBdu: document.getElementById('sec-feeds-preview-bdu'),
  secBduJson: document.getElementById('sec-bdu-json'),
  secBduImport: document.getElementById('sec-bdu-import'),
  secIntegrityCheck: document.getElementById('sec-integrity-check'),
  secIntegrityRebuild: document.getElementById('sec-integrity-rebuild'),
  secAuditGenerate: document.getElementById('sec-audit-generate'),
  securitySessionsToggle: document.getElementById('security-sessions-toggle'),
  securitySessionsWrap: document.getElementById('security-sessions-wrap'),
  securitySessionsList: document.getElementById('security-sessions-list'),
  securityAttemptsList: document.getElementById('security-attempts-list'),
  securityIncidentsList: document.getElementById('security-incidents-list'),
  securityMonitorSummary: document.getElementById('security-monitor-summary'),
  securityThreatFeedsList: document.getElementById('security-threat-feeds-list'),
  securityIntegrityList: document.getElementById('security-integrity-list'),
  securityAuditReport: document.getElementById('security-audit-report'),
  friendsRefresh: document.getElementById('friends-refresh'),
  friendsSearch: document.getElementById('friends-search'),
  friendsIncomingList: document.getElementById('friends-incoming-list'),
  friendsOutgoingList: document.getElementById('friends-outgoing-list'),
  friendsList: document.getElementById('friends-list'),
  friendsDiscoverList: document.getElementById('friends-discover-list'),
  notificationsRefresh: document.getElementById('notifications-refresh'),
  notificationsList: document.getElementById('notifications-list'),
  notificationsMarkRead: document.getElementById('notifications-mark-read'),
  stats: document.getElementById('stats'),
  miniName: document.getElementById('mini-name'),
  miniRole: document.getElementById('mini-role'),
  toast: document.getElementById('msg'),
};

const state = {
  user: null,
  view: 'wall',
  search: '',
  docsSearch: '',
  friendsSearch: '',
  users: [],
  taskFilterUser: '',
  taskFilterStatus: '',
  taskFilterPriority: '',
  taskRequestFilterStatus: '',
  showArchivedTasks: false,
  positions: [],
  departments: [],
  orgUnits: [],
  editingPostId: null,
  editingProfilePostId: null,
  auditItems: [],
  userFilters: {
    department: '',
    position: '',
    role: '',
    active: '',
  },
  badges: {
    tasks: 0,
    friends: 0,
    'task-requests': 0,
  },
  currentOrgUnitId: null,
  orgHeadUnitId: null,
  orgHeadCurrentHeadId: null,
  securitySessionsExpanded: false,
  profileFullNameInitial: '',
  securityInitial: null,
  notifications: [],
  notificationsUnread: 0,
  taskHistoryCache: {},
};

const ROLE_LABELS = {
  admin: 'Администратор',
  employee: 'Сотрудник',
};

const PRIORITY_LABELS = {
  low: 'Низкий',
  medium: 'Средний',
  high: 'Высокий',
};

const STATUS_LABELS = {
  new: 'Новая',
  overdue: 'Просрочена',
  in_progress: 'В работе',
  pending_review: 'На проверке',
  rework: 'На доработке',
  archived: 'В архиве',
  done: 'Завершена',
};

const TASK_REQUEST_STATUS_LABELS = {
  pending: 'Ожидает решения',
  approved: 'Подтвержден',
  rejected: 'Отклонен',
};

const TASK_EVENT_LABELS = {
  created: 'Создание',
  work_started: 'Начало работы',
  submitted_for_review: 'Отправка на проверку',
  approved: 'Подтверждение',
  returned_for_rework: 'Возврат на доработку',
  status_changed: 'Смена статуса',
  reassigned: 'Смена исполнителя',
  deadline_changed: 'Изменение срока',
  priority_changed: 'Изменение приоритета',
  executor_comment_updated: 'Комментарий исполнителя',
  sla_escalated: 'SLA-эскалация',
  deadline_reminder_sent: 'Напоминание о дедлайне',
  updated: 'Обновление',
};

const POSITION_LABELS = {
  CISO: 'Директор по ИБ',
  Engineer: 'Инженер',
  'System Administrator': 'Системный администратор',
  'Default Employee': 'Сотрудник',
  'Администратор системы': 'Системный администратор',
};

const DEPARTMENT_LABELS = {
  Security: 'Информационная безопасность',
  IT: 'ИТ',
  ИБ: 'Информационная безопасность',
};

function getToken() {
  return sessionStorage.getItem(TOKEN_KEY) || '';
}

function setToken(token) {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
}

function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY);
}

async function api(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const isFormData = options.body instanceof FormData;
  if (!isFormData && !headers['Content-Type']) headers['Content-Type'] = 'application/json';

  const res = await fetch(url, {
    credentials: 'include',
    ...options,
    headers,
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    let message = data?.detail || 'Ошибка';
    if (typeof message === 'object') {
      if (Array.isArray(message)) {
        message = message.map((x) => x?.msg || JSON.stringify(x)).join('; ');
      } else {
        message = JSON.stringify(message);
      }
    }
    throw new Error(String(message));
  }
  return res.json().catch(() => ({}));
}

function toast(text, bad = false) {
  E.toast.textContent = text;
  E.toast.style.background = bad ? '#9b1f1f' : '#202d3a';
  E.toast.classList.add('show');
  setTimeout(() => E.toast.classList.remove('show'), 2200);
}

function esc(v) {
  return String(v || '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function roleLabel(value) {
  return ROLE_LABELS[value] || value;
}

function priorityLabel(value) {
  return PRIORITY_LABELS[value] || value;
}

function statusLabel(value) {
  return STATUS_LABELS[value] || value;
}

function taskRequestStatusLabel(value) {
  return TASK_REQUEST_STATUS_LABELS[value] || value;
}

function taskEventLabel(value) {
  return TASK_EVENT_LABELS[value] || value;
}

function positionLabel(value) {
  const key = String(value || '').trim();
  return POSITION_LABELS[key] || key;
}

function departmentLabel(value) {
  const key = String(value || '').trim();
  return DEPARTMENT_LABELS[key] || key;
}

function userLinkHtml(userId, label, username = '') {
  const idNum = Number(userId);
  const suffix = username ? ` (@${esc(username)})` : '';
  if (!Number.isFinite(idNum) || idNum <= 0) return `${esc(label)}${suffix}`;
  return `<button class="link-btn" data-open-profile data-user-id="${userId}">${esc(label)}</button>${suffix}`;
}

function orgUnitLinkHtml(unitId, label) {
  const idNum = Number(unitId);
  if (!Number.isFinite(idNum) || idNum <= 0) return esc(label || 'Подразделение не указано');
  return `<button class="link-btn" data-open-unit data-unit-id="${idNum}">${esc(label || 'Подразделение')}</button>`;
}

function bindProfileLinks(root) {
  if (!root) return;
  root.querySelectorAll('[data-open-profile]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const raw = btn.getAttribute('data-user-id');
      const userId = Number(raw);
      if (!Number.isFinite(userId) || userId <= 0) {
        toast('Невозможно открыть профиль: некорректный идентификатор', true);
        return;
      }
      await openPublicProfile(userId);
    });
  });
}

function bindOrgLinks(root) {
  if (!root) return;
  root.querySelectorAll('[data-open-unit]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      const unitId = Number(btn.getAttribute('data-unit-id'));
      if (!Number.isFinite(unitId) || unitId <= 0) {
        toast('Подразделение недоступно', true);
        return;
      }
      await openOrgUnit(unitId);
    });
  });
}

function syncProfileSaveVisibility() {
  if (!E.profileSaveBtn) return;
  const current = (E.profileFullname?.value || '').trim();
  const changed = Boolean(current) && current !== state.profileFullNameInitial;
  E.profileSaveBtn.classList.toggle('hidden', !changed);
}

function getSecurityFormValues() {
  return {
    password_min_length: Number(E.secPasswordMinLength.value),
    session_hours: Number(E.secSessionHours.value),
    failed_limit: Number(E.secFailedLimit.value),
    block_minutes: Number(E.secBlockMinutes.value),
    login_window_start_hour: Number(E.secLoginWindowStart.value),
    login_window_end_hour: Number(E.secLoginWindowEnd.value),
    dlp_warn_score: Number(E.secDlpWarn.value),
    dlp_block_score: Number(E.secDlpBlock.value),
    password_require_upper: Boolean(E.secRequireUpper.checked),
    password_require_digit: Boolean(E.secRequireDigit.checked),
    single_session_per_user: Boolean(E.secSingleSession.checked),
    monitor_enforce_mode: Boolean(E.secMonitorEnforce.checked),
  };
}

function syncSecuritySaveVisibility() {
  if (!E.securitySaveBtn || state.user?.role !== 'admin' || !state.securityInitial) return;
  const current = getSecurityFormValues();
  const changed = Object.keys(state.securityInitial).some((key) => current[key] !== state.securityInitial[key]);
  E.securitySaveBtn.classList.toggle('hidden', !changed);
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || '');
      const commaIdx = result.indexOf(',');
      resolve(commaIdx >= 0 ? result.slice(commaIdx + 1) : result);
    };
    reader.onerror = () => reject(new Error('Ошибка чтения файла'));
    reader.readAsDataURL(file);
  });
}

function closeTransientOverlays() {
  E.optionsModal?.classList.add('hidden');
}

function isValidDueDateLocal(value) {
  if (!value) return true;
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);
  if (!m) return false;
  const year = Number(m[1]);
  if (year < 2000 || year > 2099) return false;
  const dt = new Date(value);
  return Number.isFinite(dt.getTime());
}

function navItems() {
  const base = [
    { id: 'wall', label: 'Стена' },
    { id: 'profile', label: 'Профиль' },
    { id: 'org', label: 'Структура' },
    { id: 'tasks', label: 'Задачи' },
    ...(state.user.is_org_head || state.user.role === 'admin' ? [{ id: 'task-requests', label: 'Запросы задач' }] : []),
    { id: 'docs', label: 'Документы' },
    { id: 'friends', label: 'Друзья' },
  ];
  if (state.user.role === 'admin') {
    base.push({ id: 'users', label: 'Пользователи' });
    base.push({ id: 'audit', label: 'Аудит' });
    base.push({ id: 'security', label: 'Безопасность' });
  }
  return base;
}

function renderNav() {
  E.nav.innerHTML = '';
  navItems().forEach((item) => {
    const btn = document.createElement('button');
    const count = Number(state.badges[item.id] || 0);
    btn.innerHTML = count > 0
      ? `<span>${esc(item.label)}</span><span class="nav-badge">${count}</span>`
      : `<span>${esc(item.label)}</span>`;
    btn.classList.toggle('active', state.view === item.id);
    btn.onclick = () => setView(item.id);
    E.nav.appendChild(btn);
  });
}

function renderOptionsModal() {
  E.positionsList.innerHTML = '';
  state.positions.forEach((name) => {
    const row = document.createElement('div');
    row.className = 'user';
    row.innerHTML = `<div class="row"><strong>${esc(name)}</strong><button data-del class="ghost">Удалить</button></div>`;
    row.querySelector('[data-del]').onclick = async () => {
      try {
        await api('/api/meta/positions', { method: 'DELETE', body: JSON.stringify({ name }) });
        await loadMetaOptions();
        renderOptionsModal();
        toast('Должность удалена');
      } catch (e) {
        toast(e.message, true);
      }
    };
    E.positionsList.appendChild(row);
  });

  E.departmentsList.innerHTML = '';
  state.departments.forEach((name) => {
    const row = document.createElement('div');
    row.className = 'user';
    row.innerHTML = `<div class="row"><strong>${esc(name)}</strong><button data-del class="ghost">Удалить</button></div>`;
    row.querySelector('[data-del]').onclick = async () => {
      try {
        await api('/api/meta/departments', { method: 'DELETE', body: JSON.stringify({ name }) });
        await loadMetaOptions();
        renderOptionsModal();
        toast('Отдел удален');
      } catch (e) {
        toast(e.message, true);
      }
    };
    E.departmentsList.appendChild(row);
  });
}

async function setView(view) {
  closeTransientOverlays();
  state.view = view;
  document.querySelectorAll('.view').forEach((x) => x.classList.add('hidden'));
  const target = document.getElementById(`view-${view}`);
  if (target) target.classList.remove('hidden');
  E.postSearch.classList.toggle('hidden', view !== 'wall');
  renderNav();

  if (view === 'wall') await loadWall();
  if (view === 'profile') await loadProfile();
  if (view === 'org') await loadOrgStructure();
  if (view === 'tasks') await loadTasks();
  if (view === 'task-requests') await loadTaskRequests();
  if (view === 'docs') await loadDocs();
  if (view === 'friends') await loadFriends();
  if (view === 'users') await loadUsers();
  if (view === 'audit') await loadAudit();
  if (view === 'security') await loadSecurity();
  await refreshNavBadges();
  await loadNotifications();
}

