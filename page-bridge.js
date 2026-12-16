(function () {
  if (window.__poe2MarketwrightPageBridgeLoaded) {
    return;
  }
  window.__poe2MarketwrightPageBridgeLoaded = true;

  const SOURCE = "poe2-marketwright";
  const UPDATE_TYPE = "POE2_MARKETWRIGHT_UPDATE";
  const CLIENT_LOCALIZATION_TYPE = "POE2_MARKETWRIGHT_TRADE_CLIENT_LOCALIZATION";
  const TIER_UPDATE_TYPE = "POE2_MARKETWRIGHT_TIER_UPDATE";
  const READY_TYPE = "POE2_MARKETWRIGHT_READY";
  const STATE_TYPE = "POE2_MARKETWRIGHT_STATE";
  const SEARCH_SNAPSHOT_TYPE = "POE2_MARKETWRIGHT_SEARCH_SNAPSHOT";
  const QUICK_ADD_COMMIT_TYPE = "POE2_MARKETWRIGHT_QUICK_ADD_COMMIT";
  const QUICK_ADD_RESET_TYPE = "POE2_MARKETWRIGHT_QUICK_ADD_RESET";
  const QUICK_ADD_STAGE_TYPE = "POE2_MARKETWRIGHT_QUICK_ADD_STAGE";
  const QUICK_ADD_STATE_TYPE = "POE2_MARKETWRIGHT_QUICK_ADD_STATE";
  const QUICK_ADD_COMMITTED_TYPE = "POE2_MARKETWRIGHT_QUICK_ADD_COMMITTED";
  const SEARCH_SNAPSHOT_STORAGE_KEY = "poe2-marketwright:search-snapshot";
  const POB_MESSAGE_SOURCE = "poe2-marketwright-pob-copy";
  const FAVORITES_MESSAGE_SOURCE = "poe2-marketwright-favorites";
  const AFFIX_VIEWER_MESSAGE_SOURCE = "poe2-marketwright-affix-viewer";
  const AFFIX_VIEWER_REQUEST_TYPE = "POE2_MARKETWRIGHT_AFFIX_VIEWER_REQUEST";
  const CURRENCY_MESSAGE_SOURCE = "poe2-marketwright-currency-conversion";
  const NUMBER_RE = /([-+]?\d+(?:\.\d+)?)/g;
  const PSEUDO_STAT_GROUP_ID = "pseudo";
  const ALWAYS_VISIBLE_PSEUDO_STAT_ID_RE = /^pseudo\.pseudo_number_of_(?:[\w]+_mods|uses_remaining)$/i;
  const ALWAYS_VISIBLE_PSEUDO_STAT_TEXT_RE =
    /^#?\s*(?:(?:(?:crafted|desecrated|empty|enchant|fractured|implicit|prefix|suffix|unrevealed)\s+)*modifiers?|uses remaining(?:\s*\([^)]*\))?)\s*$/i;
  const ALWAYS_VISIBLE_PSEUDO_STAT_ZH_TEXT_RE =
    /^#?\s*(?:空\s*)?(?:前缀|前綴|后缀|後綴|词缀|詞綴)(?:\s*(?:数量|數量|修饰|修飾|词缀|詞綴))?$/i;
  const PSEUDO_STAT_RELEVANCE_IGNORED_TOKENS = new Set([
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "by",
    "combined",
    "crafted",
    "during",
    "enchant",
    "explicit",
    "extra",
    "for",
    "fractured",
    "from",
    "gain",
    "gained",
    "global",
    "grants",
    "has",
    "have",
    "if",
    "implicit",
    "in",
    "increased",
    "is",
    "less",
    "local",
    "more",
    "of",
    "on",
    "or",
    "per",
    "pseudo",
    "reduced",
    "rune",
    "skill",
    "stat",
    "sum",
    "the",
    "to",
    "total",
    "when",
    "while",
    "with",
    "you",
    "your"
  ]);
  const ATTRIBUTE_RELEVANCE_TOKENS = new Set(["attribute", "strength", "dexterity", "intelligence"]);
  const BASIC_ATTRIBUTE_RELEVANCE_TOKENS = new Set(["strength", "dexterity", "intelligence"]);
  const RESISTANCE_RELEVANCE_TOKENS = new Set([
    "chaos",
    "cold",
    "elemental",
    "fire",
    "lightning",
    "resistance"
  ]);
  const ELEMENTAL_RELEVANCE_TOKENS = new Set(["cold", "fire", "lightning"]);
  const FILTERABLE_STAT_GROUPS = new Set([
    "pseudo",
    "explicit",
    "implicit",
    "fractured",
    "crafted",
    "enchant",
    "rune",
    "desecrated",
    "sanctum",
    "skill"
  ]);
  const ITEM_SEARCH_ROOT_SELECTOR =
    "#trade .top .search-panel > .search-bar:not(.search-advanced) .search-left .multiselect.search-select";
  const FILTERABLE_STAT_ID_RE = /^(?:pseudo|explicit|implicit|fractured|crafted|enchant|rune|desecrated|sanctum|skill)\./i;
  const TIER_FILTER_SELECTOR = "#trade .search-advanced-pane .filter";
  const TIER_CONTROL_CLASS = "poe2-marketwright-tier-control";
  const TIER_CONTROL_OPEN_CLASS = "poe2-marketwright-tier-control-open";
  const TIER_TRIGGER_CLASS = "poe2-marketwright-tier-trigger";
  const TIER_SELECT_CLASS = "poe2-marketwright-tier-select";
  const CORRUPTED_GEM_LEVEL_CONTROL_CLASS = "poe2-marketwright-corrupted-gem-level-control";
  const CORRUPTED_GEM_LEVEL_INPUT_CLASS = "poe2-marketwright-corrupted-gem-level-input";
  const CORRUPTED_GEM_LEVEL_SESSION_KEY = "poe2-marketwright:corrupted-gem-final-level";
  const GEM_LEVEL_REQUIREMENTS = Object.freeze([1, 3, 6, 10, 14, 18, 22, 26, 31, 36, 41, 46, 52, 58, 64, 66, 72, 78, 84, 90]);
  const QUICK_ADD_STAGED_ATTRIBUTE = "data-poe2-marketwright-quick-add-staged";
  const QUICK_ADD_STAGE_ATTRIBUTE = "data-poe2-marketwright-quick-add-stage";
  const QUICK_ADD_ROOT_SELECTOR =
    "#trade .filter-group > .filter-group-body > .filter.filter-padded .multiselect.filter-select-mutate";
  const QUICK_ADD_COMMIT_BUTTON_SELECTOR = ".poe2-marketwright-quick-add-batch-control button";

  const runtime = {
    app: null,
    appObserver: null,
    selectionWatchApp: null,
    stopSelectionWatch: null,
    originalKnownStats: null,
    lastPayload: {
      enabled: false,
      pobCopyEnabled: false,
      // Capture result details during initial content-script startup. Content state can disable this afterward.
      favoritesEnabled: true,
      affixViewerEnabled: true,
      currencyConversionEnabled: false,
      pageLanguage: "en",
      pageTranslationEnabled: false,
      filterOptionTexts: {},
      leagueOptionTexts: {},
      staticEntryTexts: {},
      allowedKeys: [],
      allowedStatIds: [],
      allKeys: [],
      allStatIds: []
    },
    lastFilterStats: null,
    whitespaceSearchFocusBound: false,
    whitespaceSearchWatchers: new WeakSet(),
    whitespaceSearchUnderlines: new WeakMap(),
    tradeSearchAliases: { items: new Map(), stats: new Map(), categories: new Map() },
    tierMappings: {},
    tierPageLabels: {},
    tierPageId: null,
    tierPageIds: null,
    tierEnabled: true,
    tierMode: "minimum",
    tierLabel: "Tier",
    tierOpenControl: null,
    tierOutsidePointerBound: false,
    tierObserver: null,
    tierRefreshTimer: null,
    corruptedGemLevelLabel: "Corrupted +1 Final Gem Level",
    corruptedGemLevelInvalid: "Enter a whole number from 2 to 21",
    corruptedGemLevelClearStatePatched: false,
    tradeOptionOriginalTexts: new WeakMap(),
    tradeClientLocalization: { enabled: false, language: "en", locale: "en", strings: {}, statGroups: {}, statusOptions: {} },
    tradeClientTranslateOriginals: new WeakMap(),
    tradePlaceholderOriginals: new WeakMap(),
    tradeStatGroupOriginals: new WeakMap(),
    quickAddStaged: new Set(),
    quickAddGroupIndex: null,
    quickAddCommitClickBound: false,
    lastAffixViewerFetch: null,
    replayCurrencyFetch: null
  };

  window.addEventListener("message", (event) => {
    if (event.source !== window || event.data?.source !== SOURCE) {
      return;
    }

    if (event.data.type === CLIENT_LOCALIZATION_TYPE) {
      const payload = event.data.payload || {};
      runtime.tradeClientLocalization = {
        enabled: payload.enabled !== false,
        language: typeof payload.language === "string" ? payload.language : "en",
        locale: ["zh_CN", "zh_TW"].includes(payload.locale) ? payload.locale : "en",
        strings: payload.strings && typeof payload.strings === "object" ? payload.strings : {},
        statGroups: payload.statGroups && typeof payload.statGroups === "object" ? payload.statGroups : {},
        statusOptions: payload.statusOptions && typeof payload.statusOptions === "object" ? payload.statusOptions : {}
      };
      localizeTradeOptions();
      return;
    }

    if (event.data.type === TIER_UPDATE_TYPE) {
      const payload = event.data.payload || {};
      if (payload.tierMappings && typeof payload.tierMappings === "object") {
        runtime.tierMappings = payload.tierMappings;
      }
      runtime.tierPageLabels = payload.tierPageLabels || runtime.tierPageLabels;
      if (Array.isArray(payload.tierPageIds)) {
        runtime.tierPageIds = payload.tierPageIds.map(String);
      } else if (typeof payload.tierPageId === "string") {
        runtime.tierPageIds = [payload.tierPageId];
      } else {
        runtime.tierPageIds = null;
      }
      runtime.tierPageId =
        typeof payload.tierPageId === "string"
          ? payload.tierPageId
          : runtime.tierPageIds?.length === 1
            ? runtime.tierPageIds[0]
            : null;
      runtime.tierEnabled = payload.tierEnabled !== false;
      runtime.tierMode = payload.tierMode === "exact" ? "exact" : "minimum";
      if (typeof payload.tierLabel === "string" && payload.tierLabel) {
        runtime.tierLabel = payload.tierLabel;
      }
      if (typeof payload.corruptedGemLevelLabel === "string" && payload.corruptedGemLevelLabel) {
        runtime.corruptedGemLevelLabel = payload.corruptedGemLevelLabel;
      }
      if (typeof payload.corruptedGemLevelInvalid === "string" && payload.corruptedGemLevelInvalid) {
        runtime.corruptedGemLevelInvalid = payload.corruptedGemLevelInvalid;
      }
      installTierControls();
      scheduleTierControlRefresh();
      return;
    }

    if (event.data.type === QUICK_ADD_COMMIT_TYPE) {
      commitQuickAddStagedStats();
      return;
    }

    if (event.data.type === QUICK_ADD_RESET_TYPE) {
      resetQuickAddStagedStats();
      return;
    }

    if (event.data.type === QUICK_ADD_STAGE_TYPE) {
      stageQuickAddMarkedOption(event.data.payload?.token);
      return;
    }

    if (event.data.type === AFFIX_VIEWER_REQUEST_TYPE) {
      const cached = runtime.lastAffixViewerFetch;
      if (runtime.lastPayload.affixViewerEnabled && cached) {
        window.postMessage({ source: AFFIX_VIEWER_MESSAGE_SOURCE, url: cached.url, body: cached.body }, "*");
      }
      return;
    }

    if (event.data.type !== UPDATE_TYPE) {
      return;
    }

    const currencyWasEnabled = runtime.lastPayload.currencyConversionEnabled;
    runtime.lastPayload = { ...runtime.lastPayload, ...(event.data.payload || {}) };
    if (!currencyWasEnabled && runtime.lastPayload.currencyConversionEnabled) {
      runtime.replayCurrencyFetch?.();
    }
    if (event.data.payload?.searchRecords) {
      updateTradeSearchAliases(event.data.payload.searchRecords);
    }
    applyKnownStatsFilter();
    localizeTradeOptions();
    installWhitespaceSearch();
    restoreCurrentSearchSnapshot();
    notifyState();
  });

  waitForTradeApp();
  installTradeApiHook();
  notifyReady();

  function waitForTradeApp() {
    const captured = captureTradeApp();
    if (captured || localizeTradeOptions()) {
      runtime.appObserver?.disconnect();
      runtime.appObserver = null;
      if (captured) {
        applyKnownStatsFilter();
      }
      notifyState();
      return;
    }

    if (!window.document?.documentElement) {
      window.document?.addEventListener("DOMContentLoaded", waitForTradeApp, { once: true });
      return;
    }
    if (!runtime.appObserver) {
      runtime.appObserver = new MutationObserver(waitForTradeApp);
      runtime.appObserver.observe(window.document.documentElement, { childList: true, subtree: true });
    }
  }

  function captureTradeApp() {
    const app = window.app;
    const staticData = app?.$data?.static_;
    if (!app || !staticData || !Array.isArray(staticData.knownStats)) {
      return false;
    }

    runtime.app = app;
    watchTradeSelection(app);
    installQuickAddBatchCommitHandler();
    if (!runtime.originalKnownStats) {
      runtime.originalKnownStats = cloneKnownStats(staticData.knownStats);
    }
    localizeTradeOptions();
    installWhitespaceSearch();
    return true;
  }

  function localizeTradeOptions() {
    const payload = runtime.lastPayload || {};
    const language = String(payload.pageLanguage || "en");
    const locale = language.startsWith("zh_CN")
      ? "zh_CN"
      : language.startsWith("zh_TW")
        ? "zh_TW"
        : "en";
    const shouldTranslate = payload.pageTranslationEnabled !== false && locale !== "en";
    const bilingual = language.endsWith("_en");

    if (!runtime.app) {
      return localizeVue3LeagueOptions(payload.leagueOptionTexts || {}, locale, shouldTranslate, bilingual);
    }

    const filterOptionTexts = payload.filterOptionTexts || {};
    const clientLocalization = runtime.tradeClientLocalization || {};
    const staticStatusOptions = clientLocalization.statusOptions || {};
    const hasStaticStatusOptions = Object.keys(staticStatusOptions).length > 0;
    const changedOptionLists = new Set();
    visitVueComponents(runtime.app, (component) => {
      for (const [property, translations, optionLocale, optionShouldTranslate, optionBilingual] of [
        [
          "statusOptions",
          hasStaticStatusOptions ? staticStatusOptions : filterOptionTexts["status_filters/status"] || {},
          hasStaticStatusOptions ? clientLocalization.locale : locale,
          hasStaticStatusOptions ? clientLocalization.enabled && clientLocalization.locale !== "en" : shouldTranslate,
          hasStaticStatusOptions ? String(clientLocalization.language || "").endsWith("_en") : bilingual
        ],
        ["leagueOptions", payload.leagueOptionTexts || {}, locale, shouldTranslate, bilingual]
      ]) {
        const options = component?.[property];
        if (!Array.isArray(options)) {
          continue;
        }
        let changed = false;
        for (const option of options) {
          if (!option || typeof option !== "object") {
            continue;
          }
          changed = localizeTradeOptionText(option, translations, optionLocale, optionShouldTranslate, optionBilingual) || changed;
        }
        if (changed) {
          changedOptionLists.add(options);
        }
      }
    });
    for (const group of runtime.app?.$data?.static_?.propertyFilters || []) {
      for (const filter of group?.filters || []) {
        const translations = filterOptionTexts[`${group?.id || ""}/${filter?.id || ""}`];
        const options = translations ? filter.option?.options || [] : [];
        let changed = false;
        for (const option of options) {
          changed = localizeTradeOptionText(option, translations, locale, shouldTranslate, bilingual) || changed;
        }
        if (changed) {
          changedOptionLists.add(options);
        }
      }
    }
    localizeTradeStaticEntryTexts(
      runtime.app?.$data?.static_,
      payload.staticEntryTexts || {},
      locale,
      shouldTranslate,
      bilingual
    );
    refreshLocalizedTradeOptionValues(changedOptionLists);
    localizeTradeClientUi();
  }

  function refreshVue3ComputedLabel(component, key) {
    // Changing a non-reactive catalogue or translator does not invalidate Vue's computed cache.
    const context = component?.$?.ctx;
    const descriptor = context && Object.getOwnPropertyDescriptor(context, key);
    const computed = component?.$options?.computed?.[key];
    const getter = typeof computed === "function" ? computed : computed?.get;
    if (descriptor?.configurable && typeof descriptor.get === "function" && typeof getter === "function") {
      Object.defineProperty(context, key, { ...descriptor, get: getter.bind(component) });
    }
  }

  function localizeVue3LeagueOptions(translations, locale, shouldTranslate, bilingual) {
    const vnode = window.document?.querySelector?.("#trade")?._vnode;
    const owner = findMountedVue3Component(vnode, (component) => Array.isArray(component.static_?.leagues));
    const leagues = owner?.static_.leagues;
    if (!leagues?.length) {
      return false;
    }

    watchTradeSelection(owner);
    const previousTranslate = owner.translate;
    localizeTradeClientTranslate(owner, runtime.tradeClientLocalization);
    if (owner.translate !== previousTranslate) {
      refreshTradeMenuLinks(owner.$?.subTree);
    }
    const panel = findMountedVue3Component(vnode, (component) =>
      Array.isArray(component.leagueOptions) && component.$refs?.league?.options === component.leagueOptions);
    if (panel) {
      localizeTradeClientUi(owner.static_, panel);
    }
    let changed = false;
    for (const option of leagues) {
      changed = localizeTradeOptionText(option, translations, locale, shouldTranslate, bilingual) || changed;
    }
    if (changed) {
      const select = panel?.$refs.league;
      refreshVue3ComputedLabel(select, "currentOptionLabel");
      select?.$forceUpdate?.();
    }
    return true;
  }

  function findMountedVue3Component(vnode, matches) {
    const instance = vnode?.component;
    if (instance) {
      return instance.proxy && matches(instance.proxy)
        ? instance.proxy
        : findMountedVue3Component(instance.subTree, matches);
    }
    if (Array.isArray(vnode?.children)) {
      for (const child of vnode.children) {
        const component = findMountedVue3Component(child, matches);
        if (component) {
          return component;
        }
      }
    }
    return null;
  }

  // RouterLink caches its slot when the parent translator changes. Stop at component
  // boundaries so a menu update never walks the result list.
  function refreshTradeMenuLinks(vnode) {
    if (vnode?.component) {
      const link = vnode.component.proxy;
      if (link?.$options?.name === "RouterLink") {
        link.$forceUpdate?.();
      }
    } else if (Array.isArray(vnode?.children)) {
      vnode.children.forEach(refreshTradeMenuLinks);
    }
  }

  function refreshLocalizedTradeOptionValues(changedOptionLists) {
    if (!changedOptionLists.size) {
      return;
    }
    visitVueComponents(runtime.app, (component) => {
      const options = component?.options;
      if (!Array.isArray(options) || !changedOptionLists.has(options) || !Array.isArray(component.internalValue)) {
        return;
      }
      const trackBy = String(component.trackBy || "id");
      const current = component.value == null
        ? component.internalValue
        : Array.isArray(component.value)
          ? component.value
          : [component.value];
      const selected = current.map((value) => {
        const id = value && typeof value === "object" ? value[trackBy] : null;
        return id == null ? value : options.find((option) => option?.[trackBy] === id) || value;
      });
      const unchanged =
        selected.length === component.internalValue.length &&
        selected.every((value, index) => value === component.internalValue[index]);
      if (unchanged) {
        return;
      }
      component.internalValue.splice(0, component.internalValue.length, ...selected);
      component.$forceUpdate?.();
    });
  }

  function localizeTradeClientUi(staticData = runtime.app?.$data?.static_, panel = null) {
    const config = runtime.tradeClientLocalization;
    if (!config || !staticData) {
      return;
    }

    for (const group of Array.isArray(staticData.statGroups) ? staticData.statGroups : []) {
      if (!group || typeof group !== "object") {
        continue;
      }
      if (!runtime.tradeStatGroupOriginals.has(group)) {
        runtime.tradeStatGroupOriginals.set(group, { title: group.title, tip: group.tip });
      }
      const original = runtime.tradeStatGroupOriginals.get(group);
      const localized = config.statGroups?.[String(group.type || "")];
      group.title = getLocalizedTradeClientText(localized?.title, original.title, config);
      if (original.tip !== undefined) {
        group.tip = getLocalizedTradeClientText(localized?.tip, original.tip, config);
      }
    }

    if (panel) {
      localizeTradeClientTranslate(panel, config);
      // Vue 3 has no $children. Visit only the search panel, never the result list.
      findMountedVue3Component(panel.$?.subTree, (component) => {
        localizeTradeClientTranslate(component, config);
        return false;
      });
    } else {
      visitVueComponents(runtime.app, (component) => localizeTradeClientTranslate(component, config));
    }
  }

  function localizeTradeClientTranslate(component, config) {
    const input = component?.filter?.input;
    if (typeof input?.placeholder === "string") {
      const original = runtime.tradePlaceholderOriginals.get(input) ?? input.placeholder;
      runtime.tradePlaceholderOriginals.set(input, original);
      const label = getLocalizedTradeClientText(config.strings?.[original], original, config);
      if (label !== input.placeholder) {
        input.placeholder = label;
      }
    }
    if (typeof component?.translate !== "function") {
      return;
    }
    let original = runtime.tradeClientTranslateOriginals.get(component);
    if (!original) {
      original = component.translate;
      runtime.tradeClientTranslateOriginals.set(component, original);
    }
    if (!config.enabled || config.locale === "en") {
      if (component.translate !== original) {
        component.translate = original;
        component.$forceUpdate?.();
      }
      return;
    }
    if (component.translate !== original) {
      return;
    }
    component.translate = function (value, ...args) {
      const rendered = original.call(this, value, ...args);
      return getLocalizedTradeClientText(config.strings?.[String(value || "")], rendered, runtime.tradeClientLocalization);
    };
    refreshVue3ComputedLabel(component, "searchLabel");
    component.$forceUpdate?.();
  }

  function getLocalizedTradeClientText(record, fallback, config) {
    const english = String(record?.en || fallback || "");
    if (!config?.enabled || config.locale === "en") {
      return english;
    }
    return String(record?.[config.locale] || english);
  }

  function localizeTradeStaticEntryTexts(value, translations, locale, shouldTranslate, bilingual, seen = new Set()) {
    if (!value || typeof value !== "object" || seen.has(value)) {
      return;
    }
    seen.add(value);
    if (Array.isArray(value)) {
      value.forEach((entry) => localizeTradeStaticEntryTexts(entry, translations, locale, shouldTranslate, bilingual, seen));
      return;
    }

    const entry = translations[String(value.id || "")];
    if (entry && typeof value.text === "string") {
      const english = String(entry.en || value.text);
      const localized = String(entry[locale] || english);
      value.text = shouldTranslate
        ? bilingual && localized !== english ? `${localized} (${english})` : localized
        : english;
    }
    for (const [key, child] of Object.entries(value)) {
      if (key !== "text") {
        localizeTradeStaticEntryTexts(child, translations, locale, shouldTranslate, bilingual, seen);
      }
    }
  }

  function localizeTradeOptionText(option, translations, locale, shouldTranslate, bilingual) {
    if (!option || typeof option !== "object") {
      return false;
    }
    if (!runtime.tradeOptionOriginalTexts.has(option)) {
      runtime.tradeOptionOriginalTexts.set(option, String(option.text || ""));
    }
    const original = runtime.tradeOptionOriginalTexts.get(option) || "";
    const id = String(option.id || "");
    const record = translations[id] || {};
    const prefix = option.realm && id && original.endsWith(` - ${id}`) ? original.slice(0, -id.length) : "";
    const english = String(record.en || original.slice(prefix.length));
    const localized = record[locale];
    const nextText = prefix + (shouldTranslate && typeof localized === "string" && localized
      ? bilingual && localized !== english ? `${localized} (${english})` : localized
      : english);
    if (option.text === nextText) {
      return false;
    }
    option.text = nextText;
    return true;
  }

  function visitVueComponents(component, visitor, seen = new Set()) {
    if (!component || typeof component !== "object" || seen.has(component)) {
      return;
    }
    seen.add(component);
    visitor(component);
    for (const child of Array.isArray(component.$children) ? component.$children : []) {
      visitVueComponents(child, visitor, seen);
    }
  }

  function installWhitespaceSearch() {
    const document = window.document;
    if (!document) {
      return;
    }

    if (!runtime.whitespaceSearchFocusBound) {
      document.addEventListener(
        "focusin",
        (event) => patchWhitespaceSearchFilter(getVueComponentFromElement(event.target)),
        true
      );
      runtime.whitespaceSearchFocusBound = true;
    }

    patchWhitespaceSearchRefs(runtime.app);
  }

  function patchWhitespaceSearchRefs(component, seen = new Set()) {
    if (!component || typeof component !== "object" || seen.has(component)) {
      return;
    }
    seen.add(component);

    const searchRefs = component.$refs?.search;
    for (const search of Array.isArray(searchRefs) ? searchRefs : [searchRefs]) {
      patchWhitespaceSearchFilter(search);
    }
    for (const child of Array.isArray(component.$children) ? component.$children : []) {
      patchWhitespaceSearchRefs(child, seen);
    }
  }

  function getVueComponentFromElement(element) {
    const ancestors = [];
    for (let current = element; current; current = current.parentElement) {
      const component = current.__vue__ || current.__vueParentComponent?.proxy;
      if (component) {
        return component;
      }
      ancestors.push(current);
    }
    let nearest = null;
    let nearestDepth = ancestors.length;
    // Production Vue builds omit DOM markers; public component roots remain available.
    visitVueComponents(runtime.app, (component) => {
      const depth = ancestors.indexOf(component.$el);
      if (depth >= 0 && depth <= nearestDepth) {
        nearest = component;
        nearestDepth = depth;
      }
    });
    return nearest;
  }

  function stageQuickAddMarkedOption(token) {
    if (typeof token !== "string" || !token) {
      return false;
    }
    const option = Array.from(window.document?.querySelectorAll?.(".multiselect__option") || []).find(
      (element) => element.getAttribute(QUICK_ADD_STAGE_ATTRIBUTE) === token
    );
    if (!option) {
      return false;
    }
    option.removeAttribute(QUICK_ADD_STAGE_ATTRIBUTE);
    const root = option.closest(QUICK_ADD_ROOT_SELECTOR);
    const statId = root ? getQuickAddOptionStatId(root, option) : "";
    if (!statId) {
      return false;
    }
    return toggleQuickAddStagedStat(root, statId);
  }

  function installQuickAddBatchCommitHandler() {
    const document = window.document;
    if (!document?.addEventListener || runtime.quickAddCommitClickBound) {
      return;
    }
    document.addEventListener("pointerdown", handleQuickAddBatchCommit, true);
    runtime.quickAddCommitClickBound = true;
    logQuickAdd("batch button pointerdown listener installed");
  }

  function handleQuickAddBatchCommit(event) {
    if (!(event.target instanceof Element) || !event.target.closest(QUICK_ADD_COMMIT_BUTTON_SELECTOR)) {
      return;
    }
    logQuickAdd("batch button clicked", {
      stagedCount: runtime.quickAddStaged.size,
      groupIndex: runtime.quickAddGroupIndex,
      hasStore: Boolean(runtime.app?.$store)
    });
    event.preventDefault();
    event.stopImmediatePropagation();
    commitQuickAddStagedStats();
  }

  function getQuickAddOptionStatId(root, option) {
    const component = getVueComponentFromElement(root);
    const row = option.closest(".multiselect__element");
    const list = component?.$refs?.list;
    const rows = list?.querySelector?.(".multiselect__content")?.children || list?.children;
    const index = rows ? Array.prototype.indexOf.call(rows, row) : -1;
    const id = String(component?.filteredOptions?.[index]?.id || "");
    return FILTERABLE_STAT_ID_RE.test(id) ? id : "";
  }

  function toggleQuickAddStagedStat(root, statId) {
    const group = getQuickAddGroupIndex(root);
    if (group === null) {
      logQuickAdd("stage rejected: no stat group", { statId });
      return false;
    }
    runtime.quickAddGroupIndex = group;
    const staged = runtime.quickAddStaged;
    if (staged.has(statId)) {
      staged.delete(statId);
    } else {
      staged.add(statId);
    }
    renderQuickAddStagedStats(root);
    notifyQuickAddState();
    logQuickAdd("stage updated", { statId, stagedCount: staged.size, groupIndex: group });
    return true;
  }

  function renderQuickAddStagedStats(root) {
    for (const option of root.querySelectorAll?.(".multiselect__option") || []) {
      const staged = runtime.quickAddStaged.has(getQuickAddOptionStatId(root, option));
      if (staged) {
        option.setAttribute(QUICK_ADD_STAGED_ATTRIBUTE, "true");
      } else {
        option.removeAttribute(QUICK_ADD_STAGED_ATTRIBUTE);
      }
    }
  }

  function getQuickAddGroupIndex(root) {
    for (let component = getVueComponentFromElement(root); component; component = component.$parent) {
      const group = component.group;
      if (Number.isInteger(group?.id) && typeof component.selectFilter === "function") {
        return group.id;
      }
    }
    return null;
  }

  function commitQuickAddStagedStats() {
    const staged = runtime.quickAddStaged;
    const group = runtime.quickAddGroupIndex;
    if (!staged.size || group === null || !runtime.app?.$store) {
      logQuickAdd("batch commit skipped", {
        stagedCount: staged.size,
        groupIndex: group,
        hasStore: Boolean(runtime.app?.$store)
      });
      return;
    }
    const ids = Array.from(staged);
    logQuickAdd("batch commit started", { ids, groupIndex: group });
    try {
      for (const id of ids) {
        runtime.app.$store.commit("setStatFilter", { group, value: { id } });
      }
      runtime.app.$root?.save?.(true);
    } catch (error) {
      console.error("[poe2-marketwright quick-add] batch commit failed", error);
      return;
    }
    resetQuickAddStagedStats();
    logQuickAdd("batch commit completed", { ids, groupIndex: group });
    window.postMessage({ source: SOURCE, type: QUICK_ADD_COMMITTED_TYPE }, "*");
  }

  function resetQuickAddStagedStats() {
    for (const option of window.document?.querySelectorAll?.(`[${QUICK_ADD_STAGED_ATTRIBUTE}="true"]`) || []) {
      option.removeAttribute(QUICK_ADD_STAGED_ATTRIBUTE);
    }
    runtime.quickAddStaged.clear();
    runtime.quickAddGroupIndex = null;
    window.postMessage({ source: SOURCE, type: QUICK_ADD_STATE_TYPE, payload: { count: 0 } }, "*");
  }

  function notifyQuickAddState() {
    window.postMessage(
      { source: SOURCE, type: QUICK_ADD_STATE_TYPE, payload: { count: runtime.quickAddStaged.size } },
      "*"
    );
  }

  function logQuickAdd(message, detail) {
    console.info("[poe2-marketwright quick-add] " + message, detail || "");
  }

  function installTierControls() {
    const document = window.document;
    if (!document?.documentElement) {
      return;
    }
    if (!runtime.tierOutsidePointerBound) {
      document.addEventListener(
        "pointerdown",
        (event) => {
          const control = runtime.tierOpenControl;
          if (control && !control.contains(event.target)) {
            setTierControlOpen(control, false);
          }
        },
        true
      );
      runtime.tierOutsidePointerBound = true;
    }
    if (runtime.tierObserver) {
      return;
    }
    runtime.tierObserver = new MutationObserver((records) => {
      if (records.some(isTierControlMutation)) {
        scheduleTierControlRefresh();
      }
    });
    // documentElement survives Trade remounting #trade; watching #trade missed newly added rows.
    runtime.tierObserver.observe(document.documentElement, {
      childList: true,
      subtree: true
    });
  }

  function isTierControlMutation(record) {
    if (record.target?.closest?.(`.${TIER_CONTROL_CLASS}, .${CORRUPTED_GEM_LEVEL_CONTROL_CLASS}`)) {
      return false;
    }
    const filter = record.target?.closest?.(TIER_FILTER_SELECTOR);
    if (filter?.querySelector?.("input.minmax")) {
      return true;
    }
    const selector = ".search-advanced-pane, .filter-group, .filter, input.minmax";
    return [...record.addedNodes, ...record.removedNodes].some((node) =>
      node.nodeType === 1 &&
      !node.matches?.(`.${CORRUPTED_GEM_LEVEL_CONTROL_CLASS}`) &&
      (node.matches?.(selector) || node.querySelector?.(selector))
    );
  }

  function scheduleTierControlRefresh() {
    if (runtime.tierRefreshTimer) {
      return;
    }
    runtime.tierRefreshTimer = window.setTimeout(() => {
      runtime.tierRefreshTimer = null;
      refreshTierControls();
    }, 50);
  }

  function refreshTierControls() {
    const document = window.document;
    if (!document?.querySelectorAll) {
      return;
    }
    for (const filterElement of document.querySelectorAll(TIER_FILTER_SELECTOR)) {
      const statId = getTierStatId(filterElement);
      const rangeInputs = filterElement.querySelectorAll("input.minmax");
      const minInput = rangeInputs[0] || null;
      const maxInput = rangeInputs[1] || null;
      const existing = filterElement.querySelector(`.${TIER_CONTROL_CLASS}`);
      const options = runtime.tierEnabled && statId ? getTierOptions(statId) : [];
      if (!minInput || !options.length) {
        removeTierControl(existing);
        continue;
      }
      const control = existing || createTierControl(document, filterElement, minInput);
      renderTierControl(control, minInput, maxInput, options);
    }
    refreshCorruptedGemLevelControl();
  }

  function refreshCorruptedGemLevelControl() {
    const gemLevelComponent = findPropertyFilterComponent("gem_level");
    const groupBody = gemLevelComponent?.$el?.closest?.(".filter-group")?.querySelector?.(".filter-group-body");
    if (!groupBody) {
      return;
    }
    const existing = groupBody.querySelector(`.${CORRUPTED_GEM_LEVEL_CONTROL_CLASS}`);
    const control = existing || createCorruptedGemLevelControl(groupBody.ownerDocument || window.document);
    if (!existing) {
      groupBody.appendChild(control);
    }
    patchCorruptedGemLevelClearState();
    const input = control.querySelector(`.${CORRUPTED_GEM_LEVEL_INPUT_CLASS}`);
    if (input && window.document?.activeElement !== input) {
      input.value = getCorruptedGemLevelSessionValue();
      setCorruptedGemLevelValidity(input, input.value === "" || Boolean(getCorruptedGemLevelPreset(input.value)));
    }
  }

  function createCorruptedGemLevelControl(document) {
    const control = document.createElement("div");
    control.className = `filter filter-property ${CORRUPTED_GEM_LEVEL_CONTROL_CLASS}`;
    const body = document.createElement("span");
    body.className = "filter-body";
    const label = document.createElement("div");
    label.className = "filter-title";
    label.textContent = runtime.corruptedGemLevelLabel;
    const separator = document.createElement("span");
    separator.className = "sep";
    const input = document.createElement("input");
    input.className = `form-control minmax ${CORRUPTED_GEM_LEVEL_INPUT_CLASS}`;
    input.type = "number";
    input.min = "2";
    input.max = "21";
    input.step = "1";
    input.inputMode = "numeric";
    input.id = "poe2-marketwright-corrupted-gem-level";
    input.setAttribute("aria-label", runtime.corruptedGemLevelLabel);
    input.addEventListener("input", () => applyCorruptedGemLevelInput(input));
    const trailingSeparator = document.createElement("span");
    trailingSeparator.className = "sep";
    const spacer = document.createElement("input");
    spacer.className = "form-control minmax poe2-marketwright-corrupted-gem-level-spacer";
    spacer.type = "number";
    spacer.tabIndex = -1;
    spacer.setAttribute("aria-hidden", "true");
    spacer.disabled = true;
    body.append(label, separator, input, trailingSeparator, spacer);
    control.appendChild(body);
    return control;
  }

  function applyCorruptedGemLevelInput(input) {
    const raw = String(input?.value || "").trim();
    if (!raw) {
      clearCorruptedGemLevelSessionValue();
      setCorruptedGemLevelValidity(input, true);
      return;
    }
    const preset = getCorruptedGemLevelPreset(raw);
    if (!preset || !applyCorruptedGemLevelPreset(preset)) {
      setCorruptedGemLevelValidity(input, false);
      return;
    }
    setCorruptedGemLevelSessionValue(raw);
    setCorruptedGemLevelValidity(input, true);
  }

  function getCorruptedGemLevelPreset(value) {
    const finalLevel = Number(value);
    if (!Number.isInteger(finalLevel) || finalLevel < 2 || finalLevel > 21) {
      return null;
    }
    const requiredLevel = GEM_LEVEL_REQUIREMENTS[finalLevel - 2];
    if (!Number.isInteger(requiredLevel)) {
      return null;
    }
    return {
      gemLevel: { min: finalLevel, max: finalLevel },
      requirementsLevel: { min: null, max: requiredLevel },
      corrupted: { option: "true" }
    };
  }

  function applyCorruptedGemLevelPreset(preset) {
    const gemLevel = findPropertyFilterComponent("gem_level");
    const requirementsLevel = findPropertyFilterComponent("lvl");
    const corrupted = findPropertyFilterComponent("corrupted");
    if (!gemLevel || !requirementsLevel || !corrupted) {
      return false;
    }
    if (
      !setPropertyFilterValue(gemLevel, preset.gemLevel) ||
      !setPropertyFilterValue(requirementsLevel, preset.requirementsLevel) ||
      !setPropertyFilterValue(corrupted, preset.corrupted)
    ) {
      return false;
    }
    runtime.app?.$root?.save?.(true);
    return true;
  }

  function findPropertyFilterComponent(filterId) {
    let result = null;
    visitVueComponents(runtime.app, (component) => {
      if (!result && component?.filter?.id === filterId && Number.isInteger(component?.index)) {
        result = component;
      }
    });
    return result;
  }

  function setPropertyFilterValue(component, update) {
    let group = component?.$parent;
    while (group && (!group.group?.id || typeof group.updateFilter !== "function")) {
      group = group.$parent;
    }
    if (!group) {
      return false;
    }
    group.updateFilter(component.index, update);
    return true;
  }

  function setCorruptedGemLevelValidity(input, valid) {
    input?.classList?.toggle("poe2-marketwright-corrupted-gem-level-invalid", !valid);
    input?.setAttribute?.("aria-invalid", String(!valid));
    input?.setAttribute?.("title", valid ? runtime.corruptedGemLevelLabel : runtime.corruptedGemLevelInvalid);
  }

  function getCorruptedGemLevelSessionValue() {
    try {
      return String(window.sessionStorage?.getItem(CORRUPTED_GEM_LEVEL_SESSION_KEY) || "");
    } catch (error) {
      return "";
    }
  }

  function setCorruptedGemLevelSessionValue(value) {
    try {
      window.sessionStorage?.setItem(CORRUPTED_GEM_LEVEL_SESSION_KEY, String(value));
    } catch (error) {
      // Session storage is optional; native filter values still persist the search.
    }
  }

  function clearCorruptedGemLevelSessionValue() {
    try {
      window.sessionStorage?.removeItem(CORRUPTED_GEM_LEVEL_SESSION_KEY);
    } catch (error) {
      // Session storage is optional.
    }
  }

  function patchCorruptedGemLevelClearState() {
    if (runtime.corruptedGemLevelClearStatePatched || typeof runtime.app?.clearState !== "function") {
      return;
    }
    const clearState = runtime.app.clearState;
    runtime.app.clearState = function (...args) {
      clearCorruptedGemLevelSessionValue();
      return clearState.apply(this, args);
    };
    runtime.corruptedGemLevelClearStatePatched = true;
  }

  function getTierStatId(element) {
    let component = getVueComponentFromElement(element);
    while (component) {
      const statId = String(component.filter?.id || "");
      if (FILTERABLE_STAT_ID_RE.test(statId)) {
        return statId;
      }
      component = component.$parent;
    }
    return "";
  }

  function getTierOptions(statId) {
    const mappings = runtime.tierMappings || {};
    const allowed = Array.isArray(runtime.tierPageIds)
      ? runtime.tierPageIds
      : runtime.tierPageId
        ? [runtime.tierPageId]
        : null;
    const pageIds = (allowed || Object.keys(mappings)).filter((pageId) =>
      Array.isArray(mappings[pageId]?.[statId])
    );
    const singlePage = Array.isArray(allowed) && allowed.length === 1;
    return pageIds
      .map((currentPageId) => {
        const tiers = mappings[currentPageId][statId];
        return tiers.map((tier) => ({
          ...tier,
          pageId: currentPageId,
          label: singlePage
            ? `T${tier.tier}`
            : `${runtime.tierPageLabels[currentPageId] || currentPageId} T${tier.tier}`
        }));
      })
      .flat()
      .sort((left, right) => left.pageId.localeCompare(right.pageId) || left.tier - right.tier);
  }

  function createTierControl(document, filterElement, minInput) {
    const control = document.createElement("span");
    control.className = TIER_CONTROL_CLASS;
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = TIER_TRIGGER_CLASS;
    trigger.textContent = "T";
    trigger.setAttribute("aria-label", runtime.tierLabel);
    trigger.setAttribute("aria-expanded", "false");
    const select = document.createElement("select");
    select.className = TIER_SELECT_CLASS;
    select.setAttribute("aria-label", runtime.tierLabel);
    trigger.addEventListener("click", (event) => {
      event.preventDefault?.();
      setTierControlOpen(control, !control.classList.contains(TIER_CONTROL_OPEN_CLASS));
      select.focus?.();
    });
    select.addEventListener("change", () => {
      const selected = control.__poe2MarketwrightTierOptions?.find(
        (option) => getTierOptionValue(option) === select.value
      );
      if (selected) {
        applyTierSelection(control, selected);
      }
      setTierControlOpen(control, false);
    });
    control.appendChild(trigger);
    control.appendChild(select);
    const filterBody = filterElement.querySelector(".filter-body");
    if (filterBody) {
      filterElement.insertBefore(control, filterBody);
    } else {
      minInput.before(control);
    }
    return control;
  }

  function removeTierControl(control) {
    control?.remove();
  }

  function renderTierControl(control, minInput, maxInput, options) {
    const select = control.querySelector(`.${TIER_SELECT_CLASS}`);
    if (!select) {
      return;
    }
    const signature = options
      .map((option) => `${option.pageId}:${option.tier}:${option.min}:${option.exactMin}:${option.exactMax}:${option.label}`)
      .join("|");
    if (control.__poe2MarketwrightTierSignature !== signature) {
      select.replaceChildren();
      for (const option of options) {
        const element = select.ownerDocument.createElement("option");
        element.value = getTierOptionValue(option);
        element.textContent = option.label;
        select.appendChild(element);
      }
      control.__poe2MarketwrightTierSignature = signature;
    }
    control.__poe2MarketwrightTierOptions = options;
    select.size = Math.min(options.length, 8);
    if (control.__poe2MarketwrightTierMinInput !== minInput) {
      control.__poe2MarketwrightTierMinInput = minInput;
      bindTierInput(control, minInput);
    }
    if (control.__poe2MarketwrightTierMaxInput !== maxInput) {
      control.__poe2MarketwrightTierMaxInput = maxInput;
      if (maxInput) {
        bindTierInput(control, maxInput);
      }
    }
    if (control.classList.contains(TIER_CONTROL_OPEN_CLASS)) {
      return;
    }
    syncTierControlSelection(control);
  }

  function bindTierInput(control, input) {
    const sync = () => {
      if (!control.__poe2MarketwrightTierApplying) {
        control.__poe2MarketwrightTierSelectedOptionValue = "";
      }
      syncTierControlSelection(control);
    };
    input.addEventListener("input", sync);
    input.addEventListener("change", sync);
  }

  function applyTierSelection(control, option) {
    const exact = runtime.tierMode === "exact";
    control.__poe2MarketwrightTierSelectedOptionValue = getTierOptionValue(option);
    control.__poe2MarketwrightTierApplying = true;
    try {
      setTierInputValue(control.__poe2MarketwrightTierMinInput, exact ? option.exactMin : option.min);
      if (exact) {
        setTierInputValue(control.__poe2MarketwrightTierMaxInput, option.exactMax);
      }
    } finally {
      control.__poe2MarketwrightTierApplying = false;
    }
    syncTierControlSelection(control);
  }

  function setTierInputValue(input, value) {
    if (!input) {
      return;
    }
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value")?.set;
    const text = value == null ? "" : String(value);
    if (setter) {
      setter.call(input, text);
    } else {
      input.value = text;
    }
    input.dispatchEvent(new window.Event("input", { bubbles: true }));
    input.dispatchEvent(new window.Event("change", { bubbles: true }));
  }

  function syncTierControlSelection(control) {
    const select = control.querySelector(`.${TIER_SELECT_CLASS}`);
    const trigger = control.querySelector(`.${TIER_TRIGGER_CLASS}`);
    const options = control.__poe2MarketwrightTierOptions || [];
    const option = getTierOptionForInputs(control, options);
    select.value = option ? getTierOptionValue(option) : "";
    select.title = option ? `${runtime.tierLabel} ${option.label}` : runtime.tierLabel;
    if (trigger) {
      const label = option ? `T${option.tier}` : "T";
      if (trigger.textContent !== label) {
        trigger.textContent = label;
      }
      trigger.title = select.title;
    }
  }

  function getTierOptionForInputs(control, options) {
    const minInput = control.__poe2MarketwrightTierMinInput;
    const maxInput = control.__poe2MarketwrightTierMaxInput;
    if (runtime.tierMode === "exact") {
      const minimum = Number(minInput?.value);
      const maximum = Number(maxInput?.value);
      if (String(minInput?.value || "").trim() && String(maxInput?.value || "").trim()) {
        const exact = options.find(
          (option) => Number(option.exactMin) === minimum && Number(option.exactMax) === maximum
        );
        if (exact) {
          return exact;
        }
      }
    } else {
      const closest = getClosestTierOption(options, minInput?.value);
      if (closest) {
        return closest;
      }
    }
    const selectedValue = control.__poe2MarketwrightTierSelectedOptionValue;
    return options.find((option) => getTierOptionValue(option) === selectedValue) || null;
  }

  function setTierControlOpen(control, open) {
    if (open && runtime.tierOpenControl && runtime.tierOpenControl !== control) {
      runtime.tierOpenControl.classList.remove(TIER_CONTROL_OPEN_CLASS);
      runtime.tierOpenControl.querySelector(`.${TIER_TRIGGER_CLASS}`)?.setAttribute("aria-expanded", "false");
    }
    control.classList.toggle(TIER_CONTROL_OPEN_CLASS, open);
    control.querySelector(`.${TIER_TRIGGER_CLASS}`)?.setAttribute("aria-expanded", String(open));
    runtime.tierOpenControl = open ? control : runtime.tierOpenControl === control ? null : runtime.tierOpenControl;
  }

  function getClosestTierOption(options, value) {
    const rawValue = String(value ?? "").trim();
    const minimum = Number(rawValue);
    const optionsWithMinimum = options.filter((option) => Number.isFinite(Number(option.min)));
    if (!rawValue || !Number.isFinite(minimum) || !optionsWithMinimum.length) {
      return null;
    }
    return optionsWithMinimum.reduce((closest, option) => {
      if (!closest) {
        return option;
      }
      const distance = Math.abs(Number(option.min) - minimum);
      const closestDistance = Math.abs(Number(closest.min) - minimum);
      return distance < closestDistance || (distance === closestDistance && Number(option.min) > Number(closest.min))
        ? option
        : closest;
    }, null);
  }

  function getTierOptionValue(option) {
    return `${option.pageId}:${option.tier}`;
  }

  function isWhitespaceSearchTarget(component) {
    const descriptor = component?.$?.ctx && Object.getOwnPropertyDescriptor(component.$.ctx, "filteredOptions");
    if (typeof component?._computedWatchers?.filteredOptions?.getter !== "function" &&
        !(descriptor?.configurable && typeof descriptor.get === "function")) {
      return false;
    }
    if (component.$el?.matches?.(ITEM_SEARCH_ROOT_SELECTOR)) {
      return true;
    }
    return hasFilterableStatOptions(component.options) ||
      component.options?.some((option) => runtime.tradeSearchAliases.categories.has(String(option?.id || "")));
  }

  function updateTradeSearchAliases(records) {
    for (const kind of ["items", "stats", "categories"]) {
      const aliases = new Map();
      for (const record of Array.isArray(records[kind]) ? records[kind] : []) {
        const id = String(kind === "items" ? record?.en || "" : record?.id || "");
        if (!id) {
          continue;
        }
        aliases.set(id, Array.from(new Set([
          ...(aliases.get(id) || []),
          record.en, record.zh_CN, record.zh_TW
        ].filter((text) => typeof text === "string" && text))));
      }
      runtime.tradeSearchAliases[kind] = aliases;
    }
  }

  function getTradeSearchOptionAliases(option) {
    const item = option?.type && (option.name || !option.flags)
      ? [option.name, option.type].filter(Boolean).join(" ")
      : "";
    return runtime.tradeSearchAliases.items.get(item) ||
      runtime.tradeSearchAliases.stats.get(String(option?.id || "")) ||
      runtime.tradeSearchAliases.categories.get(String(option?.id || "")) || [];
  }

  function hasFilterableStatOptions(options) {
    if (!Array.isArray(options)) {
      return false;
    }
    for (const option of options) {
      if (FILTERABLE_STAT_ID_RE.test(String(option?.id || ""))) {
        return true;
      }
      for (const entry of Array.isArray(option?.entries) ? option.entries : []) {
        if (FILTERABLE_STAT_ID_RE.test(String(entry?.id || ""))) {
          return true;
        }
      }
    }
    return false;
  }

  function getNativeWhitespaceSearchQuery(value) {
    const terms = getWhitespaceSearchTerms(value);
    return terms.length > 1 ? `~${terms.join(" ")}` : null;
  }

  function getWhitespaceSearchTerms(value) {
    const query = String(value || "");
    if (query.startsWith("~")) {
      return [];
    }
    return query
      .split(" ")
      .map((term) => term.trim())
      .filter(Boolean);
  }

  function patchWhitespaceSearchFilter(component) {
    if (!isWhitespaceSearchTarget(component)) {
      return false;
    }

    patchWhitespaceSearchUnderline(component);

    const watcher = component._computedWatchers?.filteredOptions;
    const context = watcher || component.$.ctx;
    if (runtime.whitespaceSearchWatchers.has(context)) {
      return true;
    }

    const descriptor = watcher ? null : Object.getOwnPropertyDescriptor(context, "filteredOptions");
    const originalGetter = watcher ? watcher.getter : descriptor.get;
    const getter = function (...args) {
      const target = typeof this?.search === "string" ? this : component;
      const replacement = getNativeWhitespaceSearchQuery(target.search);
      const aliases = Object.values(runtime.tradeSearchAliases).some((index) => index.size > 0);
      if (!target.search || (!replacement && !aliases)) {
        return originalGetter.apply(target, args);
      }
      try {
        return getWhitespaceSearchFilteredOptions(target, replacement || target.search, aliases);
      } catch (error) {
        return originalGetter.apply(target, args);
      }
    };
    if (watcher) {
      watcher.getter = getter;
      watcher.dirty = true;
    } else {
      Object.defineProperty(context, "filteredOptions", { ...descriptor, get: getter });
    }
    runtime.whitespaceSearchWatchers.add(context);
    component.$forceUpdate?.();
    return true;
  }

  function getWhitespaceSearchFilteredOptions(component, query, aliases = false) {
    const search = String(component.search || "");
    const normalizedQuery = query.toLowerCase();
    let options = component.options.concat();

    if (component.internalSearch) {
      const matches = (option) => matchesNativeSearch(
        [component.customLabel(option, component.label), ...(aliases ? getTradeSearchOptionAliases(option) : [])].join(" "),
        normalizedQuery
      );
      if (component.groupValues && aliases) {
        options = component.flatAndStrip(options.map((group) => ({
          ...group,
          [component.groupValues]: (group[component.groupValues] || []).filter(matches)
        })).filter((group) => group[component.groupValues].length));
      } else {
        options = component.groupValues
          ? component.filterAndFlat(options, normalizedQuery, component.label)
          : options.filter(matches);
      }
      if (component.hideSelected) {
        options = options.filter(component.isNotSelected);
      }
    } else if (component.groupValues) {
      options = component.flatAndStrip(options);
    }

    const normalizedSearch = search.toLowerCase();
    if (component.taggable && normalizedSearch.length && !component.isExistingOption(normalizedSearch)) {
      options.unshift({ isTag: true, label: search });
    }
    return options.slice(0, component.optionsLimit);
  }

  function matchesNativeSearch(value, query) {
    const text = String(value === undefined ? "undefined" : value === null ? "null" : value === false ? "false" : value)
      .toLowerCase();
    if (query.startsWith("~")) {
      return query
        .slice(1)
        .split(" ")
        .every((term) => text.includes(term.trim()));
    }
    return text.includes(query.trim());
  }

  function patchWhitespaceSearchUnderline(component) {
    const seen = new Set();
    for (let owner = component; owner && !seen.has(owner); owner = owner.$parent) {
      seen.add(owner);
      patchWhitespaceSearchUnderlineOwner(owner, component);
    }
  }

  function patchWhitespaceSearchUnderlineOwner(owner, component) {
    const existing = runtime.whitespaceSearchUnderlines.get(owner);
    if (existing) {
      existing.targets.add(component);
      return;
    }

    const originalUnderline = owner.underline;
    if (typeof originalUnderline !== "function") {
      return;
    }
    const targets = new Set([component]);

    function whitespaceSearchUnderline(text, search) {
      const terms = getWhitespaceSearchTerms(search);
      if (terms.length < 2 || !text || !isWhitespaceSearchQueryForTarget(targets, search)) {
        return originalUnderline.apply(this, arguments);
      }

      const source = String(text);
      const normalized = source.toLowerCase();
      const normalizedTerms = Array.from(new Set(terms.map((term) => term.toLowerCase()))).sort(
        (left, right) => right.length - left.length
      );
      const escape = (value) => originalUnderline.call(this, value, "");
      let result = "";
      let plain = "";

      for (let index = 0; index < source.length;) {
        const match = normalizedTerms.find((term) => normalized.startsWith(term, index));
        if (!match) {
          plain += source[index];
          index += 1;
          continue;
        }
        result += escape(plain);
        result += `<strong>${escape(source.slice(index, index + match.length))}</strong>`;
        plain = "";
        index += match.length;
      }
      return `${result}${escape(plain)}`;
    }

    owner.underline = whitespaceSearchUnderline;
    runtime.whitespaceSearchUnderlines.set(owner, { targets });
  }

  function isWhitespaceSearchQueryForTarget(targets, search) {
    for (const target of targets) {
      if (target?.search === search) {
        return true;
      }
    }
    return false;
  }

  function installTradeApiHook() {
    if (window.__poe2MarketwrightPobApiHookLoaded) {
      return;
    }
    window.__poe2MarketwrightPobApiHookLoaded = true;

    const getLeagueFromTradeSearchUrl = (url) => {
      const match = String(url || "").match(/\/trade2\/search\/(?:poe2\/)?([^/?#]+)/i);
      if (!match) {
        return null;
      }
      try {
        const league = decodeURIComponent(match[1]).trim();
        return league || null;
      } catch (error) {
        return null;
      }
    };

    const getQueryIdFromFetchUrl = (url) => {
      const match = String(url || "").match(/[?&]query=([^&#]+)/i);
      if (!match) {
        return null;
      }
      try {
        const queryId = decodeURIComponent(match[1]).trim();
        return queryId || null;
      } catch (error) {
        return null;
      }
    };

    const getTradeSearchRequest = (url, body) => {
      const match = String(url || "").match(/\/api\/trade2\/search\/(?:poe2\/)?([^/?#]+)/i);
      if (!match || typeof body !== "string") {
        return null;
      }
      try {
        const league = decodeURIComponent(match[1]).trim();
        const query = JSON.parse(body);
        return league && query && typeof query === "object" ? { league, query } : null;
      } catch (error) {
        return null;
      }
    };

    const emitLinkSearchSnapshot = (url, requestBody, responseBody) => {
      if (!runtime.lastPayload.favoritesEnabled) {
        return;
      }
      const request = getTradeSearchRequest(url, requestBody);
      if (!request || typeof responseBody !== "string") {
        return;
      }
      try {
        const response = JSON.parse(responseBody);
        const queryId = String(response?.id || "").trim();
        if (!queryId) {
          return;
        }
        emitSearchSnapshot({ league: request.league, queryId, query: request.query });
      } catch (error) {
        // A failed or non-JSON request must not affect the native trade request.
      }
    };

    const emitCurrencyUpdate = (url, body, searchUrl) => {
      if (!runtime.lastPayload.currencyConversionEnabled || !url) {
        return;
      }
      const tradeUrl = String(url);
      if (!tradeUrl.includes("/api/trade2/fetch/")) {
        return;
      }
      const league = getLeagueFromTradeSearchUrl(searchUrl);
      if (!league) {
        return;
      }
      const queryId = getQueryIdFromFetchUrl(tradeUrl);
      window.postMessage(
        {
          source: CURRENCY_MESSAGE_SOURCE,
          type: "fetch",
          league,
          queryId,
          searchUrl,
          tradeUrl,
          body: typeof body === "string" ? body : null
        },
        "*"
      );
    };

    // A fast initial fetch can finish before the isolated world publishes its settings.
    runtime.replayCurrencyFetch = () => {
      const cached = runtime.lastAffixViewerFetch;
      if (cached?.searchUrl && cached.searchUrl === window.location?.href) {
        emitCurrencyUpdate(cached.url, cached.body, cached.searchUrl);
      }
    };

    const emitPobCopy = (url, body) => {
      if (!runtime.lastPayload.pobCopyEnabled || !url || !String(url).includes("/api/trade2/fetch/")) {
        return;
      }
      window.postMessage(
        {
          source: POB_MESSAGE_SOURCE,
          url: String(url),
          body: typeof body === "string" ? body : null
        },
        "*"
      );
    };

    const emitFavorites = (url, body) => {
      if (!runtime.lastPayload.favoritesEnabled || !url || !String(url).includes("/api/trade2/fetch/")) {
        return;
      }
      window.postMessage(
        {
          source: FAVORITES_MESSAGE_SOURCE,
          url: String(url),
          body: typeof body === "string" ? body : null
        },
        "*"
      );
    };

    const emitAffixViewer = (url, body) => {
      if (!runtime.lastPayload.affixViewerEnabled || !url || !String(url).includes("/api/trade2/fetch/")) {
        return;
      }
      window.postMessage(
        {
          source: AFFIX_VIEWER_MESSAGE_SOURCE,
          url: String(url),
          body: typeof body === "string" ? body : null
        },
        "*"
      );
    };

    const emit = (url, body, searchUrl) => {
      runtime.lastAffixViewerFetch = { url: String(url), body: typeof body === "string" ? body : null, searchUrl };
      emitCurrencyUpdate(url, body, searchUrl);
      emitPobCopy(url, body);
      emitFavorites(url, body);
      emitAffixViewer(url, body);
    };

    const originalFetch = window.fetch;
    if (typeof originalFetch === "function") {
      window.fetch = function (...args) {
        let targetUrl = null;
        try {
          const target =
            typeof Request !== "undefined" && args[0] instanceof Request ? args[0].url : args[0];
          targetUrl = String(target);
        } catch (error) {
          targetUrl = null;
        }

        const searchUrl = window.location?.href || null;
        const requestBody = typeof args[1]?.body === "string" ? args[1].body : null;
        const responsePromise = originalFetch.apply(this, args);
        if (targetUrl?.includes("/api/trade2/search/")) {
          responsePromise
            .then((response) => response.clone().text())
            .then((body) => emitLinkSearchSnapshot(targetUrl, requestBody, body))
            .catch(() => {});
        }
        if (
          targetUrl?.includes("/api/trade2/fetch/") &&
          (
            runtime.lastPayload.pobCopyEnabled ||
            runtime.lastPayload.favoritesEnabled ||
            runtime.lastPayload.affixViewerEnabled ||
            runtime.lastPayload.currencyConversionEnabled
          )
        ) {
          responsePromise
            .then((response) => response.clone().text())
            .then((body) => emit(targetUrl, body, searchUrl))
            .catch(() => {});
        }
        return responsePromise;
      };
    }

    if (typeof XMLHttpRequest !== "undefined") {
      const originalOpen = XMLHttpRequest.prototype.open;
      const originalSend = XMLHttpRequest.prototype.send;
      XMLHttpRequest.prototype.open = function (method, url, ...rest) {
        this.__poe2MarketwrightPobUrl =
          typeof url === "string" && url.includes("/api/trade2/fetch/") ? url : null;
        this.__poe2MarketwrightTradeSearchUrl = this.__poe2MarketwrightPobUrl ? window.location?.href || null : null;
        this.__poe2MarketwrightLinkSearchUrl =
          typeof url === "string" && url.includes("/api/trade2/search/") ? url : null;
        return originalOpen.call(this, method, url, ...rest);
      };
      XMLHttpRequest.prototype.send = function (...args) {
        this.__poe2MarketwrightLinkSearchBody = typeof args[0] === "string" ? args[0] : null;
        if (this.__poe2MarketwrightLinkSearchUrl) {
          this.addEventListener(
            "load",
            () => {
              try {
                const body = this.responseType === "json" ? JSON.stringify(this.response) : this.responseText;
                emitLinkSearchSnapshot(this.__poe2MarketwrightLinkSearchUrl, this.__poe2MarketwrightLinkSearchBody, body);
              } catch (error) {
                // Ignore inaccessible XHR responses.
              }
            },
            { once: true }
          );
        }
        if (this.__poe2MarketwrightPobUrl) {
          this.addEventListener(
            "load",
            () => {
              let body = null;
              if (
                runtime.lastPayload.pobCopyEnabled ||
                runtime.lastPayload.favoritesEnabled ||
                runtime.lastPayload.affixViewerEnabled ||
                runtime.lastPayload.currencyConversionEnabled
              ) {
                try {
                  if (this.responseType === "" || this.responseType === "text") {
                    body = this.responseText;
                  } else if (this.responseType === "json") {
                    body = JSON.stringify(this.response);
                  }
                } catch (error) {
                  body = null;
                }
              }
              emit(this.__poe2MarketwrightPobUrl, body, this.__poe2MarketwrightTradeSearchUrl);
            },
            { once: true }
          );
        }
        return originalSend.apply(this, args);
      };
    }
  }

  function emitSearchSnapshot(payload) {
    cacheSearchSnapshot(payload);
    window.postMessage(
      {
        source: SOURCE,
        type: SEARCH_SNAPSHOT_TYPE,
        payload
      },
      "*"
    );
  }

  function cacheSearchSnapshot(payload) {
    try {
      window.sessionStorage?.setItem(SEARCH_SNAPSHOT_STORAGE_KEY, JSON.stringify(payload));
    } catch (error) {
      // Storage is optional; live search capture remains available in this document.
    }
  }

  function restoreCurrentSearchSnapshot() {
    if (!runtime.lastPayload.favoritesEnabled) {
      return;
    }
    const current = getCurrentSearchLocation();
    if (!current) {
      return;
    }
    try {
      const cached = JSON.parse(window.sessionStorage?.getItem(SEARCH_SNAPSHOT_STORAGE_KEY) || "null");
      if (
        cached?.league === current.league &&
        cached?.queryId === current.queryId &&
        cached?.query &&
        typeof cached.query === "object"
      ) {
        emitSearchSnapshot(cached);
      }
    } catch (error) {
      // A malformed or unavailable session cache must not affect Trade.
    }
  }

  function getCurrentSearchLocation() {
    const match = String(window.location?.pathname || "").match(/^\/trade2\/search\/poe2\/([^/]+)\/([^/]+)\/?$/i);
    if (!match) {
      return null;
    }
    try {
      const league = decodeURIComponent(match[1]).trim();
      const queryId = decodeURIComponent(match[2]).trim();
      return league && queryId ? { league, queryId } : null;
    } catch (error) {
      return null;
    }
  }

  function cloneKnownStats(knownStats) {
    return knownStats.map((group) => ({
      ...group,
      entries: Array.isArray(group.entries) ? group.entries.slice() : []
    }));
  }

  function applyKnownStatsFilter() {
    if (!runtime.app && !captureTradeApp()) {
      return;
    }

    const staticData = runtime.app.$data.static_;
    const payload = runtime.lastPayload || {};
    const allowedIds = new Set(payload.allowedStatIds || []);
    const allowedKeys = buildAllowedKeys(payload.allowedKeys || [], allowedIds);
    const shouldFilter = Boolean(payload.enabled && (allowedKeys.size > 0 || allowedIds.size > 0));
    const stats = {
      total: 0,
      kept: 0,
      hidden: 0,
      skipped: false
    };

    const nextKnownStats = runtime.originalKnownStats.map((group) => {
      const entries = Array.isArray(group.entries) ? group.entries : [];
      if (!shouldFilter || !isFilterableStatGroup(group.id)) {
        return {
          ...group,
          entries: entries.slice()
        };
      }

      const filteredEntries = entries.filter((entry) => {
        stats.total += 1;
        const id = String(entry?.id || "");
        const key = normalizeStatKey(entry?.text || entry?.type || "");
        const pseudo = isPseudoStatGroup(group.id) || isPseudoStatId(id);
        const keep =
          (id && allowedIds.has(id)) ||
          (key && allowedKeys.has(key)) ||
          (pseudo &&
            (isAlwaysVisiblePseudoStat(id, [entry?.text, entry?.type, key]) ||
              isPseudoStatRelatedToAllowed([id, key], allowedKeys)));
        if (keep) {
          stats.kept += 1;
          return true;
        }
        stats.hidden += 1;
        return false;
      });

      return {
        ...group,
        entries: filteredEntries
      };
    });

    if (shouldFilter && stats.total > 0 && stats.kept === 0) {
      replaceKnownStats(staticData, cloneKnownStats(runtime.originalKnownStats));
      runtime.lastFilterStats = {
        ...stats,
        hidden: 0,
        skipped: true
      };
      return;
    }

    replaceKnownStats(staticData, nextKnownStats);
    runtime.lastFilterStats = stats;
  }

  function replaceKnownStats(staticData, nextKnownStats) {
    if (Array.isArray(staticData.knownStats) && typeof staticData.knownStats.splice === "function") {
      staticData.knownStats.splice(0, staticData.knownStats.length, ...nextKnownStats);
      return;
    }

    staticData.knownStats = nextKnownStats;
  }

  function buildAllowedKeys(payloadKeys, allowedIds) {
    const allowedKeys = new Set(payloadKeys);
    if (!allowedIds.size || !runtime.originalKnownStats) {
      return allowedKeys;
    }

    for (const group of runtime.originalKnownStats) {
      for (const entry of Array.isArray(group.entries) ? group.entries : []) {
        if (!allowedIds.has(String(entry?.id || ""))) {
          continue;
        }
        const key = normalizeStatKey(entry?.text || entry?.type || "");
        if (key) {
          allowedKeys.add(key);
        }
      }
    }

    return allowedKeys;
  }

  function isFilterableStatGroup(groupId) {
    const normalized = String(groupId || "").toLowerCase();
    return FILTERABLE_STAT_GROUPS.has(normalized);
  }

  function isPseudoStatGroup(groupId) {
    return String(groupId || "").toLowerCase() === PSEUDO_STAT_GROUP_ID;
  }

  function isPseudoStatId(statId) {
    return /^pseudo\./i.test(String(statId || ""));
  }

  function isAlwaysVisiblePseudoStat(statId, values) {
    if (ALWAYS_VISIBLE_PSEUDO_STAT_ID_RE.test(String(statId || ""))) {
      return true;
    }

    return values.some(hasAlwaysVisiblePseudoStatText);
  }

  function hasAlwaysVisiblePseudoStatText(text) {
    const raw = String(text || "").replace(/\u00a0/g, " ");
    const normalized = raw
      .replace(/^pseudo\s*[:：-]?\s*/i, "")
      .replace(NUMBER_RE, "#")
      .replace(/\s+/g, " ")
      .trim();
    const zhNormalized = normalized.replace(/\s+/g, "");
    return (
      ALWAYS_VISIBLE_PSEUDO_STAT_TEXT_RE.test(normalized) ||
      ALWAYS_VISIBLE_PSEUDO_STAT_ZH_TEXT_RE.test(normalized) ||
      ALWAYS_VISIBLE_PSEUDO_STAT_ZH_TEXT_RE.test(zhNormalized)
    );
  }

  function isPseudoStatRelatedToAllowed(pseudoValues, allowedKeys) {
    const pseudoTokenSets = buildStatRelevanceTokenSets(pseudoValues);
    if (!pseudoTokenSets.length) {
      return false;
    }

    for (const allowedKey of allowedKeys) {
      const allowedTokens = buildStatRelevanceTokens(allowedKey);
      if (!allowedTokens.size) {
        continue;
      }

      for (const pseudoTokens of pseudoTokenSets) {
        if (areStatRelevanceTokensRelated(pseudoTokens, allowedTokens)) {
          return true;
        }
      }
    }

    return false;
  }

  function buildStatRelevanceTokenSets(values) {
    const tokenSets = [];
    for (const value of values) {
      const tokens = buildStatRelevanceTokens(value);
      if (tokens.size && !tokenSets.some((existing) => areSetsEqual(existing, tokens))) {
        tokenSets.push(tokens);
      }
    }
    return tokenSets;
  }

  function buildStatRelevanceTokens(value) {
    const tokens = String(value || "")
      .replace(/^pseudo\.(?:pseudo_)?/i, " ")
      .replace(/[_./-]+/g, " ")
      .toLowerCase()
      .replace(/\u00a0/g, " ")
      .replace(/[^a-z0-9]+/g, " ")
      .split(/\s+/)
      .map(normalizeRelevanceToken)
      .filter((token) => token && !PSEUDO_STAT_RELEVANCE_IGNORED_TOKENS.has(token));

    return new Set(tokens);
  }

  function normalizeRelevanceToken(token) {
    if (token === "attributes") {
      return "attribute";
    }
    if (token === "resistances") {
      return "resistance";
    }
    if (token.endsWith("ies") && token.length > 3) {
      return `${token.slice(0, -3)}y`;
    }
    if (token.endsWith("s") && token.length > 3 && token !== "chaos") {
      return token.slice(0, -1);
    }
    return token;
  }

  function areStatRelevanceTokensRelated(pseudoTokens, allowedTokens) {
    return (
      areSetsEqual(pseudoTokens, allowedTokens) ||
      isAttributeRelevanceMatch(pseudoTokens, allowedTokens) ||
      isResistanceRelevanceMatch(pseudoTokens, allowedTokens)
    );
  }

  function isAttributeRelevanceMatch(leftTokens, rightTokens) {
    if (!isSetLimitedTo(leftTokens, ATTRIBUTE_RELEVANCE_TOKENS)) {
      return false;
    }
    if (!isSetLimitedTo(rightTokens, ATTRIBUTE_RELEVANCE_TOKENS)) {
      return false;
    }
    return hasSpecificAttribute(leftTokens) && hasSpecificAttribute(rightTokens) && setsIntersect(leftTokens, rightTokens);
  }

  function hasSpecificAttribute(tokens) {
    return tokens.has("attribute") || setsIntersect(tokens, BASIC_ATTRIBUTE_RELEVANCE_TOKENS);
  }

  function isResistanceRelevanceMatch(leftTokens, rightTokens) {
    if (!leftTokens.has("resistance") || !rightTokens.has("resistance")) {
      return false;
    }
    if (!isSetLimitedTo(leftTokens, RESISTANCE_RELEVANCE_TOKENS)) {
      return false;
    }
    if (!isSetLimitedTo(rightTokens, RESISTANCE_RELEVANCE_TOKENS)) {
      return false;
    }
    return (
      leftTokens.size === 1 ||
      rightTokens.size === 1 ||
      setsIntersect(leftTokens, rightTokens) ||
      (leftTokens.has("elemental") && setsIntersect(rightTokens, ELEMENTAL_RELEVANCE_TOKENS)) ||
      (rightTokens.has("elemental") && setsIntersect(leftTokens, ELEMENTAL_RELEVANCE_TOKENS))
    );
  }

  function areSetsEqual(leftTokens, rightTokens) {
    return leftTokens.size === rightTokens.size && isSetSubset(leftTokens, rightTokens);
  }

  function isSetSubset(leftTokens, rightTokens) {
    for (const token of leftTokens) {
      if (!rightTokens.has(token)) {
        return false;
      }
    }
    return true;
  }

  function isSetLimitedTo(tokens, allowedTokens) {
    for (const token of tokens) {
      if (!allowedTokens.has(token)) {
        return false;
      }
    }
    return true;
  }

  function setsIntersect(leftTokens, rightTokens) {
    for (const token of leftTokens) {
      if (rightTokens.has(token)) {
        return true;
      }
    }
    return false;
  }

  function notifyReady() {
    window.postMessage(
      {
        source: SOURCE,
        type: READY_TYPE
      },
      "*"
    );
  }

  function watchTradeSelection(app) {
    if (app === runtime.selectionWatchApp) {
      return;
    }
    runtime.stopSelectionWatch?.();
    runtime.selectionWatchApp = app;
    runtime.stopSelectionWatch = app.$watch?.(() => JSON.stringify(getTradeSelection()), notifyState);
  }

  function getTradeSelection() {
    if (!runtime.selectionWatchApp) {
      return null;
    }
    const query = runtime.selectionWatchApp.query || {};
    // Vue may wrap selected options in reactive proxies. Send only their query values.
    const value = (field) => typeof field === "string" ? field : field?.option || "";
    return {
      name: value(query.name),
      type: value(query.type),
      category: query.filters?.type_filters?.filters?.category?.option || ""
    };
  }

  function notifyState() {
    window.postMessage(
      {
        source: SOURCE,
        type: STATE_TYPE,
        payload: {
          filterStats: runtime.lastFilterStats,
          selection: getTradeSelection()
        }
      },
      "*"
    );
  }

  function normalizeStatKey(text) {
    return String(text)
      .replace(/\u00a0/g, " ")
      .replace(/\n+/g, " ")
      .replace(/[−–—]/g, "-")
      .replace(/\([^)]*local[^)]*\)/gi, " ")
      .replace(/\[[^\]]+\]/g, " ")
      .replace(NUMBER_RE, "#")
      .replace(/\(\s*#\s*-\s*#\s*\)/g, "#")
      .replace(/#\s*-\s*#/g, "#")
      .replace(/\+#/g, "#")
      .replace(/\(#\)/g, "#")
      .replace(/\(##\)/g, "#")
      .replace(/##/g, "#")
      .replace(/\s+/g, " ")
      .trim()
      .toLowerCase();
  }
})();
