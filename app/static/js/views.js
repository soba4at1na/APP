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
  E.postModal?.classList.remove('hidden');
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
  E.profilePostModal?.classList.remove('hidden');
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
  const headUnitsText = p.is_org_head && p.headed_units_names
    ? `Руководит подразделениями: ${esc(p.headed_units_names)}`
    : '';
  E.publicProfileCard.innerHTML = `
    <div class="user">
      <strong>${userLinkHtml(p.id, p.full_name, p.username)}</strong>
      <div>${userRoleDisplay(p)}${p.department ? ` • ${esc(departmentLabel(p.department))}` : ''}</div>
      <div>${esc(p.bio || 'О себе ничего не указано')}</div>
      <small>${orgText}</small>
      ${headUnitsText ? `<small>${headUnitsText}</small>` : ''}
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
  if (!E.orgHeadOpenModal || !E.orgHeadAdmin) return;
  if (state.user.role !== 'admin') {
    E.orgHeadOpenModal.classList.add('hidden');
    E.orgHeadAdmin.classList.add('hidden');
    return;
  }
  E.orgHeadOpenModal.classList.remove('hidden');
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
  const metaAuthor = post.author_role === 'admin'
    ? '<strong>Корппортал</strong>'
    : userLinkHtml(post.author_id, post.author_name, post.author_username);
  el.innerHTML = `
    <div class="meta">
      ${metaAuthor}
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
  E.profileFullname.disabled = state.user.role !== 'admin';
  state.profileFullNameInitial = (data.profile.full_name || '').trim();
  E.profileBio.value = data.profile.bio || '';
  state.profileBioInitial = (data.profile.bio || '').trim();
  E.profileRoleInfo.classList.add('hidden');
  E.profileHr.classList.add('hidden');
  E.profileWorkInfo.classList.remove('hidden');
  const hireDateText = data.profile.hire_date ? formatDateOnly(`${data.profile.hire_date}T00:00:00`) : 'не указана';
  E.profileHr.textContent = '';
  const orgId = Number(data.profile.org_unit_id || 0);
  const orgName = data.profile.org_unit_name
    || state.orgUnits.find((u) => Number(u.id) === orgId)?.name
    || '';
  const orgHtml = orgId > 0
    ? orgUnitLinkHtml(orgId, orgName || 'Подразделение')
    : 'не указано';
  E.profileWorkInfo.innerHTML = `<small class="meta-inline"><span><strong>Подразделение:</strong> ${orgHtml}</span><span><strong>Должность:</strong> ${esc(data.profile.position || 'не указана')}</span><span><strong>Кадровая:</strong> принят(а) ${esc(hireDateText)}</span><span><strong>Роль:</strong> ${esc(roleLabel(data.profile.role))}</span></small>`;
  bindOrgLinks(E.profileWorkInfo);
  syncProfileSaveVisibility();
  await loadProfileSessions();
  if (state.user.role === 'admin') {
    E.profilePostsBlock.classList.add('hidden');
  } else {
    E.profilePostsBlock.classList.remove('hidden');
    resetProfilePostEditor();
    await loadMyProfilePosts();
  }
}

async function loadStats() {
  if (!E.stats) return;
  const data = await api('/api/dashboard/stats');
  E.stats.innerHTML = '';
  const div = document.createElement('div');
  div.className = 'task';
  const left = state.user.role === 'admin' ? data.tasks_open : (data.my_tasks_total ?? data.my_tasks ?? data.tasks_open);
  div.textContent = `Текущих задач осталось: ${left}`;
  E.stats.appendChild(div);
}

function reportBarCard(title, rows, labelFn, valueKey, color = '#2f5f93') {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = `<strong>${esc(title)}</strong>`;
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  const safeRows = (rows || []).filter((x) => Number(x?.[valueKey] || 0) > 0);
  if (!safeRows.length) {
    body.innerHTML = '<div class="hint">Нет данных.</div>';
    card.appendChild(body);
    return card;
  }
  const max = Math.max(...safeRows.map((x) => Number(x[valueKey] || 0)), 1);
  safeRows.forEach((row) => {
    const line = document.createElement('div');
    line.className = 'report-bar-line';
    const v = Number(row[valueKey] || 0);
    const pct = Math.max(4, Math.round((v / max) * 100));
    line.innerHTML = `
      <div class="report-bar-meta">
        <small>${esc(labelFn(row))}</small>
        <small>${v}</small>
      </div>
      <div class="report-bar-track"><div class="report-bar-fill" style="width:${pct}%;background:${esc(color)}"></div></div>
    `;
    body.appendChild(line);
  });
  card.appendChild(body);
  return card;
}

function reportSummaryCards(summary) {
  const wrap = document.createElement('div');
  wrap.className = 'report-kpi-grid';
  const items = [
    ['Открытые задачи', Number(summary.open_tasks || 0)],
    ['Просроченные', Number(summary.overdue_tasks || 0)],
    ['На проверке', Number(summary.pending_review_tasks || 0)],
    ['Создано за 7 дней', Number(summary.created_7d || 0)],
    ['Закрыто за 7 дней', Number(summary.completed_7d || 0)],
    ['Активные пользователи 7д', Number(summary.active_users_7d || 0)],
    ['Инциденты ИБ 7д', Number(summary.security_incidents_7d || 0)],
  ];
  items.forEach(([label, value]) => {
    const kpi = document.createElement('div');
    kpi.className = 'task report-kpi';
    kpi.innerHTML = `<small>${esc(String(label))}</small><strong>${Number(value)}</strong>`;
    wrap.appendChild(kpi);
  });
  return wrap;
}

function reportInsightsCard(summary, management) {
  const openTasks = Number(summary?.open_tasks || 0);
  const overdueTasks = Number(summary?.overdue_tasks || 0);
  const pendingReview = Number(summary?.pending_review_tasks || 0);
  const created = Number(management?.plan_fact?.created || 0);
  const completed = Number(management?.plan_fact?.completed || 0);
  const completionRate = created > 0 ? Math.round((completed / created) * 100) : Number(management?.plan_fact?.completion_rate || 0);
  const overdueShare = openTasks > 0 ? Math.round((overdueTasks / openTasks) * 100) : 0;
  const reviewShare = openTasks > 0 ? Math.round((pendingReview / openTasks) * 100) : 0;
  const flaggedEmployees = Number(management?.execution_control?.summary?.flagged || 0);
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = `
    <strong>Сводка по процессу</strong>
    <div class="report-insight-grid">
      <div class="report-insight"><small>Процент закрытия в периоде</small><div><strong>${completionRate}%</strong></div></div>
      <div class="report-insight"><small>Доля просроченных среди открытых</small><div><strong>${overdueShare}%</strong></div></div>
      <div class="report-insight"><small>Доля задач на проверке</small><div><strong>${reviewShare}%</strong></div></div>
      <div class="report-insight"><small>Создано / закрыто</small><div><strong>${created} / ${completed}</strong></div></div>
      <div class="report-insight"><small>Сотрудников с флагами риска</small><div><strong>${flaggedEmployees}</strong></div></div>
    </div>
  `;
  return card;
}

function reportWeeklyChartCard(rows) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Динамика за недели</strong>';
  const body = document.createElement('div');
  body.className = 'report-line-chart report-scroll';
  const safeRows = (rows || []).slice(-10);
  if (!safeRows.length) {
    body.innerHTML = '<div class="hint">Нет данных.</div>';
    card.appendChild(body);
    return card;
  }
  const maxVal = Math.max(
    ...safeRows.map((r) => Math.max(Number(r.overdue || 0), Number(r.pending_review || 0), Number(r.security_incidents_7d || 0))),
    1,
  );
  safeRows.forEach((r) => {
    const overdue = Number(r.overdue || 0);
    const pending = Number(r.pending_review || 0);
    const incidents = Number(r.security_incidents_7d || 0);
    const line = document.createElement('div');
    line.className = 'report-line-row';
    line.innerHTML = `
      <span class="report-line-label">${esc((r.period || '').slice(5) || r.period || '-')}</span>
      <div>
        <div class="report-line-track"><div class="report-line-fill" style="width:${Math.max(4, Math.round((overdue / maxVal) * 100))}%; background:#c74c4c"></div></div>
        <div class="report-line-track" style="margin-top:4px"><div class="report-line-fill" style="width:${Math.max(4, Math.round((pending / maxVal) * 100))}%; background:#2f5f93"></div></div>
        <div class="report-line-track" style="margin-top:4px"><div class="report-line-fill" style="width:${Math.max(4, Math.round((incidents / maxVal) * 100))}%; background:#7a4f9e"></div></div>
      </div>
      <small>П:${pending} • Пр:${overdue} • ИБ:${incidents}</small>
    `;
    body.appendChild(line);
  });
  card.appendChild(body);
  return card;
}

function reportDepartmentHealthCard(rows) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Загрузка отделов</strong>';
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  const safe = (rows || []).slice(0, 12);
  if (!safe.length) {
    body.innerHTML = '<div class="hint">Нет данных.</div>';
    card.appendChild(body);
    return card;
  }
  safe.forEach((r) => {
    const open = Number(r.open_tasks || 0);
    const overdue = Number(r.overdue_tasks || 0);
    const pending = Number(r.pending_review || 0);
    const risk = open > 0 ? Math.round((overdue / open) * 100) : 0;
    const row = document.createElement('div');
    row.className = 'report-trend-line';
    row.innerHTML = `
      <small>${esc(r.department || 'Без отдела')}</small>
      <small>Открыто: ${open} • Просрочено: ${overdue} • На проверке: ${pending} • Риск: ${risk}%</small>
    `;
    body.appendChild(row);
  });
  card.appendChild(body);
  return card;
}

function reportTrendCard(rows) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Недельный тренд</strong>';
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  if (!rows?.length) {
    body.innerHTML = '<div class="hint">Недостаточно данных по неделям.</div>';
    card.appendChild(body);
    return card;
  }
  rows.forEach((r) => {
    const line = document.createElement('div');
    line.className = 'report-trend-line';
    line.innerHTML = `
      <small>${esc(r.period || '')}</small>
      <small>Просрочки: ${Number(r.overdue || 0)} • На проверке: ${Number(r.pending_review || 0)} • Инциденты: ${Number(r.security_incidents_7d || 0)}</small>
    `;
    body.appendChild(line);
  });
  card.appendChild(body);
  return card;
}

