from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from opencc import OpenCC


LOCALES = ("zh_CN", "zh_TW")
HAN_RE = re.compile(r"[\u3400-\u9fff]")
NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
TO_SIMPLIFIED = OpenCC("t2s").convert
TO_TRADITIONAL = OpenCC("s2t").convert
STAT_TRANSLATIONS_PATH = Path(__file__).with_name("trade-stat-translations.tsv")


def has_translation(value: str | None, english: str) -> bool:
    return bool(value and value.strip() != english.strip() and HAN_RE.search(value))


def convert_chinese(value: str, locale: str, english: str = "") -> str:
    if locale == "zh_CN":
        result = TO_SIMPLIFIED(value)
        if english.startswith("Bonded:"):
            result = re.sub(r"^命定\s*[:：]", "羁绊：", result)
        return result.replace("符文保护", "符文结界").replace("满溢", "溢出")
    result = TO_TRADITIONAL(value)
    if english.startswith("Bonded:"):
        result = re.sub(r"^羈絆\s*[:：]", "命定：", result)
    return result.replace("符文結界", "符文保護")


def simplified_trade_catalog(value: Any, prior_localization: dict[str, Any]) -> Any:
    """Preserve unambiguous prior wording when converting a current Taiwan catalogue."""

    candidates: dict[str, set[str]] = {}
    for section in ("strings", "staticEntryTexts", "leagueOptions"):
        for record in prior_localization.get(section, {}).values():
            simplified = record.get("zh_CN", "")
            traditional = record.get("zh_TW", "")
            if HAN_RE.search(simplified) and HAN_RE.search(traditional):
                candidates.setdefault(traditional, set()).add(simplified)
    prior_text = {
        text: next(iter(names)) for text, names in candidates.items() if len(names) == 1
    }

    def translate(node: Any) -> Any:
        if isinstance(node, list):
            return [translate(child) for child in node]
        if isinstance(node, dict):
            return {
                key: (prior_text.get(child) or convert_chinese(child, "zh_CN"))
                if isinstance(child, str) and key in ("text", "label", "title", "placeholder", "tip", "type", "name")
                else translate(child)
                for key, child in node.items()
            }
        return node

    return translate(value)


def load_stat_translations(path: Path = STAT_TRANSLATIONS_PATH) -> dict[str, dict[str, str]]:
    translations: dict[str, dict[str, str]] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line or line.startswith("//"):
            continue
        english, *localized = (field.replace(" // ", "\n") for field in line.split("\t"))
        if english in translations or len(localized) not in (1, 2) or any(
            not has_translation(value, english)
            or english.count("#") != value.count("#")
            or sorted(NUMBER_RE.findall(english)) != sorted(NUMBER_RE.findall(value))
            for value in localized
        ):
            raise ValueError(f"{path}:{line_number}: invalid Trade stat translation for {english!r}")
        translations[english] = dict(zip(("zh_TW", "zh_CN"), localized))
    return translations


def complete_stat_translations(
    stats: dict[str, Any], previous: dict[str, Any], supplemental: dict[str, dict[str, str]]
) -> dict[str, Any]:
    """Fill gaps by verified English template, then by matching Chinese regional text."""

    by_template: dict[tuple[str, str], set[str]] = {}
    for records in (stats, previous):
        for record in records.values():
            english = record["en"]
            for locale in LOCALES:
                value = record.get(locale)
                if has_translation(value, english):
                    by_template.setdefault((english, locale), set()).add(value)

    coverage = {locale: Counter() for locale in LOCALES}
    for stat_id, record in stats.items():
        english = record["en"]
        sources = record["sources"]
        prior = previous.get(stat_id, {})
        for locale in LOCALES:
            if has_translation(record.get(locale), english):
                continue
            if prior.get("en") == english and has_translation(prior.get(locale), english):
                record[locale] = prior[locale]
                sources[locale] = "previous_same_id_and_text"
                continue
            candidates = by_template.get((english, locale), ())
            if len(candidates) == 1:
                record[locale] = next(iter(candidates))
                sources[locale] = "same_english_template"

        for locale, value in supplemental.get(english, {}).items():
            if not has_translation(record.get(locale), english):
                record[locale] = value
                sources[locale] = "supplemental_translation"

        for locale, other in (("zh_CN", "zh_TW"), ("zh_TW", "zh_CN")):
            if not has_translation(record.get(locale), english) and has_translation(record.get(other), english):
                record[locale] = convert_chinese(record[other], locale, english)
                sources[locale] = f"converted_from_{other}"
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
) -> None:
    for english in english_names:
        if english_names[english] != english:
            continue
        for locale, names in (("zh_TW", traditional_names), ("zh_CN", simplified_names)):
            if not has_translation(names.get(english), english):
                prior = prior_items.get(english, {})
                if prior.get("en") == english and has_translation(prior.get(locale), english):
                    names[english] = prior[locale]
        if not has_translation(simplified_names.get(english), english) and has_translation(
            traditional_names.get(english), english
        ):
            simplified_names[english] = convert_chinese(traditional_names[english], "zh_CN")
        if not has_translation(traditional_names.get(english), english) and has_translation(
            simplified_names.get(english), english
        ):
            traditional_names[english] = convert_chinese(simplified_names[english], "zh_TW")
