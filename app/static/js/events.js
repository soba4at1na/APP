E.loginForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  E.loginMsg.textContent = '';
  const fd = new FormData(E.loginForm);
  try {
    const data = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username: fd.get('username'), password: fd.get('password') }),
    });
    state.user = data.user;
    setSavedUsername(data.user?.username || fd.get('username'));
    setToken(data.session_token || '');
    await bootstrap();
  } catch (err) {
    E.loginMsg.textContent = err.message;
  }
});

E.logoutBtn.addEventListener('click', async () => {
  try {
    await api('/api/auth/logout', { method: 'POST' });
  } finally {
    clearToken();
    location.reload();
  }
});

E.postForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    if (!E.postText.value.trim()) {
      toast('Текст поста не может быть пустым', true);
      return;
    }
    if (state.editingPostId) {
      const response = await api(`/api/wall/posts/${state.editingPostId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          title: E.postTitle.value,
          text: E.postText.value,
          is_published: E.postPublished.checked,
        }),
      });
      showSecurityMonitorFeedback(response, 'обновление поста');
      toast('Пост обновлен');
    } else {
      const response = await api('/api/wall/posts', {
        method: 'POST',
        body: JSON.stringify({
          title: E.postTitle.value,
          text: E.postText.value,
          is_published: E.postPublished.checked,
        }),
      });
      showSecurityMonitorFeedback(response, 'публикация поста');
      toast('Пост добавлен');
    }
    resetPostEditor();
    E.postModal?.classList.add('hidden');
    await loadWall();
    await loadStats();
  } catch (err) {
    toast(err.message, true);
  }
});

E.postCancelEdit.addEventListener('click', () => {
  resetPostEditor();
});

E.profilePostForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const title = E.profilePostTitle.value.trim();
    const text = E.profilePostText.value.trim();
    if (!text) {
      toast('Текст записи не может быть пустым', true);
      return;
    }
    if (state.editingProfilePostId) {
      const response = await api(`/api/wall/posts/${state.editingProfilePostId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          title,
          text,
          is_published: true,
        }),
      });
      showSecurityMonitorFeedback(response, 'обновление личной записи');
      toast('Запись обновлена');
    } else {
      const response = await api('/api/profile/posts', {
        method: 'POST',
        body: JSON.stringify({
          title,
          text,
        }),
      });
      showSecurityMonitorFeedback(response, 'публикация личной записи');
      toast('Запись добавлена в личную ленту');
    }
    resetProfilePostEditor();
    E.profilePostModal?.classList.add('hidden');
    await loadMyProfilePosts();
    await loadWall();
    await loadStats();
  } catch (err) {
    toast(err.message, true);
  }
});

E.profilePostCancelEdit?.addEventListener('click', () => {
  resetProfilePostEditor();
});

E.postSearch.addEventListener('input', async (e) => {
  state.search = e.target.value;
  await loadWall();
});
E.postOpenModal?.addEventListener('click', () => {
  E.postModal?.classList.remove('hidden');
});
E.postCloseModal?.addEventListener('click', () => {
  E.postModal?.classList.add('hidden');
});
E.postModal?.addEventListener('click', (e) => {
  if (e.target === E.postModal) E.postModal.classList.add('hidden');
});

E.menuToggle?.addEventListener('click', () => {
  setMenuCollapsed(!state.menuCollapsed);
});
E.logoToggle?.addEventListener('click', () => {
  setMenuCollapsed(!state.menuCollapsed);
});

E.docsTypeFilter?.addEventListener('change', async () => {
  state.docsTypeFilter = E.docsTypeFilter.value || 'all';
  if (state.view === 'docs') await loadDocs();
});

E.profileForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const isAdmin = state.user?.role === 'admin';
    const fullName = E.profileFullname.value.trim();
    const bio = (E.profileBio?.value || '').trim();
    if (isAdmin && !fullName) {
      toast('ФИО не может быть пустым', true);
      return;
    }
    const unchangedName = !isAdmin || fullName === state.profileFullNameInitial;
    const unchanged = unchangedName && bio === state.profileBioInitial;
    if (unchanged) return;
    await api('/api/profile/me', {
      method: 'PATCH',
      body: JSON.stringify({
        full_name: isAdmin ? fullName : state.profileFullNameInitial,
        bio,
      }),
    });
    toast('Профиль обновлен');
    const me = await api('/api/auth/me');
    state.user = me.user;
    initAuthView();
    await loadProfile();
  } catch (err) {
    toast(err.message || 'Не удалось сохранить профиль', true);
  }
});

E.forceLogoutBtn?.addEventListener('click', async () => {
  try {
    await api('/api/auth/logout', { method: 'POST' });
  } finally {
    clearToken();
    location.reload();
  }
});