function reportMonthlyCard(rows) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Помесячный тренд</strong>';
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  if (!rows?.length) {
    body.innerHTML = '<div class="hint">Недостаточно данных по месяцам.</div>';
    card.appendChild(body);
    return card;
  }
  rows.forEach((r) => {
    const line = document.createElement('div');
    line.className = 'report-trend-line';
    line.innerHTML = `
      <small>${esc(r.month || '')}</small>
      <small>Создано: ${Number(r.created || 0)} • Закрыто в месяц создания: ${Number(r.completed || 0)} • Просрочено (текущее): ${Number(r.overdue_open || 0)}</small>
    `;
    body.appendChild(line);
  });
  card.appendChild(body);
  return card;
}

function reportKanbanCard(kanban) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Этапы задач и лимиты нагрузки</strong>';
  const body = document.createElement('div');
  body.className = 'stack';
  const columns = Array.isArray(kanban?.columns) ? kanban.columns : [];
  if (!columns.length) {
    body.innerHTML = '<div class="hint">Нет данных по колонкам.</div>';
    card.appendChild(body);
    return card;
  }

  const columnsLine = document.createElement('div');
  columnsLine.className = 'report-grid-compact';
  columns.forEach((col) => {
    const box = document.createElement('div');
    box.className = 'task';
    box.innerHTML = `<small>${esc(statusLabel(col.status || ''))}</small><strong>${Number(col.count || 0)}</strong>`;
    columnsLine.appendChild(box);
  });
  body.appendChild(columnsLine);

  const limitUser = Number(kanban?.wip_limits?.user || 0);
  const limitDep = Number(kanban?.wip_limits?.department || 0);
  const overloadedUsers = (kanban?.assignee_wip || []).filter((x) => x.overloaded).slice(0, 6);
  const overloadedDeps = (kanban?.department_wip || []).filter((x) => x.overloaded).slice(0, 6);
  const overload = document.createElement('div');
  overload.className = 'task';
  overload.innerHTML = `
    <div class="report-kpi-grid">
      <div class="report-kpi"><small>Лимит на сотрудника</small><strong>${limitUser || '-'}</strong></div>
      <div class="report-kpi"><small>Лимит на отдел</small><strong>${limitDep || '-'}</strong></div>
      <div class="report-kpi"><small>Перегруж. сотрудники</small><strong>${overloadedUsers.length}</strong></div>
      <div class="report-kpi"><small>Перегруж. отделы</small><strong>${overloadedDeps.length}</strong></div>
    </div>
    <small>Сотрудники: ${overloadedUsers.length ? overloadedUsers.map((u) => `${esc(u.full_name)} (${Number(u.open_tasks || 0)})`).join(', ') : 'нет'}</small>
    <small>Отделы: ${overloadedDeps.length ? overloadedDeps.map((d) => `${esc(d.department)} (${Number(d.open_tasks || 0)})`).join(', ') : 'нет'}</small>
  `;
  body.appendChild(overload);
  card.appendChild(body);
  return card;
}

function reportSlaCard(sla) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Сроки и скорость исполнения</strong>';
  const body = document.createElement('div');
  body.className = 'stack';
  const overdue = Number(sla?.overdue_open || 0);
  const due24 = Number(sla?.due_next_24h || 0);
  const lead = Number(sla?.avg_lead_hours_90d || 0);
  const cycle = Number(sla?.avg_cycle_hours_90d || 0);
  const mttr = Number(sla?.mttr_hours_90d || 0);
  body.innerHTML = `
    <div class="report-kpi-grid">
      <div class="report-kpi"><small>Просрочено</small><strong>${overdue}</strong></div>
      <div class="report-kpi"><small>Дедлайн ≤24ч</small><strong>${due24}</strong></div>
      <div class="report-kpi"><small>Lead time (ч)</small><strong>${lead}</strong></div>
      <div class="report-kpi"><small>MTTR (ч)</small><strong>${mttr}</strong></div>
    </div>
    <div class="task">
      <small>Скорость исполнения: активный цикл ${cycle}ч из общего lead ${lead}ч</small>
      <div class="report-bar-track"><div class="report-bar-fill" style="width:${lead > 0 ? Math.max(1, Math.min(100, Math.round((cycle / lead) * 100))) : 0}%; background:#2f5f93"></div></div>
    </div>
  `;
  card.appendChild(body);
  return card;
}

function reportPlanFactCard(planFact) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>План-факт</strong>';
  const body = document.createElement('div');
  body.className = 'stack';
  const completion = Number(planFact?.completion_rate || 0);
  const weeklyEstimate = Number(planFact?.weekly?.estimate_hours || 0);
  const weeklySpent = Number(planFact?.weekly?.spent_hours || 0);
  const monthlyEstimate = Number(planFact?.monthly?.estimate_hours || 0);
  const monthlySpent = Number(planFact?.monthly?.spent_hours || 0);
  const weeklyFactPct = weeklyEstimate > 0 ? Math.round((weeklySpent / weeklyEstimate) * 100) : 0;
  const monthlyFactPct = monthlyEstimate > 0 ? Math.round((monthlySpent / monthlyEstimate) * 100) : 0;
  body.innerHTML = `
    <div class="report-kpi-grid">
      <div class="report-kpi"><small>Создано</small><strong>${Number(planFact?.created || 0)}</strong></div>
      <div class="report-kpi"><small>Закрыто</small><strong>${Number(planFact?.completed || 0)}</strong></div>
      <div class="report-kpi"><small>Доработки</small><strong>${Number(planFact?.rework || 0)}</strong></div>
      <div class="report-kpi"><small>Закрытие</small><strong>${completion}%</strong></div>
    </div>
    <div class="task"><small>Период: ${esc(planFact?.period === 'month' ? 'месяц' : 'неделя')}</small></div>
    <div class="task"><small>7 дней план/факт часов: ${weeklyEstimate} / ${weeklySpent}</small><div class="report-bar-track"><div class="report-bar-fill" style="width:${Math.max(0, Math.min(100, weeklyFactPct))}%; background:${weeklyFactPct > 120 ? '#ba3b3b' : weeklyFactPct > 100 ? '#b67a1e' : '#2b7a4b'}"></div></div></div>
    <div class="task"><small>30 дней план/факт часов: ${monthlyEstimate} / ${monthlySpent}</small><div class="report-bar-track"><div class="report-bar-fill" style="width:${Math.max(0, Math.min(100, monthlyFactPct))}%; background:${monthlyFactPct > 120 ? '#ba3b3b' : monthlyFactPct > 100 ? '#b67a1e' : '#2b7a4b'}"></div></div></div>
  `;
  card.appendChild(body);
  return card;
}

function reportCapacityCard(capacity) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Емкость сотрудников</strong>';
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  const summary = capacity?.summary || {};
  body.innerHTML = `
    <div class="task"><small>Всего сотрудников в контуре: ${Number(summary.users_total || 0)}</small></div>
    <div class="task"><small>Перегружено: ${Number(summary.overloaded_users || 0)}</small></div>
  `;
  const list = Array.isArray(capacity?.items) ? capacity.items.slice(0, 20) : [];
  if (!list.length) {
    body.innerHTML += '<div class="hint">Нет данных по емкости.</div>';
    card.appendChild(body);
    return card;
  }
  list.forEach((it) => {
    const utilizationPct = Math.round(Number(it.utilization || 0) * 1000) / 10;
    const row = document.createElement('div');
    row.className = 'report-trend-line';
    row.innerHTML = `
      <small>${userLinkHtml(it.id, it.full_name, it.username)} • ${esc(it.department || 'Без отдела')}</small>
      <small>План ${Number(it.estimated_open_hours || 0)}ч, факт ${Number(it.spent_open_hours || 0)}ч / Недельная емкость ${Number(it.capacity_hours_week || 0)}ч • Загрузка ${utilizationPct}% • Риск ${esc(it.risk || '-')}</small>
      <div class="report-bar-track"><div class="report-bar-fill" style="width:${Math.max(0, Math.min(100, utilizationPct))}%; background:${utilizationPct >= 100 ? '#ba3b3b' : utilizationPct >= 75 ? '#b67a1e' : '#2b7a4b'}"></div></div>
    `;
    bindProfileLinks(row);
    body.appendChild(row);
  });
  card.appendChild(body);
  return card;
}

function reportExecutionControlCard(executionControl) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Контроль исполнения</strong>';
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  const summary = executionControl?.summary || {};
  body.innerHTML = `
    <div class="report-kpi-grid">
      <div class="report-kpi"><small>Сотрудники</small><strong>${Number(summary.employees || 0)}</strong></div>
      <div class="report-kpi"><small>С флагами</small><strong>${Number(summary.flagged || 0)}</strong></div>
      <div class="report-kpi"><small>Высокий риск</small><strong>${Number(summary.high_risk || 0)}</strong></div>
      <div class="report-kpi"><small>Низкий риск</small><strong>${Math.max(0, Number(summary.employees || 0) - Number(summary.flagged || 0))}</strong></div>
    </div>
  `;
  const items = Array.isArray(executionControl?.items) ? executionControl.items.slice(0, 30) : [];
  if (!items.length) {
    body.innerHTML += '<div class="hint">Данные контроля исполнения пока отсутствуют.</div>';
    card.appendChild(body);
    return card;
  }
  items.forEach((it) => {
    const flags = Array.isArray(it.flags) && it.flags.length
      ? it.flags.map((f) => esc(f)).join(' | ')
      : 'Флаги не выявлены';
    const row = document.createElement('div');
    row.className = 'task';
    row.innerHTML = `
      <small>${userLinkHtml(it.user_id, it.full_name, it.username)} • ${esc(it.department || 'Без отдела')} • Риск ${esc(it.risk || 'low')}</small>
      <small>Открытых: ${Number(it.open_tasks || 0)} • Просрочено: ${Number(it.overdue_open || 0)} (${Number(it.overdue_rate_pct || 0)}%) • Нет прогресса >24ч: ${Number(it.no_progress_24h || 0)}</small>
      <small>Start lag: ${Number(it.start_lag_h || 0)}ч • Cycle: ${Number(it.cycle_h || 0)}ч • Rework rate: ${Number(it.rework_rate_pct || 0)}% • Отклонение план/факт: ${Number(it.plan_fact_deviation_pct || 0)}%</small>
      <small>Worklog за 7д: ${Number(it.worklog_entries_7d || 0)} записей / ${Number(it.worklog_hours_7d || 0)}ч • Без worklog в работе: ${Number(it.in_progress_without_worklog || 0)} • Перерасход без артефакта: ${Number(it.overspend_without_artifact || 0)}</small>
      <small>${flags}</small>
    `;
    bindProfileLinks(row);
    body.appendChild(row);
  });
  card.appendChild(body);
  return card;
}

