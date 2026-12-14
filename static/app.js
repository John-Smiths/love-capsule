"use strict";

const get = (id) => document.getElementById(id);
const { t, read, write, apiError } = CapsuleLocale;
const keyModes = ["key", "either", "both"];
const timeModes = ["time", "either", "both"];
const themes = Array.from(get("theme").options, (option) => option.value);
const roleTheme = { reader: read("theme.reader"), author: read("theme.author") };
CapsuleLocale.setLanguage(CapsuleLocale.locale);
const state = { gate: false, admin: false, offset: 0, entries: [], signature: "", detail: null, editing: null };
const gateForm = get("gate-form");
const adminForm = get("admin-form");
const editor = get("editor-form");
const settings = get("settings-form");
const entryDialog = get("entry-dialog");
const editorDialog = get("editor-dialog");
const dateLabelOptions = { dateStyle: "long", timeStyle: "short" };
let dateFormat = new Intl.DateTimeFormat(CapsuleLocale.locale, dateLabelOptions);
const dateLabel = (epoch) => dateFormat.format(epoch * 1000);
const openingLabel = (epoch) => new Intl.DateTimeFormat(CapsuleLocale.locale, {
  year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "numeric", timeZoneName: "short",
}).format(epoch * 1000);
const serverTime = () => Math.floor((Date.now() + state.offset) / 1000);

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function button(label, className, handler) {
  const control = node("button", label, className);
  control.type = "button";
  control.addEventListener("click", handler);
  return control;
}

function note(form, message = "") {
  form.querySelector(".message").textContent = message;
}

async function api(path, method = "GET", data) {
  const options = { method, cache: "no-store", headers: {} };
  if (method !== "GET") options.headers["X-Capsule-Request"] = "1";
  if (data instanceof FormData) {
    options.body = data;
  } else if (data !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }

  let response;
  try {
    response = await fetch("/api" + path, options);
  } catch {
    throw new Error(t("请求失败，请稍后再试。"));
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && state.gate) applyStatus({ gate: false, admin: false });
    throw new Error(apiError(result.error, response.status));
  }
  return result;
}

function bindForm(form, action) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const control = event.submitter || form.querySelector("[type=submit]");
    control.disabled = true;
    note(form);
    try {
      await action(new FormData(form));
    } catch (error) {
      note(form, error.message);
    } finally {
      control.disabled = false;
    }
  });
}

function closeDialogs() {
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  for (const form of [adminForm, editor, settings]) {
    form.reset();
    note(form);
  }
  get("entry-content").replaceChildren();
  get("entry-title").textContent = "";
  get("existing-photos").replaceChildren();
  state.detail = null;
  state.editing = null;
}

function applyStatus(status) {
  if (status.now !== undefined) state.offset = status.now * 1000 - Date.now();
  if (state.admin && !status.admin) {
    clearTimeout(draftTimer);
    pendingDrafts.clear();
  }
  if (state.gate !== status.gate || state.admin !== status.admin) {
    closeDialogs();
    get("timeline").replaceChildren();
    state.signature = "";
    state.entries = [];
  }
  state.gate = status.gate;
  state.admin = status.admin;
  get("startup").hidden = true;
  get("gate").hidden = state.gate;
  get("nav").hidden = !state.gate;
  get("library").hidden = !state.gate;
  get("admin-actions").hidden = !state.admin;
  applyTheme();
  get("reveal").textContent = t(get("gate-password").type === "password" ? "显示" : "隐藏");
  get("admin-entry").textContent = state.admin ? t("返回阅读端") : t("创作者后台");
  get("library-title").textContent = state.admin ? t("创作者后台") : t("我们的时间胶囊");
  get("library-intro").textContent = state.admin ? t("写下心事，安排每封信的开启方式。") : t("把日常写成信，留给以后的我们。");
}

async function refreshStatus() {
  applyStatus(await api("/status"));
  if (state.gate) await refreshTimeline();
}

