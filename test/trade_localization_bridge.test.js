"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");

test("native item bridge renders bilingual labels without changing English item identities", () => {
  let source = fs.readFileSync("trade-localization-bridge.js", "utf8");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { localizeTradeItemsPayload, localizeTradeStatsPayload, writeNativeTradeCache, clearNativeTradeCaches };\n})();"
  );
  const sandbox = {
    window: {
      addEventListener() {},
      fetch() {},
      setTimeout() {}
    },
    localStorage: { removeItem() {}, setItem() {}, getItem() { return null; } },
    location: { href: "https://www.pathofexile.com/trade2" },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "trade-localization-bridge.js" });
  const payload = {
    result: [
      {
        id: "accessory",
        entries: [
          { type: "Gold Ring" },
          { type: "Gold Ring", text: "Andvarius Gold Ring", flags: { unique: true } },
          { type: "Diamond", text: "From Nothing Diamond", flags: { unique: true } },
          { type: "Uncut Skill Gem (Level 10)" },
          { type: "Unknown Ring", text: "Unknown Ring", flags: { unique: true } },
          { type: "Unknown Ring" }
        ]
      }
    ]
  };
  const localized = sandbox.window.__testHooks.localizeTradeItemsPayload(payload, {
    enabled: true,
    locale: "zh_TW",
    bilingual: true,
    items: {
      "Gold Ring": { zh_CN: "金环", zh_TW: "金環" },
      "From Nothing Diamond": { zh_CN: "无根之源 宝钻", zh_TW: "從無到有 鑽石" }
    },
    strings: { "Uncut Skill Gem (Level 10)": { zh_CN: "未切割的技能宝石（等级 10）", zh_TW: "未切割的技能寶石（等級 10）" } }
  });
  const disabled = sandbox.window.__testHooks.localizeTradeItemsPayload(payload, {
    enabled: false,
    locale: "zh_TW",
    bilingual: true,
    items: {
      "Gold Ring": { zh_CN: "金环", zh_TW: "金環" },
      "From Nothing Diamond": { zh_CN: "无根之源 宝钻", zh_TW: "從無到有 鑽石" }
    }
  });

  assert.deepStrictEqual(structuredClone(localized), {
    result: [
      {
        id: "accessory",
        entries: [
          { type: "Gold Ring", text: "金環 (Gold Ring)" },
          { type: "Gold Ring", text: "Andvarius Gold Ring", flags: { unique: true } },
          { type: "Diamond", text: "從無到有 鑽石 (From Nothing Diamond)", flags: { unique: true } },
          { type: "Uncut Skill Gem (Level 10)", text: "未切割的技能寶石（等級 10） (Uncut Skill Gem (Level 10))" },
          { type: "Unknown Ring", text: "Unknown Ring", flags: { unique: true } },
          { type: "Unknown Ring" }
        ]
      }
    ]
  });
  assert.deepStrictEqual(structuredClone(disabled), payload);
});

test("native item cache stores bilingual labels without changing the English query type", () => {
  let source = fs.readFileSync("trade-localization-bridge.js", "utf8");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { writeNativeTradeCache, clearNativeTradeCaches };\n})();"
  );
  const stored = new Map([["lscache-trade2items-cacheexpiration", "old-expiry"]]);
  const sandbox = {
    window: {
      addEventListener() {},
      fetch() {},
      setTimeout() {}
    },
    localStorage: {
      getItem(key) { return stored.get(key) || null; },
      setItem(key, value) { stored.set(key, value); },
      removeItem(key) { stored.delete(key); }
    },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "trade-localization-bridge.js" });
  sandbox.window.__testHooks.writeNativeTradeCache(
    "items",
    {
      result: [
        {
          entries: [
            { type: "Gold Ring" },
            { type: "Gold Ring", text: "Andvarius", flags: { unique: true } }
          ]
        }
      ]
    },
    {
      enabled: true,
      locale: "zh_CN",
      bilingual: true,
      cacheVersion: "1.3.1:2:zh_CN",
      items: {
        "Gold Ring": { zh_CN: "金光戒指" },
        Andvarius: { zh_CN: "安德瓦里乌斯" }
      }
    }
  );

  assert.deepStrictEqual(structuredClone(JSON.parse(stored.get("lscache-trade2items"))), [
    {
      entries: [
        { type: "Gold Ring", text: "金光戒指 (Gold Ring)" },
        { type: "Gold Ring", text: "安德瓦里乌斯 (Andvarius)", flags: { unique: true } }
      ]
    }
  ]);
  assert.strictEqual(stored.get("poe2-marketwright:trade-native-search-localization"), "1.3.1:2:zh_CN");
  assert.strictEqual(stored.has("lscache-trade2items-cacheexpiration"), false);
});

