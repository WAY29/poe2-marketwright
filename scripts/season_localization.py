from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from opencc import OpenCC


LOCALES = ("zh_CN", "zh_TW")
HAN_RE = re.compile(r"[\u3400-\u9fff]")
NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
TO_TRADITIONAL = OpenCC("s2t").convert
STAT_TRANSLATIONS_PATH = Path(__file__).with_name("trade-stat-translations.tsv")
# Client description unique_jewel_specific_skill_level_+_level, operation specific_skill 2.
SKILL_LEVEL_FORMATS = {"zh_CN": "所有{}技能等级 +#", "zh_TW": "全部{}技能+#等級"}
# Trade uses the same standalone effect after each of these radius qualifiers.
RADIUS_STAT_PREFIXES = {
    "Small Passive Skills in Radius also grant ": {"zh_CN": "范围内的小型天赋同时提供 ", "zh_TW": "範圍內小型天賦也會賦予 "},
    "Notable Passive Skills in Radius also grant ": {"zh_CN": "范围内的核心天赋同时提供 ", "zh_TW": "範圍內核心天賦也會賦予 "},
}
# Affinities.datc64 reuses selection numbers across tiers. Match the Trade family
# and English title together. Tags alone cannot distinguish e.g. three cold affinities.
AFFINITY_TIERS = {
    "explicit.stat_1867001943": ("Lesser", "低階"),
    "explicit.stat_3850797892": ("Moderate", "中階"),
    "explicit.stat_2541588780": ("Greater", "高階"),
}
# Marketwright translations of the English names, following the client's 中階冰川親和.
AFFINITY_NAMES = {
    "Molten": "熔火", "Scorching": "灼熱", "Infernal": "煉獄",
    "Glacial": "冰川", "Arctic": "極地", "Gelid": "極寒",
    "Fulmination": "雷霆", "Static": "靜電", "Charged": "蓄電", "Entropy": "熵",
    "Impact": "衝擊", "Viscera": "臟腑", "Lancing": "穿刺", "Subdual": "壓制",
    "Crushing": "粉碎", "Osteomancy": "骸骨術", "Root": "根系",
    "Leadership": "統御", "Horde": "群聚", "Bond": "羈絆", "Adjuration": "敕令",
    "Vitae": "生命", "Thirst": "乾渴", "Hunger": "飢餓", "Sanguimancy": "血術",
    "Anima": "靈魂", "Welling": "湧泉", "Satiety": "飽足",
    "Resilience": "堅韌", "Elusion": "閃避", "Aegis": "神禦",
    "Menace": "威脅", "Initiative": "先機", "Marksman": "神射手", "Reaper": "收割者", "Skulking": "潛伏",
    "Agility": "敏捷", "Tumble": "翻滾", "Alacrity": "輕快",
    "Influence": "影響力", "Vigour": "活力", "Morale": "士氣",
    "Assault": "突襲", "Enhancement": "強化", "Bastion": "堅堡", "Berserk": "狂戰",
    "Flow": "流動", "Boast": "誇耀", "Monument": "豐碑",
    "Arcana": "奧祕", "Siege": "攻城", "Slinger": "投射", "Idolatry": "偶像崇拜", "Principle": "法則",
    "Defiance": "反抗", "Dispersion": "消散", "Insulation": "隔絕", "Conduction": "傳導", "Order": "秩序",
    "Wasting": "敗亡", "Virulence": "毒性", "Anemia": "貧血",
    "Bewitchment": "蠱惑", "Ruination": "毀滅", "Liturgy": "祭儀",
}
SIMPLIFY_AFFINITY = OpenCC("t2s").convert


def has_translation(value: str | None, english: str) -> bool:
    return bool(value and value.strip() != english.strip() and HAN_RE.search(value))


def convert_to_traditional(value: str, english: str = "") -> str:
    result = TO_TRADITIONAL(value)
    if english.startswith("Bonded:"):
        result = re.sub(r"^羈絆\s*[:：]", "命定：", result)
    return result.replace("符文結界", "符文保護")


