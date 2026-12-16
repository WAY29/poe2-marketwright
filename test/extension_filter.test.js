"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");

test("only an open Tier selector stacks above native affix selectors", () => {
  const styles = fs.readFileSync("content.css", "utf8");

  assert.doesNotMatch(
    styles,
    /\.poe2-marketwright-tier-control\s*\{[^}]*z-index:/
  );
  assert.match(
    styles,
    /\.poe2-marketwright-tier-control-open\s*\{\s*z-index:\s*6;/
  );
});

test("staged quick-add options retain their appearance while hovered", () => {
  const styles = fs.readFileSync("content.css", "utf8");

  assert.match(
    styles,
    /\.multiselect \.multiselect__option\[data-poe2-marketwright-quick-add-staged=['"]true['"]\]\.multiselect__option--highlight/
  );
  assert.match(
    styles,
    /\.multiselect__option\[data-poe2-marketwright-quick-add-staged=['"]true['"]\]\s*\{[\s\S]*background-color:\s*rgba\(142, 98, 42, 0\.34\) !important;/
  );
});

test("extension disables upstream Trade option snapping for continuous wheel scrolling", () => {
  const styles = fs.readFileSync("content.css", "utf8");

  assert.match(
    styles,
    /#trade \.multiselect \.multiselect__content-wrapper\s*\{[^}]*scroll-snap-type:\s*none !important;/
  );
});

test("trade filtering refreshes only after an item or category selection commits", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { isTradeSelectionCommitEvent };\n})();"
  );

  class FakeElement {
    constructor({ item = false, option = false, input = false } = {}) {
      this.item = item;
      this.option = option;
      this.input = input;
    }

    closest(selector) {
      if (this.item && selector.includes("search-bar")) {
        return this;
      }
      if (this.option && selector.includes("multiselect__option")) {
        return this;
      }
      return null;
    }

    matches(selector) {
      return this.input && selector === "input.multiselect__input";
    }
  }
  const sandbox = {
    window: { addEventListener() {} },
    document: { querySelectorAll() { return []; }, querySelector() { return null; } },
    location: { pathname: "/trade2" },
    console,
    Element: FakeElement,
    HTMLInputElement: class extends FakeElement {},
    HTMLTextAreaElement: class extends FakeElement {},
    MutationObserver: class {},
    chrome: {}
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });

  const itemInput = new FakeElement({ item: true, input: true });
  const itemOption = new FakeElement({ item: true, option: true });
  const itemRoot = new FakeElement({ item: true });
  const hooks = sandbox.window.__testHooks;
  assert.equal(hooks.isTradeSelectionCommitEvent({ type: "input", target: itemInput }), false);
  assert.equal(hooks.isTradeSelectionCommitEvent({ type: "click", target: itemInput }), false);
  assert.equal(hooks.isTradeSelectionCommitEvent({ type: "click", target: itemOption }), true);
  assert.equal(hooks.isTradeSelectionCommitEvent({ type: "keydown", key: "Enter", target: itemInput }), true);
  assert.equal(hooks.isTradeSelectionCommitEvent({ type: "keydown", key: "ArrowDown", target: itemInput }), false);
  assert.equal(hooks.isTradeSelectionCommitEvent({ type: "change", target: itemInput }), false);
  assert.equal(hooks.isTradeSelectionCommitEvent({ type: "change", target: itemRoot }), true);
});

test("page bridge applies native multi-token search only to item and stat selectors", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { getNativeWhitespaceSearchQuery, patchWhitespaceSearchFilter, isWhitespaceSearchTarget, installWhitespaceSearch, runtime };\n})();"
    );
  const listeners = [];
  const sandbox = {
    window: {
      addEventListener() {},
      postMessage() {},
      document: { addEventListener(type, listener) { listeners.push({ type, listener }); } }
    },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });

  const hooks = sandbox.window.__testHooks;
  const evaluated = [];
  const parent = {
    underline(text, search) {
      return search ? `native:${text}:${search}` : String(text);
    }
  };
  const item = {
    search: "金 戒指",
    $el: { matches(selector) { return selector.includes("search-bar"); } },
    $parent: parent,
    options: [{ label: "Items", entries: [{ text: "金光戒指" }, { text: "铜戒指" }] }],
    groupValues: "entries",
    groupLabel: "label",
    label: "text",
    internalSearch: true,
    hideSelected: false,
    taggable: false,
    optionsLimit: 500,
    filterAndFlat(groups, query) {
      evaluated.push(query);
      return query === "~金 戒指" ? [groups[0].entries[0]] : [];
    },
    underline(text, search) {
      return search ? `native:${text}:${search}` : String(text);
    },
    _computedWatchers: {
      filteredOptions: {
        getter() {
          return [];
        }
      }
    }
  };
  const stat = {
    search: "maximum life",
    options: [{ entries: [{ id: "explicit.stat_life", text: "+# to maximum Life" }] }],
    $el: { matches() { return false; } },
    _computedWatchers: { filteredOptions: { getter() { return this.search; } } }
  };
  const unrelated = {
    search: "gold ring",
    options: [{ entries: [{ type: "Gold Ring" }] }],
    $el: { matches() { return false; } },
    _computedWatchers: { filteredOptions: { getter() { return this.search; } } }
  };

  assert.equal(hooks.getNativeWhitespaceSearchQuery("金 戒指"), "~金 戒指");
  assert.equal(hooks.getNativeWhitespaceSearchQuery(" gold  ring "), "~gold ring");
  assert.equal(hooks.getNativeWhitespaceSearchQuery("戒指"), null);
  assert.equal(hooks.getNativeWhitespaceSearchQuery("~金 戒指"), null);
  assert.equal(hooks.isWhitespaceSearchTarget(item), true);
  assert.equal(hooks.isWhitespaceSearchTarget(stat), true);
  assert.equal(hooks.isWhitespaceSearchTarget(unrelated), false);

  hooks.runtime.app = { $children: [{ $refs: { search: item } }] };
  hooks.installWhitespaceSearch();
  assert.equal(listeners.length, 1);
  assert.deepStrictEqual(item._computedWatchers.filteredOptions.getter.call(item), [{ text: "金光戒指" }]);
  assert.equal(item.search, "金 戒指");
  assert.deepStrictEqual(evaluated, ["~金 戒指"]);
  assert.equal(item.underline("金光戒指", "金 戒指"), "<strong>金</strong>光<strong>戒指</strong>");
  assert.equal(item.underline("金光戒指", "~金 戒指"), "native:金光戒指:~金 戒指");
  assert.equal(parent.underline("金光戒指", "金 戒指"), "<strong>金</strong>光<strong>戒指</strong>");
});

test("page bridge patches Vue 3 search accessors and resolves both component markers", () => {
  const source = fs.readFileSync("page-bridge.js", "utf8")
    .replace(`  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`, "")
    .replace(/\n\}\)\(\);\s*$/, "\n  window.__testHooks = { patchWhitespaceSearchFilter, getVueComponentFromElement, runtime };\n})();");
  const sandbox = { window: { addEventListener() {}, postMessage() {} }, console };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  const ctx = {};
  const component = {
    $: { ctx },
    $el: { matches() { return true; } },
    search: "ring gold",
    options: [{ text: "Gold Ring" }, { text: "Gold Amulet" }],
    internalSearch: true,
    customLabel(option) { return option.text; },
    optionsLimit: 100
  };
  Object.defineProperty(ctx, "filteredOptions", { configurable: true, get() { return ["native"]; } });
  assert.equal(hooks.patchWhitespaceSearchFilter(component), true);
  assert.deepEqual(structuredClone(ctx.filteredOptions), [{ text: "Gold Ring" }]);
  assert.equal(component.search, "ring gold");
  assert.equal(hooks.patchWhitespaceSearchFilter(component), true);
  component.search = "ring";
  assert.deepEqual(ctx.filteredOptions, ["native"]);
  component.search = "~ring gold";
  assert.deepEqual(ctx.filteredOptions, ["native"]);
  assert.equal(hooks.getVueComponentFromElement({ __vue__: component }), component);
  assert.equal(hooks.getVueComponentFromElement({ parentElement: { __vueParentComponent: { proxy: component } } }), component);
  assert.equal(hooks.getVueComponentFromElement({ __vueParentComponent: {} }), null);
  const parentElement = {};
  const element = { parentElement };
  const child = { $el: element };
  hooks.runtime.app = { $el: parentElement, $children: [child] };
  assert.equal(hooks.getVueComponentFromElement({ parentElement: element }), child);
  assert.equal(hooks.getVueComponentFromElement({}), null);
  Object.defineProperty(ctx, "filteredOptions", { configurable: false });
  assert.equal(hooks.patchWhitespaceSearchFilter({ ...component, $: { ctx } }), false);
});

test("native searches use aliases for the same item, stat, and category without replacing options", () => {
  const source = fs.readFileSync("page-bridge.js", "utf8")
    .replace(`  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`, "")
    .replace(/\n\}\)\(\);\s*$/, "\n  window.__testHooks = { patchWhitespaceSearchFilter, updateTradeSearchAliases };\n})();");
  const sandbox = { window: { addEventListener() {}, postMessage() {} }, console };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.updateTradeSearchAliases({
    items: [
      { en: "Crimson Amulet", zh_CN: "赤红项链", zh_TW: "赤紅項鍊" },
      { en: "Andvarius Gold Ring", zh_CN: "安德瓦里乌斯 金光戒指", zh_TW: "貪慾之記 金光戒指" }
    ],
    stats: [{ id: "explicit.stat_life", en: "+# to maximum Life", zh_CN: "+# 最大生命", zh_TW: "+# 最大生命" }],
    categories: [{ id: "accessory.amulet", en: "Amulet", zh_CN: "项链", zh_TW: "項鍊" }]
  });
  const amulet = { type: "Crimson Amulet", text: "赤紅項鍊" };
  const unique = { type: "Gold Ring", name: "Andvarius", flags: { unique: true }, text: "貪慾之記 金光戒指" };
  const unknown = { type: "Crimson Amulet", flags: { unique: true }, text: "Unknown Unique" };
  const life = { id: "explicit.stat_life", text: "+# 最大生命" };
  const category = { id: "accessory.amulet", text: "項鍊" };
  for (const [option, query, item] of [
    [amulet, "赤红项链", true], [amulet, "amulet crimson", true],
    [unique, "安德瓦里乌斯", true], [life, "life maximum", false], [category, "项链", false]
  ]) {
    const component = {
      search: query,
      $el: { matches() { return item; } },
      options: [option, unknown],
      internalSearch: true,
      customLabel(entry) { return entry.text; },
      optionsLimit: 100,
      _computedWatchers: { filteredOptions: { getter() { return []; } } }
    };
    assert.equal(hooks.patchWhitespaceSearchFilter(component), true);
    assert.deepEqual(component._computedWatchers.filteredOptions.getter.call(component), [option]);
    component.search = "definitely missing";
    assert.deepEqual(Array.from(component._computedWatchers.filteredOptions.getter.call(component)), []);
  }

  const component = {
    search: "~amulet 赤红",
    $el: { matches() { return true; } },
    options: [{ label: "Amulets", entries: [amulet, unknown] }],
    groupValues: "entries",
    groupLabel: "label",
    internalSearch: true,
    taggable: true,
    hideSelected: true,
    customLabel(entry) { return entry.text; },
    isNotSelected(entry) { return entry !== unique; },
    isExistingOption() { return false; },
    flatAndStrip(groups) {
      return groups.flatMap((group) => [{ $isLabel: true, $groupLabel: group.label }, ...group.entries]);
    },
    optionsLimit: 3,
    _computedWatchers: { filteredOptions: { getter() { return []; } } }
  };
  hooks.patchWhitespaceSearchFilter(component);
  const filtered = component._computedWatchers.filteredOptions.getter.call(component);
  assert.equal(filtered.length, 3);
  assert.equal(filtered[0].isTag, true);
  assert.equal(filtered[1].$groupLabel, "Amulets");
  assert.equal(filtered[2], amulet);
  assert.equal(amulet.type, "Crimson Amulet");
  assert.equal(amulet.text, "赤紅項鍊");
});

test("page bridge publishes committed item and category selection independently of input text", () => {
  const source = fs.readFileSync("page-bridge.js", "utf8")
    .replace(`  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`, "")
    .replace(/\n\}\)\(\);\s*$/, "\n  window.__testHooks = { captureTradeApp };\n})();");
  const watchers = [];
  const messages = [];
  const app = {
    $data: { static_: { knownStats: [] } },
    query: { type: "Gold Ring", filters: { type_filters: { filters: { category: { option: "accessory.ring" } } } } },
    $watch(getter, callback) { watchers.push({ getter, callback }); }
  };
  const sandbox = { window: { app, addEventListener() {}, postMessage(message) { messages.push(message); } }, console };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  assert.equal(sandbox.window.__testHooks.captureTradeApp(), true);
  assert.equal(sandbox.window.__testHooks.captureTradeApp(), true);
  assert.equal(watchers.length, 1);
  const selection = watchers[0].getter();
  app.search = "uncommitted text";
  assert.equal(watchers[0].getter(), selection);
  watchers[0].callback();
  assert.deepEqual(structuredClone(messages.at(-1).payload.selection), {
    name: "", type: "Gold Ring", category: "accessory.ring"
  });
  app.query = {};
  watchers[0].callback();
  assert.deepEqual(structuredClone(messages.at(-1).payload.selection), { name: "", type: "", category: "" });
});

test("Vue 3 publishes the mounted Trade query on load, category changes, clear and remount", () => {
  const messages = [];
  const watchers = [];
  const owner = (category) => ({
    static_: { leagues: [{ id: "Standard", text: "Standard" }] },
    query: { filters: { type_filters: { filters: { category: { option: category } } } } },
    $watch(getter, callback) {
      const watcher = { getter, callback, stopped: false };
      watchers.push(watcher);
      return () => { watcher.stopped = true; };
    }
  });
  const trade = { _vnode: { component: { proxy: owner("armour.shield") } } };
  let receive;
  const window = {
    app: { tagName: "DIV" },
    document: { querySelector: selector => selector === "#trade" ? trade : null, addEventListener() {} },
    addEventListener(type, fn) { if (type === "message") receive = fn; },
    postMessage(message) {
      if (message.type === "POE2_MARKETWRIGHT_STATE") messages.push(structuredClone(message.payload.selection));
    }
  };
  vm.runInNewContext(fs.readFileSync("page-bridge.js", "utf8"), { window, console });
  const update = () => receive({ source: window, data: {
    source: "poe2-marketwright", type: "POE2_MARKETWRIGHT_UPDATE", payload: { pageLanguage: "zh_TW_en" }
  } });
  assert.deepEqual(messages[0], { name: "", type: "", category: "armour.shield" });
  update();
  assert.equal(watchers.length, 1);
  const app = trade._vnode.component.proxy;
  const initial = watchers[0].getter();
  app.query.filters.type_filters.filters.category.option = "armour.targe";
  app.query.type = new Proxy({ option: "Pelage Targe" }, {});
  assert.notEqual(watchers[0].getter(), initial);
  watchers[0].callback();
  assert.deepEqual(messages.at(-1), { name: "", type: "Pelage Targe", category: "armour.targe" });
  app.query = null;
  watchers[0].callback();
  assert.deepEqual(messages.at(-1), { name: "", type: "", category: "" });
  trade._vnode.component.proxy = owner("armour.crestshield");
  update();
  assert.equal(watchers.length, 2);
  assert.equal(watchers[0].stopped, true);
  assert.equal(messages.at(-1).category, "armour.crestshield");
});