test("native stat cache uses stable stat IDs and static labels use the same cache pipeline", () => {
  let source = fs.readFileSync("trade-localization-bridge.js", "utf8");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { localizeTradeStatsPayload, localizeTradeTextPayload };\n})();"
  );
  const sandbox = {
    window: { addEventListener() {}, fetch() {}, setTimeout() {} },
    localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "trade-localization-bridge.js" });
  const config = {
    enabled: true,
    locale: "zh_CN",
    bilingual: true,
    stats: { "explicit.stat_life": { zh_CN: "+# 最大生命" } },
    strings: { "Item Category": { zh_CN: "物品类型" } }
  };
  const stats = sandbox.window.__testHooks.localizeTradeStatsPayload(
    {
      result: [
        {
          entries: [
            { id: "explicit.stat_life", text: "+# to maximum Life" },
            { id: "explicit.stat_unknown", text: "Unknown Stat" }
          ]
        }
      ]
    },
    config
  );
  const staticData = sandbox.window.__testHooks.localizeTradeTextPayload(
    { result: { category: { label: "Item Category" } } },
    config
  );

  const localizedEntries = structuredClone(stats.result[0].entries);
  assert.deepStrictEqual(localizedEntries, [
    { id: "explicit.stat_life", text: "+# 最大生命 (+# to maximum Life)" },
    { id: "explicit.stat_unknown", text: "Unknown Stat" }
  ]);
  assert.deepStrictEqual(
    structuredClone(sandbox.window.__testHooks.localizeTradeStatsPayload(stats, config).result[0].entries),
    localizedEntries
  );
  assert.deepStrictEqual(structuredClone(staticData), { result: { category: { label: "物品类型 (Item Category)" } } });
});

test("native filter cache renders bilingual category, rarity, and sale options", () => {
  let source = fs.readFileSync("trade-localization-bridge.js", "utf8");
  source = source.replace(
    /\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { localizeTradeTextPayload };\n})();"
  );
  const sandbox = {
    window: { addEventListener() {}, fetch() {}, setTimeout() {} },
    localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "trade-localization-bridge.js" });
  const localized = sandbox.window.__testHooks.localizeTradeTextPayload(
    {
      result: [
        {
          id: "type_filters",
          title: "Type Filters",
          filters: [
            {
              id: "category",
              text: "Item Category",
              option: { options: [{ id: null, text: "Any" }, { id: "weapon.bow", text: "Bow" }] }
            },
            {
              id: "rarity",
              text: "Item Rarity",
              option: { options: [{ id: "normal", text: "Normal" }, { id: "rare", text: "Rare" }] }
            }
          ]
        },
        {
          id: "trade_filters",
          title: "Trade Filters",
          filters: [
            {
              id: "sale_type",
              text: "Sale Type",
              option: {
                options: [
                  { id: null, text: "Buyout or Fixed Price" },
                  { id: "priced_with_info", text: "Price with Note" }
                ]
              }
            }
          ]
        }
      ]
    },
    {
      enabled: true,
      locale: "zh_TW",
      bilingual: true,
      strings: {
        "Type Filters": { zh_TW: "類別過濾" },
        "Trade Filters": { zh_TW: "交易過濾" },
        "Item Category": { zh_TW: "道具分類" },
        Any: { zh_TW: "任何" },
        Bow: { zh_TW: "弓" },
        "Item Rarity": { zh_TW: "物品稀有度" },
        Normal: { zh_TW: "一般" },
        Rare: { zh_TW: "稀有" },
        "Sale Type": { zh_TW: "販售型式" },
        "Buyout or Fixed Price": { zh_TW: "直購價或定價" },
        "Price with Note": { zh_TW: "標價" }
      }
    }
  );

  assert.deepStrictEqual(structuredClone(localized), {
    result: [
      {
        id: "type_filters",
        title: "類別過濾 (Type Filters)",
        filters: [
          {
            id: "category",
            text: "道具分類 (Item Category)",
            option: { options: [{ id: null, text: "任何 (Any)" }, { id: "weapon.bow", text: "弓 (Bow)" }] }
          },
          {
            id: "rarity",
            text: "物品稀有度 (Item Rarity)",
            option: { options: [{ id: "normal", text: "一般 (Normal)" }, { id: "rare", text: "稀有 (Rare)" }] }
          }
        ]
      },
      {
        id: "trade_filters",
        title: "交易過濾 (Trade Filters)",
        filters: [
          {
            id: "sale_type",
            text: "販售型式 (Sale Type)",
            option: {
              options: [
                { id: null, text: "直購價或定價 (Buyout or Fixed Price)" },
                { id: "priced_with_info", text: "標價 (Price with Note)" }
              ]
            }
          }
        ]
      }
    ]
  });
});