let timelineRequest = 0;
async function refreshTimeline() {
  const sequence = ++timelineRequest;
  const admin = state.admin;
  const result = await api("/entries");
  if (sequence !== timelineRequest || !state.gate || admin !== state.admin) return;

  state.offset = result.now * 1000 - Date.now();
  const signature = JSON.stringify(result.entries);
  if (state.signature === signature) return;
  state.signature = signature;
  state.entries = result.entries;
  get("list-message").textContent = result.entries.length ? "" :
    (state.admin ? t("还没有日记。写下第一封信吧。") : t("故事的第一页，还在等一封信。"));
  get("timeline").replaceChildren(...result.entries.map(makeCard));

  if (entryDialog.open && state.detail) {
    const current = state.entries.find((entry) => entry.id === state.detail.id);
    if (!current || (current.locked && !state.detail.locked)) {
      entryDialog.close();
      get("entry-content").replaceChildren();
    } else if (state.detail.locked && (!current.locked || current.key_ready !== state.detail.key_ready)) {
      await openEntry(current);
    }
  }
}

function scheduledTime(entry) {
  const time = node("time", openingLabel(entry.opens), "meta");
  time.dateTime = new Date(entry.opens * 1000).toISOString();
  return time;
}

function lockNote(entry) {
  const container = node("div", undefined, "meta");
  if (entry.opens !== null) container.append(scheduledTime(entry));
  if (entry.opens !== null && !(entry.mode === "both" && entry.key_ready)) {
    const countdown = node("p", undefined, "countdown");
    countdown.dataset.opens = entry.opens;
    container.append(countdown);
    tick(countdown);
  }
  if (keyModes.includes(entry.mode)) {
    const instruction = entry.mode === "either" ? "也可以用专属密钥提前开启" :
      (entry.mode === "both" && !entry.key_ready ? "到时后，仍需用专属密钥开启" : "需要专属密钥开启");
    container.append(node("p", t(instruction)));
  }
  return container;
}

function tick(countdown) {
  const remaining = Math.max(0, Number(countdown.dataset.opens) - serverTime());
  const days = Math.floor(remaining / 86400);
  const hours = Math.floor(remaining / 3600) % 24;
  const minutes = Math.floor(remaining / 60) % 60;
  const seconds = remaining % 60;
  const format = new Intl.NumberFormat(CapsuleLocale.locale);
  const value = remaining
    ? t("距离预定时间还剩 {days} 天 {hours} 小时 {minutes} 分 {seconds} 秒", {
      days: format.format(days), hours: format.format(hours), minutes: format.format(minutes), seconds: format.format(seconds),
    })
    : t("正在确认开启时间…");
  const firstTick = !countdown.textContent;
  if (countdown.textContent !== value) {
    countdown.textContent = value;
    countdown.classList.remove("bump");
    if (!firstTick && remaining < 60) requestAnimationFrame(() => countdown.classList.add("bump"));
  }
  return !remaining;
}

function makeCard(entry) {
  const card = node("li", undefined, "card");
  const icon = node("span", entry.locked ? "✉" : "♡", "card-icon");
  icon.setAttribute("aria-hidden", "true");
  const info = node("div");
  const status = !entry.published ? t("未发布") : entry.locked ? t("已密封") : state.admin ? t("已发布") : t("可阅读");
  const title = node("h2", entry.title);
  title.dir = "auto";
  info.append(node("p", dateLabel(entry.created) + " · " + status, "meta"), title);
  if (entry.locked) info.append(lockNote(entry));

  const actions = node("div", undefined, "actions");
  actions.append(button(entry.locked ? t("查看信封") : t("阅读日记"), "secondary", () => openEntry(entry)));
  if (state.admin) actions.append(button(t("编辑"), "quiet", () => openEditor(entry.id)));
  card.append(icon, info, actions);
  return card;
}

function photoNode(entryId, photoId, index) {
  const image = node("img");
  image.alt = t("日记照片 {index}", { index: index + 1 });
  image.loading = "lazy";
  image.src = `/api/entries/${entryId}/photos/${photoId}`;
  return image;
}