test("automatic selection uses committed native identities when selected options are not rendered", () => {
  const source = fs.readFileSync("content.js", "utf8")
    .replace(`  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`, "")
    .replace(/\n\}\)\(\);\s*$/, "\n  window.__testHooks = { inferActiveSelection, runtime };\n})();");
  const sandbox = { window: { addEventListener() {} }, document: {}, location: { pathname: "/trade2" }, console, chrome: {} };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.data = {
    itemNameToSelection: {
      "gold ring": { kind: "page", id: "Rings" },
      "andvarius gold ring": { kind: "page", id: "Rings", uniqueItemType: "Andvarius Gold Ring" }
    },
    itemNameToPage: {},
    logicalCategories: { Gloves: { pageSlugs: ["Gloves_str", "Gloves_dex"] } }
  };
  hooks.runtime.categoryAliasToSelection = { gloves: { kind: "logical", id: "Gloves" } };
  hooks.runtime.tradeSearchRecords.categories = [{ id: "armour.gloves", en: "Gloves" }];
  hooks.runtime.bridgeSelection = { type: "Gold Ring" };
  assert.equal(hooks.inferActiveSelection().id, "Rings");
  hooks.runtime.bridgeSelection = { type: { option: "Gold Ring" } };
  assert.equal(hooks.inferActiveSelection().id, "Rings");
  hooks.runtime.bridgeSelection = { category: "armour.gloves" };
  assert.equal(hooks.inferActiveSelection().id, "Gloves");
  hooks.runtime.bridgeSelection = { type: "Gold Ring", category: "armour.gloves" };
  assert.equal(hooks.inferActiveSelection().id, "Gloves");
  hooks.runtime.bridgeSelection = { name: "Andvarius", type: "Gold Ring", category: "armour.gloves" };
  assert.equal(hooks.inferActiveSelection().uniqueItemType, "Andvarius Gold Ring");
  hooks.runtime.bridgeSelection = {};
  assert.equal(hooks.inferActiveSelection(), null);
  hooks.runtime.bridgeSelection = { category: "unknown.category", type: "Unknown Item" };
  assert.equal(hooks.inferActiveSelection(), null);
});

test("page bridge limits Tier options to the selected exact category", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { getTierOptions, runtime };\n})();"
    );
  const sandbox = {
    window: { addEventListener() {}, postMessage() {}, document: {} },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.tierMappings = {
    Rings: { "explicit.stat_damage": [{ tier: 1, min: 17 }] },
    Belts: { "explicit.stat_damage": [{ tier: 1, min: 25 }] }
  };
  hooks.runtime.tierPageLabels = { Rings: "戒指", Belts: "腰带" };

  const global = structuredClone(hooks.getTierOptions("explicit.stat_damage"));
  hooks.runtime.tierPageId = "Rings";
  const exact = structuredClone(hooks.getTierOptions("explicit.stat_damage"));
  hooks.runtime.tierPageId = null;
  hooks.runtime.tierMappings.Boots_int = { "explicit.stat_damage": [{ tier: 1, min: 9 }] };
  hooks.runtime.tierPageLabels.Boots_int = "靴子 (智慧)";
  hooks.runtime.tierPageIds = ["Rings", "Belts"];
  const logical = structuredClone(hooks.getTierOptions("explicit.stat_damage"));
  assert.deepStrictEqual(global, [
    { tier: 1, min: 25, pageId: "Belts", label: "腰带 T1" },
    { tier: 1, min: 17, pageId: "Rings", label: "戒指 T1" }
  ]);
  assert.deepStrictEqual(exact, [{ tier: 1, min: 17, pageId: "Rings", label: "T1" }]);
  assert.deepStrictEqual(logical, [
    { tier: 1, min: 25, pageId: "Belts", label: "腰带 T1" },
    { tier: 1, min: 17, pageId: "Rings", label: "戒指 T1" }
  ]);
});

test("tier observer watches documentElement so remounted #trade still refreshes", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  const source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { installTierControls, runtime };\n})();"
    );
  const observed = [];
  const documentElement = { id: "documentElement" };
  const trade = { id: "trade" };
  class FakeMutationObserver {
    observe(target, options) {
      observed.push({ target, options });
    }
  }
  const sandbox = {
    window: {
      addEventListener() {},
      postMessage() {},
      document: {
        documentElement,
        addEventListener() {},
        querySelector(selector) {
          return selector === "#trade" ? trade : null;
        }
      }
    },
    MutationObserver: FakeMutationObserver,
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  sandbox.window.__testHooks.installTierControls();
  assert.equal(observed.length, 1);
  assert.equal(observed[0].target.id, "documentElement");
  assert.equal(observed[0].options.childList, true);
  assert.equal(observed[0].options.subtree, true);

  const contentSource = fs.readFileSync("content.js", "utf8")
    .replace(`  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`, "")
    .replace(/\n\}\)\(\);\s*$/, `
  bindFavoriteStorageSync = bindFavoritesPanelMessages = bindTradeControlListeners =
    bindTradeInteractionListeners = bindQuickAddListeners = () => {};
  window.__testHooks = { bindGlobalListeners };
})();`);
  const contentSandbox = {
    ...sandbox,
    document: sandbox.window.document,
    location: { pathname: "/trade2" },
    chrome: {}
  };
  vm.runInNewContext(contentSource, contentSandbox, { filename: "content.js" });
  contentSandbox.window.__testHooks.bindGlobalListeners();
  assert.equal(observed.length, 2);
  assert.equal(observed[1].target, documentElement);
});

test("page bridge localizes Trade status, price, and league options", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { localizeTradeOptions, runtime };\n})();"
    );
  const statusOptions = [
    { id: "available", text: "Instant Buyout and In Person" },
    { id: "securable", text: "Instant Buyout" },
    { id: "onlineleague", text: "In Person (Online in League)" },
    { id: "online", text: "In Person (Online)" },
    { id: "any", text: "Any" },
  ];
  const leagueOptions = [
    { id: "Runes of Aldur", text: "Runes of Aldur" },
    { id: "HC Runes of Aldur", text: "HC Runes of Aldur" },
  ];
  const priceOptions = [
    { id: "divine", text: "Divine Orb" },
    { id: "mirror", text: "Mirror of Kalandra" },
  ];
  const currencyOptions = [
    { id: "exalted", text: "崇高石" },
    { id: "chaos", text: "混沌石" },
    { id: "divine", text: "神聖石" }
  ];
  const statusSelect = {
    options: statusOptions,
    trackBy: "id",
    value: statusOptions[0],
    internalValue: [{ id: "available", text: "Instant Buyout and In Person" }],
    refreshes: 0,
    $forceUpdate() { this.refreshes += 1; },
    $children: []
  };
  const leagueSelect = {
    options: leagueOptions,
    trackBy: "id",
    value: leagueOptions[0],
    internalValue: [{ id: "Runes of Aldur", text: "Runes of Aldur" }],
    refreshes: 0,
    $forceUpdate() { this.refreshes += 1; },
    $children: []
  };
  const sandbox = {
    window: { addEventListener() {}, postMessage() {} },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.app = {
    $data: {
      static_: {
        propertyFilters: [{ id: "trade_filters", filters: [{ id: "price", option: { options: priceOptions } }] }],
        exchangeData: currencyOptions
      }
    },
    $children: [{ statusOptions, $children: [{ leagueOptions, $children: [] }, statusSelect, leagueSelect] }]
  };
  hooks.runtime.tradeClientLocalization = {
    enabled: true,
    language: "zh_TW_en",
    locale: "zh_TW",
    statusOptions: {
      available: { en: "Instant Buyout and In Person", zh_TW: "即刻購買以及面對面交易" },
      securable: { en: "Instant Buyout", zh_TW: "即刻購買" },
      onlineleague: { en: "In Person (Online in League)", zh_TW: "面對面交易(聯盟在線)" },
      online: { en: "In Person (Online)", zh_TW: "面對面交易(在線)" },
      any: { en: "Any", zh_TW: "任何" }
    },
    strings: {},
    statGroups: {}
  };
  hooks.runtime.lastPayload = {
    pageLanguage: "zh_TW_en",
    pageTranslationEnabled: true,
    filterOptionTexts: {
      "trade_filters/price": {
        mirror: { en: "Mirror of Kalandra", zh_CN: "卡兰德的魔镜", zh_TW: "卡蘭德魔鏡" }
      }
    },
    leagueOptionTexts: {
      "Runes of Aldur": { en: "Runes of Aldur", zh_TW: "阿德爾的符文" },
      "HC Runes of Aldur": { en: "HC Runes of Aldur", zh_TW: "阿德爾的符文 專家模式" }
    },
    staticEntryTexts: {
      exalted: { en: "Exalted Orb", zh_TW: "崇高石" },
      chaos: { en: "Chaos Orb", zh_TW: "混沌石" },
      divine: { en: "Divine Orb", zh_TW: "神聖石" }
    }
  };
  hooks.localizeTradeOptions();
  const localized = structuredClone(statusOptions.map((option) => option.text));
  const localizedLeagues = structuredClone(leagueOptions.map((option) => option.text));
  const localizedPrices = structuredClone(priceOptions.map((option) => option.text));
  const localizedCurrencies = structuredClone(currencyOptions.map((option) => option.text));
  const localizedSelected = structuredClone({
    status: statusSelect.internalValue[0].text,
    league: leagueSelect.internalValue[0].text,
    refreshes: [statusSelect.refreshes, leagueSelect.refreshes]
  });
  hooks.runtime.lastPayload.pageLanguage = "en";
  hooks.runtime.tradeClientLocalization = { enabled: false, language: "en", locale: "en", statusOptions: {}, strings: {}, statGroups: {} };
  hooks.localizeTradeOptions();
  const restored = structuredClone(statusOptions.map((option) => option.text));
  const restoredLeagues = structuredClone(leagueOptions.map((option) => option.text));
  const restoredPrices = structuredClone(priceOptions.map((option) => option.text));
  const restoredCurrencies = structuredClone(currencyOptions.map((option) => option.text));
  const restoredSelected = structuredClone({
    status: statusSelect.internalValue[0].text,
    league: leagueSelect.internalValue[0].text,
    refreshes: [statusSelect.refreshes, leagueSelect.refreshes]
  });

  assert.deepStrictEqual(localized, ["即刻購買以及面對面交易 (Instant Buyout and In Person)", "即刻購買 (Instant Buyout)", "面對面交易(聯盟在線) (In Person (Online in League))", "面對面交易(在線) (In Person (Online))", "任何 (Any)"]);
  assert.deepStrictEqual(localizedLeagues, ["阿德爾的符文 (Runes of Aldur)", "阿德爾的符文 專家模式 (HC Runes of Aldur)"]);
  assert.deepStrictEqual(localizedPrices, ["神聖石 (Divine Orb)", "卡蘭德魔鏡 (Mirror of Kalandra)"]);
  assert.deepStrictEqual(localizedCurrencies, ["崇高石 (Exalted Orb)", "混沌石 (Chaos Orb)", "神聖石 (Divine Orb)"]);
  assert.deepStrictEqual(localizedSelected, {
    status: "即刻購買以及面對面交易 (Instant Buyout and In Person)",
    league: "阿德爾的符文 (Runes of Aldur)",
    refreshes: [1, 1]
  });
  assert.deepStrictEqual(restored, ["Instant Buyout and In Person", "Instant Buyout", "In Person (Online in League)", "In Person (Online)", "Any"]);
  assert.deepStrictEqual(restoredLeagues, ["Runes of Aldur", "HC Runes of Aldur"]);
  assert.deepStrictEqual(restoredPrices, ["Divine Orb", "Mirror of Kalandra"]);
  assert.deepStrictEqual(restoredCurrencies, ["Exalted Orb", "Chaos Orb", "Divine Orb"]);
  assert.deepStrictEqual(restoredSelected, {
    status: "Instant Buyout and In Person",
    league: "Runes of Aldur",
    refreshes: [1, 1]
  });
});

test("page bridge localizes the Vue 3 league catalogue after Trade mounts", () => {
  const source = fs.readFileSync("page-bridge.js", "utf8");
  const league = { id: "Conquerors of Wraeclast", realm: "poe2", text: "PoE2 - Conquerors of Wraeclast" };
  const unknown = { id: "Future League", realm: "poe2", text: "PoE2 - Future League" };
  const leagues = [league, unknown];
  const renders = [];
  const ctx = {};
  const initialLabel = league.text;
  Object.defineProperty(ctx, "currentOptionLabel", { configurable: true, get: () => initialLabel });
  const select = {
    options: leagues.slice(),
    modelValue: league,
    $: { ctx },
    $options: { computed: { currentOptionLabel() { return this.modelValue.text; } } },
    $forceUpdate() { renders.push(ctx.currentOptionLabel); }
  };
  const trade = {};
  let receiveMessage;
  let onMount;
  let watching = false;
  const window = {
    app: {}, // The named #app DOM element, not a Vue instance.
    document: {
      documentElement: {},
      querySelector(selector) { return selector === "#trade" ? trade : null; },
      addEventListener() {}
    },
    addEventListener(type, handler) { if (type === "message") receiveMessage = handler; },
    postMessage() {}
  };
  vm.runInNewContext(source, {
    window,
    console,
    MutationObserver: class {
      constructor(callback) { onMount = callback; }
      observe() { watching = true; }
      disconnect() { watching = false; }
    }
  }, { filename: "page-bridge.js" });
  const setLanguage = (pageLanguage, pageTranslationEnabled = true) => receiveMessage({
    source: window,
    data: {
      source: "poe2-marketwright",
      type: "POE2_MARKETWRIGHT_UPDATE",
      payload: {
        pageLanguage,
        pageTranslationEnabled,
        leagueOptionTexts: { [league.id]: { zh_CN: "瓦尔克拉斯征服者", zh_TW: "瓦爾克拉斯征服者" } }
      }
    }
  });

  setLanguage("zh_TW_en");
  assert.equal(watching, true);
  const panel = { leagueOptions: select.options, $refs: { league: select } };
  trade._vnode = { component: { proxy: { static_: { leagues } }, subTree: { children: [{ component: { proxy: panel } }] } } };
  onMount();
  assert.equal(watching, false);
  assert.equal(league.text, "PoE2 - 瓦爾克拉斯征服者 (Conquerors of Wraeclast)");
  assert.equal(unknown.text, "PoE2 - Future League");
  setLanguage("zh_TW_en");
  assert.equal(renders.length, 1);

  setLanguage("zh_CN");
  setLanguage("zh_CN", false);
  assert.deepEqual(renders, [
    "PoE2 - 瓦爾克拉斯征服者 (Conquerors of Wraeclast)",
    "PoE2 - 瓦尔克拉斯征服者",
    "PoE2 - Conquerors of Wraeclast"
  ]);
  assert.deepEqual(select.modelValue, { id: "Conquerors of Wraeclast", realm: "poe2", text: "PoE2 - Conquerors of Wraeclast" });
});