test("bridge clears unmarked native Trade caches left by another extension", () => {
  const stored = new Map([
    ["lscache-trade2items", "other-extension-localized-items"],
    ["lscache-trade2items-cacheexpiration", "never"]
  ]);
  const sandbox = {
    window: {
      addEventListener() {},
      fetch() {},
      setTimeout() {}
    },
    localStorage: {
      getItem(key) { return stored.get(key) || null; },
      setItem(key, value) { stored.set(key, value); },
      removeItem(key) { stored.delete(key); }
    },
    console
  };
  vm.runInNewContext(fs.readFileSync("trade-localization-bridge.js", "utf8"), sandbox, {
    filename: "trade-localization-bridge.js"
  });
  assert.strictEqual(stored.size, 0);
});

test("manifest starts the native item bridge before the Trade application", () => {
  const manifest = JSON.parse(fs.readFileSync("manifest.json", "utf8"));
  const bridge = manifest.content_scripts.find((entry) => entry.js?.includes("trade-localization-bridge.js"));
  const pageBridge = manifest.content_scripts.find((entry) => entry.js?.includes("page-bridge.js"));
  const bootstrap = manifest.content_scripts.find((entry) => entry.js?.includes("trade-localization-bootstrap.js"));

  assert.deepStrictEqual(bridge?.js, ["trade-localization-bridge.js"]);
  assert.strictEqual(bridge?.run_at, "document_start");
  assert.deepStrictEqual(pageBridge?.js, ["page-bridge.js"]);
  assert.strictEqual(pageBridge?.run_at, "document_start");
  assert.strictEqual(pageBridge?.world, "MAIN");
  assert.strictEqual(bootstrap?.run_at, "document_start");
});

test("generated bundles include official Expedition Tablet stat translations", () => {
  const data = JSON.parse(fs.readFileSync("data/affix-filter-data.json", "utf8"));
  const native = JSON.parse(fs.readFileSync("data/trade-item-localization.json", "utf8"));
  const statIds = [
    "explicit.stat_1083387327",
    "explicit.stat_1109460697",
    "explicit.stat_1183698646",
    "explicit.stat_1640965354",
    "explicit.stat_181823691",
    "explicit.stat_2852112245",
    "explicit.stat_2905096233",
    "explicit.stat_3039133122",
    "explicit.stat_3520418269",
    "explicit.stat_3653794255",
    "explicit.stat_3871299443",
    "explicit.stat_3963944561",
    "explicit.stat_779964546"
  ];

  assert.strictEqual(native.version, 19);
  for (const statId of statIds) {
    const record = data.displayMetadata.stats[statId];
    assert.deepStrictEqual(record.sources, {
      zh_CN: data.simplifiedTradeFallbacks?.stats ? "previous_same_id_and_text" : "exact_id",
      zh_TW: "exact_id"
    });
    assert.notStrictEqual(record.zh_CN, record.en);
    assert.notStrictEqual(record.zh_TW, record.en);
    assert.deepStrictEqual(native.stats[statId], { zh_CN: record.zh_CN, zh_TW: record.zh_TW });
  }
});

