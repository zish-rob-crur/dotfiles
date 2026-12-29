const assert = require('node:assert/strict'),
  fs = require('node:fs'),
  vm = require('node:vm');
const tab = (id, props = {}) => ({
  id,
  index: id,
  windowId: 1,
  groupId: -1,
  discarded: true,
  status: 'unloaded',
  ...props,
});
const ts = Array.from({ length: 15 }, (_, i) => tab(i + 1)).concat([
  tab(16, { pinned: true }),
  tab(17, { active: true }),
  tab(18, { groupId: 1 }),
  tab(19, { splitViewId: 2 }),
  tab(20, { windowId: 2 }),
  tab(21, { windowId: 3 }),
  tab(22, { discarded: false }),
  tab(23, { incognito: true }),
]);
const gs = [
  { id: 1, title: 'Report', windowId: 1 },
  { id: 2, title: '💤 Sleep', shared: true, windowId: 3 },
];
const ev = () => ({
  addListener(fn) {
    this.emit = fn;
  },
});
const query = (a) => async (q) =>
  a.filter((t) => Object.entries(q).every(([k, v]) => t[k] === v)).map((t) => ({ ...t }));
const tabs = {
  get: async (id) => ts.find((t) => t.id === id),
  query: query(ts),
  group: async (o) => {
    let id = o.groupId;
    if (!id) {
      id = gs.length + 1;
      gs.push({ id, windowId: o.createProperties.windowId });
    }
    for (const tid of o.tabIds) (await tabs.get(tid)).groupId = id;
    return id;
  },
  ungroup: async (id) => ((await tabs.get(id)).groupId = -1),
  onUpdated: ev(),
  onCreated: ev(),
  onReplaced: ev(),
  onActivated: ev(),
};
const tabGroups = {
  query: query(gs),
  get: async (id) => gs.find((g) => g.id === id),
  update: async (id, o) => Object.assign(await tabGroups.get(id), o),
};
const runtime = { onStartup: ev(), onInstalled: ev() };
const context = vm.createContext({
  chrome: { tabs, tabGroups, runtime, windows: { get: async () => ({ type: 'normal' }) } },
  console,
  setTimeout,
});
vm.runInContext(
  fs.readFileSync(require('node:path').join(__dirname, '../sleep-group/worker.js'), 'utf8'),
  context
);
const drain = () => vm.runInContext('queue', context);
(async () => {
  runtime.onInstalled.emit();
  await drain();
  assert.equal(gs.length, 4);
  assert.equal(gs[2].collapsed, true);
  assert.equal(gs[2].title, '💤 Sleep');
  assert.equal(ts.filter((t) => t.groupId === 3).length, 15);
  assert.equal(ts[19].groupId, 4);
  assert.deepEqual(
    ts.slice(15).map((t) => t.groupId),
    [-1, -1, 1, -1, 4, -1, -1, -1]
  );
  gs[2].collapsed = false;
  Object.assign(ts[0], { active: true, discarded: false, status: 'loading' });
  tabs.onActivated.emit({ tabId: 1 });
  tabs.onUpdated.emit(1, { discarded: false }, ts[0]);
  await drain();
  assert.equal(ts[0].groupId, -1);
  assert.equal(gs[2].collapsed, true);
  Object.assign(ts[0], { active: false, discarded: true, status: 'unloaded' });
  tabs.onUpdated.emit(1, { discarded: true }, ts[0]);
  tabs.onReplaced.emit(1);
  await drain();
  assert.equal(gs.length, 4);
  assert.equal(ts[0].groupId, 3);
  Object.assign(ts[17], { active: true, discarded: false, status: 'complete' });
  tabs.onActivated.emit({ tabId: 18 });
  await drain();
  assert.equal(ts[17].groupId, 1);
  console.log('PASS');
})();

const prefs = require('../auto-tab-discard.json')['chrome.storage.local'];
assert.equal(prefs.mode, 'url-based');
assert.equal(prefs.period, 1800);
assert.equal(prefs['./plugins/trash/core.js'], false);
const rules = prefs['whitelist-url'].map((line) => {
  assert.ok(line.startsWith('re:'));
  return new RegExp(line.slice(3));
});
const matches = (url) => rules.some((rule) => rule.test(url));
for (const url of [
  'https://felixrieseberg.com/how-to-be-more-ambitious-a-tutorial-for-humans-with-models/',
  'https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/',
  'https://simplealpha.substack.com/p/working-hard-is-overrated',
  'https://x.com/user/status/123?s=1',
  'https://www.anthropic.com/research/example',
  'https://arxiv.org/abs/1234.56789',
])
  assert.ok(matches(url), url);
for (const url of [
  'https://x.com/home',
  'https://felixrieseberg.com/',
  'https://felixrieseberg.com/how-to-be-more-ambitious-a-tutorial-for-humans-with-models/edit',
  'https://x.com/messages',
  'https://chatgpt.com/c/example',
  'https://gemini.google.com/app',
  'http://localhost:8080/',
  'https://x.com.example.org/u/status/123',
])
  assert.ok(!matches(url), url);