test("Vue 3 localizes native controls within the mounted search panel only", () => {
  let receive;
  const original = text => text;
  const control = {
    translate: original,
    filter: { input: { placeholder: "Enter account name..." } },
    $: { ctx: { get searchLabel() { return "Search"; } } },
    $options: { computed: { searchLabel() { return this.translate("Search"); } } }
  };
  const result = { translate: original };
  const options = [];
  const panel = { translate: original, leagueOptions: options, $refs: { league: { options } }, $: { subTree: { component: { proxy: control } } } };
  const menu = [];
  const link = { $options: { name: "RouterLink" }, $forceUpdate() { menu.push(owner.translate("History")); } };
  const subTree = { children: [{ component: { proxy: link } }, { component: { proxy: panel } }, { component: { proxy: result } }] };
  const owner = { translate: original, static_: { leagues: [{ id: "Standard", text: "Standard" }] }, $: { subTree } };
  const trade = { _vnode: { component: { proxy: owner, subTree } } };
  const window = {
    document: { querySelector: () => trade, addEventListener() {} }, postMessage() {},
    addEventListener(type, listener) { if (type === "message") receive = listener; }
  };
  vm.runInNewContext(fs.readFileSync("page-bridge.js", "utf8"), { window, console });
  const set = enabled => receive({ source: window, data: {
    source: "poe2-marketwright", type: "POE2_MARKETWRIGHT_TRADE_CLIENT_LOCALIZATION",
    payload: { enabled, locale: "zh_TW", strings: JSON.parse(fs.readFileSync("data/trade-client-localization.json", "utf8")).strings }
  } });
  set(true);
  assert.equal(panel.translate("Search Items..."), "搜尋物品...");
  assert.equal(control.translate("Show Filters"), "顯示篩選器");
  assert.equal(control.$.ctx.searchLabel, "搜尋");
  assert.equal(control.filter.input.placeholder, "輸入帳號名稱...");
  assert.equal(result.translate, original);
  set(true);
  assert.deepEqual(menu, ["歷史紀錄"]);
  set(false);
  assert.deepEqual(menu, ["歷史紀錄", "History"]);
  assert.equal(control.translate, original);
  assert.equal(control.$.ctx.searchLabel, "Search");
  assert.equal(control.filter.input.placeholder, "Enter account name...");
});

test("page bridge replays the current fetch on enabling currency conversion, not on every update or after navigation", async () => {
  const messages = [];
  let receive;
  const body = JSON.stringify({ result: [{ id: "first", listing: { price: { type: "~b/o", amount: 1, currency: "exalted" } } }] });
  const window = {
    location: { href: "https://www.pathofexile.com/trade2/search/poe2/Current%20League/query" },
    fetch: async () => ({ clone: () => ({ text: async () => body }) }),
    postMessage(message) { if (message.source === "poe2-marketwright-currency-conversion") messages.push(message); },
    addEventListener(type, listener) { if (type === "message") receive = listener; }
  };
  vm.runInNewContext(fs.readFileSync("page-bridge.js", "utf8"), { window, URL, console });
  const set = currencyConversionEnabled => receive({ source: window, data: {
    source: "poe2-marketwright", type: "POE2_MARKETWRIGHT_UPDATE", payload: { currencyConversionEnabled }
  } });
  await window.fetch("/api/trade2/fetch/first?query=query");
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(messages.length, 0);
  set(true);
  set(true);
  assert.equal(messages.length, 1);
  assert.equal(messages[0].league, "Current League");
  assert.equal(messages[0].body, body);
  set(false);
  window.location.href = "https://www.pathofexile.com/trade2/search/poe2/Next/other";
  set(true);
  assert.equal(messages.length, 1);
});

test("page bridge localizes stat-group UI before its selector renders", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { localizeTradeOptions, runtime };\n})();"
    );
  const statGroups = [
    { type: "and", title: "And" },
    { type: "count", title: "Count", tip: "Count matching stats." },
    { type: "mercenary", title: "Mercenary Skill Group", tip: "Filter by Mercenary skills." }
  ];
  let renders = 0;
  const translate = (text) => text;
  const panel = {
    translate,
    getStatGroupTemplate() {},
    $forceUpdate() { renders += 1; },
    $children: []
  };
  const sandbox = {
    window: { addEventListener() {}, postMessage() {} },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.app = {
    $data: { static_: { knownStats: [], propertyFilters: [], statGroups } },
    $children: [panel]
  };
  hooks.runtime.tradeClientLocalization = {
    enabled: true,
    locale: "zh_TW",
    strings: {
      "Stat Groups": { en: "Stat Groups", zh_TW: "屬性群組" }
    },
    statGroups: {
      and: { title: { en: "And", zh_TW: "且" } },
      count: {
        title: { en: "Count", zh_TW: "計數" },
        tip: { en: "Count matching stats.", zh_TW: "計算符合的屬性。" }
      },
      mercenary: {
        title: { en: "Mercenary Skill Group", zh_TW: "傭兵技能群組" },
        tip: { en: "Filter by Mercenary skills.", zh_TW: "依傭兵技能篩選。" }
      }
    }
  };

  hooks.localizeTradeOptions();
  assert.deepStrictEqual(structuredClone(statGroups), [
    { type: "and", title: "且" },
    { type: "count", title: "計數", tip: "計算符合的屬性。" },
    { type: "mercenary", title: "傭兵技能群組", tip: "依傭兵技能篩選。" }
  ]);
  assert.equal(panel.translate("Stat Groups"), "屬性群組");
  assert.equal(panel.translate("Unmapped"), "Unmapped");
  assert.ok(renders > 0);

  hooks.runtime.tradeClientLocalization = { enabled: false, locale: "en", strings: {}, statGroups: {} };
  hooks.localizeTradeOptions();
  assert.deepStrictEqual(structuredClone(statGroups), [
    { type: "and", title: "And" },
    { type: "count", title: "Count", tip: "Count matching stats." },
    { type: "mercenary", title: "Mercenary Skill Group", tip: "Filter by Mercenary skills." }
  ]);
  assert.equal(panel.translate, translate);
});

test("page bridge commits staged quick-add stats to the current stat group", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { toggleQuickAddStagedStat, commitQuickAddStagedStats, handleQuickAddBatchCommit, installQuickAddBatchCommitHandler, runtime };\n})();"
    );
  const commits = [];
  const messages = [];
  const listeners = [];
  class FakeElement {
    closest(selector) {
      return selector === ".poe2-marketwright-quick-add-batch-control button" ? this : null;
    }
  }
  const statGroup = { group: { id: 2 }, selectFilter() {} };
  const root = {
    __vue__: { $parent: statGroup },
    querySelectorAll() {
      return [];
    }
  };
  const sandbox = {
    window: {
      addEventListener() {},
      postMessage(message) {
        messages.push(message);
      },
      document: {
        addEventListener(type, listener) {
          listeners.push({ type, listener });
        },
        querySelector() {
          return root;
        }
      }
    },
    Element: FakeElement,
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.app = {
    $store: {
      commit(type, payload) {
        commits.push({ type, payload });
      }
    },
    $root: {
      save(dirty) {
        commits.push({ type: "save", dirty });
      }
    }
  };
  hooks.installQuickAddBatchCommitHandler();
  assert.equal(listeners.at(-1).type, "pointerdown");
  hooks.toggleQuickAddStagedStat(root, "explicit.stat_life");
  hooks.toggleQuickAddStagedStat(root, "explicit.stat_fire_resistance");
  hooks.commitQuickAddStagedStats();

  assert.deepStrictEqual(structuredClone(commits), [
    { type: "setStatFilter", payload: { group: 2, value: { id: "explicit.stat_life" } } },
    { type: "setStatFilter", payload: { group: 2, value: { id: "explicit.stat_fire_resistance" } } },
    { type: "save", dirty: true }
  ]);
  assert.equal(messages.at(-1).type, "POE2_MARKETWRIGHT_QUICK_ADD_COMMITTED");

  commits.length = 0;
  hooks.toggleQuickAddStagedStat(root, "explicit.stat_life");
  const event = {
    target: new FakeElement(),
    preventDefault() {
      this.prevented = true;
    },
    stopImmediatePropagation() {
      this.stopped = true;
    }
  };
  hooks.handleQuickAddBatchCommit(event);
  assert.equal(event.prevented, true);
  assert.equal(event.stopped, true);
  assert.deepEqual(structuredClone(commits), [
    { type: "setStatFilter", payload: { group: 2, value: { id: "explicit.stat_life" } } },
    { type: "save", dirty: true }
  ]);
});

test("page bridge stages a content-marked stat option without an active root marker", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { stageQuickAddMarkedOption, runtime };\n})();"
    );
  class FakeElement {
    constructor(parent = null) {
      this.parentElement = parent;
      this.classes = new Set();
      this.attributes = {};
      this.classList = {
        contains: (name) => this.classes.has(name),
        toggle: (name, enabled) => {
          if (enabled) {
            this.classes.add(name);
          } else {
            this.classes.delete(name);
          }
        }
      };
    }

    getAttribute(name) {
      return this.attributes[name] || null;
    }

    removeAttribute(name) {
      delete this.attributes[name];
    }

    setAttribute(name, value) {
      this.attributes[name] = value;
    }

    closest(selector) {
      for (let current = this; current; current = current.parentElement) {
        if (selector.startsWith(".") && current.classes.has(selector.slice(1))) {
          return current;
        }
        if (selector.includes("filter-group-body") && current === root) {
          return current;
        }
      }
      return null;
    }
  }
  const messages = [];
  const root = new FakeElement();
  const labelRow = new FakeElement(root);
  labelRow.classes.add("multiselect__element");
  const row = new FakeElement(root);
  row.classes.add("multiselect__element");
  const option = new FakeElement(row);
  option.classes.add("multiselect__option");
  option.attributes["data-poe2-marketwright-quick-add-stage"] = "test-stage";
  const statGroup = { group: { id: 2 }, selectFilter() {} };
  const component = {
    $el: root,
    $parent: statGroup,
    filteredOptions: [{ $isLabel: true }, { id: "explicit.stat_life" }],
    $refs: {
      list: {
        querySelector(selector) {
          return selector === ".multiselect__content" ? { children: [labelRow, row] } : null;
        }
      }
    }
  };
  root.querySelectorAll = () => [option];
  const sandbox = {
    window: {
      addEventListener() {},
      postMessage(message) {
        messages.push(message);
      },
      document: {
        querySelectorAll() {
          return [option];
        }
      }
    },
    Element: FakeElement,
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  sandbox.window.__testHooks.runtime.app = { $children: [component] };

  assert.equal(sandbox.window.__testHooks.stageQuickAddMarkedOption("test-stage"), true);
  assert.equal(option.attributes["data-poe2-marketwright-quick-add-stage"], undefined);
  assert.equal(option.attributes["data-poe2-marketwright-quick-add-staged"], "true");
  assert.deepEqual(structuredClone(messages.at(-1)), {
    source: "poe2-marketwright",
    type: "POE2_MARKETWRIGHT_QUICK_ADD_STATE",
    payload: { count: 1 }
  });
});

test("page bridge inserts a Tier selector for a Vue stat filter and updates min", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { getTierStatId, installTierControls, refreshTierControls, runtime };\n})();"
    );

  class FakeEvent {
    constructor(type, options = {}) {
      this.type = type;
      this.bubbles = options.bubbles;
    }
  }

  class FakeElement {
    constructor(ownerDocument) {
      this.ownerDocument = ownerDocument;
      this.children = [];
      this.listeners = new Map();
      this.attributes = {};
      this.emitted = [];
      this.className = "";
      const classes = new Set();
      this.classList = {
        add: (...names) => names.forEach((name) => classes.add(name)),
        contains: (name) => classes.has(name),
        remove: (...names) => names.forEach((name) => classes.delete(name)),
        toggle: (name, force) => {
          const enabled = force === undefined ? !classes.has(name) : force;
          if (enabled) {
            classes.add(name);
          } else {
            classes.delete(name);
          }
          return enabled;
        }
      };
      this.value = "";
    }

    addEventListener(type, listener) {
      this.listeners.set(type, [...(this.listeners.get(type) || []), listener]);
    }

    appendChild(child) {
      this.children.push(child);
      return child;
    }

    replaceChildren() {
      this.children = [];
    }

    querySelector(selector) {
      const className = selector.startsWith(".") ? selector.slice(1) : "";
      return this.children.find((child) => child.className === className) || null;
    }

    setAttribute(name, value) {
      this.attributes[name] = value;
    }

    getAttribute(name) {
      return this.attributes[name] || null;
    }

    dispatchEvent(event) {
      this.emitted.push(event.type);
      for (const listener of this.listeners.get(event.type) || []) {
        listener.call(this, event);
      }
      return true;
    }

    contains(target) {
      return target === this || this.children.some((child) => child.contains?.(target));
    }

    remove() {
      this.removed = true;
    }
  }

  class FakeInput extends FakeElement {
    constructor(ownerDocument) {
      super(ownerDocument);
      this._value = "";
    }

    get value() {
      return this._value;
    }

    set value(value) {
      this._value = String(value);
    }

    before(control) {
      this.tierControl = control;
    }
  }

  let filter;
  const documentListeners = new Map();
  const document = {
    documentElement: {},
    addEventListener(type, listener) {
      documentListeners.set(type, [...(documentListeners.get(type) || []), listener]);
    },
    createElement() {
      return new FakeElement(document);
    },
    querySelector() {
      return null;
    },
    querySelectorAll(selector) {
      return selector === "#trade .search-advanced-pane .filter" ? [filter] : [];
    }
  };
  const input = new FakeInput(document);
  const maxInput = new FakeInput(document);
  const filterBody = new FakeElement(document);
  filter = {
    parentElement: null,
    children: [filterBody],
    insertBefore(control, before) {
      this.children.splice(this.children.indexOf(before), 0, control);
      control.parentElement = this;
      return control;
    },
    querySelector(selector) {
      if (selector === "input.minmax") {
        return input;
      }
      if (selector === ".filter-body") {
        return filterBody;
      }
      if (selector === ".poe2-marketwright-tier-control") {
        return this.children.find((child) => child.className === "poe2-marketwright-tier-control") || null;
      }
      return null;
    },
    querySelectorAll(selector) {
      return selector === "input.minmax" ? [input, maxInput] : [];
    }
  };
  class FakeMutationObserver {
    constructor() {}

    observe() {}
  }
  const sandbox = {
    window: {
      addEventListener() {},
      postMessage() {},
      document,
      Event: FakeEvent,
      HTMLInputElement: FakeInput
    },
    MutationObserver: FakeMutationObserver,
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.app = { $children: [{ $el: filter, filter: { id: "explicit.stat_3032590688" } }] };
  hooks.runtime.tierMappings = {
    Rings: {
      "explicit.stat_3032590688": [
        { tier: 1, min: 20.6, exactMin: 17, exactMax: 25.5 },
        { tier: 2, exactMin: 14, exactMax: 20.5 }
      ]
    }
  };
  hooks.runtime.tierPageLabels = { Rings: "Rings" };

  assert.equal(hooks.getTierStatId(filter), "explicit.stat_3032590688");
  hooks.refreshTierControls();

  const control = filter.querySelector(".poe2-marketwright-tier-control");
  const select = control.querySelector(".poe2-marketwright-tier-select");
  const trigger = control.querySelector(".poe2-marketwright-tier-trigger");
  assert.equal(control.parentElement, filter);
  assert.equal(filter.children.indexOf(control), filter.children.indexOf(filterBody) - 1);
  assert.equal(select.attributes["aria-label"], "Tier");
  assert.equal(trigger.textContent, "T");
  assert.equal(select.size, 2);
  assert.deepEqual(select.children.map((option) => option.textContent), ["Rings T1", "Rings T2"]);

  let text = trigger.textContent;
  let textWrites = 0;
  Object.defineProperty(trigger, "textContent", {
    get() { return text; },
    set(value) { textWrites += 1; text = value; }
  });
  hooks.refreshTierControls();
  hooks.refreshTierControls();
  assert.equal(textWrites, 0);

  hooks.installTierControls();
  trigger.dispatchEvent(new FakeEvent("click"));
  assert.equal(control.classList.contains("poe2-marketwright-tier-control-open"), true);
  documentListeners.get("pointerdown")[0]({ target: {} });
  assert.equal(control.classList.contains("poe2-marketwright-tier-control-open"), false);

  select.value = "Rings:1";
  select.dispatchEvent(new FakeEvent("change"));
  assert.equal(input.value, "20.6");
  assert.equal(maxInput.value, "");
  assert.equal(trigger.textContent, "T1");
  assert.equal(textWrites, 1);

  select.value = "Rings:2";
  select.dispatchEvent(new FakeEvent("change"));
  assert.equal(input.value, "");
  assert.equal(trigger.textContent, "T2");

  hooks.runtime.tierMode = "exact";
  select.value = "Rings:1";
  select.dispatchEvent(new FakeEvent("change"));
  assert.equal(input.value, "17");
  assert.equal(maxInput.value, "25.5");

  hooks.runtime.tierMode = "minimum";
  select.value = "Rings:1";
  select.dispatchEvent(new FakeEvent("change"));
  assert.equal(input.value, "20.6");
  assert.equal(maxInput.value, "25.5");
});