test("native search keeps verified unique names and parameterized stats in sync with the result catalogue", () => {
  const data = JSON.parse(fs.readFileSync("data/affix-filter-data.json", "utf8"));
  const native = JSON.parse(fs.readFileSync("data/trade-item-localization.json", "utf8"));
  assert.equal(native.items["Bonemeld Gold Amulet"].zh_CN, "熔骨 帝金项链");
  assert.equal(native.items["Greentusk Sanctuary Sword"].zh_CN, "翠绿獠牙 庇护之剑");
  assert.equal(data.tradeLocalization.flavourText.zh_CN["Coming soon"], "敬请期待");
  assert.equal(native.stats["explicit.stat_448592698|248"].zh_CN, `所有${native.items["Blade Plunge"].zh_CN}技能等级 +#`);
  const affinities = data.tradeLocalization.search.stats.filter(({ en }) => en.endsWith(" Affinity"));
  assert.equal(affinities.length, 97);
  for (const locale of ["zh_CN", "zh_TW"]) {
    const labels = new Set();
    for (const { id, en, [locale]: label } of affinities) {
      assert.equal(native.stats[id][locale], label);
      assert.equal(native.strings[en][locale], label);
      assert.doesNotMatch(label, /[a-z]/i);
      labels.add(label);
    }
    assert.equal(labels.size, affinities.length);
  }
  for (const [id, record] of Object.entries(data.displayMetadata.stats)) {
    if (record.en.startsWith("Allocates ")) assert.doesNotMatch(record.zh_CN, /DNT-UNUSED/, id);
    if (record.en === record.zh_CN && record.en === record.zh_TW) continue;
    assert.deepEqual(native.stats[id], { zh_CN: record.zh_CN, zh_TW: record.zh_TW }, id);
  }
});

test("document-start bootstrap publishes static client text before native cache configuration", async () => {
  let source = fs.readFileSync("trade-localization-bootstrap.js", "utf8");
  source = source.replace(
    /\n  bootstrap\(\)\.catch\(\(error\) => \{[\s\S]*?\n  \}\);\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { bootstrap };\n})();"
  );
  const messages = [];
  const sandbox = {
    window: { postMessage(message) { messages.push(message); } },
    chrome: {
      i18n: { getUILanguage() { return "zh-TW"; } },
      runtime: {
        getManifest() { return { version: "1.18.4" }; },
        getURL(path) { return `chrome-extension://test/${path}`; }
      },
      storage: {
        local: {
          get(key, callback) {
            callback({ [key]: { pageLanguage: "zh_TW", pageTranslationEnabled: false } });
          }
        }
      }
    },
    fetch: async (url) => ({
      ok: true,
      async json() {
        return String(url).endsWith("trade-client-localization.json")
          ? { strings: { "Stat Groups": { en: "Stat Groups", zh_TW: "屬性群組" } }, statGroups: {} }
          : { version: 1, items: {}, stats: {}, strings: {} };
      }
    }),
    localStorage: { getItem() { return null; } },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "trade-localization-bootstrap.js" });

  await sandbox.window.__testHooks.bootstrap();

  assert.deepStrictEqual(structuredClone(messages.map((message) => message.type)), [
    "POE2_MARKETWRIGHT_TRADE_CLIENT_LOCALIZATION",
    "POE2_MARKETWRIGHT_TRADE_ITEM_LOCALIZATION"
  ]);
  assert.deepStrictEqual(structuredClone(messages[0].payload), {
    enabled: false,
    language: "zh_TW",
    locale: "zh_TW",
    strings: { "Stat Groups": { en: "Stat Groups", zh_TW: "屬性群組" } },
    statGroups: {},
    statusOptions: {}
  });
});

test("bootstrap rebuilds caches written before filter titles were localized", () => {
  const source = fs.readFileSync("trade-localization-bootstrap.js", "utf8").replace(
    /\n  bootstrap\(\)\.catch\(\(error\) => \{[\s\S]*?\n  \}\);\n\}\)\(\);\s*$/,
    "\n  window.__testHooks = { getCacheVersion, hasCurrentNativeTradeCaches };\n})();"
  );
  const marker = "poe2-marketwright:trade-native-search-localization";
  const stored = new Map([
    [marker, "1.21.2:7:zh_TW:bilingual"],
    ...["items", "stats", "data", "filters"].map((name) => [`lscache-trade2${name}`, "{}"])
  ]);
  const sandbox = {
    window: {},
    chrome: { runtime: { getManifest() { return { version: "1.21.2" }; } } },
    localStorage: { getItem(key) { return stored.get(key) || null; } },
    console
  };
  vm.runInNewContext(source, sandbox, { filename: "trade-localization-bootstrap.js" });
  const hooks = sandbox.window.__testHooks;
  const version = hooks.getCacheVersion({ version: 7 }, "zh_TW", true);
  assert.equal(hooks.hasCurrentNativeTradeCaches(version), false);
  stored.set(marker, version);
  assert.equal(hooks.hasCurrentNativeTradeCaches(version), true);
});

test("client stat-group localization uses 如果 for the If relationship", () => {
  const localization = JSON.parse(fs.readFileSync("data/trade-client-localization.json", "utf8"));

  assert.deepStrictEqual(localization.statGroups.if.title, {
    en: "If",
    zh_CN: "如果",
    zh_TW: "如果"
  });
});