def localize_affinity(stat_id: str, record: dict[str, Any]) -> None:
    family, _, selection = stat_id.partition("|")
    tier = AFFINITY_TIERS.get(family)
    if not tier or not selection.isdecimal():
        return
    match = re.fullmatch(r"Grants (\w+) (\w+) Affinity", record["en"])
    if not match or match[1] != tier[0] or match[2] not in AFFINITY_NAMES:
        return
    english_name = record["en"].removeprefix("Grants ")
    name = tier[1] + AFFINITY_NAMES[match[2]] + "親和"
    for locale, label in (("zh_TW", "賦予" + name), ("zh_CN", "获得 " + SIMPLIFY_AFFINITY(name))):
        current = record.get(locale, "")
        if not has_translation(current, record["en"]) or current.endswith(english_name):
            record[locale] = label
            record["sources"][locale] = "affinity_name"


def simplified_trade_catalog(value: Any, prior_localization: dict[str, Any]) -> Any:
    """Reuse unambiguous earlier Simplified Chinese labels for known interface text."""

    candidates: dict[str, set[str]] = {}
    for section in ("strings", "staticEntryTexts", "optionStrings", "leagueOptions"):
        for key, record in prior_localization.get(section, {}).items():
            english = record.get("en", key)
            simplified = record.get("zh_CN", "")
            if has_translation(simplified, english):
                candidates.setdefault(english, set()).add(simplified)
    prior_text = {
        text: next(iter(names)) for text, names in candidates.items() if len(names) == 1
    }

    def translate(node: Any) -> Any:
        if isinstance(node, list):
            return [translate(child) for child in node]
        if isinstance(node, dict):
            return {
                key: prior_text.get(child, child)
                if isinstance(child, str) and key in ("text", "label", "title", "placeholder", "tip", "type", "name")
                else translate(child)
                for key, child in node.items()
            }
        return node

    return translate(value)


def has_reusable_stat_translation(record: dict[str, Any], locale: str, english: str) -> bool:
    source = record.get("sources", {}).get(locale, "")
    if locale == "zh_CN" and (source == "converted_from_zh_TW" or source.startswith("simplified_from_")):
        return False
    return has_translation(record.get(locale), english)


def same_stat_values(english: str, label: str) -> bool:
    return (english.count("#") == label.count("#")
            and sorted(NUMBER_RE.findall(english)) == sorted(NUMBER_RE.findall(label)))


def load_stat_translations(path: Path = STAT_TRANSLATIONS_PATH) -> dict[str, dict[str, str]]:
    translations: dict[str, dict[str, str]] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line or line.startswith("//"):
            continue
        english, *localized = (field.replace(" // ", "\n") for field in line.split("\t"))
        if english in translations or len(localized) not in (1, 2) or any(
            not has_translation(value, english) or not same_stat_values(english, value)
            for value in localized
        ):
            raise ValueError(f"{path}:{line_number}: invalid Trade stat translation for {english!r}")
        translations[english] = dict(zip(("zh_TW", "zh_CN"), localized))
    return translations