test("corrupted +1 gem level preset writes the native proxy filters", () => {
  const bootstrapCall = `  waitForTradeApp();\n  installTradeApiHook();\n  notifyReady();`;
  let source = fs
    .readFileSync("page-bridge.js", "utf8")
    .replace(bootstrapCall, "")
    .replace(
      /\n\}\)\(\);\s*$/,
      "\n  window.__testHooks = { createCorruptedGemLevelControl, getCorruptedGemLevelPreset, applyCorruptedGemLevelPreset, runtime };\n})();"
    );
  const updates = [];
  const group = {
    group: { id: "misc_filters" },
    updateFilter(index, value) {
      updates.push({ group: this.group.id, index, value });
    }
  };
  const requirementsGroup = {
    group: { id: "req_filters" },
    updateFilter(index, value) {
      updates.push({ group: this.group.id, index, value });
    }
  };
  const gemLevel = { filter: { id: "gem_level" }, index: 0, $parent: group };
  const corrupted = { filter: { id: "corrupted" }, index: 1, $parent: group };
  const requirementsLevel = { filter: { id: "lvl" }, index: 0, $parent: requirementsGroup };
  let saves = 0;
  const sandbox = {
    window: { addEventListener() {}, postMessage() {}, document: {} },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "page-bridge.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.app = {
    $children: [gemLevel, corrupted, requirementsLevel],
    $root: { save() { saves += 1; } }
  };
  const document = {
    createElement(tagName) {
      return {
        tagName,
        children: [],
        attributes: {},
        append(...children) {
          this.children.push(...children);
        },
        appendChild(child) {
          this.children.push(child);
        },
        addEventListener() {},
        setAttribute(name, value) {
          this.attributes[name] = value;
        }
      };
    }
  };
  const control = hooks.createCorruptedGemLevelControl(document);
  const body = control.children[0];
  assert.equal(body.tagName, "span");
  assert.equal(body.className, "filter-body");
  assert.equal(body.children[0].tagName, "div");
  assert.equal(body.children[0].className, "filter-title");
  assert.equal(body.children[1].className, "sep");
  assert.equal(body.children[2].className, "form-control minmax poe2-marketwright-corrupted-gem-level-input");
  assert.equal(body.children[3].className, "sep");
  assert.equal(body.children[4].className, "form-control minmax poe2-marketwright-corrupted-gem-level-spacer");

  const preset = structuredClone(hooks.getCorruptedGemLevelPreset(19));
  assert.deepStrictEqual(preset, {
    gemLevel: { min: 19, max: 19 },
    requirementsLevel: { min: null, max: 78 },
    corrupted: { option: "true" }
  });
  assert.equal(hooks.getCorruptedGemLevelPreset(1), null);
  assert.equal(hooks.getCorruptedGemLevelPreset(22), null);
  assert.equal(hooks.applyCorruptedGemLevelPreset(preset), true);
  assert.deepStrictEqual(updates, [
    { group: "misc_filters", index: 0, value: { min: 19, max: 19 } },
    { group: "req_filters", index: 0, value: { min: null, max: 78 } },
    { group: "misc_filters", index: 1, value: { option: "true" } }
  ]);
  assert.equal(saves, 1);
});

test("quick add restores the native stat input and follows the active stat group", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { bindQuickAddListeners, enableQuickAdd, toggleQuickAdd, captureQuickAddSelection, handleQuickAddFocus, handleQuickAddKeydown, updateQuickAddQuery, refreshQuickAddControls, runtime };\n})();"
  );

  class FakeEvent {
    constructor(type, options = {}) {
      this.type = type;
      this.bubbles = options.bubbles;
    }
  }

  class FakeGroup {
    constructor() {
      this.input = null;
    }

    querySelector() {
      return this.input;
    }
  }

  class FakeInput {
    constructor(group, value = "") {
      this.group = group;
      this.value = value;
      this.events = [];
      this.attributes = {};
      this.classes = new Set();
      this.classList = {
        contains: (name) => this.classes.has(name),
        toggle: (name, enabled) => {
          if (enabled) {
            this.classes.add(name);
          } else {
            this.classes.delete(name);
          }
        }
      };
      this.focusCount = 0;
      this.clickCount = 0;
    }

    closest(selector) {
      if (selector === ".filter-group") {
        return this.group;
      }
      if (selector === ".multiselect.filter-select-mutate") {
        return {};
      }
      if (selector === ".multiselect__option") {
        return this.option ? this : null;
      }
      if (selector.includes("filter-group-body")) {
        return this.multiselect || null;
      }
      return null;
    }

    setAttribute(name, value) {
      this.attributes[name] = value;
    }

    getAttribute(name) {
      return this.attributes[name] || null;
    }

    matches() {
      return true;
    }

    focus() {
      this.focusCount += 1;
    }

    click() {
      this.clickCount += 1;
      this.value = "";
    }

    dispatchEvent(event) {
      this.events.push(event.type);
      return true;
    }
  }

  const timers = [];
  const documentListeners = new Map();
  const messages = [];
  const groupA = new FakeGroup();
  const groupB = new FakeGroup();
  const inputA = new FakeInput(groupA, "maximum life");
  const inputB = new FakeInput(groupB, "fire resistance");
  groupA.input = inputA;
  groupB.input = inputB;
  const sandbox = {
    window: {
      addEventListener() {},
      clearTimeout() {},
      postMessage(message) {
        messages.push(message);
      },
      getComputedStyle() {
        return { display: "block", visibility: "visible", opacity: "1" };
      },
      setTimeout(callback) {
        timers.push(callback);
        return timers.length;
      }
    },
    document: {
      addEventListener(type, listener) {
        documentListeners.set(type, listener);
      },
      querySelectorAll() {
        return [];
      }
    },
    Event: FakeEvent,
    clearTimeout() {},
    location: { pathname: "/trade2" },
    console,
    Element: FakeInput,
    HTMLInputElement: FakeInput,
    HTMLTextAreaElement: class extends FakeInput {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.bindQuickAddListeners();
  assert.equal(documentListeners.has("click"), true);
  assert.equal(documentListeners.has("mousedown"), false);

  hooks.enableQuickAdd(inputA);
  assert.equal(hooks.runtime.quickAdd.active, true);
  assert.equal(hooks.runtime.quickAdd.target, inputA);
  messages.length = 0;
  const option = new FakeInput(groupA);
  option.option = true;
  option.multiselect = { querySelector() { return inputA; } };
  const shiftClick = {
    shiftKey: true,
    target: option,
    preventDefault() {
      this.prevented = true;
    },
    stopImmediatePropagation() {
      this.stopped = true;
    }
  };
  documentListeners.get("click")(shiftClick);
  assert.equal(shiftClick.prevented, true);
  assert.equal(shiftClick.stopped, true);
  assert.equal(option.attributes["data-poe2-marketwright-quick-add-staged"], "true");
  assert.equal(option.attributes["data-poe2-marketwright-quick-add-stage"], "quick-add-stage-1");
  assert.deepEqual(structuredClone(messages.at(-1)), {
    source: "poe2-marketwright",
    type: "POE2_MARKETWRIGHT_QUICK_ADD_STAGE",
    payload: { token: "quick-add-stage-1" }
  });
  hooks.runtime.quickAdd.stagedCount = 1;
  messages.length = 0;
  documentListeners.get("click")({ shiftKey: false, target: option });
  assert.equal(messages.length, 0);
  assert.equal(hooks.captureQuickAddSelection(inputA), true);
  inputA.value = "";
  hooks.updateQuickAddQuery(inputA);
  assert.equal(hooks.runtime.quickAdd.query, "maximum life");
  assert.equal(hooks.captureQuickAddSelection(inputA), true);

  const replacement = new FakeInput(groupA);
  groupA.input = replacement;
  timers.shift()();
  assert.equal(replacement.value, "maximum life");
  assert.deepEqual(replacement.events, ["input"]);
  assert.equal(replacement.focusCount, 1);
  assert.equal(replacement.clickCount, 1);
  assert.equal(hooks.runtime.quickAdd.target, replacement);

  hooks.handleQuickAddFocus(inputB);
  assert.equal(hooks.runtime.quickAdd.target, inputB);
  assert.equal(hooks.captureQuickAddSelection(replacement), false);
  assert.equal(hooks.captureQuickAddSelection(inputB), true);

  hooks.handleQuickAddKeydown({ key: "Escape" });
  assert.equal(hooks.runtime.quickAdd.active, false);
  hooks.enableQuickAdd(replacement);
  assert.equal(hooks.toggleQuickAdd(replacement), false);
  assert.equal(hooks.runtime.quickAdd.active, false);
  hooks.enableQuickAdd(inputB);
  hooks.runtime.quickAdd.stagedCount = 1;
  groupB.isConnected = false;
  hooks.refreshQuickAddControls();
  assert.equal(hooks.runtime.quickAdd.active, false);
  assert.equal(hooks.runtime.quickAdd.stagedCount, 0);
});

test("quick-add controls do not mutate the DOM again when the staged count has not changed", () => {
  const source = fs.readFileSync("content.js", "utf8")
    .replace(`  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`, "")
    .replace(/\n\}\)\(\);\s*$/, "\n  window.__testHooks = { renderQuickAddCommitControl, runtime };\n})();");
  const controls = [];
  let mutations = 0;
  const wrapper = {
    appendChild(control) {
      mutations += 1;
      control.parentElement = wrapper;
      controls.push(control);
    }
  };
  const sandbox = {
    window: { addEventListener() {} },
    document: {
      querySelectorAll() { return controls; },
      createElement() {
        return {
          appendChild(button) { this.button = button; },
          querySelector() { return this.button; },
          remove() {
            mutations += 1;
            controls.splice(controls.indexOf(this), 1);
          }
        };
      }
    },
    location: { pathname: "/trade2" },
    console,
    chrome: {}
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.quickAdd.active = true;
  hooks.runtime.quickAdd.stagedCount = 1;
  hooks.runtime.quickAdd.target = { closest() { return { querySelector() { return wrapper; } }; } };
  hooks.renderQuickAddCommitControl();
  const initialMutations = mutations;
  hooks.renderQuickAddCommitControl();
  assert.equal(mutations, initialMutations);
  hooks.runtime.quickAdd.stagedCount = 2;
  hooks.renderQuickAddCommitControl();
  assert.equal(controls.length, 1);
  assert.ok(mutations > initialMutations);
  const changedMutations = mutations;
  hooks.renderQuickAddCommitControl();
  assert.equal(mutations, changedMutations);
});

test("page bridge hides unmatched known stats but keeps related pseudo", async () => {
  const listeners = [];
  const staticData = {
    knownStats: [
      {
        id: "pseudo",
        entries: [
          { id: "pseudo.pseudo_total_strength", text: "# total to Strength" },
          { id: "pseudo.pseudo_total_maximum_life", text: "# total maximum Life" },
          { id: "pseudo.pseudo_number_of_empty_prefix_mods", text: "# Empty Prefix Modifiers" },
          { id: "pseudo.pseudo_number_of_suffix_mods", text: "# Suffix Modifiers" },
          { id: "pseudo.pseudo_number_of_uses_remaining", text: "# uses remaining (Tablets)" }
        ]
      },
      {
        id: "explicit",
        entries: [
          { id: "explicit.stat_strength", text: "# to Strength" },
          { id: "explicit.stat_dexterity", text: "# to Dexterity" },
          { id: "explicit.stat_unclassified", text: "# unclassified future stat" }
        ]
      }
    ]
  };
  const window = {
    app: { $data: { static_: staticData } },
    addEventListener(type, listener) {
      if (type === "message") {
        listeners.push(listener);
      }
    },
    postMessage() {},
    setTimeout() {
      throw new Error("trade app should be captured synchronously");
    }
  };

  vm.runInNewContext(fs.readFileSync("page-bridge.js", "utf8"), { window, console }, {
    filename: "page-bridge.js"
  });
  listeners[0]({
    source: window,
    data: {
      source: "poe2-marketwright",
      type: "POE2_MARKETWRIGHT_UPDATE",
      payload: {
        enabled: true,
        allowedKeys: [],
        allowedStatIds: ["explicit.stat_strength"],
        allStatIds: ["explicit.stat_strength", "explicit.stat_dexterity"],
        allKeys: ["# to strength", "# to dexterity"]
      }
    }
  });

  const result = structuredClone(staticData.knownStats);
  const groups = Object.fromEntries((result).map((group) => [group["id"], group["entries"]]));
  assert.deepStrictEqual((groups["pseudo"]).map((entry) => entry["id"]), ["pseudo.pseudo_total_strength", "pseudo.pseudo_number_of_empty_prefix_mods", "pseudo.pseudo_number_of_suffix_mods", "pseudo.pseudo_number_of_uses_remaining"]);
  assert.deepStrictEqual((groups["explicit"]).map((entry) => entry["id"]), ["explicit.stat_strength"]);
});

test("page bridge keeps translated local stats only when their ids are allowed", async () => {
  const listeners = [];
  const staticData = {
    knownStats: [
      {
        id: "explicit",
        entries: [
          { id: "explicit.stat_4052037485", text: "# 能量护盾上限 (区域)" },
          { id: "explicit.stat_global_es", text: "# to maximum Energy Shield" }
        ]
      }
    ]
  };
  const window = {
    app: { $data: { static_: staticData } },
    addEventListener(type, listener) {
      if (type === "message") {
        listeners.push(listener);
      }
    },
    postMessage() {},
    setTimeout() {
      throw new Error("trade app should be captured synchronously");
    }
  };

  vm.runInNewContext(fs.readFileSync("page-bridge.js", "utf8"), { window, console }, {
    filename: "page-bridge.js"
  });

  const sendUpdate = (allowedStatIds) => {
    listeners[0]({
      source: window,
      data: {
        source: "poe2-marketwright",
        type: "POE2_MARKETWRIGHT_UPDATE",
        payload: {
          enabled: true,
          allowedKeys: ["# to maximum energy shield"],
          allowedStatIds,
          allStatIds: ["explicit.stat_4052037485", "explicit.stat_global_es"],
          allKeys: ["# to maximum energy shield", "# to maximum energy shield (local)"]
        }
      }
    });
    return structuredClone(staticData.knownStats[0].entries).map((entry) => entry.id);
  };

  assert.deepStrictEqual(sendUpdate([]), ["explicit.stat_global_es"]);
  assert.deepStrictEqual(sendUpdate(["explicit.stat_4052037485"]), [
    "explicit.stat_4052037485",
    "explicit.stat_global_es"
  ]);
});