E.reauthLogoutBtn?.addEventListener('click', async () => {
  try {
    await api('/api/auth/logout', { method: 'POST' });
  } finally {
    clearToken();
    location.reload();
  }
});
E.profileFullname?.addEventListener('input', syncProfileSaveVisibility);
E.profileBio?.addEventListener('input', syncProfileSaveVisibility);

E.profileSessionsToggle?.addEventListener('click', async () => {
  state.profileSessionsExpanded = !state.profileSessionsExpanded;
  await loadProfileSessions();
});

E.profileSessionsRevokeOthers?.addEventListener('click', async () => {
  if (!confirm('Завершить все другие сессии и оставить только текущую?')) return;
  const result = await api('/api/security/sessions', { method: 'DELETE' });
  toast(result?.removed > 0 ? `Завершено сессий: ${result.removed}` : 'Других сессий нет');
  await loadProfileSessions();
  if (state.view === 'security') await loadSecurity();
});
E.profilePostOpenModal?.addEventListener('click', () => {
  E.profilePostModal?.classList.remove('hidden');
});
E.profilePostCloseModal?.addEventListener('click', () => {
  E.profilePostModal?.classList.add('hidden');
});
E.profilePostModal?.addEventListener('click', (e) => {
  if (e.target === E.profilePostModal) E.profilePostModal.classList.add('hidden');
});
E.passwordOpenModal?.addEventListener('click', () => {
  E.passwordModal?.classList.remove('hidden');
});
E.passwordCloseModal?.addEventListener('click', () => {
  E.passwordModal?.classList.add('hidden');
});
E.passwordModal?.addEventListener('click', (e) => {
  if (e.target === E.passwordModal) E.passwordModal.classList.add('hidden');
});

E.passwordForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    await api('/api/profile/password', {
      method: 'POST',
      body: JSON.stringify({
        current_password: E.passwordCurrent.value,
        new_password: E.passwordNew.value,
        confirm_new_password: E.passwordConfirm.value,
      }),
    });
    E.passwordForm.reset();
    toast('Пароль обновлен');
    const me = await api('/api/auth/me');
    state.user = me.user;
    initAuthView();
    E.passwordModal?.classList.add('hidden');
    await setView('wall');
  } catch (err) {
    toast(err.message || 'Не удалось обновить пароль', true);
  }
});

E.forcePasswordForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    if (E.forceMsg) E.forceMsg.textContent = '';
    await api('/api/profile/password/force', {
      method: 'POST',
      body: JSON.stringify({
        new_password: E.forcePasswordNew.value,
        confirm_new_password: E.forcePasswordConfirm.value,
      }),
    });
    E.forcePasswordForm.reset();
    toast('Пароль обновлен');
    await bootstrap();
  } catch (err) {
    const message = err.message || 'Не удалось обновить пароль';
    if (E.forceMsg) E.forceMsg.textContent = message;
    toast(message, true);
  }
});

E.reauthForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    if (E.reauthMsg) E.reauthMsg.textContent = '';
    const username = state.user?.username || getSavedUsername();
    if (!username) throw new Error('Не удалось определить пользователя. Войдите заново.');
    const data = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        username,
        password: E.reauthPassword.value,
      }),
    });
    state.user = data.user;
    setSavedUsername(username);
    setToken(data.session_token || '');
    hideReauthOverlay();
    initAuthView();
    toast('Сессия продлена');
  } catch (err) {
    const message = err.message || 'Не удалось выполнить повторный вход';
    if (E.reauthMsg) E.reauthMsg.textContent = message;
    toast(message, true);
  }
});

E.taskForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (E.taskDue.value && !isValidDueDateLocal(E.taskDue.value)) {
    toast('Проверь дату: год должен быть 4 цифры в диапазоне 2000-2099', true);
    return;
  }
  const assigneeId = Number(E.taskAssignee.value || 0);
  const wl = state.taskWorkloadByUser[String(assigneeId)] || {};
  const openTotal = Number(wl.open_total || 0);
  const overdue = Number(wl.overdue_tasks || 0);
  const estimateOpenHours = Number(wl.estimate_open_hours || 0);
  if (openTotal >= 8 || overdue > 0 || estimateOpenHours >= 40) {
    const ok = confirm(`У сотрудника уже ${openTotal} открытых задач (просрочено: ${overdue}, плановая нагрузка: ${estimateOpenHours}ч). Назначить еще одну задачу?`);
    if (!ok) return;
  }
  await api('/api/tasks', {
    method: 'POST',
    body: JSON.stringify({
      title: E.taskTitle.value,
      description: E.taskDescription.value,
      assigned_to: assigneeId,
      acceptor_user_id: E.taskAcceptor?.value ? Number(E.taskAcceptor.value) : null,
      priority: E.taskPriority.value,
      estimate_hours: E.taskEstimateHours?.value ? Number(E.taskEstimateHours.value) : null,
      due_date: E.taskDue.value ? new Date(E.taskDue.value).toISOString() : null,
    }),
  });
  E.taskForm.reset();
  E.taskCreateModal?.classList.add('hidden');
  await loadTasks();
  await loadStats();
  toast('Задача создана');
});