let detailRequest = 0;
async function openEntry(entry) {
  const sequence = ++detailRequest;
  state.detail = entry;
  const content = get("entry-content");
  get("entry-title").textContent = entry.title;
  content.replaceChildren();
  if (!entryDialog.open) entryDialog.showModal();
  if (entry.locked) {
    content.append(lockNote(entry));
    if (entry.key_ready) {
      const form = node("form");
      const key = node("input");
      key.name = "key";
      key.id = "unlock-key";
      key.type = "password";
      key.autocomplete = "off";
      key.required = true;
      key.maxLength = 256;
      const label = node("label", t("单篇专属密钥"));
      label.htmlFor = key.id;
      const submit = node("button", t("开启这封信"), "primary");
      submit.type = "submit";
      const message = node("p", "", "message");
      message.setAttribute("role", "status");
      form.append(label, key, submit, message);
      content.append(form);
      bindForm(form, async (data) => {
        await api(`/entries/${entry.id}/unlock`, "POST", { key: data.get("key").trim() });
        await refreshTimeline();
      });
    }
    return;
  }

  content.append(node("p", t("正在打开日记…"), "meta"));
  try {
    const detail = await api(`/entries/${entry.id}`);
    if (sequence !== detailRequest || !entryDialog.open) return;
    state.detail = detail;
    const article = node("div", undefined, "prose");
    // The server renders Markdown with raw HTML, links and images disabled.
    article.dir = "auto";
    article.innerHTML = detail.html;
    const photos = node("div", undefined, "gallery");
    photos.append(...detail.photos.map((id, index) => photoNode(detail.id, id, index)));
    content.replaceChildren(node("p", dateLabel(detail.created), "meta"), article, photos);
    if (detail.opens !== null) content.prepend(scheduledTime(detail));
    if (detail.published) content.append(discussion(detail));
  } catch (error) {
    if (sequence === detailRequest && entryDialog.open) content.replaceChildren(node("p", error.message, "message"));
  }
}

function discussion(entry) {
  const section = node("section", undefined, "discussion");
  const heading = node("h3", t("信笺留言"));
  const message = node("p", "", "message");
  message.setAttribute("role", "status");
  section.append(heading);
  if (state.admin) {
    section.append(node("p", entry.heart ? t("♥ 伴侣送来一颗爱心") : t("♡ 还没有爱心"), "meta"));
  } else {
    const heart = button(entry.heart ? t("♥ 已送出爱心") : t("♡ 送一颗爱心"), "secondary", async () => {
      heart.disabled = true;
      message.textContent = "";
      try {
        await api(`/entries/${entry.id}/heart`, "PUT", { active: !entry.heart });
        entry.heart = !entry.heart;
        heart.textContent = entry.heart ? t("♥ 已送出爱心") : t("♡ 送一颗爱心");
        heart.setAttribute("aria-pressed", String(entry.heart));
      } catch (error) {
        message.textContent = error.message;
      } finally {
        heart.disabled = false;
      }
    });
    heart.setAttribute("aria-pressed", String(entry.heart));
    section.append(heart);
  }
  section.append(message);
  const comments = node("ol", undefined, "comments");
  for (const comment of entry.comments) {
    const item = node("li", undefined, "comment");
    const message = node("p", comment.body);
    message.dir = "auto";
    item.append(node("div", t(comment.author) + " · " + dateLabel(comment.created), "meta"), message);
    comments.append(item);
  }
  section.append(comments);

  const form = node("form");
  const label = node("label", state.admin ? t("回复伴侣") : t("写一句留言"));
  const body = node("textarea");
  body.id = "comment-body";
  label.htmlFor = body.id;
  body.name = "body";
  body.rows = 3;
  body.maxLength = 2000;
  body.required = true;
  const submit = node("button", t("发送留言"), "primary");
  submit.type = "submit";
  const error = node("p", "", "message");
  error.setAttribute("role", "status");
  form.append(label, body, submit, error);
  bindForm(form, async (data) => {
    await api(`/entries/${entry.id}/comments`, "POST", { body: data.get("body") });
    if (entryDialog.open && state.detail?.id === entry.id) await openEntry(entry);
  });
  section.append(form);
  return section;
}

function localInput(epoch) {
  const date = new Date(epoch * 1000);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
}

function updateMode() {
  const mode = get("edit-mode").value;
  const usesKey = keyModes.includes(mode);
  const usesTime = timeModes.includes(mode);
  get("key-fields").hidden = !usesKey;
  get("edit-key").disabled = !usesKey;
  get("time-fields").hidden = !usesTime;
  get("edit-opens").required = usesTime;
  get("edit-opens").disabled = !usesTime;
}