test("content filter keeps related pseudo options", async () => {

  class FakeClassList {
    constructor() {
      this.values = new Set();
    }

    contains(name) {
      return this.values.has(name);
    }

    toggle(name, force) {
      if (force === undefined) {
        force = !this.values.has(name);
      }
      if (force) {
        this.values.add(name);
      } else {
        this.values.delete(name);
      }
      return this.values.has(name);
    }
  }

  class FakeElement {
    constructor(text, attributes = {}) {
      this.innerText = text;
      this.textContent = text;
      this.attributes = attributes;
      this.children = [];
      this.classList = new FakeClassList();
      this.id = attributes.id || "";
    }

    getAttribute(name) {
      return this.attributes[name] || null;
    }

    getClientRects() {
      return [{}];
    }

    matches() {
      return false;
    }

    querySelectorAll() {
      return this.children;
    }
  }

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { filterOptionGroup, runtime, HIDDEN_CLASS };\n})();"
  );

  const window = {
    addEventListener() {},
    clearTimeout() {},
    getComputedStyle() {
      return { display: "block", visibility: "visible", opacity: "1" };
    },
    innerHeight: 768,
    innerWidth: 1024,
    setTimeout() {
      return 1;
    }
  };
  const document = {};
  const location = { pathname: "/trade2" };
  const sandbox = {
    window,
    document,
    location,
    console,
    Element: FakeElement,
    HTMLInputElement: class extends FakeElement {},
    HTMLTextAreaElement: class extends FakeElement {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });

  const root = new FakeElement("");
  const pseudoStrengthById = new FakeElement("# total to Strength", {
    "data-id": "pseudo.pseudo_total_strength"
  });
  const pseudoStrengthByText = new FakeElement("Pseudo: # total to Strength");
  const pseudoLife = new FakeElement("Pseudo: # total maximum Life", {
    "data-id": "pseudo.pseudo_total_maximum_life"
  });
  const pseudoEmptyPrefix = new FakeElement("# Empty Prefix Modifiers", {
    "data-id": "pseudo.pseudo_number_of_empty_prefix_mods"
  });
  const pseudoSuffixByText = new FakeElement("Pseudo: # Suffix Modifiers");
  const pseudoEmptyPrefixZh = new FakeElement("Pseudo: 空前缀");
  const pseudoUsesRemaining = new FakeElement("# uses remaining (Tablets)", {
    "data-id": "pseudo.pseudo_number_of_uses_remaining"
  });
  const explicitKeep = new FakeElement("+# to Strength", {
    "data-id": "explicit.stat_strength"
  });
  const explicitHide = new FakeElement("+# to Dexterity", {
    "data-id": "explicit.stat_dexterity"
  });
  const explicitUnclassified = new FakeElement("# new future stat", {
    "data-id": "explicit.stat_unclassified"
  });
  const explicitPipeKeep = new FakeElement("# timeless stat", {
    "data-id": "explicit.stat_timeless|1"
  });
  root.children = [
    pseudoStrengthById,
    pseudoStrengthByText,
    pseudoLife,
    pseudoEmptyPrefix,
    pseudoSuffixByText,
    pseudoEmptyPrefixZh,
    pseudoUsesRemaining,
    explicitKeep,
    explicitHide,
    explicitUnclassified,
    explicitPipeKeep
  ];

  const hooks = window.__testHooks;
  hooks.runtime.ui.root = { contains() { return false; } };
  hooks.runtime.allPatterns = new Set([
    "# total to strength",
    "# total maximum life",
    "# to strength",
    "# to dexterity"
  ]);
  hooks.runtime.allStatIds = new Set([
    "explicit.stat_strength",
    "explicit.stat_dexterity",
    "explicit.stat_timeless|1"
  ]);

  const stats = { groups: 0, options: 0, matched: 0, hidden: 0 };
  hooks.filterOptionGroup(
    root,
    new Set(["# to strength"]),
    new Set(["explicit.stat_strength", "explicit.stat_timeless|1"]),
    stats
  );

  const result = structuredClone({
    hiddenClass: hooks.HIDDEN_CLASS,
    pseudoStrengthByIdHidden: pseudoStrengthById.classList.contains(hooks.HIDDEN_CLASS),
    pseudoStrengthByTextHidden: pseudoStrengthByText.classList.contains(hooks.HIDDEN_CLASS),
    pseudoLifeHidden: pseudoLife.classList.contains(hooks.HIDDEN_CLASS),
    pseudoEmptyPrefixHidden: pseudoEmptyPrefix.classList.contains(hooks.HIDDEN_CLASS),
    pseudoSuffixByTextHidden: pseudoSuffixByText.classList.contains(hooks.HIDDEN_CLASS),
    pseudoEmptyPrefixZhHidden: pseudoEmptyPrefixZh.classList.contains(hooks.HIDDEN_CLASS),
    pseudoUsesRemainingHidden: pseudoUsesRemaining.classList.contains(hooks.HIDDEN_CLASS),
    explicitKeepHidden: explicitKeep.classList.contains(hooks.HIDDEN_CLASS),
    explicitHideHidden: explicitHide.classList.contains(hooks.HIDDEN_CLASS),
    explicitUnclassifiedHidden: explicitUnclassified.classList.contains(hooks.HIDDEN_CLASS),
    explicitPipeKeepHidden: explicitPipeKeep.classList.contains(hooks.HIDDEN_CLASS),
    stats
  });
  assert.equal(result["pseudoStrengthByIdHidden"], false);
  assert.equal(result["pseudoStrengthByTextHidden"], false);
  assert.equal(result["pseudoLifeHidden"], true);
  assert.equal(result["pseudoEmptyPrefixHidden"], false);
  assert.equal(result["pseudoSuffixByTextHidden"], false);
  assert.equal(result["pseudoEmptyPrefixZhHidden"], false);
  assert.equal(result["pseudoUsesRemainingHidden"], false);
  assert.equal(result["explicitKeepHidden"], false);
  assert.equal(result["explicitHideHidden"], true);
  assert.equal(result["explicitUnclassifiedHidden"], true);
  assert.equal(result["explicitPipeKeepHidden"], false);
  assert.deepStrictEqual(result["stats"]["hidden"], 3);
});

test("content filter keeps resistance count when resistance is allowed", async () => {

  class FakeClassList {
    constructor() {
      this.values = new Set();
    }

    contains(name) {
      return this.values.has(name);
    }

    toggle(name, force) {
      if (force === undefined) {
        force = !this.values.has(name);
      }
      if (force) {
        this.values.add(name);
      } else {
        this.values.delete(name);
      }
      return this.values.has(name);
    }
  }

  class FakeElement {
    constructor(text, attributes = {}) {
      this.innerText = text;
      this.textContent = text;
      this.attributes = attributes;
      this.children = [];
      this.classList = new FakeClassList();
      this.id = attributes.id || "";
    }

    getAttribute(name) {
      return this.attributes[name] || null;
    }

    getClientRects() {
      return [{}];
    }

    matches() {
      return false;
    }

    querySelectorAll() {
      return this.children;
    }
  }

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { filterOptionGroup, runtime, HIDDEN_CLASS };\n})();"
  );

  const window = {
    addEventListener() {},
    clearTimeout() {},
    getComputedStyle() {
      return { display: "block", visibility: "visible", opacity: "1" };
    },
    innerHeight: 768,
    innerWidth: 1024,
    setTimeout() {
      return 1;
    }
  };
  const sandbox = {
    window,
    document: {},
    location: { pathname: "/trade2" },
    console,
    Element: FakeElement,
    HTMLInputElement: class extends FakeElement {},
    HTMLTextAreaElement: class extends FakeElement {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });

  const root = new FakeElement("");
  const pseudoCountResistances = new FakeElement("# total Resistances", {
    "data-id": "pseudo.pseudo_count_resistances"
  });
  const pseudoStrength = new FakeElement("# total to Strength", {
    "data-id": "pseudo.pseudo_total_strength"
  });
  const explicitColdResistance = new FakeElement("+#% to Cold Resistance", {
    "data-id": "explicit.stat_cold_resistance"
  });
  root.children = [pseudoCountResistances, pseudoStrength, explicitColdResistance];

  const hooks = window.__testHooks;
  hooks.runtime.ui.root = { contains() { return false; } };
  hooks.runtime.allPatterns = new Set([
    "# total resistances",
    "# total to strength",
    "#% to cold resistance"
  ]);
  hooks.runtime.allStatIds = new Set([
    "explicit.stat_cold_resistance"
  ]);

  const stats = { groups: 0, options: 0, matched: 0, hidden: 0 };
  hooks.filterOptionGroup(
    root,
    new Set(["#% to cold resistance"]),
    new Set(["explicit.stat_cold_resistance"]),
    stats
  );

  const result = structuredClone({
    pseudoCountResistancesHidden: pseudoCountResistances.classList.contains(hooks.HIDDEN_CLASS),
    pseudoStrengthHidden: pseudoStrength.classList.contains(hooks.HIDDEN_CLASS),
    explicitColdResistanceHidden: explicitColdResistance.classList.contains(hooks.HIDDEN_CLASS)
  });
  assert.equal(result["pseudoCountResistancesHidden"], false);
  assert.equal(result["pseudoStrengthHidden"], true);
  assert.equal(result["explicitColdResistanceHidden"], false);
});

test("content filter does not keep pseudo for incidental token overlap", async () => {

  class FakeClassList {
    constructor() {
      this.values = new Set();
    }

    contains(name) {
      return this.values.has(name);
    }

    toggle(name, force) {
      if (force === undefined) {
        force = !this.values.has(name);
      }
      if (force) {
        this.values.add(name);
      } else {
        this.values.delete(name);
      }
      return this.values.has(name);
    }
  }

  class FakeElement {
    constructor(text, attributes = {}) {
      this.innerText = text;
      this.textContent = text;
      this.attributes = attributes;
      this.children = [];
      this.classList = new FakeClassList();
      this.id = attributes.id || "";
    }

    getAttribute(name) {
      return this.attributes[name] || null;
    }

    getClientRects() {
      return [{}];
    }

    matches() {
      return false;
    }

    querySelectorAll() {
      return this.children;
    }
  }

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { filterOptionGroup, runtime, HIDDEN_CLASS };\n})();"
  );

  const window = {
    addEventListener() {},
    clearTimeout() {},
    getComputedStyle() {
      return { display: "block", visibility: "visible", opacity: "1" };
    },
    innerHeight: 768,
    innerWidth: 1024,
    setTimeout() {
      return 1;
    }
  };
  const sandbox = {
    window,
    document: {},
    location: { pathname: "/trade2" },
    console,
    Element: FakeElement,
    HTMLInputElement: class extends FakeElement {},
    HTMLTextAreaElement: class extends FakeElement {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });

  const root = new FakeElement("");
  const pseudoStrength = new FakeElement("# total to Strength", {
    "data-id": "pseudo.pseudo_total_strength"
  });
  const explicitDamagePerStrength = new FakeElement("#% increased Damage per # Strength", {
    "data-id": "explicit.stat_damage_per_strength"
  });
  const explicitOther = new FakeElement("+# to Dexterity", {
    "data-id": "explicit.stat_dexterity"
  });
  root.children = [pseudoStrength, explicitDamagePerStrength, explicitOther];

  const hooks = window.__testHooks;
  hooks.runtime.ui.root = { contains() { return false; } };
  hooks.runtime.allPatterns = new Set([
    "# total to strength",
    "#% increased damage per # strength",
    "# to dexterity"
  ]);
  hooks.runtime.allStatIds = new Set([
    "explicit.stat_damage_per_strength",
    "explicit.stat_dexterity"
  ]);

  const stats = { groups: 0, options: 0, matched: 0, hidden: 0 };
  hooks.filterOptionGroup(
    root,
    new Set(["#% increased damage per # strength"]),
    new Set(["explicit.stat_damage_per_strength"]),
    stats
  );

  const result = structuredClone({
    pseudoStrengthHidden: pseudoStrength.classList.contains(hooks.HIDDEN_CLASS),
    explicitDamagePerStrengthHidden: explicitDamagePerStrength.classList.contains(hooks.HIDDEN_CLASS),
    explicitOtherHidden: explicitOther.classList.contains(hooks.HIDDEN_CLASS)
  });
  assert.equal(result["pseudoStrengthHidden"], true);
  assert.equal(result["explicitDamagePerStrengthHidden"], false);
  assert.equal(result["explicitOtherHidden"], true);
});

test("content auto detects expedition logbooks without map affixes", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { inferSelectionFromTexts, runtime };\n})();"
  );

  const window = {
    addEventListener() {},
    clearTimeout() {},
    getComputedStyle() {
      return { display: "block", visibility: "visible", opacity: "1" };
    },
    innerHeight: 768,
    innerWidth: 1024,
    setTimeout() {
      return 1;
    }
  };
  const sandbox = {
    window,
    document: {},
    location: { pathname: "/trade2" },
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });

  const hooks = window.__testHooks;
  hooks.runtime.data = {
    itemNameToPage: {
      "expedition logbook": "Expedition_Tablet"
    },
    itemNameToSelection: {
      "expedition logbook": { kind: "page", id: "Expedition_Logbook" },
      "先祖秘藏日志": { kind: "page", id: "Expedition_Logbook" },
      "探險日誌": { kind: "page", id: "Expedition_Logbook" }
    },
    pageCategories: {
      Expedition_Logbook: { allowedPatterns: [], allowedStatIds: [] }
    }
  };
  hooks.runtime.itemLookupEntries = [
    "expedition logbook",
    "先祖秘藏日志",
    "探險日誌"
  ];
  hooks.runtime.categoryAliasToSelection = {
    "探险碑牌": { kind: "page", id: "Expedition_Tablet" }
  };
  hooks.runtime.categoryLookupEntries = ["探险碑牌"];

  const detectItem = (text) => hooks.inferSelectionFromTexts(new Set([text]), {
    allowItems: true,
    allowCategories: false
  });

  const result = structuredClone({
    simplifiedLogbook: detectItem("先祖秘藏日志"),
    traditionalLogbook: detectItem("探險日誌"),
    englishLogbook: detectItem("Expedition Logbook"),
    expeditionTablet: detectItem("探险碑牌")
  });
  assert.deepStrictEqual(result["simplifiedLogbook"], {"kind": "page", "id": "Expedition_Logbook", "source": "item", "match": "先祖秘藏日志"});
  assert.deepStrictEqual(result["traditionalLogbook"], {"kind": "page", "id": "Expedition_Logbook", "source": "item", "match": "探險日誌"});
  assert.deepStrictEqual(result["englishLogbook"], {"kind": "page", "id": "Expedition_Logbook", "source": "item", "match": "expedition logbook"});
  assert.deepStrictEqual(result["expeditionTablet"], {"kind": "page", "id": "Expedition_Tablet", "source": "item", "match": "探险碑牌"});
});

