const TOKEN_KEY = 'cw_session_token';
const LAST_VIEW_KEY = 'cw_last_view';
const LAST_USERNAME_KEY = 'cw_last_username';
const VIEW_HASH_PREFIX = '#view=';

const E = {
  loginScreen: document.getElementById('login-screen'),
  forceScreen: document.getElementById('force-screen'),
  forceMsg: document.getElementById('force-msg'),
  forceLogoutBtn: document.getElementById('force-logout-btn'),
  reauthOverlay: document.getElementById('reauth-overlay'),
  reauthReason: document.getElementById('reauth-reason'),
  reauthUsername: document.getElementById('reauth-username'),
  reauthForm: document.getElementById('reauth-form'),
  reauthPassword: document.getElementById('reauth-password'),
  reauthMsg: document.getElementById('reauth-msg'),
  reauthLogoutBtn: document.getElementById('reauth-logout-btn'),
  app: document.getElementById('app'),
  logoToggle: document.getElementById('logo-toggle'),
  loginForm: document.getElementById('login-form'),
  loginMsg: document.getElementById('login-msg'),
  logoutBtn: document.getElementById('logout-btn'),
  menuToggle: document.getElementById('menu-toggle'),
  nav: document.getElementById('nav'),
  postSearch: document.getElementById('post-search'),
  publishWrap: document.getElementById('publish-wrap'),
  publishHint: document.getElementById('publish-hint'),
  postForm: document.getElementById('post-form'),
  postOpenModal: document.getElementById('post-open-modal'),
  postModal: document.getElementById('post-modal'),
  postCloseModal: document.getElementById('post-close-modal'),
  postTitle: document.getElementById('post-title'),
  postText: document.getElementById('post-text'),
  postPublished: document.getElementById('post-published'),
  postSubmitBtn: document.getElementById('post-submit-btn'),
  postCancelEdit: document.getElementById('post-cancel-edit'),
  postList: document.getElementById('post-list'),
  profileForm: document.getElementById('profile-form'),
  profileFullname: document.getElementById('profile-fullname'),
  profileBio: document.getElementById('profile-bio'),
  profileRoleInfo: document.getElementById('profile-role-info'),
  profileWorkInfo: document.getElementById('profile-work-info'),
  profileHr: document.getElementById('profile-hr'),
  profileSaveBtn: document.getElementById('profile-save-btn'),
  profileSessionsToggle: document.getElementById('profile-sessions-toggle'),
  profileSessionsRevokeOthers: document.getElementById('profile-sessions-revoke-others'),
  profileSessionsWrap: document.getElementById('profile-sessions-wrap'),
  profileSessionsList: document.getElementById('profile-sessions-list'),
  forcePasswordForm: document.getElementById('force-password-form'),
  forcePasswordNew: document.getElementById('force-password-new'),
  forcePasswordConfirm: document.getElementById('force-password-confirm'),
  profilePostsBlock: document.getElementById('profile-posts-block'),
  profilePostOpenModal: document.getElementById('profile-post-open-modal'),
  profilePostModal: document.getElementById('profile-post-modal'),
  profilePostCloseModal: document.getElementById('profile-post-close-modal'),
  profilePostForm: document.getElementById('profile-post-form'),
  profilePostTitle: document.getElementById('profile-post-title'),
  profilePostText: document.getElementById('profile-post-text'),
  profilePostSubmitBtn: document.getElementById('profile-post-submit-btn'),
  profilePostCancelEdit: document.getElementById('profile-post-cancel-edit'),
  profilePostList: document.getElementById('profile-post-list'),
  passwordForm: document.getElementById('password-form'),
  passwordOpenModal: document.getElementById('password-open-modal'),
  passwordModal: document.getElementById('password-modal'),
  passwordCloseModal: document.getElementById('password-close-modal'),
  passwordCurrent: document.getElementById('password-current'),
  passwordNew: document.getElementById('password-new'),
  passwordConfirm: document.getElementById('password-confirm'),
  publicProfileCard: document.getElementById('public-profile-card'),
  orgTree: document.getElementById('org-tree'),
  orgUnitDetails: document.getElementById('org-unit-details'),
  orgHeadOpenModal: document.getElementById('org-head-open-modal'),
  orgHeadAdmin: document.getElementById('org-head-admin'),
  orgHeadCloseModal: document.getElementById('org-head-close-modal'),
  orgHeadUnit: document.getElementById('org-head-unit'),
  orgHeadUser: document.getElementById('org-head-user'),
  orgHeadPrevPosition: document.getElementById('org-head-prev-position'),
  orgHeadAssign: document.getElementById('org-head-assign'),
  orgHeadRefresh: document.getElementById('org-head-refresh'),
  orgHeadCurrent: document.getElementById('org-head-current'),
  taskForm: document.getElementById('task-form'),
  taskOpenCreate: document.getElementById('task-open-create'),
  taskOpenFilters: document.getElementById('task-open-filters'),
  taskOpenTemplates: document.getElementById('task-open-templates'),
  taskCreateModal: document.getElementById('task-create-modal'),
  taskCreateClose: document.getElementById('task-create-close'),
  taskFiltersModal: document.getElementById('task-filters-modal'),
  taskFiltersClose: document.getElementById('task-filters-close'),
  taskTemplatesModal: document.getElementById('task-templates-modal'),
  taskTemplatesClose: document.getElementById('task-templates-close'),
  taskTitle: document.getElementById('task-title'),
  taskDescription: document.getElementById('task-description'),
  taskAssigneeSearch: document.getElementById('task-assignee-search'),
  taskAssignee: document.getElementById('task-assignee'),
  taskAcceptorSearch: document.getElementById('task-acceptor-search'),
  taskAcceptor: document.getElementById('task-acceptor'),
  taskEstimateHours: document.getElementById('task-estimate-hours'),
  taskAssigneeLoad: document.getElementById('task-assignee-load'),
  taskPriority: document.getElementById('task-priority'),
  taskDue: document.getElementById('task-due'),
  taskWorkloadPanel: document.getElementById('task-workload-panel'),
  taskList: document.getElementById('task-list'),
  taskFilterUserWrap: document.getElementById('task-filter-user-wrap'),
  taskFilterUser: document.getElementById('task-filter-user'),
  taskFilterDepartmentWrap: document.getElementById('task-filter-department-wrap'),
  taskFilterDepartment: document.getElementById('task-filter-department'),
  taskFilterAcceptorWrap: document.getElementById('task-filter-acceptor-wrap'),
  taskFilterAcceptor: document.getElementById('task-filter-acceptor'),
  taskFilterStatus: document.getElementById('task-filter-status'),
  taskFilterPriority: document.getElementById('task-filter-priority'),
  taskFilterApply: document.getElementById('task-filter-apply'),
  taskFilterReset: document.getElementById('task-filter-reset'),
  taskFilterMyReview: document.getElementById('task-filter-my-review'),
  taskArchivedToggle: document.getElementById('task-archived-toggle'),
  taskTemplatesWrap: document.getElementById('task-templates-wrap'),
  taskTemplateForm: document.getElementById('task-template-form'),
  taskTemplateTitle: document.getElementById('task-template-title'),
  taskTemplateDescription: document.getElementById('task-template-description'),
  taskTemplateAssigneeSearch: document.getElementById('task-template-assignee-search'),
  taskTemplateAssignee: document.getElementById('task-template-assignee'),
  taskTemplatePriority: document.getElementById('task-template-priority'),
  taskTemplateSchedule: document.getElementById('task-template-schedule'),
  taskTemplateWeekday: document.getElementById('task-template-weekday'),
  taskTemplateDay: document.getElementById('task-template-day'),
  taskTemplateHour: document.getElementById('task-template-hour'),
  taskTemplateRefresh: document.getElementById('task-template-refresh'),
  taskTemplateList: document.getElementById('task-template-list'),
  taskRequestForm: document.getElementById('task-request-form'),
  taskRequestOpenCreate: document.getElementById('task-request-open-create'),
  taskRequestCreateModal: document.getElementById('task-request-create-modal'),
  taskRequestCreateClose: document.getElementById('task-request-create-close'),
  taskRequestTargetSearch: document.getElementById('task-request-target-search'),
  taskRequestTarget: document.getElementById('task-request-target'),
  taskRequestTargetLoad: document.getElementById('task-request-target-load'),
  taskRequestTitle: document.getElementById('task-request-title'),
  taskRequestDescription: document.getElementById('task-request-description'),
  taskRequestPriority: document.getElementById('task-request-priority'),
  taskRequestEstimateHours: document.getElementById('task-request-estimate-hours'),
  taskRequestDue: document.getElementById('task-request-due'),
  taskRequestSearch: document.getElementById('task-request-search'),
  taskRequestFilterStatus: document.getElementById('task-request-filter-status'),
  taskRequestRefresh: document.getElementById('task-request-refresh'),
  taskRequestList: document.getElementById('task-request-list'),
  reportsRefresh: document.getElementById('reports-refresh'),
  reportsPeriod: document.getElementById('reports-period'),
  reportsExportJson: document.getElementById('reports-export-json'),
  reportsExportHtml: document.getElementById('reports-export-html'),
  reportsExportPdf: document.getElementById('reports-export-pdf'),
  reportsOpenGoal: document.getElementById('reports-open-goal'),
  reportsOpenRisk: document.getElementById('reports-open-risk'),
  reportsSummary: document.getElementById('reports-summary'),
  reportsStatus: document.getElementById('reports-status'),
  reportsPriority: document.getElementById('reports-priority'),
  reportsDepartments: document.getElementById('reports-departments'),
  reportsEmployees: document.getElementById('reports-employees'),
  reportsTrend: document.getElementById('reports-trend'),
  reportsMonthly: document.getElementById('reports-monthly'),
  reportsKanban: document.getElementById('reports-kanban'),
  reportsSla: document.getElementById('reports-sla'),
  reportsPlanFact: document.getElementById('reports-planfact'),
  reportsCapacity: document.getElementById('reports-capacity'),
  reportsExecution: document.getElementById('reports-execution'),
  reportsGoals: document.getElementById('reports-goals'),
  reportsRisks: document.getElementById('reports-risks'),
  goalForm: document.getElementById('goal-form'),
  goalTitle: document.getElementById('goal-title'),
  goalDescription: document.getElementById('goal-description'),
  goalOwner: document.getElementById('goal-owner'),
  goalStatus: document.getElementById('goal-status'),
  goalTarget: document.getElementById('goal-target'),
  goalCurrent: document.getElementById('goal-current'),
  goalPeriodStart: document.getElementById('goal-period-start'),
  goalPeriodEnd: document.getElementById('goal-period-end'),
  goalModal: document.getElementById('goal-modal'),
  goalClose: document.getElementById('goal-close'),
  riskForm: document.getElementById('risk-form'),
  riskTask: document.getElementById('risk-task'),
  riskTitle: document.getElementById('risk-title'),
  riskDescription: document.getElementById('risk-description'),
  riskOwner: document.getElementById('risk-owner'),
  riskStatus: document.getElementById('risk-status'),
  riskProbability: document.getElementById('risk-probability'),
  riskImpact: document.getElementById('risk-impact'),
  riskDeadline: document.getElementById('risk-deadline'),
  riskModal: document.getElementById('risk-modal'),
  riskClose: document.getElementById('risk-close'),
  docForm: document.getElementById('doc-form'),
  docOpenModal: document.getElementById('doc-open-modal'),
  docCreateModal: document.getElementById('doc-create-modal'),
  docCreateClose: document.getElementById('doc-create-close'),
  docTitle: document.getElementById('doc-title'),
  docUrl: document.getElementById('doc-url'),
  docFile: document.getElementById('doc-file'),
  docDescription: document.getElementById('doc-description'),
  docsSearch: document.getElementById('docs-search'),
  docsTypeFilter: document.getElementById('docs-type-filter'),
  docList: document.getElementById('doc-list'),
  userForm: document.getElementById('user-form'),
  userOpenCreate: document.getElementById('user-open-create'),
  userCreateModal: document.getElementById('user-create-modal'),
  userCreateClose: document.getElementById('user-create-close'),
  userHireDate: document.getElementById('user-hire-date'),
  userOrgUnit: document.getElementById('user-org-unit'),
  usersFilterOrgUnit: document.getElementById('users-filter-org-unit'),
  usersFilterRole: document.getElementById('users-filter-role'),
  usersFilterActive: document.getElementById('users-filter-active'),
  usersList: document.getElementById('users-list'),
  optionsOpen: document.getElementById('options-open'),
  optionsModal: document.getElementById('options-modal'),
  optionsClose: document.getElementById('options-close'),
  newDepartmentName: document.getElementById('new-department-name'),
  addDepartmentBtn: document.getElementById('add-department-btn'),
  departmentsList: document.getElementById('departments-list'),
  auditList: document.getElementById('audit-list'),
  auditSearch: document.getElementById('audit-search'),
  auditFilter: document.getElementById('audit-filter'),
  auditRefresh: document.getElementById('audit-refresh'),
  auditExport: document.getElementById('audit-export'),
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
  secForcePassAll: document.getElementById('sec-force-pass-all'),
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
  securityMonitorSummaryTab: document.getElementById('security-monitor-summary-tab'),
  securityAttemptsListTab: document.getElementById('security-attempts-list-tab'),
  securityIncidentsListTab: document.getElementById('security-incidents-list-tab'),
  secFeedsUpdateTab: document.getElementById('sec-feeds-update-tab'),
  secFeedsPreviewCveTab: document.getElementById('sec-feeds-preview-cve-tab'),
  secFeedsPreviewMitreTab: document.getElementById('sec-feeds-preview-mitre-tab'),
  secFeedsPreviewBduTab: document.getElementById('sec-feeds-preview-bdu-tab'),
  secBduJsonTab: document.getElementById('sec-bdu-json-tab'),
  secBduImportTab: document.getElementById('sec-bdu-import-tab'),
  securityThreatFeedsListTab: document.getElementById('security-threat-feeds-list-tab'),
  secIntegrityCheckTab: document.getElementById('sec-integrity-check-tab'),
  secIntegrityRebuildTab: document.getElementById('sec-integrity-rebuild-tab'),
  securityIntegrityListTab: document.getElementById('security-integrity-list-tab'),
  secAuditGenerateTab: document.getElementById('sec-audit-generate-tab'),
  secAuditDownloadTab: document.getElementById('sec-audit-download-tab'),
  securityAuditReportTab: document.getElementById('security-audit-report-tab'),
  securityAttemptsModal: document.getElementById('security-attempts-modal'),
  securityAttemptsClose: document.getElementById('security-attempts-close'),
  securityAttemptsUser: document.getElementById('security-attempts-user'),
  securityAttemptsResetUser: document.getElementById('security-attempts-reset-user'),
  friendsRefresh: document.getElementById('friends-refresh'),
  friendsSearch: document.getElementById('friends-search'),
  friendsIncomingList: document.getElementById('friends-incoming-list'),
  friendsOutgoingList: document.getElementById('friends-outgoing-list'),
  friendsIncomingDetails: document.getElementById('friends-incoming-details'),
  friendsOutgoingDetails: document.getElementById('friends-outgoing-details'),
  friendsIncomingSummary: document.getElementById('friends-incoming-summary'),
  friendsOutgoingSummary: document.getElementById('friends-outgoing-summary'),
  friendsList: document.getElementById('friends-list'),
  friendsDiscoverList: document.getElementById('friends-discover-list'),
  notificationsRefresh: document.getElementById('notifications-refresh'),
  notificationsList: document.getElementById('notifications-list'),
  notificationsMarkRead: document.getElementById('notifications-mark-read'),
  notificationsViewFilter: document.getElementById('notifications-view-filter'),
  notificationsViewRefresh: document.getElementById('notifications-view-refresh'),
  notificationsViewList: document.getElementById('notifications-view-list'),
  notificationsViewMarkRead: document.getElementById('notifications-view-mark-read'),
  stats: document.getElementById('stats'),
  miniName: document.getElementById('mini-name'),
  miniAvatar: document.getElementById('mini-avatar'),
  miniRole: document.getElementById('mini-role'),
  toast: document.getElementById('msg'),
};