const draftFields = { title: "edit-title", body: "edit-body", cover: "edit-cover", mode: "edit-mode", opens: "edit-opens" };
let draftTimer;
let draftQueue = Promise.resolve();
let activeDraft;
let draftSyncFailed = false;
const pendingDrafts = new Map();

function applyDraft(draft) {
  for (const [key, id] of Object.entries(draftFields)) get(id).value = draft[key];
  get("edit-published").checked = draft.published;
  updateMode();
}

function sendDraft(slot, draft) {
  pendingDrafts.set(slot, draft);
  draftQueue = draftQueue.then(async () => {
    if (pendingDrafts.get(slot) !== draft) return;
    try {
      await api("/admin/drafts/" + slot, "PUT", draft);
      draftSyncFailed = false;
      if (pendingDrafts.get(slot) === draft) pendingDrafts.delete(slot);
      if (activeDraft === slot) get("draft-status").textContent = t("草稿已在服务器保存。");
    } catch {
      draftSyncFailed = true;
      if (activeDraft === slot) get("draft-status").textContent = t("草稿暂未同步，请保留本页等待网络恢复。");
    }
  });
}

function queueDraft() {
  if (!activeDraft) return;
  const slot = activeDraft;
  const draft = Object.fromEntries(Object.entries(draftFields).map(([key, id]) => [key, get(id).value]));
  draft.published = get("edit-published").checked;
  pendingDrafts.set(slot, draft);
  clearTimeout(draftTimer);
  draftTimer = setTimeout(() => sendDraft(slot, draft), 600);
}

editor.addEventListener("input", ({ target }) => {
  if (Object.values(draftFields).includes(target.id) || target.id === "edit-published") queueDraft();
});
function retryDrafts() {
  if (state.admin) for (const [slot, draft] of pendingDrafts) sendDraft(slot, draft);
}
window.addEventListener("online", retryDrafts);
window.addEventListener("beforeunload", (event) => {
  if (pendingDrafts.size) event.preventDefault();
});

async function openEditor(id, skipDraft = false) {
  try {
    const slot = id || "new";
    const [detail, savedDraft] = await Promise.all([
      id ? api(`/entries/${id}`) : null,
      skipDraft ? {} : api("/admin/drafts/" + slot),
    ]);
    if (!state.admin) return;
    state.editing = detail;
    activeDraft = slot;
    get("preview-content").hidden = true;
    get("preview-content").replaceChildren();
    const link = get("export-entry");
    link.hidden = !id;
    if (id) link.href = `/api/admin/entries/${id}/export`;
    editor.reset();
    note(editor);
    get("editor-title").textContent = detail ? t("编辑日记") : t("写一封信");
    get("edit-title").value = detail?.title || "";
    get("edit-body").value = detail?.markdown || "";
    get("edit-cover").value = detail?.cover || "";
    get("edit-mode").value = detail?.mode || "open";
    get("edit-opens").value = detail?.opens ? localInput(detail.opens) : "";
    get("edit-published").checked = detail?.published ?? true;
    get("withdraw").hidden = !detail?.published;
    get("key-hint").textContent = keyModes.includes(detail?.mode)
      ? t("留空沿用原密钥。更换密钥会撤销旧密钥的解锁记录。")
      : t("至少 12 个字符。保存前请记下密钥，以便分享给伴侣。");
    get("time-zone").textContent = t("按此设备时区保存 · {zone}", {
      zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    });
    const existing = get("existing-photos");
    existing.replaceChildren();
    (detail?.photos || []).forEach((id, index) => {
      const photo = node("div");
      const label = node("label", undefined, "check");
      const check = node("input");
      check.type = "checkbox";
      check.name = "remove";
      check.value = id;
      label.append(check, t("移除照片 {index}", { index: index + 1 }));
      photo.append(photoNode(detail.id, id, index), label);
      existing.append(photo);
    });
    updateMode();
    const draft = skipDraft ? null : pendingDrafts.get(slot) || savedDraft.draft;
    if (draft) applyDraft(draft);
    get("draft-status").textContent = t(draft ? "已恢复自动草稿。" : "文字与开封设置会自动保存。密钥和待上传照片请在提交前确认。");
    if (!editorDialog.open) editorDialog.showModal();
  } catch (error) {
    get("list-message").textContent = error.message;
  }
}