test("content adds the selected unique base type stat union", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getAllowedPatterns, getAllowedStatIds, inferSelectionFromTexts, runtime };\n})();"
  );
  const window = { addEventListener() {} };
  const sandbox = {
    window,
    document: {},
    location: { pathname: "/trade2" },
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });

  const hooks = window.__testHooks;
  hooks.runtime.state = { filteringEnabled: true };
  hooks.runtime.data = {
    itemNameToSelection: {
      "從無到有 鑽石": { kind: "page", id: "Ruby" }
    },
    uniqueItemTypeByName: {
      "從無到有 鑽石": "diamond"
    },
    uniqueItemTypeArtifacts: {
      diamond: {
        allowedPatterns: ["Other Diamond Modifier"],
        allowedStatIds: ["explicit.stat_other_diamond"]
      }
    },
    itemNameToPage: {},
    pageCategories: {
      Ruby: {
        allowedPatterns: ["Passives in Radius can be Allocated without being connected to your tree"],
        allowedStatIds: ["explicit.stat_radius_passives"]
      }
    },
    logicalCategories: {}
  };
  hooks.runtime.itemLookupEntries = ["從無到有 鑽石"];
  hooks.runtime.categoryAliasToSelection = {
    鑽石: { kind: "page", id: "Diamond" }
  };
  hooks.runtime.categoryLookupEntries = ["鑽石"];

  const selection = hooks.inferSelectionFromTexts(new Set(["從無到有 鑽石"]), {
    allowItems: true,
    allowCategories: false
  });
  const result = structuredClone({
    selection,
    patterns: Array.from(hooks.getAllowedPatterns(selection)).sort(),
    statIds: Array.from(hooks.getAllowedStatIds(selection)).sort()
  });
  assert.deepStrictEqual(result, {
    selection: {
      kind: "page",
      id: "Ruby",
      uniqueItemType: "diamond",
      source: "item",
      match: "從無到有 鑽石"
    },
    patterns: [
      "other diamond modifier",
      "passives in radius can be allocated without being connected to your tree"
    ],
    statIds: ["explicit.stat_other_diamond", "explicit.stat_radius_passives"]
  });
});

test("content prioritizes a selected unique over a conflicting category", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { chooseActiveSelection, runtime };\n})();"
  );
  const sandbox = {
    window: { addEventListener() {} },
    document: {},
    location: { pathname: "/trade2" },
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });

  const hooks = sandbox.window.__testHooks;
  const unique = { kind: "page", id: "Diamond", uniqueItemType: "diamond" };
  const category = { kind: "page", id: "Ruby" };
  const ordinary = { kind: "page", id: "Diamond" };
  assert.deepStrictEqual(structuredClone({
    unique: hooks.chooseActiveSelection(unique, category),
    ordinary: hooks.chooseActiveSelection(ordinary, category)
  }), {
    unique,
    ordinary: category
  });
});

test("content classifies favorite by base name and trade category", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getFavoriteItemClassification, runtime };\n})();"
  );

  const window = {
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: {},
    location: { pathname: "/trade2" },
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.data = {
    itemNameToSelection: {
      "warmonger bow": { kind: "page", id: "Bows" }
    },
    itemNameToPage: {}
  };

  const result = structuredClone(hooks.getFavoriteItemClassification({
    name: "Spirit Fletch",
    typeLine: "Warmonger Bow"
  }));
  assert.deepStrictEqual(result, {"baseName": "Warmonger Bow", "category": "weapon.bow", "itemType": "Bow", "selection": {"kind": "page", "id": "Bows"}});
});

test("current shield pages agree with Trade categories, tier data and both localized labels", () => {
  const source = fs.readFileSync("content.js", "utf8")
    .replace(`  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`, "")
    .replace(/\n\}\)\(\);\s*$/, "\n  window.h = { getFavoriteItemClassification, getAffixViewerPageId, runtime };\n})();");
  const sandbox = { window: {}, document: {}, location: { pathname: "/trade2" }, console, chrome: {} };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const { getFavoriteItemClassification, getAffixViewerPageId, runtime } = sandbox.window.h;
  const data = JSON.parse(fs.readFileSync("data/affix-filter-data.json", "utf8"));
  runtime.data = data;
  const native = JSON.parse(fs.readFileSync("data/trade-item-localization.json", "utf8"));
  const pages = [
    ["Tower_Shields", "Splintered Tower Shield", "armour.towershield"],
    ["Targes", "Pelage Targe", "armour.targe"],
    ["Crest_Shields", "Sigil Crest Shield", "armour.crestshield"]
  ];
  assert.deepEqual(data.logicalCategories.Shields.pageSlugs, pages.map(([slug]) => slug));
  for (const [slug, baseType, category] of pages) {
    const item = { baseType };
    const classification = getFavoriteItemClassification(item);
    assert.equal(classification.selection.id, slug);
    assert.equal(classification.category, category);
    assert.equal(getAffixViewerPageId(item), slug);
    assert.ok(Object.keys(data.tierMappings[slug]).length > 0);
    const record = data.tradeLocalization.search.categories.find(entry => entry.id === category);
    assert.equal(record.en, classification.itemType);
    for (const locale of ["zh_CN", "zh_TW"]) {
      const messages = JSON.parse(fs.readFileSync(`_locales/${locale}/messages.json`, "utf8"));
      assert.equal(record[locale], messages[`selectionPage_${slug}`].message);
      assert.equal(native.strings[record.en][locale], record[locale]);
    }
  }
});

test("content ignores unsupported favorite items without logging on repeated refreshes", async () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getFavoriteItemClassification, runtime };\n})();"
  );

  const warnings = [];
  const window = {
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: {},
    location: { pathname: "/trade2" },
    console: { warn(...args) { warnings.push(args); } },
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.data = { itemNameToPage: {}, itemNameToSelection: {} };

  const unsupportedCurrency = { typeLine: "Aldur's Saga" };
  const result = structuredClone([
    hooks.getFavoriteItemClassification(unsupportedCurrency),
    hooks.getFavoriteItemClassification(unsupportedCurrency)
  ]);

  assert.deepStrictEqual(result, [null, null]);
  assert.deepStrictEqual(warnings, []);
});

test("current link favorite uses selected base name for its default name", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getCurrentLinkFavoriteContext, getLinkFavoriteDisplayNameFromSelections, runtime };\n})();"
  );

  const selected = {
    textContent: "Warmonger Bow",
    getAttribute() { return ""; }
  };
  const itemRoot = {
    matches() { return true; },
    closest() { return null; },
    querySelectorAll() { return [selected]; }
  };
  const document = {
    querySelector(selector) {
      if (selector.includes("input.multiselect__input")) return null;
      if (selector.includes("search-bar")) return itemRoot;
      return null;
    },
    querySelectorAll() { return []; }
  };
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document,
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {},
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) {
            return {
              url,
              league: "Dawn",
              queryId: "query-1"
            };
          }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.data = {
    itemNameToSelection: {
      "warmonger bow": { kind: "page", id: "Bows" }
    },
    itemNameToPage: {}
  };
  hooks.runtime.categoryAliasToSelection = {
    bows: { kind: "page", id: "Bows" }
  };
  const result = structuredClone({
    context: hooks.getCurrentLinkFavoriteContext(),
    categoryName: hooks.getLinkFavoriteDisplayNameFromSelections([], ["Bows"]),
    unnamed: hooks.getLinkFavoriteDisplayNameFromSelections([], [])
  });
  assert.deepStrictEqual(result, {"context": {"url": "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1", "league": "Dawn", "queryId": "query-1", "displayName": "Warmonger Bow"}, "categoryName": "Bows", "unnamed": "Unnamed search"});
});

test("automatic link history names item searches with category and rarity", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getLinkHistoryDisplayName, runtime };\n})();"
  );
  const sandbox = {
    window: { addEventListener() {} },
    document: {},
    location: { pathname: "/trade2" },
    console,
    chrome: {}
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.state = { pageTranslationEnabled: true, pageLanguage: "zh_CN" };
  hooks.runtime.tradeLocalization = {
    strings: { "Warmonger Bow": { en: "Warmonger Bow", zh_CN: "狂战者之弓", zh_TW: "狂戰者之弓" } },
    optionStrings: {
      Bow: { en: "Bow", zh_CN: "弓", zh_TW: "弓" },
      Rare: { en: "Rare", zh_CN: "稀有", zh_TW: "稀有" }
    }
  };
  const name = hooks.getLinkHistoryDisplayName({
    displayName: "Unnamed search",
    displaySnapshot: { type: "Warmonger Bow", category: "weapon.bow", rarity: "rare" },
    filterGroups: [{
      label: "Type Filters",
      values: ["Item Category: Bow", "Item Rarity: Rare"]
    }]
  });
  const fallback = hooks.getLinkHistoryDisplayName({ displayName: "Unnamed search" });
  const categoryOnly = hooks.getLinkHistoryDisplayName({
    displayName: "Unnamed search",
    filterGroups: [{
      label: "Type Filters",
      values: ["Item Category: Bow", "Item Rarity: Rare"]
    }]
  });
  hooks.runtime.state.pageLanguage = "zh_TW_en";
  const traditional = hooks.getLinkHistoryDisplayName({
    displayName: "未命名搜尋 (Unnamed search)",
    displaySnapshot: { type: "Warmonger Bow", category: "weapon.bow", rarity: "rare" },
    filterGroups: [{
      label: "類別篩選器 (Type Filters)",
      values: ["物品類別 (Item Category): 弓 (Bow)", "物品稀有度 (Item Rarity): 稀有 (Rare)"]
    }]
  });
  hooks.runtime.state.pageLanguage = "zh_TW";
  const beltFilters = [{
    label: "Type Filters",
    values: ["Item Category: Belt", "Item Rarity: Unique"]
  }];
  hooks.runtime.tradeLocalization.optionStrings = {
    ...hooks.runtime.tradeLocalization.optionStrings,
    Belt: { en: "Belt", zh_CN: "腰带", zh_TW: "腰帶" },
    Unique: { en: "Unique", zh_CN: "传奇", zh_TW: "傳奇" }
  };
  const first = hooks.getLinkHistoryDisplayName({
    displayName: "實用腰帶",
    filterGroups: beltFilters
  });
  const repeated = hooks.getLinkHistoryDisplayName({
    displayName: first,
    filterGroups: beltFilters
  });
  assert.deepStrictEqual(
    { name, fallback, categoryOnly, traditional, first, repeated },
    {
      name: "狂战者之弓 (弓 稀有)",
      fallback: "Search",
      categoryOnly: "弓 稀有",
      traditional: "狂戰者之弓 (弓 稀有)",
      first: "實用腰帶 (腰帶 傳奇)",
      repeated: "實用腰帶 (腰帶 傳奇)"
    }
  );
});

test("current link favorite remains available when Trade rerenders its filter DOM", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getCurrentLinkFavoriteContext };\n})();"
  );
  const location = {
    href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
    pathname: "/trade2/search/poe2/Dawn/query-1"
  };
  const sandbox = {
    window: { location, addEventListener() {} },
    document: {
      querySelector() { throw new Error("Trade is rendering"); },
      querySelectorAll() { throw new Error("Trade is rendering"); }
    },
    location,
    console,
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "query-1" }; }
        };
      }
    }
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const result = structuredClone(sandbox.window.__testHooks.getCurrentLinkFavoriteContext());
  assert.deepStrictEqual(result, {"url": "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1", "league": "Dawn", "queryId": "query-1", "displayName": "Search"});
});

test("link favorite state refreshes when a search URL changes within the same league", async () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  assert.doesNotMatch(source, /\bsetInterval\s*\(/);
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { refreshTradeNavigationState, runtime };\n})();"
  );
  const messages = [];
  const location = {
    href: "https://www.pathofexile.com/trade2/search/poe2/Runes%20of%20Aldur",
    pathname: "/trade2/search/poe2/Runes%20of%20Aldur"
  };
  const sandbox = {
    window: {
      location,
      addEventListener() {},
      clearTimeout() {},
      setTimeout() { return 1; }
    },
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {
      runtime: {
        sendMessage(message) {
          messages.push(message);
          return Promise.resolve();
        }
      }
    },
    Poe2MarketwrightFavorites: {
      createFavoriteTools() {
        return { getLeagueFromTradeUrl() { return "Runes of Aldur"; } };
      },
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) {
            if (!/\/search\/poe2\/Runes%20of%20Aldur\/[^/]+$/.test(url)) {
              throw new Error("query id required");
            }
            return { url, league: "Runes of Aldur", queryId: "aywJY5cJ" };
          }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.favoritesPanelSessionId = "panel-session";
  location.href = "https://www.pathofexile.com/trade2/search/poe2/Runes%20of%20Aldur/aywJY5cJ";
  location.pathname = "/trade2/search/poe2/Runes%20of%20Aldur/aywJY5cJ";
  hooks.refreshTradeNavigationState();
  await Promise.resolve();

  assert.equal(hooks.runtime.linkFavoriteLocationHref, location.href);
  assert.equal(messages.at(-1).state.canSaveCurrentLink, true);
});

test("dragging a link to another folder moves it into that folder", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { setLinkFavoriteDropTarget, runtime };\n})();"
  );

  const handlers = {};
  const target = {
    classList: { add() {}, remove() {} },
    addEventListener(type, listener) { handlers[type] = listener; },
    getBoundingClientRect() { return { top: 0, height: 20 }; }
  };
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "query-1" }; },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state.linkFavorites = {
    version: 1,
    leagues: {
      Dawn: {
        folders: [{ id: "folder-b", name: "Bows", createdAt: 1, collapsed: false }],
        folderOrder: ["folder-b"],
        links: [{
          id: "root-link",
          league: "Dawn",
          queryId: "query-1",
          url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
          displayName: "Warmonger Bow",
          folderId: null,
          createdAt: 2,
          lastUsedAt: null
        }],
        rootLinkIds: ["root-link"],
        folderLinkIds: { "folder-b": [] }
      }
    }
  };
  hooks.runtime.linkFavoriteDrag = { kind: "link", id: "root-link", folderId: null };
  hooks.setLinkFavoriteDropTarget(target, { kind: "link", id: "target-link", folderId: "folder-b" });
  handlers.drop({
    preventDefault() {},
    stopPropagation() {},
    clientY: 10
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  const result = structuredClone(hooks.runtime.state.linkFavorites.leagues.Dawn);
  assert.deepStrictEqual(result["rootLinkIds"], []);
  assert.deepStrictEqual(result["folderLinkIds"], {"folder-b": ["root-link"]});
  assert.deepStrictEqual(result["links"][0]["folderId"], "folder-b");
});

test("moving an item favorite into a folder preserves the requested insert position", async () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { moveFavorite, runtime };\n})();"
  );
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createFavoriteTools() {
        return {
          getLeagueFromTradeUrl() { return "Dawn"; },
          normalizeFavoriteFoldersState(state) { return state; }
        };
      }
    }
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state.favorites = [
    { signature: "root", league: "Dawn" },
    { signature: "target", league: "Dawn" }
  ];
  hooks.runtime.state.favoriteFolders = {
    version: 1,
    leagues: {
      Dawn: {
        folders: [{ id: "weapons", name: "Weapons", collapsed: true }],
        folderOrder: ["weapons"],
        rootFavoriteSignatures: ["root"],
        folderFavoriteSignatures: { weapons: ["target"] }
      }
    }
  };
  await hooks.moveFavorite("root", "weapons", "target", false);
  const result = structuredClone(hooks.runtime.state.favoriteFolders.leagues.Dawn);
  assert.deepStrictEqual(result, {
    folders: [{ id: "weapons", name: "Weapons", collapsed: false }],
    folderOrder: ["weapons"],
    rootFavoriteSignatures: [],
    folderFavoriteSignatures: { weapons: ["root", "target"] }
  });
});

