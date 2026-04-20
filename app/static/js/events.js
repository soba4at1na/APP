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
      await api(`/api/wall/posts/${state.editingPostId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          title: E.postTitle.value,
          text: E.postText.value,
          is_published: E.postPublished.checked,
        }),
      });
      toast('Пост обновлен');
    } else {
      await api('/api/wall/posts', {
        method: 'POST',
        body: JSON.stringify({
          title: E.postTitle.value,
          text: E.postText.value,
          is_published: E.postPublished.checked,
        }),
      });
      toast('Пост добавлен');
    }
    resetPostEditor();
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
      await api(`/api/wall/posts/${state.editingProfilePostId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          title,
          text,
          is_published: true,
        }),
      });
      toast('Запись обновлена');
    } else {
      await api('/api/profile/posts', {
        method: 'POST',
        body: JSON.stringify({
          title,
          text,
        }),
      });
      toast('Запись добавлена в личную ленту');
    }
    resetProfilePostEditor();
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

E.profileForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const fullName = E.profileFullname.value.trim();
  if (!fullName) {
    toast('ФИО не может быть пустым', true);
    return;
  }
  if (fullName === state.profileFullNameInitial) return;
  await api('/api/profile/me', {
    method: 'PATCH',
    body: JSON.stringify({ full_name: fullName }),
  });
  toast('Профиль обновлен');
  const me = await api('/api/auth/me');
  state.user = me.user;
  initAuthView();
  await loadProfile();
});
E.profileFullname?.addEventListener('input', syncProfileSaveVisibility);

E.passwordForm.addEventListener('submit', async (e) => {
  e.preventDefault();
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
});

E.taskForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (E.taskDue.value && !isValidDueDateLocal(E.taskDue.value)) {
    toast('Проверь дату: год должен быть 4 цифры в диапазоне 2000-2099', true);
    return;
  }
  await api('/api/tasks', {
    method: 'POST',
    body: JSON.stringify({
      title: E.taskTitle.value,
      description: E.taskDescription.value,
      assigned_to: Number(E.taskAssignee.value),
      priority: E.taskPriority.value,
      due_date: E.taskDue.value ? new Date(E.taskDue.value).toISOString() : null,
    }),
  });
  E.taskForm.reset();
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
      due_date: E.taskRequestDue.value ? new Date(E.taskRequestDue.value).toISOString() : null,
    }),
  });
  E.taskRequestForm.reset();
  toast('Запрос отправлен администратору');
  await loadTaskRequests();
});

E.taskDue?.addEventListener('input', () => {
  if (!E.taskDue.value || isValidDueDateLocal(E.taskDue.value)) {
    E.taskDue.setCustomValidity('');
  } else {
    E.taskDue.setCustomValidity('Некорректная дата');
  }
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
  await loadDocs();
  await loadStats();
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
      position: E.userPosition.value,
      department: E.userDepartment.value,
      org_unit_id: Number(E.userOrgUnit.value) || null,
    }),
  });
  E.userForm.reset();
  await loadUsers();
  await loadStats();
  toast('Пользователь создан');
});

E.optionsOpen?.addEventListener('click', async () => {
  if (!state.user || state.user.role !== 'admin' || state.view !== 'users') return;
  if (!state.positions.length || !state.departments.length) await loadMetaOptions();
  renderOptionsModal();
  E.optionsModal.classList.remove('hidden');
});

E.optionsClose?.addEventListener('click', () => {
  closeTransientOverlays();
});

E.optionsModal?.addEventListener('click', (e) => {
  if (e.target === E.optionsModal) closeTransientOverlays();
});

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeTransientOverlays();
});