function fillReportsManagementOptions(management) {
  const users = Array.isArray(management?.options?.users) ? management.options.users : [];
  const tasks = Array.isArray(management?.options?.tasks) ? management.options.tasks : [];

  if (E.goalOwner) {
    E.goalOwner.innerHTML = users.map((u) => `<option value="${Number(u.id)}">${esc(u.full_name)} (@${esc(u.username)})</option>`).join('');
    if (state.user?.id && users.some((u) => Number(u.id) === Number(state.user.id))) {
      E.goalOwner.value = String(state.user.id);
    }
  }
  if (E.riskOwner) {
    E.riskOwner.innerHTML = users.map((u) => `<option value="${Number(u.id)}">${esc(u.full_name)} (@${esc(u.username)})</option>`).join('');
    if (state.user?.id && users.some((u) => Number(u.id) === Number(state.user.id))) {
      E.riskOwner.value = String(state.user.id);
    }
  }
  if (E.riskTask) {
    E.riskTask.innerHTML = tasks.map((t) => `<option value="${Number(t.id)}">${esc(t.title)} • ${esc(t.assigned_name)} (@${esc(t.assigned_username)})</option>`).join('');
  }
}

async function loadProfileSessions() {
  if (!E.profileSessionsList) return;
  const sessions = await api('/api/security/sessions');
  E.profileSessionsList.innerHTML = '';
  if (E.profileSessionsToggle) {
    E.profileSessionsToggle.textContent = state.profileSessionsExpanded
      ? `Скрыть активные сессии (${sessions.items.length})`
      : `Показать активные сессии (${sessions.items.length})`;
  }
  if (E.profileSessionsWrap) {
    E.profileSessionsWrap.classList.toggle('hidden', !state.profileSessionsExpanded);
  }
  if (!sessions.items.length) {
    E.profileSessionsList.innerHTML = '<div class="hint">Активных сессий не найдено.</div>';
    return;
  }
  sessions.items.forEach((it) => {
    const div = document.createElement('div');
    div.className = 'task';
    const uaShort = it.user_agent ? `${String(it.user_agent).slice(0, 96)}${String(it.user_agent).length > 96 ? '...' : ''}` : 'не указан';
    div.innerHTML = `
      <strong>${it.is_current ? 'Текущая сессия' : 'Дополнительная сессия'}</strong>
      <div><small>Создана: ${formatDateTime(it.created_at)} | Истекает: ${formatDateTime(it.expires_at)}</small></div>
      <div><small>IP: ${esc(it.ip_address || '-')} | Device: ${esc(it.device_id || '-')}</small></div>
      <div><small>UA: ${esc(uaShort)}</small></div>
      ${it.is_current ? '<small>Эта сессия используется сейчас.</small>' : '<button class="ghost" data-revoke>Завершить сессию</button>'}
    `;
    div.querySelector('[data-revoke]')?.addEventListener('click', async () => {
      await api(`/api/security/sessions/${it.session_id}`, { method: 'DELETE' });
      toast('Сессия завершена');
      await loadProfileSessions();
      if (state.view === 'security') await loadSecurity();
    });
    E.profileSessionsList.appendChild(div);
  });
}