test("deleting an item favorite folder can restore its original contents and order", async () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { deleteFavoriteFolder, undoDeletedFavorite, runtime };\n})();"
  );
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createFavoriteTools() {
        return {
          getLeagueFromTradeUrl() { return "Dawn"; },
          normalizeFavoriteFoldersState(state) { return state; }
        };
      }
    }
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state.favorites = [
    { signature: "root", league: "Dawn" },
    { signature: "bow", league: "Dawn" },
    { signature: "axe", league: "Dawn" }
  ];
  hooks.runtime.state.favoriteFolders = {
    version: 1,
    leagues: {
      Dawn: {
        folders: [{ id: "weapons", name: "Weapons", collapsed: false }],
        folderOrder: ["weapons"],
        rootFavoriteSignatures: ["root"],
        folderFavoriteSignatures: { weapons: ["bow", "axe"] }
      }
    }
  };
  await hooks.deleteFavoriteFolder("weapons");
  const deleted = structuredClone({
    favorites: hooks.runtime.state.favorites.map((favorite) => favorite.signature),
    folders: hooks.runtime.state.favoriteFolders.leagues.Dawn.folders
  });
  await hooks.undoDeletedFavorite();
  const restored = structuredClone(hooks.runtime.state);
  assert.deepStrictEqual(deleted, { favorites: ["root"], folders: [] });
  assert.deepStrictEqual(restored.favoriteFolders.leagues.Dawn.folderFavoriteSignatures, { weapons: ["bow", "axe"] });
  assert.deepStrictEqual(restored.favorites.map((favorite) => favorite.signature), ["root", "bow", "axe"]);
});

test("dragging a link to another folder uses the previewed insert position", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { setLinkFavoriteDropTarget, runtime };\n})();"
  );

  const handlers = {};
  const target = {
    classList: { add() {}, remove() {} },
    dataset: {},
    addEventListener(type, listener) { handlers[type] = listener; },
    getBoundingClientRect() { return { top: 0, height: 20 }; }
  };
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "query-1" }; },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state.linkFavorites = {
    version: 1,
    leagues: {
      Dawn: {
        folders: [{ id: "folder-b", name: "Bows", createdAt: 1, collapsed: true }],
        folderOrder: ["folder-b"],
        links: [
          {
            id: "root-link",
            league: "Dawn",
            queryId: "query-1",
            url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
            displayName: "Root bookmark",
            folderId: null,
            createdAt: 2,
            lastUsedAt: null
          },
          {
            id: "target-link",
            league: "Dawn",
            queryId: "query-2",
            url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-2",
            displayName: "Folder bookmark",
            folderId: "folder-b",
            createdAt: 3,
            lastUsedAt: null
          }
        ],
        rootLinkIds: ["root-link"],
        folderLinkIds: { "folder-b": ["target-link"] }
      }
    }
  };
  hooks.runtime.linkFavoriteDrag = { kind: "link", id: "root-link", folderId: null };
  hooks.setLinkFavoriteDropTarget(target, { kind: "link", id: "target-link", folderId: "folder-b" });
  handlers.drop({
    preventDefault() {},
    stopPropagation() {},
    clientY: 1
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  const league = hooks.runtime.state.linkFavorites.leagues.Dawn;
  const result = structuredClone({
    folderLinkIds: league.folderLinkIds,
    collapsed: league.folders[0].collapsed
  });
  assert.deepStrictEqual(result, {"folderLinkIds": {"folder-b": ["root-link", "target-link"]}, "collapsed": false});
});

test("dragging a folder to the top drop area moves it to the top", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { setLinkFavoriteFolderTopDropTarget, runtime };\n})();"
  );

  const handlers = {};
  const target = {
    classList: { add() {}, remove() {} },
    addEventListener(type, listener) { handlers[type] = listener; }
  };
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "query-1" }; },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state.linkFavorites = {
    version: 1,
    leagues: {
      Dawn: {
        folders: [
          { id: "folder-a", name: "Axes", createdAt: 1, collapsed: false },
          { id: "folder-b", name: "Bows", createdAt: 2, collapsed: false }
        ],
        folderOrder: ["folder-a", "folder-b"],
        links: [],
        rootLinkIds: [],
        folderLinkIds: { "folder-a": [], "folder-b": [] }
      }
    }
  };
  hooks.runtime.linkFavoriteDrag = { kind: "folder", id: "folder-b" };
  hooks.setLinkFavoriteFolderTopDropTarget(target);
  handlers.drop({ preventDefault() {}, stopPropagation() {} });
  await new Promise((resolve) => setTimeout(resolve, 0));
  const result = structuredClone(hooks.runtime.state.linkFavorites.leagues.Dawn.folderOrder);
  assert.deepStrictEqual(result, ["folder-b", "folder-a"]);
});

test("dragging a folder link to the root drop area moves it to the top level", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { setLinkFavoriteGroupDropTarget, runtime };\n})();"
  );

  const handlers = {};
  const target = {
    classList: { add() {}, remove() {} },
    addEventListener(type, listener) { handlers[type] = listener; }
  };
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "query-1" }; },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state.linkFavorites = {
    version: 1,
    leagues: {
      Dawn: {
        folders: [{ id: "folder-b", name: "Bows", createdAt: 1, collapsed: false }],
        folderOrder: ["folder-b"],
        links: [{
          id: "folder-link",
          league: "Dawn",
          queryId: "query-1",
          url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
          displayName: "Warmonger Bow",
          folderId: "folder-b",
          createdAt: 2,
          lastUsedAt: null
        }],
        rootLinkIds: [],
        folderLinkIds: { "folder-b": ["folder-link"] }
      }
    }
  };
  hooks.runtime.linkFavoriteDrag = { kind: "link", id: "folder-link", folderId: "folder-b" };
  hooks.setLinkFavoriteGroupDropTarget(target, null);
  handlers.drop({
    preventDefault() {},
    stopPropagation() {}
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  const result = structuredClone(hooks.runtime.state.linkFavorites.leagues.Dawn);
  assert.deepStrictEqual(result["rootLinkIds"], ["folder-link"]);
  assert.deepStrictEqual(result["folderLinkIds"], {"folder-b": []});
  assert.equal(result["links"][0]["folderId"], null);
});

test("link favorites render on a league search root without a query id", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { renderLinkFavoritesDrawer, runtime };\n})();"
  );

  class Node {
    constructor() {
      this.children = [];
      this.classList = { add() {}, remove() {}, toggle() {} };
      this.dataset = {};
      this.style = {};
    }
    appendChild(child) { this.children.push(child); return child; }
    append(...children) { children.forEach((child) => this.appendChild(child)); }
    replaceChildren(...children) { this.children = children; }
    addEventListener() {}
    setAttribute() {}
    focus() {}
    select() {}
  }
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn",
      pathname: "/trade2/search/poe2/Dawn"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: {
      createElement() { return new Node(); },
      querySelector() { return null; },
      querySelectorAll() { return []; }
    },
    location: window.location,
    console,
    Element: Node,
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createFavoriteTools() {
        return {
          getLeagueFromTradeUrl() { return "Dawn"; }
        };
      },
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl() { throw new Error("query id required"); },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state = {
    linkFavoritesEnabled: true,
    linkFavorites: {
      version: 1,
      leagues: {
        Dawn: {
          folders: [{ id: "folder-b", name: "Bows", createdAt: 1, collapsed: false }],
          folderOrder: ["folder-b"],
          links: [],
          rootLinkIds: [],
          folderLinkIds: { "folder-b": [] }
        }
      }
    }
  };
  hooks.runtime.ui = {
    linkFavoritesLeague: new Node(),
    linkFavoritesList: new Node(),
    linkFavoritesNewFolder: new Node(),
    linkFavoritesSaveRoot: new Node(),
    linkFavoritesFeedback: new Node(),
    linkFavoritesFeedbackText: new Node(),
    linkFavoritesFeedbackUndo: new Node()
  };
  hooks.renderLinkFavoritesDrawer();
  const result = structuredClone(hooks.runtime.ui.linkFavoritesList.children.map((child) => child.className));
  assert.deepStrictEqual(result, ["poe2-marketwright-link-favorite-folder-top-drop-area", "poe2-marketwright-link-favorite-group", "poe2-marketwright-link-favorite-root"]);
});

test("collapsing all link favorite folders updates every folder", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { setAllLinkFavoriteFoldersCollapsed, runtime };\n})();"
  );

  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "query-1" }; },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state.linkFavorites = {
    version: 1,
    leagues: {
      Dawn: {
        folders: [
          { id: "folder-a", name: "Axes", createdAt: 1, collapsed: false },
          { id: "folder-b", name: "Bows", createdAt: 2, collapsed: true }
        ],
        folderOrder: ["folder-a", "folder-b"],
        links: [],
        rootLinkIds: [],
        folderLinkIds: { "folder-a": [], "folder-b": [] }
      }
    }
  };
  await hooks.setAllLinkFavoriteFoldersCollapsed(true);
  const result = structuredClone(hooks.runtime.state.linkFavorites.leagues.Dawn.folders.map((folder) => folder.collapsed));
  assert.deepStrictEqual(result, [true, true]);
});

test("link history copies to root without duplicates and can clear the current league", async () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { saveLinkHistory, setLinkHistoryCollapsed, clearLinkHistory, runtime };\n})();"
  );
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createFavoriteTools() {
        return { getLeagueFromTradeUrl() { return "Dawn"; } };
      },
      createLinkFavoriteTools() {
        return {
          createLinkFavoriteRecord(input) {
            return { ...input, id: "saved-link", league: "Dawn", queryId: "query-1", folderId: null, createdAt: 99, lastUsedAt: null };
          },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state = {
    linkHistoryLimit: 50,
    linkFavorites: {
      version: 2,
      leagues: {
        Dawn: {
          folders: [],
          folderOrder: [],
          links: [],
          rootLinkIds: [],
          folderLinkIds: {},
          history: [{
            id: "history-1",
            league: "Dawn",
            queryId: "query-1",
            url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
            displayName: "Bow search",
            folderId: null,
            createdAt: 1,
            lastUsedAt: 2
          }]
        }
      }
    }
  };
  await hooks.saveLinkHistory("history-1");
  await hooks.saveLinkHistory("history-1");
  await hooks.setLinkHistoryCollapsed(true);
  const saved = structuredClone(hooks.runtime.state.linkFavorites.leagues.Dawn);
  await hooks.clearLinkHistory();
  const cleared = structuredClone(hooks.runtime.state.linkFavorites.leagues.Dawn);
  assert.deepStrictEqual(
    { rootLinkIds: saved.rootLinkIds, links: saved.links, history: saved.history, historyCollapsed: saved.historyCollapsed, clearedHistory: cleared.history },
    {
      rootLinkIds: ["saved-link"],
      links: [{
        id: "saved-link",
        league: "Dawn",
        queryId: "query-1",
        url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
        displayName: "Bow search",
        folderId: null,
        createdAt: 99,
        lastUsedAt: null
      }],
      history: [{
        id: "history-1",
        league: "Dawn",
        queryId: "query-1",
        url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
        displayName: "Bow search",
        folderId: null,
        createdAt: 1,
        lastUsedAt: 2
      }],
      historyCollapsed: true,
      clearedHistory: []
    }
  );
});

test("search history control opens and closes the history tab", async () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { toggleLinkHistory, runtime };\n})();"
  );
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
      pathname: "/trade2/search/poe2/Dawn/query-1"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createFavoriteTools() {
        return { getLeagueFromTradeUrl() { return "Dawn"; } };
      },
      createLinkFavoriteTools() {
        return { normalizeLinkFavoritesState(state) { return state; } };
      }
    }
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state = {
    linkFavoritesEnabled: true,
    linkHistoryEnabled: true,
    favoritesViewMode: "compact",
    favoritesPanelOpen: false,
    favoritesPanelTab: "items",
    linkFavoritesDrawerOpen: false,
    linkFavorites: {
      version: 2,
      leagues: {
        Dawn: {
          folders: [],
          folderOrder: [],
          links: [],
          rootLinkIds: [],
          folderLinkIds: {},
          historyCollapsed: true,
          history: []
        }
      }
    }
  };
  hooks.runtime.ui = { root: { style: {} } };
  await hooks.toggleLinkHistory();
  const opened = structuredClone({
    viewMode: hooks.runtime.state.favoritesViewMode,
    panelOpen: hooks.runtime.state.favoritesPanelOpen,
    tab: hooks.runtime.state.favoritesPanelTab,
    drawerOpen: hooks.runtime.state.linkFavoritesDrawerOpen
  });
  await hooks.toggleLinkHistory();
  assert.deepStrictEqual(
    { opened, closed: hooks.runtime.state.favoritesPanelOpen },
    { opened: { viewMode: "full", panelOpen: true, tab: "history", drawerOpen: false }, closed: false }
  );
});

test("link favorite undo control resides in header feedback", async () => {
  const source = fs.readFileSync("content.js", "utf8");
  assert.ok((source).includes("id=\"poe2-marketwright-link-favorites-feedback-undo\""));
  assert.ok(!(source).includes("id=\"poe2-marketwright-link-favorites-undo\""));
  assert.ok((source).includes("id=\"poe2-marketwright-favorites-feedback-undo\""));
  assert.ok(!(source).includes("id=\"poe2-marketwright-favorites-undo\""));
});