def complete_stat_translations(
    stats: dict[str, Any], previous: dict[str, Any], supplemental: dict[str, dict[str, str]],
    *, gems: dict[str, dict[str, str]] | None = None,
    client_variants: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    """Fill gaps by verified English template and retain real Simplified Chinese labels."""

    by_template: dict[tuple[str, str], set[str]] = {}
    for records in (stats, previous):
        for record in records.values():
            english = record["en"]
            for locale in LOCALES:
                value = record.get(locale)
                if has_reusable_stat_translation(record, locale, english):
                    by_template.setdefault((english, locale), set()).add(value)

    client_texts: dict[tuple[str, str], set[str]] = {}
    for locale, groups in (client_variants or {}).items():
        for group in groups:
            for english, label in group.items():
                client_texts.setdefault((english, locale), set()).add(label)

    coverage = {locale: Counter() for locale in LOCALES}
    for stat_id, record in stats.items():
        localize_affinity(stat_id, record)
        english = record["en"]
        sources = record["sources"]
        prior = previous.get(stat_id, {})
        # The numeric parameter identifies a specific skill, not a generic skill tag.
        skill = re.fullmatch(r"\+# to Level of all (.+) Skills", english)
        prefix = next((key for key in RADIUS_STAT_PREFIXES if english.startswith(key)), None)
        for locale in LOCALES:
            current = record.get(locale, "")
            if skill and stat_id.partition("|")[2].isdigit():
                name = skill[1]
                gem = (gems or {}).get(name, {})
                template = SKILL_LEVEL_FORMATS[locale]
                if gem.get("en") == name and has_translation(gem.get(locale), name) and (
                    not has_translation(current, english) or current == template.format(name)
                ):
                    record[locale] = template.format(gem[locale])
                    sources[locale] = "gem_skill_level"
                    continue
            if prefix:
                effect = english.removeprefix(prefix)
                qualifier = RADIUS_STAT_PREFIXES[prefix][locale]
                labels = by_template.get((effect, locale)) or client_texts.get((effect, locale), ())
                if len(labels) == 1 and (not has_translation(current, english) or current == qualifier + effect):
                    label = next(iter(labels))
                    if same_stat_values(effect, label):
                        record[locale] = qualifier + label
                        sources[locale] = "radius_effect"
                        continue
            descriptions = client_texts.get((english, locale), ())
            if has_translation(current, english):
                # Replace an exposed client keyword only if the surrounding translation agrees.
                keyword = re.fullmatch(r"([^A-Za-z]*)[A-Za-z]{3,}([^A-Za-z]*)", current)
                if (keyword and client_variants is None and prior.get("en") == english
                        and prior.get("sources", {}).get(locale) == "client_description"):
                    descriptions = {prior[locale]}
                if keyword and len(descriptions) == 1:
                    label = next(iter(descriptions))
                    if (label.startswith(keyword[1]) and label.endswith(keyword[2])
                            and not re.search("[A-Za-z]", label) and same_stat_values(english, label)):
                        record[locale] = label
                        sources[locale] = "client_description"
                continue
            if prior.get("en") == english and has_reusable_stat_translation(prior, locale, english):
                record[locale] = prior[locale]
                sources[locale] = "previous_same_id_and_text"
                continue
            candidates = by_template.get((english, locale), ())
            if len(candidates) == 1:
                record[locale] = next(iter(candidates))
                sources[locale] = "same_english_template"
            elif locale in supplemental.get(english, {}):
                record[locale] = supplemental[english][locale]
                sources[locale] = "supplemental_translation"
            elif len(descriptions) == 1:
                record[locale] = next(iter(descriptions))
                sources[locale] = "client_description"

        if not has_translation(record.get("zh_TW"), english) and has_translation(record.get("zh_CN"), english):
            record["zh_TW"] = convert_to_traditional(record["zh_CN"], english)
            sources["zh_TW"] = "converted_from_zh_CN"
        for locale in LOCALES:
            if has_translation(record.get(locale), english):
                coverage[locale][sources[locale]] += 1

    total = len(stats)
    return {
        locale: {
            "matched": counts.total(),
            "total": total,
            "ratio": round(counts.total() / total, 6) if total else 1.0,
            "exactId": counts["exact_id"],
            "sameBareAndTemplate": counts["same_bare_and_template"],
        }
        for locale, counts in coverage.items()
    }


def complete_item_translations(
    english_names: dict[str, str],
    simplified_names: dict[str, str],
    traditional_names: dict[str, str],
    prior_items: dict[str, Any],
    *,
    client_bases: dict[str, str] | None = None,
) -> None:
    for english in english_names:
        if english_names[english] != english:
            continue
        for locale, names in (("zh_TW", traditional_names), ("zh_CN", simplified_names)):
            if not has_translation(names.get(english), english):
                prior = prior_items.get(english, {})
                if prior.get("en") == english and has_translation(prior.get(locale), english):
                    names[english] = prior[locale]
        if client_bases and not has_translation(traditional_names.get(english), english):
            client_name = client_bases.get(english)
            if has_translation(client_name, english):
                traditional_names[english] = client_name
        if not has_translation(traditional_names.get(english), english) and has_translation(
            simplified_names.get(english), english
        ):
            traditional_names[english] = convert_to_traditional(simplified_names[english])
