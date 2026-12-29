'use strict';
const TITLE = '💤 Sleep';
const RELEASE = true;
const { tabs, tabGroups, windows, runtime } = chrome;
const eligible = (t) =>
  t &&
  !t.incognito &&
  !t.pinned &&
  !t.audible &&
  !t.active &&
  !t.highlighted &&
  t.discarded === true &&
  t.groupId === -1 &&
  !(t.splitViewId >= 0);
const ours = (g) => g && !g.shared && g.title === TITLE;
const getTab = (id) => tabs.get(id).catch(() => null);
const getGroup = (id) => tabGroups.get(id).catch(() => null);

async function collect(windowId) {
  const win = await windows.get(windowId).catch(() => null);
  if (!win || win.type !== 'normal' || win.incognito) return;
  const groups = (await tabGroups.query({ windowId })).filter((g) => g.title === TITLE);
  if (groups.length > 1 || (groups.length && !ours(groups[0]))) return;
  const targets = (await tabs.query({ windowId })).filter(eligible);
  if (!targets.length) return;
  const ids = targets.sort((a, b) => a.index - b.index).map((t) => t.id);
  if (groups.length && !ours(await getGroup(groups[0].id))) return;
  const gid = await tabs.group(
    groups.length
      ? { groupId: groups[0].id, tabIds: ids }
      : { createProperties: { windowId }, tabIds: ids }
  );
  const g = await getGroup(gid);
  if (!g || g.shared || (groups.length && !ours(g))) return;
  const members = await tabs.query({ windowId, groupId: gid });
  const settings = groups.length ? {} : { title: TITLE, color: 'grey' };
  if (members.length && members.every((t) => t.discarded && !t.active)) settings.collapsed = true;
  if (Object.keys(settings).length) await tabGroups.update(gid, settings);
}

async function release(id) {
  if (!RELEASE) return;
  const t = await getTab(id);
  if (!t || t.incognito || t.groupId < 0 || t.discarded || t.status === 'unloaded') return;
  const gid = t.groupId;
  if (!ours(await getGroup(gid))) return;
  const latest = await getTab(id);
  if (!latest || latest.discarded || latest.groupId !== gid || latest.status === 'unloaded') return;
  await tabs.ungroup(id);
  const remaining = await tabs.query({ windowId: t.windowId, groupId: gid });
  if (
    remaining.length &&
    remaining.every((x) => x.discarded && !x.active) &&
    ours(await getGroup(gid))
  ) {
    await tabGroups.update(gid, { collapsed: true });
  }
}

// Process discard events one at a time to avoid duplicate groups in the same window. No polling needed.
let queue = Promise.resolve();
function enqueue(job, retry = true) {
  queue = queue.then(job).catch(async (error) => {
    if (retry && /dragging|cannot be edited|cannot be modified/i.test(error.message)) {
      await new Promise((resolve) => setTimeout(resolve, 600));
      enqueue(job, false);
    } else console.warn('Sleep Group', error.message);
  });
}
function inspect(id) {
  enqueue(async () => {
    const t = await getTab(id);
    if (eligible(t)) await collect(t.windowId);
    else if (t && !t.discarded && t.groupId >= 0) await release(id);
  });
}
function initial() {
  enqueue(async () => {
    const all = await tabs.query({});
    for (const id of new Set(all.filter(eligible).map((t) => t.windowId))) await collect(id);
  });
}
runtime.onInstalled.addListener(initial);
runtime.onStartup.addListener(initial);
tabs.onCreated.addListener((t) => {
  if (eligible(t)) inspect(t.id);
});
tabs.onReplaced.addListener((id) => inspect(id));
tabs.onUpdated.addListener((id, delta, t) => {
  if (
    'discarded' in delta ||
    (delta.status === 'unloaded' && t.discarded) ||
    (delta.status === 'loading' && t.groupId >= 0)
  )
    inspect(id);
});
tabs.onActivated.addListener(({ tabId }) => inspect(tabId));