E.taskRequestForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!E.taskRequestTarget.value) {
    toast('Выберите сотрудника из списка подчиненных', true);
    return;
  }
  const selected = E.taskRequestTarget.selectedOptions?.[0];
  let wl = {};
  if (selected?.dataset?.workload) {
    try {
      wl = JSON.parse(selected.dataset.workload);
    } catch {
      wl = {};
    }
  }
  const openTotal = Number(wl.open_total || 0);
  const overdue = Number(wl.overdue_tasks || 0);
  const estimateOpenHours = Number(wl.estimate_open_hours || 0);
  if (openTotal >= 8 || overdue > 0 || estimateOpenHours >= 40) {
    const ok = confirm(`У сотрудника уже ${openTotal} открытых задач (просрочено: ${overdue}, плановая нагрузка: ${estimateOpenHours}ч). Отправить заявку все равно?`);
    if (!ok) return;
  }
  if (E.taskRequestDue.value && !isValidDueDateLocal(E.taskRequestDue.value)) {
    toast('Проверьте дату запроса: год должен быть 4 цифры в диапазоне 2000-2099', true);
    return;
  }
  await api('/api/task-requests', {
    method: 'POST',
    body: JSON.stringify({
      target_user_id: Number(E.taskRequestTarget.value),
      title: E.taskRequestTitle.value,
      description: E.taskRequestDescription.value,
      priority: E.taskRequestPriority.value,
      estimate_hours: E.taskRequestEstimateHours?.value ? Number(E.taskRequestEstimateHours.value) : null,
      due_date: E.taskRequestDue.value ? new Date(E.taskRequestDue.value).toISOString() : null,
    }),
  });
  E.taskRequestForm.reset();
  E.taskRequestCreateModal?.classList.add('hidden');
  toast('Запрос отправлен администратору');
  await loadTaskRequests();
});
E.taskRequestOpenCreate?.addEventListener('click', () => {
  E.taskRequestCreateModal?.classList.remove('hidden');
});
E.taskRequestCreateClose?.addEventListener('click', () => {
  E.taskRequestCreateModal?.classList.add('hidden');
});
E.taskRequestCreateModal?.addEventListener('click', (e) => {
  if (e.target === E.taskRequestCreateModal) E.taskRequestCreateModal.classList.add('hidden');
});

E.taskDue?.addEventListener('input', () => {
  if (!E.taskDue.value || isValidDueDateLocal(E.taskDue.value)) {
    E.taskDue.setCustomValidity('');
  } else {
    E.taskDue.setCustomValidity('Некорректная дата');
  }
});

E.taskAssignee?.addEventListener('change', () => {
  updateTaskAssigneeLoadHint();
});

E.taskOpenCreate?.addEventListener('click', () => {
  E.taskCreateModal?.classList.remove('hidden');
});
E.taskCreateClose?.addEventListener('click', () => {
  E.taskCreateModal?.classList.add('hidden');
});
E.taskOpenFilters?.addEventListener('click', () => {
  E.taskFiltersModal?.classList.remove('hidden');
});
E.taskFiltersClose?.addEventListener('click', () => {
  E.taskFiltersModal?.classList.add('hidden');
});
E.taskOpenTemplates?.addEventListener('click', () => {
  if (state.user.role !== 'admin') {
    toast('Регулярные задачи доступны только администратору', true);
    return;
  }
  E.taskTemplatesModal?.classList.remove('hidden');
});
E.taskTemplatesClose?.addEventListener('click', () => {
  E.taskTemplatesModal?.classList.add('hidden');
});
E.taskCreateModal?.addEventListener('click', (e) => {
  if (e.target === E.taskCreateModal) E.taskCreateModal.classList.add('hidden');
});
E.taskFiltersModal?.addEventListener('click', (e) => {
  if (e.target === E.taskFiltersModal) E.taskFiltersModal.classList.add('hidden');
});
E.taskTemplatesModal?.addEventListener('click', (e) => {
  if (e.target === E.taskTemplatesModal) E.taskTemplatesModal.classList.add('hidden');
});