bindForm(gateForm, async (data) => {
  await api("/enter", "POST", { password: data.get("password") });
  gateForm.reset();
  get("gate-password").type = "password";
  get("reveal").textContent = t("显示");
  get("reveal").setAttribute("aria-pressed", "false");
  await refreshStatus();
});

bindForm(adminForm, async (data) => {
  await api("/admin", "POST", { password: data.get("password") });
  await refreshStatus();
});

bindForm(editor, async (data) => {
  if (timeModes.includes(data.get("mode"))) {
    const selected = new Date(get("edit-opens").value);
    const epoch = Math.round(selected.getTime() / 1000);
    const local = get("edit-opens").value;
    if (!Number.isFinite(epoch) || !localInput(epoch).startsWith(local)) {
      throw new Error(t("请选择当前时区实际存在的日期和时间。"));
    }
    data.set("opens", String(epoch));
  }
  const files = [...get("edit-photos").files];
  if (files.length + (state.editing?.photos.length || 0) - data.getAll("remove").length > 6) {
    throw new Error(t("每篇日记最多保留 6 张照片。"));
  }
  if (files.some((file) => file.size > 6 * 1024 * 1024)) throw new Error(t("每张照片最多 6 MB。"));
  clearTimeout(draftTimer);
  const slot = activeDraft;
  await draftQueue;
  await api("/admin/entries" + (state.editing ? "/" + state.editing.id : ""), "POST", data);
  pendingDrafts.delete(slot);
  editorDialog.close();
  await refreshTimeline();
  get("list-message").textContent = t("日记已保存。");
});

bindForm(settings, async (data) => {
  if (data.get("replacement") !== data.get("confirm")) throw new Error(t("两次输入的新密码不同。"));
  await api("/password", "POST", Object.fromEntries(data));
  await refreshStatus();
  if (state.gate) get("list-message").textContent = t("创作者密码已更新，请重新验证。");
  else note(gateForm, t("全局访问密码已更新，请重新输入。"));
});

get("reveal").addEventListener("click", () => {
  const password = get("gate-password");
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  get("reveal").setAttribute("aria-pressed", String(visible));
  get("reveal").textContent = visible ? t("隐藏") : t("显示");
});

get("admin-entry").addEventListener("click", async () => {
  if (!state.admin) {
    adminForm.reset();
    note(adminForm);
    get("admin-dialog").showModal();
    return;
  }
  try {
    await api("/admin/leave", "POST");
    await refreshStatus();
  } catch (error) {
    get("list-message").textContent = error.message;
  }
});

get("leave").addEventListener("click", async () => {
  try {
    await api("/leave", "POST");
    applyStatus({ gate: false, admin: false });
    get("gate-password").focus();
  } catch (error) {
    get("list-message").textContent = error.message;
  }
});

get("discard-draft").addEventListener("click", async () => {
  const slot = activeDraft;
  clearTimeout(draftTimer);
  await draftQueue;
  try {
    await api("/admin/drafts/" + slot, "DELETE");
    pendingDrafts.delete(slot);
    if (activeDraft === slot) await openEditor(slot === "new" ? null : slot, true);
  } catch (error) {
    note(editor, error.message);
  }
});