const state = {
  user: null,
  view: 'wall',
  search: '',
  docsSearch: '',
  docsTypeFilter: 'all',
  friendsSearch: '',
  notificationsViewFilter: 'all',
  users: [],
  taskFilterUser: '',
  taskFilterDepartment: '',
  taskFilterAcceptor: '',
  taskFilterStatus: '',
  taskFilterPriority: '',
  taskFilterMyReview: false,
  taskRequestFilterStatus: '',
  taskRequestSearch: '',
  showArchivedTasks: false,
  departments: [],
  orgUnits: [],
  editingPostId: null,
  editingProfilePostId: null,
  auditItems: [],
  auditSearch: '',
  userFilters: {
    orgUnit: '',
    role: '',
    active: '',
  },
  badges: {
    tasks: 0,
    friends: 0,
    'task-requests': 0,
    notifications: 0,
  },
  currentOrgUnitId: null,
  orgHeadUnitId: null,
  orgHeadCurrentHeadId: null,
  securitySessionsExpanded: false,
  profileSessionsExpanded: false,
  securityMenuOpen: true,
  profileFullNameInitial: '',
  profileBioInitial: '',
  securityInitial: null,
  securityAuditLatest: null,
  notifications: [],
  notificationsUnread: 0,
  taskHistoryCache: {},
  taskWorkloadByUser: {},
  taskDepartmentsLoad: [],
  taskTemplates: [],
  reportsData: null,
  reportsManagementData: null,
  reportsPeriod: 'week',
  notificationStream: null,
  notificationStreamReconnectTimer: null,
  liveUpdatesBusy: false,
  inactivityTimer: null,
  inactivityBound: false,
  lastUserActivityTs: 0,
  reauthRequired: false,
  historyBound: false,
  menuCollapsed: false,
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
  executor_artifact_updated: 'Артефакт выполнения',
  worklog_added: 'Рабочая запись',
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
const ORENBURG_TZ = 'Asia/Yekaterinburg';

function getToken() {
  return sessionStorage.getItem(TOKEN_KEY) || '';
}

function setToken(token) {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
}

function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY);
}