E.taskAssigneeSearch?.addEventListener('input', () => {
  filterSelectOptionsByText(E.taskAssignee, E.taskAssigneeSearch.value);
});
E.taskAcceptorSearch?.addEventListener('input', () => {
  filterSelectOptionsByText(E.taskAcceptor, E.taskAcceptorSearch.value);
});
E.taskTemplateAssigneeSearch?.addEventListener('input', () => {
  filterSelectOptionsByText(E.taskTemplateAssignee, E.taskTemplateAssigneeSearch.value);
});
E.taskRequestTargetSearch?.addEventListener('input', () => {
  filterSelectOptionsByText(E.taskRequestTarget, E.taskRequestTargetSearch.value);
});

E.taskTemplateSchedule?.addEventListener('change', () => {
  updateTaskTemplateScheduleControls();
});

E.taskTemplateRefresh?.addEventListener('click', async () => {
  await loadTaskTemplates();
});

E.taskTemplateForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const scheduleType = E.taskTemplateSchedule?.value || 'weekly';
  const weekday = scheduleType === 'weekly' ? Number(E.taskTemplateWeekday?.value || 0) : null;
  const dayOfMonth = scheduleType === 'monthly' ? Number(E.taskTemplateDay?.value || 1) : null;
  await api('/api/task-templates', {
    method: 'POST',
    body: JSON.stringify({
      title: E.taskTemplateTitle?.value || '',
      description: E.taskTemplateDescription?.value || '',
      assigned_to: Number(E.taskTemplateAssignee?.value || 0),
      priority: E.taskTemplatePriority?.value || 'medium',
      schedule_type: scheduleType,
      weekday,
      day_of_month: dayOfMonth,
      due_hour: Number(E.taskTemplateHour?.value || 12),
      is_active: true,
    }),
  });
  E.taskTemplateForm.reset();
  if (E.taskTemplateSchedule) E.taskTemplateSchedule.value = 'weekly';
  if (E.taskTemplateWeekday) E.taskTemplateWeekday.value = '4';
  if (E.taskTemplateHour) E.taskTemplateHour.value = '12';
  if (E.taskTemplateDay) E.taskTemplateDay.value = '1';
  updateTaskTemplateScheduleControls();
  toast('Шаблон регулярной задачи создан');
  await loadTaskTemplates();
  E.taskTemplatesModal?.classList.add('hidden');
});

E.taskRequestTarget?.addEventListener('change', () => {
  updateTaskRequestTargetLoadHint();
});

E.docForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const title = E.docTitle.value.trim();
  const description = E.docDescription.value.trim();
  const link = E.docUrl.value.trim();
  const file = E.docFile.files?.[0];

  if (!title) {
    toast('Укажите название документа', true);
    return;
  }
  if (!link && !file) {
    toast('Укажите ссылку или выберите файл', true);
    return;
  }

  if (file) {
    const content_base64 = await fileToBase64(file);
    await api('/api/documents/upload', {
      method: 'POST',
      body: JSON.stringify({
        title,
        description,
        file_name: file.name,
        mime_type: file.type || 'application/octet-stream',
        content_base64,
      }),
    });
    toast('Файл документа загружен');
  } else {
    await api('/api/documents', {
      method: 'POST',
      body: JSON.stringify({ title, url: link, description }),
    });
    toast('Документ добавлен');
  }
  E.docForm.reset();
  E.docCreateModal?.classList.add('hidden');
  await loadDocs();
  await loadStats();
});
E.docOpenModal?.addEventListener('click', () => {
  E.docCreateModal?.classList.remove('hidden');
});
E.docCreateClose?.addEventListener('click', () => {
  E.docCreateModal?.classList.add('hidden');
});
E.docCreateModal?.addEventListener('click', (e) => {
  if (e.target === E.docCreateModal) E.docCreateModal.classList.add('hidden');
});

E.userForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const hireDate = E.userHireDate.value || null;
  if (hireDate && !/^\d{4}-\d{2}-\d{2}$/.test(hireDate)) {
    toast('Некорректная дата приема', true);
    return;
  }
  await api('/api/users', {
    method: 'POST',
    body: JSON.stringify({
      username: document.getElementById('user-username').value,
      full_name: document.getElementById('user-fullname').value,
      password: document.getElementById('user-password').value,
      role: document.getElementById('user-role').value,
      hire_date: hireDate,
      org_unit_id: Number(E.userOrgUnit.value) || null,
    }),
  });
  E.userForm.reset();
  E.userCreateModal?.classList.add('hidden');
  await loadUsers();
  await loadStats();
  toast('Пользователь создан');
});

E.userOpenCreate?.addEventListener('click', () => {
  E.userCreateModal?.classList.remove('hidden');
});
E.userCreateClose?.addEventListener('click', () => {
  E.userCreateModal?.classList.add('hidden');
});
E.userCreateModal?.addEventListener('click', (e) => {
  if (e.target === E.userCreateModal) E.userCreateModal.classList.add('hidden');
});