get("preview-entry").addEventListener("click", async () => {
  const slot = activeDraft;
  const preview = get("preview-content");
  const mode = get("edit-mode").value;
  const value = new Date(get("edit-opens").value).getTime() / 1000;
  const opens = timeModes.includes(mode) && Number.isFinite(value) ? value : null;
  const key_ready = keyModes.includes(mode) && (mode !== "both" || (opens !== null && opens <= serverTime()));
  const locked = mode !== "open" && !(["time", "either"].includes(mode) && opens !== null && opens <= serverTime());
  const title = get("edit-title").value || t("日记标题");
  const cover = get("edit-cover").value.trim();
  const content = [node("h3", locked && cover ? cover : title)];
  if (!get("edit-published").checked) content.unshift(node("p", t("发布后，伴侣会看到以下内容。"), "hint"));
  if (locked) {
    content.push(lockNote({ opens, mode, key_ready }));
    content.push(node("p", t("已密封"), "meta"));
  } else {
    try {
      const result = await api("/admin/preview", "POST", { body: get("edit-body").value });
      const prose = node("div", undefined, "prose");
      prose.innerHTML = result.html;
      prose.dir = "auto";
      content.push(prose);
      if (state.editing?.photos.length) {
        const removed = new Set(new FormData(editor).getAll("remove"));
        const gallery = node("div", undefined, "gallery");
        state.editing.photos.filter((id) => !removed.has(id)).forEach((id, index) => {
          gallery.append(photoNode(state.editing.id, id, index));
        });
        content.push(gallery);
      }
    } catch (error) {
      if (slot === activeDraft) note(editor, error.message);
      return;
    }
  }
  if (slot !== activeDraft || !editorDialog.open) return;
  preview.replaceChildren(...content);
  preview.hidden = false;
});

get("edit-mode").addEventListener("change", updateMode);
get("generate-key").addEventListener("click", () => {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  get("edit-key").value = hex.match(/.{8}/g).join("-");
  get("edit-key").select();
});
get("withdraw").addEventListener("click", () => {
  get("edit-published").checked = false;
  queueDraft();
  note(editor, t("保存日记后，这封信将从伴侣时间轴撤回。"));
});
get("create-entry").addEventListener("click", () => openEditor());
get("settings-entry").addEventListener("click", () => {
  settings.reset();
  note(settings);
  get("settings-dialog").showModal();
});
for (const close of document.querySelectorAll("[data-close]")) {
  close.addEventListener("click", () => close.closest("dialog").close());
}
entryDialog.addEventListener("close", () => {
  if (entryDialog.open) return;
  detailRequest++;
  state.detail = null;
  get("entry-title").textContent = "";
  get("entry-content").replaceChildren();
});
editorDialog.addEventListener("close", () => {
  if (editorDialog.open) return;
  if (activeDraft && pendingDrafts.has(activeDraft) && state.admin) {
    clearTimeout(draftTimer);
    sendDraft(activeDraft, pendingDrafts.get(activeDraft));
  }
  activeDraft = null;
  state.editing = null;
  editor.reset();
  get("existing-photos").replaceChildren();
});
for (const [dialog, form] of [[get("admin-dialog"), adminForm], [get("settings-dialog"), settings]]) {
  dialog.addEventListener("close", () => {
    if (!dialog.open) form.reset();
  });
}

function activeRole() {
  return state.admin ? "author" : "reader";
}

function applyTheme() {
  const preferred = roleTheme[activeRole()];
  const theme = themes.includes(preferred) ? preferred : "rose";
  document.documentElement.dataset.theme = theme;
  get("theme").value = theme;
  get("theme-label").textContent = t(state.admin ? "创作者后台主题" : "阅读端主题");
}

get("theme").addEventListener("change", ({ target }) => {
  const role = activeRole();
  roleTheme[role] = target.value;
  write("theme." + role, target.value);
  applyTheme();
});

get("language").addEventListener("change", ({ target }) => {
  write("language", target.value);
  CapsuleLocale.setLanguage(target.value);
  dateFormat = new Intl.DateTimeFormat(CapsuleLocale.locale, dateLabelOptions);
  applyStatus({ gate: state.gate, admin: state.admin });
  state.signature = "";
  note(gateForm);
  if (state.gate) refreshTimeline().catch((error) => { get("list-message").textContent = error.message; });
});

let checking = false;
let lastCheck = 0;
async function check() {
  if (checking) return;
  checking = true;
  lastCheck = Date.now();
  try {
    await refreshStatus();
    if (draftSyncFailed) retryDrafts();
  } catch (error) {
    const message = state.gate ? get("list-message") : get("startup");
    message.hidden = false;
    message.textContent = error.message;
  } finally {
    checking = false;
  }
}

setInterval(() => {
  const due = Array.from(document.querySelectorAll(".countdown"), tick).some(Boolean);
  if (state.gate && !document.hidden && Date.now() - lastCheck > (due ? 1500 : 15000)) check();
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) check();
});
check();