E.addPositionBtn?.addEventListener('click', async () => {
  const name = E.newPositionName.value.trim();
  if (!name) return;
  try {
    await api('/api/meta/positions', { method: 'POST', body: JSON.stringify({ name }) });
    E.newPositionName.value = '';
    await loadMetaOptions();
    renderOptionsModal();
    toast('Должность добавлена');
  } catch (e) {
    toast(e.message, true);
  }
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

E.usersFilterDepartment?.addEventListener('change', async () => {
  state.userFilters.department = E.usersFilterDepartment.value;
  await loadUsers();
});

E.usersFilterPosition?.addEventListener('change', async () => {
  state.userFilters.position = E.usersFilterPosition.value;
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

E.auditRefresh.addEventListener('click', async () => {
  await loadAudit();
  await refreshNavBadges();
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
    toast('Очистка попыток входа доступна только администратору', true);
    return;
  }
  await api('/api/security/attempts', { method: 'DELETE' });
  toast('Попытки входа очищены');
  await loadSecurity();
  await refreshNavBadges();
});

E.secFeedsUpdate?.addEventListener('click', async () => {
  if (state.user.role !== 'admin') return;
  await api('/api/security/threat-feeds/update', {
    method: 'POST',
    body: JSON.stringify({ include_remote: true }),
  });
  toast('Базы угроз обновлены');
  await loadSecurity();
});

E.secFeedsPreviewCve?.addEventListener('click', async () => {
  try {
    await previewThreatFeed('cve');
  } catch (e) {
    toast(e.message, true);
  }
});

E.secFeedsPreviewMitre?.addEventListener('click', async () => {
  try {
    await previewThreatFeed('mitre_attack');
  } catch (e) {
    toast(e.message, true);
  }
});

E.secFeedsPreviewBdu?.addEventListener('click', async () => {
  try {
    await previewThreatFeed('bdu_fstec');
  } catch (e) {
    toast(e.message, true);
  }
});

E.secBduImport?.addEventListener('click', async () => {
  const value = (E.secBduJson?.value || '').trim();
  if (!value) {
    toast('Вставьте JSON для локальной БДУ', true);
    return;
  }
  await api('/api/security/threat-feeds/bdu/import', {
    method: 'POST',
    body: JSON.stringify({ payload_json: value }),
  });
  toast('Локальная БДУ обновлена');
  E.secBduJson.value = '';
  await loadSecurity();
});

E.secIntegrityCheck?.addEventListener('click', async () => {
  await api('/api/security/integrity/check', { method: 'POST' });
  toast('Проверка целостности завершена');
  await loadSecurity();
});

E.secIntegrityRebuild?.addEventListener('click', async () => {
  if (!confirm('Пересоздать эталон целостности? Делайте это только после проверки исходников.')) return;
  await api('/api/security/integrity/rebuild', { method: 'POST' });
  toast('Эталон целостности пересоздан');
  await loadSecurity();
});

E.secAuditGenerate?.addEventListener('click', async () => {
  await api('/api/security/audit-report/generate', { method: 'POST' });
  toast('Отчет безопасности сформирован');
  await loadSecurity();
});

E.securitySessionsToggle?.addEventListener('click', async () => {
  state.securitySessionsExpanded = !state.securitySessionsExpanded;
  await loadSecurity();
});

E.taskFilterApply.addEventListener('click', async () => {
  state.taskFilterUser = state.user.role === 'admin' ? E.taskFilterUser.value : '';
  state.taskFilterStatus = E.taskFilterStatus.value;
  state.taskFilterPriority = E.taskFilterPriority.value;
  await loadTasks();
  await refreshNavBadges();
});

E.taskFilterReset.addEventListener('click', async () => {
  state.taskFilterUser = '';
  state.taskFilterStatus = '';
  state.taskFilterPriority = '';
  E.taskFilterUser.value = '';
  E.taskFilterStatus.value = '';
  E.taskFilterPriority.value = '';
  await loadTasks();
  await refreshNavBadges();
});

E.taskRequestFilterStatus?.addEventListener('change', async () => {
  state.taskRequestFilterStatus = E.taskRequestFilterStatus.value || '';
  if (state.view === 'task-requests') await loadTaskRequests();
});

E.taskRequestRefresh?.addEventListener('click', async () => {
  await loadTaskRequests();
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
});

E.notificationsRefresh?.addEventListener('click', async () => {
  await loadNotifications();
});

E.notificationsMarkRead?.addEventListener('click', async () => {
  await api('/api/notifications/read', { method: 'POST', body: JSON.stringify({ ids: null }) });
  await loadNotifications();
  toast('Уведомления отмечены как прочитанные');
});

bootstrap();