function reportGoalsCard(goals, management) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Цели и прогресс</strong>';
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  const summary = goals?.summary || {};
  body.innerHTML = `
    <div class="report-kpi-grid">
      <div class="report-kpi"><small>Всего целей</small><strong>${Number(summary.total || 0)}</strong></div>
      <div class="report-kpi"><small>Активные</small><strong>${Number(summary.active || 0)}</strong></div>
      <div class="report-kpi"><small>Завершенные</small><strong>${Number(summary.completed || 0)}</strong></div>
      <div class="report-kpi"><small>В прогрессе</small><strong>${Math.max(0, Number(summary.total || 0) - Number(summary.completed || 0))}</strong></div>
    </div>
  `;

  const items = Array.isArray(goals?.items) ? goals.items : [];
  if (!items.length) {
    body.innerHTML += '<div class="hint">Целей пока нет.</div>';
    card.appendChild(body);
    return card;
  }
  const taskOptions = Array.isArray(management?.options?.tasks) ? management.options.tasks : [];
  items.slice(0, 30).forEach((g) => {
    const progress = Number(g.progress_percent || 0);
    const progressColor = progress >= 80 ? '#2b7a4b' : progress >= 50 ? '#b67a1e' : '#ba3b3b';
    const row = document.createElement('div');
    row.className = 'task';
    row.innerHTML = `
      <strong>${esc(g.title)}</strong>
      <div><small>Владелец: ${g.owner_user_id ? userLinkHtml(g.owner_user_id, g.owner_name || 'Пользователь', g.owner_username || '') : 'не назначен'} • Статус: ${esc(g.status)}</small></div>
      <div class="report-bar-track"><div class="report-bar-fill" style="width:${Math.max(0, Math.min(100, progress))}%; background:${progressColor}"></div></div>
      <div><small>Прогресс: ${progress}% • Связанные задачи: ${Number(g.linked_done || 0)}/${Number(g.linked_tasks || 0)}</small></div>
      <div class="row">
        <select data-goal-status>
          <option value="active" ${g.status === 'active' ? 'selected' : ''}>Активна</option>
          <option value="on_hold" ${g.status === 'on_hold' ? 'selected' : ''}>На паузе</option>
          <option value="completed" ${g.status === 'completed' ? 'selected' : ''}>Завершена</option>
        </select>
        <input data-goal-current type="number" min="0" max="1000000" value="${Number(g.current_value || 0)}" />
        <button data-goal-save class="ghost" type="button">Сохранить</button>
        <button data-goal-del class="ghost" type="button">Удалить</button>
      </div>
      <div class="row">
        <select data-goal-task-link>
          <option value="">Привязать задачу</option>
          ${taskOptions.map((t) => `<option value="${Number(t.id)}">${esc(t.title)}</option>`).join('')}
        </select>
        <button data-goal-link class="ghost" type="button">Привязать</button>
      </div>
    `;
    bindProfileLinks(row);
    row.querySelector('[data-goal-save]')?.addEventListener('click', async () => {
      const status = row.querySelector('[data-goal-status]')?.value || 'active';
      const currentValue = Number(row.querySelector('[data-goal-current]')?.value || 0);
      await api(`/api/reports/goals/${g.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status, current_value: currentValue }),
      });
      toast('Цель обновлена');
      await loadReports();
    });
    row.querySelector('[data-goal-del]')?.addEventListener('click', async () => {
      if (!confirm('Удалить цель?')) return;
      await api(`/api/reports/goals/${g.id}`, { method: 'DELETE' });
      toast('Цель удалена');
      await loadReports();
    });
    row.querySelector('[data-goal-link]')?.addEventListener('click', async () => {
      const taskId = Number(row.querySelector('[data-goal-task-link]')?.value || 0);
      if (!taskId) {
        toast('Выберите задачу для привязки', true);
        return;
      }
      await api(`/api/reports/goals/${g.id}/links`, {
        method: 'POST',
        body: JSON.stringify({ task_id: taskId }),
      });
      toast('Задача привязана к цели');
      await loadReports();
    });
    body.appendChild(row);
  });
  card.appendChild(body);
  return card;
}

function reportRisksCard(risks) {
  const card = document.createElement('div');
  card.className = 'task report-card';
  card.innerHTML = '<strong>Реестр рисков</strong>';
  const body = document.createElement('div');
  body.className = 'stack report-scroll';
  const summary = risks?.summary || {};
  const highOpen = Number(summary.high_open || 0);
  const open = Number(summary.open || 0);
  const highShare = open > 0 ? Math.round((highOpen / open) * 100) : 0;
  body.innerHTML = `
    <div class="report-kpi-grid">
      <div class="report-kpi"><small>Всего рисков</small><strong>${Number(summary.total || 0)}</strong></div>
      <div class="report-kpi"><small>Открытые</small><strong>${open}</strong></div>
      <div class="report-kpi"><small>Высокие (открытые)</small><strong>${highOpen}</strong></div>
      <div class="report-kpi"><small>Реакция ≤ 72ч</small><strong>${Number(summary.due_soon_72h || 0)}</strong></div>
    </div>
    <div class="task">
      <small>Доля высоких среди открытых: ${highShare}%</small>
      <div class="report-bar-track"><div class="report-bar-fill" style="width:${Math.max(0, Math.min(100, highShare))}%; background:${highShare >= 50 ? '#ba3b3b' : highShare >= 25 ? '#b67a1e' : '#2b7a4b'}"></div></div>
    </div>
  `;
  const items = Array.isArray(risks?.items) ? risks.items : [];
  if (!items.length) {
    body.innerHTML += '<div class="hint">Риски не добавлены.</div>';
    card.appendChild(body);
    return card;
  }
  items.slice(0, 40).forEach((r) => {
    const score = Number(r.risk_score || 0);
    const scorePct = Math.round((score / 25) * 100);
    const scoreColor = score >= 16 ? '#ba3b3b' : score >= 9 ? '#b67a1e' : '#2b7a4b';
    const row = document.createElement('div');
    row.className = 'task';
    row.innerHTML = `
      <strong>${esc(r.title)}</strong>
      <div><small>Задача: ${esc(r.task_title || '-')} | Уровень: ${score} (${Number(r.probability || 0)}x${Number(r.impact || 0)})</small></div>
      <div class="report-bar-track"><div class="report-bar-fill" style="width:${Math.max(0, Math.min(100, scorePct))}%; background:${scoreColor}"></div></div>
      <div><small>Владелец: ${r.owner_user_id ? userLinkHtml(r.owner_user_id, r.owner_name || 'Пользователь', r.owner_username || '') : 'не назначен'} | Дедлайн реакции: ${r.response_deadline ? esc(formatDateTime(r.response_deadline)) : '-'}</small></div>
      <div class="row">
        <select data-risk-status>
          <option value="open" ${r.status === 'open' ? 'selected' : ''}>Открыт</option>
          <option value="mitigated" ${r.status === 'mitigated' ? 'selected' : ''}>Снижен</option>
          <option value="accepted" ${r.status === 'accepted' ? 'selected' : ''}>Принят</option>
          <option value="closed" ${r.status === 'closed' ? 'selected' : ''}>Закрыт</option>
        </select>
        <button data-risk-save class="ghost" type="button">Сохранить</button>
        <button data-risk-del class="ghost" type="button">Удалить</button>
      </div>
    `;
    bindProfileLinks(row);
    row.querySelector('[data-risk-save]')?.addEventListener('click', async () => {
      const status = row.querySelector('[data-risk-status]')?.value || 'open';
      await api(`/api/reports/risks/${r.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      toast('Риск обновлен');
      await loadReports();
    });
    row.querySelector('[data-risk-del]')?.addEventListener('click', async () => {
      if (!confirm('Удалить риск?')) return;
      await api(`/api/reports/risks/${r.id}`, { method: 'DELETE' });
      toast('Риск удален');
      await loadReports();
    });
    body.appendChild(row);
  });
  card.appendChild(body);
  return card;
}

async function loadReports() {
  if (E.reportsPeriod && state.reportsPeriod) E.reportsPeriod.value = state.reportsPeriod;
  const period = E.reportsPeriod?.value || state.reportsPeriod || 'week';
  state.reportsPeriod = period;
  const [data, management] = await Promise.all([
    api('/api/reports/overview'),
    api(`/api/reports/management?period=${encodeURIComponent(period)}`),
  ]);
  state.reportsData = data;
  state.reportsManagementData = management;

  E.reportsSummary.innerHTML = '';
  E.reportsStatus.innerHTML = '';
  E.reportsPriority.innerHTML = '';
  E.reportsDepartments.innerHTML = '';
  E.reportsEmployees.innerHTML = '';
  E.reportsTrend.innerHTML = '';
  E.reportsMonthly.innerHTML = '';
  E.reportsKanban.innerHTML = '';
  E.reportsSla.innerHTML = '';
  E.reportsPlanFact.innerHTML = '';
  E.reportsCapacity.innerHTML = '';
  E.reportsExecution.innerHTML = '';
  E.reportsGoals.innerHTML = '';
  E.reportsRisks.innerHTML = '';

  E.reportsSummary.appendChild(reportSummaryCards(data.summary || {}));
  E.reportsSummary.appendChild(reportInsightsCard(data.summary || {}, management || {}));
  E.reportsStatus.appendChild(reportBarCard(
    'Распределение задач по статусам',
    data.status_breakdown || [],
    (r) => statusLabel(r.status),
    'count',
    '#2f5f93',
  ));
  E.reportsPriority.appendChild(reportBarCard(
    'Распределение открытых задач по приоритетам',
    data.priority_breakdown || [],
    (r) => priorityLabel(r.priority),
    'count',
    '#d06a2d',
  ));
  E.reportsDepartments.appendChild(reportBarCard(
    'Загрузка отделов (открытые задачи)',
    data.department_workload || [],
    (r) => r.department || 'Без отдела',
    'open_tasks',
    '#316a4a',
  ));
  E.reportsEmployees.appendChild(reportBarCard(
    'Топ сотрудников по загрузке',
    data.top_employees || [],
    (r) => `${r.full_name || ''} (@${r.username || ''})`,
    'open_tasks',
    '#7a4f9e',
  ));
  E.reportsTrend.appendChild(reportTrendCard(data.weekly_trend || []));
  E.reportsTrend.appendChild(reportWeeklyChartCard(data.weekly_trend || []));
  E.reportsDepartments.appendChild(reportDepartmentHealthCard(data.department_workload || []));
  E.reportsMonthly.appendChild(reportMonthlyCard(data.monthly_trend || []));

  E.reportsKanban.appendChild(reportKanbanCard(management.kanban || {}));
  E.reportsSla.appendChild(reportSlaCard(management.sla || {}));
  E.reportsPlanFact.appendChild(reportPlanFactCard(management.plan_fact || {}));
  E.reportsCapacity.appendChild(reportCapacityCard(management.capacity || {}));
  E.reportsExecution.appendChild(reportExecutionControlCard(management.execution_control || {}));
  E.reportsGoals.appendChild(reportGoalsCard(management.goals || {}, management || {}));
  E.reportsRisks.appendChild(reportRisksCard(management.risks || {}));
  fillReportsManagementOptions(management || {});
}

function notificationNode(item, opts = {}) {
  const allowMarkRead = Boolean(opts.allowMarkRead);
  const onMarkRead = typeof opts.onMarkRead === 'function' ? opts.onMarkRead : null;
  const div = document.createElement('div');
  div.className = 'task';
  const created = item.created_at ? formatDateTime(item.created_at) : '';
  const status = item.is_read ? 'прочитано' : 'новое';
  const controls = allowMarkRead && !item.is_read
    ? '<div class="row"><button data-mark-read class="ghost" type="button">Прочитано</button></div>'
    : '';
  div.innerHTML = `
    <strong>${esc(item.title || 'Уведомление')}</strong>
    <div>${esc(item.message || '')}</div>
    <small>${esc(created)} • ${esc(status)}</small>
    ${controls}
  `;
  const markBtn = div.querySelector('[data-mark-read]');
  if (markBtn && onMarkRead) {
    markBtn.onclick = async () => {
      markBtn.disabled = true;
      try {
        await onMarkRead(item);
      } finally {
        markBtn.disabled = false;
      }
    };
  }
  return div;
}

function renderNotificationsList(target, items, emptyText, limit = 0, opts = {}) {
  if (!target) return;
  target.innerHTML = '';
  const list = limit > 0 ? items.slice(0, limit) : items;
  if (!list.length) {
    target.innerHTML = `<div class="hint">${esc(emptyText)}</div>`;
    return;
  }
  list.forEach((it) => target.appendChild(notificationNode(it, opts)));
}

async function loadNotifications() {
  if (!state.user) return;
  const data = await api('/api/notifications?unread_only=true');
  state.notifications = data.items || [];
  state.notificationsUnread = Number(data.unread || state.notifications.length || 0);
  state.badges.notifications = state.notificationsUnread;
  renderNav();
  renderNotificationsList(
    E.notificationsList,
    state.notifications,
    'Непрочитанных уведомлений нет.',
    8,
    {
      allowMarkRead: true,
      onMarkRead: async (item) => {
        await api('/api/notifications/read', { method: 'POST', body: JSON.stringify({ ids: [Number(item.id)] }) });
        await loadNotifications();
        if (state.view === 'notifications') await loadNotificationsPage();
      },
    },
  );
  E.notificationsMarkRead?.classList.toggle('hidden', state.notificationsUnread <= 0);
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
  renderNotificationsList(E.notificationsViewList, items, emptyText, 0, {
    allowMarkRead: true,
    onMarkRead: async (item) => {
      await api('/api/notifications/read', { method: 'POST', body: JSON.stringify({ ids: [Number(item.id)] }) });
      await loadNotificationsPage();
      await loadNotifications();
    },
  });
  E.notificationsViewMarkRead.classList.toggle('hidden', state.notificationsUnread <= 0);
}

function taskHistoryItemNode(item) {
  const node = document.createElement('div');
  node.className = 'task-history-item';
  const created = item.created_at ? formatDateTime(item.created_at) : '';
  const actor = item.changed_by
    ? userLinkHtml(item.changed_by, item.actor_name || `Пользователь #${item.changed_by}`, item.actor_username || '')
    : 'Система';
  const meta = item.metadata || {};
  const statusTrail = item.to_status
    ? `<span>${statusLabel(item.from_status || 'new')} → ${statusLabel(item.to_status)}</span>`
    : '';
  const note = item.comment ? `<div>${esc(item.comment)}</div>` : '';
  const worklogMeta = item.event_type === 'worklog_added'
    ? `<div><small>Добавлено часов: +${Number(meta.hours_delta || 0)}${meta.artifact_url ? ` • Артефакт: <a href="${esc(meta.artifact_url)}" target="_blank">${esc(meta.artifact_title || 'ссылка')}</a>` : ''}</small></div>`
    : '';
  const artifactMeta = item.event_type === 'executor_artifact_updated'
    ? `<div><small>${meta.to_artifact_url ? `Новая ссылка: <a href="${esc(meta.to_artifact_url)}" target="_blank">${esc(meta.to_artifact_title || meta.to_artifact_url)}</a>` : 'Артефакт очищен'}</small></div>`
    : '';
  node.innerHTML = `
    <div class="task-history-meta">
      <strong>${esc(taskEventLabel(item.event_type))}</strong>
      <small>${esc(created)}</small>
    </div>
    <div><small>Кто: ${actor}</small></div>
    ${statusTrail ? `<div><small>${statusTrail}</small></div>` : ''}
    ${note}
    ${worklogMeta}
    ${artifactMeta}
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

function workloadText(w) {
  if (!w) return 'Нет данных по загрузке';
  const active = Number(w.active_tasks || 0);
  const pending = Number(w.pending_review_tasks || 0);
  const overdue = Number(w.overdue_tasks || 0);
  const estimate = Number(w.estimate_open_hours || 0);
  const spent = Number(w.spent_open_hours || 0);
  return `Активных: ${active}, на проверке: ${pending}, просрочено: ${overdue}, план/факт: ${estimate}ч / ${spent}ч`;
}

function userRoleDisplay(userObj) {
  if (Boolean(userObj?.is_org_head)) return 'Начальник подразделения';
  return roleLabel(userObj?.role || 'employee');
}

function applyTaskAssigneeOptionLabels() {
  const applyToSelect = (selectEl) => {
    if (!selectEl) return;
    Array.from(selectEl.options || []).forEach((opt) => {
      const uid = Number(opt.value || 0);
      const baseUser = state.users.find((u) => Number(u.id) === uid);
      if (!baseUser) return;
      const wl = state.taskWorkloadByUser[String(uid)] || {};
      opt.textContent = `${baseUser.full_name} (@${baseUser.username}) — ${workloadText(wl)}`;
    });
  };
  applyToSelect(E.taskAssignee);
  applyToSelect(E.taskTemplateAssignee);
}

function updateTaskTemplateScheduleControls() {
  if (!E.taskTemplateSchedule || !E.taskTemplateWeekday || !E.taskTemplateDay) return;
  const schedule = E.taskTemplateSchedule.value || 'weekly';
  const isWeekly = schedule === 'weekly';
  E.taskTemplateWeekday.classList.toggle('hidden', !isWeekly);
  E.taskTemplateDay.classList.toggle('hidden', isWeekly);
}

function taskTemplateScheduleLabel(t) {
  if (t.schedule_type === 'weekly') {
    const names = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];
    const idx = Number(t.weekday ?? -1);
    const day = idx >= 0 && idx <= 6 ? names[idx] : '?';
    return `Еженедельно (${day}, ${String(t.due_hour).padStart(2, '0')}:00)`;
  }
  return `Ежемесячно (${Number(t.day_of_month || 1)} числа, ${String(t.due_hour).padStart(2, '0')}:00)`;
}

function taskTemplateNode(t) {
  const div = document.createElement('div');
  div.className = 'task';
  div.innerHTML = `
    <strong>${esc(t.title)}</strong>
    <div>${esc(t.description || '')}</div>
    <small>Исполнитель: ${userLinkHtml(t.assigned_to, t.assigned_name, t.assigned_username)} | Приоритет: ${priorityLabel(t.priority)} | Расписание: ${esc(taskTemplateScheduleLabel(t))}</small>
    <div><small>Статус: ${t.is_active ? 'активен' : 'отключен'} | Последний период: ${esc(t.last_period_key || '—')}</small></div>
    <div class="row">
      <button data-run type="button">Создать задачу сейчас</button>
      <button data-toggle class="ghost" type="button">${t.is_active ? 'Отключить' : 'Включить'}</button>
      <button data-del class="ghost" type="button">Удалить</button>
    </div>
  `;
  bindProfileLinks(div);
  div.querySelector('[data-run]')?.addEventListener('click', async () => {
    await api(`/api/task-templates/${t.id}/run`, { method: 'POST' });
    toast('Задача создана из шаблона');
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-toggle]')?.addEventListener('click', async () => {
    await api(`/api/task-templates/${t.id}`, { method: 'PATCH', body: JSON.stringify({ is_active: !t.is_active }) });
    await loadTaskTemplates();
  });
  div.querySelector('[data-del]')?.addEventListener('click', async () => {
    if (!confirm('Удалить шаблон регулярной задачи?')) return;
    await api(`/api/task-templates/${t.id}`, { method: 'DELETE' });
    await loadTaskTemplates();
  });
  return div;
}

async function loadTaskTemplates() {
  if (!E.taskTemplatesWrap || !E.taskTemplateList) return;
  if (state.user?.role !== 'admin') {
    E.taskTemplatesWrap.classList.add('hidden');
    return;
  }
  E.taskTemplatesWrap.classList.remove('hidden');
  updateTaskTemplateScheduleControls();
  const data = await api('/api/task-templates');
  state.taskTemplates = data.items || [];
  E.taskTemplateList.innerHTML = '';
  if (!state.taskTemplates.length) {
    const empty = document.createElement('div');
    empty.className = 'hint';
    empty.textContent = 'Шаблонов пока нет.';
    E.taskTemplateList.appendChild(empty);
    return;
  }
  state.taskTemplates.forEach((t) => E.taskTemplateList.appendChild(taskTemplateNode(t)));
}

function updateTaskAssigneeLoadHint() {
  if (!E.taskAssigneeLoad || !E.taskAssignee) return;
  const uid = Number(E.taskAssignee.value || 0);
  if (!uid) {
    E.taskAssigneeLoad.textContent = '';
    return;
  }
  const wl = state.taskWorkloadByUser[String(uid)] || {};
  E.taskAssigneeLoad.textContent = `Текущая загрузка выбранного сотрудника: ${workloadText(wl)}`;
}

function updateTaskRequestTargetLoadHint() {
  if (!E.taskRequestTargetLoad || !E.taskRequestTarget) return;
  const selected = E.taskRequestTarget.selectedOptions?.[0];
  if (!selected) {
    E.taskRequestTargetLoad.textContent = '';
    return;
  }
  let wl = {};
  if (selected.dataset.workload) {
    try {
      wl = JSON.parse(selected.dataset.workload);
    } catch {
      wl = {};
    }
  }
  E.taskRequestTargetLoad.textContent = `Текущая загрузка подчиненного: ${workloadText(wl)}`;
}

function renderTaskWorkloadPanel() {
  if (!E.taskWorkloadPanel) return;
  E.taskWorkloadPanel.innerHTML = '';
  const canSee = state.user?.role === 'admin' || state.user?.is_org_head;
  if (!canSee) return;
  const deps = Array.isArray(state.taskDepartmentsLoad) ? state.taskDepartmentsLoad : [];
  if (!deps.length) return;
  const block = document.createElement('div');
  block.className = 'task';
  const rows = deps
    .slice(0, 8)
    .map((d) => {
      const dep = esc(String(d.department || 'Без отдела'));
      return `${dep}: активных ${Number(d.active_tasks || 0)}, просрочено ${Number(d.overdue_tasks || 0)}, создано за 7д ${Number(d.created_7d || 0)}, закрыто за 7д ${Number(d.completed_7d || 0)}`;
    })
    .join(' | ');
  block.innerHTML = `<strong>Загруженность отделов (7 дней)</strong><div><small>${rows}</small></div>`;
  E.taskWorkloadPanel.appendChild(block);
}

async function refreshTaskWorkloadContext() {
  try {
    const data = await api('/api/tasks/workload');
    const workloadByUser = {};
    (data.items || []).forEach((item) => {
      workloadByUser[String(item.id)] = item.workload || {};
    });
    state.taskWorkloadByUser = workloadByUser;
    state.taskDepartmentsLoad = data.departments || [];
  } catch {
    state.taskWorkloadByUser = {};
    state.taskDepartmentsLoad = [];
  }
}

function taskNode(t) {
  const div = document.createElement('div');
  div.className = 'task';
  const isEmployeeEditor = t.can_edit && state.user.role !== 'admin';
  const isAdminEditor = t.can_edit && state.user.role === 'admin';
  const acceptorOptions = state.user.role === 'admin'
    ? state.users
      .filter((u) => u.is_active)
      .map((u) => `<option value="${Number(u.id)}" ${Number(t.acceptor_id || 0) === Number(u.id) ? 'selected' : ''}>${esc(u.full_name)} (@${esc(u.username)})</option>`)
      .join('')
    : '';
  const employeeCurrentState = ['in_progress', 'pending_review'].includes(t.status)
    ? ''
    : `<option value="${esc(t.status)}" selected disabled>${statusLabel(t.status)}</option>`;
  const employeeControls = isEmployeeEditor
    ? `
      <div class="form-col max-500">
        <label class="field-labeled">
          <span>Статус задачи</span>
          <select data-status>
          ${employeeCurrentState}
          <option value="in_progress" ${t.status === 'in_progress' ? 'selected' : ''}>${statusLabel('in_progress')}</option>
          <option value="pending_review" ${t.status === 'pending_review' ? 'selected' : ''}>${statusLabel('pending_review')}</option>
          </select>
        </label>
        <label class="field-labeled">
          <span>Фактические часы (накопительно)</span>
          <input data-spent-hours type="number" min="0" max="500" step="0.5" value="${Number(t.spent_hours || 0)}" placeholder="Например: 12.5" />
        </label>
        <label class="field-labeled">
          <span>Комментарий исполнителя</span>
          <textarea data-executor-comment placeholder="Что сделано по задаче">${esc(t.executor_comment || '')}</textarea>
        </label>
        <label class="field-labeled">
          <span>Название артефакта</span>
          <input data-artifact-title placeholder="Например: Отчет о выполнении" value="${esc(t.executor_artifact_title || '')}" />
        </label>
        <label class="field-labeled">
          <span>Ссылка на артефакт</span>
          <input data-artifact-url placeholder="https://..." value="${esc(t.executor_artifact_url || '')}" />
        </label>
        <div class="row">
          <label class="field-labeled compact">
            <span>Часы в рабочую запись</span>
            <input data-worklog-hours type="number" min="0.1" max="24" step="0.1" placeholder="0.1 - 24" />
          </label>
          <button data-worklog-add class="ghost" type="button">Добавить рабочую запись</button>
        </div>
        <small class="hint">При статусе «В работе» комментарий и артефакт пойдут в рабочую запись. При «На проверке» те же поля используются для отправки на проверку (обязательны).</small>
        <button data-save class="hidden">Сохранить изменения</button>
        ${t.status === 'overdue' ? '<button data-send-overdue class="ghost" type="button">Отправить просроченную на проверку</button>' : ''}
      </div>
    `
    : '';

  const adminControls = isAdminEditor
    ? `
      <label class="field-labeled">
        <span>Статус задачи</span>
        <select data-status>
        <option value="new" ${t.status === 'new' ? 'selected' : ''}>${statusLabel('new')}</option>
        <option value="overdue" ${t.status === 'overdue' ? 'selected' : ''}>${statusLabel('overdue')}</option>
        <option value="in_progress" ${t.status === 'in_progress' ? 'selected' : ''}>${statusLabel('in_progress')}</option>
        <option value="pending_review" ${t.status === 'pending_review' ? 'selected' : ''}>${statusLabel('pending_review')}</option>
        <option value="rework" ${t.status === 'rework' ? 'selected' : ''}>${statusLabel('rework')}</option>
        <option value="archived" ${t.status === 'archived' ? 'selected' : ''}>${statusLabel('archived')}</option>
        </select>
      </label>
      <label class="field-labeled">
        <span>Проверяющий</span>
        <select data-acceptor>${acceptorOptions}</select>
      </label>
      <label class="field-labeled">
        <span>Плановые часы</span>
        <input data-estimate-hours type="number" min="0" max="500" step="0.5" value="${Number(t.estimate_hours || 0)}" placeholder="Например: 8" />
      </label>
      <label class="field-labeled">
        <span>Фактические часы</span>
        <input data-spent-hours type="number" min="0" max="500" step="0.5" value="${Number(t.spent_hours || 0)}" placeholder="Например: 10.5" />
      </label>
      <label class="field-labeled">
        <span>Название артефакта</span>
        <input data-artifact-title placeholder="Например: Отчет" value="${esc(t.executor_artifact_title || '')}" />
      </label>
      <label class="field-labeled">
        <span>Ссылка на артефакт</span>
        <input data-artifact-url placeholder="https://..." value="${esc(t.executor_artifact_url || '')}" />
      </label>
      <button data-save class="ghost hidden">Сохранить изменения</button>
    `
    : '';

  const reviewerLine = t.reviewer_name
    ? `<small class="meta-inline"><span><strong>Проверил:</strong> ${userLinkHtml(t.reviewer_id, t.reviewer_name)}</span></small>`
    : '';
  div.innerHTML = `
    <strong>${esc(t.title)}</strong>
    <div>${esc(t.description)}</div>
    <small class="meta-inline">
      <span><strong>Исполнитель:</strong> ${userLinkHtml(t.assigned_to, t.assigned_name)}</span>
      <span><strong>Приоритет:</strong> ${priorityLabel(t.priority)}</span>
      <span><strong>Статус:</strong> ${statusLabel(t.status)}</span>
      <span><strong>Поставил:</strong> ${userLinkHtml(t.creator_id, t.creator_name)}</span>
      <span><strong>Проверяющий:</strong> ${userLinkHtml(t.acceptor_id, t.acceptor_name)}</span>
      <span><strong>План/факт:</strong> ${Number(t.estimate_hours || 0)}ч / ${Number(t.spent_hours || 0)}ч</span>
    </small>
    ${reviewerLine}
    ${t.executor_comment ? `<small class="meta-inline"><span><strong>Отчет исполнителя:</strong> ${esc(t.executor_comment)}</span></small>` : ''}
    ${t.executor_artifact_url ? `<small class="meta-inline"><span><strong>Артефакт:</strong> <a href="${esc(t.executor_artifact_url)}" target="_blank">${esc(t.executor_artifact_title || t.executor_artifact_url)}</a></span></small>` : '<small class="meta-inline"><span><strong>Артефакт:</strong> не прикреплен</span></small>'}
    <small class="meta-inline"><span><strong>Рабочих записей:</strong> ${Number(t.worklog_entries || 0)} • Часы в worklog: ${Number(t.worklog_hours || 0)}ч${t.last_worklog_at ? ` • Последняя запись: ${esc(formatDateTime(t.last_worklog_at))}` : ''}</span></small>
    ${t.review_comment ? `<small class="meta-inline"><span><strong>Комментарий проверяющего:</strong> ${esc(t.review_comment)}</span></small>` : ''}
    ${(employeeControls || adminControls) ? `<details class="task-actions"><summary>Изменить задачу</summary><div class="row">${employeeControls}${adminControls}</div></details>` : ''}
    <div class="row">
      ${t.can_review ? '<button data-approve>Подтвердить</button><button data-rework class="ghost">На доработку</button>' : ''}
      ${state.user.role === 'admin' ? '<button data-del class="ghost">Удалить</button>' : ''}
      <button data-history-toggle class="ghost">История</button>
    </div>
    <div data-history class="task-history hidden"></div>
  `;
  bindProfileLinks(div);
  const statusSelect = div.querySelector('[data-status]');
  const acceptorSelect = div.querySelector('[data-acceptor]');
  const spentHoursInput = div.querySelector('[data-spent-hours]');
  const estimateHoursInput = div.querySelector('[data-estimate-hours]');
  const executorCommentInput = div.querySelector('[data-executor-comment]');
  const artifactTitleInput = div.querySelector('[data-artifact-title]');
  const artifactUrlInput = div.querySelector('[data-artifact-url]');
  const worklogHoursInput = div.querySelector('[data-worklog-hours]');
  const saveBtn = div.querySelector('[data-save]');
  const initialStatus = statusSelect?.value || '';
  const initialAcceptor = acceptorSelect?.value || '';
  const initialSpentHours = spentHoursInput?.value || '';
  const initialEstimateHours = estimateHoursInput?.value || '';
  const initialExecutorComment = (executorCommentInput?.value || '').trim();
  const initialArtifactTitle = (artifactTitleInput?.value || '').trim();
  const initialArtifactUrl = (artifactUrlInput?.value || '').trim();

  const syncTaskSaveVisibility = () => {
    if (!saveBtn || !statusSelect) return;
    const statusChanged = statusSelect.value !== initialStatus;
    const acceptorChanged = acceptorSelect
      ? String(acceptorSelect.value || '') !== String(initialAcceptor)
      : false;
    const spentChanged = spentHoursInput
      ? String(spentHoursInput.value || '') !== String(initialSpentHours)
      : false;
    const estimateChanged = estimateHoursInput
      ? String(estimateHoursInput.value || '') !== String(initialEstimateHours)
      : false;
    const commentChanged = executorCommentInput
      ? executorCommentInput.value.trim() !== initialExecutorComment
      : false;
    const artifactTitleChanged = artifactTitleInput
      ? artifactTitleInput.value.trim() !== initialArtifactTitle
      : false;
    const artifactUrlChanged = artifactUrlInput
      ? artifactUrlInput.value.trim() !== initialArtifactUrl
      : false;
    saveBtn.classList.toggle('hidden', !(statusChanged || commentChanged || spentChanged || estimateChanged || acceptorChanged || artifactTitleChanged || artifactUrlChanged));
  };

  const syncEmployeeActionMode = () => {
    if (!isEmployeeEditor || !statusSelect) return;
    const mode = statusSelect.value;
    const worklogBtn = div.querySelector('[data-worklog-add]');
    if (worklogBtn) {
      worklogBtn.classList.toggle('hidden', mode !== 'in_progress');
    }
    if (saveBtn) {
      saveBtn.textContent = mode === 'pending_review' ? 'Отправить на проверку' : 'Сохранить изменения';
    }
  };

  statusSelect?.addEventListener('change', () => {
    syncTaskSaveVisibility();
    syncEmployeeActionMode();
  });
  acceptorSelect?.addEventListener('change', syncTaskSaveVisibility);
  spentHoursInput?.addEventListener('input', syncTaskSaveVisibility);
  estimateHoursInput?.addEventListener('input', syncTaskSaveVisibility);
  executorCommentInput?.addEventListener('input', syncTaskSaveVisibility);
  artifactTitleInput?.addEventListener('input', syncTaskSaveVisibility);
  artifactUrlInput?.addEventListener('input', syncTaskSaveVisibility);
  syncTaskSaveVisibility();
  syncEmployeeActionMode();

  div.querySelector('[data-save]')?.addEventListener('click', async () => {
    const status = statusSelect?.value;
    const payload = {};
    if (statusSelect && status !== initialStatus) payload.status = status;
    if (executorCommentInput) {
      const nextComment = executorCommentInput.value.trim();
      if (nextComment !== initialExecutorComment) payload.executor_comment = nextComment;
      if ((payload.status || status) === 'pending_review' && !(payload.executor_comment ?? nextComment)) {
        toast('Добавьте комментарий о выполненной работе перед отправкой на проверку', true);
        return;
      }
    }
    if (artifactTitleInput) {
      const nextTitle = artifactTitleInput.value.trim();
      if (nextTitle !== initialArtifactTitle) payload.executor_artifact_title = nextTitle;
    }
    if (artifactUrlInput) {
      const nextUrl = artifactUrlInput.value.trim();
      if (nextUrl !== initialArtifactUrl) payload.executor_artifact_url = nextUrl;
      const artifactCandidate = nextUrl || String(t.executor_artifact_url || '').trim();
      const worklogArtifacts = Number(t.worklog_artifacts_count || 0);
      if ((payload.status || status) === 'pending_review' && !artifactCandidate && worklogArtifacts <= 0) {
        toast('Перед отправкой на проверку добавьте ссылку на артефакт выполнения', true);
        return;
      }
    }
    if (acceptorSelect && String(acceptorSelect.value || '') !== String(initialAcceptor)) {
      payload.acceptor_user_id = Number(acceptorSelect.value || 0) || null;
    }
    if (spentHoursInput && String(spentHoursInput.value || '') !== String(initialSpentHours)) {
      payload.spent_hours = Number(spentHoursInput.value || 0);
    }
    if (estimateHoursInput && String(estimateHoursInput.value || '') !== String(initialEstimateHours)) {
      payload.estimate_hours = Number(estimateHoursInput.value || 0);
    }
    if (!Object.keys(payload).length) {
      toast('Нет изменений для сохранения');
      return;
    }
    await api(`/api/tasks/${t.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-worklog-add]')?.addEventListener('click', async () => {
    const hours = Number(String(worklogHoursInput?.value || '').replace(',', '.'));
    const comment = (executorCommentInput?.value || '').trim();
    const artifactUrl = (artifactUrlInput?.value || '').trim();
    const artifactTitle = (artifactTitleInput?.value || '').trim();
    if (!Number.isFinite(hours) || hours <= 0 || hours > 24) {
      toast('Укажите +часы в диапазоне 0.1-24', true);
      return;
    }
    if (!comment || comment.length < 3) {
      toast('Добавьте короткий комментарий о проделанной работе (минимум 3 символа)', true);
      return;
    }
    await api(`/api/tasks/${t.id}/worklogs`, {
      method: 'POST',
      body: JSON.stringify({
        hours,
        comment,
        artifact_url: artifactUrl || null,
        artifact_title: artifactTitle || null,
      }),
    });
    toast('Рабочая запись добавлена');
    await loadTasks();
    await loadStats();
  });
  div.querySelector('[data-send-overdue]')?.addEventListener('click', async () => {
    const typed = prompt('Комментарий для проверки (что выполнено):', (executorCommentInput?.value || '').trim());
    if (!typed || !typed.trim()) {
      toast('Нужен комментарий для отправки на проверку', true);
      return;
    }
    const artifact = prompt('Ссылка на артефакт выполнения (обязательно):', (artifactUrlInput?.value || '').trim());
    if (!artifact || !artifact.trim()) {
      toast('Нужна ссылка на артефакт выполнения', true);
      return;
    }
    await api(`/api/tasks/${t.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        status: 'pending_review',
        executor_comment: typed.trim(),
        executor_artifact_url: artifact.trim(),
        executor_artifact_title: (artifactTitleInput?.value || '').trim(),
      }),
    });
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
      body: JSON.stringify({ approve: true, comment: 'Подтверждено проверяющим' }),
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
  await refreshTaskWorkloadContext();
  applyTaskAssigneeOptionLabels();
  updateTaskAssigneeLoadHint();
  renderTaskWorkloadPanel();
  if (state.user?.role === 'admin') {
    await loadTaskTemplates();
  } else if (E.taskTemplatesWrap) {
    E.taskTemplatesWrap.classList.add('hidden');
  }
  const params = new URLSearchParams();
  if (state.taskFilterUser) params.set('assigned_to', state.taskFilterUser);
  if (state.taskFilterDepartment) params.set('department', state.taskFilterDepartment);
  const effectiveAcceptorFilter = state.taskFilterMyReview ? String(state.user?.id || '') : (state.taskFilterAcceptor || '');
  if (effectiveAcceptorFilter) params.set('acceptor_id', effectiveAcceptorFilter);
  const effectiveStatus = state.taskFilterMyReview ? 'pending_review' : state.taskFilterStatus;
  if (effectiveStatus) params.set('status', effectiveStatus);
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
  if (E.taskFilterMyReview) {
    E.taskFilterMyReview.textContent = state.taskFilterMyReview
      ? 'Показать все задачи'
      : 'Только на моей проверке';
  }
  await refreshNavBadges();
}

function taskRequestNode(r) {
  const div = document.createElement('div');
  div.className = 'task';
  const dueText = r.due_date ? formatDateTime(r.due_date) : 'не указан';
  const estimateText = Number(r.estimate_hours || 0);
  const decisionBlock = r.decision_comment
    ? `<small class="meta-inline"><span><strong>Комментарий решения:</strong> ${esc(r.decision_comment)}</span></small>`
    : '';
  const reviewerLine = r.decider_name
    ? `<small class="meta-inline"><span><strong>Решение принял:</strong> ${userLinkHtml(r.decided_by, r.decider_name, r.decider_username)} ${r.decided_at ? `(${formatDateTime(r.decided_at)})` : ''}</span></small>`
    : '';
  const reviewControls = r.can_review
    ? '<button data-approve>Подтвердить</button><button data-reject class="ghost">Отклонить</button>'
    : '';
  const ownerControls = r.can_edit
    ? '<button data-edit class="ghost">Редактировать</button><button data-cancel class="ghost">Отменить запрос</button>'
    : '';
  const controls = `${reviewControls}${ownerControls}`;
  div.innerHTML = `
    <strong>${esc(r.title)}</strong>
    <div>${esc(r.description)}</div>
    <small class="meta-inline">
      <span><strong>Инициатор:</strong> ${userLinkHtml(r.requester_id, r.requester_name, r.requester_username)}</span>
      <span><strong>Исполнитель:</strong> ${userLinkHtml(r.target_user_id, r.target_name, r.target_username)}</span>
      <span><strong>Приоритет:</strong> ${priorityLabel(r.priority)}</span>
      <span><strong>План:</strong> ${estimateText}ч</span>
      <span><strong>Статус:</strong> ${taskRequestStatusLabel(r.status)}</span>
      <span><strong>Дедлайн:</strong> ${esc(dueText)}</span>
    </small>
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
  div.querySelector('[data-edit]')?.addEventListener('click', async () => {
    const title = prompt('Название задачи', r.title || '');
    if (title === null) return;
    const description = prompt('Описание задачи', r.description || '');
    if (description === null) return;
    const estimateRaw = prompt('Плановые часы (0-500)', String(Number(r.estimate_hours || 0)));
    if (estimateRaw === null) return;
    const estimate = Number(String(estimateRaw).replace(',', '.'));
    if (!Number.isFinite(estimate) || estimate < 0 || estimate > 500) {
      toast('Укажите корректные плановые часы (0-500)', true);
      return;
    }
    const dueRaw = prompt('Срок (YYYY-MM-DDTHH:mm) или пусто', r.due_date ? toDatetimeLocalValue(r.due_date) : '');
    if (dueRaw === null) return;
    await api(`/api/task-requests/${r.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        title: title.trim(),
        description: description.trim(),
        estimate_hours: estimate,
        due_date: dueRaw.trim() ? new Date(dueRaw.trim()).toISOString() : '',
      }),
    });
    toast('Запрос обновлен');
    await loadTaskRequests();
  });
  div.querySelector('[data-cancel]')?.addEventListener('click', async () => {
    if (!confirm('Отменить этот запрос?')) return;
    await api(`/api/task-requests/${r.id}`, { method: 'DELETE' });
    toast('Запрос отменен');
    await loadTaskRequests();
    await loadStats();
  });
  return div;
}

async function loadTaskRequests() {
  E.taskRequestList.innerHTML = '';
  E.taskRequestFilterStatus.value = state.taskRequestFilterStatus || '';
  if (E.taskRequestSearch) E.taskRequestSearch.value = state.taskRequestSearch || '';
  E.taskRequestCreateModal?.classList.add('hidden');

  if (state.user.role === 'admin') {
    E.taskRequestForm.classList.add('hidden');
    E.taskRequestOpenCreate?.classList.add('hidden');
    if (E.taskRequestTargetLoad) E.taskRequestTargetLoad.textContent = '';
  } else {
    const manageable = await api('/api/tasks/manageable-users');
    if (!manageable.is_org_head) {
      E.taskRequestForm.classList.add('hidden');
      E.taskRequestOpenCreate?.classList.add('hidden');
    } else {
      E.taskRequestForm.classList.remove('hidden');
      E.taskRequestOpenCreate?.classList.remove('hidden');
      E.taskRequestTarget.innerHTML = '';
      const items = manageable.items || [];
      items.forEach((u) => {
        const option = document.createElement('option');
        option.value = u.id;
        const wl = u.workload || {};
        option.textContent = `${u.full_name} (@${u.username}) — ${workloadText(wl)}`;
        option.dataset.workload = JSON.stringify(wl);
        E.taskRequestTarget.appendChild(option);
      });
      if (!items.length) {
        const option = document.createElement('option');
        option.value = '';
        option.textContent = 'Нет доступных подчиненных';
        E.taskRequestTarget.appendChild(option);
        E.taskRequestTargetLoad.textContent = '';
      }
      filterSelectOptionsByText(E.taskRequestTarget, E.taskRequestTargetSearch?.value || '');
      updateTaskRequestTargetLoadHint();
    }
  }

  const params = new URLSearchParams();
  if (state.taskRequestFilterStatus) params.set('status', state.taskRequestFilterStatus);
  const data = await api(`/api/task-requests${params.toString() ? `?${params.toString()}` : ''}`);
  let items = data.items || [];
  const q = (state.taskRequestSearch || '').trim().toLowerCase();
  if (q) {
    items = items.filter((r) => [
      r.title,
      r.description,
      r.requester_name,
      r.requester_username,
      r.target_name,
      r.target_username,
    ].join(' ').toLowerCase().includes(q));
  }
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
  if (E.docsTypeFilter) E.docsTypeFilter.value = state.docsTypeFilter || 'all';
  const q = state.docsSearch.trim().toLowerCase();
  const typeFilter = state.docsTypeFilter || 'all';
  const items = (data.items || []).filter((d) => {
    if (typeFilter === 'file' && d.storage_type !== 'file') return false;
    if (typeFilter === 'link' && d.storage_type !== 'link') return false;
    if (!q) return true;
    return [
      d.title,
      d.description,
      d.url,
      d.author_name,
      d.file_name,
    ].join(' ').toLowerCase().includes(q);
  });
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
    <div>${userRoleDisplay(u)}</div>
    <small>Подразделение: ${u.org_unit_id ? orgUnitLinkHtml(u.org_unit_id, u.org_unit_name || 'Подразделение') : 'не указано'}</small>
    <small>Кадровая: принят ${hireDateValue || 'не указано'}</small>
    <small>Роль: ${userRoleDisplay(u)} | Статус: ${u.is_active ? 'активен' : 'заблокирован'}</small>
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
      <button data-active class="ghost">${u.is_active ? 'Заблокировать' : 'Разблокировать'}</button>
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
  if (E.taskFilterDepartment) {
    const deps = Array.from(new Set(state.users.filter((u) => u.is_active).map((u) => String(u.department || '').trim()).filter(Boolean)))
      .sort((a, b) => a.localeCompare(b, 'ru'));
    E.taskFilterDepartment.innerHTML = '<option value="">Все отделы</option>';
    deps.forEach((dep) => {
      const opt = document.createElement('option');
      opt.value = dep;
      opt.textContent = dep;
      if (String(state.taskFilterDepartment) === dep) opt.selected = true;
      E.taskFilterDepartment.appendChild(opt);
    });
  }
  if (E.taskFilterAcceptor) {
    E.taskFilterAcceptor.innerHTML = '<option value="">Все проверяющие</option>';
    state.users.filter((u) => u.is_active).forEach((u) => {
      const opt = document.createElement('option');
      opt.value = u.id;
      opt.textContent = `${u.full_name} (@${u.username})`;
      if (String(state.taskFilterAcceptor) === String(u.id)) opt.selected = true;
      E.taskFilterAcceptor.appendChild(opt);
    });
  }

  E.taskAssignee.innerHTML = '';
  state.users.filter((u) => u.is_active).forEach((u) => {
    const opt = document.createElement('option');
    opt.value = u.id;
    const wl = state.taskWorkloadByUser[String(u.id)] || {};
    opt.textContent = `${u.full_name} (@${u.username}) — ${workloadText(wl)}`;
    E.taskAssignee.appendChild(opt);
  });
  filterSelectOptionsByText(E.taskAssignee, E.taskAssigneeSearch?.value || '');
  if (E.taskAcceptor) {
    E.taskAcceptor.innerHTML = '<option value="">Проверяющий: постановщик задачи</option>';
    state.users.filter((u) => u.is_active).forEach((u) => {
      const opt = document.createElement('option');
      opt.value = u.id;
      opt.textContent = `${u.full_name} (@${u.username})`;
      E.taskAcceptor.appendChild(opt);
    });
    filterSelectOptionsByText(E.taskAcceptor, E.taskAcceptorSearch?.value || '');
  }
  if (E.taskTemplateAssignee) {
    E.taskTemplateAssignee.innerHTML = '';
    state.users.filter((u) => u.is_active).forEach((u) => {
      const opt = document.createElement('option');
      opt.value = u.id;
      const wl = state.taskWorkloadByUser[String(u.id)] || {};
      opt.textContent = `${u.full_name} (@${u.username}) — ${workloadText(wl)}`;
      E.taskTemplateAssignee.appendChild(opt);
    });
    filterSelectOptionsByText(E.taskTemplateAssignee, E.taskTemplateAssigneeSearch?.value || '');
  }
  updateTaskAssigneeLoadHint();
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
  if (E.auditSearch) E.auditSearch.value = state.auditSearch || '';
  const q = (state.auditSearch || '').trim().toLowerCase();
  E.auditList.innerHTML = '';
  const visible = state.auditItems.filter((r) => {
    if (!auditCategoryMatch(String(r.action || ''), filter)) return false;
    if (!q) return true;
    const haystack = [
      r.full_name || '',
      r.username || '',
      r.action || '',
      r.ip_address || '',
      r.details || '',
      r.created_at || '',
    ].join(' ').toLowerCase();
    return haystack.includes(q);
  });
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
      TASK_WORKLOG_ADDED: 'добавил рабочую запись по задаче',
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
  let singleSessionMode = true;

  if (isAdmin) {
    const settingsData = await api('/api/security/settings');
    const s = settingsData.settings || {};
    E.secPasswordMinLength.value = Number(s.password_min_length || 8);
    E.secSessionHours.value = Number(s.session_hours || 8);
    E.secFailedLimit.value = Number(s.failed_limit || 6);
    E.secBlockMinutes.value = Number(s.block_minutes || 15);
    E.secLoginWindowStart.value = Number(s.login_window_start_hour || 0);
    E.secLoginWindowEnd.value = Number(s.login_window_end_hour || 23);
    E.secDlpWarn.value = Number(s.dlp_warn_score || 30);
    E.secDlpBlock.value = Number(s.dlp_block_score || 70);
    E.secRequireUpper.checked = s.password_require_upper === '1';
    if (E.secForcePassAll) E.secForcePassAll.checked = false;
    E.secRequireDigit.checked = s.password_require_digit === '1';
    E.secSingleSession.checked = false;
    E.secSingleSession.disabled = true;
    E.secMonitorEnforce.checked = s.monitor_enforce_mode === '1';
    singleSessionMode = false;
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
    const canRevoke = !singleSessionMode || !it.is_current || sessions.items.length > 1;
    div.innerHTML = `
      <strong>${userLinkHtml(it.user_id, it.full_name || it.username, it.username || '')}${it.is_current ? ' (текущая)' : ''}</strong>
      <div><small>Создана: ${formatDateTime(it.created_at)} | Истекает: ${formatDateTime(it.expires_at)}</small></div>
      <div><small>IP: ${esc(it.ip_address || '-')} | Device: ${esc(it.device_id || '-')}</small></div>
      <div><small>UA: ${esc(uaShort)}</small></div>
      ${canRevoke ? '<button class="ghost" data-revoke>Завершить сессию</button>' : '<small>Политика одной сессии: дополнительных сессий нет.</small>'}
    `;
    bindProfileLinks(div);
    div.querySelector('[data-revoke]')?.addEventListener('click', async () => {
      await api(`/api/security/sessions/${it.session_id}`, { method: 'DELETE' });
      await loadSecurity();
    });
    E.securitySessionsList.appendChild(div);
  });

  if (singleSessionMode) {
    const note = document.createElement('div');
    note.className = 'hint';
    note.textContent = 'Включена политика одной активной сессии: блок используется для контроля устройства входа и принудительного выхода.';
    E.securitySessionsList.prepend(note);
  }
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
  return `<strong>${userLinkHtml(u.id, u.full_name, u.username)}</strong><div>${userRoleDisplay(u)}${u.department ? ` • ${esc(departmentLabel(u.department))}` : ''}</div>${orgLine}`;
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
  if (E.friendsIncomingSummary) E.friendsIncomingSummary.textContent = `Входящие заявки (${incomingItems.length})`;

  E.friendsOutgoingList.innerHTML = '';
  if (!outgoingItems.length) {
    const e = document.createElement('div');
    e.className = 'hint';
    e.textContent = q ? 'Нет исходящих заявок по текущему поиску.' : 'Нет исходящих заявок.';
    E.friendsOutgoingList.appendChild(e);
  } else {
    outgoingItems.forEach((r) => E.friendsOutgoingList.appendChild(outgoingCard(r)));
  }
  if (E.friendsOutgoingSummary) E.friendsOutgoingSummary.textContent = `Исходящие заявки (${outgoingItems.length})`;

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
    taskCount = Number(state.user.role === 'admin' ? stats.tasks_open : (stats.my_tasks_total ?? stats.my_tasks ?? stats.tasks_open ?? 0));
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

function applyBadgeSnapshot(snapshot) {
  if (!snapshot || !state.user) return;
  state.badges.tasks = Number(snapshot.tasks || 0);
  state.badges.friends = Number(snapshot.friends || 0);
  state.badges['task-requests'] = Number(snapshot.task_requests || 0);
  state.badges.notifications = Number(snapshot.notifications || 0);
  renderNav();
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
    if (state.view === 'reports') await loadReports();
    if (state.view === 'notifications') await loadNotificationsPage();
  } catch {
    // Ignore transient polling errors.
  } finally {
    state.liveUpdatesBusy = false;
  }
}

function stopLiveUpdates() {
  if (state.notificationStreamReconnectTimer) {
    clearTimeout(state.notificationStreamReconnectTimer);
    state.notificationStreamReconnectTimer = null;
  }
  if (state.notificationStream) {
    state.notificationStream.close();
    state.notificationStream = null;
  }
  state.liveUpdatesBusy = false;
}

function scheduleNotificationsReconnect() {
  if (state.notificationStreamReconnectTimer || !state.user || state.reauthRequired || state.user.force_password_change) return;
  state.notificationStreamReconnectTimer = setTimeout(() => {
    state.notificationStreamReconnectTimer = null;
    startLiveUpdates();
  }, 3000);
}

function startLiveUpdates() {
  stopLiveUpdates();
  runLiveUpdatesTick();
  if (typeof EventSource === 'undefined') return;
  const stream = new EventSource('/api/notifications/stream');
  state.notificationStream = stream;
  stream.addEventListener('badges', async (event) => {
    try {
      const payload = JSON.parse(event.data || '{}');
      applyBadgeSnapshot(payload.snapshot || {});
      await loadNotifications();
      if (state.view === 'notifications') await loadNotificationsPage();
      if (state.view === 'friends') await loadFriends();
      if (state.view === 'tasks') {
        await loadTasks();
        await loadStats();
      }
      if (state.view === 'task-requests') await loadTaskRequests();
      if (state.view === 'reports') await loadReports();
    } catch {
      // Ignore malformed stream messages.
    }
  });
  stream.onerror = () => {
    if (state.notificationStream === stream) {
      stream.close();
      state.notificationStream = null;
    }
    scheduleNotificationsReconnect();
  };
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
  if (E.miniAvatar) E.miniAvatar.textContent = userInitials(state.user.full_name);
  const headTitle = state.user.is_org_head ? 'Руководитель подразделения' : '';
  const positionTitle = (state.user.position || '').trim() || headTitle || roleLabel(state.user.role);
  E.miniRole.textContent = `${positionTitle} • ${departmentLabel(state.user.department || state.user.org_unit_name || 'Без подразделения')}`;
  E.postForm.classList.toggle('hidden', state.user.role !== 'admin');
  E.postOpenModal?.classList.toggle('hidden', state.user.role !== 'admin');
  E.publishWrap.classList.toggle('hidden', state.user.role !== 'admin');
  E.publishHint.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskForm.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskTemplatesWrap?.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskOpenCreate?.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskOpenTemplates?.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskFilterUserWrap?.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskFilterDepartmentWrap?.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskFilterAcceptorWrap?.classList.toggle('hidden', state.user.role !== 'admin');
  E.taskFilterUser.disabled = state.user.role !== 'admin';
  if (E.taskFilterDepartment) E.taskFilterDepartment.disabled = state.user.role !== 'admin';
  if (E.taskFilterAcceptor) E.taskFilterAcceptor.disabled = state.user.role !== 'admin';
  if (state.user.role !== 'admin') {
    state.taskFilterUser = '';
    state.taskFilterDepartment = '';
    state.taskFilterAcceptor = '';
    E.taskFilterUser.value = '';
    if (E.taskFilterDepartment) E.taskFilterDepartment.value = '';
    if (E.taskFilterAcceptor) E.taskFilterAcceptor.value = '';
  }
  if (E.taskFilterMyReview) {
    E.taskFilterMyReview.classList.toggle('hidden', !state.user);
  }
  E.docForm.classList.toggle('hidden', state.user.role !== 'admin');
  E.docOpenModal?.classList.toggle('hidden', state.user.role !== 'admin');
  E.profilePostsBlock.classList.toggle('hidden', state.user.role === 'admin');
  E.profilePostOpenModal?.classList.toggle('hidden', state.user.role === 'admin');
  E.profilePostForm.classList.toggle('hidden', state.user.role === 'admin');
  E.taskRequestForm?.classList.add('hidden');
  E.taskRequestOpenCreate?.classList.add('hidden');
  if (E.profileFullname) E.profileFullname.disabled = state.user.role !== 'admin';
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
    initMenuState();
    initAuthView();
    await loadMetaOptions();
    await loadStats();
    await loadNotifications();
    if (state.user.role === 'admin') await loadUsers();
    bindBrowserHistory();
    resetPostEditor();
    resetProfilePostEditor();
    const preferred = currentHashView() || getLastView();
    const targetView = normalizeTargetView(preferred, 'wall');
    await setView(targetView, { history: 'replace' });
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
