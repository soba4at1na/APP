function resetPostEditor() {
  state.editingPostId = null;
  E.postTitle.value = '';
  E.postText.value = '';
  E.postPublished.checked = true;
  E.postSubmitBtn.textContent = 'Опубликовать';
  E.postCancelEdit.classList.add('hidden');
}

function openPostEditor(post) {
  state.editingPostId = post.id;
  E.postTitle.value = post.title || '';
  E.postText.value = post.text || '';
  E.postPublished.checked = !!post.is_published;
  E.postSubmitBtn.textContent = 'Сохранить изменения';
  E.postCancelEdit.classList.remove('hidden');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function resetProfilePostEditor() {
  state.editingProfilePostId = null;
  E.profilePostTitle.value = '';
  E.profilePostText.value = '';
  E.profilePostSubmitBtn.textContent = 'Опубликовать';
  E.profilePostCancelEdit.classList.add('hidden');
}

function openProfilePostEditor(post) {
  state.editingProfilePostId = post.id;
  E.profilePostTitle.value = post.title || '';
  E.profilePostText.value = post.text || '';
  E.profilePostSubmitBtn.textContent = 'Сохранить изменения';
  E.profilePostCancelEdit.classList.remove('hidden');
}

async function openPublicProfile(userId) {
  if (!Number.isFinite(Number(userId)) || Number(userId) <= 0) {
    toast('Профиль пользователя не найден', true);
    return;
  }
  let profileData;
  let postsData;
  try {
    [profileData, postsData] = await Promise.all([
      api(`/api/users/${userId}/public`),
      api(`/api/users/${userId}/posts`),
    ]);
  } catch (e) {
    toast(`Не удалось открыть профиль: ${e.message}`, true);
    return;
  }
  const p = profileData.profile;
  const status = p.friendship_status;
  const statusText = {
    self: 'Это ваш профиль',
    none: 'Вы не в друзьях',
    outgoing: 'Заявка отправлена и ждет подтверждения',
    incoming: 'Этот пользователь отправил вам заявку в друзья',
    friend: 'Вы в друзьях',
  };
  const canSend = status === 'none';
  const canRemove = status === 'friend';
  const hireText = p.hire_date
    ? `Принят в компанию: ${formatDateOnly(`${p.hire_date}T00:00:00`)}`
    : 'Дата приема не указана';
  const orgText = p.org_unit_id
    ? `Подразделение: ${orgUnitLinkHtml(p.org_unit_id, p.org_unit_name || 'Подразделение')}`
    : 'Подразделение не указано';
  E.publicProfileCard.innerHTML = `
    <div class="user">
      <strong>${userLinkHtml(p.id, p.full_name, p.username)}</strong>
      <div>${roleLabel(p.role || 'employee')}${p.department ? ` • ${esc(departmentLabel(p.department))}` : ''}</div>
      <div>${esc(p.bio || 'О себе ничего не указано')}</div>
      <small>${orgText}</small>
      <small>${hireText}</small>
      <small>${statusText[status] || ''}</small>
      <div class="row">
        ${canSend ? '<button data-friend-send>Отправить заявку в друзья</button>' : ''}
        ${canRemove ? '<button data-friend-remove>Удалить из друзей</button>' : ''}
        ${status === 'incoming' ? '<button data-open-friends class="ghost">Открыть заявки</button>' : ''}
      </div>
    </div>
    <div class="stack">
      <h3>Личная лента</h3>
      <div id="public-profile-feed" class="stack"></div>
    </div>
  `;
  bindProfileLinks(E.publicProfileCard);
  bindOrgLinks(E.publicProfileCard);

  E.publicProfileCard.querySelector('[data-open-friends]')?.addEventListener('click', async () => {
    await setView('friends');
  });

  E.publicProfileCard.querySelector('[data-friend-remove]')?.addEventListener('click', async () => {
    try {
      await api(`/api/friends/${p.id}`, { method: 'DELETE' });
      toast('Удален из друзей');
      await loadFriends();
      await openPublicProfile(p.id);
    } catch (e) {
      toast(e.message, true);
    }
  });

  E.publicProfileCard.querySelector('[data-friend-send]')?.addEventListener('click', async () => {
    try {
      await api(`/api/friends/${p.id}`, { method: 'POST' });
      toast('Заявка отправлена');
      await loadFriends();
      await openPublicProfile(p.id);
    } catch (e) {
      toast(e.message, true);
    }
  });

  const feed = E.publicProfileCard.querySelector('#public-profile-feed');
  if (!postsData.items.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'У пользователя пока нет публикаций.';
    feed.appendChild(empty);
  } else {
    postsData.items.forEach((post) => feed.appendChild(postNode(post, async () => openPublicProfile(userId))));
  }

  await setView('public-profile');
}

function refreshOrgNodeActive() {
  E.orgTree?.querySelectorAll('[data-node-unit-id]').forEach((node) => {
    const nodeId = Number(node.getAttribute('data-node-unit-id'));
    node.classList.toggle('active', Number.isFinite(nodeId) && nodeId === Number(state.currentOrgUnitId));
  });
}

function renderOrgBranch(unit, byParent) {
  const li = document.createElement('li');
  li.className = 'org-item';
  li.innerHTML = `
    <div class="org-node" data-node-unit-id="${unit.id}">
      <strong>${orgUnitLinkHtml(unit.id, unit.name)}</strong>
      <small>Руководитель: ${unit.head_user_id ? userLinkHtml(unit.head_user_id, unit.head_name || 'Не указан', unit.head_username || '') : 'не назначен'}</small>
      <small>Сотрудников: ${Number(unit.members_count || 0)}</small>
    </div>
  `;
  bindProfileLinks(li);
  bindOrgLinks(li);
  const children = byParent.get(unit.id) || [];
  if (children.length) {
    const ul = document.createElement('ul');
    ul.className = 'org-level';
    children.forEach((child) => ul.appendChild(renderOrgBranch(child, byParent)));
    li.appendChild(ul);
  }
  return li;
}

async function loadOrgUnitDetails(unitId) {
  const idNum = Number(unitId);
  if (!Number.isFinite(idNum) || idNum <= 0) {
    E.orgUnitDetails.innerHTML = '<div class="hint">Подразделение не выбрано.</div>';
    return;
  }
  const data = await api(`/api/org/units/${idNum}`);
  state.currentOrgUnitId = idNum;
  refreshOrgNodeActive();

  const unit = data.unit || {};
  const chain = Array.isArray(data.chain) ? data.chain : [];
  const members = Array.isArray(data.members) ? data.members : [];
  const children = Array.isArray(data.children) ? data.children : [];
  const chainHtml = chain.length
    ? chain.map((x) => orgUnitLinkHtml(x.id, x.name)).join(' / ')
    : esc(unit.name || '');
  const headHtml = unit.head_user_id
    ? `${userLinkHtml(unit.head_user_id, unit.head_name || 'Не указан', unit.head_username || '')}`
    : 'Руководитель не назначен';

  const childrenHtml = children.length
    ? children.map((x) => `
      <div class="task">
        <strong>${orgUnitLinkHtml(x.id, x.name)}</strong>
        <div><small>Руководитель: ${x.head_user_id ? userLinkHtml(x.head_user_id, x.head_name || 'Не указан', x.head_username || '') : 'не назначен'}</small></div>
        <div><small>Сотрудников: ${Number(x.members_count || 0)}</small></div>
      </div>
    `).join('')
    : '<div class="hint">Нет подчиненных подразделений.</div>';

  const membersHtml = members.length
    ? members.map((m) => `
      <div class="user">
        <strong>${userLinkHtml(m.id, m.full_name, m.username)}</strong>
        <div>${m.is_head ? 'Начальник подразделения' : roleLabel(m.role || 'employee')}${m.department ? ` • ${esc(departmentLabel(m.department))}` : ''}</div>
        <small>${m.is_head ? 'Руководитель подразделения' : 'Участник подразделения'}</small>
      </div>
    `).join('')
    : '<div class="hint">В подразделении пока нет активных сотрудников.</div>';

  E.orgUnitDetails.innerHTML = `
    <div class="user">
      <h3>${esc(unit.name || 'Подразделение')}</h3>
      <div><small>Цепочка подчинения: ${chainHtml}</small></div>
      <div><small>${headHtml}</small></div>
      ${unit.parent_id ? `<div><small>Вышестоящее подразделение: ${orgUnitLinkHtml(unit.parent_id, unit.parent_name || 'Не указано')}</small></div>` : ''}
    </div>
    <div class="stack">
      <h3>Подчиненные подразделения</h3>
      ${childrenHtml}
    </div>
    <div class="stack">
      <h3>Состав подразделения</h3>
      ${membersHtml}
    </div>
  `;
  bindProfileLinks(E.orgUnitDetails);
  bindOrgLinks(E.orgUnitDetails);
}

async function loadOrgHeadCandidates(unitId) {
  const idNum = Number(unitId);
  if (!Number.isFinite(idNum) || idNum <= 0) return;
  const data = await api(`/api/org/units/${idNum}/head-options`);
  state.orgHeadUnitId = idNum;
  state.orgHeadCurrentHeadId = Number(data.unit?.head_user_id || 0);

  E.orgHeadCurrent.textContent = data.unit?.head_user_id
    ? `Текущий руководитель: ${data.unit.head_name} (@${data.unit.head_username})`
    : 'Текущий руководитель не назначен';

  E.orgHeadUser.innerHTML = '';
  (data.candidates || []).forEach((u) => {
    const opt = document.createElement('option');
    opt.value = u.id;
    const suffix = u.is_in_unit ? '' : ` • сейчас в: ${u.org_unit_name || 'без подразделения'}`;
    opt.textContent = `${u.full_name} (@${u.username})${suffix}`;
    if (Number(u.id) === state.orgHeadCurrentHeadId) opt.selected = true;
    E.orgHeadUser.appendChild(opt);
  });
  if (!(data.candidates || []).length) {
    const opt = document.createElement('option');
    opt.value = '';
    opt.textContent = 'Нет доступных кандидатов';
    E.orgHeadUser.appendChild(opt);
  }

  E.orgHeadPrevPosition.innerHTML = '<option value="">Новая должность для прежнего руководителя</option>';
  (data.positions || []).forEach((p) => {
    const opt = document.createElement('option');
    opt.value = p;
    opt.textContent = p;
    E.orgHeadPrevPosition.appendChild(opt);
  });
}

async function loadOrgHeadAdminPanel() {
  if (!E.orgHeadAdmin) return;
  if (state.user.role !== 'admin') {
    E.orgHeadAdmin.classList.add('hidden');
    return;
  }
  E.orgHeadAdmin.classList.remove('hidden');
  if (!state.orgUnits.length) await loadMetaOptions();

  const currentValue = Number(E.orgHeadUnit.value || state.currentOrgUnitId || state.orgHeadUnitId || 0);
  E.orgHeadUnit.innerHTML = '';
  (state.orgUnits || []).forEach((u) => {
    const opt = document.createElement('option');
    opt.value = u.id;
    opt.textContent = u.name;
    if (Number(u.id) === currentValue) opt.selected = true;
    E.orgHeadUnit.appendChild(opt);
  });

  const unitId = Number(E.orgHeadUnit.value || currentValue || (state.orgUnits[0]?.id || 0));
  if (unitId > 0) await loadOrgHeadCandidates(unitId);
}

async function loadOrgStructure() {
  const data = await api('/api/org/structure');
  const items = Array.isArray(data.items) ? data.items : [];
  E.orgTree.innerHTML = '';
  E.orgUnitDetails.innerHTML = '';
  if (!items.length) {
    E.orgTree.innerHTML = '<div class="hint">Структура подразделений пока не заполнена.</div>';
    return;
  }

  const byId = new Map(items.map((x) => [Number(x.id), x]));
  const byParent = new Map();
  items.forEach((x) => {
    const parentId = Number(x.parent_id || 0);
    if (!byParent.has(parentId)) byParent.set(parentId, []);
    byParent.get(parentId).push(x);
  });
  byParent.forEach((list) => list.sort((a, b) => String(a.name || '').localeCompare(String(b.name || ''), 'ru')));

  const roots = items.filter((x) => !x.parent_id || !byId.has(Number(x.parent_id)));
  const rootList = document.createElement('ul');
  rootList.className = 'org-level';
  roots.forEach((root) => rootList.appendChild(renderOrgBranch(root, byParent)));
  E.orgTree.appendChild(rootList);
  refreshOrgNodeActive();

  if (!state.currentOrgUnitId || !byId.has(Number(state.currentOrgUnitId))) {
    state.currentOrgUnitId = Number((roots[0] || items[0]).id);
  }
  if (state.currentOrgUnitId) {
    await loadOrgUnitDetails(state.currentOrgUnitId);
  }
  await loadOrgHeadAdminPanel();
}

async function openOrgUnit(unitId) {
  const idNum = Number(unitId);
  if (!Number.isFinite(idNum) || idNum <= 0) {
    toast('Подразделение не найдено', true);
    return;
  }
  state.currentOrgUnitId = idNum;
  if (state.view !== 'org') {
    await setView('org');
    return;
  }
  await loadOrgUnitDetails(idNum);
}

function postNode(post, onChanged = loadWall) {
  const el = document.createElement('div');
  el.className = 'post';
  const moderationControls = post.can_moderate
    ? `<button data-mod-toggle class="ghost">${post.is_published ? 'Скрыть (модерация)' : 'Вернуть на стену'}</button><button data-mod-del class="ghost">Удалить (модерация)</button>`
    : '';
  el.innerHTML = `
    <div class="meta">
      ${userLinkHtml(post.author_id, post.author_name, post.author_username)}
      • ${formatDateTime(post.created_at)} ${state.user.role === 'admin' ? `• ${post.is_published ? 'опубликовано' : 'черновик'}` : ''}
    </div>
    ${post.title ? `<div class="post-title">${esc(post.title)}</div>` : ''}
    <div class="text">${esc(post.text)}</div>
    <div class="row">
      <button data-like>${post.viewer_liked ? 'Убрать лайк' : 'Лайк'} (${post.likes_count})</button>
      <button data-comments class="ghost">Комментарии (${post.comments_count})</button>
      ${post.can_edit ? '<button data-edit class="ghost">Редактировать</button><button data-del class="ghost">Удалить</button>' : ''}
      ${state.user.role === 'admin' && post.can_edit ? `<button data-toggle-publish class="ghost">${post.is_published ? 'В черновик' : 'Опубликовать'}</button>` : ''}
      ${moderationControls}
    </div>
    <div data-comments-wrap class="hidden"></div>
  `;
  bindProfileLinks(el);

  el.querySelector('[data-like]')?.addEventListener('click', async () => {
    try {
      await api(`/api/wall/posts/${post.id}/like`, { method: 'POST' });
      await onChanged();
    } catch (e) {
      toast(e.message, true);
    }
  });

  el.querySelector('[data-comments]')?.addEventListener('click', async () => {
    const wrap = el.querySelector('[data-comments-wrap]');
    if (!wrap.classList.contains('hidden')) {
      wrap.classList.add('hidden');
      return;
    }
    const data = await api(`/api/wall/posts/${post.id}/comments`);
    wrap.classList.remove('hidden');
    wrap.innerHTML = `
      <div class="form-col">
        <input data-new-comment placeholder="Комментарий" />
        <button data-send-comment>Отправить</button>
      </div>
      <div data-comments-list></div>
    `;
    const list = wrap.querySelector('[data-comments-list]');
    data.items.forEach((c) => {
      const ce = document.createElement('div');
      ce.className = 'comment';
      ce.innerHTML = `
        ${userLinkHtml(c.author_id, c.author_name)}:
        ${esc(c.text)}
        <small>${formatDateTime(c.created_at)}</small>
        ${c.can_delete ? '<button data-cdel class="ghost">Удалить</button>' : ''}
      `;
      bindProfileLinks(ce);
      ce.querySelector('[data-cdel]')?.addEventListener('click', async () => {
        await api(`/api/wall/comments/${c.id}`, { method: 'DELETE' });
        await onChanged();
      });
      list.appendChild(ce);
    });

    wrap.querySelector('[data-send-comment]')?.addEventListener('click', async () => {
      const val = wrap.querySelector('[data-new-comment]').value.trim();
      if (!val) return;
      await api(`/api/wall/posts/${post.id}/comments`, {
        method: 'POST',
        body: JSON.stringify({ text: val }),
      });
      await onChanged();
    });
  });

  el.querySelector('[data-edit]')?.addEventListener('click', async () => {
    if (state.user.role === 'admin') {
      if (E.postForm.classList.contains('hidden')) await setView('wall');
      openPostEditor(post);
      return;
    }
    if (Number(post.author_id) === Number(state.user.id)) {
      if (E.profilePostForm.classList.contains('hidden')) await setView('profile');
      openProfilePostEditor(post);
      return;
    }
  });

  el.querySelector('[data-toggle-publish]')?.addEventListener('click', async () => {
    await api(`/api/wall/posts/${post.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        title: post.title || '',
        text: post.text,
        is_published: !post.is_published,
      }),
    });
    toast(!post.is_published ? 'Пост опубликован' : 'Пост переведен в черновики');
    await onChanged();
  });

  el.querySelector('[data-del]')?.addEventListener('click', async () => {
    if (!confirm('Удалить пост?')) return;
    await api(`/api/wall/posts/${post.id}`, { method: 'DELETE' });
    if (state.editingPostId === post.id) resetPostEditor();
    await onChanged();
  });
  el.querySelector('[data-mod-toggle]')?.addEventListener('click', async () => {
    const reason = prompt(post.is_published ? 'Причина скрытия поста:' : 'Причина возврата поста на стену:');
    if (reason == null) return;
    const comment = reason.trim();
    if (comment.length < 3) {
      toast('Укажите осмысленный комментарий модерации (минимум 3 символа)', true);
      return;
    }
    await api(`/api/wall/posts/${post.id}/moderate`, {
      method: 'POST',
      body: JSON.stringify({
        action: post.is_published ? 'hide' : 'unhide',
        comment,
      }),
    });
    toast(post.is_published ? 'Пост скрыт модератором' : 'Пост возвращен на стену');
    await onChanged();
  });
  el.querySelector('[data-mod-del]')?.addEventListener('click', async () => {
    if (!confirm('Удалить пост модерацией? Действие необратимо.')) return;
    const reason = prompt('Причина удаления поста:');
    if (reason == null) return;
    const comment = reason.trim();
    if (comment.length < 3) {
      toast('Укажите осмысленный комментарий модерации (минимум 3 символа)', true);
      return;
    }
    await api(`/api/wall/posts/${post.id}/moderate`, {
      method: 'POST',
      body: JSON.stringify({ action: 'delete', comment }),
    });
    toast('Пост удален модератором');
    await onChanged();
  });

  return el;
}

async function loadWall() {
  const data = await api(`/api/wall/posts?search=${encodeURIComponent(state.search)}`);
  E.postList.innerHTML = '';
  data.items.forEach((p) => E.postList.appendChild(postNode(p)));
}

async function loadMyProfilePosts() {
  E.profilePostList.innerHTML = '';
  if (state.user.role === 'admin') return;
  const data = await api(`/api/users/${state.user.id}/posts`);
  if (!data.items.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'У вас пока нет публикаций в личной ленте.';
    E.profilePostList.appendChild(empty);
    return;
  }
  data.items.forEach((post) => {
    E.profilePostList.appendChild(postNode(post, async () => {
      await loadMyProfilePosts();
      await loadWall();
      await loadStats();
    }));
  });
}

async function loadProfile() {
  const data = await api('/api/profile/me');
  if (!state.orgUnits.length) await loadMetaOptions();
  E.profileFullname.value = data.profile.full_name || '';
  state.profileFullNameInitial = (data.profile.full_name || '').trim();
  E.profileBio.value = data.profile.bio || '';
  state.profileBioInitial = (data.profile.bio || '').trim();
  E.profileRoleInfo.textContent = `Роль: ${roleLabel(data.profile.role)}`;
  E.profileWorkInfo.textContent = `Подразделение: ${departmentLabel(data.profile.department || 'не указано')}`;
  const hireDateText = data.profile.hire_date ? formatDateOnly(`${data.profile.hire_date}T00:00:00`) : 'не указана';
  E.profileHr.textContent = `Кадровая: принят(а) ${hireDateText}`;
  const orgId = Number(data.profile.org_unit_id || 0);
  const orgName = data.profile.org_unit_name
    || state.orgUnits.find((u) => Number(u.id) === orgId)?.name
    || '';
  E.profileOrgLink.innerHTML = orgId > 0
    ? `Подразделение: ${orgUnitLinkHtml(orgId, orgName || 'Подразделение')}`
    : 'Подразделение не указано';
  bindOrgLinks(E.profileOrgLink);
  syncProfileSaveVisibility();
  if (state.user.role === 'admin') {
    E.profilePostsBlock.classList.add('hidden');
  } else {
    E.profilePostsBlock.classList.remove('hidden');
    resetProfilePostEditor();
    await loadMyProfilePosts();
  }
}

async function loadStats() {
  const data = await api('/api/dashboard/stats');
  E.stats.innerHTML = '';
  const div = document.createElement('div');
  div.className = 'task';
  const left = state.user.role === 'admin' ? data.tasks_open : data.my_tasks ?? data.tasks_open;
  div.textContent = `Текущих задач осталось: ${left}`;
  E.stats.appendChild(div);
}

function notificationNode(item) {
  const div = document.createElement('div');
  div.className = 'task';
  const created = item.created_at ? formatDateTime(item.created_at) : '';
  const status = item.is_read ? 'прочитано' : 'новое';
  div.innerHTML = `
    <strong>${esc(item.title || 'Уведомление')}</strong>
    <div>${esc(item.message || '')}</div>
    <small>${esc(created)} • ${esc(status)}</small>
  `;
  return div;
}

function renderNotificationsList(target, items, emptyText, limit = 0) {
  if (!target) return;
  target.innerHTML = '';
  const list = limit > 0 ? items.slice(0, limit) : items;
  if (!list.length) {
    target.innerHTML = `<div class="hint">${esc(emptyText)}</div>`;
    return;
  }
  list.forEach((it) => target.appendChild(notificationNode(it)));
}

async function loadNotifications() {
  if (!state.user) return;
  const data = await api('/api/notifications?unread_only=true');
  state.notifications = data.items || [];
  state.notificationsUnread = Number(data.unread || state.notifications.length || 0);
  state.badges.notifications = state.notificationsUnread;
  renderNav();
  renderNotificationsList(E.notificationsList, state.notifications, 'Непрочитанных уведомлений нет.', 8);
  E.notificationsMarkRead.classList.toggle('hidden', state.notificationsUnread <= 0);
}

async function loadNotificationsPage() {
  if (!state.user) return;
  E.notificationsViewFilter.value = state.notificationsViewFilter;
  const unreadOnly = state.notificationsViewFilter === 'unread';
  const data = await api(`/api/notifications?unread_only=${unreadOnly ? 'true' : 'false'}`);
  const items = data.items || [];
  state.notificationsUnread = Number(data.unread || 0);
  state.badges.notifications = state.notificationsUnread;
  renderNav();
  const emptyText = unreadOnly
    ? 'Непрочитанных уведомлений нет.'
    : 'История уведомлений пока пуста.';
  renderNotificationsList(E.notificationsViewList, items, emptyText, 0);
  E.notificationsViewMarkRead.classList.toggle('hidden', state.notificationsUnread <= 0);
}

function taskHistoryItemNode(item) {
  const node = document.createElement('div');
  node.className = 'task-history-item';
  const created = item.created_at ? formatDateTime(item.created_at) : '';
  const actor = item.changed_by
    ? userLinkHtml(item.changed_by, item.actor_name || `Пользователь #${item.changed_by}`, item.actor_username || '')
    : 'Система';
  const statusTrail = item.to_status
    ? `<span>${statusLabel(item.from_status || 'new')} → ${statusLabel(item.to_status)}</span>`
    : '';
  const note = item.comment ? `<div>${esc(item.comment)}</div>` : '';
  node.innerHTML = `
    <div class="task-history-meta">
      <strong>${esc(taskEventLabel(item.event_type))}</strong>
      <small>${esc(created)}</small>
    </div>
    <div><small>Кто: ${actor}</small></div>
    ${statusTrail ? `<div><small>${statusTrail}</small></div>` : ''}
    ${note}
  `;
  bindProfileLinks(node);
  return node;
}

async function loadTaskHistory(taskId) {
  const key = String(taskId);
  if (state.taskHistoryCache[key]) return state.taskHistoryCache[key];
  const data = await api(`/api/tasks/${taskId}/history`);
  const items = data.items || [];
  state.taskHistoryCache[key] = items;
  return items;
}

function taskNode(t) {
  const div = document.createElement('div');
  div.className = 'task';
  const isEmployeeEditor = t.can_edit && state.user.role !== 'admin';
  const isAdminEditor = t.can_edit && state.user.role === 'admin';
  const employeeCurrentState = ['in_progress', 'pending_review'].includes(t.status)
    ? ''
    : `<option value="${esc(t.status)}" selected disabled>${statusLabel(t.status)}</option>`;
  const employeeControls = isEmployeeEditor
    ? `
      <div class="form-col max-500">
        <select data-status>
          ${employeeCurrentState}
          <option value="in_progress" ${t.status === 'in_progress' ? 'selected' : ''}>${statusLabel('in_progress')}</option>
          <option value="pending_review" ${t.status === 'pending_review' ? 'selected' : ''}>${statusLabel('pending_review')}</option>
        </select>
        <textarea data-executor-comment placeholder="Комментарий о выполнении (обязателен при отправке на проверку)">${esc(t.executor_comment || '')}</textarea>
        <button data-save class="hidden">Сохранить</button>
      </div>
    `
    : '';

  const adminControls = isAdminEditor
    ? `
      <select data-status>
        <option value="new" ${t.status === 'new' ? 'selected' : ''}>${statusLabel('new')}</option>
        <option value="overdue" ${t.status === 'overdue' ? 'selected' : ''}>${statusLabel('overdue')}</option>
        <option value="in_progress" ${t.status === 'in_progress' ? 'selected' : ''}>${statusLabel('in_progress')}</option>
        <option value="pending_review" ${t.status === 'pending_review' ? 'selected' : ''}>${statusLabel('pending_review')}</option>
        <option value="rework" ${t.status === 'rework' ? 'selected' : ''}>${statusLabel('rework')}</option>
        <option value="archived" ${t.status === 'archived' ? 'selected' : ''}>${statusLabel('archived')}</option>
      </select>
      <button data-save class="ghost hidden">Сохранить</button>
    `
    : '';

  const reviewerLine = t.reviewer_name
    ? `<div><small>Проверил: ${userLinkHtml(t.reviewer_id, t.reviewer_name)}</small></div>`
    : '';
  div.innerHTML = `
    <strong>${esc(t.title)}</strong>
    <div>${esc(t.description)}</div>
    <small>Исполнитель: ${userLinkHtml(t.assigned_to, t.assigned_name)} | Приоритет: ${priorityLabel(t.priority)} | Статус: ${statusLabel(t.status)}</small>
    <div><small>Поставил задачу: ${userLinkHtml(t.creator_id, t.creator_name)}</small></div>
    ${reviewerLine}
    ${t.executor_comment ? `<div><small>Отчет исполнителя: ${esc(t.executor_comment)}</small></div>` : ''}
    ${t.review_comment ? `<div><small>Комментарий администратора: ${esc(t.review_comment)}</small></div>` : ''}
    <div class="row">
      ${employeeControls}
      ${adminControls}
      ${t.can_review ? '<button data-approve>Подтвердить</button><button data-rework class="ghost">На доработку</button>' : ''}
      ${state.user.role === 'admin' ? '<button data-del class="ghost">Удалить</button>' : ''}
      <button data-history-toggle class="ghost">История</button>
    </div>
    <div data-history class="task-history hidden"></div>
  `;
  bindProfileLinks(div);
  const statusSelect = div.querySelector('[data-status]');
  const executorCommentInput = div.querySelector('[data-executor-comment]');
  const saveBtn = div.querySelector('[data-save]');
  const initialStatus = statusSelect?.value || '';
  const initialExecutorComment = (executorCommentInput?.value || '').trim();

  const syncTaskSaveVisibility = () => {
    if (!saveBtn || !statusSelect) return;
    const statusChanged = statusSelect.value !== initialStatus;
    const commentChanged = executorCommentInput
      ? executorCommentInput.value.trim() !== initialExecutorComment
      : false;
    saveBtn.classList.toggle('hidden', !(statusChanged || commentChanged));
  };

  statusSelect?.addEventListener('change', syncTaskSaveVisibility);
  executorCommentInput?.addEventListener('input', syncTaskSaveVisibility);
  syncTaskSaveVisibility();

  div.querySelector('[data-save]')?.addEventListener('click', async () => {
    const status = statusSelect?.value;
    const payload = { status };
    if (executorCommentInput) {
      payload.executor_comment = executorCommentInput.value.trim();
      if (status === 'pending_review' && !payload.executor_comment) {
        toast('Добавьте комментарий о выполненной работе перед отправкой на проверку', true);
        return;
      }
    }
    await api(`/api/tasks/${t.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-del]')?.addEventListener('click', async () => {
    if (!confirm('Удалить задачу?')) return;
    await api(`/api/tasks/${t.id}`, { method: 'DELETE' });
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-approve]')?.addEventListener('click', async () => {
    await api(`/api/tasks/${t.id}/review`, {
      method: 'POST',
      body: JSON.stringify({ approve: true, comment: 'Подтверждено администратором' }),
    });
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-rework]')?.addEventListener('click', async () => {
    const comment = prompt('Комментарий для доработки');
    if (!comment) return;
    await api(`/api/tasks/${t.id}/review`, { method: 'POST', body: JSON.stringify({ approve: false, comment }) });
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-history-toggle]')?.addEventListener('click', async () => {
    const historyWrap = div.querySelector('[data-history]');
    const toggleBtn = div.querySelector('[data-history-toggle]');
    if (!historyWrap || !toggleBtn) return;
    const isHidden = historyWrap.classList.contains('hidden');
    if (!isHidden) {
      historyWrap.classList.add('hidden');
      toggleBtn.textContent = 'История';
      return;
    }
    toggleBtn.disabled = true;
    historyWrap.classList.remove('hidden');
    historyWrap.innerHTML = '<div class="hint">Загрузка истории...</div>';
    try {
      const historyItems = await loadTaskHistory(t.id);
      historyWrap.innerHTML = '';
      if (!historyItems.length) {
        historyWrap.innerHTML = '<div class="hint">История по задаче пока пустая.</div>';
      } else {
        historyItems.forEach((item) => historyWrap.appendChild(taskHistoryItemNode(item)));
      }
      toggleBtn.textContent = 'Скрыть историю';
    } catch (err) {
      historyWrap.innerHTML = `<div class="hint">${esc(err.message || 'Не удалось загрузить историю')}</div>`;
    } finally {
      toggleBtn.disabled = false;
    }
  });
  return div;
}

async function loadTasks() {
  const params = new URLSearchParams();
  if (state.taskFilterUser) params.set('assigned_to', state.taskFilterUser);
  if (state.taskFilterStatus) params.set('status', state.taskFilterStatus);
  if (state.taskFilterPriority) params.set('priority', state.taskFilterPriority);
  const data = await api(`/api/tasks${params.toString() ? `?${params.toString()}` : ''}`);
  state.taskHistoryCache = {};
  E.taskList.innerHTML = '';
  const visibleItems = state.user.role === 'admin' && !state.showArchivedTasks
    ? data.items.filter((t) => t.status !== 'archived')
    : data.items;
  if (!visibleItems.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = state.showArchivedTasks ? 'Задач не найдено.' : 'Активных задач не найдено.';
    E.taskList.appendChild(empty);
  } else {
    visibleItems.forEach((t) => E.taskList.appendChild(taskNode(t)));
  }
  if (E.taskArchivedToggle) {
    E.taskArchivedToggle.classList.toggle('hidden', state.user.role !== 'admin');
    E.taskArchivedToggle.textContent = state.showArchivedTasks ? 'Скрыть архив' : 'Показать архив';
  }
  await refreshNavBadges();
}

function taskRequestNode(r) {
  const div = document.createElement('div');
  div.className = 'task';
  const dueText = r.due_date ? formatDateTime(r.due_date) : 'не указан';
  const decisionBlock = r.decision_comment
    ? `<div><small>Комментарий решения: ${esc(r.decision_comment)}</small></div>`
    : '';
  const reviewerLine = r.decider_name
    ? `<div><small>Решение принял: ${userLinkHtml(r.decided_by, r.decider_name, r.decider_username)} ${r.decided_at ? `(${formatDateTime(r.decided_at)})` : ''}</small></div>`
    : '';
  const controls = r.can_review
    ? '<button data-approve>Подтвердить</button><button data-reject class="ghost">Отклонить</button>'
    : '';
  div.innerHTML = `
    <strong>${esc(r.title)}</strong>
    <div>${esc(r.description)}</div>
    <small>Инициатор: ${userLinkHtml(r.requester_id, r.requester_name, r.requester_username)} | Исполнитель: ${userLinkHtml(r.target_user_id, r.target_name, r.target_username)}</small>
    <div><small>Приоритет: ${priorityLabel(r.priority)} | Статус: ${taskRequestStatusLabel(r.status)} | Дедлайн: ${esc(dueText)}</small></div>
    ${reviewerLine}
    ${decisionBlock}
    <div class="row">${controls}</div>
  `;
  bindProfileLinks(div);
  div.querySelector('[data-approve]')?.addEventListener('click', async () => {
    await api(`/api/task-requests/${r.id}/review`, {
      method: 'POST',
      body: JSON.stringify({ approve: true, comment: 'Подтверждено администратором' }),
    });
    toast('Запрос подтвержден, задача создана');
    await loadTaskRequests();
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-reject]')?.addEventListener('click', async () => {
    const comment = prompt('Комментарий причины отклонения');
    if (!comment || !comment.trim()) return;
    await api(`/api/task-requests/${r.id}/review`, {
      method: 'POST',
      body: JSON.stringify({ approve: false, comment: comment.trim() }),
    });
    toast('Запрос отклонен');
    await loadTaskRequests();
    await loadStats();
  });
  return div;
}

async function loadTaskRequests() {
  E.taskRequestList.innerHTML = '';
  E.taskRequestFilterStatus.value = state.taskRequestFilterStatus || '';

  if (state.user.role === 'admin') {
    E.taskRequestForm.classList.add('hidden');
  } else {
    const manageable = await api('/api/tasks/manageable-users');
    if (!manageable.is_org_head) {
      E.taskRequestForm.classList.add('hidden');
    } else {
      E.taskRequestForm.classList.remove('hidden');
      E.taskRequestTarget.innerHTML = '';
      const items = manageable.items || [];
      items.forEach((u) => {
        const option = document.createElement('option');
        option.value = u.id;
        option.textContent = `${u.full_name} (@${u.username})`;
        E.taskRequestTarget.appendChild(option);
      });
      if (!items.length) {
        const option = document.createElement('option');
        option.value = '';
        option.textContent = 'Нет доступных подчиненных';
        E.taskRequestTarget.appendChild(option);
      }
    }
  }

  const params = new URLSearchParams();
  if (state.taskRequestFilterStatus) params.set('status', state.taskRequestFilterStatus);
  const data = await api(`/api/task-requests${params.toString() ? `?${params.toString()}` : ''}`);
  const items = data.items || [];
  if (!items.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'Запросов по текущим условиям нет.';
    E.taskRequestList.appendChild(empty);
  } else {
    items.forEach((r) => E.taskRequestList.appendChild(taskRequestNode(r)));
  }
  await refreshNavBadges();
}

async function loadDocs() {
  const data = await api('/api/documents');
  E.docsSearch.value = state.docsSearch;
  const q = state.docsSearch.trim().toLowerCase();
  const items = q
    ? (data.items || []).filter((d) => [
      d.title,
      d.description,
      d.url,
      d.author_name,
      d.file_name,
    ].join(' ').toLowerCase().includes(q))
    : (data.items || []);
  E.docList.innerHTML = '';
  if (!items.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'Поиск не дал результатов по документам.';
    E.docList.appendChild(empty);
    return;
  }
  items.forEach((d) => {
    const div = document.createElement('div');
    div.className = 'doc';
    const targetLabel = d.storage_type === 'file' ? (d.file_name || 'Файл') : d.url;
    const secondary = d.storage_type === 'file'
      ? `<small>Хранится в системе, размер: ${Math.ceil((d.file_size || 0) / 1024)} КБ</small>`
      : '<small>Внешняя ссылка</small>';
    div.innerHTML = `
      <strong>${esc(d.title)}</strong>
      <div>${esc(d.description || '')}</div>
      <a href="${esc(d.url)}" target="_blank">${esc(targetLabel)}</a>
      <div>${secondary}</div>
      <div><small>Автор: ${userLinkHtml(d.author_id, d.author_name)}</small></div>
      ${state.user.role === 'admin' ? '<button data-del class="ghost">Удалить</button>' : ''}
    `;
    bindProfileLinks(div);
    div.querySelector('[data-del]')?.addEventListener('click', async () => {
      await api(`/api/documents/${d.id}`, { method: 'DELETE' });
      await loadDocs();
      await loadStats();
    });
    E.docList.appendChild(div);
  });
}

function userNode(u) {
  const div = document.createElement('div');
  const orgOptions = state.orgUnits.map((x) => `<option value="${Number(x.id)}" ${Number(u.org_unit_id) === Number(x.id) ? 'selected' : ''}>${esc(x.name)}</option>`).join('');
  const hireDateValue = (u.hire_date || '').slice(0, 10);
  div.className = 'user';
  div.innerHTML = `
    <strong>${userLinkHtml(u.id, u.full_name, u.username)}</strong>
    <div>${roleLabel(u.role || 'employee')}</div>
    <small>Подразделение: ${u.org_unit_id ? orgUnitLinkHtml(u.org_unit_id, u.org_unit_name || 'Подразделение') : 'не указано'}</small>
    <small>Кадровая: принят ${hireDateValue || 'не указано'}</small>
    <small>Роль: ${roleLabel(u.role)} | Статус: ${u.is_active ? 'активен' : 'заблокирован'}</small>
    <small>Обязательная смена пароля: ${u.force_password_change ? 'включена' : 'выключена'}</small>
    <div class="row">
      <input data-hire-date type="date" min="1950-01-01" max="2099-12-31" value="${esc(hireDateValue)}" />
    </div>
    <div class="row">
      <select data-org>${orgOptions}</select>
      <select data-role>
        <option value="employee" ${u.role === 'employee' ? 'selected' : ''}>${roleLabel('employee')}</option>
        <option value="admin" ${u.role === 'admin' ? 'selected' : ''}>${roleLabel('admin')}</option>
      </select>
      <button data-save class="ghost hidden">Сохранить</button>
    </div>
    <div class="row">
      <button data-active class="ghost">${u.is_active ? 'Выкл' : 'Вкл'}</button>
      <button data-pass class="ghost">Сброс пароля</button>
      <button data-force-pass class="ghost">${u.force_password_change ? 'Отменить принудительную смену' : 'Принудительная смена пароля'}</button>
    </div>
  `;
  bindProfileLinks(div);
  bindOrgLinks(div);

  const hireDate = div.querySelector('[data-hire-date]');
  const org = div.querySelector('[data-org]');
  const role = div.querySelector('[data-role]');
  const save = div.querySelector('[data-save]');
  const initial = {
    hire_date: hireDateValue,
    org_unit_id: String(u.org_unit_id || ''),
    role: u.role,
  };

  const syncSaveVisibility = () => {
    const changed = (
      hireDate.value !== initial.hire_date
      || org.value !== initial.org_unit_id
      || role.value !== initial.role
    );
    save.classList.toggle('hidden', !changed);
  };

  [hireDate, org, role].forEach((el) => el.addEventListener('change', syncSaveVisibility));
  syncSaveVisibility();

  save.onclick = async () => {
    if (hireDate.value && !/^\d{4}-\d{2}-\d{2}$/.test(hireDate.value)) {
      toast('Некорректная дата приема', true);
      return;
    }
    await api(`/api/users/${u.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        role: role.value,
        hire_date: hireDate.value || null,
        org_unit_id: Number(org.value),
      }),
    });
    await loadUsers();
  };
  div.querySelector('[data-active]').onclick = async () => {
    if (Number(u.id) === Number(state.user.id) && u.is_active) {
      toast('Администратор не может заблокировать сам себя', true);
      return;
    }
    await api(`/api/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ is_active: !u.is_active }) });
    await loadUsers();
  };
  div.querySelector('[data-pass]').onclick = async () => {
    const password = prompt('Новый пароль (>=8)');
    if (!password) return;
    await api(`/api/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ password }) });
    toast('Пароль изменен');
  };
  div.querySelector('[data-force-pass]').onclick = async () => {
    await api(`/api/users/${u.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ force_password_change: !u.force_password_change }),
    });
    toast(!u.force_password_change ? 'Принудительная смена пароля включена' : 'Принудительная смена пароля отключена');
    await loadUsers();
  };

  return div;
}

async function loadUsers() {
  const data = await api('/api/users');
  if (!state.orgUnits.length) await loadMetaOptions();
  state.users = (data.items || []).map((u) => ({ ...u }));
  E.usersList.innerHTML = '';
  const filteredUsers = state.users.filter((u) => {
    if (state.userFilters.orgUnit && String(u.org_unit_id || '') !== String(state.userFilters.orgUnit)) return false;
    if (state.userFilters.role && u.role !== state.userFilters.role) return false;
    if (state.userFilters.active === '1' && !u.is_active) return false;
    if (state.userFilters.active === '0' && u.is_active) return false;
    return true;
  });
  if (!filteredUsers.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'По выбранным фильтрам пользователи не найдены.';
    E.usersList.appendChild(empty);
  } else {
    filteredUsers.forEach((u) => E.usersList.appendChild(userNode(u)));
  }

  E.usersFilterOrgUnit.innerHTML = '<option value="">Все подразделения</option>' + state.orgUnits.map((u) => `<option value="${Number(u.id)}">${esc(u.name)}</option>`).join('');
  E.usersFilterOrgUnit.value = state.userFilters.orgUnit;
  E.usersFilterRole.value = state.userFilters.role;
  E.usersFilterActive.value = state.userFilters.active;

  E.taskFilterUser.innerHTML = '<option value="">Все исполнители</option>';
  state.users.filter((u) => u.is_active).forEach((u) => {
    const opt = document.createElement('option');
    opt.value = u.id;
    opt.textContent = `${u.full_name} (@${u.username})`;
    if (String(state.taskFilterUser) === String(u.id)) opt.selected = true;
    E.taskFilterUser.appendChild(opt);
  });

  E.taskAssignee.innerHTML = '';
  state.users.filter((u) => u.is_active).forEach((u) => {
    const opt = document.createElement('option');
    opt.value = u.id;
    opt.textContent = `${u.full_name} (@${u.username})`;
    E.taskAssignee.appendChild(opt);
  });
}

async function loadAudit() {
  const data = await api('/api/audit-logs');
  state.auditItems = data.items || [];
  renderAuditList();
}

function auditCategoryMatch(action, filter) {
  if (filter === 'all') return true;
  if (filter === 'auth_success') return action === 'LOGIN_SUCCESS';
  if (filter === 'auth_failed') return action === 'LOGIN_FAILED';
  if (filter === 'password') return action === 'PASSWORD_CHANGED';
  if (filter === 'tasks') return action.startsWith('TASK_');
  if (filter === 'users') return action.startsWith('USER_') || action === 'PROFILE_UPDATED';
  if (filter === 'security') return action.startsWith('SECURITY_') || action.startsWith('THREAT_') || action.startsWith('INTEGRITY_') || action === 'SESSION_REVOKED' || action.startsWith('OFFBOARDING_');
  if (filter === 'content') return action.startsWith('POST_') || action.startsWith('COMMENT_') || action.startsWith('DOC_');
  return true;
}

function renderAuditList() {
  const filter = E.auditFilter?.value || 'all';
  E.auditList.innerHTML = '';
  const visible = state.auditItems.filter((r) => auditCategoryMatch(String(r.action || ''), filter));
  if (!visible.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'Записей по выбранному фильтру нет.';
    E.auditList.appendChild(empty);
    return;
  }
  visible.forEach((r) => {
    const div = document.createElement('div');
    div.className = 'audit-row';
    const details = (() => { try { return r.details ? JSON.parse(r.details) : {}; } catch { return {}; } })();
    const actor = r.full_name || 'Пользователь';
    const actorHtml = r.user_id ? userLinkHtml(r.user_id, actor) : esc(actor);
    const ts = formatDateTime(r.created_at);
    const map = {
      LOGIN_SUCCESS: 'вошел в систему',
      LOGIN_FAILED: 'выполнил неудачную попытку входа',
      LOGOUT: 'вышел из системы',
      PROFILE_UPDATED: 'обновил профиль',
      PASSWORD_CHANGED: 'сменил пароль',
      USER_CREATED: 'создал пользователя',
      USER_UPDATED: 'обновил данные пользователя',
      POST_CREATED: 'создал публикацию',
      POST_UPDATED: 'обновил публикацию',
      POST_DELETED: 'удалил публикацию',
      POST_MODERATED_HIDE: 'скрыл публикацию модерацией',
      POST_MODERATED_UNHIDE: 'вернул публикацию на стену модерацией',
      POST_MODERATED_DELETE: 'удалил публикацию модерацией',
      COMMENT_ADDED: 'добавил комментарий',
      COMMENT_DELETED: 'удалил комментарий',
      TASK_CREATED: 'создал задачу',
      TASK_UPDATED: 'обновил задачу',
      TASK_DELETED: 'удалил задачу',
      TASK_APPROVED: 'подтвердил выполнение задачи',
      TASK_RETURNED_FOR_REWORK: 'отправил задачу на доработку',
      TASK_SLA_ESCALATED: 'получил SLA-эскалацию задачи',
      TASK_DEADLINE_REMINDER_SENT: 'получил автонапоминание по сроку задачи',
      TASK_AUTO_CREATED_FROM_TEMPLATE: 'получил автоматически созданную задачу по расписанию',
      TASK_REQUEST_CREATED: 'создал запрос на постановку задачи',
      TASK_REQUEST_APPROVED: 'подтвердил запрос на постановку задачи',
      TASK_REQUEST_REJECTED: 'отклонил запрос на постановку задачи',
      DOC_CREATED: 'добавил документ',
      DOC_DELETED: 'удалил документ',
      FRIEND_REQUEST_SENT: 'отправил заявку в друзья',
      FRIEND_REQUEST_ACCEPTED: 'подтвердил заявку в друзья',
      FRIEND_REQUEST_REJECTED: 'отклонил заявку в друзья',
      FRIEND_REQUEST_CANCELED: 'отменил заявку в друзья',
      FRIEND_REMOVED: 'удалил пользователя из друзей',
      SECURITY_SETTINGS_UPDATED: 'изменил настройки безопасности',
      SECURITY_ATTEMPTS_CLEARED: 'очистил попытки входа',
      SESSION_REVOKED: 'отозвал активную сессию',
      OFFBOARDING_SESSIONS_REVOKED: 'выполнил offboarding: отозвал все сессии сотрудника',
      SECURITY_INCIDENT_FLAGGED: 'зафиксировал инцидент безопасности',
      THREAT_FEEDS_UPDATED: 'обновил базы угроз',
      THREAT_BDU_IMPORTED: 'импортировал локальную копию БДУ',
      INTEGRITY_CHECK_RUN: 'запустил контроль целостности',
      INTEGRITY_BASELINE_REBUILT: 'пересоздал эталон целостности',
      SECURITY_AUDIT_REPORT_GENERATED: 'сформировал отчет безопасности',
      WEEKLY_REPORT_REMINDER_SENT: 'отправил автонапоминание по еженедельному отчету',
      MANAGEMENT_WEEKLY_REPORT_GENERATED: 'сформировал еженедельную сводку для руководства',
    };
    const actionText = map[r.action] || 'выполнил системное действие';
    const moderationNote = String(r.action || '').startsWith('POST_MODERATED_') && details.comment
      ? ` (причина: ${esc(String(details.comment))})`
      : '';
    div.innerHTML = `<small>${esc(ts)}: ${actorHtml} ${actionText}${moderationNote}</small>`;
    bindProfileLinks(div);
    E.auditList.appendChild(div);
  });
}

async function loadMetaOptions() {
  const data = await api('/api/meta/options');
  state.departments = Array.from(new Set((data.departments || []).map((d) => departmentLabel(d)).filter(Boolean)));
  state.orgUnits = Array.isArray(data.org_units) ? data.org_units : [];
  E.userOrgUnit.innerHTML = state.orgUnits.map((u) => `<option value="${Number(u.id)}">${esc(u.name)}</option>`).join('');
  if (!E.userHireDate.value) E.userHireDate.value = new Date().toISOString().slice(0, 10);
}

function renderSecurityMonitorSummary(summary, target = E.securityMonitorSummary) {
  if (!target) return;
  target.innerHTML = '';
  if (!summary) {
    target.innerHTML = '<div class="hint">Сводка монитора недоступна.</div>';
    return;
  }
  const card = document.createElement('div');
  card.className = 'task';
  card.innerHTML = `
    <div><small>Период: ${esc(summary.period || '24h')}</small></div>
    <div><small>allow: ${Number(summary.allow || 0)} | warn: ${Number(summary.warn || 0)} | deny: ${Number(summary.deny || 0)}</small></div>
    <div><small>Инциденты за 24ч: ${Number(summary.incidents_24h || 0)}</small></div>
  `;
  target.appendChild(card);
  const topReasons = summary.top_reasons || [];
  if (!topReasons.length) return;
  topReasons.forEach((item) => {
    const div = document.createElement('div');
    div.className = 'task';
    div.innerHTML = `<small>${esc(item.reason || 'unknown')}: ${Number(item.count || 0)}</small>`;
    target.appendChild(div);
  });
}

function renderThreatFeeds(items, target = E.securityThreatFeedsList) {
  if (!target) return;
  target.innerHTML = '';
  if (!items || !items.length) {
    target.innerHTML = '<div class="hint">Базы угроз пока не инициализированы.</div>';
    return;
  }
  items.forEach((it) => {
    const div = document.createElement('div');
    div.className = 'task';
    const sha = String(it.sha256 || '');
    const shaShort = sha ? `${sha.slice(0, 12)}...${sha.slice(-8)}` : '-';
    div.innerHTML = `
      <strong>${esc(it.title || it.source)}</strong>
      <div><small>Записей: ${Number(it.records_count || 0)} | SHA256: ${esc(shaShort)}</small></div>
      <div><small>Последнее успешное обновление: ${it.last_success_at ? esc(formatDateTime(it.last_success_at)) : 'нет данных'}</small></div>
      ${it.last_error ? `<div><small>Ошибка: ${esc(it.last_error)}</small></div>` : ''}
    `;
    target.appendChild(div);
  });
}

function renderIntegrityStatus(data, target = E.securityIntegrityList) {
  if (!target) return;
  target.innerHTML = '';
  if (!data || !data.summary) {
    target.innerHTML = '<div class="hint">Данные контроля целостности недоступны.</div>';
    return;
  }
  const s = data.summary;
  const top = document.createElement('div');
  top.className = 'task';
  top.innerHTML = `
    <div><small>Всего файлов: ${Number(data.total || 0)}</small></div>
    <div><small>ok: ${Number(s.ok || 0)} | changed: ${Number(s.changed || 0)} | missing: ${Number(s.missing || 0)} | error: ${Number(s.error || 0)}</small></div>
  `;
  target.appendChild(top);
  (data.items || []).slice(0, 12).forEach((item) => {
    const div = document.createElement('div');
    div.className = 'task';
    const expectedHash = String(item.expected_sha256 || '');
    const actualHash = String(item.last_hash || '');
    div.innerHTML = `
      <strong>${esc(item.path || '')}</strong>
      <div><small>Статус: ${esc(item.last_status || 'unknown')}</small></div>
      <div><small>Проверка: ${item.last_checked_at ? esc(formatDateTime(item.last_checked_at)) : 'нет данных'}</small></div>
      <div><small>Эталонный hash: ${esc(expectedHash || '-')}</small></div>
      <div><small>Текущий hash: ${esc(actualHash || '-')}</small></div>
    `;
    target.appendChild(div);
  });
}

function renderIntegrityHistory(items, target) {
  if (!target) return;
  target.innerHTML = '';
  if (!items || !items.length) {
    target.innerHTML = '<div class="hint">История проверок пока пуста.</div>';
    return;
  }
  items.slice(0, 100).forEach((item) => {
    const div = document.createElement('div');
    div.className = 'task';
    const detailsText = String(item.details || '').trim();
    div.innerHTML = `
      <strong>${esc(item.path || '')}</strong>
      <div><small>Статус: ${esc(item.status || 'unknown')} | Время: ${esc(formatDateTime(item.created_at))}</small></div>
      <div><small>Ожидаемый hash: ${esc(item.expected_sha256 || '-')}</small></div>
      <div><small>Фактический hash: ${esc(item.actual_sha256 || '-')}</small></div>
      ${detailsText ? `<div><small>Детали: ${esc(detailsText)}</small></div>` : ''}
    `;
    target.appendChild(div);
  });
}

function renderSecurityAuditReport(item, target = E.securityAuditReport) {
  if (!target) return;
  target.innerHTML = '';
  if (!item) {
    target.innerHTML = '<div class="hint">Отчет ИБ еще не сформирован.</div>';
    return;
  }
  const report = item.report || {};
  const recs = report.recommendations || [];
  const cveItems = (report.cve_snapshot && Array.isArray(report.cve_snapshot.items)) ? report.cve_snapshot.items : [];
  const head = document.createElement('div');
  head.className = 'task';
  head.innerHTML = `
    <strong>${esc(item.summary || 'Отчет безопасности')}</strong>
    <div><small>Сформирован: ${item.created_at ? esc(formatDateTime(item.created_at)) : '-'}</small></div>
    <div><small>Тип: ${esc(item.report_type || '')}</small></div>
  `;
  target.appendChild(head);
  if (cveItems.length) {
    const cveBlock = document.createElement('div');
    cveBlock.className = 'task';
    const lines = cveItems
      .slice(0, 8)
      .map((x) => {
        const cve = String(x.cve || '').trim() || 'CVE-unknown';
        const product = [x.vendor, x.product].filter(Boolean).join(' / ');
        const due = x.due_date ? `, due: ${x.due_date}` : '';
        return `${cve}${product ? ` (${product})` : ''}${due}`;
      });
    cveBlock.innerHTML = `<strong>Связка с CVE</strong><div><small>${esc(lines.join(' | '))}</small></div>`;
    target.appendChild(cveBlock);
  }
  if (!recs.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'Рекомендации отсутствуют.';
    target.appendChild(empty);
    return;
  }
  recs.slice(0, 8).forEach((text, idx) => {
    const div = document.createElement('div');
    div.className = 'task';
    div.innerHTML = `<small>${idx + 1}. ${esc(String(text || ''))}</small>`;
    target.appendChild(div);
  });
}

async function previewThreatFeed(source) {
  const data = await api(`/api/security/threat-feeds/preview?source=${encodeURIComponent(source)}&limit=10`);
  const rows = data.items || [];
  if (!rows.length) {
    toast(`В источнике ${source} пока нет записей`);
    return;
  }
  const serialized = rows
    .slice(0, 3)
    .map((x) => JSON.stringify(x))
    .join(' | ');
  toast(`Предпоказ ${source}: ${serialized.slice(0, 180)}${serialized.length > 180 ? '...' : ''}`);
}

async function populateSecurityAttemptsUsers() {
  if (!E.securityAttemptsUser) return;
  try {
    if (!state.users.length) {
      const data = await api('/api/users');
      state.users = data.items || [];
    }
    E.securityAttemptsUser.innerHTML = '';
    const candidates = (state.users || []).filter((u) => u.is_active);
    if (!candidates.length) {
      const opt = document.createElement('option');
      opt.value = '';
      opt.textContent = 'Нет активных пользователей';
      E.securityAttemptsUser.appendChild(opt);
      return;
    }
    candidates.forEach((u) => {
      const opt = document.createElement('option');
      opt.value = Number(u.id);
      opt.textContent = `${u.full_name} (@${u.username})`;
      E.securityAttemptsUser.appendChild(opt);
    });
  } catch {
    E.securityAttemptsUser.innerHTML = '<option value="">Не удалось загрузить пользователей</option>';
  }
}

async function loadSecurity() {
  const isAdmin = state.user.role === 'admin';
  E.securityAdminBlock?.classList.toggle('hidden', !isAdmin);

  if (isAdmin) {
    const settingsData = await api('/api/security/settings');
    const s = settingsData.settings || {};
    E.secPasswordMinLength.value = Number(s.password_min_length || 8);
    E.secSessionHours.value = Number(s.session_hours || 8);
    E.secFailedLimit.value = Number(s.failed_limit || 6);
    E.secBlockMinutes.value = Number(s.block_minutes || 15);
    E.secLoginWindowStart.value = Number(s.login_window_start_hour || 0);
    E.secLoginWindowEnd.value = Number(s.login_window_end_hour || 23);
    E.secDlpWarn.value = Number(s.dlp_warn_score || 40);
    E.secDlpBlock.value = Number(s.dlp_block_score || 80);
    E.secRequireUpper.checked = s.password_require_upper === '1';
    if (E.secForcePassAll) E.secForcePassAll.checked = false;
    E.secRequireDigit.checked = s.password_require_digit === '1';
    E.secSingleSession.checked = s.single_session_per_user === '1';
    E.secMonitorEnforce.checked = s.monitor_enforce_mode === '1';
    state.securityInitial = getSecurityFormValues();
    syncSecuritySaveVisibility();
    await populateSecurityAttemptsUsers();
  } else {
    state.securityInitial = null;
    E.securitySaveBtn?.classList.add('hidden');
  }

  const sessions = await api('/api/security/sessions');
  E.securitySessionsList.innerHTML = '';
  if (E.securitySessionsToggle) {
    E.securitySessionsToggle.textContent = state.securitySessionsExpanded
      ? `Скрыть активные сессии (${sessions.items.length})`
      : `Показать активные сессии (${sessions.items.length})`;
  }
  if (E.securitySessionsWrap) {
    E.securitySessionsWrap.classList.toggle('hidden', !state.securitySessionsExpanded);
  }
  if (!sessions.items.length) {
    E.securitySessionsList.innerHTML = '<div class="hint">Активных сессий не найдено.</div>';
    return;
  }
  sessions.items.forEach((it) => {
    const div = document.createElement('div');
    div.className = 'task';
    const uaShort = it.user_agent ? `${String(it.user_agent).slice(0, 96)}${String(it.user_agent).length > 96 ? '...' : ''}` : 'не указан';
    div.innerHTML = `
      <strong>${userLinkHtml(it.user_id, it.full_name || it.username, it.username || '')}${it.is_current ? ' (текущая)' : ''}</strong>
      <div><small>Создана: ${formatDateTime(it.created_at)} | Истекает: ${formatDateTime(it.expires_at)}</small></div>
      <div><small>IP: ${esc(it.ip_address || '-')} | Device: ${esc(it.device_id || '-')}</small></div>
      <div><small>UA: ${esc(uaShort)}</small></div>
      <button class="ghost" data-revoke>Завершить сессию</button>
    `;
    bindProfileLinks(div);
    div.querySelector('[data-revoke]').onclick = async () => {
      await api(`/api/security/sessions/${it.session_id}`, { method: 'DELETE' });
      await loadSecurity();
    };
    E.securitySessionsList.appendChild(div);
  });
}

async function loadSecurityMonitorTab() {
  if (state.user.role !== 'admin') {
    E.securityMonitorSummaryTab.innerHTML = '<div class="hint">Доступно только администратору.</div>';
    E.securityAttemptsListTab.innerHTML = '';
    E.securityIncidentsListTab.innerHTML = '';
    return;
  }
  const [monitorData, attempts, incidents] = await Promise.all([
    api('/api/security/monitor/summary'),
    api('/api/security/attempts'),
    api('/api/security/incidents'),
  ]);
  renderSecurityMonitorSummary(monitorData.summary || null, E.securityMonitorSummaryTab);

  E.securityAttemptsListTab.innerHTML = '';
  (attempts.items || []).forEach((it) => {
    const div = document.createElement('div');
    div.className = 'task';
    const blockedUntil = it.blocked_until ? formatDateTime(it.blocked_until) : 'нет';
    const loginHtml = Number(it.user_id) > 0
      ? `${userLinkHtml(it.user_id, it.full_name || it.username, it.username || '')}`
      : esc(it.username);
    div.innerHTML = `<small>Логин: ${loginHtml} | IP: ${esc(it.ip_address)} | Ошибок: ${it.attempts} | Блок до: ${esc(blockedUntil)} | Последняя попытка: ${esc(formatDateTime(it.last_attempt_at))}</small>`;
    bindProfileLinks(div);
    E.securityAttemptsListTab.appendChild(div);
  });
  if (!(attempts.items || []).length) E.securityAttemptsListTab.innerHTML = '<div class="hint">Попыток нет.</div>';

  E.securityIncidentsListTab.innerHTML = '';
  (incidents.items || []).forEach((it) => {
    const div = document.createElement('div');
    div.className = 'task';
    const actor = Number(it.user_id) > 0
      ? userLinkHtml(it.user_id, it.full_name || it.username || 'Пользователь', it.username || '')
      : esc(it.username || 'Неизвестный пользователь');
    div.innerHTML = `
      <strong>${esc(formatDateTime(it.created_at))}</strong>
      <div><small>Тип: ${esc(it.incident_type)} | Критичность: ${esc(it.severity)}</small></div>
      <div><small>Пользователь: ${actor} | IP: ${esc(it.ip_address || '-')}</small></div>
      <div><small>${esc(it.message)}</small></div>
    `;
    bindProfileLinks(div);
    E.securityIncidentsListTab.appendChild(div);
  });
  if (!(incidents.items || []).length) E.securityIncidentsListTab.innerHTML = '<div class="hint">Инцидентов нет.</div>';
}

async function loadThreatFeedsTab() {
  if (state.user.role !== 'admin') {
    E.securityThreatFeedsListTab.innerHTML = '<div class="hint">Доступно только администратору.</div>';
    return;
  }
  try {
    const feedsData = await api('/api/security/threat-feeds');
    renderThreatFeeds(feedsData.items || [], E.securityThreatFeedsListTab);
  } catch (e) {
    E.securityThreatFeedsListTab.innerHTML = `<div class="hint">Ошибка загрузки баз угроз: ${esc(e.message || 'unknown')}</div>`;
  }
}

async function loadIntegrityTab() {
  if (state.user.role !== 'admin') {
    E.securityIntegrityListTab.innerHTML = '<div class="hint">Доступно только администратору.</div>';
    const historyNode = document.getElementById('security-integrity-history-tab');
    if (historyNode) historyNode.innerHTML = '';
    return;
  }
  try {
    const [integrityData, historyData] = await Promise.all([
      api('/api/security/integrity/status'),
      api('/api/security/integrity/history?limit=120'),
    ]);
    renderIntegrityStatus(integrityData || null, E.securityIntegrityListTab);
    renderIntegrityHistory(historyData.items || [], document.getElementById('security-integrity-history-tab'));
  } catch (e) {
    E.securityIntegrityListTab.innerHTML = `<div class="hint">Ошибка загрузки контроля целостности: ${esc(e.message || 'unknown')}</div>`;
    const historyNode = document.getElementById('security-integrity-history-tab');
    if (historyNode) historyNode.innerHTML = '<div class="hint">История недоступна.</div>';
  }
}

async function loadSecurityAuditTab() {
  if (state.user.role !== 'admin') {
    E.securityAuditReportTab.innerHTML = '<div class="hint">Доступно только администратору.</div>';
    state.securityAuditLatest = null;
    return;
  }
  try {
    const auditData = await api('/api/security/audit-report/latest');
    state.securityAuditLatest = auditData.item || null;
    renderSecurityAuditReport(auditData.item || null, E.securityAuditReportTab);
  } catch (e) {
    state.securityAuditLatest = null;
    E.securityAuditReportTab.innerHTML = `<div class="hint">Ошибка загрузки отчета ИБ: ${esc(e.message || 'unknown')}</div>`;
  }
}

function friendUserLine(u) {
  const orgLine = u.org_unit_id ? `<small>Подразделение: ${orgUnitLinkHtml(u.org_unit_id, u.org_unit_name || 'Подразделение')}</small>` : '';
  return `<strong>${userLinkHtml(u.id, u.full_name, u.username)}</strong><div>${roleLabel(u.role || 'employee')}${u.department ? ` • ${esc(departmentLabel(u.department))}` : ''}</div>${orgLine}`;
}

function friendMatchesQuery(userObj, queryLower) {
  const text = [
    userObj.full_name,
    userObj.username,
    departmentLabel(userObj.department || ''),
    userObj.org_unit_name || '',
  ].join(' ').toLowerCase();
  return text.includes(queryLower);
}

function discoverCard(u) {
  const div = document.createElement('div');
  div.className = 'user';
  let actionHtml = '';
  if (u.friendship_status === 'friend') actionHtml = '<button data-remove>Удалить из друзей</button>';
  if (u.friendship_status === 'none') actionHtml = '<button data-add>Отправить заявку</button>';
  if (u.friendship_status === 'outgoing') actionHtml = '<small>Заявка отправлена</small>';
  if (u.friendship_status === 'incoming') actionHtml = '<small>Входящая заявка</small>';
  div.innerHTML = `${friendUserLine(u)}<div class="row"><button data-open class="ghost">Профиль</button>${actionHtml}</div>`;
  bindProfileLinks(div);
  bindOrgLinks(div);

  div.querySelector('[data-open]')?.addEventListener('click', async () => openPublicProfile(u.id));
  div.querySelector('[data-add]')?.addEventListener('click', async () => {
    try {
      await api(`/api/friends/${u.id}`, { method: 'POST' });
      toast('Заявка отправлена');
      await loadFriends();
    } catch (e) {
      toast(e.message, true);
    }
  });
  div.querySelector('[data-remove]')?.addEventListener('click', async () => {
    await api(`/api/friends/${u.id}`, { method: 'DELETE' });
    toast('Удален из друзей');
    await loadFriends();
  });
  return div;
}

function incomingCard(r) {
  const div = document.createElement('div');
  div.className = 'user';
  div.innerHTML = `
    ${friendUserLine(r.user)}
    <small>Заявка от ${formatDateTime(r.created_at)}</small>
    <div class="row">
      <button data-accept>Принять</button>
      <button data-reject class="ghost">Отклонить</button>
      <button data-open class="ghost">Профиль</button>
    </div>
  `;
  bindProfileLinks(div);
  bindOrgLinks(div);
  div.querySelector('[data-open]').onclick = async () => openPublicProfile(r.user.id);
  div.querySelector('[data-accept]').onclick = async () => {
    await api(`/api/friends/requests/${r.request_id}/accept`, { method: 'POST' });
    toast('Заявка подтверждена');
    await loadFriends();
  };
  div.querySelector('[data-reject]').onclick = async () => {
    await api(`/api/friends/requests/${r.request_id}/reject`, { method: 'POST' });
    toast('Заявка отклонена');
    await loadFriends();
  };
  return div;
}

function outgoingCard(r) {
  const div = document.createElement('div');
  div.className = 'user';
  div.innerHTML = `
    ${friendUserLine(r.user)}
    <small>Заявка отправлена ${formatDateTime(r.created_at)}</small>
    <div class="row">
      <button data-cancel class="ghost">Отменить заявку</button>
      <button data-open class="ghost">Профиль</button>
    </div>
  `;
  bindProfileLinks(div);
  bindOrgLinks(div);
  div.querySelector('[data-open]').onclick = async () => openPublicProfile(r.user.id);
  div.querySelector('[data-cancel]').onclick = async () => {
    await api(`/api/friends/requests/${r.request_id}`, { method: 'DELETE' });
    toast('Заявка отменена');
    await loadFriends();
  };
  return div;
}

function friendCard(u) {
  const div = document.createElement('div');
  div.className = 'user';
  div.innerHTML = `
    ${friendUserLine(u)}
    <div class="row">
      <button data-open class="ghost">Профиль</button>
      <button data-remove>Удалить из друзей</button>
    </div>
  `;
  bindProfileLinks(div);
  bindOrgLinks(div);
  div.querySelector('[data-open]').onclick = async () => openPublicProfile(u.id);
  div.querySelector('[data-remove]').onclick = async () => {
    await api(`/api/friends/${u.id}`, { method: 'DELETE' });
    toast('Удален из друзей');
    await loadFriends();
  };
  return div;
}

async function loadFriends() {
  E.friendsSearch.value = state.friendsSearch;
  const [friends, discover, incoming, outgoing] = await Promise.all([
    api('/api/friends'),
    api('/api/friends/discover'),
    api('/api/friends/requests/incoming'),
    api('/api/friends/requests/outgoing'),
  ]);
  const q = state.friendsSearch.trim().toLowerCase();
  const incomingItems = q ? (incoming.items || []).filter((r) => friendMatchesQuery(r.user, q)) : (incoming.items || []);
  const outgoingItems = q ? (outgoing.items || []).filter((r) => friendMatchesQuery(r.user, q)) : (outgoing.items || []);
  const friendItems = q ? (friends.items || []).filter((u) => friendMatchesQuery(u, q)) : (friends.items || []);
  const discoverItems = q ? (discover.items || []).filter((u) => friendMatchesQuery(u, q)) : (discover.items || []);

  E.friendsIncomingList.innerHTML = '';
  if (!incomingItems.length) {
    const e = document.createElement('div');
    e.className = 'hint';
    e.textContent = q ? 'Нет входящих заявок по текущему поиску.' : 'Нет входящих заявок.';
    E.friendsIncomingList.appendChild(e);
  } else {
    incomingItems.forEach((r) => E.friendsIncomingList.appendChild(incomingCard(r)));
  }

  E.friendsOutgoingList.innerHTML = '';
  if (!outgoingItems.length) {
    const e = document.createElement('div');
    e.className = 'hint';
    e.textContent = q ? 'Нет исходящих заявок по текущему поиску.' : 'Нет исходящих заявок.';
    E.friendsOutgoingList.appendChild(e);
  } else {
    outgoingItems.forEach((r) => E.friendsOutgoingList.appendChild(outgoingCard(r)));
  }

  E.friendsList.innerHTML = '';
  if (!friendItems.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = q ? 'Нет друзей по текущему поиску.' : 'Список друзей пока пуст.';
    E.friendsList.appendChild(empty);
  } else {
    friendItems.forEach((u) => E.friendsList.appendChild(friendCard(u)));
  }

  E.friendsDiscoverList.innerHTML = '';
  if (!discoverItems.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = q ? 'Поиск не дал результатов среди сотрудников.' : 'Нет доступных пользователей для отображения.';
    E.friendsDiscoverList.appendChild(empty);
  } else {
    discoverItems.forEach((u) => E.friendsDiscoverList.appendChild(discoverCard(u)));
  }
  await refreshNavBadges();
}

async function refreshNavBadges() {
  if (!state.user) return;
  try {
    let taskCount = 0;
    let friendCount = 0;
    let taskRequestCount = 0;
    let notificationsCount = 0;
    const stats = await api('/api/dashboard/stats');
    taskCount = Number(state.user.role === 'admin' ? stats.tasks_open : (stats.my_tasks ?? stats.tasks_open ?? 0));
    const incomingRes = await api('/api/friends/requests/incoming');
    friendCount = (incomingRes.items || []).length;
    const notificationsRes = await api('/api/notifications?unread_only=true');
    notificationsCount = Number(notificationsRes.unread || (notificationsRes.items || []).length || 0);
    if (state.user.role === 'admin' || state.user.is_org_head) {
      const reqRes = await api('/api/task-requests?status=pending');
      taskRequestCount = (reqRes.items || []).length;
    }
    state.badges.tasks = taskCount;
    state.badges.friends = friendCount;
    state.badges['task-requests'] = taskRequestCount;
    state.badges.notifications = notificationsCount;
    renderNav();
  } catch {
    // Ignore badge refresh failures to avoid blocking UI.
  }
}

async function runLiveUpdatesTick() {
  if (!state.user || state.liveUpdatesBusy) return;
  state.liveUpdatesBusy = true;
  try {
    await refreshNavBadges();
    await loadNotifications();
    if (state.view === 'friends') await loadFriends();
    if (state.view === 'tasks') {
      await loadTasks();
      await loadStats();
    }
    if (state.view === 'task-requests') await loadTaskRequests();
    if (state.view === 'notifications') await loadNotificationsPage();
  } catch {
    // Ignore transient polling errors.
  } finally {
    state.liveUpdatesBusy = false;
  }
}

function stopLiveUpdates() {
  if (state.liveUpdatesTimer) {
    clearInterval(state.liveUpdatesTimer);
    state.liveUpdatesTimer = null;
  }
  state.liveUpdatesBusy = false;
}

function startLiveUpdates() {
  stopLiveUpdates();
  state.liveUpdatesTimer = setInterval(() => {
    runLiveUpdatesTick();
  }, 60000);
}

const IDLE_TIMEOUT_MS = 15 * 60 * 1000;

function stopInactivityWatch() {
  if (state.inactivityTimer) {
    clearTimeout(state.inactivityTimer);
    state.inactivityTimer = null;
  }
  state.lastUserActivityTs = 0;
}

function scheduleInactivityTimeout() {
  if (!state.user || state.reauthRequired || state.user.force_password_change) return;
  if (state.inactivityTimer) clearTimeout(state.inactivityTimer);
  state.inactivityTimer = setTimeout(() => {
    if (!state.user || state.reauthRequired || state.user.force_password_change) return;
    showReauthOverlay('Сеанс заблокирован из-за 15 минут бездействия. Введите пароль для продолжения.');
  }, IDLE_TIMEOUT_MS);
}

function noteUserActivity() {
  if (!state.user || state.reauthRequired || state.user.force_password_change) return;
  const now = Date.now();
  if (now - Number(state.lastUserActivityTs || 0) < 1000) return;
  state.lastUserActivityTs = now;
  scheduleInactivityTimeout();
}

function bindInactivityWatchers() {
  if (state.inactivityBound) return;
  const events = ['click', 'keydown', 'mousemove', 'scroll', 'touchstart'];
  events.forEach((evt) => {
    window.addEventListener(evt, noteUserActivity, { passive: true });
  });
  state.inactivityBound = true;
}

function startInactivityWatch() {
  bindInactivityWatchers();
  state.reauthRequired = false;
  state.lastUserActivityTs = Date.now();
  scheduleInactivityTimeout();
}

function showReauthOverlay(reason = '') {
  if (!E.reauthOverlay) return;
  state.reauthRequired = true;
  stopLiveUpdates();
  stopInactivityWatch();
  if (E.reauthReason) E.reauthReason.textContent = reason;
  if (E.reauthMsg) E.reauthMsg.textContent = '';
  if (E.reauthPassword) E.reauthPassword.value = '';
  const username = state.user?.username || getSavedUsername() || 'не определен';
  if (E.reauthUsername) E.reauthUsername.textContent = username;
  E.reauthOverlay.classList.remove('hidden');
}

function hideReauthOverlay() {
  if (!E.reauthOverlay) return;
  E.reauthOverlay.classList.add('hidden');
  state.reauthRequired = false;
  if (state.user && !state.user.force_password_change && E.app && !E.app.classList.contains('hidden')) {
    startLiveUpdates();
    startInactivityWatch();
  }
}

function initAuthView() {
  state.user.is_org_head = Boolean(state.user.is_org_head);
  E.miniName.innerHTML = userLinkHtml(state.user.id, state.user.full_name, state.user.username);
  bindProfileLinks(E.miniName);
  E.miniRole.textContent = `${roleLabel(state.user.role)} • ${departmentLabel(state.user.department || state.user.org_unit_name || 'Без подразделения')}`;
  E.postForm.classList.toggle('hidden', state.user.role !== 'admin');
  E.publishWrap.classList.toggle('hidden', state.user.role !== 'admin');
  E.publishHint.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskForm.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskFilterUserWrap?.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskFilterUser.disabled = state.user.role !== 'admin';
  if (state.user.role !== 'admin') {
    state.taskFilterUser = '';
    E.taskFilterUser.value = '';
  }
  E.docForm.classList.toggle('hidden', state.user.role !== 'admin');
  E.profilePostsBlock.classList.toggle('hidden', state.user.role === 'admin');
  E.profilePostForm.classList.toggle('hidden', state.user.role === 'admin');
  E.taskRequestForm?.classList.add('hidden');
}

function showLoginScreen() {
  hideReauthOverlay();
  stopInactivityWatch();
  E.loginScreen.classList.remove('hidden');
  E.forceScreen?.classList.add('hidden');
  E.app.classList.add('hidden');
}

function showAppScreen() {
  hideReauthOverlay();
  E.loginScreen.classList.add('hidden');
  E.forceScreen?.classList.add('hidden');
  E.app.classList.remove('hidden');
}

function showForcePasswordScreen(message = '') {
  hideReauthOverlay();
  stopInactivityWatch();
  E.loginScreen.classList.add('hidden');
  E.app.classList.add('hidden');
  E.forceScreen?.classList.remove('hidden');
  if (E.forceMsg) E.forceMsg.textContent = message;
}

async function bootstrap() {
  closeTransientOverlays();
  stopLiveUpdates();
  stopInactivityWatch();
  try {
    const me = await api('/api/auth/me');
    state.user = me.user;
    if (state.user.force_password_change) {
      showForcePasswordScreen('Требуется обязательная смена пароля');
      return;
    }
    showAppScreen();
    initAuthView();
    await loadMetaOptions();
    await loadStats();
    await loadNotifications();
    if (state.user.role === 'admin') await loadUsers();
    resetPostEditor();
    resetProfilePostEditor();
    const preferred = getLastView();
    const allowedViews = new Set();
    navItems().forEach((item) => {
      if (item.children?.length) {
        item.children.forEach((child) => allowedViews.add(child.id));
      } else {
        allowedViews.add(item.id);
      }
    });
    const targetView = allowedViews.has(preferred) ? preferred : 'wall';
    await setView(targetView);
    startLiveUpdates();
    startInactivityWatch();
  } catch {
    stopLiveUpdates();
    stopInactivityWatch();
    closeTransientOverlays();
    clearToken();
    showLoginScreen();
  }
}