E.optionsOpen?.addEventListener('click', async () => {
  if (!state.user || state.user.role !== 'admin' || state.view !== 'users') return;
  if (!state.departments.length) await loadMetaOptions();
  renderOptionsModal();
  E.optionsModal.classList.remove('hidden');
});

E.optionsClose?.addEventListener('click', () => {
  closeTransientOverlays();
});

E.optionsModal?.addEventListener('click', (e) => {
  if (e.target === E.optionsModal) closeTransientOverlays();
});
E.securityAttemptsModal?.addEventListener('click', (e) => {
  if (e.target === E.securityAttemptsModal) closeTransientOverlays();
});
E.securityAttemptsClose?.addEventListener('click', () => {
  closeTransientOverlays();
});

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeTransientOverlays();
});

E.addDepartmentBtn?.addEventListener('click', async () => {
  const name = E.newDepartmentName.value.trim();
  if (!name) return;
  try {
    await api('/api/meta/departments', { method: 'POST', body: JSON.stringify({ name }) });
    E.newDepartmentName.value = '';
    await loadMetaOptions();
    renderOptionsModal();
    toast('Отдел добавлен');
  } catch (e) {
    toast(e.message, true);
  }
});

E.usersFilterOrgUnit?.addEventListener('change', async () => {
  state.userFilters.orgUnit = E.usersFilterOrgUnit.value;
  await loadUsers();
});

E.usersFilterRole?.addEventListener('change', async () => {
  state.userFilters.role = E.usersFilterRole.value;
  await loadUsers();
});

E.usersFilterActive?.addEventListener('change', async () => {
  state.userFilters.active = E.usersFilterActive.value;
  await loadUsers();
});

E.auditFilter?.addEventListener('change', () => {
  renderAuditList();
});

E.auditSearch?.addEventListener('input', () => {
  state.auditSearch = E.auditSearch.value || '';
  renderAuditList();
});

