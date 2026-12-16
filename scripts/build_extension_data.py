#!/usr/bin/env python3

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin

from curl_cffi.requests.exceptions import RequestException

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from poe2_client_data import (
    MAGIC_NAME_GENERATIONS, ClientDataError, ClientItemNames, load_client_item_names, magic_name_translations,
)
from poe2_scraper import (
    SHIELD_PAGE_SLUGS, build_async_client, extract_modsview_payload, fetch_and_parse_page, fetch_text, flatten_affixes,
    page_slug_from_url, strip_html,
)
from season_localization import (
    LOCALES,
    complete_item_translations,
    complete_stat_translations,
    convert_to_traditional,
    has_reusable_stat_translation,
    has_translation,
    load_stat_translations,
    simplified_trade_catalog,
)


NUMBER_RE = re.compile(r"([-+]?\d+(?:\.\d+)?)")
WHITESPACE_RE = re.compile(r"\s+")
HTML_BREAK_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
HTML_TAG_RE = re.compile(r"<[^>]+>")
ROLLABLE_RANGE_RE = re.compile(
    r"([+-]?\d+(?:\.\d+)?)\s*(?:-|\u2013|\u2014|to)\s*([+-]?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
TIER_SOURCE_RE = re.compile(r"^(.*?)(\d+)(?:_+)?$")
HTML_TITLE_RE = re.compile(r"<title\b[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.DOTALL)
GRANTED_SKILL_RE = re.compile(r"\bGrants\s+Skill:\s*(?:Level\s+(?:#|\d+)\s*)?(.+?)\s*$", re.IGNORECASE)
TRADE_STATS_URL = "https://www.pathofexile.com/api/trade2/data/stats"
TRADE_ITEMS_URL = "https://www.pathofexile.com/api/trade2/data/items"
TRADE_STATS_ZH_CN_URL = "https://poe.game.qq.com/api/trade2/data/stats"
TRADE_STATS_ZH_TW_URL = "https://pathofexile.tw/api/trade2/data/stats"
TRADE_ITEMS_ZH_CN_URL = "https://poe.game.qq.com/api/trade2/data/items"
TRADE_ITEMS_ZH_TW_URL = "https://pathofexile.tw/api/trade2/data/items"
TRADE_STATIC_URL = "https://www.pathofexile.com/api/trade2/data/static"
TRADE_STATIC_ZH_CN_URL = "https://poe.game.qq.com/api/trade2/data/static"
TRADE_STATIC_ZH_TW_URL = "https://pathofexile.tw/api/trade2/data/static"
TRADE_FILTERS_URL = "https://www.pathofexile.com/api/trade2/data/filters"
TRADE_FILTERS_ZH_CN_URL = "https://poe.game.qq.com/api/trade2/data/filters"
TRADE_FILTERS_ZH_TW_URL = "https://pathofexile.tw/api/trade2/data/filters"
TRADE_LEAGUES_URL = "https://www.pathofexile.com/api/trade2/data/leagues"
TRADE_LEAGUES_ZH_CN_URL = "https://poe.game.qq.com/api/trade2/data/leagues"
TRADE_LEAGUES_ZH_TW_URL = "https://pathofexile.tw/api/trade2/data/leagues"
POE2DB_ITEM_ROOT_URL = "https://poe2db.tw/us/"
DEFAULT_POE2DB_BATCH_SIZE = 10
DEFAULT_POE2DB_BATCH_DELAY_SECONDS = 5.0
UNIQUE_ITEM_PAGE_CACHE_VERSION = 1
UNIQUE_ITEM_MOD_TEXTS_CACHE_VERSION = 2
PASSIVE_SKILL_PAGE_CACHE_VERSION = 3
TRADE_ITEM_LOCALIZATION_PAGE_SLUGS = (
    "Stackable_Currency",
    "Augment",
    "Omen",
    "Incubators",
    "Liquid_Emotions",
    "Essence",
    "Splinter",
    "Catalysts",
    "Map_Fragments",
    "Inscribed_Ultimatum",
    "Trial_Coins",
    "Pinnacle_Keys",
    "Jewels",
    "Vault_Keys",
    "Relics",
    "Strongbox",
    "Life_Flasks",
    "Mana_Flasks",
    "Charms",
    "Gem",
    "Skill_Gems",
    "Support_Gems",
    "Meta_Skill_Gem",
    "Spirit_Gems",
    "Lineage_Supports",
    "Cultivated",
    "Waystones",
    "Hideout",
    "Hideout_Doodads",
    "Quest",
    "Tablet",
    "Conquerors_of_Wraeclast",
)
# Keystone pages provide verified localized titles for passive stat entries the
# regional Trade APIs still leave in English.
TRADE_STAT_LOCALIZATION_PAGE_SLUGS = ("Keystone",)
# These pages expose localized modifier text associated with stable game-data
# paths. They supplement only Trade stat IDs that both regional APIs leave in
# English.
POPUP_EFFECT_PAGES = ("Runes", "Soul_Core", "Charms", "Expedition_Logbook")
TRADE_STAT_LOCALIZATION_MOD_PAGE_SLUGS = (*POPUP_EFFECT_PAGES, "One_Hand_Axes", "Flails")
TRADE_ITEM_PREFIX_LOCALIZATIONS = {
    "Runeforged ": {"zh_CN": "符文", "zh_TW": "符鍛"},
}
# The regional Trade APIs leave these labels in English. The page slugs are
# stable PoE2DB concepts, while the localized title remains source data.
TRADE_FILTER_LOCALIZATION_PAGE_SLUGS = {
    "map_magic_monsters": "Monster_Effectiveness",
    "map_rare_monsters": "Monster_Rarity",
}
# The official category option ID is the stable identity. Its PoE2DB page uses
# a plural English title, so title-text equality is intentionally not used.
TRADE_CATEGORY_LOCALIZATION_PAGE_SLUGS = {
    "flask.charm": "Charms",
    "armour.shield": "Shields",
    "armour.towershield": "Tower_Shields",
    "armour.targe": "Targes",
    "armour.crestshield": "Crest_Shields",
}
# The official Taiwan sale-type option includes punctuation intended for a
# field label. The option's stable API identity must render as a plain value.
TRADE_FILTER_TEXT_OVERRIDES = {
    "group=trade_filters/filter=sale_type/option=priced_with_info/text": {"zh_TW": "標價"},
}
# International Trade lists the current event league first. China/Taiwan may lag
# and omit it, so these labels stay verified rather than position-guessed.
TRADE_LEAGUE_TEXT_OVERRIDES = {
    "Forbidden Rites": {"zh_CN": "禁忌仪式", "zh_TW": "禁斷儀式"},
    "HC Forbidden Rites": {"zh_CN": "禁忌仪式（专家）", "zh_TW": "禁斷儀式 專家模式"},
    # https://poe2.qq.com/cp/a20261113guide/
    "Conquerors of Wraeclast": {"zh_CN": "瓦尔克拉斯征服者"},
    "HC Conquerors of Wraeclast": {"zh_CN": "瓦尔克拉斯征服者（专家）"},
}
# Trade filter labels differ from the effective item-popup text. Use the
# property labels verified against ClientStrings and localized PoE2DB item
# cards, including the faction-qualified classes shown on those cards.
TRADE_ITEM_TOOLTIP_TERM_LOCALIZATIONS = {
    "Buff": {"en": "Buff", "zh_CN": "增益", "zh_TW": "增益效果"},
    "Persistent": {"en": "Persistent", "zh_CN": "永久性", "zh_TW": "持續"},
    "Quality": {"en": "Quality", "zh_CN": "品质", "zh_TW": "品質"},
    "Reservation": {"en": "Reservation", "zh_CN": "保留", "zh_TW": "保留"},
    "Requires": {"en": "Requires", "zh_CN": "需求", "zh_TW": "需求"},
    "Dex": {"en": "Dex", "zh_CN": "敏捷", "zh_TW": "敏捷"},
    "Int": {"en": "Int", "zh_CN": "智慧", "zh_TW": "智慧"},
    "Physical Damage": {"en": "Physical Damage", "zh_CN": "物理伤害", "zh_TW": "物理傷害"},
    "Elemental Damage": {"en": "Elemental Damage", "zh_CN": "元素伤害", "zh_TW": "元素傷害"},
    "Fire Damage": {"en": "Fire Damage", "zh_CN": "火焰伤害", "zh_TW": "火焰傷害"},
    "Cold Damage": {"en": "Cold Damage", "zh_CN": "冰霜伤害", "zh_TW": "冰冷傷害"},
    "Lightning Damage": {"en": "Lightning Damage", "zh_CN": "闪电伤害", "zh_TW": "閃電傷害"},
    "Chaos Damage": {"en": "Chaos Damage", "zh_CN": "混沌伤害", "zh_TW": "混沌傷害"},
    "Critical Hit Chance": {"en": "Critical Hit Chance", "zh_CN": "暴击率", "zh_TW": "暴擊率"},
    "Evasion Rating": {"en": "Evasion Rating", "zh_CN": "闪避值", "zh_TW": "閃避值"},
    "Block chance": {"en": "Block chance", "zh_CN": "格挡几率", "zh_TW": "格擋機率"},
    "Ezomyte Buckler": {"en": "Ezomyte Buckler", "zh_CN": "艾兹麦 轻盾", "zh_TW": "艾茲麥輕盾"},
    "Ezomyte One Hand Mace": {"en": "Ezomyte One Hand Mace", "zh_CN": "艾兹麦 单手锤", "zh_TW": "艾茲麥單手錘"},
    "Ezomyte Two Hand Mace": {"en": "Ezomyte Two Hand Mace", "zh_CN": "艾兹麦 双手锤", "zh_TW": "艾茲麥雙手錘"},
    "Ezomyte Quarterstaff": {"en": "Ezomyte Quarterstaff", "zh_CN": "艾兹麦 节杖", "zh_TW": "艾茲麥細杖"},
}
# Property labels and units on individual PoE2DB gem cards are absent from
# the Gem catalogue. Keep them scoped to gems (Ward and Mana are cost units).
GEM_PROPERTY_LOCALIZATIONS = {
    "Cost": {"zh_CN": "消耗", "zh_TW": "消耗"},
    "Cast Time": {"zh_CN": "施放时间", "zh_TW": "施放時間"},
    "Cooldown Time": {"zh_CN": "冷却时间", "zh_TW": "冷卻時間"},
    "Added Attack Time": {"zh_CN": "附加攻击时间", "zh_TW": "附加攻擊時間"},
    "Attack Damage": {"zh_CN": "攻击伤害", "zh_TW": "攻擊傷害"},
    "Projectile Speed": {"zh_CN": "投射物速度", "zh_TW": "投射物速度"},
    "Cost Multiplier": {"zh_CN": "消耗倍率", "zh_TW": "消耗加成"},
    "Support Requirements": {"zh_CN": "辅助宝石需求", "zh_TW": "輔助需求"},
    "Category": {"zh_CN": "类别", "zh_TW": "類別"},
    "Tier": {"zh_CN": "等阶", "zh_TW": "階級"},
    "Str": {"zh_CN": "力量", "zh_TW": "力量"},
    "Ward": {"zh_CN": "点结界", "zh_TW": "保護"},
    "Mana": {"zh_CN": "点魔力", "zh_TW": "魔力"},
}
TRADE_STAT_WILDCARD_PLACEHOLDERS = {
    "azmeri spirit",
    "mages legacy",
    "passive skill",
}
POE2DB_REDUNDANT_PASSIVE_SKILL_RE = re.compile(
    r"\bpassives in radius of passive skills?\s+(?=can be allocated\b)",
    re.IGNORECASE,
)
POE2DB_PASSIVE_SKILL_RE = re.compile(r"\bpassive skills?\b", re.IGNORECASE)
POE2DB_MAGES_LEGACY_RE = re.compile(r"\bLegacy of Mages Legacy\b", re.IGNORECASE)
POE2DB_RANDOM_KEYSTONE_PASSIVE_SKILL_RE = re.compile(
    r"^random # keystone passive skills?(?: \[#,#\])?$",
    re.IGNORECASE,
)
HTML_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
PLURAL_NORMALIZATION_STOP_WORDS = {
    "as",
    "chaos",
    "has",
    "is",
    "less",
    "loss",
    "this",
}

WEAPON_PAGE_SLUGS = [
    "Claws",
    "Daggers",
    "Wands",
    "One_Hand_Swords",
    "One_Hand_Axes",
    "One_Hand_Maces",
    "Sceptres",
    "Spears",
    "Flails",
    "Bows",
    "Staves",
    "Two_Hand_Swords",
    "Two_Hand_Axes",
    "Two_Hand_Maces",
    "Quarterstaves",
    "Crossbows",
    "Traps",
    "Talismans",
]
ACCESSORY_PAGE_SLUGS = ["Amulets", "Rings", "Belts"]
GLOVE_PAGE_SLUGS = [
    "Gloves_str",
    "Gloves_dex",
    "Gloves_int",
    "Gloves_str_dex",
    "Gloves_str_int",
    "Gloves_dex_int",
]
BOOT_PAGE_SLUGS = [
    "Boots_str",
    "Boots_dex",
    "Boots_int",
    "Boots_str_dex",
    "Boots_str_int",
    "Boots_dex_int",
]
BODY_ARMOUR_PAGE_SLUGS = [
    "Body_Armours_str",
    "Body_Armours_dex",
    "Body_Armours_int",
    "Body_Armours_str_dex",
    "Body_Armours_str_int",
    "Body_Armours_dex_int",
    "Body_Armours_str_dex_int",
]
HELMET_PAGE_SLUGS = [
    "Helmets_str",
    "Helmets_dex",
    "Helmets_int",
    "Helmets_str_dex",
    "Helmets_str_int",
    "Helmets_dex_int",
]
OFF_HAND_PAGE_SLUGS = ["Quivers", *SHIELD_PAGE_SLUGS, "Bucklers", "Foci"]
ARMOUR_PAGE_SLUGS = [
    *GLOVE_PAGE_SLUGS,
    *BOOT_PAGE_SLUGS,
    *BODY_ARMOUR_PAGE_SLUGS,
    *HELMET_PAGE_SLUGS,
    *OFF_HAND_PAGE_SLUGS,
]
JEWEL_PAGE_SLUGS = [
    "Ruby",
    "Emerald",
    "Sapphire",
    "Diamond",
    "Time-Lost_Ruby",
    "Time-Lost_Emerald",
    "Time-Lost_Sapphire",
    "Time-Lost_Diamond",
]
FLASK_PAGE_SLUGS = ["Life_Flasks", "Mana_Flasks", "Charms"]
RELIC_PAGE_SLUGS = [
    "Relics",
    "Urn_Relic",
    "Amphora_Relic",
    "Vase_Relic",
    "Seal_Relic",
    "Coffer_Relic",
    "Tapestry_Relic",
    "Incense_Relic",
]
WAYSTONE_PAGE_SLUGS = [
    "Waystones_low_tier",
    "Waystones_mid_tier",
    "Waystones_top_tier",
]
EXTRA_PAGE_ITEM_NAMES = {
    "Waystones_low_tier": [f"Waystone (Tier {tier})" for tier in range(1, 6)],
    "Waystones_mid_tier": [f"Waystone (Tier {tier})" for tier in range(6, 11)],
    "Waystones_top_tier": [f"Waystone (Tier {tier})" for tier in range(11, 17)],
}
EXTRA_PAGE_ALLOWED_TRADE_STAT_TEXTS = {
    "Charms": [
        "#% increased Duration (Charm)",
        "#% increased Charm Effect Duration",
        "#% increased Charm Charges gained",
        "#% reduced Charm Charges used",
        "Charms gain # charge per Second",
    ],
}
# Trade renamed these modifier texts; the PoE2DB source path remains stable.
POE2DB_TABLET_FAMILY_TRADE_STAT_IDS = {
    "MapAdditionalShrine": ["explicit.stat_1468737867", "explicit.stat_2017682521"],
    "MapAdditionalStrongbox": ["explicit.stat_2017682521", "explicit.stat_3240183538"],
    "MapAdditionalEssence": ["explicit.stat_395808938"],
    "MapAdditionalChests": ["explicit.stat_231864447"],
    "MapAdditionalStoneCircle": ["explicit.stat_2839545956"],
    "BreachAdditionalRares": ["explicit.stat_3762913035"],
    "DeliriumFogPersistence": ["explicit.stat_3350944114"],
    "RitualRerollCostIncrease": ["explicit.stat_2282052746"],
    "RitualDeferCostIncrease": ["explicit.stat_1345835998"],
    "RitualAdditionalReroll": ["explicit.stat_120737942"],
    "MapBossAdditionalShrine": ["explicit.stat_3042527515"],
    "MapBossAdditionalEssence": ["explicit.stat_2162684861"],
}
POE2DB_TABLET_SOURCE_TRADE_STAT_IDS = {
    "Data\\Mods\\TowerAdditionalShrine1": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["MapAdditionalShrine"],
    "Data\\Mods\\TowerAdditionalStrongbox1": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["MapAdditionalStrongbox"],
    "Data\\Mods\\TowerAdditionalEssence1": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["MapAdditionalEssence"],
    "Data\\Mods\\TowerRareChestCount1": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["MapAdditionalChests"],
    "Data\\Mods\\TowerAdditionalStoneCircle": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["MapAdditionalStoneCircle"],
    "Data\\Mods\\TowerBreachAdditionalRares": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["BreachAdditionalRares"],
    "Data\\Mods\\TowerDeliriumFogPersistence": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["DeliriumFogPersistence"],
    "Data\\Mods\\TowerRitualRerollCostIncrease": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["RitualRerollCostIncrease"],
    "Data\\Mods\\TowerRitualDeferCostIncrease": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["RitualDeferCostIncrease"],
    "Data\\Mods\\TowerRitualAdditionalReroll": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["RitualAdditionalReroll"],
    "Data\\Mods\\TowerMapBossAdditionalShrine": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["MapBossAdditionalShrine"],
    "Data\\Mods\\TowerMapBossAdditionalEssence": POE2DB_TABLET_FAMILY_TRADE_STAT_IDS["MapBossAdditionalEssence"],
    **POE2DB_TABLET_FAMILY_TRADE_STAT_IDS,
}
EXACT_ITEM_CATEGORY_SPECS = {
    "Expedition_Logbook": {
        "label": "Expedition Logbook",
        "itemNames": ["Expedition Logbook"],
    },
}
EXACT_TRADE_ITEM_SELECTIONS = {
    item_name.lower(): {"kind": "page", "id": category_id}
    for category_id, spec in EXACT_ITEM_CATEGORY_SPECS.items()
    for item_name in spec["itemNames"]
}
TABLET_PAGE_SLUGS = [
    "Breach_Tablet",
    "Expedition_Tablet",
    "Delirium_Tablet",
    "Ritual_Tablet",
    "Irradiated_Tablet",
    "Overseer_Tablet",
    "Abyss_Tablet",
    "Temple_Tablet",
]
POE2DB_ITEM_NAME_FALLBACK_EXCLUDED_PAGE_SLUGS = {
    *WAYSTONE_PAGE_SLUGS,
    *TABLET_PAGE_SLUGS,
    "Inscribed_Ultimatum",
}

LOGICAL_CATEGORY_SPECS = {
    "Weapons": {
        "label": "Weapons",
        "aliases": ["Weapons", "Weapon"],
        "page_slugs": WEAPON_PAGE_SLUGS,
    },
    "One Handed Weapons": {
        "label": "One Handed Weapons",
        "aliases": ["One Handed Weapons", "One Hand Weapons"],
        "page_slugs": WEAPON_PAGE_SLUGS[:9],
    },
    "Two Handed Weapons": {
        "label": "Two Handed Weapons",
        "aliases": ["Two Handed Weapons", "Two Hand Weapons"],
        "page_slugs": WEAPON_PAGE_SLUGS[9:],
    },
    "Accessories": {
        "label": "Accessories",
        "aliases": ["Accessories", "Accessory"],
        "page_slugs": ACCESSORY_PAGE_SLUGS,
    },
    "Jewellery": {
        "label": "Jewellery",
        "aliases": ["Jewellery", "Jewelry"],
        "page_slugs": ["Amulets", "Rings"],
    },
    "Armour": {
        "label": "Armour",
        "aliases": ["Armour", "Armor"],
        "page_slugs": ARMOUR_PAGE_SLUGS,
    },
    "Gloves": {
        "label": "Gloves",
        "aliases": ["Gloves", "Glove"],
        "page_slugs": GLOVE_PAGE_SLUGS,
    },
    "Boots": {
        "label": "Boots",
        "aliases": ["Boots", "Boot"],
        "page_slugs": BOOT_PAGE_SLUGS,
    },
    "Body Armours": {
        "label": "Body Armours",
        "aliases": ["Body Armours", "Body Armour", "Body Armors", "Body Armor"],
        "page_slugs": BODY_ARMOUR_PAGE_SLUGS,
    },
    "Helmets": {
        "label": "Helmets",
        "aliases": ["Helmets", "Helmet"],
        "page_slugs": HELMET_PAGE_SLUGS,
    },
    "Off-hand": {
        "label": "Off-hand",
        "aliases": ["Off-hand", "Offhand", "Off Hand"],
        "page_slugs": OFF_HAND_PAGE_SLUGS,
    },
    "Shields": {
        "label": "Shields",
        "aliases": ["Shields", "Shield"],
        "page_slugs": SHIELD_PAGE_SLUGS,
    },
    "Jewels": {
        "label": "Jewels",
        "aliases": ["Jewels", "Jewel"],
        "page_slugs": JEWEL_PAGE_SLUGS,
    },
    "Flasks": {
        "label": "Flasks",
        "aliases": ["Flasks", "Flask"],
        "page_slugs": FLASK_PAGE_SLUGS,
    },
    "Relics": {
        "label": "Relics",
        "aliases": ["Relics", "Relic"],
        "page_slugs": RELIC_PAGE_SLUGS,
    },
    "Tablets": {
        "label": "Tablets",
        "aliases": ["Tablets", "Tablet"],
        "page_slugs": TABLET_PAGE_SLUGS,
    },
    "Waystones": {
        "label": "Waystones",
        "aliases": ["Waystones", "Waystone", "Maps", "Map"],
        "page_slugs": WAYSTONE_PAGE_SLUGS,
    },
    "Strongboxes": {
        "label": "Strongboxes",
        "aliases": ["Strongboxes", "Strongbox"],
        "page_slugs": ["Strongbox"],
    },
    "Ultimatums": {
        "label": "Ultimatums",
        "aliases": ["Ultimatums", "Ultimatum", "Inscribed Ultimatum"],
        "page_slugs": ["Inscribed_Ultimatum"],
    },
    "Sanctum": {
        "label": "Sanctum",
        "aliases": ["Sanctum"],
        "page_slugs": RELIC_PAGE_SLUGS,
    },
    "Maps": {
        "label": "Maps",
        "aliases": ["Maps", "Map"],
        "page_slugs": [*WAYSTONE_PAGE_SLUGS, *TABLET_PAGE_SLUGS],
    },
}
TRADE_ITEM_GROUP_TO_LOGICAL_CATEGORY = {
    "accessory": "Accessories",
    "armour": "Armour",
    "flask": "Flasks",
    "jewel": "Jewels",
    "map": "Maps",
    "sanctum": "Sanctum",
    "weapon": "Weapons",
}
TRADE_ITEM_GROUPS_WITH_TRUSTED_PAGE_ITEM_NAMES = {
    "accessory",
    "armour",
    "flask",
    "jewel",
    "sanctum",
    "weapon",
}


@dataclass
class PageArtifacts:
    page_slug: str
    page_group: str | None
    page_url: str
    baseitem_name: str
    allowed_patterns: list[str]
    allowed_stat_ids: list[str]
    item_names: list[str]
    item_class_code: str | None = None


@dataclass
class PageHtmlArtifacts:
    item_names: list[str]
    granted_skill_names: list[str]
    base_item_mod_texts: list[str]
    item_mod_texts: list[str]


@dataclass(frozen=True)
class Poe2dbStatSourceRecord:
    page_slug: str
    item_key: str
    section: str
    text: str
    item_class_key: str
    is_bonded_header: bool


@dataclass(frozen=True)
class TradeStatRecord:
    key: str
    pattern: str
    stat_id: str


class DisplayMetadataCoverageError(ValueError):
    """Raised when build-time localized metadata is too incomplete to ship."""


class TradeLocalizationCoverageError(ValueError):
    """Raised when official regional Trade data cannot be safely aligned."""


class Poe2dbPageArtifactsParser(HTMLParser):
    def __init__(self, item_class_code: str | None = None) -> None:
        super().__init__()
        self.item_class_code = item_class_code
        self.capture_anchor = False
        self.current_text: list[str] = []
        self.item_names: list[str] = []
        self.capture_implicit_depth = 0
        self.current_implicit_text: list[str] = []
        self.current_implicit_has_granted_skill_icon = False
        self.granted_skill_names: list[str] = []
        self.capture_item_mod_depth = 0
        self.current_item_mod_text: list[str] = []
        self.item_mod_texts: list[str] = []
        self.capture_base_stats_depth = 0
        self.capture_base_item_mod_depth = 0
        self.current_base_item_mod_text: list[str] = []
        self.base_item_mod_texts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.add_text_separator()
        attrs_dict = dict(attrs)
        class_tokens = (attrs_dict.get("class", "") or "").split()
        if self.capture_item_mod_depth > 0 and tag not in HTML_VOID_TAGS:
            self.capture_item_mod_depth += 1
        if tag == "div" and {"implicitMod", "explicitMod"}.intersection(class_tokens):
            self.capture_item_mod_depth = 1
            self.current_item_mod_text = []

        if self.capture_base_stats_depth > 0 and tag not in HTML_VOID_TAGS:
            self.capture_base_stats_depth += 1
        elif tag == "div" and "Stats" in class_tokens:
            self.capture_base_stats_depth = 1

        if self.capture_base_item_mod_depth > 0 and tag not in HTML_VOID_TAGS:
            self.capture_base_item_mod_depth += 1
        elif (
            self.capture_base_stats_depth > 0
            and tag == "div"
            and {"implicitMod", "explicitMod"}.intersection(class_tokens)
        ):
            self.capture_base_item_mod_depth = 1
            self.current_base_item_mod_text = []

        if self.capture_implicit_depth > 0:
            self.record_granted_skill_icon(tag, attrs_dict)
            if tag not in HTML_VOID_TAGS:
                self.capture_implicit_depth += 1

        if tag == "div" and "implicitMod" in class_tokens:
            self.capture_implicit_depth = 1
            self.current_implicit_text = []
            self.current_implicit_has_granted_skill_icon = False

        if tag != "a":
            return
        class_name = attrs_dict.get("class", "") or ""
        class_tokens = class_name.split()
        if "whiteitem" in class_tokens and (
            not self.item_class_code or self.item_class_code in class_tokens
        ):
            self.capture_anchor = True
            self.current_text = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.add_text_separator()
        if self.capture_implicit_depth > 0:
            self.record_granted_skill_icon(tag, dict(attrs))

    def handle_endtag(self, tag: str) -> None:
        if self.capture_item_mod_depth > 0:
            self.capture_item_mod_depth -= 1
            if self.capture_item_mod_depth == 0:
                self.finish_item_mod()

        if self.capture_base_item_mod_depth > 0:
            self.capture_base_item_mod_depth -= 1
            if self.capture_base_item_mod_depth == 0:
                self.finish_base_item_mod()

        if self.capture_base_stats_depth > 0:
            self.capture_base_stats_depth -= 1

        if self.capture_implicit_depth > 0:
            self.capture_implicit_depth -= 1
            if self.capture_implicit_depth == 0:
                self.finish_implicit_mod()

        if tag != "a" or not self.capture_anchor:
            return
        text = strip_html("".join(self.current_text))
        if text:
            self.item_names.append(text)
        self.capture_anchor = False
        self.current_text = []

    def handle_data(self, data: str) -> None:
        if self.capture_anchor:
            self.current_text.append(data)
        if self.capture_item_mod_depth > 0:
            self.current_item_mod_text.append(data)
        if self.capture_base_item_mod_depth > 0:
            self.current_base_item_mod_text.append(data)
        if self.capture_implicit_depth > 0:
            self.current_implicit_text.append(data)

    def add_text_separator(self) -> None:
        if self.capture_item_mod_depth > 0:
            self.current_item_mod_text.append(" ")
        if self.capture_base_item_mod_depth > 0:
            self.current_base_item_mod_text.append(" ")
        if self.capture_implicit_depth > 0:
            self.current_implicit_text.append(" ")

    def record_granted_skill_icon(self, tag: str, attrs_dict: dict[str, str | None]) -> None:
        if tag != "img":
            return
        class_name = attrs_dict.get("class", "") or ""
        if "grantsSkill" in class_name.split():
            self.current_implicit_has_granted_skill_icon = True

    def finish_implicit_mod(self) -> None:
        if not self.current_implicit_has_granted_skill_icon:
            self.current_implicit_text = []
            return

        text = WHITESPACE_RE.sub(" ", "".join(self.current_implicit_text)).strip()
        skill_name = extract_granted_skill_name(text)
        if skill_name:
            self.granted_skill_names.append(skill_name)
        self.current_implicit_text = []

    def finish_item_mod(self) -> None:
        text = WHITESPACE_RE.sub(" ", "".join(self.current_item_mod_text)).strip()
        if text:
            self.item_mod_texts.append(text)
        self.current_item_mod_text = []

    def finish_base_item_mod(self) -> None:
        text = WHITESPACE_RE.sub(" ", "".join(self.current_base_item_mod_text)).strip()
        if text:
            self.base_item_mod_texts.append(text)
        self.current_base_item_mod_text = []


class Poe2dbUniqueItemFieldsParser(HTMLParser):
    """Read the unique name and base type from the item card's ordered fields."""

    def __init__(self) -> None:
        super().__init__()
        self.capture_depth = 0
        self.current_text: list[str] = []
        self.fields: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.capture_depth > 0:
            if tag not in HTML_VOID_TAGS:
                self.capture_depth += 1
            return
        if tag == "span" and "lc" in (dict(attrs).get("class") or "").split() and len(self.fields) < 2:
            self.capture_depth = 1
            self.current_text = []

    def handle_endtag(self, tag: str) -> None:
        if self.capture_depth <= 0:
            return
        self.capture_depth -= 1
        if self.capture_depth == 0:
            text = WHITESPACE_RE.sub(" ", "".join(self.current_text)).strip()
            self.fields.append(text)
            self.current_text = []

    def handle_data(self, data: str) -> None:
        if self.capture_depth > 0:
            self.current_text.append(data)


class Poe2dbPassiveSkillParser(HTMLParser):
    """Read a passive node's title and displayed effects from its PoE2DB page."""

    def __init__(self) -> None:
        super().__init__()
        self.capture_name_depth = 0
        self.capture_effect_depth = 0
        self.current_name: list[str] = []
        self.current_effect: list[str] = []
        self.name = ""
        self.effects: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        class_tokens = (dict(attrs).get("class") or "").split()
        if self.capture_name_depth > 0:
            if tag not in HTML_VOID_TAGS:
                self.capture_name_depth += 1
        elif tag == "div" and {"itemName", "typeLine"}.issubset(class_tokens) and not self.name:
            self.capture_name_depth = 1
            self.current_name = []

        if self.capture_effect_depth > 0:
            if tag == "br":
                self.current_effect.append(" ")
            if tag not in HTML_VOID_TAGS:
                self.capture_effect_depth += 1
        elif tag == "div" and "implicitMod" in class_tokens:
            self.capture_effect_depth = 1
            self.current_effect = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br" and self.capture_effect_depth > 0:
            self.current_effect.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self.capture_name_depth > 0:
            self.capture_name_depth -= 1
            if self.capture_name_depth == 0:
                self.name = WHITESPACE_RE.sub(" ", "".join(self.current_name)).strip()
                self.current_name = []
        if self.capture_effect_depth > 0:
            self.capture_effect_depth -= 1
            if self.capture_effect_depth == 0:
                effect = WHITESPACE_RE.sub(" ", "".join(self.current_effect)).strip()
                if effect:
                    self.effects.append(effect)
                self.current_effect = []

    def handle_data(self, data: str) -> None:
        if self.capture_name_depth > 0:
            self.current_name.append(data)
        if self.capture_effect_depth > 0:
            self.current_effect.append(data)


class Poe2dbStatSourceParser(HTMLParser):
    """Parse localized item modifiers keyed by their stable PoE2DB source path."""

    def __init__(self, page_slug: str) -> None:
        super().__init__()
        self.page_slug = page_slug
        self.current_item_key = ""
        self.capture_depth = 0
        self.capture_section = ""
        self.capture_text: list[str] = []
        self.capture_item_class_key = ""
        self.records: list[Poe2dbStatSourceRecord] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        class_tokens = (attrs_dict.get("class") or "").split()
        if self.capture_depth > 0:
            if tag == "br":
                self.capture_text.append(" ")
            if tag == "a" and "ItemClasses" in class_tokens:
                self.capture_item_class_key = str(attrs_dict.get("href") or "").strip()
            if tag not in HTML_VOID_TAGS:
                self.capture_depth += 1
            return

        # Related items and passives share the same listing. Never inherit the previous card's identity.
        if tag == "div" and "flex-grow-1" in class_tokens:
            self.current_item_key = ""
        if tag == "a" and {"whiteitem", "UniqueItem", "PassiveSkills", "AlternatePassiveSkills", "item_currency"}.intersection(
            class_tokens
        ):
            href = (attrs_dict.get("href") or "").strip()
            self.current_item_key = page_slug_from_url(href) if href else ""
        if tag != "div":
            return
        section = next(
            (candidate for candidate in ("implicitMod", "explicitMod", "bondedMod", "utilityMod", "enchantMod") if candidate in class_tokens),
            "",
        )
        if not section or not self.current_item_key:
            return
        self.capture_depth = 1
        self.capture_section = section
        self.capture_text = []
        self.capture_item_class_key = ""

    def handle_endtag(self, tag: str) -> None:
        # HTMLParser also emits an end event for <br/> and <img/>, which never increased the depth.
        if self.capture_depth <= 0 or tag in HTML_VOID_TAGS:
            return
        self.capture_depth -= 1
        if self.capture_depth == 0:
            self.finish_record()

    def handle_data(self, data: str) -> None:
        if self.capture_depth > 0:
            self.capture_text.append(data)

    def finish_record(self) -> None:
        text = WHITESPACE_RE.sub(" ", "".join(self.capture_text)).strip()
        # The heading ends with a colon. Scoped effects have content after it.
        is_bonded_header = self.capture_section == "bondedMod" and not self.capture_item_class_key and text.endswith((":", "："))
        if text:
            self.records.append(
                Poe2dbStatSourceRecord(
                    page_slug=self.page_slug,
                    item_key=self.current_item_key,
                    section=self.capture_section,
                    text=text,
                    item_class_key=self.capture_item_class_key,
                    is_bonded_header=is_bonded_header,
                )
            )
        self.capture_section = ""
        self.capture_text = []


def parse_poe2db_stat_source_records(html: str, page_slug: str) -> list[Poe2dbStatSourceRecord]:
    parser = Poe2dbStatSourceParser(page_slug)
    parser.feed(html)
    return list(dict.fromkeys(parser.records))


def parse_poe2db_unique_item_fields(html: str) -> dict[str, str]:
    parser = Poe2dbUniqueItemFieldsParser()
    parser.feed(html)
    if len(parser.fields) != 2 or not parser.fields[0]:
        return {}
    return {"name": parser.fields[0], "type": parser.fields[1]}


def parse_flavour_text(html: str) -> str:
    fields = re.findall(r'''<div\s+class=["']FlavourText["']\s*>(.*?)</div>''', html, re.DOTALL)
    texts = {"\n".join(strip_html(line) for line in re.split(r"<br\s*/?>", field)) for field in fields}
    return next(iter(texts)) if len(texts) == 1 else ""


def parse_poe2db_passive_skill_page(html: str, expected_hash: str = "") -> dict[str, Any]:
    source = str(html or "")
    passive_hash = ""
    popup_html = source
    card_hash_pattern = re.compile(
        r'<div class=[\'"]name[\'"]>\s*PassiveSkillsHash\s*</div>\s*'
        r'<div class=[\'"]value[\'"]>\s*(\d+)\s*</div>',
        re.IGNORECASE,
    )
    if card_hash_pattern.search(source):
        # The current layout can put several passive popups in one tab.
        for card in re.split(
            r'<div\s+class=[\'"][^\'"]*\bnewItemPopup\b[^\'"]*[\'"][^>]*>',
            source,
            flags=re.IGNORECASE,
        )[1:]:
            matches = list(card_hash_pattern.finditer(card))
            if len(matches) == 1 and (not expected_hash or matches[0][1] == expected_hash):
                passive_hash = matches[0][1]
                popup_html = card[:matches[0].start()]
                break
        if not passive_hash:
            return {}
    for match in re.finditer(
        r"<div\s+id=(?P<id_quote>['\"])(?P<tab>[^'\"]+)(?P=id_quote)[^>]*"
        r"\bclass=(?P<class_quote>['\"])[^'\"]*\btab-pane\b[^'\"]*(?P=class_quote)[^>]*>"
        r"(?P<popup>.*?)<div[^>]*\bdata-tabid=(?P<tab_quote>['\"])(?P=tab)(?P=tab_quote)[^>]*>"
        r".*?PassiveSkillsHash\s*</td>\s*<td>\s*(?P<hash>\d+)",
        source if not passive_hash else "",
        re.IGNORECASE | re.DOTALL,
    ):
        if not expected_hash or match["hash"] == expected_hash:
            passive_hash = match["hash"]
            popup_html = match["popup"]
            break
    if not passive_hash:
        hash_match = re.search(
            r"PassiveSkillsHash\s*</td>\s*<td>\s*(\d+)",
            source,
            re.IGNORECASE,
        )
        if not hash_match:
            hash_match = re.search(r"PassiveSkills(?:%2F|/)(\d+)", source, re.IGNORECASE)
        passive_hash = hash_match.group(1) if hash_match else ""
    if expected_hash and passive_hash != expected_hash:
        return {}
    parser = Poe2dbPassiveSkillParser()
    parser.feed(popup_html)
    if not passive_hash or not parser.name or not parser.effects:
        return {}
    return {"hash": passive_hash, "name": parser.name, "effects": list(dict.fromkeys(parser.effects))}


def build_verified_poe2db_passive_skill_localizations(
    trade_stat_texts: dict[str, str],
    pages_by_locale: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, dict[str, dict[str, Any]]]:
    """Join passive pages to official allocation stats through PassiveSkillsHash."""

    candidates = {
        passive_hash: (spec["name"], spec["slug"])
        for passive_hash, spec in collect_trade_allocated_passive_skill_specs(trade_stat_texts).items()
    }

    localized: dict[str, dict[str, dict[str, Any]]] = {}
    for passive_hash, (english_name, _slug) in sorted(candidates.items()):
        records = {locale: (pages_by_locale.get(locale, {}).get(passive_hash) or {}) for locale in ("us", "cn", "tw")}
        english = records["us"]
        if (
            str(english.get("hash") or "") != passive_hash
            or normalize_lookup_text(str(english.get("name") or "")) != normalize_lookup_text(english_name)
        ):
            continue
        if any(not str(records[locale].get("name") or "").strip() or not records[locale].get("effects") for locale in records):
            continue
        localized[passive_hash] = {
            "en": {"name": english["name"], "effects": list(english["effects"])},
            "zh_CN": {"name": records["cn"]["name"], "effects": list(records["cn"]["effects"])},
            "zh_TW": {"name": records["tw"]["name"], "effects": list(records["tw"]["effects"])},
        }
    return localized


def collect_trade_allocated_passive_skill_specs(trade_stat_texts: dict[str, str]) -> dict[str, dict[str, str]]:
    specs: dict[str, dict[str, str]] = {}
    for stat_id, text in trade_stat_texts.items():
        name_match = re.match(r"^Allocates\s+(.+?)\s*$", str(text or ""), re.IGNORECASE)
        hash_match = re.search(r"\|(\d+)$", str(stat_id or ""))
        if not name_match or not hash_match:
            continue
        name = name_match.group(1).strip()
        slug = poe2db_item_slug(name)
        if name and slug:
            specs.setdefault(hash_match.group(1), {"name": name, "slug": slug})
    return specs


def poe2db_stat_source_identity(record: Poe2dbStatSourceRecord) -> tuple[str, str, str, str, tuple[str, ...]]:
    # Card order and the order of values inside a sentence can vary by locale.
    numbers = tuple(sorted(re.findall(r"\d+(?:\.\d+)?", record.text)))
    return record.page_slug, record.item_key, record.section, record.item_class_key, numbers


def strip_poe2db_stat_scope(text: str) -> str:
    """Drop a page-only item-class prefix without altering the rendered stat."""

    match = re.match(r"^[^:：]{1,100}[:：]\s*(.+)$", str(text or "").strip())
    return match.group(1).strip() if match else str(text or "").strip()


def normalize_poe2db_localized_stat_template(text: str) -> str:
    """Replace source values with placeholders without collapsing local grammar."""

    value = strip_html(text).replace("−", "-").replace("–", "-").replace("—", "-")
    value = NUMBER_RE.sub("#", value)
    return WHITESPACE_RE.sub(" ", value).strip()


def poe2db_stat_source_text(record: Poe2dbStatSourceRecord, strip_scope: bool) -> str:
    if record.is_bonded_header:
        return ""
    text = strip_poe2db_stat_scope(record.text) if strip_scope else record.text
    return f"Bonded: {text}" if record.section == "bondedMod" else text


def build_verified_poe2db_stat_mod_localizations(
    stats: dict[str, dict[str, str]],
    records_by_locale: dict[str, list[Poe2dbStatSourceRecord]],
) -> dict[str, dict[str, str]]:
    """Build localizations only when all locales agree on a stable page record.

    English text selects the official Trade stat. The translations come from
    the matching card and modifier section in each locale.
    """

    requested = {
        canonicalize_match_key(str(record.get("en") or "")): str(record.get("en") or "").strip()
        for record in stats.values()
        if record.get("en")
        and record.get("zh_CN") == record.get("en")
        and record.get("zh_TW") == record.get("en")
    }
    requested.pop("", None)
    if not requested:
        return {}

    records_by_identity: dict[str, dict[tuple, list[Poe2dbStatSourceRecord]]] = {}
    bonded_headers: dict[str, dict[tuple[str, str], list[Poe2dbStatSourceRecord]]] = {}
    for locale, records in records_by_locale.items():
        identity_index: dict[tuple, list[Poe2dbStatSourceRecord]] = {}
        header_index: dict[tuple[str, str], list[Poe2dbStatSourceRecord]] = {}
        for record in records:
            if record.is_bonded_header:
                header_index.setdefault((record.page_slug, record.item_key), []).append(record)
            else:
                identity_index.setdefault(poe2db_stat_source_identity(record), []).append(record)
        records_by_identity[locale] = identity_index
        bonded_headers[locale] = header_index

    candidates: dict[str, dict[str, set[str]]] = {}
    for english_record in records_by_locale.get("us", []):
        source_identity = poe2db_stat_source_identity(english_record)
        if english_record.is_bonded_header or len(records_by_identity["us"][source_identity]) != 1:
            continue
        for strip_scope in (False, True):
            english = poe2db_stat_source_text(english_record, strip_scope)
            matched_english = requested.get(canonicalize_match_key(english))
            if not matched_english:
                continue
            localized_values: dict[str, str] = {}
            for source_locale, target_locale in (("cn", "zh_CN"), ("tw", "zh_TW")):
                localized_records = records_by_identity.get(source_locale, {}).get(source_identity, [])
                if len(localized_records) != 1:
                    break
                localized_record = localized_records[0]
                localized_text = poe2db_stat_source_text(localized_record, strip_scope)
                if localized_record.section == "bondedMod":
                    headers = bonded_headers.get(source_locale, {}).get(
                        (localized_record.page_slug, localized_record.item_key),
                        [],
                    )
                    if len(headers) != 1:
                        break
                    content = strip_poe2db_stat_scope(localized_record.text) if strip_scope else localized_record.text
                    localized_text = f"{headers[0].text}{content}"
                localized_values[target_locale] = normalize_poe2db_localized_stat_template(localized_text)
            if len(localized_values) != 2 or any(not value for value in localized_values.values()):
                continue
            record = candidates.setdefault(matched_english, {"zh_CN": set(), "zh_TW": set()})
            for locale, value in localized_values.items():
                record[locale].add(value)

    return {
        english: {
            "zh_CN": next(iter(values["zh_CN"])),
            "zh_TW": next(iter(values["zh_TW"])),
        }
        for english, values in candidates.items()
        if len(values["zh_CN"]) == 1 and len(values["zh_TW"]) == 1
        and next(iter(values["zh_CN"])) != english
        and next(iter(values["zh_TW"])) != english
    }


class Poe2dbItemLinkParser(HTMLParser):
    def __init__(self, include_passive_skills: bool = False) -> None:
        super().__init__()
        self.include_passive_skills = include_passive_skills
        self.items: dict[str, tuple[str, str]] = {}
        self.capture_href: str | None = None
        self.current_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a" or self.capture_href is not None:
            return
        attrs_dict = dict(attrs)
        classes = (attrs_dict.get("class") or "").split()
        hover_source = str(attrs_dict.get("data-hover") or "")
        if (
            "whiteitem" not in classes
            and "gemitem" not in classes
            and "BaseItemTypes" not in hover_source
            and not (self.include_passive_skills and "PassiveSkills" in classes)
        ):
            return
        href = str(attrs_dict.get("href") or "").strip()
        if not href or href.startswith(("?", "http://", "https://")):
            return
        self.capture_href = href
        self.current_text = []

    def handle_data(self, data: str) -> None:
        if self.capture_href is not None:
            self.current_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or self.capture_href is None:
            return
        name = WHITESPACE_RE.sub(" ", "".join(self.current_text)).strip()
        slug = self.capture_href.rstrip("/").rsplit("/", 1)[-1]
        if name and slug:
            self.items.setdefault(normalize_lookup_text(name), (name, slug))
        self.capture_href = None
        self.current_text = []


def humanize_slug(slug: str) -> str:
    return slug.replace("_", " ")


def poe2db_item_slug(item_name: str) -> str:
    without_apostrophes = re.sub(r"['’]", "", item_name)
    return re.sub(r"[^\w-]+", "_", without_apostrophes).strip("_")


def normalize_lookup_text(text: str) -> str:
    return WHITESPACE_RE.sub(" ", text).strip().lower()


def canonicalize_stat_text(text: str) -> str:
    text = strip_html(text)
    text = text.replace("−", "-").replace("–", "-").replace("—", "-")
    text = NUMBER_RE.sub("#", text)
    text = re.sub(r"\(\s*#\s*-\s*#\s*\)", "#", text)
    text = re.sub(r"#\s*-\s*#", "#", text)
    text = text.replace("+#", "#")
    text = text.replace("(#)", "#")
    text = text.replace("(##)", "#")
    text = text.replace("##", "#")
    text = re.sub(r"(^|[\s(])%", r"\1#%", text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    return text


def poe2db_trade_stat_templates(text: str) -> list[str]:
    """Expand verified PoE2DB placeholders into their Trade stat templates."""

    pattern = canonicalize_stat_text(text)
    if not pattern:
        return []
    if POE2DB_REDUNDANT_PASSIVE_SKILL_RE.search(pattern):
        return dedupe_preserve_order(
            [
                POE2DB_REDUNDANT_PASSIVE_SKILL_RE.sub("Passives in Radius ", pattern),
                POE2DB_REDUNDANT_PASSIVE_SKILL_RE.sub("Passives in Radius of [Passive Skill] ", pattern),
            ]
        )
    return dedupe_preserve_order(
        [
            pattern,
            pattern.replace(" found in Map", " found in this Area"),
            POE2DB_PASSIVE_SKILL_RE.sub("[Passive Skill]", pattern),
            POE2DB_MAGES_LEGACY_RE.sub("Legacy of [Mages Legacy]", pattern),
        ]
    )


def canonicalize_match_key(text: str) -> str:
    return canonicalize_stat_text(text).lower()


def plural_normalized_match_key(text: str) -> str:
    key = canonicalize_match_key(text)
    return re.sub(r"[a-z]+", lambda match: singularize_token(match.group(0)), key)


def singularize_token(token: str) -> str:
    if token in PLURAL_NORMALIZATION_STOP_WORDS or len(token) <= 3:
        return token
    if token.endswith("uses"):
        return token[:-1]
    if token.endswith("ies") and len(token) > 4:
        return f"{token[:-3]}y"
    if token.endswith(("ses", "xes", "zes", "ches", "shes")):
        return token[:-2]
    if token.endswith("s") and not token.endswith(("ss", "us", "ous", "is")):
        return token[:-1]
    return token


def trade_stat_lookup_keys(text: str) -> set[str]:
    exact = canonicalize_match_key(text)
    if not exact:
        return set()
    return {exact, plural_normalized_match_key(exact)}


def split_affix_stat_lines(text_html: str) -> list[str]:
    text = HTML_BREAK_RE.sub("\n", str(text_html or ""))
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = HTML_TAG_RE.sub("", raw_line)
        line = unescape(line).replace("\xa0", " ")
        line = WHITESPACE_RE.sub(" ", line).strip()
        if line:
            lines.append(line)
    return lines


def split_affix_stat_html_lines(text_html: str) -> list[str]:
    text = HTML_BREAK_RE.sub("\n", str(text_html or ""))
    return [line for line in text.splitlines() if strip_html(line)]


def tier_trade_stat_lookup_variants(text_html: str, require_local: bool = False) -> list[set[str]]:
    pattern = canonicalize_stat_text(text_html)
    variants = [pattern]
    if pattern.startswith(("+", "-")):
        variants.append(pattern[1:])
    if require_local:
        variants = [f"{variant} (Local)" for variant in variants]

    lookup_variants: list[set[str]] = []
    for variant in variants:
        keys = trade_stat_lookup_keys(variant)
        if keys not in lookup_variants:
            lookup_variants.append(keys)
    return lookup_variants


def get_tier_trade_stat_ids(
    text_html: str,
    trade_stat_index: dict[str, set[str]],
    stat_group: str,
    require_local: bool = False,
) -> set[str]:
    variant_groups = [tier_trade_stat_lookup_variants(text_html)]
    if require_local:
        variant_groups.insert(0, tier_trade_stat_lookup_variants(text_html, require_local=True))
    for variants in variant_groups:
        for keys in variants:
            stat_ids = {
                stat_id
                for key in keys
                for stat_id in trade_stat_index.get(key, set())
                if stat_id.startswith(f"{stat_group}.")
            }
            if stat_ids:
                return stat_ids
    return set()


class ModValueTextParser(HTMLParser):
    """Collect text in mod-value spans, including text from nested presentation spans."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.values: list[str] = []
        self._span_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "span":
            return
        if self._span_depth:
            self._span_depth += 1
            return
        classes = next((value or "" for name, value in attrs if name.lower() == "class"), "")
        if "mod-value" in classes.split():
            self._span_depth = 1
            self._parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "span" or not self._span_depth:
            return
        self._span_depth -= 1
        if not self._span_depth:
            self.values.append("".join(self._parts))
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._span_depth:
            self._parts.append(data)


def extract_mod_value_texts(text_html: str) -> list[str]:
    parser = ModValueTextParser()
    parser.feed(str(text_html or ""))
    parser.close()
    return parser.values


def extract_rollable_ranges(text_html: str) -> list[tuple[float, float]]:
    ranges: list[tuple[float, float]] = []
    for value in extract_mod_value_texts(text_html):
        range_match = ROLLABLE_RANGE_RE.search(value)
        numbers = NUMBER_RE.findall(value)
        if range_match:
            lower = float(range_match.group(1))
            upper = float(range_match.group(2))
        elif numbers:
            lower = upper = float(numbers[0])
        else:
            continue
        if value.lstrip().startswith("-("):
            lower, upper = -abs(upper), -abs(lower)
        ranges.append(tuple(sorted((lower, upper))))
    return ranges


def extract_rollable_minimums(text_html: str) -> list[float]:
    return [minimum for minimum, _ in extract_rollable_ranges(text_html)]


def get_affix_source(affix: dict[str, Any]) -> str:
    source = str(affix.get("code") or "").strip()
    if not source:
        source = unquote(str(affix.get("hover") or "").strip()).removeprefix("?s=")
    if source.startswith(("http://", "https://")):
        return ""
    return source.replace("/", "\\")


def get_affix_tier_source(affix: dict[str, Any]) -> tuple[str, int] | None:
    source = get_affix_source(affix)
    match = TIER_SOURCE_RE.match(source)
    if match:
        return match.group(1), int(match.group(2))
    families = tuple(sorted(str(value) for value in affix.get("families") or [] if value))
    level = affix.get("required_level")
    if families and isinstance(level, int):
        return "\0".join(families), level
    return None


def is_local_identity(value: str) -> bool:
    if not value:
        return False
    if any(segment.lower().startswith("local") for segment in re.split(r"[\\/_]", value)):
        return True
    if "Local" in value:
        return True
    return value == "DefencesPercent"


def is_local_affix(affix: dict[str, Any]) -> bool:
    if is_local_identity(get_affix_source(affix)):
        return True
    if any(is_local_identity(str(value)) for value in affix.get("families") or []):
        return True
    spawn_on = {str(value).lower() for value in affix.get("spawn_on") or []}
    return "weapon" in spawn_on


def get_tier_trade_stat_group(affix: dict[str, Any]) -> str:
    affix_group = str(affix.get("affix_group") or "").lower()
    if affix_group == "normal":
        return "explicit"
    if affix_group == "desecrated":
        return "desecrated"
    if affix_group in {"socketable", "bonded"}:
        return "rune"
    if affix_group == "corrupted":
        return "implicit"
    return ""


def get_affix_effect_trade_stat_group(affix: dict[str, Any]) -> str:
    affix_group = str(affix.get("affix_group") or "").lower()
    if affix_group == "desecrated":
        return "desecrated"
    if affix_group in {"socketable", "bonded"}:
        return "rune"
    if affix_group == "corrupted":
        return "implicit"
    return "explicit"


def build_affix_effects(
    affixes_by_page: dict[str, list[dict[str, Any]]],
    trade_stat_index: dict[str, set[str]],
) -> dict[str, dict[str, list[str]]]:
    results: dict[str, dict[str, set[str]]] = {}
    for page_slug, affixes in affixes_by_page.items():
        groups = {"prefix": set(), "suffix": set(), "other": set()}
        for affix in affixes:
            generation_type = str(affix.get("generation_type") or "").lower()
            display_group = generation_type if generation_type in {"prefix", "suffix"} else "other"
            stat_group = get_affix_effect_trade_stat_group(affix)
            for line_html in split_affix_stat_html_lines(affix.get("text_html") or affix.get("text") or ""):
                stat_ids = get_tier_trade_stat_ids(
                    line_html, trade_stat_index, stat_group, require_local=is_local_affix(affix)
                )
                if len(stat_ids) == 1:
                    groups[display_group].add(next(iter(stat_ids)))
        if any(groups.values()):
            results[page_slug] = {group: sorted(stat_ids) for group, stat_ids in groups.items()}
    return dict(sorted(results.items()))


def normalize_tier_minimum(value: float) -> int | float:
    rounded = round(value, 6)
    return int(rounded) if rounded.is_integer() else rounded


def build_tier_mappings(
    affixes_by_page: dict[str, list[dict[str, Any]]],
    trade_stat_index: dict[str, set[str]],
) -> dict[str, dict[str, list[dict[str, int | float]]]]:
    sequences: dict[tuple[str, str, str, str, tuple[str, ...], str], list[tuple[int, float, float]]] = {}

    for page_slug, affixes in affixes_by_page.items():
        for affix in affixes:
            tier_source = get_affix_tier_source(affix)
            if not tier_source:
                continue
            source, source_rank = tier_source
            stat_group = get_tier_trade_stat_group(affix)
            if not stat_group:
                continue
            affix_group = str(affix.get("affix_group") or "").lower()
            families = tuple(sorted(str(value) for value in affix.get("families") or [] if value))
            for line_html in split_affix_stat_html_lines(affix.get("text_html") or affix.get("text") or ""):
                ranges = extract_rollable_ranges(line_html)
                if not ranges:
                    continue
                stat_ids = get_tier_trade_stat_ids(
                    line_html, trade_stat_index, stat_group, require_local=is_local_affix(affix)
                )
                if len(stat_ids) != 1:
                    continue
                stat_id = next(iter(stat_ids))
                sequence_key = (
                    page_slug,
                    stat_id,
                    affix_group,
                    source,
                    families,
                    canonicalize_stat_text(line_html),
                )
                sequences.setdefault(sequence_key, []).append(
                    (
                        source_rank,
                        sum(minimum for minimum, _ in ranges) / len(ranges),
                        sum(maximum for _, maximum in ranges) / len(ranges),
                    )
                )

    candidates: dict[tuple[str, str], list[list[dict[str, int | float]]]] = {}
    for (page_slug, stat_id, _, _, _, _), values in sequences.items():
        if len(values) < 2 or len({rank for rank, _, _ in values}) != len(values):
            continue
        ordered = sorted(values, key=lambda value: value[0], reverse=True)
        tiers: list[dict[str, int | float]] = []
        for index, (_, minimum, maximum) in enumerate(ordered):
            tier: dict[str, int | float] = {
                "tier": index + 1,
                "exactMin": normalize_tier_minimum(minimum),
                "exactMax": normalize_tier_minimum(maximum),
            }
            if index + 1 < len(ordered):
                threshold = ordered[index + 1][2] + 0.1
                if threshold > maximum:
                    tiers = []
                    break
                tier["min"] = normalize_tier_minimum(threshold)
            tiers.append(tier)
        if tiers:
            candidates.setdefault((page_slug, stat_id), []).append(tiers)

    mappings: dict[str, dict[str, list[dict[str, int | float]]]] = {}
    for (page_slug, stat_id), values in candidates.items():
        if len(values) == 1:
            mappings.setdefault(page_slug, {})[stat_id] = values[0]
    return {
        page_slug: dict(sorted(stat_mappings.items()))
        for page_slug, stat_mappings in sorted(mappings.items())
    }


def load_tier_mappings(
    split_dir: Path,
    trade_stat_index: dict[str, set[str]],
) -> dict[str, dict[str, list[dict[str, int | float]]]]:
    index_payload = json.loads((split_dir / "index.json").read_text(encoding="utf-8"))
    affixes_by_page = {
        page["page_slug"]: json.loads((split_dir / page["file"]).read_text(encoding="utf-8")).get("affixes", [])
        for page in index_payload["pages"]
    }
    return build_tier_mappings(affixes_by_page, trade_stat_index)


def load_affix_effects(
    split_dir: Path,
    trade_stat_index: dict[str, set[str]],
) -> dict[str, dict[str, list[str]]]:
    index_payload = json.loads((split_dir / "index.json").read_text(encoding="utf-8"))
    affixes_by_page = {
        page["page_slug"]: json.loads((split_dir / page["file"]).read_text(encoding="utf-8")).get("affixes", [])
        for page in index_payload["pages"]
    }
    return build_affix_effects(affixes_by_page, trade_stat_index)


def parse_page_html_artifacts(html: str, item_class_code: str | None = None) -> PageHtmlArtifacts:
    parser = Poe2dbPageArtifactsParser(item_class_code)
    parser.feed(html)
    return PageHtmlArtifacts(
        item_names=dedupe_preserve_order(parser.item_names),
        granted_skill_names=dedupe_preserve_order(parser.granted_skill_names),
        base_item_mod_texts=dedupe_preserve_order(parser.base_item_mod_texts),
        item_mod_texts=dedupe_preserve_order(parser.item_mod_texts),
    )


def extract_granted_skill_name(text: str) -> str:
    match = GRANTED_SKILL_RE.search(strip_html(text))
    if not match:
        return ""
    return WHITESPACE_RE.sub(" ", match.group(1)).strip()


def granted_skill_lookup_keys(skill_name: str) -> set[str]:
    normalized = normalize_lookup_text(skill_name)
    if not normalized:
        return set()

    keys = {normalized}
    keys.add(re.sub(r"[a-z]+", lambda match: singularize_token(match.group(0)), normalized))
    if normalized.endswith(" minion"):
        without_minion = normalized[: -len(" minion")].strip()
        keys.add(without_minion)
        keys.add(re.sub(r"[a-z]+", lambda match: singularize_token(match.group(0)), without_minion))
    keys.discard("")
    return keys


def build_trade_stat_index(trade_stats_payload: dict[str, Any]) -> dict[str, set[str]]:
    index: dict[str, set[str]] = {}
    for group in trade_stats_payload.get("result", []):
        for entry in group.get("entries", []):
            stat_id = entry.get("id")
            text = entry.get("text")
            if not stat_id or not text:
                continue
            for key in trade_stat_lookup_keys(text):
                index.setdefault(key, set()).add(stat_id)
    return index


def build_trade_stat_records(trade_stats_payload: dict[str, Any]) -> list[TradeStatRecord]:
    records: list[TradeStatRecord] = []
    for group in trade_stats_payload.get("result", []):
        for entry in group.get("entries", []):
            stat_id = entry.get("id")
            text = entry.get("text")
            if not stat_id or not text:
                continue
            pattern = canonicalize_stat_text(text)
            for key in trade_stat_lookup_keys(text):
                records.append(TradeStatRecord(key=key, pattern=pattern, stat_id=stat_id))
    return records


def build_trade_stat_text_map(trade_stats_payload: dict[str, Any]) -> dict[str, str]:
    text_by_id: dict[str, str] = {}
    for group in trade_stats_payload.get("result", []):
        for entry in group.get("entries", []):
            stat_id = str(entry.get("id") or "").strip()
            text = str(entry.get("text") or "").strip()
            if stat_id and text and stat_id not in text_by_id:
                text_by_id[stat_id] = text
    return text_by_id


def build_trade_stat_group_records(
    english_payload: dict[str, Any],
    simplified_payload: dict[str, Any],
    traditional_payload: dict[str, Any],
) -> dict[str, dict[str, str]]:
    """Align visible Trade stat group labels using the official group IDs."""

    def labels_by_id(payload: dict[str, Any]) -> dict[str, str]:
        return {
            group_id: label
            for group in payload.get("result", [])
            if (group_id := str(group.get("id") or "").strip())
            and (label := str(group.get("label") or "").strip())
        }

    english_labels = labels_by_id(english_payload)
    simplified_labels = labels_by_id(simplified_payload)
    traditional_labels = labels_by_id(traditional_payload)
    return {
        group_id: {
            "en": english,
            "zh_CN": simplified_labels.get(group_id, english),
            "zh_TW": traditional_labels.get(group_id, english),
        }
        for group_id, english in sorted(english_labels.items())
    }


def trade_stat_bare_id(stat_id: str) -> str:
    value = str(stat_id or "").strip()
    return value.split(".", 1)[1] if "." in value else value


def build_display_metadata(
    english_payload: dict[str, Any],
    simplified_payload: dict[str, Any],
    traditional_payload: dict[str, Any],
    supported_stat_ids: set[str],
    minimum_coverage: float = 0.95,
) -> dict[str, Any]:
    """Create deterministic localized stat text with conservative bare-ID reuse.

    The regional APIs expose many, but not all, of the international full IDs.
    A fallback may only cross source prefixes when the international English template
    for both IDs is identical after canonicalization.
    """

    english_by_id = build_trade_stat_text_map(english_payload)
    requested_ids = sorted(stat_id for stat_id in supported_stat_ids if stat_id in english_by_id)
    region_payloads = {"zh_CN": simplified_payload, "zh_TW": traditional_payload}
    stats: dict[str, dict[str, Any]] = {}
    coverage: dict[str, dict[str, Any]] = {}

    for locale, payload in region_payloads.items():
        region_by_id = build_trade_stat_text_map(payload)
        candidates_by_bare: dict[str, list[tuple[str, str]]] = {}
        for candidate_id, candidate_text in region_by_id.items():
            english_candidate = english_by_id.get(candidate_id)
            if not english_candidate:
                continue
            candidates_by_bare.setdefault(trade_stat_bare_id(candidate_id), []).append((candidate_id, candidate_text))

        matched = 0
        exact = 0
        reused = 0
        for stat_id in requested_ids:
            record = stats.setdefault(
                stat_id,
                {
                    "en": english_by_id[stat_id],
                    "zh_CN": english_by_id[stat_id],
                    "zh_TW": english_by_id[stat_id],
                    "sources": {},
                },
            )
            localized = region_by_id.get(stat_id)
            source = "exact_id" if localized else "fallback"
            if localized:
                exact += 1
            else:
                english_key = canonicalize_match_key(english_by_id[stat_id])
                valid_texts = {
                    candidate_text
                    for candidate_id, candidate_text in candidates_by_bare.get(trade_stat_bare_id(stat_id), [])
                    if canonicalize_match_key(english_by_id[candidate_id]) == english_key
                }
                if len(valid_texts) == 1:
                    localized = valid_texts.pop()
                    source = "same_bare_and_template"
                    reused += 1
            if source != "fallback":
                matched += 1
            record[locale] = localized or english_by_id[stat_id]
            record["sources"][locale] = source

        denominator = len(requested_ids)
        ratio = matched / denominator if denominator else 1.0
        coverage[locale] = {
            "matched": matched,
            "total": denominator,
            "ratio": round(ratio, 6),
            "exactId": exact,
            "sameBareAndTemplate": reused,
        }
        if ratio < minimum_coverage:
            raise DisplayMetadataCoverageError(
                f"{locale} localized stat coverage {ratio:.2%} is below the required {minimum_coverage:.2%} "
                f"({matched}/{denominator})"
            )

    return {"stats": stats, "coverage": coverage}


def parse_poe2db_item_title(html: str, page_slug: str = "") -> str:
    match = HTML_TITLE_RE.search(str(html or ""))
    if not match:
        return ""
    title = WHITESPACE_RE.sub(" ", unescape(strip_html(match.group(1)))).strip()
    title = title.rsplit(" - ", 1)[0].strip() if " - " in title else title
    if title == page_slug:
        return parse_poe2db_unique_item_fields(html).get("name", title)
    return title


def parse_poe2db_item_name_slugs(
    html: str,
    include_passive_skills: bool = False,
) -> dict[str, tuple[str, str]]:
    parser = Poe2dbItemLinkParser(include_passive_skills=include_passive_skills)
    parser.feed(html)
    return parser.items


@dataclass(frozen=True)
class GemCard:
    key: tuple[str, str]
    name: str
    tags: tuple[str, ...]
    description: str


def parse_poe2db_gem_cards(html: str) -> list[GemCard]:
    cards = []
    # The icon and the title share a slug. Active and support variants can
    # share that slug too, but have distinct, locale-independent artwork.
    for card in html.split('<div class="flex-shrink-0">')[1:]:
        icon = re.search(r'<img\b[^>]*\bsrc="([^"]+)"', card)
        title = re.search(
            r'<div class="flex-grow-1 ms-2">\s*<div><a [^>]*href="/\w+/([^"/]+)">([^<]+)</a></div>\s*'
            r'<div class="default">(.*?)</div>\s*(?:<div>[^<]*</div>)?(.*?)</div>',
            card, re.DOTALL,
        )
        if not icon or not title:
            continue
        slug, name, tags, description = title.groups()
        # Some keywords are still in Trade's [key|label] form on PoE2DB.
        text = re.sub(r"\[(?:[^\]|]+\|)?([^\]]+)\]", r"\1", strip_html(description))
        cards.append(GemCard(
            (unquote(slug), icon.group(1)), strip_html(name),
            tuple(filter(None, strip_html(tags).split(", "))), text,
        ))
    return cards


def build_gem_tooltip_localizations(
    gem_names: set[str], cards: dict[str, list[GemCard]],
) -> dict[str, Any]:
    english = [card for card in cards.get("us", []) if card.name in gem_names]
    originals: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for card in english:
        originals.setdefault(card.key, set()).add((card.name, card.description))

    def tag_index(rows: list[GemCard]) -> dict[frozenset, list[str]]:
        # Keyword hover URLs vary by locale. Match the complete set of cards
        # carrying a tag, and reject indistinguishable tags on either side.
        members: dict[str, set] = {}
        for card in rows:
            for tag in card.tags:
                members.setdefault(tag, set()).add(card.key)
        index: dict[frozenset, list[str]] = {}
        for tag, group in members.items():
            index.setdefault(frozenset(group), []).append(tag)
        return index

    english_tags = tag_index(english)
    tags: dict[str, dict[str, str]] = {}
    descriptions: dict[str, dict[str, dict[str, str]]] = {}
    for source, locale in (("cn", "zh_CN"), ("tw", "zh_TW")):
        localized = [card for card in cards.get(source, []) if card.key in originals]
        localized_tags = tag_index(localized)
        for group, terms in english_tags.items():
            labels = localized_tags.get(group, [])
            if len(terms) == len(labels) == 1 and has_translation(labels[0], terms[0]):
                tags.setdefault(terms[0], {})[locale] = labels[0]

        candidates: dict[tuple[str, str], set[str]] = {}
        for card in localized:
            source_records = originals[card.key]
            if len(source_records) == 1:
                candidates.setdefault(next(iter(source_records)), set()).add(card.description)
        for (name, text), values in sorted(candidates.items()):
            if text and len(values) == 1 and has_translation(value := next(iter(values)), text):
                descriptions.setdefault(name, {}).setdefault(text, {})[locale] = value

    return {"properties": GEM_PROPERTY_LOCALIZATIONS, "tags": dict(sorted(tags.items())), "descriptions": descriptions}


def build_item_display_metadata(
    item_names: list[str],
    english_names: dict[str, str],
    simplified_names: dict[str, str],
    traditional_names: dict[str, str],
    minimum_coverage: float = 0.95,
    *,
    prefixes: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    items: dict[str, dict[str, str]] = {}
    coverage: dict[str, dict[str, Any]] = {}
    requested_names = sorted({str(name).strip() for name in item_names if str(name).strip()})
    verified_names = [name for name in requested_names if english_names.get(name) == name]

    for name in verified_names:
        items[name] = {
            "en": name,
            "zh_CN": simplified_names.get(name) or name,
            "zh_TW": traditional_names.get(name) or name,
        }

    prefix_count = apply_verified_item_prefix_localizations(items, prefixes) if prefixes else 0
    for locale in LOCALES:
        matched = sum(1 for name, record in items.items() if has_translation(record[locale], name))
        total = len(requested_names)
        ratio = matched / total if total else 1.0
        coverage[locale] = {"matched": matched, "total": total, "ratio": round(ratio, 6)}
        if ratio < minimum_coverage:
            raise DisplayMetadataCoverageError(
                f"{locale} localized item coverage {ratio:.2%} is below the required {minimum_coverage:.2%} "
                f"({matched}/{total})"
            )
    return {"items": items, "coverage": coverage, "prefixCount": prefix_count}


TRADE_LOCALIZATION_TEXT_FIELDS = ("text", "label", "title", "placeholder", "tip")


def collect_static_trade_text_records(payload: dict[str, Any]) -> dict[str, str]:
    """Collect text from static Trade data using only object keys and stable IDs.

    Some Trade payload arrays contain entries without IDs. Their position is not an
    identity, so they are intentionally excluded instead of being aligned by index.
    """

    records: dict[str, str] = {}

    def walk(value: Any, path: tuple[str, ...]) -> None:
        if isinstance(value, list):
            for entry in value:
                if isinstance(entry, dict) and str(entry.get("id") or "").strip():
                    walk(entry, path)
            return
        if isinstance(value, dict):
            identifier = str(value.get("id") or "").strip()
            current_path = (*path, f"id={identifier}") if identifier else path
            for field in TRADE_LOCALIZATION_TEXT_FIELDS:
                text = value.get(field)
                if isinstance(text, str) and text.strip():
                    records["/".join((*current_path, field))] = text.strip()
            for key, child in value.items():
                if key in TRADE_LOCALIZATION_TEXT_FIELDS or key == "id":
                    continue
                if isinstance(child, dict):
                    walk(child, (*current_path, key))
                elif isinstance(child, list):
                    for entry in child:
                        if isinstance(entry, dict) and str(entry.get("id") or "").strip():
                            walk(entry, (*current_path, key))

    walk(payload.get("result"), ("result",))
    return records


def build_trade_static_entry_text_localizations(
    english_payload: dict[str, Any],
    simplified_payload: dict[str, Any],
    traditional_payload: dict[str, Any],
) -> dict[str, dict[str, str]]:
    """Map unambiguous static entry IDs to their regional display text."""

    english_records = collect_static_trade_text_records(english_payload)
    simplified_records = collect_static_trade_text_records(simplified_payload)
    traditional_records = collect_static_trade_text_records(traditional_payload)
    candidates: dict[str, set[tuple[str, str, str]]] = {}
    for key, english in english_records.items():
        if not key.endswith("/text") or "/id=" not in key:
            continue
        entry_id = key.rsplit("/id=", 1)[1].removesuffix("/text")
        simplified = simplified_records.get(key) or english
        traditional = traditional_records.get(key) or english
        if entry_id and english:
            candidates.setdefault(entry_id, set()).add((english, simplified, traditional))

    return {
        entry_id: {"en": english, "zh_CN": simplified, "zh_TW": traditional}
        for entry_id, records in sorted(candidates.items())
        if len(records) == 1
        for english, simplified, traditional in records
        if simplified != english or traditional != english
    }


def build_static_gem_names(
    item_names: set[str], english: dict[str, Any], simplified: dict[str, Any], traditional: dict[str, Any]
) -> dict[str, tuple[str, str]]:
    candidates: dict[str, set[tuple[str, str]]] = {}
    for stat_id, record in build_trade_static_entry_text_localizations(english, simplified, traditional).items():
        name = record["en"]
        if stat_id.startswith("uncut-") and name in item_names:
            candidates.setdefault(name, set()).add((record["zh_CN"], record["zh_TW"]))
    return {name: next(iter(values)) for name, values in candidates.items() if len(values) == 1}


def collect_filter_trade_text_records(
    payload: dict[str, Any],
) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """Collect filter copy and category option text keyed by official filter IDs."""

    records: dict[str, str] = {}
    categories: list[tuple[str, str]] = []
    for group in payload.get("result", []):
        group_id = str(group.get("id") or "").strip()
        if not group_id:
            continue
        group_path = f"group={group_id}"
        title = group.get("title")
        if isinstance(title, str) and title.strip():
            records[f"{group_path}/title"] = title.strip()
        for filter_data in group.get("filters", []):
            filter_id = str(filter_data.get("id") or "").strip()
            if not filter_id:
                continue
            filter_path = f"{group_path}/filter={filter_id}"
            for field in ("text", "title", "placeholder", "tip"):
                text = filter_data.get(field)
                if isinstance(text, str) and text.strip():
                    records[f"{filter_path}/{field}"] = text.strip()
            options = filter_data.get("option", {}).get("options", [])
            for option in options:
                option_id = option.get("id")
                option_text = option.get("text")
                if not isinstance(option_text, str) or not option_text.strip():
                    continue
                option_key = "null" if option_id is None else str(option_id).strip()
                if not option_key:
                    continue
                record_key = f"{filter_path}/option={option_key}/text"
                records[record_key] = option_text.strip()
                if group_id == "type_filters" and filter_id == "category":
                    categories.append((option_key, option_text.strip()))
    return records, categories


def collect_trade_filter_option_localizations(
    simplified_filters_payload: dict[str, Any],
    traditional_filters_payload: dict[str, Any],
    english_filters_payload: dict[str, Any] | None = None,
) -> dict[str, dict[str, dict[str, str]]]:
    """Collect selected Trade filter labels by the IDs used by the Vue client.

    The China endpoint currently omits several status options.  Keep each
    regional translation independently so the Taiwan labels remain usable.
    """

    localizations: dict[str, dict[str, dict[str, str]]] = {}
    for locale, payload in (
        ("zh_CN", simplified_filters_payload),
        ("zh_TW", traditional_filters_payload),
    ):
        for group in payload.get("result", []):
            group_id = str(group.get("id") or "").strip()
            allowed_filters = {
                "status_filters": {"status"},
                "trade_filters": {"price"},
            }.get(group_id)
            if not allowed_filters:
                continue
            for filter_data in group.get("filters", []):
                filter_id = str(filter_data.get("id") or "").strip()
                if filter_id not in allowed_filters:
                    continue
                filter_options = localizations.setdefault(f"{group_id}/{filter_id}", {})
                for option in filter_data.get("option", {}).get("options", []):
                    option_id = str(option.get("id") or "").strip()
                    text = str(option.get("text") or "").strip()
                    if option_id and text:
                        filter_options.setdefault(option_id, {})[locale] = text

    for group in (english_filters_payload or {}).get("result", []):
        group_id = str(group.get("id") or "").strip()
        allowed_filters = {
            "status_filters": {"status"},
            "trade_filters": {"price"},
        }.get(group_id)
        if not allowed_filters:
            continue
        for filter_data in group.get("filters", []):
            filter_id = str(filter_data.get("id") or "").strip()
            if filter_id not in allowed_filters:
                continue
            filter_options = localizations.setdefault(f"{group_id}/{filter_id}", {})
            for option in filter_data.get("option", {}).get("options", []):
                option_id = str(option.get("id") or "").strip()
                text = str(option.get("text") or "").strip()
                if option_id and text:
                    filter_options.setdefault(option_id, {})["en"] = text

    return {
        filter_id: {
            option_id: dict(sorted(translations.items()))
            for option_id, translations in sorted(options.items())
        }
        for filter_id, options in sorted(localizations.items())
    }


def collect_trade_league_localizations(
    english_leagues_payload: dict[str, Any],
    simplified_leagues_payload: dict[str, Any],
    traditional_leagues_payload: dict[str, Any],
) -> dict[str, dict[str, str]]:
    """Align regional league labels using the Trade API's synchronized catalogue order.

    Regional Trade APIs localize their league IDs, so no cross-server ID
    exists.  A locale is omitted unless its complete realm sequence matches
    the international catalogue exactly.
    """

    english_entries = english_leagues_payload.get("result")
    if not isinstance(english_entries, list):
        return {}

    localizations: dict[str, dict[str, str]] = {}
    for locale, payload in (
        ("zh_CN", simplified_leagues_payload),
        ("zh_TW", traditional_leagues_payload),
    ):
        localized_entries = payload.get("result")
        if not isinstance(localized_entries, list) or not localized_entries:
            continue
        aligned_english = english_entries
        if len(localized_entries) < len(english_entries):
            aligned_english = english_entries[-len(localized_entries) :]
        elif len(localized_entries) != len(english_entries):
            continue
        if any(
            not isinstance(english, dict)
            or not isinstance(localized, dict)
            or str(english.get("realm") or "").strip() != str(localized.get("realm") or "").strip()
            for english, localized in zip(aligned_english, localized_entries)
        ):
            continue
        for english, localized in zip(aligned_english, localized_entries):
            if not isinstance(english, dict) or not isinstance(localized, dict):
                continue
            league_id = str(english.get("id") or "").strip()
            text = str(localized.get("text") or "").strip()
            if league_id and text:
                localizations.setdefault(league_id, {})[locale] = text

    english_ids = {
        str(entry.get("id") or "").strip()
        for entry in english_entries
        if isinstance(entry, dict)
    }
    for league_id, texts in TRADE_LEAGUE_TEXT_OVERRIDES.items():
        if league_id in english_ids:
            record = localizations.setdefault(league_id, {})
            for locale, text in texts.items():
                if not has_translation(record.get(locale), league_id):
                    record[locale] = text

    return {league_id: dict(sorted(texts.items())) for league_id, texts in sorted(localizations.items())}


def build_trade_option_text_localizations(
    english_filters_payload: dict[str, Any],
    filter_option_localizations: dict[str, dict[str, dict[str, str]]],
    english_leagues_payload: dict[str, Any],
    league_option_localizations: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    """Map the option text rendered by selected Trade controls to its locale strings."""

    records: dict[str, dict[str, str]] = {}
    status_localizations = filter_option_localizations.get("status_filters/status", {})
    for group in english_filters_payload.get("result", []):
        if str(group.get("id") or "").strip() != "status_filters":
            continue
        for filter_data in group.get("filters", []):
            if str(filter_data.get("id") or "").strip() != "status":
                continue
            for option in filter_data.get("option", {}).get("options", []):
                option_id = str(option.get("id") or "").strip()
                english = str(option.get("text") or "").strip()
                if english:
                    records[english] = {"en": english, **status_localizations.get(option_id, {})}

    for league in english_leagues_payload.get("result", []):
        league_id = str(league.get("id") or "").strip()
        english = str(league.get("text") or "").strip()
        if english:
            records[english] = {"en": english, **league_option_localizations.get(league_id, {})}

    return dict(sorted(records.items()))


def collect_trade_filter_text_by_id(payload: dict[str, Any]) -> dict[str, str]:
    """Index visible Trade filter labels by their official filter ID."""

    labels: dict[str, str] = {}
    for group in payload.get("result", []):
        for filter_data in group.get("filters", []):
            filter_id = str(filter_data.get("id") or "").strip()
            text = str(filter_data.get("text") or "").strip()
            if filter_id and text:
                labels[filter_id] = text
    return labels


def build_trade_filter_page_localizations(
    english_filters_payload: dict[str, Any],
    page_titles: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    """Build extra Trade filter labels only after title identity is verified."""

    english_by_id = collect_trade_filter_text_by_id(english_filters_payload)
    records: dict[str, dict[str, str]] = {}
    for filter_id in TRADE_FILTER_LOCALIZATION_PAGE_SLUGS:
        english = english_by_id.get(filter_id, "")
        titles = page_titles.get(filter_id) or {}
        if not english or titles.get("en") != english:
            continue
        simplified = str(titles.get("zh_CN") or "").strip()
        traditional = str(titles.get("zh_TW") or "").strip()
        if simplified and traditional:
            records[english] = {
                "en": english,
                "zh_CN": simplified,
                "zh_TW": traditional,
            }
    return records


def build_trade_category_page_localizations(
    english_filters_payload: dict[str, Any],
    page_titles: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    """Build category labels from a stable Trade category ID and verified page titles."""

    english_categories = dict(collect_filter_trade_text_records(english_filters_payload)[1])
    records: dict[str, dict[str, str]] = {}
    for category_id in TRADE_CATEGORY_LOCALIZATION_PAGE_SLUGS:
        english = english_categories.get(category_id, "")
        titles = page_titles.get(category_id) or {}
        simplified = str(titles.get("zh_CN") or "").strip()
        traditional = str(titles.get("zh_TW") or "").strip()
        if english and simplified and traditional:
            records[category_id] = {
                "en": english,
                "zh_CN": simplified,
                "zh_TW": traditional,
            }
    return records


def build_trade_localization_metadata(
    display_metadata: dict[str, Any],
    english_static_payload: dict[str, Any],
    simplified_static_payload: dict[str, Any],
    traditional_static_payload: dict[str, Any],
    english_filters_payload: dict[str, Any],
    simplified_filters_payload: dict[str, Any],
    traditional_filters_payload: dict[str, Any],
    supplemental_strings: dict[str, dict[str, str]] | None = None,
    minimum_coverage: float = 0.95,
    supplemental_categories: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Build the rendered-text and cross-language search bundle for Trade.

    IDs are retained by the official Trade client. The output is keyed by the
    international English text only after regional strings have been aligned by
    those IDs, so runtime localization never needs to modify request payloads.
    """

    candidates: dict[str, dict[str, set[str]]] = {}
    coverage: dict[str, dict[str, int]] = {
        "zh_CN": {"matched": 0, "total": 0},
        "zh_TW": {"matched": 0, "total": 0},
    }

    def add_record(
        english: str,
        simplified: str,
        traditional: str,
        prefer_over_english: bool = False,
    ) -> None:
        en = str(english or "").strip()
        if not en:
            return
        record = candidates.setdefault(en, {"zh_CN": set(), "zh_TW": set()})
        for locale, localized in (("zh_CN", simplified), ("zh_TW", traditional)):
            coverage[locale]["total"] += 1
            value = str(localized or "").strip()
            if value:
                coverage[locale]["matched"] += 1
                if value == en and record[locale] and record[locale] != {en}:
                    continue
                if prefer_over_english and record[locale] == {en}:
                    record[locale].clear()
                record[locale].add(value)

    stat_search: list[dict[str, str]] = []
    for stat_id, record in (display_metadata.get("stats") or {}).items():
        english = str(record.get("en") or "").strip()
        simplified = str(record.get("zh_CN") or english).strip()
        traditional = str(record.get("zh_TW") or english).strip()
        add_record(english, simplified, traditional)
        if english:
            stat_search.append(
                {"id": str(stat_id), "en": english, "zh_CN": simplified, "zh_TW": traditional}
            )

    for record in (display_metadata.get("statGroups") or {}).values():
        add_record(record.get("en", ""), record.get("zh_CN", ""), record.get("zh_TW", ""))

    item_search: list[dict[str, str]] = []
    for item_name, record in (display_metadata.get("items") or {}).items():
        english = str(record.get("en") or item_name).strip()
        simplified = str(record.get("zh_CN") or english).strip()
        traditional = str(record.get("zh_TW") or english).strip()
        add_record(english, simplified, traditional)
        if english:
            item_search.append(
                {"id": english, "en": english, "zh_CN": simplified, "zh_TW": traditional}
            )

    sources = (
        (
            collect_static_trade_text_records(english_static_payload),
            collect_static_trade_text_records(simplified_static_payload),
            collect_static_trade_text_records(traditional_static_payload),
            {},
        ),
        (
            collect_filter_trade_text_records(english_filters_payload)[0],
            collect_filter_trade_text_records(simplified_filters_payload)[0],
            collect_filter_trade_text_records(traditional_filters_payload)[0],
            TRADE_FILTER_TEXT_OVERRIDES,
        ),
    )
    for english_records, simplified_records, traditional_records, overrides in sources:
        for key, english in english_records.items():
            override = overrides.get(key, {})
            add_record(
                english,
                override.get("zh_CN", simplified_records.get(key, "")),
                override.get("zh_TW", traditional_records.get(key, "")),
            )

    for english, record in (supplemental_strings or {}).items():
        add_record(
            english,
            record.get("zh_CN", ""),
            record.get("zh_TW", ""),
            prefer_over_english=True,
        )

    english_categories = collect_filter_trade_text_records(english_filters_payload)[1]
    simplified_filter_records, _ = collect_filter_trade_text_records(simplified_filters_payload)
    traditional_filter_records, _ = collect_filter_trade_text_records(traditional_filters_payload)
    category_search: list[dict[str, str]] = []
    for category_id, english in english_categories:
        key = f"group=type_filters/filter=category/option={category_id}/text"
        simplified = simplified_filter_records.get(key, "")
        traditional = traditional_filter_records.get(key, "")
        supplemental_category = (supplemental_categories or {}).get(category_id) or {}
        if supplemental_category.get("en") == english:
            if not simplified or simplified == english:
                simplified = supplemental_category.get("zh_CN", "")
            if not traditional or traditional == english:
                traditional = supplemental_category.get("zh_TW", "")
            # Native menus and category search must use the same per-locale choice.
            add_record(english, simplified, traditional, prefer_over_english=True)
        if simplified or traditional:
            category_search.append(
                {"id": category_id, "en": english, "zh_CN": simplified or english, "zh_TW": traditional or english}
            )

    ratios: dict[str, dict[str, Any]] = {}
    for locale, values in coverage.items():
        total = values["total"]
        matched = values["matched"]
        ratio = matched / total if total else 1.0
        ratios[locale] = {"matched": matched, "total": total, "ratio": round(ratio, 6)}
        if ratio < minimum_coverage:
            raise TradeLocalizationCoverageError(
                f"{locale} Trade localization coverage {ratio:.2%} is below the required "
                f"{minimum_coverage:.2%} ({matched}/{total})"
            )

    strings: dict[str, dict[str, str]] = {}
    for english, localized_values in candidates.items():
        simplified = localized_values["zh_CN"]
        traditional = localized_values["zh_TW"]
        # A visible English label may legitimately occur in several API sections.
        # Ship it only when every stable source agrees on its localized spelling.
        if len(simplified) > 1 or len(traditional) > 1 or not (simplified or traditional):
            continue
        strings[english] = {
            "en": english,
            "zh_CN": next(iter(simplified), english),
            "zh_TW": next(iter(traditional), english),
        }

    def dedupe_search(entries: list[dict[str, str]]) -> list[dict[str, str]]:
        unique: dict[tuple[str, str], dict[str, str]] = {}
        for entry in entries:
            unique.setdefault((entry["id"], entry["en"]), entry)
        return sorted(unique.values(), key=lambda entry: (entry["en"].lower(), entry["id"]))

    return {
        "version": 1,
        "strings": dict(sorted(strings.items())),
        "staticEntryTexts": build_trade_static_entry_text_localizations(
            english_static_payload,
            simplified_static_payload,
            traditional_static_payload,
        ),
        "search": {
            "items": dedupe_search(item_search),
            "stats": dedupe_search(stat_search),
            "categories": dedupe_search(category_search),
        },
        "coverage": ratios,
    }


def build_trade_item_localization_bundle(trade_localization: dict[str, Any]) -> dict[str, Any]:
    """Emit compact, ID-safe labels for native Trade search data."""

    items: dict[str, dict[str, str]] = {}
    for record in trade_localization.get("search", {}).get("items", []):
        english = str(record.get("en") or "").strip()
        simplified = str(record.get("zh_CN") or english).strip()
        traditional = str(record.get("zh_TW") or english).strip()
        if english and (simplified != english or traditional != english):
            items[english] = {"zh_CN": simplified, "zh_TW": traditional}

    stats: dict[str, dict[str, str]] = {}
    for record in trade_localization.get("search", {}).get("stats", []):
        stat_id = str(record.get("id") or "").strip()
        english = str(record.get("en") or "").strip()
        simplified = str(record.get("zh_CN") or english).strip()
        traditional = str(record.get("zh_TW") or english).strip()
        if stat_id and english and (simplified != english or traditional != english):
            stats[stat_id] = {"zh_CN": simplified, "zh_TW": traditional}

    strings: dict[str, dict[str, str]] = {}
    for english, record in (trade_localization.get("strings") or {}).items():
        key = str(english or "").strip()
        simplified = str(record.get("zh_CN") or key).strip()
        traditional = str(record.get("zh_TW") or key).strip()
        if key and (simplified != key or traditional != key):
            strings[key] = {"zh_CN": simplified, "zh_TW": traditional}

    return {
        "version": 19,
        "items": dict(sorted(items.items())),
        "stats": dict(sorted(stats.items())),
        "strings": dict(sorted(strings.items())),
    }


def apply_verified_poe2db_stat_localizations(
    stats: dict[str, dict[str, str]],
    verified_english_names: dict[str, str],
    simplified_names: dict[str, str],
    traditional_names: dict[str, str],
) -> int:
    """Fill only dual-locale stat gaps from a PoE2DB page verified in all locales."""

    applied = 0
    for record in stats.values():
        english = str(record.get("en") or "").strip()
        if (
            not english
            or record.get("zh_CN") != english
            or record.get("zh_TW") != english
            or verified_english_names.get(english) != english
        ):
            continue
        simplified = str(simplified_names.get(english) or "").strip()
        traditional = str(traditional_names.get(english) or "").strip()
        if not simplified or not traditional:
            continue
        record["zh_CN"] = simplified
        record["zh_TW"] = traditional
        if "sources" in record:
            for locale in LOCALES:
                if has_translation(record[locale], english):
                    record["sources"][locale] = "poe2db"
        applied += 1
    return applied


def apply_verified_item_prefix_localizations(
    items: dict[str, dict[str, str]],
    prefixes: dict[str, dict[str, str]],
) -> int:
    """Compose a localized item prefix only when its base name is verified."""

    applied = 0
    for record in items.values():
        english = str(record.get("en") or "").strip()
        if not english:
            continue
        for prefix, localized_prefixes in prefixes.items():
            if not english.startswith(prefix):
                continue
            base = items.get(english[len(prefix) :].strip())
            if not base:
                continue
            changed = False
            for locale, localized_prefix in localized_prefixes.items():
                if not has_translation(record.get(locale), english) and has_translation(base.get(locale), base["en"]):
                    record[locale] = f"{localized_prefix}{base[locale].strip()}"
                    changed = True
            if changed:
                applied += 1
            break
    return applied


def build_safe_numeric_trade_item_localizations(
    english_payload: dict[str, Any],
    localized_payload: dict[str, Any],
    requested_names: set[str],
) -> dict[str, str]:
    """Match localized names only when a stable group and numeric signature are unique.

    Regional trade item payloads do not provide per-entry identifiers, so matching
    list positions would be unsafe. Numeric signatures let generated parameterized
    names use the official localized item data without guessing at list order.
    """

    localized_groups = {
        str(group.get("id") or ""): group.get("entries") or []
        for group in localized_payload.get("result", [])
        if group.get("id")
    }
    candidates: dict[str, set[str]] = {}

    def index_entries(entries: list[Any]) -> dict[tuple[str, ...], list[str]]:
        indexed: dict[tuple[str, ...], list[str]] = {}
        for entry in entries:
            item_name = str(entry.get("type") or "").strip() if isinstance(entry, dict) else ""
            if not item_name:
                continue
            signature = tuple(NUMBER_RE.findall(item_name))
            if signature:
                indexed.setdefault(signature, []).append(item_name)
        return indexed

    for english_group in english_payload.get("result", []):
        group_id = str(english_group.get("id") or "")
        localized_entries = localized_groups.get(group_id)
        if not group_id or not isinstance(localized_entries, list):
            continue
        english_by_signature = index_entries(english_group.get("entries") or [])
        localized_by_signature = index_entries(localized_entries)
        for signature, english_names in english_by_signature.items():
            localized_names = localized_by_signature.get(signature, [])
            if english_names[0] in requested_names and len(english_names) == 1 and len(localized_names) == 1:
                candidates.setdefault(english_names[0], set()).add(localized_names[0])

    return {name: next(iter(names)) for name, names in candidates.items() if len(names) == 1}


def current_unique_trade_item_records(trade_items_payload: dict[str, Any]) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for group in trade_items_payload.get("result", []):
        for entry in group.get("entries", []):
            if (
                not isinstance(entry, dict)
                or not entry.get("flags", {}).get("unique")
                or entry.get("disc")
            ):
                continue
            name = str(entry.get("name") or "").strip()
            item_type = str(entry.get("type") or "").strip()
            display_name = str(entry.get("text") or "").strip()
            records.append(
                {
                    "name": name,
                    "type": item_type,
                    "display": display_name,
                    "slug": poe2db_item_slug(name) if name else "",
                }
            )
    return sorted(records, key=lambda record: (record["display"], record["type"], record["name"]))


def build_verified_unique_trade_item_localizations(
    trade_items_payload: dict[str, Any],
    pages_by_slug: dict[str, dict[str, dict[str, str]]],
    item_type_localizations: dict[str, dict[str, str]] | None = None,
    client_names: ClientItemNames | None = None,
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]], dict[str, Any]]:
    """Map current unique Trade labels and standalone titles using verified names."""

    records = current_unique_trade_item_records(trade_items_payload)
    item_type_localizations = item_type_localizations or {}
    rejections: dict[str, dict[str, set[str]]] = {"zh_CN": {}, "zh_TW": {}}
    candidates: dict[str, dict[str, set[str]]] = {}
    candidate_slugs: dict[str, set[str]] = {}
    client_candidates: dict[str, set[str | None]] = {}
    names: dict[str, dict[str, str]] = {}

    def reject(record: dict[str, str], reason: str, locales: tuple[str, ...] = ("zh_CN", "zh_TW")) -> None:
        display = record["display"] or record["name"] or "<missing Trade item name>"
        for locale in locales:
            rejections[locale].setdefault(reason, set()).add(display)

    for record in records:
        name = record["name"]
        item_type = record["type"]
        display = record["display"]
        slug = record["slug"]
        if client_names is not None and display:
            label = None
            if name and item_type and display == f"{name} {item_type}":
                label = client_names.trade_label(name, item_type)
            client_candidates.setdefault(display, set()).add(label)
        if not name or not item_type or not display or not slug:
            reject(record, "missing_trade_fields")
            continue
        if display != f"{name} {item_type}":
            reject(record, "unexpected_trade_display")
            continue

        if client_names is not None and name in client_names.names:
            names.setdefault(name, {})["zh_TW"] = client_names.names[name]
        page = pages_by_slug.get(slug) or {}
        english_fields = page.get("us") or {}
        if not english_fields:
            reject(record, "missing_page")
            continue
        if normalize_lookup_text(english_fields.get("name") or "") != normalize_lookup_text(name):
            reject(record, "name_conflict")
            continue

        candidate_slugs.setdefault(display, set()).add(slug)
        for source_locale, other_locale, output_locale in (("cn", "tw", "zh_CN"), ("tw", "cn", "zh_TW")):
            localized_fields = page.get(source_locale) or {}
            localized_name = str(localized_fields.get("name") or "").strip()
            if not has_translation(localized_name, name):
                other_name = str((page.get(other_locale) or {}).get("name") or "").strip()
                if output_locale == "zh_CN" or not has_translation(other_name, name):
                    reject(record, "missing_name_localization", (output_locale,))
                    continue
                localized_name = convert_to_traditional(other_name)

            names.setdefault(name, {}).setdefault(output_locale, localized_name)
            type_record = item_type_localizations.get(item_type) or {}
            localized_type = ""
            if str(type_record.get("en") or "").strip() == item_type:
                localized_type = str(type_record.get(output_locale) or "").strip()
            if not has_translation(localized_type, item_type) and (
                normalize_lookup_text(english_fields.get("type") or "") == normalize_lookup_text(item_type)
            ):
                localized_type = str(localized_fields.get("type") or "").strip()
            if not has_translation(localized_type, item_type):
                reject(record, "missing_type_localization", (output_locale,))
                continue
            candidates.setdefault(display, {}).setdefault(output_locale, set()).add(
                f"{localized_name} {localized_type}"
            )

    items: dict[str, dict[str, str]] = {}
    for display, localized_by_locale in candidates.items():
        if len(candidate_slugs.get(display, set())) != 1:
            for record in records:
                if record["display"] == display:
                    reject(record, "ambiguous_page_identity")
            continue
        localized = {
            locale: next(iter(values))
            for locale, values in localized_by_locale.items()
            if len(values) == 1
        }
        for locale, values in localized_by_locale.items():
            if len(values) > 1:
                for record in records:
                    if record["display"] == display:
                        reject(record, "ambiguous_localized_name", (locale,))
        if localized:
            items[display] = localized

    client_count = 0
    for display, labels in client_candidates.items():
        if len(labels) != 1:
            continue
        label = labels.pop()
        if label is None:
            continue
        localized = items.setdefault(display, {})
        localized["zh_TW"] = label
        for displays in rejections["zh_TW"].values():
            displays.discard(display)
        client_count += 1

    unmapped = {
        locale: sorted(
            {
                record["display"] or record["name"] or "<missing Trade item name>"
                for record in records
                if locale not in items.get(record["display"], {})
            }
        )
        for locale in ("zh_CN", "zh_TW")
    }
    coverage = {
        locale: {
            "mapped": len(records) - sum(
                1 for record in records if locale not in items.get(record["display"], {})
            ),
            "total": len(records),
            "ratio": round(
                (len(records) - sum(1 for record in records if locale not in items.get(record["display"], {})))
                / len(records)
                if records
                else 1.0,
                6,
            ),
        }
        for locale in ("zh_CN", "zh_TW")
    }
    return (
        dict(sorted(items.items())),
        dict(sorted(names.items())),
        {
            "coverage": coverage,
            **({"clientTraditional": client_count} if client_names is not None else {}),
            "unmappedEnglishNames": unmapped,
            "rejections": {
                locale: {
                    reason: sorted(displays)
                    for reason, displays in sorted(reasons.items())
                    if displays
                }
                for locale, reasons in rejections.items()
            },
        },
    )


def build_trade_stat_universe(trade_stats_payload: dict[str, Any]) -> tuple[list[str], list[str]]:
    patterns: set[str] = set()
    stat_ids: set[str] = set()
    for group in trade_stats_payload.get("result", []):
        for entry in group.get("entries", []):
            stat_id = entry.get("id")
            text = entry.get("text")
            if not stat_id or not text:
                continue
            pattern = canonicalize_stat_text(text)
            if pattern:
                patterns.add(pattern)
            stat_ids.add(stat_id)
    return sorted(patterns), sorted(stat_ids)


def build_trade_skill_stat_index(trade_stats_payload: dict[str, Any]) -> dict[str, set[tuple[str, str]]]:
    index: dict[str, set[tuple[str, str]]] = {}
    for group in trade_stats_payload.get("result", []):
        if group.get("id") != "skill":
            continue
        for entry in group.get("entries", []):
            stat_id = entry.get("id")
            text = entry.get("text")
            if not stat_id or not text:
                continue
            skill_name = extract_granted_skill_name(text)
            if not skill_name:
                continue
            pattern = canonicalize_stat_text(text)
            for key in granted_skill_lookup_keys(skill_name):
                index.setdefault(key, set()).add((pattern, stat_id))
    return index


def map_granted_skill_names_to_trade_stats(
    skill_names: list[str],
    trade_skill_stat_index: dict[str, set[tuple[str, str]]],
) -> tuple[list[str], list[str]]:
    patterns: set[str] = set()
    stat_ids: set[str] = set()
    for skill_name in skill_names:
        for key in granted_skill_lookup_keys(skill_name):
            for pattern, stat_id in trade_skill_stat_index.get(key, set()):
                patterns.add(pattern)
                stat_ids.add(stat_id)
    return sorted(patterns), sorted(stat_ids)


def map_affix_text_to_trade_stat_ids(
    text_html: str,
    trade_stat_index: dict[str, set[str]],
    require_local: bool = False,
) -> tuple[list[str], list[str]]:
    patterns: list[str] = []
    stat_ids: set[str] = set()
    for line in split_affix_stat_lines(text_html):
        pattern = canonicalize_stat_text(line)
        if not pattern:
            continue
        if require_local:
            matched: set[str] = set()
            for keys in tier_trade_stat_lookup_variants(line, require_local=True):
                for key in keys:
                    matched.update(trade_stat_index.get(key, set()))
            if not matched:
                continue
            variants = [pattern]
            if pattern.startswith(("+", "-")):
                variants.append(pattern[1:])
            patterns.extend(f"{variant} (Local)" for variant in variants)
            stat_ids.update(matched)
            continue
        patterns.append(pattern)
        for template in poe2db_trade_stat_templates(line):
            for key in trade_stat_lookup_keys(template):
                stat_ids.update(trade_stat_index.get(key, set()))
    return patterns, sorted(stat_ids)


def map_affix_to_trade_stat_ids(
    affix: dict[str, Any], trade_stat_index: dict[str, set[str]]
) -> tuple[list[str], list[str]]:
    text_html = affix.get("text_html") or affix.get("text", "")
    patterns, stat_ids = map_affix_text_to_trade_stat_ids(text_html, trade_stat_index)
    if is_local_affix(affix):
        local_patterns, local_stat_ids = map_affix_text_to_trade_stat_ids(
            text_html, trade_stat_index, require_local=True
        )
        patterns = sorted({*patterns, *local_patterns})
        stat_ids = sorted({*stat_ids, *local_stat_ids})
    known_stat_ids = {stat_id for ids in trade_stat_index.values() for stat_id in ids}
    tablet_source_ids = [
        stat_id
        for key in (get_affix_source(affix), *(str(value) for value in affix.get("families") or [] if value))
        for stat_id in POE2DB_TABLET_SOURCE_TRADE_STAT_IDS.get(key, [])
        if stat_id in known_stat_ids
    ]
    stat_ids = sorted(set(stat_ids).union(tablet_source_ids))
    return patterns, stat_ids


def map_trade_stat_texts_to_trade_stat_ids(
    trade_stat_texts: list[str],
    trade_stat_index: dict[str, set[str]],
    trade_stat_records: list[TradeStatRecord] | None = None,
    include_unmatched_patterns: bool = True,
    verified_keystone_names: set[str] | None = None,
) -> tuple[list[str], list[str]]:
    patterns: set[str] = set()
    stat_ids: set[str] = set()
    trade_stat_records = trade_stat_records or []
    verified_keystone_keys = {
        canonicalize_match_key(name)
        for name in verified_keystone_names or set()
        if canonicalize_match_key(name)
    }
    for trade_stat_text in trade_stat_texts:
        source_pattern = canonicalize_stat_text(trade_stat_text)
        if POE2DB_RANDOM_KEYSTONE_PASSIVE_SKILL_RE.fullmatch(source_pattern):
            for record in trade_stat_records:
                if record.key in verified_keystone_keys:
                    patterns.add(record.pattern)
                    stat_ids.add(record.stat_id)
            continue
        templates = poe2db_trade_stat_templates(trade_stat_text)
        for pattern in templates:
            matched_stat_ids: set[str] = set()
            for key in trade_stat_lookup_keys(pattern):
                matched_stat_ids.update(trade_stat_index.get(key, set()))
            wildcard_match_re = build_trade_stat_wildcard_match_re(pattern)
            if wildcard_match_re:
                for record in trade_stat_records:
                    if wildcard_match_re.match(record.key) and (
                        "[passive skill]" not in canonicalize_match_key(pattern) or "#" not in record.pattern
                    ):
                        patterns.add(record.pattern)
                        matched_stat_ids.add(record.stat_id)
            if matched_stat_ids or (include_unmatched_patterns and len(templates) == 1):
                patterns.add(pattern)
            stat_ids.update(matched_stat_ids)
    return sorted(patterns), sorted(stat_ids)


def build_trade_stat_wildcard_match_re(pattern: str) -> re.Pattern[str] | None:
    key = canonicalize_match_key(pattern)
    if "[" not in key or "]" not in key:
        return None
    placeholders = [placeholder.strip().lower() for placeholder in re.findall(r"\[([^\]]+)\]", key)]
    if not placeholders or any(placeholder not in TRADE_STAT_WILDCARD_PLACEHOLDERS for placeholder in placeholders):
        return None
    parts = re.split(r"\[[^\]]+\]", key)
    if not parts[0]:
        return None
    return re.compile(r"^" + r".+".join(re.escape(part) for part in parts) + r"$")


def dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            output.append(value)
    return output


def split_into_batches(values: list[Any], size: int) -> list[list[Any]]:
    if size < 1:
        raise ValueError("batch size must be at least 1")
    return [values[index : index + size] for index in range(0, len(values), size)]


def load_unique_item_page_cache(path: Path) -> dict[str, Any]:
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": UNIQUE_ITEM_PAGE_CACHE_VERSION, "pages": {}}
    if (
        not isinstance(cache, dict)
        or cache.get("version") != UNIQUE_ITEM_PAGE_CACHE_VERSION
        or not isinstance(cache.get("pages"), dict)
    ):
        return {"version": UNIQUE_ITEM_PAGE_CACHE_VERSION, "pages": {}}
    return cache


def write_unique_item_page_cache(path: Path, cache: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_passive_skill_page_cache(path: Path) -> dict[str, Any]:
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": PASSIVE_SKILL_PAGE_CACHE_VERSION, "pages": {}}
    if (
        not isinstance(cache, dict)
        or cache.get("version") != PASSIVE_SKILL_PAGE_CACHE_VERSION
        or not isinstance(cache.get("pages"), dict)
    ):
        return {"version": PASSIVE_SKILL_PAGE_CACHE_VERSION, "pages": {}}
    return cache


def write_passive_skill_page_cache(path: Path, cache: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


async def collect_poe2db_passive_skill_pages(
    trade_stat_texts: dict[str, str],
    workers: int,
    batch_size: int = DEFAULT_POE2DB_BATCH_SIZE,
    batch_delay_seconds: float = DEFAULT_POE2DB_BATCH_DELAY_SECONDS,
    cache: dict[str, Any] | None = None,
    cache_path: Path | None = None,
    force: bool = False,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Fetch localized passive pages referenced by official allocation stats."""

    specs = collect_trade_allocated_passive_skill_specs(trade_stat_texts)
    passive_hashes = sorted(specs)
    cache = cache if cache is not None else {"version": PASSIVE_SKILL_PAGE_CACHE_VERSION, "pages": {}}
    cached_pages = cache["pages"]
    semaphore = asyncio.Semaphore(max(1, workers))

    for passive_hash, spec in specs.items():
        if passive_hash in cached_pages:
            english = cached_pages[passive_hash].get("us") or {}
            if normalize_lookup_text(english.get("name") or "") != normalize_lookup_text(spec["name"]):
                del cached_pages[passive_hash]

    def has_current_page(passive_hash: str, locale: str) -> bool:
        page = (cached_pages.get(passive_hash) or {}).get(locale) or {}
        return bool(
            str(page.get("hash") or "").strip() == passive_hash
            and str(page.get("name") or "").strip()
            and (locale == "us" or has_translation(page["name"], specs[passive_hash]["name"]))
            and isinstance(page.get("effects"), list)
            and page["effects"]
        )

    missing_locales_by_hash = {
        passive_hash: tuple(
            locale for locale in ("us", "cn", "tw") if force or not has_current_page(passive_hash, locale)
        )
        for passive_hash in passive_hashes
    }
    missing_hashes = [passive_hash for passive_hash, locales in missing_locales_by_hash.items() if locales]

    async with build_async_client(max_connections=max(1, workers)) as client:
        async def fetch_page(passive_hash: str, locale: str) -> tuple[str, str, dict[str, Any]]:
            slug = specs[passive_hash]["slug"]
            url = f"https://poe2db.tw/{locale}/{slug}"
            for attempt in range(3):
                try:
                    async with semaphore:
                        return passive_hash, locale, parse_poe2db_passive_skill_page(
                            await fetch_text(client, url),
                            passive_hash,
                        )
                except Exception as error:
                    if attempt == 2:
                        print(f"[build_extension_data] failed to fetch passive skill page {url}: {error}", file=sys.stderr)
                        return passive_hash, locale, {}
                    await asyncio.sleep(attempt + 1)

        batches = split_into_batches(missing_hashes, batch_size)
        for index, hash_batch in enumerate(batches):
            for passive_hash, locale, page in await asyncio.gather(
                *(
                    fetch_page(passive_hash, locale)
                    for passive_hash in hash_batch
                    for locale in missing_locales_by_hash[passive_hash]
                )
            ):
                if page:
                    cached_pages.setdefault(passive_hash, {})[locale] = page
            if cache_path:
                write_passive_skill_page_cache(cache_path, cache)
            if index + 1 < len(batches):
                await asyncio.sleep(batch_delay_seconds)

    return {
        locale: {
            passive_hash: (cached_pages.get(passive_hash) or {}).get(locale, {})
            for passive_hash in passive_hashes
        }
        for locale in ("us", "cn", "tw")
    }


def merge_extra_artifacts(*artifacts_by_slug: dict[str, list[str]]) -> dict[str, list[str]]:
    merged: dict[str, set[str]] = {}
    for artifacts in artifacts_by_slug:
        for page_slug, values in artifacts.items():
            merged.setdefault(page_slug, set()).update(values)
    return {page_slug: sorted(values) for page_slug, values in merged.items()}


async def collect_page_html_artifacts(
    page_urls: list[str],
    workers: int,
    item_class_codes_by_slug: dict[str, str | None] | None = None,
    batch_size: int = DEFAULT_POE2DB_BATCH_SIZE,
    batch_delay_seconds: float = DEFAULT_POE2DB_BATCH_DELAY_SECONDS,
) -> dict[str, PageHtmlArtifacts]:
    semaphore = asyncio.Semaphore(max(1, workers))
    item_class_codes_by_slug = item_class_codes_by_slug or {}

    async def task(page_url: str, client: Any) -> tuple[str, PageHtmlArtifacts]:
        for attempt in range(3):
            try:
                async with semaphore:
                    html = await fetch_text(client, page_url)
                break
            except Exception:
                if attempt == 2:
                    raise
                await asyncio.sleep(attempt + 1)
        page_slug = page_slug_from_url(page_url)
        return page_slug, parse_page_html_artifacts(
            html,
            item_class_codes_by_slug.get(page_slug),
        )

    batches = split_into_batches(page_urls, batch_size)
    results: list[tuple[str, PageHtmlArtifacts]] = []
    async with build_async_client(max_connections=max(1, workers)) as client:
        for index, page_urls_batch in enumerate(batches):
            results.extend(await asyncio.gather(*(task(page_url, client) for page_url in page_urls_batch)))
            if index + 1 < len(batches):
                await asyncio.sleep(batch_delay_seconds)
    return dict(results)


def map_item_mod_texts_to_trade_stats(
    item_mod_texts: list[str],
    trade_stat_index: dict[str, set[str]],
    trade_stat_records: list[TradeStatRecord],
    verified_keystone_names: set[str] | None = None,
    trade_skill_stat_index: dict[str, set[tuple[str, str]]] | None = None,
) -> tuple[list[str], list[str]]:
    _, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
        item_mod_texts,
        trade_stat_index,
        trade_stat_records,
        include_unmatched_patterns=False,
        verified_keystone_names=verified_keystone_names,
    )
    patterns = {record.pattern for record in trade_stat_records if record.stat_id in stat_ids}
    if trade_skill_stat_index:
        skill_patterns, skill_stat_ids = map_granted_skill_names_to_trade_stats(
            [skill for text in item_mod_texts if (skill := extract_granted_skill_name(text))],
            trade_skill_stat_index,
        )
        patterns.update(skill_patterns)
        stat_ids = sorted(set(stat_ids).union(skill_stat_ids))
    return sorted(patterns), stat_ids


def build_unique_item_type_artifacts(
    trade_items_payload: dict[str, Any],
    unique_item_page_cache: dict[str, Any],
    trade_stat_index: dict[str, set[str]],
    trade_stat_records: list[TradeStatRecord],
    verified_keystone_names: set[str] | None = None,
    trade_skill_stat_index: dict[str, set[tuple[str, str]]] | None = None,
) -> tuple[dict[str, str], dict[str, dict[str, list[str]]]]:
    """Union verified unique stats by the official Trade base type."""

    aliases: dict[str, set[str]] = {}
    patterns_by_type: dict[str, set[str]] = {}
    stat_ids_by_type: dict[str, set[str]] = {}
    cached_pages = unique_item_page_cache.get("pages") or {}

    for record in current_unique_trade_item_records(trade_items_payload):
        item_type = normalize_lookup_text(record["type"])
        if not item_type:
            continue
        for alias in (record["display"], f'{record["name"]} {record["type"]}'):
            normalized_alias = normalize_lookup_text(alias)
            if normalized_alias:
                aliases.setdefault(normalized_alias, set()).add(item_type)

        cached_item = (cached_pages.get(record["slug"]) or {}).get("us") or {}
        if cached_item.get("itemModTextsVersion") != UNIQUE_ITEM_MOD_TEXTS_CACHE_VERSION:
            continue
        item_mod_texts = cached_item.get("itemModTexts")
        if not isinstance(item_mod_texts, list):
            continue
        patterns, stat_ids = map_item_mod_texts_to_trade_stats(
            item_mod_texts,
            trade_stat_index,
            trade_stat_records,
            verified_keystone_names,
            trade_skill_stat_index,
        )
        patterns_by_type.setdefault(item_type, set()).update(patterns)
        stat_ids_by_type.setdefault(item_type, set()).update(stat_ids)

    unique_aliases = {
        alias: next(iter(item_types))
        for alias, item_types in aliases.items()
        if len(item_types) == 1
    }
    artifacts = {
        item_type: {
            "allowedPatterns": sorted(patterns_by_type.get(item_type, set())),
            "allowedStatIds": sorted(stat_ids_by_type.get(item_type, set())),
        }
        for item_type in sorted(set(patterns_by_type) | set(stat_ids_by_type))
    }
    return unique_aliases, artifacts


def add_verified_unique_item_localized_selection_aliases(
    item_name_to_selection: dict[str, dict[str, str]],
    unique_item_type_by_name: dict[str, str],
    unique_item_localizations: dict[str, dict[str, str]],
) -> None:
    """Reuse verified localized unique labels for selection and type lookups."""

    for english, localized_values in unique_item_localizations.items():
        english_key = normalize_lookup_text(english)
        selection = item_name_to_selection.get(english_key)
        unique_item_type = unique_item_type_by_name.get(english_key)
        if not selection or not unique_item_type:
            continue
        for localized in localized_values.values():
            localized_key = normalize_lookup_text(localized)
            if not localized_key:
                continue
            existing_selection = item_name_to_selection.get(localized_key)
            if existing_selection not in (None, selection):
                continue
            item_name_to_selection[localized_key] = selection
            existing_type = unique_item_type_by_name.get(localized_key)
            if existing_type in (None, unique_item_type):
                unique_item_type_by_name[localized_key] = unique_item_type


def add_exact_item_localized_selection_aliases(
    item_name_to_selection: dict[str, dict[str, str]],
    item_localizations: dict[str, dict[str, str]],
) -> None:
    """Add verified regional names for exact item categories."""

    for category_id, spec in EXACT_ITEM_CATEGORY_SPECS.items():
        selection = {"kind": "page", "id": category_id}
        for english in spec["itemNames"]:
            for localized in (item_localizations.get(english) or {}).values():
                localized_key = normalize_lookup_text(localized)
                if localized_key and item_name_to_selection.get(localized_key) in (None, selection):
                    item_name_to_selection[localized_key] = selection


def collect_base_item_mod_stat_artifacts(
    page_html_artifacts_by_slug: dict[str, PageHtmlArtifacts],
    trade_stat_index: dict[str, set[str]],
    trade_stat_records: list[TradeStatRecord],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    patterns_by_slug: dict[str, list[str]] = {}
    stat_ids_by_slug: dict[str, list[str]] = {}
    for page_slug, page_html_artifacts in page_html_artifacts_by_slug.items():
        patterns, stat_ids = map_item_mod_texts_to_trade_stats(
            page_html_artifacts.base_item_mod_texts,
            trade_stat_index,
            trade_stat_records,
        )
        if patterns:
            patterns_by_slug[page_slug] = patterns
        if stat_ids:
            stat_ids_by_slug[page_slug] = stat_ids
    return patterns_by_slug, stat_ids_by_slug


async def collect_unique_item_stat_artifacts(
    unique_item_names_by_page: dict[str, list[str]],
    trade_stat_index: dict[str, set[str]],
    trade_stat_records: list[TradeStatRecord],
    workers: int,
    batch_size: int = DEFAULT_POE2DB_BATCH_SIZE,
    batch_delay_seconds: float = DEFAULT_POE2DB_BATCH_DELAY_SECONDS,
    cache: dict[str, Any] | None = None,
    cache_path: Path | None = None,
    force: bool = False,
    verified_keystone_names: set[str] | None = None,
    trade_skill_stat_index: dict[str, set[tuple[str, str]]] | None = None,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    semaphore = asyncio.Semaphore(max(1, workers))
    patterns_by_page: dict[str, set[str]] = {}
    stat_ids_by_page: dict[str, set[str]] = {}
    cache = cache if cache is not None else {"version": UNIQUE_ITEM_PAGE_CACHE_VERSION, "pages": {}}
    cached_pages = cache["pages"]
    page_categories_by_item_slug: dict[str, set[str]] = {}
    for page_slug, item_names in unique_item_names_by_page.items():
        for item_name in item_names:
            item_slug = poe2db_item_slug(item_name)
            if item_slug:
                page_categories_by_item_slug.setdefault(item_slug, set()).add(page_slug)

    def add_item_mod_texts(item_slug: str, item_mod_texts: list[str]) -> None:
        patterns, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            item_mod_texts,
            trade_stat_index,
            trade_stat_records,
            include_unmatched_patterns=False,
            verified_keystone_names=verified_keystone_names,
        )
        if trade_skill_stat_index:
            skill_patterns, skill_stat_ids = map_granted_skill_names_to_trade_stats(
                [skill for text in item_mod_texts if (skill := extract_granted_skill_name(text))],
                trade_skill_stat_index,
            )
            patterns = sorted(set(patterns).union(skill_patterns))
            stat_ids = sorted(set(stat_ids).union(skill_stat_ids))
        for page_slug in page_categories_by_item_slug[item_slug]:
            patterns_by_page.setdefault(page_slug, set()).update(patterns)
            stat_ids_by_page.setdefault(page_slug, set()).update(stat_ids)

    def has_current_item_mod_texts(item_slug: str) -> bool:
        cached_us_page = (cached_pages.get(item_slug) or {}).get("us") or {}
        return (
            isinstance(cached_us_page.get("itemModTexts"), list)
            and cached_us_page.get("itemModTextsVersion") == UNIQUE_ITEM_MOD_TEXTS_CACHE_VERSION
        )

    missing_item_slugs = [
        item_slug
        for item_slug in page_categories_by_item_slug
        if force or not has_current_item_mod_texts(item_slug)
    ]

    for item_slug in page_categories_by_item_slug:
        cached_item_mod_texts = (cached_pages.get(item_slug) or {}).get("us", {}).get("itemModTexts")
        if not force and has_current_item_mod_texts(item_slug):
            add_item_mod_texts(item_slug, cached_item_mod_texts)

    async def task(item_slug: str, client: Any) -> tuple[str, list[str] | None, dict[str, str]]:
        item_url = urljoin(POE2DB_ITEM_ROOT_URL, item_slug)
        for attempt in range(3):
            try:
                async with semaphore:
                    html = await fetch_text(client, item_url)
                artifacts = parse_page_html_artifacts(html)
                return item_slug, artifacts.item_mod_texts, parse_poe2db_unique_item_fields(html)
            except Exception as error:
                if attempt == 2:
                    print(f"[build_extension_data] failed to fetch unique item page {item_url}: {error}", file=sys.stderr)
                    return item_slug, None, {}
                await asyncio.sleep(attempt + 1)

    async with build_async_client(max_connections=max(1, workers)) as client:
        batches = split_into_batches(missing_item_slugs, batch_size)
        for index, item_slug_batch in enumerate(batches):
            for item_slug, item_mod_texts, fields in await asyncio.gather(
                *(task(item_slug, client) for item_slug in item_slug_batch)
            ):
                if item_mod_texts is None:
                    continue
                cached_item = cached_pages.setdefault(item_slug, {})
                cached_item["us"] = {
                    **(cached_item.get("us") or {}),
                    **fields,
                    "itemModTexts": item_mod_texts,
                    "itemModTextsVersion": UNIQUE_ITEM_MOD_TEXTS_CACHE_VERSION,
                }
                add_item_mod_texts(item_slug, item_mod_texts)
            if cache_path:
                write_unique_item_page_cache(cache_path, cache)
            if index + 1 < len(batches):
                await asyncio.sleep(batch_delay_seconds)

    return (
        {page_slug: sorted(patterns) for page_slug, patterns in patterns_by_page.items()},
        {page_slug: sorted(stat_ids) for page_slug, stat_ids in stat_ids_by_page.items()},
    )


async def fetch_trade_stats(url: str) -> dict[str, Any]:
    async with build_async_client(max_connections=1) as client:
        return json.loads(await fetch_text(client, url))


async def fetch_trade_items(url: str) -> dict[str, Any]:
    async with build_async_client(max_connections=1) as client:
        return json.loads(await fetch_text(client, url))


async def fetch_simplified_trade_data(url: str) -> dict[str, Any] | None:
    try:
        payload = await fetch_trade_stats(url)
        if not isinstance(payload, dict) or not isinstance(payload.get("result"), (list, dict)) or not payload["result"]:
            raise ValueError("missing Trade catalogue")
        return payload
    except (RequestException, ValueError) as error:
        print(f"[build_extension_data] {url}: {error}; Simplified Chinese Trade catalogue unavailable", file=sys.stderr)
        return None


def magic_mod_names(affixes: list[dict[str, Any]]) -> dict[tuple, str]:
    # Tags distinguish resources within one family. Roll ranges distinguish a chance from a fixed count.
    names: dict[tuple, set[str]] = {}
    for mod in affixes:
        if mod["affix_group"] != "normal" or not mod["families"] or not mod["name"]:
            continue
        key = (mod["generation_type_id"], mod["required_level"], mod["item_class_id"],
               tuple(mod["families"]), tuple(mod["spawn_on"]), tuple(sorted(mod["fossil_tags"])),
               tuple(sorted(extract_rollable_ranges(mod["text_html"]))))
        names.setdefault(key, set()).add(mod["name"])
    return {key: next(iter(labels)) for key, labels in names.items() if len(labels) == 1}


async def collect_magic_names(split_dir: Path, workers: int, locale: str) -> dict[str, Any]:
    pages = json.loads((split_dir / "index.json").read_text(encoding="utf-8"))["pages"]
    rows = {str(generation): [] for generation in MAGIC_NAME_GENERATIONS.values()}
    by_page = {}
    semaphore = asyncio.Semaphore(max(1, workers))
    async with build_async_client(max_connections=max(1, workers)) as client:
        async def collect(page: dict[str, Any]) -> None:
            english = magic_mod_names(json.loads((split_dir / page["file"]).read_text(encoding="utf-8"))["affixes"])
            if not english:
                return
            url = f"https://poe2db.tw/{locale}/{page_slug_from_url(page['page_url'])}"
            payload = await fetch_and_parse_page(client, url, semaphore)
            localized = magic_mod_names(flatten_affixes(url, payload))
            candidates = {generation: {} for generation in rows}
            for key, name in english.items():
                generation, level = key[:2]
                if generation in rows:
                    value = localized.get(key, "")
                    rows[generation].append((name, level, value))
                    candidates[generation].setdefault(name, set()).add(value)
            by_page[page["page_slug"]] = candidates

        await asyncio.gather(*(collect(page) for page in pages))
    names = {part: magic_name_translations(rows[str(generation)]) for part, generation in MAGIC_NAME_GENERATIONS.items()}
    # Some listing mods omit their level. A name may still be unique within its equipment page.
    scoped = {}
    for slug, candidates in sorted(by_page.items()):
        for part, generation in MAGIC_NAME_GENERATIONS.items():
            for name, labels in candidates[str(generation)].items():
                if len(labels) == 1 and has_translation(next(iter(labels)), name):
                    scoped.setdefault(slug, {}).setdefault(part, {})[name] = next(iter(labels))
    return {**names, "byPage": scoped}


def index_magic_names_by_stat(magic: dict[str, Any], split_dir: Path, trade_stat_index: dict[str, set[str]]) -> None:
    # Some pages have incomplete mod pools. Reuse a verified name only for the same
    # generation, level and unambiguous Trade effect, including its Local distinction.
    candidates = {locale: {} for locale in magic}
    for page in json.loads((split_dir / "index.json").read_text(encoding="utf-8"))["pages"]:
        slug = page["page_slug"]
        parts = {locale: names.get("byPage", {}).get(slug, {}) for locale, names in magic.items()}
        if not any(parts.values()):
            continue
        for mod in json.loads((split_dir / page["file"]).read_text(encoding="utf-8"))["affixes"]:
            if mod["affix_group"] != "normal" or not mod.get("required_level"):
                continue
            part = {"1": "prefixes", "2": "suffixes"}.get(mod["generation_type_id"])
            labels = {locale: group.get(part, {}).get(mod["name"]) for locale, group in parts.items()}
            if not any(labels.values()):
                continue
            ids = get_tier_trade_stat_ids(mod["text_html"], trade_stat_index, "explicit", require_local=is_local_affix(mod))
            if len(ids) != 1:
                continue
            key = f'{mod["name"]}|{mod["required_level"]}|{next(iter(ids))}'
            for locale, label in labels.items():
                if label:
                    candidates[locale].setdefault(part, {}).setdefault(key, set()).add(label)
    for locale, groups in candidates.items():
        magic[locale]["byStat"] = {
            part: {key: next(iter(values)) for key, values in sorted(entries.items()) if len(values) == 1}
            for part, entries in groups.items()
        }


def build_result_effect_texts(records: dict[str, list[Poe2dbStatSourceRecord]]) -> dict[str, dict[str, str]]:
    # A heading and an unscaled effect may share a section on the same card.
    groups = {}
    for locale, entries in records.items():
        for entry in entries:
            if entry.page_slug not in POPUP_EFFECT_PAGES or not entry.item_key:
                continue
            key = (poe2db_stat_source_identity(entry), entry.is_bonded_header)
            groups.setdefault(key, {}).setdefault(locale, set()).add(entry.text)
    candidates = {}
    for (_, is_header), group in groups.items():
        if len(group.get("us", ())) != 1:
            continue
        english = next(iter(group["us"]))
        if english.endswith(":") and not is_header:
            continue
        for region, locale in (("cn", "zh_CN"), ("tw", "zh_TW")):
            labels = group.get(region, set())
            if len(labels) == 1:
                candidates.setdefault(english, {}).setdefault(locale, set()).update(labels)
                scope, sep, _ = english.partition(": ")
                localized_scope, marker, _ = next(iter(labels)).partition(": ")
                if sep and marker:
                    candidates.setdefault(scope + ":", {}).setdefault(locale, set()).add(localized_scope + ":")
    result = {}
    for english, labels in sorted(candidates.items()):
        for locale, values in labels.items():
            if len(values) == 1 and has_translation(label := next(iter(values)), english):
                result.setdefault(english, {})[locale] = label
    return result


def build_result_stat_variants(
    groups: dict[str, list[dict[str, str]]], stats: list[dict[str, str]],
) -> dict[str, dict[str, str]]:
    catalog = {canonicalize_stat_text(stat["en"]) for stat in stats}
    result = {}
    for locale, descriptions in groups.items():
        variants = {}
        for group in descriptions:
            if not any(canonicalize_stat_text(en) in catalog for en in group):
                continue
            for en, text in group.items():
                if canonicalize_stat_text(en) not in catalog:
                    variants.setdefault(en, set()).add(text)
        for en, labels in variants.items():
            if len(labels) == 1:
                result.setdefault(en, {})[locale] = next(iter(labels))
    return dict(sorted(result.items()))


def build_popup_localizations(
    client: ClientItemNames | None, previous: dict[str, Any], magic: dict[str, Any],
    granted_skills: dict[str, dict[str, str]], stats: list[dict[str, str]],
    item_pages: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    variants = previous.get("resultStatVariants", {})
    flavour = {locale: dict(labels) for locale, labels in previous.get("flavourText", {}).items()}
    # Keep result-only terms separate from the filter catalogue (e.g. Relic and Spear).
    properties = {key: dict(fields) for key, fields in previous.get("itemProperties", {}).items()}
    if client:
        magic["zh_TW"].update(client.magic_names)
        variants = build_result_stat_variants(client.stat_variants, stats)
        flavour.setdefault("zh_TW", {}).update(client.flavour_text)
        properties["zh_TW"] = dict(client.properties)
        for name, labels in granted_skills.items():
            if name in client.skills:
                labels["zh_TW"] = client.skills[name]
    # Pages are paired by the same item slug. A conflicting English quotation is not a safe key.
    for region, locale in (("cn", "zh_CN"), ("tw", "zh_TW")):
        candidates = {}
        for page in item_pages.values():
            english = " ".join(page.get("us", {}).get("flavourText", "").split())
            label = page.get(region, {}).get("flavourText", "")
            if english and has_translation(label, english):
                candidates.setdefault(english, set()).add(label)
        labels = flavour.setdefault(locale, {})
        for english, options in candidates.items():
            if len(options) == 1:
                labels.setdefault(english, next(iter(options)))
        flavour[locale] = dict(sorted(labels.items()))
        names = magic.get(locale, {})
        scoped = {}
        for slug, parts in names.get("byPage", {}).items():
            for part, labels in parts.items():
                for name, label in labels.items():
                    if name not in names.get(part, {}):
                        scoped.setdefault(slug, {}).setdefault(part, {})[name] = label
        names["byPage"] = scoped
        fields = properties.setdefault(locale, {})
        fields["Str"] = GEM_PROPERTY_LOCALIZATIONS["Str"][locale]
        fields["Flask"] = "药剂" if locale == "zh_CN" else "藥劑"
        fields["Coin"] = "硬币" if locale == "zh_CN" else "硬幣"
        fields["Kalguuran Flask"] = "卡古兰药剂" if locale == "zh_CN" else "卡爾葛藥劑"
        # Support categories can differ from gem names (PoE2DB Magnified_Area_I).
        fields["Increased Area of Effect"] = "效果区域扩大" if locale == "zh_CN" else "增加效果範圍"
    # Item property names from the Chinese Trade filters and PoE2DB jewel and shield cards.
    properties["zh_CN"].update({
        "Monster Level": "怪物等级", "Revives Available": "可用挑战次数", "Pack Size": "怪物群大小",
        "Limited to": "仅限", "Unidentified": "未鉴定", "(Tier {0})": "（{0} 阶）",
        "Radius": "范围", "Small": "小", "Medium": "中", "Large": "大",
    })
    # Catalysts qualify Quality by the modifier family, irrespective of the item class.
    for name, cn, tw in (
        ("Life", "生命", "生命"), ("Mana", "魔力", "魔力"), ("Defence", "防御", "防禦"),
        ("Physical", "物理", "物理"), ("Fire", "火焰", "火焰"), ("Cold", "冰霜", "冰冷"),
        ("Lightning", "闪电", "閃電"), ("Chaos", "混沌", "混沌"), ("Attack", "攻击", "攻擊"),
        ("Caster", "施法", "施法"), ("Speed", "速度", "速度"), ("Attribute", "属性", "能力值"),
        ("Minion", "召唤生物", "召喚物"),
    ):
        properties["zh_CN"][f"Quality ({name} Modifiers)"] = f"品质（{cn}类词缀）"
        properties["zh_TW"][f"Quality ({name} Modifiers)"] = f"品質（{tw}詞綴）"
    # PoE2DB /cn/Life_Flasks, Mana_Flasks and Charms item cards.
    properties["zh_CN"].update({
        "Recovers {0} Life over {1} Seconds": "{1} 秒内回复 {0} 生命",
        "Recovers {0} Mana over {1} Seconds": "{1} 秒内回复 {0} 魔力",
        "Lasts {0} Seconds": "持续 {0} 秒",
        "Consumes {0} of {1} Charges on use": "每次使用会从 {1} 充能次数中消耗 {0} 次",
        "Currently has {0} Charges": "目前有 {0} 充能次数",
    })
    return {"magicItemNames": magic, "grantedSkillNames": granted_skills, "itemProperties": properties,
            "resultStatVariants": variants, "flavourText": flavour}


async def collect_granted_skill_names(names: set[str], workers: int) -> dict[str, dict[str, str]]:
    # Some built-in skills have no searchable Trade stat or level.
    english, simplified, traditional = await collect_localized_item_names(sorted(names), [], workers)
    return {
        name: {locale: labels[name] for locale, labels in (("zh_CN", simplified), ("zh_TW", traditional))
               if has_translation(labels.get(name), name)}
        for name in sorted(names) if english.get(name) == name
    }


async def localize_granted_trade_skills(stats: dict[str, Any], previous: dict[str, Any], workers: int) -> None:
    def needs_translation(stat_id: str, record: dict[str, Any]) -> bool:
        prior = previous.get(stat_id, {})
        return any(
            not has_translation(record.get(locale), record["en"])
            and (prior.get("en") != record["en"] or not has_reusable_stat_translation(prior, locale, record["en"]))
            for locale in LOCALES
        )

    names_by_id = {
        stat_id: record["en"].removeprefix("Grants Skill: Level # ")
        for stat_id, record in stats.items()
        if stat_id.startswith("skill.")
        and record["en"].startswith("Grants Skill: Level # ")
        and needs_translation(stat_id, record)
    }
    if not names_by_id:
        return
    english, simplified, traditional = await collect_localized_item_names(
        sorted(set(names_by_id.values())),
        [f"{POE2DB_ITEM_ROOT_URL}{slug}" for slug in ("Skill_Gems", "Gem", "Traps", "Staves", "Wands")],
        workers,
    )
    for stat_id, name in names_by_id.items():
        if english.get(name) != name:
            continue
        record = stats[stat_id]
        for locale, names, prefix in (
            ("zh_CN", simplified, "获得技能：等级 # "),
            ("zh_TW", traditional, "賦予技能: 等級 # "),
        ):
            if not has_translation(record.get(locale), record["en"]) and has_translation(names.get(name), name):
                record[locale] = prefix + names[name]
                record["sources"][locale] = "poe2db_skill_name"


async def collect_poe2db_unique_item_pages(
    trade_items_payload: dict[str, Any],
    workers: int,
    batch_size: int = DEFAULT_POE2DB_BATCH_SIZE,
    batch_delay_seconds: float = DEFAULT_POE2DB_BATCH_DELAY_SECONDS,
    cache: dict[str, Any] | None = None,
    cache_path: Path | None = None,
    force: bool = False,
) -> dict[str, dict[str, dict[str, str]]]:
    """Fetch the same verified item-page slug in all supported PoE2DB locales."""

    slugs = sorted({record["slug"] for record in current_unique_trade_item_records(trade_items_payload) if record["slug"]})
    cache = cache if cache is not None else {"version": UNIQUE_ITEM_PAGE_CACHE_VERSION, "pages": {}}
    cached_pages = cache["pages"]
    semaphore = asyncio.Semaphore(max(1, workers))

    def has_fields(page: dict[str, Any], locale: str) -> bool:
        fields = page.get(locale) or {}
        # A fetched card may have no quotation. Older caches never inspected this field.
        if not fields.get("name") or "flavourText" not in fields:
            return False
        if locale != "us":
            return has_translation(fields["name"], (page.get("us") or {}).get("name", ""))
        return (
            isinstance(fields.get("itemModTexts"), list)
            and fields.get("itemModTextsVersion") == UNIQUE_ITEM_MOD_TEXTS_CACHE_VERSION
        )

    async with build_async_client(max_connections=max(1, workers)) as client:
        async def fetch_page(slug: str, locale: str) -> tuple[str, str, dict[str, Any]]:
            url = f"https://poe2db.tw/{locale}/{slug}"
            for attempt in range(3):
                try:
                    async with semaphore:
                        html = await fetch_text(client, url)
                    fields = parse_poe2db_unique_item_fields(html)
                    if fields:
                        fields["flavourText"] = parse_flavour_text(html)
                    if locale == "us":
                        fields["itemModTexts"] = parse_page_html_artifacts(html).item_mod_texts
                        fields["itemModTextsVersion"] = UNIQUE_ITEM_MOD_TEXTS_CACHE_VERSION
                    return slug, locale, fields
                except Exception as error:
                    if attempt == 2:
                        print(f"[build_extension_data] failed to fetch unique item page {url}: {error}", file=sys.stderr)
                        return slug, locale, {}
                    await asyncio.sleep(attempt + 1)

        missing_locales_by_slug = {
            slug: tuple(
                locale
                for locale in ("us", "cn", "tw")
                if force or not has_fields(cached_pages.get(slug) or {}, locale)
            )
            for slug in slugs
        }
        missing_slugs = [slug for slug, locales in missing_locales_by_slug.items() if locales]
        batches = split_into_batches(missing_slugs, batch_size)
        for index, slug_batch in enumerate(batches):
            for slug, locale, fields in await asyncio.gather(
                *(fetch_page(slug, locale) for slug in slug_batch for locale in missing_locales_by_slug[slug])
            ):
                if fields:
                    cached_pages.setdefault(slug, {})[locale] = fields
            if cache_path:
                write_unique_item_page_cache(cache_path, cache)
            if index + 1 < len(batches):
                await asyncio.sleep(batch_delay_seconds)
    return {slug: cached_pages.get(slug, {}) for slug in slugs}


async def collect_poe2db_stat_source_records(
    page_slugs: tuple[str, ...],
    workers: int,
) -> dict[str, list[Poe2dbStatSourceRecord]]:
    """Fetch source pages in each locale without relying on card position."""

    records_by_locale: dict[str, list[Poe2dbStatSourceRecord]] = {locale: [] for locale in ("us", "cn", "tw")}
    semaphore = asyncio.Semaphore(max(1, workers))

    async with build_async_client(max_connections=max(1, workers)) as client:
        async def fetch_page(locale: str, page_slug: str) -> tuple[str, list[Poe2dbStatSourceRecord]]:
            url = f"https://poe2db.tw/{locale}/{page_slug}"
            try:
                async with semaphore:
                    html = await fetch_text(client, url)
                return locale, parse_poe2db_stat_source_records(html, page_slug)
            except Exception as error:
                print(f"[build_extension_data] failed to fetch localized stat source {url}: {error}", file=sys.stderr)
                return locale, []

        tasks = [
            fetch_page(locale, page_slug)
            for page_slug in page_slugs
            for locale in ("us", "cn", "tw")
        ]
        for locale, records in await asyncio.gather(*tasks):
            records_by_locale[locale].extend(records)

    return records_by_locale


async def collect_localized_item_names(
    item_names: list[str],
    page_urls: list[str],
    workers: int,
    allow_item_page_fallback: bool = True,
    include_passive_skills: bool = False,
    gem_cards: dict[str, list[GemCard]] | None = None,
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    locales = ("us", "cn", "tw")
    items_by_locale: dict[str, dict[str, tuple[str, str]]] = {locale: {} for locale in locales}

    async with build_async_client(max_connections=max(1, workers)) as client:
        async def fetch_html(url: str) -> str:
            error: Exception | None = None
            for attempt in range(3):
                try:
                    return await fetch_text(client, url)
                except Exception as caught:
                    error = caught
                    if attempt < 2:
                        await asyncio.sleep(attempt + 1)
            raise error or RuntimeError(f"Unable to fetch {url}")

        async def fetch_page(page_url: str, locale: str) -> tuple[str, dict[str, tuple[str, str]]]:
            page_slug = page_slug_from_url(page_url)
            url = f"https://poe2db.tw/{locale}/{page_slug}"
            try:
                html = await fetch_html(url)
                if gem_cards is not None and page_slug == "Gem":
                    gem_cards[locale] = parse_poe2db_gem_cards(html)
                return locale, parse_poe2db_item_name_slugs(
                    html,
                    include_passive_skills=include_passive_skills,
                )
            except Exception as error:
                print(f"[build_extension_data] failed to fetch localized item category {url}: {error}", file=sys.stderr)
                return locale, {}

        tasks = [
            fetch_page(f"https://poe2db.tw/us/{page_slug}", locale)
            for page_slug in sorted({page_slug_from_url(page_url) for page_url in page_urls})
            for locale in locales
        ]
        for locale, items in await asyncio.gather(*tasks):
            for normalized_name, item in items.items():
                items_by_locale[locale].setdefault(normalized_name, item)

        english_names: dict[str, str] = {}
        simplified_names: dict[str, str] = {}
        traditional_names: dict[str, str] = {}
        localized_by_slug = {
            locale: {slug: name for name, slug in records.values()}
            for locale, records in items_by_locale.items()
        }
        pending: list[tuple[str, str, str]] = []
        for item_name in item_names:
            english_item = items_by_locale["us"].get(normalize_lookup_text(item_name))
            slug = ""
            if english_item and normalize_lookup_text(english_item[0]) == normalize_lookup_text(item_name):
                english_names[item_name] = item_name
                slug = english_item[1]
            elif allow_item_page_fallback:
                slug = poe2db_item_slug(item_name)
            if slug and item_name not in english_names:
                pending.append((item_name, slug, "us"))
            localized_name = localized_by_slug["cn"].get(slug, "")
            if localized_name:
                simplified_names[item_name] = localized_name
            elif slug:
                pending.append((item_name, slug, "cn"))
            localized_name = localized_by_slug["tw"].get(slug, "")
            if localized_name:
                traditional_names[item_name] = localized_name
            elif slug:
                pending.append((item_name, slug, "tw"))

        async def fetch_item(item_name: str, slug: str, locale: str) -> tuple[str, str, str]:
            url = f"https://poe2db.tw/{locale}/{slug}"
            try:
                return item_name, locale, parse_poe2db_item_title(await fetch_html(url), slug)
            except Exception as error:
                print(f"[build_extension_data] failed to verify localized item page {url}: {error}", file=sys.stderr)
                return item_name, locale, ""

        for item_name, locale, localized_name in await asyncio.gather(
            *(fetch_item(item_name, slug, locale) for item_name, slug, locale in pending)
        ):
            if locale == "us" and normalize_lookup_text(localized_name) == normalize_lookup_text(item_name):
                english_names[item_name] = item_name
            elif locale == "cn" and localized_name:
                simplified_names[item_name] = localized_name
            elif locale == "tw" and localized_name:
                traditional_names[item_name] = localized_name

    return english_names, simplified_names, traditional_names


async def collect_trade_page_titles(
    page_slugs: dict[str, str],
    workers: int,
) -> dict[str, dict[str, str]]:
    """Fetch upstream concept pages for stable Trade identifiers."""

    locales = {"us": "en", "cn": "zh_CN", "tw": "zh_TW"}
    titles: dict[str, dict[str, str]] = {
        identifier: {} for identifier in page_slugs
    }

    async with build_async_client(max_connections=max(1, workers)) as client:
        async def fetch_title(
            identifier: str,
            page_slug: str,
            locale: str,
            output_locale: str,
        ) -> tuple[str, str, str]:
            url = f"https://poe2db.tw/{locale}/{page_slug}"
            try:
                html = await fetch_text(client, url)
                if page_slug in SHIELD_PAGE_SLUGS:
                    # The HTML title can be the site's name. ModsView identifies the actual class.
                    base = extract_modsview_payload(html)["baseitem"]
                    if base["href"] != page_slug:
                        raise ValueError(f"Unexpected class {base['href']}")
                    return identifier, output_locale, strip_html(base["link_name"])
                return identifier, output_locale, parse_poe2db_item_title(html)
            except Exception as error:
                print(f"[build_extension_data] failed to fetch Trade concept page {url}: {error}", file=sys.stderr)
                return identifier, output_locale, ""

        results = await asyncio.gather(
            *(
                fetch_title(identifier, page_slug, locale, output_locale)
                for identifier, page_slug in page_slugs.items()
                for locale, output_locale in locales.items()
            )
        )

    for identifier, locale, title in results:
        if title:
            titles[identifier][locale] = title
    return titles


async def collect_trade_filter_page_titles(workers: int) -> dict[str, dict[str, str]]:
    return await collect_trade_page_titles(TRADE_FILTER_LOCALIZATION_PAGE_SLUGS, workers)


def load_page_artifacts(split_dir: Path, trade_stat_index: dict[str, set[str]]) -> list[PageArtifacts]:
    index_payload = json.loads((split_dir / "index.json").read_text(encoding="utf-8"))
    if index_payload.get("errors"):
        raise ValueError(f"Incomplete modifier scrape: {index_payload['errors']}")
    artifacts: list[PageArtifacts] = []
    for page in index_payload["pages"]:
        page_payload = json.loads((split_dir / page["file"]).read_text(encoding="utf-8"))
        if not page_payload["affixes"] or page_slug_from_url(page["page_url"]) != page["page_slug"]:
            raise ValueError(f"Invalid modifier page {page['page_url']}; rerun poe2_scraper.py scrape")
        patterns: set[str] = set()
        stat_ids: set[str] = set()
        for affix in page_payload["affixes"]:
            affix_patterns, affix_stat_ids = map_affix_to_trade_stat_ids(affix, trade_stat_index)
            patterns.update(affix_patterns)
            stat_ids.update(affix_stat_ids)
        extra_patterns, extra_stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            EXTRA_PAGE_ALLOWED_TRADE_STAT_TEXTS.get(page["page_slug"], []),
            trade_stat_index,
        )
        patterns.update(extra_patterns)
        stat_ids.update(extra_stat_ids)
        artifacts.append(
            PageArtifacts(
                page_slug=page["page_slug"],
                page_group=page.get("page_group"),
                page_url=page["page_url"],
                baseitem_name=page["baseitem_name"],
                allowed_patterns=sorted(patterns),
                allowed_stat_ids=sorted(stat_ids),
                item_names=[],
                item_class_code=str(page.get("item_class_code") or "").strip() or None,
            )
        )
    return artifacts


def build_unique_item_names_by_page(
    trade_items_payload: dict[str, Any],
    page_categories: dict[str, Any],
) -> dict[str, list[str]]:
    unique_item_names_by_page: dict[str, list[str]] = {}
    default_page_lookup = build_page_item_name_lookup(page_categories, include_item_names=True)
    map_page_lookup = build_map_page_item_name_lookup(page_categories)

    for group in trade_items_payload.get("result", []):
        group_id = group.get("id")
        logical_id = TRADE_ITEM_GROUP_TO_LOGICAL_CATEGORY.get(group_id)
        if not logical_id:
            continue

        page_lookup = (
            default_page_lookup
            if group_id in TRADE_ITEM_GROUPS_WITH_TRUSTED_PAGE_ITEM_NAMES
            else map_page_lookup
        )
        for entry in group.get("entries", []):
            if not isinstance(entry, dict) or not entry.get("flags", {}).get("unique"):
                continue
            if entry.get("disc") == "legacy":
                continue
            item_name = entry.get("name")
            if not item_name:
                continue

            selection = select_trade_item_entry(entry, logical_id, page_lookup)
            if not selection or selection.get("kind") != "page":
                continue
            unique_item_names_by_page.setdefault(selection["id"], []).append(item_name)

    return {
        page_slug: dedupe_preserve_order(item_names)
        for page_slug, item_names in sorted(unique_item_names_by_page.items())
    }


def build_page_categories(
    artifacts: list[PageArtifacts],
    item_names_by_slug: dict[str, list[str]],
    extra_allowed_patterns_by_slug: dict[str, list[str]] | None = None,
    extra_allowed_stat_ids_by_slug: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    page_categories: dict[str, Any] = {}
    extra_allowed_patterns_by_slug = extra_allowed_patterns_by_slug or {}
    extra_allowed_stat_ids_by_slug = extra_allowed_stat_ids_by_slug or {}
    for artifact in artifacts:
        item_names = dedupe_preserve_order(
            [
                *item_names_by_slug.get(artifact.page_slug, []),
                *EXTRA_PAGE_ITEM_NAMES.get(artifact.page_slug, []),
            ]
        )
        page_categories[artifact.page_slug] = {
            "label": artifact.baseitem_name,
            "pageGroup": artifact.page_group,
            "pageUrl": artifact.page_url,
            "allowedPatterns": sorted(
                {
                    *artifact.allowed_patterns,
                    *extra_allowed_patterns_by_slug.get(artifact.page_slug, []),
                }
            ),
            "allowedStatIds": sorted(
                {
                    *artifact.allowed_stat_ids,
                    *extra_allowed_stat_ids_by_slug.get(artifact.page_slug, []),
                }
            ),
            "itemNames": item_names,
            "aliases": dedupe_preserve_order(
                [
                    artifact.baseitem_name,
                    artifact.page_group or "",
                    humanize_slug(artifact.page_slug),
                ]
            ),
        }
    for category_id, spec in EXACT_ITEM_CATEGORY_SPECS.items():
        page_categories[category_id] = {
            "label": spec["label"],
            "pageGroup": None,
            "pageUrl": "",
            "allowedPatterns": [],
            "allowedStatIds": [],
            "itemNames": list(spec["itemNames"]),
            "aliases": [spec["label"]],
        }
    return page_categories


def build_logical_categories(page_categories: dict[str, Any]) -> dict[str, Any]:
    logical_categories: dict[str, Any] = {}
    for logical_id, spec in LOGICAL_CATEGORY_SPECS.items():
        patterns: set[str] = set()
        stat_ids: set[str] = set()
        item_names: list[str] = []
        page_slugs: list[str] = []
        for page_slug in spec["page_slugs"]:
            page = page_categories.get(page_slug)
            if not page:
                continue
            page_slugs.append(page_slug)
            patterns.update(page["allowedPatterns"])
            stat_ids.update(page["allowedStatIds"])
            item_names.extend(page["itemNames"])
        logical_categories[logical_id] = {
            "label": spec["label"],
            "aliases": dedupe_preserve_order(spec["aliases"]),
            "pageSlugs": page_slugs,
            "allowedPatterns": sorted(patterns),
            "allowedStatIds": sorted(stat_ids),
            "itemNames": dedupe_preserve_order(item_names),
        }
    return logical_categories


def build_item_name_map(
    page_categories: dict[str, Any],
    item_name_to_selection: dict[str, dict[str, str]] | None = None,
) -> dict[str, str]:
    item_name_to_page: dict[str, str] = {}
    authoritative_item_names = set(item_name_to_selection or {})
    for page_slug, page in page_categories.items():
        if page_slug in POE2DB_ITEM_NAME_FALLBACK_EXCLUDED_PAGE_SLUGS:
            continue
        for item_name in page["itemNames"]:
            normalized = normalize_lookup_text(item_name)
            if normalized in authoritative_item_names:
                continue
            item_name_to_page.setdefault(normalized, page_slug)
    return item_name_to_page


def build_item_name_selection_map(
    trade_items_payload: dict[str, Any],
    page_categories: dict[str, Any],
) -> dict[str, dict[str, str]]:
    item_name_to_selection: dict[str, dict[str, str]] = {}
    default_page_lookup = build_page_item_name_lookup(page_categories, include_item_names=True)
    map_page_lookup = build_map_page_item_name_lookup(page_categories)

    for group in trade_items_payload.get("result", []):
        group_id = group.get("id")
        logical_id = TRADE_ITEM_GROUP_TO_LOGICAL_CATEGORY.get(group_id)
        if not logical_id:
            continue

        page_lookup = (
            default_page_lookup
            if group_id in TRADE_ITEM_GROUPS_WITH_TRUSTED_PAGE_ITEM_NAMES
            else map_page_lookup
        )
        for entry in group.get("entries", []):
            if not isinstance(entry, dict):
                continue

            selection = select_trade_item_entry(entry, logical_id, page_lookup)
            if not selection:
                continue
            for item_name in trade_item_lookup_names(entry):
                item_name_to_selection.setdefault(normalize_lookup_text(item_name), selection)

    return item_name_to_selection


def build_favorite_item_display_names(
    trade_items_payload: dict[str, Any],
    page_categories: dict[str, Any],
) -> list[str]:
    names: list[str] = []
    default_page_lookup = build_page_item_name_lookup(page_categories, include_item_names=True)
    map_page_lookup = build_map_page_item_name_lookup(page_categories)
    for group in trade_items_payload.get("result", []):
        group_id = group.get("id")
        logical_id = TRADE_ITEM_GROUP_TO_LOGICAL_CATEGORY.get(group_id)
        if not logical_id:
            continue
        page_lookup = (
            default_page_lookup
            if group_id in TRADE_ITEM_GROUPS_WITH_TRUSTED_PAGE_ITEM_NAMES
            else map_page_lookup
        )
        for entry in group.get("entries", []):
            if not isinstance(entry, dict) or not select_trade_item_entry(entry, logical_id, page_lookup):
                continue
            # Result items store the trade entry's base `type`, not the optional
            # unique-name search aliases in `text`.
            item_name = str(entry.get("type") or "").strip()
            if item_name:
                names.append(item_name)
    return dedupe_preserve_order(names)


def build_page_item_name_lookup(
    page_categories: dict[str, Any],
    include_item_names: bool,
) -> dict[str, str]:
    page_aliases: dict[str, set[str]] = {}
    item_name_candidates: dict[str, set[str]] = {}
    for page_slug, page in page_categories.items():
        for name in [
            page["label"],
            *page.get("aliases", []),
        ]:
            normalized = normalize_lookup_text(name)
            if normalized:
                page_aliases.setdefault(normalized, set()).add(page_slug)
        if include_item_names:
            for name in page.get("itemNames", []):
                normalized = normalize_lookup_text(name)
                if normalized:
                    item_name_candidates.setdefault(normalized, set()).add(page_slug)

    lookup = {
        name: next(iter(page_slugs))
        for name, page_slugs in page_aliases.items()
        if len(page_slugs) == 1
    }
    for name, page_slugs in item_name_candidates.items():
        if name not in page_aliases and len(page_slugs) == 1:
            lookup[name] = next(iter(page_slugs))
    return lookup


def build_map_page_item_name_lookup(page_categories: dict[str, Any]) -> dict[str, str]:
    lookup = build_page_item_name_lookup(page_categories, include_item_names=False)
    for page_slug, item_names in EXTRA_PAGE_ITEM_NAMES.items():
        if page_slug not in page_categories:
            continue
        for item_name in item_names:
            lookup[normalize_lookup_text(item_name)] = page_slug
    return lookup


def select_trade_item_entry(
    entry: dict[str, Any],
    logical_id: str,
    page_lookup: dict[str, str],
) -> dict[str, str] | None:
    item_type = normalize_lookup_text(entry.get("type") or "")
    if exact_selection := EXACT_TRADE_ITEM_SELECTIONS.get(item_type):
        return exact_selection
    page_slug = page_lookup.get(item_type)
    if page_slug:
        return {"kind": "page", "id": page_slug}
    return {"kind": "logical", "id": logical_id}


def trade_item_lookup_names(entry: dict[str, Any]) -> list[str]:
    return dedupe_preserve_order(
        [
            entry.get("type") or "",
            entry.get("text") or "",
        ]
    )


def build_trade_item_display_names(trade_items_payload: dict[str, Any]) -> list[str]:
    return build_trade_item_group_display_names(trade_items_payload)


def build_trade_item_group_display_names(
    trade_items_payload: dict[str, Any],
    group_id: str | None = None,
) -> list[str]:
    return sorted(
        {
            item_name
            for group in trade_items_payload.get("result", [])
            if group_id is None or group.get("id") == group_id
            for entry in group.get("entries", [])
            if isinstance(entry, dict)
            for item_name in trade_item_lookup_names(entry)
            if item_name
        }
    )


def build_category_alias_map(
    page_categories: dict[str, Any],
    logical_categories: dict[str, Any],
) -> dict[str, dict[str, str]]:
    alias_map: dict[str, dict[str, str]] = {}
    for category_id, category in logical_categories.items():
        for alias in category["aliases"]:
            alias_map[normalize_lookup_text(alias)] = {"kind": "logical", "id": category_id}
    for page_slug, page in page_categories.items():
        for alias in page["aliases"]:
            normalized = normalize_lookup_text(alias)
            alias_map.setdefault(normalized, {"kind": "page", "id": page_slug})
    return alias_map


def build_selection_options(
    logical_categories: dict[str, Any],
    page_categories: dict[str, Any],
) -> list[dict[str, str]]:
    options: list[dict[str, str]] = []
    for logical_id, category in sorted(logical_categories.items()):
        options.append({"kind": "logical", "id": logical_id, "label": category["label"]})
    for page_slug, category in sorted(page_categories.items()):
        options.append(
            {
                "kind": "page",
                "id": page_slug,
                "label": f'{category["label"]} [{page_slug}]',
            }
        )
    return options


async def main() -> int:
    parser = argparse.ArgumentParser(description="Build extension data for the PoE2 trade2 enhancer.")
    parser.add_argument(
        "--split-dir",
        default=str(REPO_ROOT / "build/all-affixes-split"),
        help="Directory containing one scraped JSON file per category plus index.json.",
    )
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "data/affix-filter-data.json"),
        help="Output file for the extension data bundle.",
    )
    parser.add_argument(
        "--trade-item-localization-out",
        default=str(REPO_ROOT / "data/trade-item-localization.json"),
        help="Output file for native Trade item-search localization.",
    )
    parser.add_argument(
        "--client-data",
        type=Path,
        help="Optional PoE2 Content.ggpk or Bundles2/_.index.bin for Traditional Chinese item and gem names.",
    )
    parser.add_argument(
        "--libggpk3-dir",
        type=Path,
        default=REPO_ROOT / "build/libggpk3",
        help="Directory containing the external LibGGPK3 and Oodle libraries (default: build/libggpk3).",
    )
    parser.add_argument("--workers", type=int, default=8, help="Concurrent page fetches.")
    parser.add_argument(
        "--trade-stats-url",
        default=TRADE_STATS_URL,
        help="Official trade2 stats API URL used to map PoE2DB stat text to trade stat ids.",
    )
    parser.add_argument(
        "--trade-items-url",
        default=TRADE_ITEMS_URL,
        help="Official trade2 items API URL used to map selected item names to filter categories.",
    )
    parser.add_argument(
        "--zh-cn-trade-stats-url",
        default=TRADE_STATS_ZH_CN_URL,
        help="Official China trade2 stats API URL used only at build time for simplified Chinese display text.",
    )
    parser.add_argument(
        "--zh-tw-trade-stats-url",
        default=TRADE_STATS_ZH_TW_URL,
        help="Official Taiwan trade2 stats API URL used only at build time for traditional Chinese display text.",
    )
    parser.add_argument(
        "--zh-cn-trade-items-url",
        default=TRADE_ITEMS_ZH_CN_URL,
        help="Official China trade2 items API URL used only at build time for safe localized item names.",
    )
    parser.add_argument(
        "--zh-tw-trade-items-url",
        default=TRADE_ITEMS_ZH_TW_URL,
        help="Official Taiwan trade2 items API URL used only at build time for safe localized item names.",
    )
    parser.add_argument(
        "--trade-static-url",
        default=TRADE_STATIC_URL,
        help="Official international trade2 static API URL used for rendered-text localization.",
    )
    parser.add_argument(
        "--zh-cn-trade-static-url",
        default=TRADE_STATIC_ZH_CN_URL,
        help="Official China trade2 static API URL used for rendered-text localization.",
    )
    parser.add_argument(
        "--zh-tw-trade-static-url",
        default=TRADE_STATIC_ZH_TW_URL,
        help="Official Taiwan trade2 static API URL used for rendered-text localization.",
    )
    parser.add_argument(
        "--trade-filters-url",
        default=TRADE_FILTERS_URL,
        help="Official international trade2 filters API URL used for rendered-text localization.",
    )
    parser.add_argument(
        "--zh-cn-trade-filters-url",
        default=TRADE_FILTERS_ZH_CN_URL,
        help="Official China trade2 filters API URL used for rendered-text localization.",
    )
    parser.add_argument(
        "--zh-tw-trade-filters-url",
        default=TRADE_FILTERS_ZH_TW_URL,
        help="Official Taiwan trade2 filters API URL used for rendered-text localization.",
    )
    parser.add_argument(
        "--trade-leagues-url",
        default=TRADE_LEAGUES_URL,
        help="Official international trade2 leagues API URL used for league labels.",
    )
    parser.add_argument(
        "--zh-cn-trade-leagues-url",
        default=TRADE_LEAGUES_ZH_CN_URL,
        help="Official China trade2 leagues API URL used for simplified league labels.",
    )
    parser.add_argument(
        "--zh-tw-trade-leagues-url",
        default=TRADE_LEAGUES_ZH_TW_URL,
        help="Official Taiwan trade2 leagues API URL used for traditional league labels.",
    )
    parser.add_argument(
        "--minimum-display-coverage",
        type=float,
        default=0.95,
        help="Minimum localized coverage for favorite-compatible stat IDs.",
    )
    parser.add_argument(
        "--localized-item-workers",
        type=int,
        default=2,
        help="Concurrent PoE2DB category-page requests for build-time item display metadata.",
    )
    parser.add_argument(
        "--poe2db-batch-size",
        type=int,
        default=DEFAULT_POE2DB_BATCH_SIZE,
        help="PoE2DB pages to fetch before cooling down.",
    )
    parser.add_argument(
        "--poe2db-batch-delay-seconds",
        type=float,
        default=DEFAULT_POE2DB_BATCH_DELAY_SECONDS,
        help="Cooldown between PoE2DB page batches.",
    )
    parser.add_argument(
        "--poe2db-unique-cache",
        default=str(REPO_ROOT / "build/poe2db-unique-item-pages.json"),
        help="Persistent cache for verified unique-item pages.",
    )
    parser.add_argument(
        "--poe2db-passive-skill-cache",
        default=str(REPO_ROOT / "build/poe2db-passive-skill-pages.json"),
        help="Persistent cache for verified localized passive-skill pages.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore cached PoE2DB pages and fetch them again.",
    )
    parser.add_argument(
        "--localized-item-cache",
        default=str(REPO_ROOT / "build/localized-item-names.json"),
        help="Build cache for verified PoE2DB item names. It is regenerated when absent.",
    )
    parser.add_argument(
        "--refresh-localized-items",
        action="store_true",
        help="Ignore the localized item-name cache and fetch the current PoE2DB category pages.",
    )
    parser.add_argument(
        "--minimum-item-display-coverage",
        type=float,
        default=0.95,
        help="Minimum localized coverage for favorite item names.",
    )
    parser.add_argument(
        "--minimum-trade-localization-coverage",
        type=float,
        default=0.95,
        help="Minimum regional coverage for stable static/filter Trade UI records.",
    )
    args = parser.parse_args()
    if args.poe2db_batch_size < 1:
        parser.error("--poe2db-batch-size must be at least 1")
    if args.poe2db_batch_delay_seconds < 0:
        parser.error("--poe2db-batch-delay-seconds cannot be negative")

    client_names = None
    if args.client_data is not None:
        try:
            client_names = load_client_item_names(args.client_data, args.libggpk3_dir)
        except ClientDataError as error:
            parser.error(str(error))

    split_dir = Path(args.split_dir)
    previous_path = REPO_ROOT / "data/affix-filter-data.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.is_file() else {}
    prior_localization = previous.get("tradeLocalization", {})
    prior_display = previous.get("displayMetadata", {})
    prior_stats = prior_display.get("stats", {})
    unique_item_cache_path = Path(args.poe2db_unique_cache)
    passive_skill_cache_path = Path(args.poe2db_passive_skill_cache)
    unique_item_page_cache = (
        {"version": UNIQUE_ITEM_PAGE_CACHE_VERSION, "pages": {}}
        if args.force
        else load_unique_item_page_cache(unique_item_cache_path)
    )
    passive_skill_page_cache = (
        {"version": PASSIVE_SKILL_PAGE_CACHE_VERSION, "pages": {}}
        if args.force
        else load_passive_skill_page_cache(passive_skill_cache_path)
    )
    trade_stats_payload = await fetch_trade_stats(args.trade_stats_url)
    trade_items_payload = await fetch_trade_items(args.trade_items_url)
    (
        simplified_stats_payload,
        traditional_stats_payload,
        simplified_items_payload,
        traditional_items_payload,
        static_payload,
        simplified_static_payload,
        traditional_static_payload,
        filters_payload,
        simplified_filters_payload,
        traditional_filters_payload,
        leagues_payload,
        simplified_leagues_payload,
        traditional_leagues_payload,
    ) = await asyncio.gather(
        fetch_simplified_trade_data(args.zh_cn_trade_stats_url),
        fetch_trade_stats(args.zh_tw_trade_stats_url),
        fetch_simplified_trade_data(args.zh_cn_trade_items_url),
        fetch_trade_items(args.zh_tw_trade_items_url),
        fetch_trade_stats(args.trade_static_url),
        fetch_simplified_trade_data(args.zh_cn_trade_static_url),
        fetch_trade_stats(args.zh_tw_trade_static_url),
        fetch_trade_stats(args.trade_filters_url),
        fetch_simplified_trade_data(args.zh_cn_trade_filters_url),
        fetch_trade_stats(args.zh_tw_trade_filters_url),
        fetch_trade_stats(args.trade_leagues_url),
        fetch_simplified_trade_data(args.zh_cn_trade_leagues_url),
        fetch_trade_stats(args.zh_tw_trade_leagues_url),
    )
    simplified_fallbacks = {
        dataset: {"unavailableSource": source}
        for dataset, simplified, source in (
            ("stats", simplified_stats_payload, args.zh_cn_trade_stats_url),
            ("items", simplified_items_payload, args.zh_cn_trade_items_url),
            ("static", simplified_static_payload, args.zh_cn_trade_static_url),
            ("filters", simplified_filters_payload, args.zh_cn_trade_filters_url),
            ("leagues", simplified_leagues_payload, args.zh_cn_trade_leagues_url),
        )
        if simplified is None
    }
    stat_groups_simplified = simplified_stats_payload or simplified_trade_catalog(trade_stats_payload, prior_localization)
    simplified_items_payload = simplified_items_payload or {}
    simplified_static_payload = simplified_static_payload or simplified_trade_catalog(static_payload, prior_localization)
    simplified_filters_payload = simplified_filters_payload or simplified_trade_catalog(filters_payload, prior_localization)
    simplified_leagues_payload = simplified_leagues_payload or simplified_trade_catalog(leagues_payload, prior_localization)
    trade_stat_index = build_trade_stat_index(trade_stats_payload)
    trade_stat_records = build_trade_stat_records(trade_stats_payload)
    trade_skill_stat_index = build_trade_skill_stat_index(trade_stats_payload)
    trade_stat_texts = build_trade_stat_text_map(trade_stats_payload)
    passive_skill_localizations = build_verified_poe2db_passive_skill_localizations(
        trade_stat_texts,
        await collect_poe2db_passive_skill_pages(
            trade_stat_texts,
            args.localized_item_workers,
            args.poe2db_batch_size,
            args.poe2db_batch_delay_seconds,
            passive_skill_page_cache,
            passive_skill_cache_path,
            args.force,
        ),
    )
    (
        verified_keystone_names,
        keystone_simplified_names,
        keystone_traditional_names,
    ) = await collect_localized_item_names(
        sorted(set(trade_stat_texts.values())),
        [f"{POE2DB_ITEM_ROOT_URL}{page_slug}" for page_slug in TRADE_STAT_LOCALIZATION_PAGE_SLUGS],
        args.localized_item_workers,
        allow_item_page_fallback=False,
        include_passive_skills=True,
    )
    artifacts = load_page_artifacts(split_dir, trade_stat_index)
    tier_mappings = load_tier_mappings(split_dir, trade_stat_index)
    affix_effects_by_page = load_affix_effects(split_dir, trade_stat_index)
    page_html_by_url_slug = await collect_page_html_artifacts(
        [artifact.page_url for artifact in artifacts],
        args.workers,
        {page_slug_from_url(artifact.page_url): artifact.item_class_code for artifact in artifacts if artifact.item_class_code},
        args.poe2db_batch_size,
        args.poe2db_batch_delay_seconds,
    )
    page_html_artifacts_by_slug = {
        artifact.page_slug: page_html_by_url_slug[page_slug_from_url(artifact.page_url)]
        for artifact in artifacts if page_slug_from_url(artifact.page_url) in page_html_by_url_slug
    }
    for slug in SHIELD_PAGE_SLUGS:
        if slug not in page_html_artifacts_by_slug or not page_html_artifacts_by_slug[slug].item_names:
            raise ValueError(f"Missing item names in shield catalogue {slug}")
    item_names_by_slug = {
        page_slug: page_html_artifacts.item_names
        for page_slug, page_html_artifacts in page_html_artifacts_by_slug.items()
    }
    base_item_mod_patterns_by_slug, base_item_mod_stat_ids_by_slug = collect_base_item_mod_stat_artifacts(
        page_html_artifacts_by_slug,
        trade_stat_index,
        trade_stat_records,
    )
    granted_skill_patterns_by_slug: dict[str, list[str]] = {}
    granted_skill_stat_ids_by_slug: dict[str, list[str]] = {}
    for page_slug, page_html_artifacts in page_html_artifacts_by_slug.items():
        granted_patterns, granted_stat_ids = map_granted_skill_names_to_trade_stats(
            page_html_artifacts.granted_skill_names,
            trade_skill_stat_index,
        )
        if granted_patterns:
            granted_skill_patterns_by_slug[page_slug] = granted_patterns
        if granted_stat_ids:
            granted_skill_stat_ids_by_slug[page_slug] = granted_stat_ids

    base_page_categories = build_page_categories(
        artifacts,
        item_names_by_slug,
        merge_extra_artifacts(granted_skill_patterns_by_slug, base_item_mod_patterns_by_slug),
        merge_extra_artifacts(granted_skill_stat_ids_by_slug, base_item_mod_stat_ids_by_slug),
    )
    unique_item_pages = await collect_poe2db_unique_item_pages(
        trade_items_payload,
        args.localized_item_workers,
        args.poe2db_batch_size,
        args.poe2db_batch_delay_seconds,
        unique_item_page_cache,
        unique_item_cache_path,
        args.force,
    )
    unique_item_patterns_by_slug, unique_item_stat_ids_by_slug = await collect_unique_item_stat_artifacts(
        build_unique_item_names_by_page(trade_items_payload, base_page_categories),
        trade_stat_index,
        trade_stat_records,
        args.workers,
        args.poe2db_batch_size,
        args.poe2db_batch_delay_seconds,
        unique_item_page_cache,
        unique_item_cache_path,
        args.force,
        verified_keystone_names=set(verified_keystone_names),
        trade_skill_stat_index=trade_skill_stat_index,
    )
    unique_item_type_by_name, unique_item_type_artifacts = build_unique_item_type_artifacts(
        trade_items_payload,
        unique_item_page_cache,
        trade_stat_index,
        trade_stat_records,
        set(verified_keystone_names),
        trade_skill_stat_index,
    )
    extra_allowed_patterns_by_slug = merge_extra_artifacts(
        granted_skill_patterns_by_slug,
        base_item_mod_patterns_by_slug,
        unique_item_patterns_by_slug,
    )
    extra_allowed_stat_ids_by_slug = merge_extra_artifacts(
        granted_skill_stat_ids_by_slug,
        base_item_mod_stat_ids_by_slug,
        unique_item_stat_ids_by_slug,
    )

    page_categories = build_page_categories(
        artifacts,
        item_names_by_slug,
        extra_allowed_patterns_by_slug,
        extra_allowed_stat_ids_by_slug,
    )
    logical_categories = build_logical_categories(page_categories)
    item_name_to_selection = build_item_name_selection_map(trade_items_payload, page_categories)
    favorite_item_display_names = build_favorite_item_display_names(trade_items_payload, page_categories)
    favorite_item_display_name_set = set(favorite_item_display_names)
    simplified_numeric_item_names = build_safe_numeric_trade_item_localizations(
        trade_items_payload,
        simplified_items_payload,
        favorite_item_display_name_set,
    )
    traditional_numeric_item_names = build_safe_numeric_trade_item_localizations(
        trade_items_payload,
        traditional_items_payload,
        favorite_item_display_name_set,
    )
    item_name_to_page = build_item_name_map(page_categories, item_name_to_selection)
    category_alias_to_selection = build_category_alias_map(page_categories, logical_categories)
    selection_options = build_selection_options(logical_categories, page_categories)

    trade_stat_patterns, trade_stat_ids = build_trade_stat_universe(trade_stats_payload)
    all_patterns = sorted(
        set(trade_stat_patterns)
        | {
            pattern
            for page in page_categories.values()
            for pattern in page["allowedPatterns"]
        }
    )
    all_stat_ids = sorted(
        set(trade_stat_ids)
        | {
            stat_id
            for page in page_categories.values()
            for stat_id in page["allowedStatIds"]
        }
    )
    trade_stat_ids = set(build_trade_stat_text_map(trade_stats_payload))
    display_metadata = build_display_metadata(
        trade_stats_payload,
        simplified_stats_payload or {},
        traditional_stats_payload,
        trade_stat_ids,
        minimum_coverage=0,
    )
    display_metadata["statGroups"] = build_trade_stat_group_records(
        trade_stats_payload,
        stat_groups_simplified,
        traditional_stats_payload,
    )
    for stat_id, record in display_metadata["stats"].items():
        passive = passive_skill_localizations.get(stat_id.rpartition("|")[2])
        if not passive:
            continue
        english = record["en"]
        passive_name = passive["en"]["name"]
        if normalize_lookup_text(english) != normalize_lookup_text(f"Allocates {passive_name}"):
            continue
        prior = prior_stats.get(stat_id, {})
        for locale, prefix in (("zh_CN", "配置 "), ("zh_TW", "配置")):
            if "DNT-UNUSED" in record[locale]:
                # Regional placeholder hashes can already have a real name on international Trade.
                record[locale] = prefix + passive_name
                record["sources"][locale] = "english_passive_name"
            elif has_translation(record[locale], english) or (
                prior.get("en") == english and has_reusable_stat_translation(prior, locale, english)
            ):
                continue
            name = passive[locale]["name"]
            if has_translation(name, passive_name):
                record[locale] = prefix + name
                record["sources"][locale] = "poe2db_passive"
    display_metadata["poe2dbKeystoneStatCount"] = apply_verified_poe2db_stat_localizations(
        display_metadata["stats"],
        verified_keystone_names,
        keystone_simplified_names,
        keystone_traditional_names,
    )
    modifier_sources = await collect_poe2db_stat_source_records(TRADE_STAT_LOCALIZATION_MOD_PAGE_SLUGS, args.localized_item_workers)
    modifier_localizations = build_verified_poe2db_stat_mod_localizations(display_metadata["stats"], modifier_sources)
    display_metadata["poe2dbModifierStatCount"] = apply_verified_poe2db_stat_localizations(
        display_metadata["stats"],
        {english: english for english in modifier_localizations},
        {english: record["zh_CN"] for english, record in modifier_localizations.items()},
        {english: record["zh_TW"] for english, record in modifier_localizations.items()},
    )
    await localize_granted_trade_skills(
        display_metadata["stats"], prior_stats, args.localized_item_workers,
    )
    item_cache_path = Path(args.localized_item_cache)
    cached_item_names: dict[str, Any] | None = None
    if item_cache_path.exists() and not args.refresh_localized_items:
        try:
            cached_item_names = json.loads(item_cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"[build_extension_data] ignoring unreadable localized item cache {item_cache_path}: {error}", file=sys.stderr)
    numeric_item_names = simplified_numeric_item_names.keys() & traditional_numeric_item_names.keys()
    cached_item_names = cached_item_names or {"us": {}, "cn": {}, "tw": {}}
    cached_english_names = cached_item_names.setdefault("us", {})
    # A populated label alone does not prove that it still belongs to this base.
    # Recheck the category links when the English base catalogue changes.
    bases = {name for page in page_html_artifacts_by_slug.values() for name in page.item_names}
    # Some modifier pages omit the base list, but their unique item cards still identify the bases.
    bases.update(page.get("us", {}).get("type", "") for page in unique_item_pages.values())
    bases = bases.intersection(favorite_item_display_names) - numeric_item_names
    recheck = bases - set(cached_item_names.get("verifiedBases", []))
    item_page_urls = [artifact.page_url for artifact in artifacts if artifact.page_url] if recheck else []
    missing_item_names = [
        name for name in favorite_item_display_names
        if name not in numeric_item_names and (
            name in recheck or cached_english_names.get(name) != name
            or not has_translation(cached_item_names.get("cn", {}).get(name), name)
            or not has_translation(cached_item_names.get("tw", {}).get(name), name)
        )
    ]
    if missing_item_names:
        verified, simplified, traditional = await collect_localized_item_names(
            missing_item_names, item_page_urls, args.localized_item_workers,
        )
        cached_english_names.update(verified)
        for locale, names in (("cn", simplified), ("tw", traditional)):
            cached_item_names.setdefault(locale, {}).update({
                name: label for name, label in names.items()
                if verified.get(name) == name and has_translation(label, name)
            })
        cached_item_names["verifiedBases"] = sorted((bases - recheck) | {
            name for name in recheck if verified.get(name) == name
            and has_translation(simplified.get(name), name) and has_translation(traditional.get(name), name)
        })
        item_cache_path.parent.mkdir(parents=True, exist_ok=True)
        item_cache_path.write_text(
            json.dumps(cached_item_names, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    # The requested names originate from the official English item payload, so
    # they remain valid even when PoE2DB has no individual item page for them.
    english_item_names = {name: name for name in favorite_item_display_names}
    simplified_item_names = dict(cached_item_names.get("cn", {}))
    traditional_item_names = dict(cached_item_names.get("tw", {}))
    prior_item_names = prior_display.get("items", {})
    client_base_names = client_names.bases if client_names else None
    for item_name, localized_name in simplified_numeric_item_names.items():
        simplified_item_names.setdefault(item_name, localized_name)
    for item_name, localized_name in traditional_numeric_item_names.items():
        traditional_item_names.setdefault(item_name, localized_name)
    complete_item_translations(
        english_item_names, simplified_item_names, traditional_item_names, prior_item_names,
        client_bases=client_base_names,
    )
    item_display_metadata = build_item_display_metadata(
        favorite_item_display_names,
        english_item_names,
        simplified_item_names,
        traditional_item_names,
        args.minimum_item_display_coverage,
        prefixes=TRADE_ITEM_PREFIX_LOCALIZATIONS,
    )
    display_metadata["items"] = item_display_metadata["items"]
    display_metadata["poe2dbItemPrefixCount"] = item_display_metadata["prefixCount"]
    add_exact_item_localized_selection_aliases(item_name_to_selection, display_metadata["items"])
    trade_item_display_names = build_trade_item_display_names(trade_items_payload)
    gem_cards: dict[str, list[GemCard]] = {}
    (
        supplemental_english_item_names,
        supplemental_simplified_item_names,
        supplemental_traditional_item_names,
    ) = await collect_localized_item_names(
        trade_item_display_names,
        [f"{POE2DB_ITEM_ROOT_URL}{page_slug}" for page_slug in TRADE_ITEM_LOCALIZATION_PAGE_SLUGS],
        args.localized_item_workers,
        allow_item_page_fallback=False,
        gem_cards=gem_cards,
    )
    complete_item_translations(
        supplemental_english_item_names, supplemental_simplified_item_names, supplemental_traditional_item_names,
        prior_item_names,
    )
    supplemental_verified_item_names = sorted(
        name for name in supplemental_english_item_names
        if has_translation(supplemental_simplified_item_names.get(name), name)
        or has_translation(supplemental_traditional_item_names.get(name), name)
    )
    supplemental_item_display_metadata = build_item_display_metadata(
        supplemental_verified_item_names,
        supplemental_english_item_names,
        supplemental_simplified_item_names,
        supplemental_traditional_item_names,
        minimum_coverage=0,
    )
    for item_name, record in supplemental_item_display_metadata["items"].items():
        display_metadata["items"].setdefault(item_name, record)

    gem_item_display_names = build_trade_item_group_display_names(trade_items_payload, "gem")
    gem_item_cache = cached_item_names or {"us": {}, "cn": {}, "tw": {}}
    for locale in ("us", "cn", "tw"):
        gem_item_cache.setdefault(locale, {})
    static_gem_names = build_static_gem_names(
        set(gem_item_display_names), static_payload, simplified_static_payload, traditional_static_payload,
    )
    for name, (simplified, traditional) in static_gem_names.items():
        gem_item_cache["us"][name] = name
        for locale, localized in (("cn", simplified), ("tw", traditional)):
            if has_translation(localized, name):
                gem_item_cache[locale][name] = localized
    gem_names_to_fetch = [
        name for name in gem_item_display_names if name not in static_gem_names and (
            args.refresh_localized_items
            or gem_item_cache["us"].get(name) != name
            or not has_translation(gem_item_cache["cn"].get(name), name)
            or not has_translation(gem_item_cache["tw"].get(name), name)
        )
    ]
    if gem_names_to_fetch:
        # Regional Trade gem entries have no stable IDs and their catalogues
        # differ, so verify each PoE2DB page's English title before using it.
        gem_english_names, gem_simplified_names, gem_traditional_names = await collect_localized_item_names(
            gem_names_to_fetch,
            [f"{POE2DB_ITEM_ROOT_URL}{page_slug}" for page_slug in TRADE_ITEM_LOCALIZATION_PAGE_SLUGS],
            args.localized_item_workers,
        )
        gem_item_cache["us"].update(gem_english_names)
        gem_item_cache["cn"].update(gem_simplified_names)
        gem_item_cache["tw"].update(gem_traditional_names)
        item_cache_path.parent.mkdir(parents=True, exist_ok=True)
        item_cache_path.write_text(
            json.dumps(gem_item_cache, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    gem_english_names = {name: name for name in gem_item_display_names}
    gem_simplified_names, gem_traditional_names = (
        {
            name: gem_item_cache[locale][name]
            for name in gem_item_display_names
            if gem_item_cache["us"].get(name) == name and name in gem_item_cache[locale]
        }
        for locale in ("cn", "tw")
    )
    complete_item_translations(
        gem_english_names, gem_simplified_names, gem_traditional_names, prior_item_names,
        client_bases=client_base_names,
    )
    gem_item_display_metadata = build_item_display_metadata(
        gem_item_display_names,
        gem_english_names,
        gem_simplified_names,
        gem_traditional_names,
        minimum_coverage=0,
    )
    for item_name, record in gem_item_display_metadata["items"].items():
        display_metadata["items"].setdefault(item_name, record)
    stat_coverage = complete_stat_translations(
        display_metadata["stats"], prior_stats, load_stat_translations(),
        # The current gem catalogue can supersede a cached individual page title.
        gems={name: display_metadata["items"][name] for name in gem_item_display_names},
        client_variants=client_names.stat_variants if client_names else None,
    )
    for locale, coverage in stat_coverage.items():
        if coverage["matched"] < coverage["total"] * args.minimum_display_coverage:
            raise DisplayMetadataCoverageError(
                f"{locale} localized stat coverage {coverage['ratio']:.2%} is below the required "
                f"{args.minimum_display_coverage:.2%} ({coverage['matched']}/{coverage['total']})"
            )
    display_metadata["coverage"] = {
        "stats": stat_coverage,
        "items": {
            **item_display_metadata["coverage"],
            "supplemental": {
                "matched": len(supplemental_verified_item_names),
                "total": len(trade_item_display_names),
                "ratio": round(
                    len(supplemental_verified_item_names) / len(trade_item_display_names)
                    if trade_item_display_names
                    else 1.0,
                    6,
                ),
            },
            "gems": gem_item_display_metadata["coverage"],
        },
    }
    trade_filter_page_titles = await collect_trade_filter_page_titles(args.localized_item_workers)
    trade_filter_page_localizations = build_trade_filter_page_localizations(
        filters_payload,
        trade_filter_page_titles,
    )
    trade_category_page_titles = await collect_trade_page_titles(
        TRADE_CATEGORY_LOCALIZATION_PAGE_SLUGS,
        args.localized_item_workers,
    )
    trade_category_page_localizations = build_trade_category_page_localizations(
        filters_payload,
        trade_category_page_titles,
    )
    unique_item_localizations, unique_item_names, unique_item_localization_report = build_verified_unique_trade_item_localizations(
        trade_items_payload,
        unique_item_pages,
        display_metadata["items"],
        client_names=client_names,
    )
    print(
        "[build_extension_data] unique item localization "
        + json.dumps(unique_item_localization_report, ensure_ascii=False, sort_keys=True),
        file=sys.stderr,
    )
    add_verified_unique_item_localized_selection_aliases(
        item_name_to_selection,
        unique_item_type_by_name,
        unique_item_localizations,
    )
    supplemental_trade_strings = dict(TRADE_ITEM_TOOLTIP_TERM_LOCALIZATIONS)
    supplemental_trade_strings.update(trade_filter_page_localizations)
    trade_localization = build_trade_localization_metadata(
        display_metadata,
        static_payload,
        simplified_static_payload,
        traditional_static_payload,
        filters_payload,
        simplified_filters_payload,
        traditional_filters_payload,
        supplemental_strings=supplemental_trade_strings,
        minimum_coverage=args.minimum_trade_localization_coverage,
        supplemental_categories=trade_category_page_localizations,
    )
    filter_option_localizations = collect_trade_filter_option_localizations(
        simplified_filters_payload,
        traditional_filters_payload,
        filters_payload,
    )
    league_option_localizations = collect_trade_league_localizations(
        leagues_payload,
        simplified_leagues_payload,
        traditional_leagues_payload,
    )
    trade_localization["filterOptions"] = filter_option_localizations
    trade_localization["leagueOptions"] = league_option_localizations
    trade_localization["passiveSkills"] = passive_skill_localizations
    gem_tooltips = build_gem_tooltip_localizations(set(gem_item_display_names), gem_cards)
    trade_localization["gemTooltips"] = gem_tooltips
    for locale in LOCALES:
        tag_count = sum(locale in labels for labels in gem_tooltips["tags"].values())
        gem_count = sum(
            any(locale in labels for labels in variants.values())
            for variants in gem_tooltips["descriptions"].values()
        )
        print(f"[build_extension_data] {locale}: {tag_count} gem tags, {gem_count} gems with descriptions", file=sys.stderr)
    trade_localization["optionStrings"] = build_trade_option_text_localizations(
        filters_payload,
        filter_option_localizations,
        leagues_payload,
        league_option_localizations,
    )
    trade_localization["search"]["items"].extend(
        {
            "id": english,
            "en": english,
            "zh_CN": localized.get("zh_CN", english),
            "zh_TW": localized.get("zh_TW", english),
        }
        for english, localized in unique_item_localizations.items()
    )
    trade_localization["uniqueItemCoverage"] = unique_item_localization_report["coverage"]
    trade_localization["uniqueItemNames"] = unique_item_names
    trade_localization["rareItemNames"] = (
        {"zh_TW": client_names.rare_names} if client_names else prior_localization.get("rareItemNames", {})
    )
    magic = {locale: await collect_magic_names(split_dir, args.localized_item_workers, region)
             for locale, region in (("zh_CN", "cn"), ("zh_TW", "tw"))}
    trade_localization["resultEffectTexts"] = build_result_effect_texts(modifier_sources)
    skill_names = {name for page in page_html_artifacts_by_slug.values() for name in page.granted_skill_names}
    trade_localization.update(build_popup_localizations(
        client_names, prior_localization, magic,
        await collect_granted_skill_names(skill_names, args.localized_item_workers), trade_localization["search"]["stats"],
        unique_item_pages,
    ))
    index_magic_names_by_stat(trade_localization["magicItemNames"], split_dir, trade_stat_index)
    output = {
        "version": 7,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "source": "https://poe2db.tw/us/Modifiers",
        "tradeStatsSource": args.trade_stats_url,
        "displayMetadataSources": {
            "zh_CN": args.zh_cn_trade_stats_url,
            "zh_TW": args.zh_tw_trade_stats_url,
            "poe2dbKeystones": {
                locale: f"https://poe2db.tw/{locale}/Keystone"
                for locale in ("us", "cn", "tw")
            },
            "poe2dbModifierPages": {
                page_slug: {
                    locale: f"https://poe2db.tw/{locale}/{page_slug}"
                    for locale in ("us", "cn", "tw")
                }
                for page_slug in TRADE_STAT_LOCALIZATION_MOD_PAGE_SLUGS
            },
            "poe2dbPassiveSkills": "https://poe2db.tw/{locale}/{slug}",
        },
        "displayItemMetadataSources": {
            "zh_CN": args.zh_cn_trade_items_url,
            "zh_TW": args.zh_tw_trade_items_url,
            "poe2db": "https://poe2db.tw/{locale}/Stackable_Currency",
        },
        "tradeLocalizationSources": {
            "static": {
                "en": args.trade_static_url,
                "zh_CN": args.zh_cn_trade_static_url,
                "zh_TW": args.zh_tw_trade_static_url,
            },
            "filters": {
                "en": args.trade_filters_url,
                "zh_CN": args.zh_cn_trade_filters_url,
                "zh_TW": args.zh_tw_trade_filters_url,
            },
            "leagues": {
                "en": args.trade_leagues_url,
                "zh_CN": args.zh_cn_trade_leagues_url,
                "zh_TW": args.zh_tw_trade_leagues_url,
            },
            "poe2dbFilterPages": {
                filter_id: {
                    locale: f"https://poe2db.tw/{locale}/{page_slug}"
                    for locale in ("us", "cn", "tw")
                }
                for filter_id, page_slug in TRADE_FILTER_LOCALIZATION_PAGE_SLUGS.items()
            },
            "poe2dbCategoryPages": {
                category_id: {
                    locale: f"https://poe2db.tw/{locale}/{page_slug}"
                    for locale in ("us", "cn", "tw")
                }
                for category_id, page_slug in TRADE_CATEGORY_LOCALIZATION_PAGE_SLUGS.items()
            },
            "poe2dbUniqueItems": "https://poe2db.tw/{locale}/{slug}",
            "poe2dbGemTooltips": "https://poe2db.tw/{locale}/Gem",
            "poe2dbPassiveSkills": "https://poe2db.tw/{locale}/{slug}",
        },
        "tradeItemsSource": args.trade_items_url,
        "pageCategories": page_categories,
        "logicalCategories": logical_categories,
        "itemNameToPage": item_name_to_page,
        "itemNameToSelection": item_name_to_selection,
        "uniqueItemTypeByName": unique_item_type_by_name,
        "uniqueItemTypeArtifacts": unique_item_type_artifacts,
        "categoryAliasToSelection": category_alias_to_selection,
        "selectionOptions": selection_options,
        "allPatterns": all_patterns,
        "allStatIds": all_stat_ids,
        "tierMappings": tier_mappings,
        "affixEffectsByPage": affix_effects_by_page,
        "displayMetadata": display_metadata,
        "tradeLocalization": trade_localization,
    }
    if simplified_fallbacks:
        output["simplifiedTradeFallbacks"] = simplified_fallbacks

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    trade_item_localization_path = Path(args.trade_item_localization_out)
    trade_item_localization_path.parent.mkdir(parents=True, exist_ok=True)
    trade_item_localization_path.write_text(
        json.dumps(build_trade_item_localization_bundle(trade_localization), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