function getLastView() {
  return localStorage.getItem(LAST_VIEW_KEY) || '';
}

function setLastView(view) {
  if (!view) return;
  localStorage.setItem(LAST_VIEW_KEY, view);
}

function getSavedUsername() {
  return localStorage.getItem(LAST_USERNAME_KEY) || '';
}

function setSavedUsername(username) {
  const value = String(username || '').trim();
  if (!value) return;
  localStorage.setItem(LAST_USERNAME_KEY, value);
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
    const endpoint = String(url || '');
    const data = await res.json().catch(() => ({}));
    let message = data?.detail || 'Ошибка';
    if (typeof message === 'object') {
      if (Array.isArray(message)) {
        message = message.map((x) => x?.msg || JSON.stringify(x)).join('; ');
      } else {
        message = JSON.stringify(message);
      }
    }
    if (res.status === 403 && String(message).includes('Требуется обязательная смена пароля')) {
      try {
        state.user = { ...(state.user || {}), force_password_change: true };
        if (typeof showForcePasswordScreen === 'function') {
          showForcePasswordScreen('Требуется обязательная смена пароля');
        }
      } catch {
        // Ignore UI redirection issues; keep original API error.
      }
    }
    if (
      res.status === 401
      && !endpoint.includes('/api/auth/login')
      && !endpoint.includes('/api/auth/logout')
      && state.user
      && !state.user.force_password_change
    ) {
      try {
        state.reauthRequired = true;
        if (typeof showReauthOverlay === 'function') {
          showReauthOverlay('Срок действия сессии истек. Введите пароль, чтобы продолжить без потери прогресса.');
        }
      } catch {
        // Fallback to regular error handling.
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

function securityRuleLabel(rule) {
  const map = {
    card_number: 'номер карты',
    card_like_number: 'номер карты (похожий формат)',
    phone: 'телефон',
    email: 'email',
    passport_ru: 'паспорт',
    inn_like: 'ИНН',
    sensitive_keyword: 'чувствительные ключевые слова',
    pii_combo_medium: 'комбинация персональных данных',
    pii_combo_high: 'критичная комбинация персональных данных',
  };
  return map[String(rule || '')] || String(rule || 'сигнатура');
}

function showSecurityMonitorFeedback(response, contextLabel = 'операция') {
  const monitor = response?.security_monitor;
  if (!monitor) return;
  const decision = String(monitor.decision || 'allow');
  const score = Number(monitor.score || 0);
  const findings = Array.isArray(monitor.findings) ? monitor.findings : [];
  if (decision === 'allow') return;

  const topRules = Array.from(
    new Set(
      findings
        .slice(0, 3)
        .map((f) => securityRuleLabel(f?.rule))
        .filter(Boolean),
    ),
  );
  const top = topRules.length ? `: ${topRules.join(', ')}` : '';
  if (decision === 'warn') {
    toast(`DLP: предупреждение (${contextLabel}, score=${score})${top}`);
    return;
  }
  toast(`DLP: действие заблокировано (${contextLabel}, score=${score})${top}`, true);
}

function esc(v) {
  return String(v || '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function formatDateTime(value) {
  if (!value) return '';
  const dt = new Date(value);
  if (!Number.isFinite(dt.getTime())) return String(value);
  return new Intl.DateTimeFormat('ru-RU', {
    timeZone: ORENBURG_TZ,
    year: '2-digit',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(dt);
}

function formatDateOnly(value) {
  if (!value) return '';
  const dt = new Date(value);
  if (!Number.isFinite(dt.getTime())) return String(value).slice(0, 10);
  return new Intl.DateTimeFormat('ru-RU', {
    timeZone: ORENBURG_TZ,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(dt);
}

function toDatetimeLocalValue(value) {
  if (!value) return '';
  const dt = new Date(value);
  if (!Number.isFinite(dt.getTime())) return '';
  const offsetMs = dt.getTimezoneOffset() * 60000;
  const local = new Date(dt.getTime() - offsetMs);
  return local.toISOString().slice(0, 16);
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
  const currentBio = (E.profileBio?.value || '').trim();
  const changedName = state.user?.role === 'admin' && Boolean(current) && current !== state.profileFullNameInitial;
  const changedBio = currentBio !== state.profileBioInitial;
  const changed = changedName || changedBio;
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
    force_password_change_all: Boolean(E.secForcePassAll?.checked),
    password_require_digit: Boolean(E.secRequireDigit.checked),
    single_session_per_user: false,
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
  E.securityAttemptsModal?.classList.add('hidden');
  E.taskCreateModal?.classList.add('hidden');
  E.taskFiltersModal?.classList.add('hidden');
  E.taskTemplatesModal?.classList.add('hidden');
  E.userCreateModal?.classList.add('hidden');
  E.goalModal?.classList.add('hidden');
  E.riskModal?.classList.add('hidden');
  E.postModal?.classList.add('hidden');
  E.profilePostModal?.classList.add('hidden');
  E.passwordModal?.classList.add('hidden');
  E.docCreateModal?.classList.add('hidden');
  E.taskRequestCreateModal?.classList.add('hidden');
  E.orgHeadAdmin?.classList.add('hidden');
}

function setMenuCollapsed(collapsed) {
  const next = Boolean(collapsed);
  state.menuCollapsed = next;
  document.body.classList.toggle('menu-collapsed', next);
  if (E.menuToggle) {
    E.menuToggle.textContent = next ? '☰ Показать меню' : '✕ Скрыть меню';
    E.menuToggle.title = next ? 'Показать меню' : 'Скрыть меню';
  }
  localStorage.setItem('cw_menu_collapsed', next ? '1' : '0');
}

function userInitials(fullName) {
  const parts = String(fullName || '').trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0].slice(0, 1)}${parts[1].slice(0, 1)}`.toUpperCase();
}

function initMenuState() {
  const saved = localStorage.getItem('cw_menu_collapsed') === '1';
  setMenuCollapsed(saved);
}

function filterSelectOptionsByText(selectEl, query) {
  if (!selectEl) return;
  const q = String(query || '').trim().toLowerCase();
  const options = Array.from(selectEl.options || []);
  let visibleCount = 0;
  options.forEach((opt, idx) => {
    if (idx === 0 && !q) {
      opt.hidden = false;
      visibleCount += 1;
      return;
    }
    const hit = !q || String(opt.textContent || '').toLowerCase().includes(q);
    opt.hidden = !hit;
    if (hit) visibleCount += 1;
  });
  if (selectEl.selectedOptions?.[0]?.hidden) {
    const firstVisible = options.find((x) => !x.hidden);
    if (firstVisible) selectEl.value = firstVisible.value;
  }
  if (!visibleCount) {
    const fallback = options[0];
    if (fallback) fallback.hidden = false;
  }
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

function isSecurityView(viewId) {
  return ['security', 'audit', 'security-monitor', 'threat-feeds', 'integrity', 'security-audit'].includes(viewId);
}

function currentHashView() {
  const raw = String(window.location.hash || '');
  if (!raw.startsWith(VIEW_HASH_PREFIX)) return '';
  try {
    return decodeURIComponent(raw.slice(VIEW_HASH_PREFIX.length)).trim();
  } catch {
    return raw.slice(VIEW_HASH_PREFIX.length).trim();
  }
}

function allKnownViews() {
  const known = new Set();
  document.querySelectorAll('.view').forEach((el) => {
    const id = String(el.id || '');
    if (id.startsWith('view-')) known.add(id.slice(5));
  });
  return known;
}

function navViewSet() {
  const allowed = new Set();
  navItems().forEach((item) => {
    if (item.children?.length) {
      item.children.forEach((child) => allowed.add(child.id));
      return;
    }
    allowed.add(item.id);
  });
  return allowed;
}

function allowedViews() {
  const allowed = navViewSet();
  // Доп. экраны, которые открываются из действий и ссылок.
  if (state.user) {
    allowed.add('public-profile');
  }
  return allowed;
}

function canOpenView(view) {
  const v = String(view || '').trim();
  if (!v) return false;
  if (!allKnownViews().has(v)) return false;
  if (v === 'public-profile' && !String(E.publicProfileCard?.innerHTML || '').trim()) return false;
  return allowedViews().has(v);
}

function normalizeTargetView(view, fallback = 'wall') {
  const candidate = String(view || '').trim();
  if (canOpenView(candidate)) return candidate;
  if (canOpenView(fallback)) return fallback;
  const first = Array.from(allowedViews())[0];
  return first || 'wall';
}

function writeViewToHistory(view, replace = false) {
  if (!window?.history) return;
  const v = String(view || '').trim();
  if (!v) return;
  const urlHash = `${VIEW_HASH_PREFIX}${encodeURIComponent(v)}`;
  if (replace) {
    window.history.replaceState({ view: v }, '', urlHash);
    return;
  }
  const currentStateView = String(window.history.state?.view || '');
  const currentHash = String(window.location.hash || '');
  if (currentStateView === v && currentHash === urlHash) return;
  window.history.pushState({ view: v }, '', urlHash);
}

function bindBrowserHistory() {
  if (state.historyBound) return;
  window.addEventListener('popstate', async (event) => {
    if (!state.user || state.user.force_password_change) return;
    const stateView = String(event.state?.view || '').trim();
    const hashView = currentHashView();
    const target = normalizeTargetView(stateView || hashView || state.view || getLastView() || 'wall');
    await setView(target, { history: 'none' });
  });
  state.historyBound = true;
}

function navItems() {
  if (state.user?.force_password_change) {
    return [{ id: 'profile', label: 'Профиль' }];
  }
  const base = [
    { id: 'wall', label: 'Стена' },
    { id: 'profile', label: 'Профиль' },
    { id: 'org', label: 'Структура' },
    { id: 'tasks', label: 'Задачи' },
    ...(state.user.is_org_head || state.user.role === 'admin' ? [{ id: 'task-requests', label: 'Запросы задач' }] : []),
    ...(state.user.is_org_head || state.user.role === 'admin' ? [{ id: 'reports', label: 'Отчетность' }] : []),
    { id: 'docs', label: 'Документы' },
    { id: 'friends', label: 'Друзья' },
    { id: 'notifications', label: 'Уведомления' },
  ];
  if (state.user.role === 'admin') {
    base.push({ id: 'users', label: 'Пользователи' });
    base.push({
      id: 'security',
      label: 'Безопасность',
      children: [
        { id: 'security', label: 'Политики и сессии' },
        { id: 'audit', label: 'Журнал' },
        { id: 'security-monitor', label: 'Монитор ИБ' },
        { id: 'threat-feeds', label: 'Базы угроз' },
        { id: 'integrity', label: 'Контроль целостности' },
        { id: 'security-audit', label: 'Аудит ИБ' },
      ],
    });
  }
  return base;
}

function renderNav() {
  E.nav.innerHTML = '';
  navItems().forEach((item) => {
    const btn = document.createElement('button');
    btn.className = 'nav-item';
    btn.title = item.label;
    btn.setAttribute('aria-label', item.label);

    if (item.children?.length) {
      const expanded = state.securityMenuOpen;
      btn.classList.add('nav-parent');
      btn.classList.toggle('active', isSecurityView(state.view));
      btn.innerHTML = `<span>${esc(item.label)}</span><span class="nav-chevron">${expanded ? '▾' : '▸'}</span>`;
      btn.onclick = async () => {
        const willOpen = !state.securityMenuOpen;
        state.securityMenuOpen = willOpen;
        if (willOpen && !isSecurityView(state.view)) {
          await setView('security');
          return;
        }
        if (!willOpen && isSecurityView(state.view) && state.view !== 'security') {
          await setView('security');
          return;
        }
        renderNav();
      };
      E.nav.appendChild(btn);

      if (expanded) {
        const sub = document.createElement('div');
        sub.className = 'nav-submenu';
        item.children.forEach((child) => {
          const childBtn = document.createElement('button');
          childBtn.className = 'nav-item nav-subitem';
          childBtn.classList.toggle('active', state.view === child.id);
          childBtn.title = child.label;
          childBtn.innerHTML = `<span>${esc(child.label)}</span>`;
          childBtn.onclick = () => setView(child.id);
          sub.appendChild(childBtn);
        });
        E.nav.appendChild(sub);
      }
      return;
    }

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

async function setView(view, options = {}) {
  const historyMode = options.history || 'push'; // push | replace | none
  const fallbackView = state.user?.force_password_change ? 'profile' : 'wall';
  const targetView = normalizeTargetView(view, fallbackView);
  closeTransientOverlays();
  if (!isSecurityView(targetView)) state.securityMenuOpen = false;
  else if (targetView !== 'security') state.securityMenuOpen = true;
  state.view = targetView;
  if (!state.user?.force_password_change && navViewSet().has(targetView)) {
    setLastView(targetView);
  }
  document.querySelectorAll('.view').forEach((x) => x.classList.add('hidden'));
  const target = document.getElementById(`view-${targetView}`);
  if (target) target.classList.remove('hidden');
  document.body.classList.toggle('reports-wide', targetView === 'reports');
  E.postSearch.classList.toggle('hidden', targetView !== 'wall');
  renderNav();

  if (targetView === 'wall') await loadWall();
  if (targetView === 'profile') await loadProfile();
  if (targetView === 'org') await loadOrgStructure();
  if (targetView === 'tasks') await loadTasks();
  if (targetView === 'task-requests') await loadTaskRequests();
  if (targetView === 'reports') await loadReports();
  if (targetView === 'docs') await loadDocs();
  if (targetView === 'friends') await loadFriends();
  if (targetView === 'notifications') await loadNotificationsPage();
  if (targetView === 'users') await loadUsers();
  if (targetView === 'audit') await loadAudit();
  if (targetView === 'security') await loadSecurity();
  if (targetView === 'security-monitor') await loadSecurityMonitorTab();
  if (targetView === 'threat-feeds') await loadThreatFeedsTab();
  if (targetView === 'integrity') await loadIntegrityTab();
  if (targetView === 'security-audit') await loadSecurityAuditTab();
  if (!state.user?.force_password_change) {
    if (historyMode === 'replace') writeViewToHistory(targetView, true);
    else if (historyMode === 'push') writeViewToHistory(targetView, false);
  }
  if (!state.user?.force_password_change) {
    await refreshNavBadges();
    await loadNotifications();
  }
}