E.auditRefresh.addEventListener('click', async () => {
  await loadAudit();
  await refreshNavBadges();
});
E.auditExport?.addEventListener('click', async () => {
  try {
    const data = await api('/api/audit-logs?limit=1000');
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const stamp = new Date().toISOString().replace(/[:.]/g, '-');
    a.href = url;
    a.download = `audit_log_${stamp}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast('Журнал выгружен');
  } catch (err) {
    toast(err.message || 'Не удалось выгрузить журнал', true);
  }
});
E.securityForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (state.user.role !== 'admin') {
    toast('Изменение настроек безопасности доступно только администратору', true);
    return;
  }
  const settingsPayload = getSecurityFormValues();
  if (settingsPayload.dlp_warn_score >= settingsPayload.dlp_block_score) {
    toast('Порог предупреждения DLP должен быть меньше порога блокировки', true);
    return;
  }
  const securityChanged = !state.securityInitial
    || Object.keys(state.securityInitial).some((key) => settingsPayload[key] !== state.securityInitial[key]);
  if (!securityChanged) return;
  await api('/api/security/settings', {
    method: 'PATCH',
    body: JSON.stringify(settingsPayload),
  });
  toast('Настройки безопасности сохранены');
  await loadSecurity();
  await refreshNavBadges();
});
[
  E.secPasswordMinLength,
  E.secSessionHours,
  E.secFailedLimit,
  E.secBlockMinutes,
  E.secLoginWindowStart,
  E.secLoginWindowEnd,
  E.secDlpWarn,
  E.secDlpBlock,
  E.secRequireUpper,
  E.secForcePassAll,
  E.secRequireDigit,
  E.secSingleSession,
  E.secMonitorEnforce,
].forEach((el) => {
  el?.addEventListener('input', syncSecuritySaveVisibility);
  el?.addEventListener('change', syncSecuritySaveVisibility);
});

E.secRefresh.addEventListener('click', async () => {
  await loadSecurity();
  await refreshNavBadges();
});

E.secClearAttempts.addEventListener('click', async () => {
  if (state.user.role !== 'admin') {
    toast('Сброс попыток входа доступен только администратору', true);
    return;
  }
  await populateSecurityAttemptsUsers();
  E.securityAttemptsModal?.classList.remove('hidden');
});

E.securityAttemptsResetUser?.addEventListener('click', async () => {
  if (state.user.role !== 'admin') return;
  const userId = Number(E.securityAttemptsUser?.value || 0);
  if (!userId) {
    toast('Выберите пользователя', true);
    return;
  }
  const result = await api(`/api/security/attempts/user/${userId}`, { method: 'DELETE' });
  const cleared = Number(result.cleared || 0);
  toast(cleared > 0 ? `Сброшено попыток: ${cleared}` : 'Для выбранного пользователя попыток не найдено');
  closeTransientOverlays();
  await loadSecurity();
  await loadSecurityMonitorTab();
  await refreshNavBadges();
});

E.secFeedsUpdateTab?.addEventListener('click', async () => {
  if (state.user.role !== 'admin') return;
  const resp = await api('/api/security/threat-feeds/update', {
    method: 'POST',
    body: JSON.stringify({ include_remote: true }),
  });
  const results = Array.isArray(resp.results) ? resp.results : [];
  const updatedCount = results.filter((x) => x.status === 'updated').length;
  const unchangedCount = results.filter((x) => x.status === 'unchanged').length;
  const errorCount = results.filter((x) => x.status === 'error').length;
  if (errorCount > 0) {
    toast(`Обновление с ошибками: ${errorCount}. Успешно обновлено: ${updatedCount}`, true);
  } else if (updatedCount === 0 && unchangedCount > 0) {
    toast('Базы угроз актуальны: изменений не обнаружено');
  } else {
    toast(`Базы угроз обновлены: ${updatedCount}, без изменений: ${unchangedCount}`);
  }
  await loadThreatFeedsTab();
});

E.secFeedsPreviewCveTab?.addEventListener('click', async () => {
  try {
    await previewThreatFeed('cve');
  } catch (e) {
    toast(e.message, true);
  }
});

E.secFeedsPreviewMitreTab?.addEventListener('click', async () => {
  try {
    await previewThreatFeed('mitre_attack');
  } catch (e) {
    toast(e.message, true);
  }
});

E.secFeedsPreviewBduTab?.addEventListener('click', async () => {
  try {
    await previewThreatFeed('bdu_fstec');
  } catch (e) {
    toast(e.message, true);
  }
});

E.secIntegrityCheckTab?.addEventListener('click', async () => {
  await api('/api/security/integrity/check', { method: 'POST' });
  toast('Проверка целостности завершена');
  await loadIntegrityTab();
});

E.secIntegrityRebuildTab?.addEventListener('click', async () => {
  if (!confirm('Пересоздать эталон целостности? Делайте это только после проверки исходников.')) return;
  await api('/api/security/integrity/rebuild', { method: 'POST' });
  toast('Эталон целостности пересоздан');
  await loadIntegrityTab();
});

E.secAuditGenerateTab?.addEventListener('click', async () => {
  await api('/api/security/audit-report/generate', { method: 'POST' });
  toast('Отчет безопасности сформирован');
  await loadSecurityAuditTab();
});
E.secAuditDownloadTab?.addEventListener('click', async () => {
  if (state.user.role !== 'admin') return;
  let item = state.securityAuditLatest;
  if (!item) {
    const auditData = await api('/api/security/audit-report/latest');
    item = auditData.item || null;
  }
  if (!item) {
    toast('Сначала сформируйте отчет', true);
    return;
  }
  const payload = {
    id: item.id,
    report_type: item.report_type,
    summary: item.summary,
    created_at: item.created_at,
    report: item.report || {},
  };
  const content = JSON.stringify(payload, null, 2);
  const blob = new Blob([content], { type: 'application/json;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const dt = new Date();
  const stamp = `${dt.getFullYear()}${String(dt.getMonth() + 1).padStart(2, '0')}${String(dt.getDate()).padStart(2, '0')}_${String(dt.getHours()).padStart(2, '0')}${String(dt.getMinutes()).padStart(2, '0')}${String(dt.getSeconds()).padStart(2, '0')}`;
  const a = document.createElement('a');
  a.href = url;
  a.download = `security_audit_${stamp}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  toast('Отчет выгружен в файл');
});

E.securitySessionsToggle?.addEventListener('click', async () => {
  state.securitySessionsExpanded = !state.securitySessionsExpanded;
  await loadSecurity();
});

E.taskFilterApply.addEventListener('click', async () => {
  state.taskFilterMyReview = false;
  state.taskFilterUser = state.user.role === 'admin' ? E.taskFilterUser.value : '';
  state.taskFilterDepartment = state.user.role === 'admin' ? (E.taskFilterDepartment?.value || '') : '';
  state.taskFilterAcceptor = state.user.role === 'admin' ? (E.taskFilterAcceptor?.value || '') : '';
  state.taskFilterStatus = E.taskFilterStatus.value;
  state.taskFilterPriority = E.taskFilterPriority.value;
  await loadTasks();
  await refreshNavBadges();
  E.taskFiltersModal?.classList.add('hidden');
});

E.taskFilterReset.addEventListener('click', async () => {
  state.taskFilterUser = '';
  state.taskFilterDepartment = '';
  state.taskFilterAcceptor = '';
  state.taskFilterStatus = '';
  state.taskFilterPriority = '';
  state.taskFilterMyReview = false;
  E.taskFilterUser.value = '';
  if (E.taskFilterDepartment) E.taskFilterDepartment.value = '';
  if (E.taskFilterAcceptor) E.taskFilterAcceptor.value = '';
  E.taskFilterStatus.value = '';
  E.taskFilterPriority.value = '';
  await loadTasks();
  await refreshNavBadges();
  E.taskFiltersModal?.classList.add('hidden');
});

E.taskFilterMyReview?.addEventListener('click', async () => {
  state.taskFilterMyReview = !state.taskFilterMyReview;
  await loadTasks();
  await refreshNavBadges();
  E.taskFiltersModal?.classList.add('hidden');
});

E.taskRequestFilterStatus?.addEventListener('change', async () => {
  state.taskRequestFilterStatus = E.taskRequestFilterStatus.value || '';
  if (state.view === 'task-requests') await loadTaskRequests();
});

E.taskRequestSearch?.addEventListener('input', async () => {
  state.taskRequestSearch = E.taskRequestSearch.value || '';
  if (state.view === 'task-requests') await loadTaskRequests();
});

E.taskRequestRefresh?.addEventListener('click', async () => {
  await loadTaskRequests();
});

E.reportsRefresh?.addEventListener('click', async () => {
  await loadReports();
});

E.reportsPeriod?.addEventListener('change', async () => {
  state.reportsPeriod = E.reportsPeriod.value || 'week';
  if (state.view === 'reports') await loadReports();
});

E.reportsOpenGoal?.addEventListener('click', () => {
  E.goalModal?.classList.remove('hidden');
});
E.reportsOpenRisk?.addEventListener('click', () => {
  E.riskModal?.classList.remove('hidden');
});
E.goalClose?.addEventListener('click', () => {
  E.goalModal?.classList.add('hidden');
});
E.riskClose?.addEventListener('click', () => {
  E.riskModal?.classList.add('hidden');
});
E.goalModal?.addEventListener('click', (e) => {
  if (e.target === E.goalModal) E.goalModal.classList.add('hidden');
});
E.riskModal?.addEventListener('click', (e) => {
  if (e.target === E.riskModal) E.riskModal.classList.add('hidden');
});

async function downloadReportsFile(format) {
  const period = E.reportsPeriod?.value || state.reportsPeriod || 'week';
  const token = getToken();
  const res = await fetch(`/api/reports/management/export?format=${encodeURIComponent(format)}&period=${encodeURIComponent(period)}`, {
    method: 'GET',
    credentials: 'include',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data?.detail || 'Не удалось сформировать отчет');
  }
  if (format === 'pdf') {
    const html = await res.text();
    const win = window.open('', '_blank');
    if (!win) {
      throw new Error('Браузер заблокировал всплывающее окно');
    }
    win.document.open();
    win.document.write(html);
    win.document.close();
    win.focus();
    setTimeout(() => win.print(), 250);
    return;
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  const stamp = new Date().toISOString().replace(/[:.]/g, '-');
  const ext = format === 'html' ? 'html' : 'json';
  a.download = `management_report_${stamp}.${ext}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

E.reportsExportJson?.addEventListener('click', async () => {
  try {
    await downloadReportsFile('json');
    toast('JSON-отчет сохранен');
  } catch (err) {
    toast(err.message || 'Ошибка выгрузки отчета', true);
  }
});

E.reportsExportHtml?.addEventListener('click', async () => {
  try {
    await downloadReportsFile('html');
    toast('HTML-отчет сохранен');
  } catch (err) {
    toast(err.message || 'Ошибка выгрузки отчета', true);
  }
});

E.reportsExportPdf?.addEventListener('click', async () => {
  try {
    await downloadReportsFile('pdf');
    toast('Открыта печатная форма для сохранения в PDF');
  } catch (err) {
    toast(err.message || 'Ошибка подготовки печатной формы', true);
  }
});

E.goalForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const title = (E.goalTitle?.value || '').trim();
    if (!title) {
      toast('Введите название цели', true);
      return;
    }
    const ownerId = Number(E.goalOwner?.value || 0);
    if (!ownerId) {
      toast('Выберите владельца цели', true);
      return;
    }
    await api('/api/reports/goals', {
      method: 'POST',
      body: JSON.stringify({
        title,
        description: (E.goalDescription?.value || '').trim(),
        owner_user_id: ownerId,
        status: E.goalStatus?.value || 'active',
        target_value: Number(E.goalTarget?.value || 0),
        current_value: Number(E.goalCurrent?.value || 0),
        period_start: E.goalPeriodStart?.value || null,
        period_end: E.goalPeriodEnd?.value || null,
      }),
    });
    E.goalForm.reset();
    E.goalModal?.classList.add('hidden');
    toast('Цель создана');
    await loadReports();
  } catch (err) {
    toast(err.message || 'Не удалось создать цель', true);
  }
});

E.riskForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const title = (E.riskTitle?.value || '').trim();
    const taskId = Number(E.riskTask?.value || 0);
    const ownerId = Number(E.riskOwner?.value || 0);
    if (!title || !taskId || !ownerId) {
      toast('Заполните задачу, владельца и название риска', true);
      return;
    }
    await api('/api/reports/risks', {
      method: 'POST',
      body: JSON.stringify({
        task_id: taskId,
        title,
        description: (E.riskDescription?.value || '').trim(),
        probability: Number(E.riskProbability?.value || 3),
        impact: Number(E.riskImpact?.value || 3),
        owner_user_id: ownerId,
        response_deadline: E.riskDeadline?.value || null,
        status: E.riskStatus?.value || 'open',
      }),
    });
    E.riskForm.reset();
    E.riskModal?.classList.add('hidden');
    toast('Риск добавлен');
    await loadReports();
  } catch (err) {
    toast(err.message || 'Не удалось добавить риск', true);
  }
});

E.taskArchivedToggle?.addEventListener('click', async () => {
  state.showArchivedTasks = !state.showArchivedTasks;
  await loadTasks();
});

E.friendsRefresh?.addEventListener('click', async () => {
  await loadFriends();
  await refreshNavBadges();
});

E.docsSearch?.addEventListener('input', async (e) => {
  state.docsSearch = e.target.value || '';
  if (state.view === 'docs') {
    await loadDocs();
  }
});

E.friendsSearch?.addEventListener('input', async (e) => {
  state.friendsSearch = e.target.value || '';
  if (state.view === 'friends') {
    await loadFriends();
  }
});

E.orgHeadUnit?.addEventListener('change', async () => {
  const unitId = Number(E.orgHeadUnit.value || 0);
  if (!unitId) return;
  await loadOrgHeadCandidates(unitId);
});

E.orgHeadOpenModal?.addEventListener('click', async () => {
  if (state.user?.role !== 'admin') return;
  await loadOrgHeadAdminPanel();
  E.orgHeadAdmin?.classList.remove('hidden');
});

E.orgHeadCloseModal?.addEventListener('click', () => {
  E.orgHeadAdmin?.classList.add('hidden');
});

E.orgHeadAdmin?.addEventListener('click', (e) => {
  if (e.target === E.orgHeadAdmin) E.orgHeadAdmin.classList.add('hidden');
});

E.orgHeadRefresh?.addEventListener('click', async () => {
  await loadMetaOptions();
  await loadOrgHeadAdminPanel();
});

E.orgHeadAssign?.addEventListener('click', async () => {
  const unitId = Number(E.orgHeadUnit.value || 0);
  const newHeadId = Number(E.orgHeadUser.value || 0);
  if (!unitId || !newHeadId) {
    toast('Выберите подразделение и нового руководителя', true);
    return;
  }
  const previousHeadPosition = (E.orgHeadPrevPosition.value || '').trim();
  if (state.orgHeadCurrentHeadId && state.orgHeadCurrentHeadId !== newHeadId && !previousHeadPosition) {
    toast('Выберите новую должность для предыдущего руководителя', true);
    return;
  }
  await api(`/api/org/units/${unitId}/head`, {
    method: 'PATCH',
    body: JSON.stringify({
      new_head_user_id: newHeadId,
      previous_head_position: previousHeadPosition || null,
    }),
  });
  toast('Руководитель подразделения обновлен');
  await loadMetaOptions();
  await loadOrgStructure();
  if (state.user.role === 'admin') await loadUsers();
  E.orgHeadAdmin?.classList.add('hidden');
});

E.notificationsRefresh?.addEventListener('click', async () => {
  await loadNotifications();
  if (state.view === 'notifications') await loadNotificationsPage();
});

E.notificationsMarkRead?.addEventListener('click', async () => {
  await api('/api/notifications/read', { method: 'POST', body: JSON.stringify({ ids: null }) });
  await loadNotifications();
  if (state.view === 'notifications') await loadNotificationsPage();
  toast('Уведомления отмечены как прочитанные');
});

E.notificationsViewRefresh?.addEventListener('click', async () => {
  await loadNotificationsPage();
});

E.notificationsViewFilter?.addEventListener('change', async () => {
  state.notificationsViewFilter = E.notificationsViewFilter.value || 'all';
  if (state.view === 'notifications') await loadNotificationsPage();
});

E.notificationsViewMarkRead?.addEventListener('click', async () => {
  await api('/api/notifications/read', { method: 'POST', body: JSON.stringify({ ids: null }) });
  await loadNotifications();
  await loadNotificationsPage();
  toast('Уведомления отмечены как прочитанные');
});

bootstrap();