test("general and feature settings have separate side drawers without resizing Trade", () => {
  const source = fs.readFileSync("content.js", "utf8");
  const css = fs.readFileSync("content.css", "utf8");
  const drawer = (name) => {
    const id = `poe2-marketwright-${name}-settings`;
    const trigger = source.match(new RegExp(`<button id="([^"]+)"[^>]*aria-controls="${id}" aria-expanded="false"`));
    assert.ok(trigger, id);
    return source.match(new RegExp(`<aside id="${id}"[^>]*aria-labelledby="${trigger[1]}" hidden>([\\s\\S]+?)</aside>`))[1];
  };
  const settings = drawer("general");
  const features = drawer("feature");
  for (const field of ["language", "page-language", "page-translation-enabled", "sidebar-position", "idle-transparency-opacity"]) {
    assert.ok(settings.includes(`id="poe2-trade2-affix-filter-${field}"`));
  }
  for (const field of ["tier-enabled", "currency-enabled", "pob-enabled", "favorites-disclosure", "link-history-open"]) {
    assert.ok(features.includes(`-${field}"`));
    assert.ok(!settings.includes(`-${field}"`));
  }
  assert.doesNotMatch(css, /#poe2-trade2-affix-filter-root[^{}]*#trade\s*\{/);
});

test("settings share one slot with both compact drawers and leave the native panel independent", async () => {
  const source = fs.readFileSync("content.js", "utf8")
    .replace(`  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`, "")
    .replace(/\n\}\)\(\);\s*$/, "\n  window.h = { runtime, loadState, applyPanelCollapsed, setSidebarPane, toggleFavoritesView, setFavoritesViewMode };\n})();");
  const saved = { poe2Trade2AffixFilterState: { favoritesDrawerOpen: true, favorites: [{ signature: "other-tab" }] } };
  let writes = 0;
  const storage = { get: async () => saved, set: async (data) => { writes++; Object.assign(saved, data); } };
  const sandbox = { window: {}, document: {}, location: { pathname: "/trade2" }, chrome: { storage: { local: storage } }, console };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const { runtime, loadState, applyPanelCollapsed, setSidebarPane, toggleFavoritesView, setFavoritesViewMode } = sandbox.window.h;
  const classes = new Set();
  const button = () => ({ "aria-expanded": "false", setAttribute(name, value) { this[name] = value; }, focus() {} });
  const pane = () => ({ button: button(), drawer: { hidden: true } });
  const settingsPanes = { general: pane(), features: pane() };
  runtime.state = await loadState();
  runtime.ui = {
    root: { classList: { toggle(name, value) { if (value) classes.add(name); else classes.delete(name); } } },
    settingsPanes, favoritesDisclosure: button(), linkFavoritesDisclosure: button()
  };
  const check = (active) => {
    for (const [name, { button, drawer }] of Object.entries(settingsPanes)) {
      assert.equal(drawer.hidden, name !== active, name);
      assert.equal(button["aria-expanded"], String(name === active));
    }
    assert.equal(classes.has("poe2-marketwright-favorites-open"), active === "items");
    assert.equal(classes.has("poe2-marketwright-link-favorites-open"), active === "links");
  };
  applyPanelCollapsed();
  check("items");
  await setSidebarPane("general");
  check("general");
  assert.equal(saved.poe2Trade2AffixFilterState.favoritesDrawerOpen, false);
  assert.equal(saved.poe2Trade2AffixFilterState.favorites[0].signature, "other-tab");
  await setSidebarPane("features");
  check("features");
  await setSidebarPane(null);
  check(null);
  assert.equal(writes, 1);
  await setSidebarPane("features");
  await toggleFavoritesView("links");
  check("links");
  runtime.state.collapsed = true;
  applyPanelCollapsed();
  check(null);
  runtime.state.collapsed = false;
  applyPanelCollapsed();
  check("links");
  await setSidebarPane("features");
  check("features");
  await toggleFavoritesView("items");
  check("items");
  await setFavoritesViewMode("full");
  check(null);
  await setSidebarPane("general");
  check("general");
  assert.equal(runtime.state.favoritesPanelOpen, true);
  await setFavoritesViewMode("compact");
  check("items");
  await setSidebarPane(null);
  check(null);
});

test("favorites disclosure uses the full feature row and keeps its switch independent", async () => {

  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  const originalSource = fs.readFileSync("content.js", "utf8");
  let source = originalSource.replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { applySidebarDrawers, runtime };\n})();"
  );

  const classes = new Set();
  const disclosure = {
    attributes: {},
    disabled: null,
    setAttribute(name, value) { this.attributes[name] = value; }
  };
  const window = {
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: {},
    location: { pathname: "/trade2" },
    console,
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: {}
  };

  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state = {
    favoritesEnabled: true,
    favoritesDrawerOpen: true,
    collapsed: false
  };
  hooks.runtime.ui = {
    root: {
      classList: {
        toggle(name, value) {
          if (value) classes.add(name);
          else classes.delete(name);
        }
      }
    },
    favoritesDisclosure: disclosure
  };
  hooks.applySidebarDrawers();
  const enabled = {
    expanded: disclosure.attributes["aria-expanded"],
    disabled: disclosure.disabled,
    openClass: classes.has("poe2-marketwright-favorites-open")
  };

  hooks.runtime.state.favoritesEnabled = false;
  hooks.applySidebarDrawers();
  const result = structuredClone({
    hasDisclosure: originalSource.includes("poe2-marketwright-favorites-disclosure"),
    hasLegacyArrow: originalSource.includes("poe2-marketwright-favorites-toggle"),
    enabled,
    disabled: disclosure.disabled
  });
  assert.deepStrictEqual(result, {"hasDisclosure": true, "hasLegacyArrow": false, "enabled": {"expanded": "true", "disabled": false, "openClass": true}, "disabled": true});
});

test("folder header toggles only when the click is outside its controls", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { shouldToggleFavoriteFolderFromHeader };\n})();"
  );
  const sandbox = { window: { addEventListener() {} }, document: {}, location: { pathname: "/trade2" }, console };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const shouldToggle = sandbox.window.__testHooks.shouldToggleFavoriteFolderFromHeader;
  const result = [
    shouldToggle({ target: { closest() { return null; } } }),
    shouldToggle({ target: { closest() { return {}; } } }),
    shouldToggle({ target: null })
  ];
  assert.deepStrictEqual(result, [true, false, true]);
});

test("link history is a full-view tab rather than a folder under links", () => {
  const compact = fs.readFileSync("content.js", "utf8");
  const full = fs.readFileSync("favorites-panel.js", "utf8");
  assert.doesNotMatch(compact, /function renderLinkHistoryGroup\(/);
  assert.match(full, /function renderHistoryTab\(/);
  assert.match(full, /select-tab", \{ tab: "history" \}/);
  assert.doesNotMatch(full, /id: "history", name: t\("linkHistory"\)/);
});

test("favorite confirmations use non-layout dialogs in both favorite views", () => {
  const compact = fs.readFileSync("content.js", "utf8");
  const full = fs.readFileSync("favorites-panel.js", "utf8");
  const compactGroup = compact.slice(
    compact.indexOf("  function renderLinkFavoriteGroup("),
    compact.indexOf("  function renderLinkFavoriteImportForm(")
  );
  const fullGroup = full.slice(
    full.indexOf("  function renderFolder("),
    full.indexOf("  function setDragSource(")
  );
  const compactStyles = fs.readFileSync("content.css", "utf8");
  const fullStyles = fs.readFileSync("favorites-panel.css", "utf8");

  assert.match(compact, /function renderFavoriteConfirmationDialog\(/);
  assert.match(compact, /pendingFavoriteFolderDeleteId[\s\S]*pendingLinkFavoriteFolderDeleteId[\s\S]*pendingLinkHistoryClear/);
  assert.doesNotMatch(compactGroup, /options\.confirmation/);
  assert.match(full, /function renderFavoritesPanelConfirmationDialog\(/);
  assert.match(full, /confirmingFavoriteFolderId[\s\S]*confirmingFolderId[\s\S]*confirmingHistoryClear/);
  assert.doesNotMatch(fullGroup, /options\.confirmation/);
  assert.match(compactStyles, /\.poe2-marketwright-favorite-confirm-dialog\s*\{[^}]*position:\s*fixed;/);
  assert.match(fullStyles, /\.favorites-panel-confirm-dialog\s*\{[^}]*position:\s*fixed;/);
});

test("unique link history names keep unique prefix plus base", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getLinkHistoryDisplayName, getLinkFavoriteDisplayNameFromSelections, runtime };\n})();"
  );
  const sandbox = {
    window: { addEventListener() {} },
    document: {},
    location: { pathname: "/trade2" },
    console,
    chrome: {}
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.state = { pageTranslationEnabled: true, pageLanguage: "zh_CN" };
  hooks.runtime.data = {
    itemNameToSelection: {
      diamond: { kind: "page", id: "Diamond" },
      "megalomaniac diamond": { kind: "page", id: "Diamond" },
      "妄想症 宝钻": { kind: "page", id: "Diamond" },
      "妄想症 鑽石": { kind: "page", id: "Diamond" }
    },
    displayMetadata: {
      items: { Diamond: { en: "Diamond", zh_CN: "宝钻", zh_TW: "鑽石" } }
    },
    tradeLocalization: {
      search: {
        items: [{
          id: "Megalomaniac Diamond",
          en: "Megalomaniac Diamond",
          zh_CN: "妄想症 宝钻",
          zh_TW: "妄想症 鑽石"
        }]
      }
    }
  };
  hooks.runtime.tradeLocalization = {
    strings: { Diamond: { en: "Diamond", zh_CN: "宝钻", zh_TW: "鑽石" } },
    optionStrings: {
      Jewel: { en: "Jewel", zh_CN: "珠宝", zh_TW: "珠寶" },
      Unique: { en: "Unique", zh_CN: "传奇", zh_TW: "傳奇" }
    }
  };
  const named = hooks.getLinkHistoryDisplayName({
    displayName: "Unnamed search",
    displaySnapshot: { name: "Megalomaniac", type: "Diamond", category: "jewel", rarity: "unique" },
    filterGroups: [{
      label: "Type Filters",
      values: ["Item Category: Jewel", "Item Rarity: Unique"]
    }]
  });
  const fromSelection = hooks.getLinkFavoriteDisplayNameFromSelections(
    ["Diamond", "妄想症 鑽石 (Megalomaniac Diamond)"],
    []
  );
  assert.equal(named, "妄想症 宝钻 (珠宝 传奇)");
  assert.equal(fromSelection, "妄想症 鑽石");
});

test("current link favorite uses the same fallback name as search history", () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getCurrentLinkFavoriteContext, runtime };\n})();"
  );
  const location = {
    href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/query-1",
    pathname: "/trade2/search/poe2/Dawn/query-1"
  };
  const sandbox = {
    window: { location, addEventListener() {} },
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location,
    console,
    Poe2MarketwrightFavorites: {
      createLinkFavoriteTools() {
        return { validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "query-1" }; } };
      }
    }
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = sandbox.window.__testHooks;
  hooks.runtime.state = { pageTranslationEnabled: false, pageLanguage: "en" };
  hooks.runtime.tradeSearchSnapshots = new Map([[
    "Dawn\u0000query-1",
    { type: "Warmonger Bow", category: "weapon.bow", rarity: "rare" }
  ]]);

  assert.equal(hooks.getCurrentLinkFavoriteContext().displayName, "Warmonger Bow (Bow Rare)");
});

test("favorite renames replace only the name slot and preserve row content", () => {
  const source = fs.readFileSync("content.js", "utf8");
  const styles = fs.readFileSync("content.css", "utf8");
  const fullSource = fs.readFileSync("favorites-panel.js", "utf8");
  const fullStyles = fs.readFileSync("favorites-panel.css", "utf8");
  const favoriteRow = fullSource.slice(
    fullSource.indexOf("  function renderFavoriteRow("),
    fullSource.indexOf("  function renderFavoriteFolder(")
  );
  const linkRow = fullSource.slice(
    fullSource.indexOf("  function renderLinkRow("),
    fullSource.indexOf("  function renderHistoryRow(")
  );

  assert.match(source, /startFavoriteRename\(favorite, name\)/);
  assert.match(source, /startLinkFavoriteRename\(name, link\.displayName/);
  assert.match(favoriteRow, /const nameHost = createElement\("span", "favorites-panel-name"\);[\s\S]*appendEditableName\(\s*nameHost[\s\S]*const time = Number\(favorite\.createdAt\)/);
  assert.match(linkRow, /const nameHost = createElement\("span", "favorites-panel-name"\);[\s\S]*appendEditableName\(\s*nameHost[\s\S]*const time = Number\(link\.updatedAt \?\? link\.createdAt\)/);
  assert.doesNotMatch(favoriteRow, /appendEditableName\(launch,/);
  assert.doesNotMatch(linkRow, /appendEditableName\(launch,/);
  assert.match(styles, /\.poe2-marketwright-favorite-name,[\s\S]*min-height:\s*14px;/);
  assert.match(styles, /\.poe2-marketwright-link-favorite-launch > \.poe2-marketwright-link-favorite-rename-input[\s\S]*height:\s*14px;/);
  assert.match(styles, /\.poe2-marketwright-favorite-rename-input\s*\{[^}]*width:\s*min\(16ch, 100%\);[^}]*min-width:\s*0;/);
  assert.match(styles, /\.poe2-marketwright-link-favorite-rename-input\s*\{[^}]*width:\s*min\(16ch, 100%\);[^}]*min-width:\s*0;/);
  assert.match(fullStyles, /\.favorites-panel-rename-input\s*\{[^}]*width:\s*min\(16ch, 100%\);[^}]*min-width:\s*0;/);
  assert.match(fullStyles, /\.favorites-panel-name > \.favorites-panel-rename-input[\s\S]*height:\s*18px;/);
  assert.match(styles, /\.poe2-marketwright-editing-name > \.poe2-marketwright-(?:favorite|link-favorite)-rename-input\s*\{[^}]*position:\s*absolute;/);
  assert.match(fullStyles, /\.favorites-panel-editing-name > \.favorites-panel-rename-input\s*\{[^}]*position:\s*absolute;/);
});

test("replacing a link favorite preserves its position and identity while renewing its timestamp", async () => {
  const bootstrapCall = `  bootstrap().catch((error) => handleAsyncError(error, "bootstrap"));`;
  let source = fs.readFileSync("content.js", "utf8").replace(bootstrapCall, "");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { replaceLinkFavoriteWithCurrent, runtime };\n})();"
  );
  const window = {
    location: {
      href: "https://www.pathofexile.com/trade2/search/poe2/Dawn/current-query",
      pathname: "/trade2/search/poe2/Dawn/current-query"
    },
    addEventListener() {},
    clearTimeout() {},
    setTimeout() { return 1; }
  };
  const sandbox = {
    window,
    document: { querySelector() { return null; }, querySelectorAll() { return []; } },
    location: window.location,
    console,
    Date: { now() { return 456; } },
    Element: class {},
    HTMLInputElement: class {},
    HTMLTextAreaElement: class {},
    MutationObserver: class {},
    chrome: { storage: { local: { get: async () => ({}), set: async () => {} } } },
    Poe2MarketwrightFavorites: {
      createFavoriteTools() {
        return { getLeagueFromTradeUrl() { return "Dawn"; } };
      },
      createLinkFavoriteTools() {
        return {
          validateTradeSearchUrl(url) { return { url, league: "Dawn", queryId: "current-query" }; },
          createLinkFavoriteRecord(input) {
            return { ...input, league: "Dawn", queryId: "current-query", lastUsedAt: null };
          },
          normalizeLinkFavoritesState(state) { return state; }
        };
      }
    }
  };
  vm.runInNewContext(source, sandbox, { filename: "content.js" });
  const hooks = window.__testHooks;
  hooks.runtime.state = {
    linkFavorites: {
      version: 2,
      leagues: {
        Dawn: {
          folders: [{ id: "bows", name: "Bows", collapsed: false }],
          folderOrder: ["bows"],
          links: [{
            id: "pinned-link",
            league: "Dawn",
            queryId: "old-query",
            url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/old-query",
            displayName: "Pinned Bow",
            folderId: "bows",
            createdAt: 123,
            updatedAt: 234,
            lastUsedAt: null
          }],
          rootLinkIds: [],
          folderLinkIds: { bows: ["pinned-link"] }
        }
      }
    }
  };
  await hooks.replaceLinkFavoriteWithCurrent("pinned-link");
  const league = structuredClone(hooks.runtime.state.linkFavorites.leagues.Dawn);
  assert.deepStrictEqual(league, {
    folders: [{ id: "bows", name: "Bows", collapsed: false }],
    folderOrder: ["bows"],
    links: [{
      id: "pinned-link",
      league: "Dawn",
      queryId: "current-query",
      url: "https://www.pathofexile.com/trade2/search/poe2/Dawn/current-query",
      displayName: "Pinned Bow",
      folderId: "bows",
      createdAt: 123,
      updatedAt: 456,
      lastUsedAt: null
    }],
    rootLinkIds: [],
    folderLinkIds: { bows: ["pinned-link"] }
  });
});
