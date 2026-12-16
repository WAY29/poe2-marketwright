import asyncio
import unittest
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

SCRIPT_ROOT = Path(__file__).resolve().parents[1]
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from build_extension_data import (
    DisplayMetadataCoverageError,
    PageArtifacts,
    TradeLocalizationCoverageError,
    TRADE_ITEM_PREFIX_LOCALIZATIONS,
    TRADE_ITEM_TOOLTIP_TERM_LOCALIZATIONS,
    build_gem_tooltip_localizations,
    build_result_effect_texts,
    build_result_stat_variants,
    parse_flavour_text,
    magic_mod_names,
    build_safe_numeric_trade_item_localizations,
    build_static_gem_names,
    build_trade_filter_page_localizations,
    build_trade_category_page_localizations,
    collect_trade_filter_option_localizations,
    collect_trade_league_localizations,
    build_trade_option_text_localizations,
    build_trade_item_localization_bundle,
    build_verified_unique_trade_item_localizations,
    build_display_metadata,
    build_trade_stat_group_records,
    build_item_display_metadata,
    build_trade_item_group_display_names,
    build_trade_localization_metadata,
    build_trade_stat_records,
    build_trade_stat_universe,
    collect_poe2db_unique_item_pages,
    collect_poe2db_passive_skill_pages,
    collect_unique_item_stat_artifacts,
    collect_base_item_mod_stat_artifacts,
    build_unique_item_names_by_page,
    build_unique_item_type_artifacts,
    add_verified_unique_item_localized_selection_aliases,
    build_trade_skill_stat_index,
    build_item_name_map,
    build_item_name_selection_map,
    add_exact_item_localized_selection_aliases,
    build_page_categories,
    build_trade_stat_index,
    build_affix_effects,
    build_tier_mappings,
    canonicalize_stat_text,
    extract_rollable_ranges,
    extract_rollable_minimums,
    normalize_poe2db_localized_stat_template,
    load_page_artifacts,
    load_unique_item_page_cache,
    map_granted_skill_names_to_trade_stats,
    map_affix_to_trade_stat_ids,
    map_affix_text_to_trade_stat_ids,
    map_trade_stat_texts_to_trade_stat_ids,
    parse_page_html_artifacts,
    parse_poe2db_item_title,
    parse_poe2db_unique_item_fields,
    parse_poe2db_item_name_slugs,
    parse_poe2db_gem_cards,
    parse_poe2db_passive_skill_page,
    parse_poe2db_stat_source_records,
    build_verified_poe2db_passive_skill_localizations,
    build_verified_poe2db_stat_mod_localizations,
    apply_verified_poe2db_stat_localizations,
    apply_verified_item_prefix_localizations,
    poe2db_item_slug,
    split_into_batches,
    split_affix_stat_lines,
    write_unique_item_page_cache,
)
from poe2_client_data import ClientItemNames
from season_localization import (
    complete_item_translations,
    complete_stat_translations,
    load_stat_translations,
    simplified_trade_catalog,
)


class TradeStatMappingTests(unittest.TestCase):
    def test_multiline_rune_effect_keeps_its_full_text_and_numeric_identity(self):
        def card(scope, effect):
            return parse_poe2db_stat_source_records(
                '<a class="whiteitem SoulCore" href="Legacy_of_Olrovasara">Rune</a>'
                f'<div class="implicitMod"><a class="ItemClasses" href="One_Hand_Maces">{scope}</a>: {effect}</div>',
                "Runes",
            )

        english = (
            "One Hand Maces: On Hitting an enemy, gains maximum added Lightning damage equal to "
            "the enemy's Power for 20 seconds, up to a total of 120"
        )
        sources = {
            "us": card("One Hand Maces", "On Hitting an enemy, gains maximum added Lightning damage equal to<br/>"
                         "the enemy's <span>Power</span> for 20 seconds, up to a total of <span>120</span>"),
            "cn": card("单手锤", "击中敌人时，获得相当于敌人威力值的<br />额外闪电伤害上限，最多 120，持续 20 秒"),
            "tw": card("單手錘", "擊中敵人時，在20秒內獲得等同於敵人強度的最大附加閃電傷害，最高總計120"),
        }
        result = build_result_effect_texts(sources)
        self.assertEqual(result[english]["zh_TW"], "單手錘: 擊中敵人時，在20秒內獲得等同於敵人強度的最大附加閃電傷害，最高總計120")
        self.assertTrue(result[english]["zh_CN"].endswith("最多 120，持续 20 秒"))
        self.assertNotIn(english.split(" the enemy's")[0], result)
        sources["cn"] = card("单手锤", "最多 121，持续 20 秒")
        self.assertNotIn("zh_CN", build_result_effect_texts(sources)[english])

    def test_stat_source_void_tags_keep_sibling_effects_and_cards_separate(self):
        def cards(locale, first, second):
            return parse_poe2db_stat_source_records(
                '<a class="whiteitem" href="Earlier">Item</a>'
                f'<div class="flex-grow-1 ms-2"><div><a class="UniqueItem" href="/{locale}/First">First</a></div>'
                f'<div class="implicitMod"><img class="grantsSkill"/>{first}<br>30%</div>'
                '<div class="explicitMod">Another effect</div></div>'
                '<div class="flex-grow-1 ms-2"><div><a class="PassiveSkills" href="Second">Second</a></div>'
                f'<div class="implicitMod"><span>{second}<br/></span>30%</div></div>'
                '<div class="flex-grow-1 ms-2"><div class="implicitMod">Missing identity</div></div>', "Charms",
            )

        us = cards("us", "Gain", "Recover")
        self.assertEqual([(r.item_key, r.text) for r in us], [
            ("First", "Gain 30%"), ("First", "Another effect"), ("Second", "Recover 30%"),
        ])
        result = build_result_effect_texts({"us": us, "tw": cards("tw", "獲得", "回復")})
        self.assertEqual(result["Gain 30%"]["zh_TW"], "獲得 30%")
        self.assertEqual(result["Recover 30%"]["zh_TW"], "回復 30%")
        self.assertNotIn("Another effect", result)

    def test_fixed_effects_join_by_card_scope_and_values_without_using_order(self):
        def records(*effects):
            return parse_poe2db_stat_source_records(
                '<a class="whiteitem" href="Legacy">Item</a>'
                + ''.join(f'<div class="{section}">{effect}</div>' for section, effect in effects), "Runes",
            )

        result = build_result_effect_texts({
            "us": records(("enchantMod", "Socket-bound"), ("implicitMod", "Staves: Gain 30%"),
                          ("implicitMod", "Shields: Gain 10%"), ("utilityMod", "Grants Immunity to Shock")),
            "tw": records(("implicitMod", "盾牌: 獲得10%"), ("implicitMod", "長杖: 獲得30%"),
                          ("enchantMod", "插槽綁定"), ("utilityMod", "賦予感電免疫")),
            "cn": records(("implicitMod", "获得 10%"), ("implicitMod", "增加 10%"), ("implicitMod", "获得 25%")),
        })
        self.assertEqual(result["Staves: Gain 30%"], {"zh_TW": "長杖: 獲得30%"})
        self.assertEqual(result["Shields: Gain 10%"], {"zh_TW": "盾牌: 獲得10%"})
        self.assertEqual(result["Socket-bound"], {"zh_TW": "插槽綁定"})
        self.assertEqual(result["Grants Immunity to Shock"], {"zh_TW": "賦予感電免疫"})

    def test_bonded_heading_is_distinct_from_unscaled_effects_on_modern_cards(self):
        def card(heading, effect):
            return parse_poe2db_stat_source_records(
                '<a class="whiteitem" href="Legacy">Item</a>'
                f'<div class="bondedMod"><span class="KeywordPopups">{heading[:-1]}</span>{heading[-1]}</div>'
                f'<div class="bondedMod">{effect}</div>', "Runes",
            )

        sources = {
            "us": card("Bonded:", "Talismans: Enemies in your Presence are Hindered"),
            "cn": card("羁绊：", "魔符: 当你在场时，敌人受到阻滞效果"),
            "tw": card("命定:", "魔符: 你存在中的敵人被阻礙"),
        }
        result = build_result_effect_texts(sources)
        self.assertEqual(result["Bonded:"], {"zh_TW": "命定:", "zh_CN": "羁绊："})
        self.assertEqual(result["Talismans: Enemies in your Presence are Hindered"]["zh_TW"], "魔符: 你存在中的敵人被阻礙")
        sources["tw"].extend(card("衝突:", "魔符: 你存在中的敵人被阻礙"))
        self.assertEqual(build_result_effect_texts(sources)["Bonded:"], {"zh_CN": "羁绊："})

    def test_bonded_effects_with_the_same_number_use_the_target_class_link(self):
        def card(*effects):
            return parse_poe2db_stat_source_records(
                '<a class="whiteitem SoulCore" href="Emergent_Vigour">Item</a>'
                + ''.join(f'<div class="bondedMod"><a class="ItemClasses " href="{target}">{label}</a>: {effect}</div>'
                          for target, label, effect in effects), "Runes",
            )

        result = build_result_effect_texts({
            "us": card(("Helmets", "Helmets", "+20 to Spirit"), ("Body_Armours", "Body Armours", "+20 to Strength")),
            "cn": card(("Body_Armours", "护甲", "+20 力量"), ("Helmets", "头盔", "+20 精魂")),
            "tw": card(("Boots", "鞋子", "+20 點力量")),
        })
        self.assertEqual(result["Helmets: +20 to Spirit"], {"zh_CN": "头盔: +20 精魂"})
        self.assertEqual(result["Body Armours: +20 to Strength"], {"zh_CN": "护甲: +20 力量"})

    def test_result_variants_require_a_catalogue_sibling_and_unambiguous_translation(self):
        records = [{"en": "Dazes on Hit"}]
        group = {"Dazes on Hit": "擊中時造成目眩", "#% chance to Daze on Hit": "擊中時有#%機率造成目眩"}
        found = build_result_stat_variants({"zh_TW": [group, {"Other": "其他"}]}, records)
        self.assertNotIn("Other", found)
        self.assertEqual(found["#% chance to Daze on Hit"]["zh_TW"], "擊中時有#%機率造成目眩")
        conflict = build_result_stat_variants({"zh_TW": [group, {**group, "#% chance to Daze on Hit": "衝突"}]}, records)
        self.assertNotIn("#% chance to Daze on Hit", conflict)

    def test_flavour_text_uses_the_complete_quotation_and_rejects_different_cards(self):
        card = '<div class="FlavourText">First<br/>Second</div>'
        self.assertEqual(parse_flavour_text(card * 2), "First\nSecond")
        self.assertEqual(parse_flavour_text(card + card.replace("First", "Other")), "")

    def test_magic_modifier_join_uses_class_generation_family_and_level_not_order(self) -> None:
        def row(name, level, **overrides):
            return {"name": name, "required_level": level, "generation_type_id": "1", "item_class_id": 79,
                    "families": ["PhysicalDamage"], "spawn_on": ["one_hand_weapon"], "affix_group": "normal",
                    "text_html": "", "fossil_tags": [], **overrides}

        english = magic_mod_names([row("Gleaming", 46), row("Burnished", 8)])
        localized = magic_mod_names([
            row("甲", 8), row("乙", 8), row("熠熠的", 46), row("无关", 46, generation_type_id="2"),
            row("无关", 46, item_class_id=75), row("无关", 46, families=[]), row("无关", 46, affix_group="corrupted"),
        ])
        self.assertEqual({name: localized.get(key) for key, name in english.items()}, {"Gleaming": "熠熠的", "Burnished": None})

    def test_magic_names_separate_same_level_resources_and_roll_ranges(self):
        def row(name, tags, roll):
            return {"name": name, "affix_group": "normal", "generation_type_id": "1", "item_class_id": 1,
                    "required_level": 14, "families": ["FlaskRecoveryAmount"], "spawn_on": ["utility_flask"],
                    "fossil_tags": tags, "text_html": f'<span class="mod-value">{roll}</span>'}

        english = magic_mod_names([
            row("Floral", ["charm", "life"], "(35—52)"), row("Soaked", ["charm", "mana"], "(35—52)"),
            row("Another", [], "(70—100)"), row("Fixed", [], "1"), row("Unknown", [], "3"),
        ])
        localized = magic_mod_names([
            row("固定", [], "1"), row("浸泡的", ["mana", "charm"], "(35—52)"), row("不同", [], "4"),
            row("植被的", ["life", "charm"], "(35—52)"), row("区间", [], "(70—100)"),
        ])
        self.assertEqual({name: localized.get(key) for key, name in english.items()}, {
            "Floral": "植被的", "Soaked": "浸泡的", "Another": "区间", "Fixed": "固定", "Unknown": None,
        })
        key = next(iter(magic_mod_names([row("Bright", ["charm"], "(148—200)")])))
        self.assertNotIn(key, magic_mod_names([row("光明的", ["charm"], "(148—199)")]))

    def test_stat_fallback_keeps_current_official_labels_and_rejects_ambiguous_templates(self) -> None:
        stats = {
            "existing": {"en": "New skill", "zh_CN": "New skill", "zh_TW": "新技能",
                         "sources": {"zh_CN": "fallback", "zh_TW": "exact_id"}},
            "new": {"en": "New modifier", "zh_CN": "New modifier", "zh_TW": "New modifier",
                    "sources": {"zh_CN": "fallback", "zh_TW": "exact_id"}},
            "ambiguous": {"en": "Charge", "zh_CN": "Charge", "zh_TW": "Charge",
                          "sources": {"zh_CN": "fallback", "zh_TW": "fallback"}},
        }
        previous = {
            "existing": {"en": "New skill", "zh_CN": "新技能", "zh_TW": "新技能",
                         "sources": {"zh_CN": "converted_from_zh_TW"}},
            "old": {"en": "New modifier", "zh_CN": "新词缀", "zh_TW": "新詞綴",
                    "sources": {"zh_CN": "converted_from_zh_TW"}},
            "a": {"en": "Charge", "zh_CN": "充能", "zh_TW": "充能"},
            "b": {"en": "Charge", "zh_CN": "冲锋", "zh_TW": "衝鋒"},
        }
        coverage = complete_stat_translations(stats, previous, {
            "New modifier": {"zh_TW": "新詞綴", "zh_CN": "新增词条"},
        })
        self.assertEqual(stats["existing"]["zh_CN"], "New skill")
        self.assertEqual(stats["existing"]["sources"]["zh_TW"], "exact_id")
        self.assertEqual(stats["new"]["zh_CN"], "新增词条")
        self.assertEqual(stats["ambiguous"]["zh_TW"], "Charge")
        self.assertEqual(coverage["zh_CN"]["matched"], 1)
        self.assertEqual(coverage["zh_TW"]["matched"], 2)
        self.assertEqual(coverage["zh_TW"]["exactId"], 1)

    def test_affinities_use_the_tier_and_name_and_preserve_regional_translations(self):
        def stat(name, cn=""):
            return {"en": "Grants " + name, "zh_CN": cn or "获得 " + name, "zh_TW": "賦予" + name,
                    "sources": {"zh_CN": "exact_id", "zh_TW": "exact_id"}}

        stats = {
            "explicit.stat_1867001943|1": stat("Lesser Molten Affinity"),
            "explicit.stat_3850797892|4": stat("Moderate Glacial Affinity"),
            "explicit.stat_3850797892|5": stat("Moderate Arctic Affinity"),
            "explicit.stat_2541588780|1": stat("Greater Molten Affinity", "国服独立译名"),
            "explicit.stat_1867001943|9": stat("Moderate Charged Affinity"),
            "explicit.stat_3850797892|60": stat("Moderate Unknown Affinity"),
            "explicit.stat_3850797892": stat("Moderate Glacial Affinity"),
            "explicit.other|4": stat("Moderate Glacial Affinity"),
        }
        complete_stat_translations(stats, {}, {})
        self.assertEqual(stats["explicit.stat_1867001943|1"]["zh_CN"], "获得 低阶熔火亲和")
        self.assertEqual(stats["explicit.stat_3850797892|4"]["zh_TW"], "賦予中階冰川親和")
        self.assertEqual(stats["explicit.stat_3850797892|5"]["zh_CN"], "获得 中阶极地亲和")
        self.assertEqual(stats["explicit.stat_2541588780|1"]["zh_TW"], "賦予高階熔火親和")
        self.assertEqual(stats["explicit.stat_2541588780|1"]["zh_CN"], "国服独立译名")
        for key in ("explicit.stat_1867001943|9", "explicit.stat_3850797892|60", "explicit.stat_3850797892", "explicit.other|4"):
            self.assertEqual(stats[key]["sources"], {"zh_CN": "exact_id", "zh_TW": "exact_id"})

    def test_skill_level_parameters_require_an_exact_gem_and_keep_resolved_trade_names(self):
        def level(name, **labels):
            text = f"+# to Level of all {name} Skills"
            return {"en": text, "zh_CN": text, "zh_TW": text, "sources": {key: "exact_id" for key in labels}, **labels}

        stats = {
            "explicit.stat_448592698|248": level("Blade Plunge"),
            "explicit.stat_448592698|289": level("Cloak of Darkness", zh_TW="全部Cloak of Darkness技能+#等級"),
            "explicit.skill|7": level("Echo", zh_CN="已有译名 +#"),
            "explicit.skill|8": level("Different"),
            "explicit.generic": level("Attack"),
        }
        gems = {
            "Blade Plunge": {"en": "Blade Plunge", "zh_CN": "刃爆", "zh_TW": "裂地刃落"},
            "Cloak of Darkness": {"en": "Cloak of Darkness", "zh_TW": "黑暗斗篷"},
            "Echo": {"en": "Echo", "zh_CN": "回声", "zh_TW": "回聲"},
            "Attack": {"en": "Attack", "zh_CN": "攻击", "zh_TW": "攻擊"},
            "Different": {"en": "Echo", "zh_CN": "回声"},
        }
        coverage = complete_stat_translations(stats, {}, {}, gems=gems)
        self.assertEqual(stats["explicit.stat_448592698|248"]["zh_CN"], "所有刃爆技能等级 +#")
        self.assertEqual(stats["explicit.stat_448592698|248"]["zh_TW"], "全部裂地刃落技能+#等級")
        self.assertEqual(stats["explicit.stat_448592698|289"]["zh_TW"], "全部黑暗斗篷技能+#等級")
        self.assertEqual(stats["explicit.stat_448592698|289"]["zh_CN"], "+# to Level of all Cloak of Darkness Skills")
        self.assertEqual(stats["explicit.skill|7"]["zh_CN"], "已有译名 +#")
        self.assertEqual(stats["explicit.skill|8"]["zh_CN"], stats["explicit.skill|8"]["en"])
        self.assertEqual(stats["explicit.generic"]["zh_CN"], stats["explicit.generic"]["en"])
        self.assertEqual(coverage["zh_CN"]["matched"], 2)

    def test_radius_effects_and_client_descriptions_require_unambiguous_sources(self):
        small = "Small Passive Skills in Radius also grant "
        notable = "Notable Passive Skills in Radius also grant "
        pierce = "#% Surpassing chance to Pierce a target"
        chest = "Area contains an additional Magic Chest"

        def stat(en, cn=""):
            return {"en": en, "zh_CN": cn or en, "zh_TW": en, "sources": {"zh_CN": "exact_id" if cn else "fallback"}}

        stats = {
            "small": stat(small + "#% increased maximum Life"),
            "life": stat("#% increased maximum Life", "生命上限提高 #%"),
            "fractured.pierce": stat(notable + pierce, "范围内的核心天赋同时提供 " + pierce),
            "ambiguous": stat(small + "Charge"), "a": stat("Charge", "充能"), "b": stat("Charge", "冲锋"),
            "bad": stat(notable + "Gain # Mana"), "mana": stat("Gain # Mana", "获得 1 魔力"),
            "chest": stat(chest), "conflict": stat("Other"),
            "unused": stat("DNT-UNUSED Old description"),
        }
        client = {"zh_CN": [{chest: "该区域会出现额外 1 个魔法箱子", "Other": "其他"}, {"Other": "冲突"}]}
        previous = {"pierce": stat(pierce, "有 #% 溢出几率穿透目标")}
        complete_stat_translations(stats, previous, {}, client_variants=client)
        self.assertEqual(stats["small"]["zh_CN"], "范围内的小型天赋同时提供 生命上限提高 #%")
        self.assertEqual(stats["fractured.pierce"]["zh_CN"], "范围内的核心天赋同时提供 有 #% 溢出几率穿透目标")
        self.assertEqual(stats["chest"]["zh_CN"], "该区域会出现额外 1 个魔法箱子")
        for key in ("ambiguous", "bad", "conflict", "unused"):
            self.assertEqual(stats[key]["zh_CN"], stats[key]["en"])

    def test_client_keyword_repairs_survive_a_build_without_the_client_only_for_the_same_stat(self):
        english = "Hits with this Weapon Impale"
        exposed = "以此MartialWeapon造成的擊中會穿刺"
        fixed = "以此武器造成的擊中會穿刺"

        def record(en):
            return {"en": en, "zh_CN": en, "zh_TW": exposed, "sources": {"zh_TW": "exact_id"}}

        previous = {"id": record(english)}
        complete_stat_translations(previous, {}, {}, client_variants={"zh_TW": [{english: fixed}]})
        self.assertEqual(previous["id"]["zh_TW"], fixed)
        stats = {"id": record(english), "other": record(english)}
        complete_stat_translations(stats, previous, {})
        self.assertEqual(stats["id"]["zh_TW"], fixed)
        self.assertEqual(stats["other"]["zh_TW"], exposed)
        changed = {"id": record("Hits with this Weapon Impale Frozen Enemies")}
        complete_stat_translations(changed, previous, {})
        self.assertEqual(changed["id"]["zh_TW"], exposed)

    def test_stat_translation_data_preserves_placeholders_and_fixed_numbers(self) -> None:
        self.assertIn("#% more Spell Damage", load_stat_translations())
        with TemporaryDirectory() as directory:
            invalid = Path(directory) / "translations.tsv"
            invalid.write_text("Gain # Life for 4 seconds\t獲得#生命，持續4秒\t获得#生命，持续5秒\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid Trade stat translation"):
                load_stat_translations(invalid)

    def test_client_base_and_gem_names_fill_only_verified_item_gaps(self) -> None:
        english = {"Base": "Base", "Gem": "Gem", "Previous": "Previous", "No translation": "No translation",
                   "Wrong title": "Other title"}
        simplified = {"Gem": "简中宝石"}
        traditional = {"Base": "站點基底"}
        complete_item_translations(
            english, simplified, traditional,
            {"Previous": {"en": "Previous", "zh_TW": "先前譯名"}},
            client_bases={"Base": "客戶端基底", "Gem": "客戶端寶石", "Previous": "客戶端譯名",
                          "No translation": "No translation", "Wrong title": "錯誤譯名"},
        )
        self.assertEqual(traditional, {"Base": "站點基底", "Gem": "客戶端寶石", "Previous": "先前譯名"})
        self.assertEqual(simplified, {"Gem": "简中宝石"})

    def test_trade_interface_fallback_matches_prior_simplified_labels_by_english(self) -> None:
        english = {"result": [{"id": "annul", "text": "Orb of Annulment"}, {"id": "new", "text": "New Orb"}]}
        prior = {"strings": {"Orb of Annulment": {
            "en": "Orb of Annulment", "zh_CN": "剥离石", "zh_TW": "無效石",
        }}}
        self.assertEqual(simplified_trade_catalog(english, prior), {
            "result": [{"id": "annul", "text": "剥离石"}, {"id": "new", "text": "New Orb"}],
        })

    def test_static_gem_names_use_stable_entry_ids(self) -> None:
        def catalogue(first, second):
            return {"result": {"UncutGems": {"entries": [
                {"id": "uncut-skill-gem-2", "text": second},
                {"id": "uncut-skill-gem-1", "text": first},
            ]}}}

        name = "Uncut Skill Gem (Level 2)"
        names = build_static_gem_names(
            {name}, catalogue("Uncut Skill Gem (Level 1)", name),
            catalogue("未切割的技能宝石（等级 1）", "未切割的技能宝石（等级 2）"),
            catalogue("未切割的技能寶石（等級 1）", "未切割的技能寶石（等級 2）"),
        )
        self.assertEqual(names, {name: ("未切割的技能宝石（等级 2）", "未切割的技能寶石（等級 2）")})
        self.assertEqual(
            build_static_gem_names(
                {name}, catalogue("Uncut Skill Gem (Level 1)", name), {},
                catalogue("未切割的技能寶石（等級 1）", "未切割的技能寶石（等級 2）"),
            ),
            {name: (name, "未切割的技能寶石（等級 2）")},
        )

    def test_incomplete_modifier_scrapes_cannot_be_published(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.json").write_text('{"errors":[{"error":"missing page"}],"pages":[]}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Incomplete modifier scrape"):
                load_page_artifacts(root, {})
            (root / "index.json").write_text(
                '{"pages":[{"page_slug":"Targes","page_url":"https://poe2db.tw/us/Targes","file":"Targes.json"}]}',
                encoding="utf-8",
            )
            (root / "Targes.json").write_text('{"affixes":[]}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid modifier page"):
                load_page_artifacts(root, {})

    @patch("build_extension_data.fetch_text", return_value="<html></html>")
    @patch("build_extension_data.build_async_client")
    def test_discards_all_cached_locales_when_a_passive_hash_is_reused(self, _client, fetch_text) -> None:
        cache = {
            "pages": {
                "123": {
                    locale: {"hash": "123", "name": name, "effects": ["old effect"]}
                    for locale, name in (("us", "Old Passive"), ("cn", "旧天赋"), ("tw", "舊天賦"))
                }
            }
        }

        pages = asyncio.run(
            collect_poe2db_passive_skill_pages(
                {"crafted.stat_passive|123": "Allocates New Passive"}, workers=1, cache=cache,
            )
        )

        self.assertEqual(cache["pages"], {})
        self.assertEqual(pages, {locale: {"123": {}} for locale in ("us", "cn", "tw")})
        self.assertEqual(
            [call.args[1] for call in fetch_text.call_args_list],
            [f"https://poe2db.tw/{locale}/New_Passive" for locale in ("us", "cn", "tw")],
        )

    def test_gem_cards_match_slug_and_art_not_order_or_localized_title(self) -> None:
        def card(slug, icon, name, tags, text):
            return (
                f'<div class="flex-shrink-0"><a href="/us/{slug}"><img src="{icon}"></a></div>'
                f'<div class="flex-grow-1 ms-2"><div><a class="gemitem" href="/us/{slug}">{name}</a></div>'
                f'<div class="default">{tags}</div><div>Tier: 1</div>{text}</div>'
            )

        english = (
            card("Bitter_Dead", "ward", "Bitter Dead", "<span>Spell</span>, Cold", "Spend <span>Runic Ward</span>.")
            + card("Echo", "active", "Echo", "Spell", "Deal [Cold] damage.")
            + card("Echo", "support", "Echo", "Support", "Supports [AoESkill|AoE] skills.")
            + card("Unknown", "other", "Other", "Unset", "Not traded.")
        )
        localized = (
            card("Echo", "support", "回響", "輔助", "輔助範圍技能。")
            + card("Echo", "active", "回響", "法術", "造成冰冷傷害。")
            + card("Bitter_Dead", "ward", "苦澀衰亡", "冰冷, 法術", "消耗<span>符文保護</span>。")
            + card("Unknown", "other", "其他", "其他", "未交易。")
        ).replace("/us/", "/tw/")
        cards = {"us": parse_poe2db_gem_cards(english), "tw": parse_poe2db_gem_cards(localized)}
        result = build_gem_tooltip_localizations({"Bitter Dead", "Echo"}, cards)
        self.assertEqual(result["tags"], {
            "Spell": {"zh_TW": "法術"}, "Cold": {"zh_TW": "冰冷"}, "Support": {"zh_TW": "輔助"},
        })
        self.assertEqual(result["descriptions"], {
            "Bitter Dead": {"Spend Runic Ward.": {"zh_TW": "消耗符文保護。"}},
            "Echo": {
                "Deal Cold damage.": {"zh_TW": "造成冰冷傷害。"},
                "Supports AoE skills.": {"zh_TW": "輔助範圍技能。"},
            },
        })

        cards["tw"] += parse_poe2db_gem_cards(card("Echo", "active", "回響", "法術", "另一種說明。"))
        result = build_gem_tooltip_localizations({"Bitter Dead", "Echo"}, cards)
        self.assertNotIn("Deal Cold damage.", result["descriptions"]["Echo"])
        ambiguous = build_gem_tooltip_localizations({"Bitter Dead"}, cards)
        self.assertEqual(ambiguous["tags"], {})
        self.assertEqual(parse_poe2db_gem_cards(card("Empty", "empty", "Empty", "Support", ""))[0].description, "")

    def test_defines_verified_gem_popup_property_terms(self) -> None:
        terms = {
            "Buff": {"en": "Buff", "zh_CN": "增益", "zh_TW": "增益效果"},
            "Persistent": {"en": "Persistent", "zh_CN": "永久性", "zh_TW": "持續"},
            "Quality": {"en": "Quality", "zh_CN": "品质", "zh_TW": "品質"},
            "Reservation": {"en": "Reservation", "zh_CN": "保留", "zh_TW": "保留"},
            "Requires": {"en": "Requires", "zh_CN": "需求", "zh_TW": "需求"},
            "Dex": {"en": "Dex", "zh_CN": "敏捷", "zh_TW": "敏捷"},
            "Int": {"en": "Int", "zh_CN": "智慧", "zh_TW": "智慧"},
        }
        self.assertEqual({key: TRADE_ITEM_TOOLTIP_TERM_LOCALIZATIONS[key] for key in terms}, terms)

    def test_builds_selected_trade_option_texts_from_official_ids(self) -> None:
        english_filters = {
            "result": [
                {
                    "id": "status_filters",
                    "filters": [
                        {
                            "id": "status",
                            "option": {
                                "options": [
                                    {"id": "available", "text": "Instant Buyout and In Person"},
                                    {"id": "securable", "text": "Instant Buyout"},
                                ]
                            },
                        }
                    ],
                }
            ]
        }
        english_leagues = {"result": [{"id": "Runes of Aldur", "text": "Runes of Aldur"}]}

        self.assertEqual(
            build_trade_option_text_localizations(
                english_filters,
                {
                    "status_filters/status": {
                        "available": {"zh_TW": "即刻購買以及面對面交易"},
                        "securable": {"zh_CN": "立即购买", "zh_TW": "即刻購買"},
                    }
                },
                english_leagues,
                {"Runes of Aldur": {"zh_CN": "奥杜尔秘符", "zh_TW": "阿德爾的符文"}},
            ),
            {
                "Instant Buyout": {"en": "Instant Buyout", "zh_CN": "立即购买", "zh_TW": "即刻購買"},
                "Instant Buyout and In Person": {
                    "en": "Instant Buyout and In Person",
                    "zh_TW": "即刻購買以及面對面交易",
                },
                "Runes of Aldur": {"en": "Runes of Aldur", "zh_CN": "奥杜尔秘符", "zh_TW": "阿德爾的符文"},
            },
        )

    def test_collects_trade_league_translations_from_aligned_regional_lists(self) -> None:
        english_leagues = {
            "result": [
                {"id": "Runes of Aldur", "realm": "poe2", "text": "Runes of Aldur"},
                {"id": "HC Runes of Aldur", "realm": "poe2", "text": "HC Runes of Aldur"},
            ]
        }
        simplified_leagues = {
            "result": [
                {"id": "奥杜尔秘符", "realm": "poe2", "text": "奥杜尔秘符"},
                {"id": "奥杜尔秘符（专家）", "realm": "poe2", "text": "奥杜尔秘符（专家）"},
            ]
        }
        traditional_leagues = {
            "result": [
                {"id": "阿德爾的符文", "realm": "poe2", "text": "阿德爾的符文"},
                {"id": "阿德爾的符文 專家模式", "realm": "poe2", "text": "阿德爾的符文 專家模式"},
            ]
        }

        self.assertEqual(
            collect_trade_league_localizations(english_leagues, simplified_leagues, traditional_leagues),
            {
                "HC Runes of Aldur": {"zh_CN": "奥杜尔秘符（专家）", "zh_TW": "阿德爾的符文 專家模式"},
                "Runes of Aldur": {"zh_CN": "奥杜尔秘符", "zh_TW": "阿德爾的符文"},
            },
        )
        traditional_leagues["result"][1]["realm"] = "pc"
        self.assertEqual(
            collect_trade_league_localizations(english_leagues, simplified_leagues, traditional_leagues),
            {
                "HC Runes of Aldur": {"zh_CN": "奥杜尔秘符（专家）"},
                "Runes of Aldur": {"zh_CN": "奥杜尔秘符"},
            },
        )

    def test_aligns_shorter_regional_league_lists_and_overrides_event_leagues(self) -> None:
        english_leagues = {
            "result": [
                {"id": "Forbidden Rites", "realm": "poe2", "text": "Forbidden Rites"},
                {"id": "HC Forbidden Rites", "realm": "poe2", "text": "HC Forbidden Rites"},
                {"id": "Runes of Aldur", "realm": "poe2", "text": "Runes of Aldur"},
                {"id": "HC Runes of Aldur", "realm": "poe2", "text": "HC Runes of Aldur"},
            ]
        }
        simplified_leagues = {
            "result": [
                {"id": "奥杜尔秘符", "realm": "poe2", "text": "奥杜尔秘符"},
                {"id": "奥杜尔秘符（专家）", "realm": "poe2", "text": "奥杜尔秘符（专家）"},
            ]
        }
        traditional_leagues = {
            "result": [
                {"id": "阿德爾的符文", "realm": "poe2", "text": "阿德爾的符文"},
                {"id": "阿德爾的符文 專家模式", "realm": "poe2", "text": "阿德爾的符文 專家模式"},
            ]
        }

        self.assertEqual(
            collect_trade_league_localizations(english_leagues, simplified_leagues, traditional_leagues),
            {
                "Forbidden Rites": {"zh_CN": "禁忌仪式", "zh_TW": "禁斷儀式"},
                "HC Forbidden Rites": {"zh_CN": "禁忌仪式（专家）", "zh_TW": "禁斷儀式 專家模式"},
                "HC Runes of Aldur": {"zh_CN": "奥杜尔秘符（专家）", "zh_TW": "阿德爾的符文 專家模式"},
                "Runes of Aldur": {"zh_CN": "奥杜尔秘符", "zh_TW": "阿德爾的符文"},
            },
        )

    def test_collects_trade_status_option_translations_by_stable_id(self) -> None:
        simplified_filters = {
            "result": [
                {
                    "id": "status_filters",
                    "filters": [
                        {
                            "id": "status",
                            "option": {"options": [{"id": "securable", "text": "立即购买"}]},
                        }
                    ],
                }
            ]
        }
        traditional_filters = {
            "result": [
                {
                    "id": "status_filters",
                    "filters": [
                        {
                            "id": "status",
                            "option": {
                                "options": [
                                    {"id": "available", "text": "即刻購買以及面對面交易"},
                                    {"id": "securable", "text": "即刻購買"},
                                    {"id": "onlineleague", "text": "面對面交易(聯盟在線)"},
                                    {"id": "online", "text": "面對面交易(在線)"},
                                    {"id": "any", "text": "任何"},
                                ]
                            },
                        }
                    ],
                }
            ]
        }

        self.assertEqual(
            collect_trade_filter_option_localizations(simplified_filters, traditional_filters),
            {
                "status_filters/status": {
                    "any": {"zh_TW": "任何"},
                    "available": {"zh_TW": "即刻購買以及面對面交易"},
                    "online": {"zh_TW": "面對面交易(在線)"},
                    "onlineleague": {"zh_TW": "面對面交易(聯盟在線)"},
                    "securable": {"zh_CN": "立即购买", "zh_TW": "即刻購買"},
                }
            },
        )

    def test_collects_trade_price_option_translations_by_stable_id(self) -> None:
        english_filters = {
            "result": [
                {
                    "id": "trade_filters",
                    "filters": [
                        {
                            "id": "price",
                            "option": {"options": [{"id": "mirror", "text": "Mirror of Kalandra"}]},
                        }
                    ],
                }
            ]
        }
        simplified_filters = {
            "result": [
                {
                    "id": "trade_filters",
                    "filters": [
                        {
                            "id": "price",
                            "option": {"options": [{"id": "mirror", "text": "卡兰德的魔镜"}]},
                        }
                    ],
                }
            ]
        }
        traditional_filters = {
            "result": [
                {
                    "id": "trade_filters",
                    "filters": [
                        {
                            "id": "price",
                            "option": {"options": [{"id": "mirror", "text": "卡蘭德魔鏡"}]},
                        }
                    ],
                }
            ]
        }

        self.assertEqual(
            collect_trade_filter_option_localizations(simplified_filters, traditional_filters, english_filters),
            {"trade_filters/price": {"mirror": {"en": "Mirror of Kalandra", "zh_CN": "卡兰德的魔镜", "zh_TW": "卡蘭德魔鏡"}}},
        )

    @patch("build_extension_data.build_async_client")
    def test_reuses_cached_unique_item_pages_without_requests(self, build_async_client: object) -> None:
        class Client:
            async def __aenter__(self) -> "Client":
                return self

            async def __aexit__(self, *args: object) -> None:
                return None

            async def get(self, *args: object, **kwargs: object) -> None:
                raise AssertionError("cached pages must not be fetched")

        build_async_client.return_value = Client()
        cache = {
            "version": 1,
            "pages": {
                "From_Nothing": {
                    "us": {
                        "name": "From Nothing",
                        "type": "Diamond",
                        "flavourText": "",
                        "itemModTexts": ["Grants Skill: Parry"],
                        "itemModTextsVersion": 2,
                    },
                    "cn": {"name": "无根之源", "type": "宝钻", "flavourText": ""},
                    "tw": {"name": "從無到有", "type": "鑽石", "flavourText": ""},
                }
            },
        }
        payload = {
            "result": [
                {
                    "entries": [
                        {
                            "type": "Diamond",
                            "text": "From Nothing Diamond",
                            "name": "From Nothing",
                            "flags": {"unique": True},
                        }
                    ]
                }
            ]
        }

        pages = asyncio.run(collect_poe2db_unique_item_pages(payload, 1, cache=cache))
        patterns, stat_ids = asyncio.run(
            collect_unique_item_stat_artifacts(
                {"Jewels": ["From Nothing"]},
                {},
                [],
                1,
                cache=cache,
                trade_skill_stat_index={"parry": {("Grants Skill: Level # Parry", "skill.parry")}},
            )
        )

        self.assertEqual(pages["From_Nothing"]["cn"]["name"], "无根之源")
        self.assertEqual(patterns, {"Jewels": ["Grants Skill: Level # Parry"]})
        self.assertEqual(stat_ids, {"Jewels": ["skill.parry"]})

    @patch("build_extension_data.fetch_text")
    @patch("build_extension_data.build_async_client")
    def test_refreshes_untranslated_unique_titles_and_missing_quotation_fields(self, _client, fetch_text):
        payload = {"result": [{"entries": [{
            "name": "Screamcatcher", "type": "Roaring Staff", "text": "Screamcatcher Roaring Staff",
            "flags": {"unique": True},
        }]}]}
        cache = {"pages": {"Screamcatcher": {
            "us": {"name": "Screamcatcher", "itemModTexts": [], "itemModTextsVersion": 2},
            "cn": {"name": "Screamcatcher", "type": "咆哮长杖", "flavourText": ""},
            "tw": {"name": "捕嘯者", "type": "咆哮長杖", "flavourText": ""},
        }}}

        async def fetch_page(_, url):
            title, base, quote = {
                "us": ("Screamcatcher", "Roaring Staff", "Coming soon"),
                "cn": ("囚啸之杖", "咆哮长杖", "敬请期待"),
            }[url.split("/")[-2]]
            return f'<span class="lc">{title}</span><span class="lc">{base}</span><div class="FlavourText">{quote}</div>'

        fetch_text.side_effect = fetch_page
        pages = asyncio.run(collect_poe2db_unique_item_pages(payload, 1, cache=cache))
        items, names, _ = build_verified_unique_trade_item_localizations(payload, pages)
        self.assertEqual(names["Screamcatcher"]["zh_CN"], "囚啸之杖")
        self.assertEqual(items["Screamcatcher Roaring Staff"]["zh_CN"], "囚啸之杖 咆哮长杖")
        self.assertEqual(pages["Screamcatcher"]["us"]["flavourText"], "Coming soon")
        self.assertEqual(pages["Screamcatcher"]["cn"]["flavourText"], "敬请期待")
        asyncio.run(collect_poe2db_unique_item_pages(payload, 1, cache=cache))
        self.assertEqual(fetch_text.await_count, 2)

    @patch("build_extension_data.fetch_text")
    @patch("build_extension_data.build_async_client")
    def test_collects_unique_item_mod_texts_with_english_page_fields(
        self, build_async_client: object, fetch_text: object
    ) -> None:
        class Client:
            async def __aenter__(self) -> "Client":
                return self

            async def __aexit__(self, *args: object) -> None:
                return None

        async def fetch_page(_: object, url: str) -> str:
            return (
                '<span class="lc">From Nothing</span><span class="lc">Diamond</span>'
                + ('<div class="explicitMod">Grants Skill: Parry</div>' if "/us/" in url else "")
            )

        build_async_client.return_value = Client()
        fetch_text.side_effect = fetch_page
        payload = {
            "result": [
                {
                    "entries": [
                        {
                            "type": "Diamond",
                            "text": "From Nothing Diamond",
                            "name": "From Nothing",
                            "flags": {"unique": True},
                        }
                    ]
                }
            ]
        }

        pages = asyncio.run(
            collect_poe2db_unique_item_pages(payload, 1, batch_delay_seconds=0, cache={"version": 1, "pages": {}})
        )

        self.assertEqual(pages["From_Nothing"]["us"]["itemModTexts"], ["Grants Skill: Parry"])
        self.assertEqual(pages["From_Nothing"]["us"]["itemModTextsVersion"], 2)

    def test_persists_verified_unique_item_page_cache(self) -> None:
        with TemporaryDirectory() as directory:
            cache_path = Path(directory) / "unique-item-pages.json"
            cache = load_unique_item_page_cache(cache_path)
            self.assertEqual(cache, {"version": 1, "pages": {}})

            cache["pages"]["From_Nothing"] = {
                "us": {
                    "name": "From Nothing",
                    "type": "Diamond",
                    "itemModTexts": [],
                    "itemModTextsVersion": 2,
                },
                "cn": {"name": "无根之源", "type": "宝钻"},
                "tw": {"name": "從無到有", "type": "鑽石"},
            }
            write_unique_item_page_cache(cache_path, cache)

            self.assertEqual(load_unique_item_page_cache(cache_path), cache)

    def test_splits_poe2db_fetches_into_bounded_batches(self) -> None:
        self.assertEqual(split_into_batches(["a", "b", "c", "d", "e"], 2), [["a", "b"], ["c", "d"], ["e"]])
        with self.assertRaises(ValueError):
            split_into_batches(["a"], 0)

    def test_builds_unique_item_localizations_from_verified_page_identity(self) -> None:
        payload = {
            "result": [
                {
                    "entries": [
                        {
                            "type": "Diamond",
                            "text": "From Nothing Diamond",
                            "name": "From Nothing",
                            "flags": {"unique": True},
                        },
                        {
                            "type": "Runemastered Diamond",
                            "text": "From Nothing Runemastered Diamond",
                            "name": "From Nothing",
                            "flags": {"unique": True},
                        },
                        {
                            "type": "Emerald",
                            "text": "Grand Spectrum Emerald",
                            "name": "Grand Spectrum",
                            "flags": {"unique": True},
                        },
                        {
                            "type": "Ring",
                            "text": "Unknown Ring",
                            "name": "Unknown",
                            "flags": {"unique": True},
                        },
                    ]
                }
            ]
        }
        pages = {
            "From_Nothing": {
                "us": {"name": "From Nothing", "type": "Diamond"},
                "cn": {"name": "无根之源", "type": "宝钻"},
                "tw": {"name": "從無到有", "type": "鑽石"},
            },
            "Grand_Spectrum": {
                "us": {"name": "Grand Spectrum", "type": "Ruby"},
                "cn": {"name": "聚光之石", "type": "红玉"},
                "tw": {"name": "巨光譜", "type": "紅寶石"},
            },
        }
        item_type_localizations = {
            "Diamond": {"en": "Diamond", "zh_CN": "宝钻", "zh_TW": "鑽石"},
            "Runemastered Diamond": {
                "en": "Runemastered Diamond",
                "zh_CN": "符文师匠宝钻",
                "zh_TW": "符煉鑽石",
            },
            "Emerald": {"en": "Emerald", "zh_CN": "翡翠", "zh_TW": "綠寶石"},
        }

        items, names, report = build_verified_unique_trade_item_localizations(payload, pages, item_type_localizations)

        self.assertEqual(
            items,
            {
                "From Nothing Diamond": {"zh_CN": "无根之源 宝钻", "zh_TW": "從無到有 鑽石"},
                "From Nothing Runemastered Diamond": {
                    "zh_CN": "无根之源 符文师匠宝钻",
                    "zh_TW": "從無到有 符煉鑽石",
                },
                "Grand Spectrum Emerald": {"zh_CN": "聚光之石 翡翠", "zh_TW": "巨光譜 綠寶石"},
            },
        )
        self.assertEqual(report["coverage"]["zh_CN"], {"mapped": 3, "total": 4, "ratio": 0.75})
        self.assertEqual(names, {
            "From Nothing": {"zh_CN": "无根之源", "zh_TW": "從無到有"},
            "Grand Spectrum": {"zh_CN": "聚光之石", "zh_TW": "巨光譜"},
        })
        self.assertEqual(report["rejections"]["zh_CN"]["missing_page"], ["Unknown Ring"])
        self.assertEqual(report["unmappedEnglishNames"]["zh_TW"], ["Unknown Ring"])

    def test_localizes_a_unique_with_an_empty_card_base_using_the_verified_trade_base(self) -> None:
        records = [
            {"name": name, "type": base, "text": f"{name} {base}", "flags": {"unique": True}}
            for name, base in (("Bonemeld", "Gold Amulet"), ("Bonemeld", "Other Amulet"), ("Unknown", "Gold Amulet"))
        ]
        pages = {
            "Bonemeld": {
                "us": {"name": "Bonemeld", "type": ""},
                "cn": {"name": "Bonemeld", "type": ""},
                "tw": {"name": "骨融", "type": ""},
            },
            "Unknown": {"us": {"name": "Wrong item"}, "tw": {"name": "同頁物品"}},
        }
        bases = {"Gold Amulet": {"en": "Gold Amulet", "zh_CN": "帝金项链", "zh_TW": "帝金護身符"}}

        items, names, report = build_verified_unique_trade_item_localizations({"result": [{"entries": records}]}, pages, bases)

        self.assertEqual(items, {"Bonemeld Gold Amulet": {"zh_TW": "骨融 帝金護身符"}})
        self.assertEqual(names, {"Bonemeld": {"zh_TW": "骨融"}})
        self.assertEqual(report["rejections"]["zh_CN"]["missing_name_localization"], [
            "Bonemeld Gold Amulet", "Bonemeld Other Amulet",
        ])
        self.assertEqual(report["rejections"]["zh_TW"], {
            "missing_type_localization": ["Bonemeld Other Amulet"], "name_conflict": ["Unknown Gold Amulet"],
        })

    def test_adds_verified_localized_unique_aliases_to_selection_and_type_lookups(self) -> None:
        item_name_to_selection = {
            "from nothing diamond": {"kind": "page", "id": "Diamond"},
        }
        unique_item_type_by_name = {"from nothing diamond": "diamond"}

        add_verified_unique_item_localized_selection_aliases(
            item_name_to_selection,
            unique_item_type_by_name,
            {
                "From Nothing Diamond": {
                    "zh_CN": "无根之源 宝钻",
                    "zh_TW": "從無到有 鑽石",
                }
            },
        )

        for localized_name in ("无根之源 宝钻", "從無到有 鑽石"):
            self.assertEqual(item_name_to_selection[localized_name], {"kind": "page", "id": "Diamond"})
            self.assertEqual(unique_item_type_by_name[localized_name], "diamond")

    def test_prefers_client_traditional_unique_names_and_fills_missing_site_names(self) -> None:
        entries = [
            {"name": name, "type": base, "text": f"{name} {base}", "flags": {"unique": True}}
            for name, base in (
                ("Vow of Naoma", "Wayfarer Jacket"),
                ("Vow of Naoma", "Runemastered Wayfarer Jacket"),
                ("Stalwart Ode", "Laminate Buckler"),
                ("Caged Mammoth", "Titan Mitts"),
            )
        ]
        payload = {"result": [{"entries": entries}]}
        pages = {"Vow_of_Naoma": {
            "us": {"name": "Vow of Naoma", "type": "Wayfarer Jacket"},
            "cn": {"name": "娜欧玛之誓", "type": "旅人外套"},
            "tw": {"name": "娜歐瑪之誓", "type": "旅人外套"},
        }}
        client = ClientItemNames(
            names={"Vow of Naoma": "納歐瑪之誓", "Stalwart Ode": "堅毅頌歌"},
            bases={"Wayfarer Jacket": "旅人外衣", "Laminate Buckler": "層壓輕盾", "Titan Mitts": "泰坦長手套"},
        )

        items, names, report = build_verified_unique_trade_item_localizations(payload, pages, client_names=client)

        self.assertEqual(items, {
            "Vow of Naoma Wayfarer Jacket": {"zh_CN": "娜欧玛之誓 旅人外套", "zh_TW": "納歐瑪之誓 旅人外衣"},
            "Stalwart Ode Laminate Buckler": {"zh_TW": "堅毅頌歌 層壓輕盾"},
        })
        self.assertEqual(names, {
            "Stalwart Ode": {"zh_TW": "堅毅頌歌"},
            "Vow of Naoma": {"zh_CN": "娜欧玛之誓", "zh_TW": "納歐瑪之誓"},
        })
        self.assertEqual(report["clientTraditional"], 2)
        self.assertEqual(report["coverage"]["zh_CN"], {"mapped": 1, "total": 4, "ratio": 0.25})
        self.assertEqual(report["coverage"]["zh_TW"], {"mapped": 2, "total": 4, "ratio": 0.5})
        self.assertEqual(report["rejections"]["zh_TW"]["missing_page"], ["Caged Mammoth Titan Mitts"])
        self.assertEqual(report["unmappedEnglishNames"]["zh_TW"], [
            "Caged Mammoth Titan Mitts", "Vow of Naoma Runemastered Wayfarer Jacket",
        ])

    def test_parses_unique_item_name_and_base_type_from_poe2db_page(self) -> None:
        self.assertEqual(
            parse_poe2db_unique_item_fields(
                '<span class="lc">From Nothing</span><span class="lc">Diamond</span>'
            ),
            {"name": "From Nothing", "type": "Diamond"},
        )
        self.assertEqual(
            parse_poe2db_unique_item_fields(
                '<span class="lc">骨融</span><span class="lc"></span><span class="lc">其它物品</span>'
            ),
            {"name": "骨融", "type": ""},
        )

    def test_parses_passive_skill_name_effects_and_stable_hash(self) -> None:
        page = """
          <a data-hover="?s=Data%5CPassiveSkills%2F99999">Unrelated tree node</a>
          <div class="itemName typeLine"><span class="lc">Cremating Cries</span></div>
          <div class="implicitMod">Empowered Attacks Gain 15% of Physical Damage as Extra Fire Damage</div>
          <div class="implicitMod">10% increased Fire Damage</div>
          <tr><td>PassiveSkillsHash</td><td>20511</td></tr>
        """
        self.assertEqual(
            parse_poe2db_passive_skill_page(page),
            {
                "hash": "20511",
                "name": "Cremating Cries",
                "effects": [
                    "Empowered Attacks Gain 15% of Physical Damage as Extra Fire Damage",
                    "10% increased Fire Damage",
                ],
            },
        )

    def test_selects_the_passive_card_matching_the_requested_hash_on_a_name_collision_page(self) -> None:
        page = """
          <div id="skill" class="tab-pane"><div class="itemName typeLine"><span class="lc">Apocalypse</span></div>
          <div class="implicitMod">Wrong skill effect</div></div>
          <div data-tabid="skill"><tr><td>PassiveSkillsHash</td><td>111</td></tr></div>
          <div id="passive" class="tab-pane"><div class="itemName typeLine"><span class="lc">Apocalypse</span></div>
          <div class="implicitMod">30% reduced Damage</div></div>
          <div data-tabid="passive"><tr><td>PassiveSkillsHash</td><td>38398</td></tr></div>
        """
        self.assertEqual(
            parse_poe2db_passive_skill_page(page, "38398"),
            {"hash": "38398", "name": "Apocalypse", "effects": ["30% reduced Damage"]},
        )

    def test_reads_passive_hashes_from_the_current_poe2db_card_layout(self) -> None:
        page = """
          <div class="newItemPopup notablePopup">
            <div class="itemName typeLine">精准打击</div>
            <div class="implicitMod">Wrong effect</div>
          </div>
          <div class="name">PassiveSkillsHash</div><div class="value">19183</div>
          <div class="newItemPopup notablePopup">
            <div class="itemName typeLine">精准打击</div>
            <div class="implicitMod">命中值提高 20%</div>
          </div>
          <div class="name">PassiveSkillsHash</div><div class="value">45177</div>
          <div class="implicitMod">Effect repeated by a related recipe</div>
        """
        self.assertEqual(parse_poe2db_passive_skill_page(page, "45177"), {
            "hash": "45177", "name": "精准打击", "effects": ["命中值提高 20%"],
        })
        self.assertEqual(parse_poe2db_passive_skill_page(page, "50000"), {})

    def test_accepts_passive_localizations_only_when_official_hash_and_name_match(self) -> None:
        pages = {
            "us": {
                "20511": {
                    "hash": "20511",
                    "name": "Cremating Cries",
                    "effects": ["Empowered Attacks Gain 15% of Physical Damage as Extra Fire Damage"],
                }
            },
            "cn": {
                "20511": {
                    "hash": "20511",
                    "name": "焚化战吼",
                    "effects": ["被强化攻击获得额外火焰伤害，其数值等同于物理伤害的 15%"],
                }
            },
            "tw": {
                "20511": {
                    "hash": "20511",
                    "name": "火化嚎叫",
                    "effects": ["強化攻擊獲得等同於物理傷害 15% 的額外火焰傷害"],
                }
            },
        }
        self.assertEqual(
            build_verified_poe2db_passive_skill_localizations(
                {"explicit.stat_2954116742|20511": "Allocates Cremating Cries"},
                pages,
            ),
            {
                "20511": {
                    "en": {"name": "Cremating Cries", "effects": ["Empowered Attacks Gain 15% of Physical Damage as Extra Fire Damage"]},
                    "zh_CN": {"name": "焚化战吼", "effects": ["被强化攻击获得额外火焰伤害，其数值等同于物理伤害的 15%"]},
                    "zh_TW": {"name": "火化嚎叫", "effects": ["強化攻擊獲得等同於物理傷害 15% 的額外火焰傷害"]},
                }
            },
        )

    def test_ignores_fixed_numbers_when_extracting_rollable_minimums(self) -> None:
        self.assertEqual(
            extract_rollable_minimums(
                "Adds <span class='mod-value'>(16-20)</span> to "
                "<span class='mod-value'>(25-31)</span> Cold Damage per 25 Strength"
            ),
            [16.0, 25.0],
        )

    def test_extracts_complete_ranges_when_the_dash_is_in_a_nested_span(self) -> None:
        self.assertEqual(
            extract_rollable_ranges(
                "Adds <span class='mod-value'>(12<span class=\"ndash\">—</span>19)</span> to "
                "<span class='mod-value'>(22<span class=\"ndash\">—</span>32)</span> Physical Damage"
            ),
            [(12.0, 19.0), (22.0, 32.0)],
        )

    def test_skips_ambiguous_tier_sequences_for_one_trade_stat(self) -> None:
        def affix(code: str, value: int) -> dict[str, object]:
            return {
                "affix_group": "normal",
                "code": code,
                "families": ["Strength"],
                "text_html": f"<span class='mod-value'>+({value}-{value + 2})</span> to Strength",
            }

        self.assertEqual(
            build_tier_mappings(
                {"Rings": [affix("Strength1", 5), affix("Strength2", 9), affix("AltStrength1", 12), affix("AltStrength2", 16)]},
                {"# to strength": {"explicit.stat_strength"}},
            ),
            {},
        )

    def test_ignores_essence_sequences_when_building_normal_affix_tiers(self) -> None:
        def affix(group: str, code: str, values: tuple[int, int]) -> dict[str, object]:
            return {
                "affix_group": group,
                "code": code,
                "families": ["LightningDamage"],
                "text_html": (
                    "Adds "
                    f"<span class='mod-value'>({values[0]}-{values[0] + 1})</span> to "
                    f"<span class='mod-value'>({values[1]}-{values[1] + 1})</span> Lightning Damage"
                ),
            }

        self.assertEqual(
            build_tier_mappings(
                {
                    "Bows": [
                        affix("normal", "LocalAddedLightningDamage1", (1, 3)),
                        affix("normal", "LocalAddedLightningDamage2", (3, 7)),
                        affix("essence", "LocalAddedLightningDamage1", (10, 20)),
                        affix("essence", "LocalAddedLightningDamage2", (20, 40)),
                    ]
                },
                {"adds # to # lightning damage": {"explicit.stat_lightning_damage"}},
            ),
            {
                "Bows": {
                    "explicit.stat_lightning_damage": [
                        {"tier": 1, "exactMin": 5, "exactMax": 6, "min": 3.1},
                        {"tier": 2, "exactMin": 2, "exactMax": 3},
                    ]
                }
            },
        )

    def test_builds_localized_affix_effect_index_with_conservative_stat_matches(self) -> None:
        affixes = {
            "Rings": [
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "text_html": "+(10-19) to maximum Life",
                },
                {
                    "affix_group": "essence",
                    "generation_type": "suffix",
                    "text_html": "(12-18)% increased Fire Damage",
                },
                {
                    "affix_group": "socketable",
                    "generation_type": "misc",
                    "text_html": "+10% to Fire Resistance",
                },
                {
                    "affix_group": "corrupted",
                    "generation_type": "misc",
                    "text_html": "+1% to Maximum Chaos Resistance",
                },
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "text_html": "+(5-8) to Strength",
                },
            ]
        }
        trade_stat_index = {
            "# to maximum life": {"explicit.stat_life"},
            "#% increased fire damage": {"explicit.stat_fire_damage"},
            "#% to fire resistance": {"rune.stat_fire_resistance", "explicit.stat_fire_resistance"},
            "#% to maximum chaos resistance": {"implicit.stat_max_chaos_resistance"},
            "# to strength": {"explicit.stat_strength", "explicit.stat_strength_alt"},
        }

        self.assertEqual(
            build_affix_effects(affixes, trade_stat_index),
            {
                "Rings": {
                    "prefix": ["explicit.stat_life"],
                    "suffix": ["explicit.stat_fire_damage"],
                    "other": ["implicit.stat_max_chaos_resistance", "rune.stat_fire_resistance"],
                }
            },
        )

    def test_uses_local_trade_stats_for_local_affixes(self) -> None:
        affixes = {
            "Boots_dex": [
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "hover": "?s=Data%5CMods%5CLocalIncreasedEvasionRating1",
                    "text_html": "+(11-18) to Evasion Rating",
                },
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "hover": "?s=Data%5CMods%5CLocalIncreasedEvasionRatingPercent1",
                    "text_html": "(15-26)% increased Evasion Rating",
                },
            ]
        }
        trade_stat_index = {
            "# to evasion rating": {"explicit.stat_global_evasion"},
            "# to evasion rating (local)": {"explicit.stat_local_evasion"},
            "#% increased evasion rating": {"explicit.stat_global_evasion_percent"},
            "#% increased evasion rating (local)": {"explicit.stat_local_evasion_percent"},
        }

        self.assertEqual(
            build_affix_effects(affixes, trade_stat_index),
            {
                "Boots_dex": {
                    "prefix": ["explicit.stat_local_evasion", "explicit.stat_local_evasion_percent"],
                    "suffix": [],
                    "other": [],
                }
            },
        )

    def test_falls_back_when_local_affixes_have_no_local_trade_stat(self) -> None:
        affixes = {
            "Boots_dex": [
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "hover": "?s=Data%5CMods%5CLocalIncreasedEvasionRating1",
                    "text_html": "+(11-18) to Evasion Rating",
                }
            ]
        }

        self.assertEqual(
            build_affix_effects(affixes, {"# to evasion rating": {"explicit.stat_global_evasion"}}),
            {
                "Boots_dex": {
                    "prefix": ["explicit.stat_global_evasion"],
                    "suffix": [],
                    "other": [],
                }
            },
        )

    def test_rejects_ambiguous_fallback_for_local_affixes(self) -> None:
        affixes = {
            "Boots_dex": [
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "hover": "?s=Data%5CMods%5CLocalIncreasedEvasionRating1",
                    "text_html": "+(11-18) to Evasion Rating",
                }
            ]
        }

        self.assertEqual(
            build_affix_effects(
                affixes,
                {"# to evasion rating": {"explicit.stat_global_evasion", "explicit.stat_other_evasion"}},
            ),
            {},
        )

    def test_builds_local_tiers_for_local_affixes(self) -> None:
        def affix(rank: int, values: tuple[int, int]) -> dict[str, object]:
            return {
                "affix_group": "normal",
                "hover": f"?s=Data%5CMods%5CLocalIncreasedEvasionRating{rank}",
                "text_html": f"<span class='mod-value'>+({values[0]}-{values[1]})</span> to Evasion Rating",
            }

        self.assertEqual(
            build_tier_mappings(
                {"Boots_dex": [affix(1, (11, 18)), affix(2, (19, 46))]},
                {
                    "# to evasion rating": {"explicit.stat_global_evasion"},
                    "# to evasion rating (local)": {"explicit.stat_local_evasion"},
                },
            ),
            {
                "Boots_dex": {
                    "explicit.stat_local_evasion": [
                        {"tier": 1, "exactMin": 19, "exactMax": 46, "min": 18.1},
                        {"tier": 2, "exactMin": 11, "exactMax": 18},
                    ]
                }
            },
        )

    def test_ranks_tiers_by_required_level_when_poe2db_omits_mod_codes(self) -> None:
        def affix(level: int, values: tuple[int, int]) -> dict[str, object]:
            return {
                "affix_group": "normal",
                "families": ["Strength"],
                "hover": "https://cdn.poe2db.tw/cache2/us/Poe_Data_Mods_hover/abc123",
                "required_level": level,
                "text_html": f"<span class='mod-value'>+({values[0]}-{values[1]})</span> to Strength",
            }

        self.assertEqual(
            build_tier_mappings(
                {"Amulets": [affix(1, (5, 8)), affix(33, (17, 20)), affix(74, (31, 33))]},
                {"# to strength": {"explicit.stat_strength"}},
            ),
            {
                "Amulets": {
                    "explicit.stat_strength": [
                        {"tier": 1, "exactMin": 31, "exactMax": 33, "min": 20.1},
                        {"tier": 2, "exactMin": 17, "exactMax": 20, "min": 8.1},
                        {"tier": 3, "exactMin": 5, "exactMax": 8},
                    ]
                }
            },
        )

    def test_treats_weapon_spawn_pool_as_local_when_poe2db_omits_mod_codes(self) -> None:
        affixes = {
            "One_Hand_Maces": [
                {
                    "affix_group": "normal",
                    "generation_type": "suffix",
                    "families": ["IncreasedAttackSpeed"],
                    "spawn_on": ["weapon", "default"],
                    "text_html": "(5-7)% increased Attack Speed",
                }
            ]
        }
        trade_stat_index = {
            "#% increased attack speed": {"explicit.stat_global_attack_speed"},
            "#% increased attack speed (local)": {"explicit.stat_local_attack_speed"},
        }

        self.assertEqual(
            build_affix_effects(affixes, trade_stat_index),
            {
                "One_Hand_Maces": {
                    "prefix": [],
                    "suffix": ["explicit.stat_local_attack_speed"],
                    "other": [],
                }
            },
        )

    def test_uses_local_family_names_when_poe2db_omits_mod_codes(self) -> None:
        affixes = {
            "Body_Armours_str": [
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "families": ["BaseLocalDefences"],
                    "hover": "https://cdn.poe2db.tw/cache2/us/Poe_Data_Mods_hover/abc123",
                    "text_html": "+(16-27) to Armour",
                },
                {
                    "affix_group": "normal",
                    "generation_type": "prefix",
                    "families": ["DefencesPercent"],
                    "hover": "https://cdn.poe2db.tw/cache2/us/Poe_Data_Mods_hover/def456",
                    "text_html": "(15-26)% increased Armour",
                },
            ]
        }
        trade_stat_index = {
            "# to armour": {"explicit.stat_global_armour"},
            "# to armour (local)": {"explicit.stat_local_armour"},
            "#% increased armour": {"explicit.stat_global_armour_percent"},
            "#% increased armour (local)": {"explicit.stat_local_armour_percent"},
        }

        self.assertEqual(
            build_affix_effects(affixes, trade_stat_index),
            {
                "Body_Armours_str": {
                    "prefix": ["explicit.stat_local_armour", "explicit.stat_local_armour_percent"],
                    "suffix": [],
                    "other": [],
                }
            },
        )

    def test_requires_an_exact_trade_stat_for_semantic_suffixes(self) -> None:
        def affix(code: str, values: tuple[int, int]) -> dict[str, object]:
            return {
                "affix_group": "normal",
                "code": code,
                "families": ["PhysicalDamage"],
                "text_html": (
                    "Adds "
                    f"<span class='mod-value'>({values[0]}-{values[0] + 2})</span> to "
                    f"<span class='mod-value'>({values[1]}-{values[1] + 2})</span> Physical Damage to Attacks"
                ),
            }

        self.assertEqual(
            build_tier_mappings(
                {"Rings": [affix("AddedPhysicalDamage1", (1, 3)), affix("AddedPhysicalDamage2", (4, 8))]},
                {
                    "adds # to # physical damage": {"explicit.stat_generic_damage"},
                },
            ),
            {},
        )

    def test_builds_page_scoped_tier_mappings_from_verified_affix_families(self) -> None:
        trade_stat_index = {
            "# to strength": {
                "crafted.stat_strength",
                "explicit.stat_strength",
            },
            "#% reduced curse effect": {"explicit.stat_curse_effect"},
            "adds # to # cold damage to attacks": {"explicit.stat_cold_damage"},
        }
        affixes = {
            "Rings": [
                {
                    "affix_group": "normal",
                    "code": "Strength1",
                    "hover": "?s=Data%5CMods%2FStrength1",
                    "required_level": 1,
                    "families": ["Strength"],
                    "text_html": "<span class='mod-value'>+(5-8)</span> to Strength",
                },
                {
                    "affix_group": "normal",
                    "code": "Strength2",
                    "hover": "?s=Data%5CMods%2FStrength2",
                    "required_level": 11,
                    "families": ["Strength"],
                    "text_html": "<span class='mod-value'>+(9-12)</span> to Strength",
                },
                {
                    "affix_group": "normal",
                    "code": "Strength3",
                    "hover": "?s=Data%5CMods%2FStrength3",
                    "required_level": 22,
                    "families": ["Strength"],
                    "text_html": "<span class='mod-value'>+(13-16)</span> to Strength",
                },
                {
                    "affix_group": "normal",
                    "code": "CurseEffect1",
                    "hover": "?s=Data%5CMods%2FCurseEffect1",
                    "required_level": 1,
                    "families": ["CurseEffect"],
                    "text_html": "<span class='mod-value'>-(5-8)%</span> reduced Curse Effect",
                },
                {
                    "affix_group": "normal",
                    "code": "CurseEffect2",
                    "hover": "?s=Data%5CMods%2FCurseEffect2",
                    "required_level": 20,
                    "families": ["CurseEffect"],
                    "text_html": "<span class='mod-value'>-(10-12)%</span> reduced Curse Effect",
                },
                {
                    "affix_group": "normal",
                    "code": "ColdDamage1",
                    "hover": "?s=Data%5CMods%2FColdDamage1",
                    "required_level": 1,
                    "families": ["ColdDamage"],
                    "text_html": "Adds <span class='mod-value'>(4-6)</span> to <span class='mod-value'>(8-10)</span> Cold Damage to Attacks",
                },
                {
                    "affix_group": "normal",
                    "code": "ColdDamage2",
                    "hover": "?s=Data%5CMods%2FColdDamage2",
                    "required_level": 20,
                    "families": ["ColdDamage"],
                    "text_html": "Adds <span class='mod-value'>(16-20)</span> to <span class='mod-value'>(25-31)</span> Cold Damage to Attacks",
                },
                {
                    "affix_group": "normal",
                    "code": "Unmapped1",
                    "hover": "?s=Data%5CMods%2FUnmapped1",
                    "required_level": 1,
                    "families": ["Unmapped"],
                    "text_html": "<span class='mod-value'>(1-2)</span> to Unmapped Stat",
                },
                {
                    "affix_group": "normal",
                    "code": "Unmapped2",
                    "hover": "?s=Data%5CMods%2FUnmapped2",
                    "required_level": 20,
                    "families": ["Unmapped"],
                    "text_html": "<span class='mod-value'>(3-4)</span> to Unmapped Stat",
                },
            ],
            "Belts": [
                {
                    "affix_group": "normal",
                    "code": "Strength1",
                    "hover": "?s=Data%5CMods%2FStrength1",
                    "required_level": 1,
                    "families": ["Strength"],
                    "text_html": "<span class='mod-value'>+(5-8)</span> to Strength",
                },
                {
                    "affix_group": "normal",
                    "code": "Strength2",
                    "hover": "?s=Data%5CMods%2FStrength2",
                    "required_level": 11,
                    "families": ["Strength"],
                    "text_html": "<span class='mod-value'>+(34-36)</span> to Strength",
                },
            ],
        }

        self.assertEqual(
            build_tier_mappings(affixes, trade_stat_index),
            {
                "Belts": {
                    "explicit.stat_strength": [
                        {"tier": 1, "exactMin": 34, "exactMax": 36, "min": 8.1},
                        {"tier": 2, "exactMin": 5, "exactMax": 8},
                    ]
                },
                "Rings": {
                    "explicit.stat_cold_damage": [
                        {"tier": 1, "exactMin": 20.5, "exactMax": 25.5, "min": 8.1},
                        {"tier": 2, "exactMin": 6, "exactMax": 8},
                    ],
                    "explicit.stat_strength": [
                        {"tier": 1, "exactMin": 13, "exactMax": 16, "min": 12.1},
                        {"tier": 2, "exactMin": 9, "exactMax": 12, "min": 8.1},
                        {"tier": 3, "exactMin": 5, "exactMax": 8},
                    ],
                },
            },
        )

    def test_uses_the_next_tier_roll_ceiling_for_the_minimum(self) -> None:
        affixes = {
            "Rings": [
                {
                    "affix_group": "normal",
                    "code": "AddedPhysicalDamage1",
                    "families": ["PhysicalDamage"],
                    "text_html": (
                        "Adds <span class='mod-value'>(10-15)</span> to "
                        "<span class='mod-value'>(18-26)</span> Physical Damage to Attacks"
                    ),
                },
                {
                    "affix_group": "normal",
                    "code": "AddedPhysicalDamage2",
                    "families": ["PhysicalDamage"],
                    "text_html": (
                        "Adds <span class='mod-value'>(12-19)</span> to "
                        "<span class='mod-value'>(22-32)</span> Physical Damage to Attacks"
                    ),
                },
            ]
        }

        self.assertEqual(
            build_tier_mappings(
                affixes,
                {"adds # to # physical damage to attacks": {"explicit.stat_physical_damage"}},
            ),
            {
                "Rings": {
                    "explicit.stat_physical_damage": [
                        {"tier": 1, "exactMin": 17, "exactMax": 25.5, "min": 20.6},
                        {"tier": 2, "exactMin": 14, "exactMax": 20.5},
                    ]
                }
            },
        )

    def test_preserves_localized_numeric_ranges_in_stat_templates(self) -> None:
        self.assertEqual(
            normalize_poe2db_localized_stat_template("羁绊：附加 14 - 20 基础物理伤害"),
            "羁绊：附加 # - # 基础物理伤害",
        )
        self.assertEqual(
            normalize_poe2db_localized_stat_template("命定:附加14至20物理傷害"),
            "命定:附加#至#物理傷害",
        )

    def test_builds_verified_modifier_localizations_from_stable_page_records(self) -> None:
        english_html = (
            '<a class="whiteitem SoulCore" data-hover="?s=Data%5CRune%5CTalisman" href="Legacy">Legacy</a>'
            '<div class="bondedMod"><span class="KeywordPopups">Bonded</span>:</div>'
            '<div class="bondedMod"><a class="ItemClasses " href="Talismans">Talismans</a>: '
            'Enemies in your <span class="KeywordPopups">Presence</span> are '
            '<span class="KeywordPopups">Hindered</span></div>'
            '<div class="implicitMod">Unblockable</div>'
        )
        simplified_html = (
            '<a class="whiteitem SoulCore" data-hover="?s=Data%5CRune%5CTalisman" href="Legacy">遗产</a>'
            '<div class="bondedMod"><span class="KeywordPopups">羁绊</span>：</div>'
            '<div class="bondedMod"><a class="ItemClasses " href="Talismans">魔符</a>：'
            '当你在场时，敌人受到<span class="KeywordPopups">阻滞</span>效果</div>'
            '<div class="implicitMod">无法格挡</div>'
        )
        traditional_html = (
            '<a class="whiteitem SoulCore" data-hover="?s=Data%5CRune%5CTalisman" href="Legacy">遺產</a>'
            '<div class="bondedMod"><span class="KeywordPopups">命定</span>:</div>'
            '<div class="bondedMod"><a class="ItemClasses " href="Talismans">魔符</a>：'
            '你存在中的敵人被<span class="KeywordPopups">阻礙</span></div>'
            '<div class="implicitMod">無法格擋</div>'
        )
        stats = {
            "rune.stat_presence": {
                "en": "Bonded: Enemies in your Presence are Hindered",
                "zh_CN": "Bonded: Enemies in your Presence are Hindered",
                "zh_TW": "Bonded: Enemies in your Presence are Hindered",
            },
            "implicit.stat_block": {
                "en": "Unblockable",
                "zh_CN": "Unblockable",
                "zh_TW": "Unblockable",
            },
        }

        localizations = build_verified_poe2db_stat_mod_localizations(
            stats,
            {
                "us": parse_poe2db_stat_source_records(english_html, "Runes"),
                "cn": parse_poe2db_stat_source_records(simplified_html, "Runes"),
                "tw": parse_poe2db_stat_source_records(traditional_html, "Runes"),
            },
        )

        self.assertEqual(
            localizations,
            {
                "Bonded: Enemies in your Presence are Hindered": {
                    "zh_CN": "羁绊：当你在场时，敌人受到阻滞效果",
                    "zh_TW": "命定:你存在中的敵人被阻礙",
                },
                "Unblockable": {"zh_CN": "无法格挡", "zh_TW": "無法格擋"},
            },
        )

    def test_builds_stat_group_labels_from_official_group_ids(self) -> None:
        groups = build_trade_stat_group_records(
            {"result": [{"id": "pseudo", "label": "Pseudo"}]},
            {"result": [{"id": "pseudo", "label": "综合"}]},
            {"result": [{"id": "pseudo", "label": "偽屬性"}]},
        )

        self.assertEqual(
            groups,
            {
                "pseudo": {
                    "en": "Pseudo",
                    "zh_CN": "综合",
                    "zh_TW": "偽屬性",
                }
            },
        )

    def test_parses_currency_item_links_from_official_base_item_types(self) -> None:
        html = (
            '<a class="item_currency StackableCurrency" '
            'data-hover="?s=Data%5CBaseItemTypes%2FMetadata%2FItems%2FCurrency%2FRune" '
            'href="Iron_Rune">Iron Rune</a>'
        )

        self.assertEqual(
            parse_poe2db_item_name_slugs(html),
            {"iron rune": ("Iron Rune", "Iron_Rune")},
        )

    def test_parses_keystone_links_only_when_requested(self) -> None:
        html = '<a class="PassiveSkills" href="Dance_with_Death">Dance with Death</a>'

        self.assertEqual(parse_poe2db_item_name_slugs(html), {})
        self.assertEqual(
            parse_poe2db_item_name_slugs(html, include_passive_skills=True),
            {"dance with death": ("Dance with Death", "Dance_with_Death")},
        )

    def test_applies_verified_poe2db_stat_titles_only_to_dual_locale_gaps(self) -> None:
        stats = {
            "explicit.keystone": {
                "en": "Ancestral Bond",
                "zh_CN": "Ancestral Bond",
                "zh_TW": "Ancestral Bond",
            },
            "explicit.official": {
                "en": "Existing Translation",
                "zh_CN": "已有翻译",
                "zh_TW": "Existing Translation",
            },
            "explicit.unverified": {
                "en": "Unknown Keystone",
                "zh_CN": "Unknown Keystone",
                "zh_TW": "Unknown Keystone",
            },
            "explicit.dance": {
                "en": "Dance With Death",
                "zh_CN": "Dance With Death",
                "zh_TW": "Dance With Death",
            },
        }

        applied = apply_verified_poe2db_stat_localizations(
            stats,
            {"Ancestral Bond": "Ancestral Bond", "Dance With Death": "Dance With Death"},
            {"Ancestral Bond": "先祖魂约", "Dance With Death": "与亡共舞"},
            {"Ancestral Bond": "先祖魂約", "Dance With Death": "與死共舞"},
        )

        self.assertEqual(applied, 2)
        self.assertEqual(stats["explicit.keystone"], {
            "en": "Ancestral Bond",
            "zh_CN": "先祖魂约",
            "zh_TW": "先祖魂約",
        })
        self.assertEqual(stats["explicit.official"]["zh_CN"], "已有翻译")
        self.assertEqual(stats["explicit.unverified"]["zh_CN"], "Unknown Keystone")
        self.assertEqual(stats["explicit.dance"], {
            "en": "Dance With Death",
            "zh_CN": "与亡共舞",
            "zh_TW": "與死共舞",
        })

    def test_composes_verified_runeforged_item_names_without_overwriting_official_names(self) -> None:
        items = {
            "Warden Bow": {"en": "Warden Bow", "zh_CN": "监守弓", "zh_TW": "守護者之弓"},
            "Runeforged Warden Bow": {
                "en": "Runeforged Warden Bow",
                "zh_CN": "Runeforged Warden Bow",
                "zh_TW": "Runeforged Warden Bow",
            },
            "Runeforged Official Bow": {
                "en": "Runeforged Official Bow",
                "zh_CN": "官方译名",
                "zh_TW": "官方譯名",
            },
            "Runeforged Unknown Bow": {
                "en": "Runeforged Unknown Bow",
                "zh_CN": "Runeforged Unknown Bow",
                "zh_TW": "Runeforged Unknown Bow",
            },
        }

        applied = apply_verified_item_prefix_localizations(items, TRADE_ITEM_PREFIX_LOCALIZATIONS)

        self.assertEqual(applied, 1)
        self.assertEqual(items["Runeforged Warden Bow"], {
            "en": "Runeforged Warden Bow",
            "zh_CN": "符文监守弓",
            "zh_TW": "符鍛守護者之弓",
        })
        self.assertEqual(items["Runeforged Official Bow"]["zh_CN"], "官方译名")
        self.assertEqual(items["Runeforged Unknown Bow"]["zh_CN"], "Runeforged Unknown Bow")

    def test_builds_trade_localization_from_stable_api_identifiers(self) -> None:
        display_metadata = {
            "stats": {
                "explicit.stat_life": {
                    "en": "+# to maximum Life",
                    "zh_CN": "+# 生命上限",
                    "zh_TW": "+# 最大生命",
                }
            },
            "items": {
                "Rider Bow": {
                    "en": "Rider Bow",
                    "zh_CN": "骑射之弓",
                    "zh_TW": "騎士之弓",
                }
            },
        }
        english_static = {
            "result": [
                {
                    "id": "Currency",
                    "label": "Currency",
                    "entries": [
                        {"id": "chaos", "text": "Chaos Orb"},
                        {"id": "exalted", "text": "Exalted Orb"},
                        {"id": "rider", "text": "Rider Bow"},
                    ],
                }
            ]
        }
        simplified_static = {
            "result": [
                {
                    "id": "Currency",
                    "label": "通货",
                    "entries": [
                        {"id": "chaos", "text": "混沌石"},
                        {"id": "exalted", "text": "崇高石"},
                        {"id": "rider", "text": "Rider Bow"},
                    ],
                }
            ]
        }
        traditional_static = {
            "result": [
                {
                    "id": "Currency",
                    "label": "通貨",
                    "entries": [
                        {"id": "chaos", "text": "混沌石"},
                        {"id": "exalted", "text": "崇高石"},
                        {"id": "rider", "text": "Rider Bow"},
                    ],
                }
            ]
        }
        english_filters = {
            "result": [
                {
                    "id": "type_filters",
                    "title": "Type Filters",
                    "filters": [
                        {
                            "id": "category",
                            "text": "Item Category",
                            "option": {"options": [{"id": "weapon.bow", "text": "Bow"}]},
                        }
                    ],
                }
            ]
        }
        simplified_filters = {
            "result": [
                {
                    "id": "type_filters",
                    "title": "类型过滤器",
                    "filters": [
                        {
                            "id": "category",
                            "text": "物品类型",
                            "option": {"options": [{"id": "weapon.bow", "text": "弓"}]},
                        }
                    ],
                }
            ]
        }
        traditional_filters = {
            "result": [
                {
                    "id": "type_filters",
                    "title": "類型過濾器",
                    "filters": [
                        {
                            "id": "category",
                            "text": "物品類型",
                            "option": {"options": [{"id": "weapon.bow", "text": "弓"}]},
                        }
                    ],
                }
            ]
        }

        metadata = build_trade_localization_metadata(
            display_metadata,
            english_static,
            simplified_static,
            traditional_static,
            english_filters,
            simplified_filters,
            traditional_filters,
        )

        self.assertEqual(
            metadata["strings"]["Item Category"],
            {"en": "Item Category", "zh_CN": "物品类型", "zh_TW": "物品類型"},
        )
        self.assertEqual(
            metadata["strings"]["Chaos Orb"],
            {"en": "Chaos Orb", "zh_CN": "混沌石", "zh_TW": "混沌石"},
        )
        self.assertEqual(
            metadata["strings"]["Rider Bow"],
            {"en": "Rider Bow", "zh_CN": "骑射之弓", "zh_TW": "騎士之弓"},
        )
        self.assertEqual(metadata["strings"]["+# to maximum Life"]["zh_CN"], "+# 生命上限")
        self.assertEqual(
            metadata["search"]["categories"],
            [{"id": "weapon.bow", "en": "Bow", "zh_CN": "弓", "zh_TW": "弓"}],
        )
        self.assertEqual(
            metadata["staticEntryTexts"]["exalted"],
            {"en": "Exalted Orb", "zh_CN": "崇高石", "zh_TW": "崇高石"},
        )
        self.assertNotIn("clientStrings", metadata)

    def test_removes_field_label_punctuation_from_the_sale_type_option(self) -> None:
        english_filters = {
            "result": [
                {
                    "id": "trade_filters",
                    "filters": [
                        {
                            "id": "sale_type",
                            "option": {"options": [{"id": "priced_with_info", "text": "Price with Note"}]},
                        }
                    ],
                }
            ]
        }
        simplified_filters = {
            "result": [
                {
                    "id": "trade_filters",
                    "filters": [
                        {
                            "id": "sale_type",
                            "option": {"options": [{"id": "priced_with_info", "text": "备注标价"}]},
                        }
                    ],
                }
            ]
        }
        traditional_filters = {
            "result": [
                {
                    "id": "trade_filters",
                    "filters": [
                        {
                            "id": "sale_type",
                            "option": {"options": [{"id": "priced_with_info", "text": "標價："}]},
                        }
                    ],
                }
            ]
        }

        metadata = build_trade_localization_metadata(
            {"stats": {}, "items": {}},
            {"result": {}},
            {"result": {}},
            {"result": {}},
            english_filters,
            simplified_filters,
            traditional_filters,
        )

        self.assertEqual(
            metadata["strings"]["Price with Note"],
            {"en": "Price with Note", "zh_CN": "备注标价", "zh_TW": "標價"},
        )

    def test_builds_native_trade_search_localization_bundle(self) -> None:
        bundle = build_trade_item_localization_bundle(
            {
                "search": {
                    "items": [
                        {"en": "Gold Ring", "zh_CN": "金环", "zh_TW": "金環"},
                        {"en": "From Nothing Diamond", "zh_CN": "无根之源 宝钻", "zh_TW": "從無到有 鑽石"},
                        {"en": "English Only", "zh_CN": "English Only", "zh_TW": "English Only"},
                    ],
                    "stats": [
                        {
                            "id": "explicit.stat_life",
                            "en": "+# to maximum Life",
                            "zh_CN": "+# 最大生命",
                            "zh_TW": "+# 最大生命"
                        }
                    ],
                },
                "strings": {
                    "Item Category": {"en": "Item Category", "zh_CN": "物品类型", "zh_TW": "道具分類"},
                    "English Only": {"en": "English Only", "zh_CN": "English Only", "zh_TW": "English Only"},
                },
            }
        )

        self.assertEqual(
            bundle,
            {
                "version": 19,
                "items": {
                    "From Nothing Diamond": {"zh_CN": "无根之源 宝钻", "zh_TW": "從無到有 鑽石"},
                    "Gold Ring": {"zh_CN": "金环", "zh_TW": "金環"},
                },
                "stats": {
                    "explicit.stat_life": {"zh_CN": "+# 最大生命", "zh_TW": "+# 最大生命"},
                },
                "strings": {
                    "Item Category": {"zh_CN": "物品类型", "zh_TW": "道具分類"},
                },
            },
        )

    def test_builds_missing_trade_filter_labels_from_verified_poe2db_pages(self) -> None:
        records = build_trade_filter_page_localizations(
            {
                "result": [
                    {
                        "id": "map_filters",
                        "filters": [
                            {"id": "map_magic_monsters", "text": "Monster Effectiveness"},
                            {"id": "map_rare_monsters", "text": "Monster Rarity"},
                        ],
                    }
                ]
            },
            {
                "map_magic_monsters": {"en": "Monster Effectiveness", "zh_CN": "怪物效能", "zh_TW": "怪物效用"},
                "map_rare_monsters": {"en": "Monster Rarity", "zh_CN": "怪物稀有度", "zh_TW": "怪物稀有度"},
            },
        )

        self.assertEqual(
            records,
            {
                "Monster Effectiveness": {
                    "en": "Monster Effectiveness",
                    "zh_CN": "怪物效能",
                    "zh_TW": "怪物效用",
                },
                "Monster Rarity": {
                    "en": "Monster Rarity",
                    "zh_CN": "怪物稀有度",
                    "zh_TW": "怪物稀有度",
                },
            },
        )

    def test_rejects_filter_page_localization_when_the_english_title_does_not_match(self) -> None:
        records = build_trade_filter_page_localizations(
            {
                "result": [
                    {
                        "id": "map_filters",
                        "filters": [{"id": "map_magic_monsters", "text": "Monster Effectiveness"}],
                    }
                ]
            },
            {
                "map_magic_monsters": {"en": "Unexpected title", "zh_CN": "怪物效能", "zh_TW": "怪物效用"},
            },
        )

        self.assertEqual(records, {})

    def test_builds_charm_category_from_its_stable_trade_id(self) -> None:
        records = build_trade_category_page_localizations(
            {
                "result": [
                    {
                        "id": "type_filters",
                        "filters": [
                            {
                                "id": "category",
                                "option": {"options": [{"id": "flask.charm", "text": "Charm"}]},
                            }
                        ],
                    }
                ]
            },
            {"flask.charm": {"en": "Charms", "zh_CN": "咒符", "zh_TW": "護符"}},
        )

        self.assertEqual(
            records,
            {"flask.charm": {"en": "Charm", "zh_CN": "咒符", "zh_TW": "護符"}},
        )

    def test_category_supplements_only_fill_missing_languages_in_both_catalogues(self) -> None:
        def filters(label):
            return {"result": [{"id": "type_filters", "filters": [{"id": "category", "option": {
                "options": [{"id": "armour.shield", "text": label}],
            }}]}]}

        english = filters("Any Shield")
        pages = build_trade_category_page_localizations(
            english, {"armour.shield": {"en": "Shields", "zh_CN": "盾牌", "zh_TW": "盾牌"}},
        )
        metadata = build_trade_localization_metadata(
            {}, {}, {}, {}, english, filters("盾"), english, supplemental_categories=pages,
        )
        expected = {"zh_CN": "盾", "zh_TW": "盾牌"}
        self.assertEqual(metadata["search"]["categories"], [{"id": "armour.shield", "en": "Any Shield", **expected}])
        self.assertEqual(build_trade_item_localization_bundle(metadata)["strings"]["Any Shield"], expected)

    def test_verified_charm_category_replaces_english_regional_api_fallback(self) -> None:
        filters = {
            "result": [
                {
                    "id": "type_filters",
                    "filters": [
                        {
                            "id": "category",
                            "option": {"options": [{"id": "flask.charm", "text": "Charm"}]},
                        }
                    ],
                }
            ]
        }
        metadata = build_trade_localization_metadata(
            {"stats": {}, "items": {}},
            {"result": {}},
            {"result": {}},
            {"result": {}},
            filters,
            filters,
            filters,
            supplemental_categories={"flask.charm": {"en": "Charm", "zh_CN": "咒符", "zh_TW": "護符"}},
        )

        self.assertEqual(
            metadata["search"]["categories"],
            [{"id": "flask.charm", "en": "Charm", "zh_CN": "咒符", "zh_TW": "護符"}],
        )

    def test_verified_filter_page_translation_replaces_an_english_api_fallback(self) -> None:
        filters = {
            "result": [
                {
                    "id": "map_filters",
                    "filters": [{"id": "map_magic_monsters", "text": "Monster Effectiveness"}],
                }
            ]
        }
        metadata = build_trade_localization_metadata(
            {"stats": {}, "items": {}},
            {"result": {}},
            {"result": {}},
            {"result": {}},
            filters,
            filters,
            filters,
            {
                "Monster Effectiveness": {
                    "en": "Monster Effectiveness",
                    "zh_CN": "怪物效能",
                    "zh_TW": "怪物效用",
                }
            },
        )

        self.assertEqual(
            metadata["strings"]["Monster Effectiveness"],
            {"en": "Monster Effectiveness", "zh_CN": "怪物效能", "zh_TW": "怪物效用"},
        )

    def test_rejects_trade_localization_when_a_region_is_missing_stable_records(self) -> None:
        with self.assertRaises(TradeLocalizationCoverageError):
            build_trade_localization_metadata(
                {"stats": {}, "items": {}},
                {"result": {}},
                {"result": {}},
                {"result": {}},
                {
                    "result": [
                        {
                            "id": "type_filters",
                            "filters": [{"id": "category", "text": "Item Category"}],
                        }
                    ]
                },
                {"result": []},
                {"result": []},
            )

    def test_maps_unique_numeric_trade_item_names_without_relying_on_entry_order(self) -> None:
        english = {
            "result": [
                {
                    "id": "map",
                    "entries": [
                        {"type": "Waystone (Tier 1)"},
                        {"type": "Waystone (Tier 15)"},
                        {"type": "Target 9"},
                        {"type": "Unrequested 9"},
                    ],
                }
            ]
        }
        traditional = {
            "result": [
                {
                    "id": "map",
                    "entries": [
                        {"type": "換界石（階級 15）"},
                        {"type": "目標 9"},
                        {"type": "換界石（階級 1）"},
                    ],
                }
            ]
        }

        result = build_safe_numeric_trade_item_localizations(
            english,
            traditional,
            {"Waystone (Tier 1)", "Waystone (Tier 15)", "Target 9"},
        )

        self.assertEqual(
            result,
            {
                "Waystone (Tier 1)": "換界石（階級 1）",
                "Waystone (Tier 15)": "換界石（階級 15）",
            },
        )

    def test_builds_item_display_metadata_only_for_verified_translations(self) -> None:
        metadata = build_item_display_metadata(
            ["Rider Bow", "Fur Plate"],
            {"Rider Bow": "Rider Bow", "Fur Plate": "Fur Plate"},
            {"Rider Bow": "骑射之弓", "Fur Plate": "毛皮胸甲"},
            {"Rider Bow": "騎士之弓"},
            minimum_coverage=0.5,
        )

        self.assertEqual(
            metadata["items"]["Rider Bow"],
            {"en": "Rider Bow", "zh_CN": "骑射之弓", "zh_TW": "騎士之弓"},
        )
        self.assertEqual(
            metadata["items"]["Fur Plate"],
            {"en": "Fur Plate", "zh_CN": "毛皮胸甲", "zh_TW": "Fur Plate"},
        )
        self.assertEqual(metadata["coverage"]["zh_TW"], {"matched": 1, "total": 2, "ratio": 0.5})

    def test_counts_verified_prefix_names_toward_coverage_in_each_locale(self) -> None:
        names = ["Warden Bow", "Runeforged Warden Bow"]
        metadata = build_item_display_metadata(
            names,
            {name: name for name in names},
            {"Warden Bow": "监守弓"},
            {"Warden Bow": "守護者之弓", "Runeforged Warden Bow": "官方譯名"},
            minimum_coverage=1,
            prefixes=TRADE_ITEM_PREFIX_LOCALIZATIONS,
        )
        self.assertEqual(metadata["coverage"]["zh_CN"], {"matched": 2, "total": 2, "ratio": 1.0})
        self.assertEqual(metadata["items"]["Runeforged Warden Bow"], {
            "en": "Runeforged Warden Bow", "zh_CN": "符文监守弓", "zh_TW": "官方譯名",
        })
        self.assertEqual(metadata["prefixCount"], 1)

    def test_builds_verified_currency_display_metadata(self) -> None:
        metadata = build_item_display_metadata(
            ["Iron Rune"],
            {"Iron Rune": "Iron Rune"},
            {"Iron Rune": "钢铁符文"},
            {"Iron Rune": "鍛鐵符文"},
        )

        self.assertEqual(
            metadata["items"]["Iron Rune"],
            {"en": "Iron Rune", "zh_CN": "钢铁符文", "zh_TW": "鍛鐵符文"},
        )

    def test_extracts_poe2db_item_title(self) -> None:
        self.assertEqual(
            parse_poe2db_item_title("<title>骑射之弓 - 流亡2编年史, Path of Exile Wiki cn</title>"),
            "骑射之弓",
        )

    def test_extracts_locale_independent_item_slugs_from_category_links(self) -> None:
        self.assertEqual(
            parse_poe2db_item_name_slugs(
                '<a class="whiteitem Bow" href="Rider_Bow">Rider Bow</a>'
                '<a class="whiteitem Bow" href="Rider_Bow"><img alt="Rider Bow"></a>'
            ),
            {"rider bow": ("Rider Bow", "Rider_Bow")},
        )

    def test_extracts_gem_item_slugs_from_category_links(self) -> None:
        self.assertEqual(
            parse_poe2db_item_name_slugs(
                '<a class="gemitem" href="/us/Ghost_Dance">Ghost Dance</a>'
                '<a class="gemitem" href="/tw/Ghost_Dance">鬼魂之舞</a>'
            ),
            {
                "ghost dance": ("Ghost Dance", "Ghost_Dance"),
                "鬼魂之舞": ("鬼魂之舞", "Ghost_Dance"),
            },
        )

    def test_collects_trade_item_names_from_one_group(self) -> None:
        self.assertEqual(
            build_trade_item_group_display_names(
                {
                    "result": [
                        {"id": "gem", "entries": [{"type": "Ghost Dance"}, {"text": "Archmage"}]},
                        {"id": "weapon", "entries": [{"type": "Archmage"}, {"type": "Bow"}]},
                    ]
                },
                "gem",
            ),
            ["Archmage", "Ghost Dance"],
        )

    def test_builds_display_metadata_from_exact_and_safe_bare_stat_matches(self) -> None:
        english = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {"id": "explicit.stat_exact", "text": "+# to maximum Life"},
                        {"id": "explicit.stat_shared", "text": "#% increased Attack Speed"},
                        {"id": "crafted.stat_shared", "text": "#% increased Attack Speed"},
                        {"id": "fractured.stat_shared", "text": "#% increased Attack Speed"},
                        {"id": "fractured.stat_ambiguous", "text": "+# to Strength"},
                        {"id": "explicit.stat_ambiguous", "text": "+# to Dexterity"},
                    ],
                }
            ]
        }
        traditional = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {"id": "explicit.stat_exact", "text": "+# 最大生命"},
                        {"id": "fractured.stat_shared", "text": "#% 攻擊速度提高"},
                        {"id": "crafted.stat_ambiguous", "text": "+# 力量"},
                        {"id": "desecrated.stat_ambiguous", "text": "+# 敏捷"},
                    ],
                }
            ]
        }
        simplified = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {"id": "explicit.stat_exact", "text": "+# 生命上限"},
                        {"id": "fractured.stat_shared", "text": "#% 攻击速度提高"},
                    ],
                }
            ]
        }

        metadata = build_display_metadata(
            english,
            simplified,
            traditional,
            {"explicit.stat_exact", "explicit.stat_shared", "crafted.stat_shared", "fractured.stat_ambiguous"},
            minimum_coverage=0.5,
        )

        self.assertEqual(
            metadata["stats"]["explicit.stat_exact"],
            {
                "en": "+# to maximum Life",
                "zh_CN": "+# 生命上限",
                "zh_TW": "+# 最大生命",
                "sources": {"zh_CN": "exact_id", "zh_TW": "exact_id"},
            },
        )
        self.assertEqual(metadata["stats"]["crafted.stat_shared"]["zh_TW"], "#% 攻擊速度提高")
        self.assertEqual(metadata["stats"]["crafted.stat_shared"]["sources"]["zh_TW"], "same_bare_and_template")
        self.assertEqual(metadata["stats"]["fractured.stat_ambiguous"]["zh_TW"], "+# to Strength")
        self.assertEqual(metadata["stats"]["fractured.stat_ambiguous"]["sources"]["zh_TW"], "fallback")
        self.assertEqual(metadata["coverage"]["zh_CN"]["matched"], 3)
        self.assertEqual(metadata["coverage"]["zh_TW"]["matched"], 3)

    def test_rejects_display_metadata_below_minimum_coverage(self) -> None:
        english = {"result": [{"id": "explicit", "entries": [{"id": "explicit.stat_life", "text": "+# to maximum Life"}]}]}
        missing = {"result": []}

        with self.assertRaises(DisplayMetadataCoverageError):
            build_display_metadata(
                english,
                missing,
                missing,
                {"explicit.stat_life"},
                minimum_coverage=0.95,
            )

    def test_builds_trade_stat_universe_from_official_stats(self) -> None:
        patterns, stat_ids = build_trade_stat_universe(
            {
                "result": [
                    {
                        "id": "explicit",
                        "entries": [
                            {"id": "explicit.stat_allowed", "text": "# to Strength"},
                            {"id": "explicit.stat_not_in_category", "text": "# to Dexterity"},
                            {"id": "explicit.stat_timeless|1", "text": "Only affects Passives in Very Small Ring"},
                            {"id": "", "text": "# ignored"},
                            {"id": "explicit.stat_no_text"},
                        ],
                    },
                    {
                        "id": "pseudo",
                        "entries": [
                            {"id": "pseudo.pseudo_total_strength", "text": "+# total to Strength"},
                        ],
                    },
                ]
            }
        )

        self.assertEqual(
            patterns,
            [
                "# to Dexterity",
                "# to Strength",
                "# total to Strength",
                "Only affects Passives in Very Small Ring",
            ],
        )
        self.assertEqual(
            stat_ids,
            [
                "explicit.stat_allowed",
                "explicit.stat_not_in_category",
                "explicit.stat_timeless|1",
                "pseudo.pseudo_total_strength",
            ],
        )

    def test_adds_synthetic_waystone_tier_item_names(self) -> None:
        artifacts = [
            PageArtifacts(
                page_slug="Waystones_low_tier",
                page_group=None,
                page_url="https://poe2db.tw/us/Waystones_low_tier",
                baseitem_name="Waystones low tier",
                allowed_patterns=[],
                allowed_stat_ids=[],
                item_names=[],
            ),
            PageArtifacts(
                page_slug="Waystones_mid_tier",
                page_group=None,
                page_url="https://poe2db.tw/us/Waystones_mid_tier",
                baseitem_name="Waystones mid tier",
                allowed_patterns=[],
                allowed_stat_ids=[],
                item_names=[],
            ),
            PageArtifacts(
                page_slug="Waystones_top_tier",
                page_group=None,
                page_url="https://poe2db.tw/us/Waystones_top_tier",
                baseitem_name="Waystones top tier",
                allowed_patterns=[],
                allowed_stat_ids=[],
                item_names=[],
            ),
        ]

        page_categories = build_page_categories(artifacts, {})
        item_name_to_selection = build_item_name_selection_map(
            {
                "result": [
                    {
                        "id": "map",
                        "entries": [
                            {"type": "Waystone (Tier 1)"},
                            {"type": "Waystone (Tier 5)"},
                            {"type": "Waystone (Tier 6)"},
                            {"type": "Waystone (Tier 10)"},
                            {"type": "Waystone (Tier 11)"},
                            {"type": "Waystone (Tier 16)"},
                        ],
                    },
                ],
            },
            page_categories,
        )

        self.assertIn("Waystone (Tier 1)", page_categories["Waystones_low_tier"]["itemNames"])
        self.assertEqual(item_name_to_selection["waystone (tier 1)"], {"kind": "page", "id": "Waystones_low_tier"})
        self.assertEqual(item_name_to_selection["waystone (tier 5)"], {"kind": "page", "id": "Waystones_low_tier"})
        self.assertEqual(item_name_to_selection["waystone (tier 6)"], {"kind": "page", "id": "Waystones_mid_tier"})
        self.assertEqual(item_name_to_selection["waystone (tier 10)"], {"kind": "page", "id": "Waystones_mid_tier"})
        self.assertEqual(item_name_to_selection["waystone (tier 11)"], {"kind": "page", "id": "Waystones_top_tier"})
        self.assertEqual(item_name_to_selection["waystone (tier 16)"], {"kind": "page", "id": "Waystones_top_tier"})

    def test_official_trade_items_keep_expedition_logbooks_out_of_map_affixes(self) -> None:
        artifacts = [
            PageArtifacts(
                page_slug="Expedition_Tablet",
                page_group=None,
                page_url="https://poe2db.tw/us/Expedition_Tablet#ModifiersCalc",
                baseitem_name="Expedition Tablet",
                allowed_patterns=[],
                allowed_stat_ids=[],
                item_names=[],
            ),
            PageArtifacts(
                page_slug="Delirium_Tablet",
                page_group=None,
                page_url="https://poe2db.tw/us/Delirium_Tablet#ModifiersCalc",
                baseitem_name="Delirium Tablet",
                allowed_patterns=[],
                allowed_stat_ids=[],
                item_names=[],
            ),
            PageArtifacts(
                page_slug="Waystones_low_tier",
                page_group=None,
                page_url="https://poe2db.tw/us/Waystones_low_tier",
                baseitem_name="Waystones low tier",
                allowed_patterns=[],
                allowed_stat_ids=[],
                item_names=[],
            ),
        ]
        page_categories = build_page_categories(
            artifacts,
            {"Expedition_Tablet": ["Serle's Triumph", "Expedition Tablet", "Expedition Logbook"]},
        )
        trade_items_payload = {
            "result": [
                {
                    "id": "map",
                    "entries": [
                        {"type": "Expedition Logbook"},
                        {"type": "Expedition Tablet"},
                        {"type": "Waystone (Tier 1)"},
                        {"type": "Simulacrum"},
                        {
                            "type": "Delirium Tablet",
                            "text": "Clear Skies Delirium Tablet",
                            "name": "Clear Skies",
                        },
                    ],
                },
            ],
        }
        item_name_to_selection = build_item_name_selection_map(trade_items_payload, page_categories)
        add_exact_item_localized_selection_aliases(
            item_name_to_selection,
            {
                "Expedition Logbook": {
                    "en": "Expedition Logbook",
                    "zh_CN": "先祖秘藏日志",
                    "zh_TW": "探險日誌",
                }
            },
        )
        item_name_to_page = build_item_name_map(page_categories, item_name_to_selection)

        self.assertEqual(page_categories["Expedition_Logbook"]["allowedPatterns"], [])
        self.assertEqual(page_categories["Expedition_Logbook"]["allowedStatIds"], [])
        self.assertNotIn("expedition tablet", item_name_to_page)
        self.assertNotIn("expedition logbook", item_name_to_page)
        self.assertNotIn("serle's triumph", item_name_to_page)
        self.assertEqual(
            item_name_to_selection["expedition tablet"],
            {"kind": "page", "id": "Expedition_Tablet"},
        )
        self.assertEqual(
            item_name_to_selection["expedition logbook"],
            {"kind": "page", "id": "Expedition_Logbook"},
        )
        self.assertEqual(
            item_name_to_selection["waystone (tier 1)"],
            {"kind": "page", "id": "Waystones_low_tier"},
        )
        self.assertEqual(
            item_name_to_selection["simulacrum"],
            {"kind": "logical", "id": "Maps"},
        )
        self.assertEqual(
            item_name_to_selection["clear skies delirium tablet"],
            {"kind": "page", "id": "Delirium_Tablet"},
        )
        self.assertNotIn("clear skies", item_name_to_selection)
        self.assertEqual(
            item_name_to_selection["先祖秘藏日志"],
            {"kind": "page", "id": "Expedition_Logbook"},
        )
        self.assertEqual(
            item_name_to_selection["探險日誌"],
            {"kind": "page", "id": "Expedition_Logbook"},
        )
        self.assertNotIn("探险日志", item_name_to_selection)

    def test_prefers_page_labels_and_rejects_ambiguous_page_item_names(self) -> None:
        page_categories = build_page_categories(
            [
                PageArtifacts(
                    page_slug="Ruby",
                    page_group=None,
                    page_url="https://poe2db.tw/us/Ruby",
                    baseitem_name="Ruby",
                    allowed_patterns=[],
                    allowed_stat_ids=[],
                    item_names=[],
                ),
                PageArtifacts(
                    page_slug="Diamond",
                    page_group=None,
                    page_url="https://poe2db.tw/us/Diamond",
                    baseitem_name="Diamond",
                    allowed_patterns=[],
                    allowed_stat_ids=[],
                    item_names=[],
                ),
            ],
            {"Ruby": ["Diamond", "Shared Jewel"], "Diamond": ["Diamond", "Shared Jewel"]},
        )
        selections = build_item_name_selection_map(
            {
                "result": [
                    {
                        "id": "jewel",
                        "entries": [
                            {"type": "Diamond", "text": "From Nothing Diamond"},
                            {"type": "Shared Jewel"},
                        ],
                    }
                ]
            },
            page_categories,
        )

        self.assertEqual(selections["diamond"], {"kind": "page", "id": "Diamond"})
        self.assertEqual(selections["from nothing diamond"], {"kind": "page", "id": "Diamond"})
        self.assertEqual(selections["shared jewel"], {"kind": "logical", "id": "Jewels"})

    def test_loads_charm_specific_trade_stat_aliases(self) -> None:
        trade_stat_index = build_trade_stat_index(
            {
                "result": [
                    {
                        "id": "explicit",
                        "entries": [
                            {
                                "id": "explicit.stat_charm_duration",
                                "text": "#% increased Duration (Charm)",
                            },
                            {
                                "id": "explicit.stat_reduced_charm_charges_used",
                                "text": "#% reduced Charm Charges used",
                            },
                            {
                                "id": "explicit.stat_charm_charges_gained",
                                "text": "#% increased Charm Charges gained",
                            },
                        ],
                    },
                    {
                        "id": "implicit",
                        "entries": [
                            {
                                "id": "implicit.stat_reduced_charm_charges_used",
                                "text": "#% reduced Charm Charges used",
                            },
                        ],
                    },
                ]
            }
        )

        with TemporaryDirectory() as directory:
            split_dir = Path(directory)
            (split_dir / "index.json").write_text(
                """
                {
                  "pages": [
                    {
                      "page_slug": "Charms",
                      "page_group": null,
                      "page_url": "https://poe2db.tw/us/Charms#ModifiersCalc",
                      "baseitem_name": "Charms",
                      "item_class_code": "UtilityFlask",
                      "file": "Charms.json"
                    }
                  ]
                }
                """,
                encoding="utf-8",
            )
            (split_dir / "Charms.json").write_text(
                """
                {
                  "affixes": [
                    {"text_html": "<span class='mod-value'>(16-20)</span>% increased Duration"},
                    {"text_html": "<span class='mod-value'>(15-17)</span>% reduced Charges per use"},
                    {"text_html": "<span class='mod-value'>(23-30)</span>% increased Charges gained"}
                  ]
                }
                """,
                encoding="utf-8",
            )

            [charms] = load_page_artifacts(split_dir, trade_stat_index)

        self.assertEqual(charms.item_class_code, "UtilityFlask")
        self.assertIn("#% increased Duration (Charm)", charms.allowed_patterns)
        self.assertIn("#% reduced Charm Charges used", charms.allowed_patterns)
        self.assertIn("#% increased Charm Charges gained", charms.allowed_patterns)
        self.assertIn("explicit.stat_charm_duration", charms.allowed_stat_ids)
        self.assertIn("explicit.stat_reduced_charm_charges_used", charms.allowed_stat_ids)
        self.assertIn("implicit.stat_reduced_charm_charges_used", charms.allowed_stat_ids)
        self.assertIn("explicit.stat_charm_charges_gained", charms.allowed_stat_ids)

    def test_maps_base_item_mods_to_official_trade_stats(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "implicit",
                    "entries": [
                        {
                            "id": "implicit.stat_adds_irradiated",
                            "text": "Adds Irradiated to a Map # use remaining",
                        }
                    ],
                },
                {
                    "id": "explicit",
                    "entries": [
                        {"id": "explicit.stat_unique_only", "text": "Only on a unique item"}
                    ],
                },
            ]
        }
        page_artifacts = {
            "Any_Base_Item": parse_page_html_artifacts(
                """
                <div class="Stats">
                  <div class="implicitMod">Adds Irradiated to a Map <br/><span>10</span> uses remaining</div>
                </div>
                <div id="Unique">
                  <div class="explicitMod">Only on a unique item</div>
                </div>
                """
            )
        }

        patterns_by_slug, stat_ids_by_slug = collect_base_item_mod_stat_artifacts(
            page_artifacts,
            build_trade_stat_index(trade_stats_payload),
            build_trade_stat_records(trade_stats_payload),
        )

        self.assertEqual(
            patterns_by_slug,
            {"Any_Base_Item": ["Adds Irradiated to a Map # use remaining"]},
        )
        self.assertEqual(stat_ids_by_slug, {"Any_Base_Item": ["implicit.stat_adds_irradiated"]})

    def test_discovers_unique_item_names_by_page_from_trade_items(self) -> None:
        self.assertEqual(poe2db_item_slug("Ngamahu's Chosen"), "Ngamahus_Chosen")
        self.assertEqual(poe2db_item_slug("The Knight-errant"), "The_Knight-errant")
        self.assertEqual(poe2db_item_slug("Mjölner"), "Mjölner")
        self.assertEqual(poe2db_item_slug("The Fall of the Axe"), "The_Fall_of_the_Axe")

        page_categories = build_page_categories(
            [
                PageArtifacts(
                    page_slug="Charms",
                    page_group=None,
                    page_url="https://poe2db.tw/us/Charms#ModifiersCalc",
                    baseitem_name="Charms",
                    allowed_patterns=[],
                    allowed_stat_ids=[],
                    item_names=[],
                ),
                PageArtifacts(
                    page_slug="Belts",
                    page_group="Belts",
                    page_url="https://poe2db.tw/us/Belts#ModifiersCalc",
                    baseitem_name="Belts",
                    allowed_patterns=[],
                    allowed_stat_ids=[],
                    item_names=[],
                ),
            ],
            {
                "Charms": ["Ruby Charm"],
                "Belts": ["Rawhide Belt"],
            },
        )
        unique_names_by_page = build_unique_item_names_by_page(
            {
                "result": [
                    {
                        "id": "flask",
                        "entries": [
                            {
                                "type": "Ruby Charm",
                                "text": "Ngamahu's Chosen Ruby Charm",
                                "name": "Ngamahu's Chosen",
                                "flags": {"unique": True},
                            },
                            {
                                "type": "Ruby Charm",
                                "name": "Plain Ruby Charm",
                                "flags": {},
                            },
                            {
                                "type": "Life Flask",
                                "name": "Unique Flask",
                                "flags": {"unique": True},
                            },
                            {
                                "type": "Ruby Charm",
                                "name": "Legacy Charm",
                                "disc": "legacy",
                                "flags": {"unique": True},
                            },
                        ],
                    },
                    {
                        "id": "accessory",
                        "entries": [
                            {
                                "type": "Rawhide Belt",
                                "text": "Meginord's Girdle Rawhide Belt",
                                "name": "Meginord's Girdle",
                                "flags": {"unique": True},
                            }
                        ],
                    },
                ]
            },
            page_categories,
        )

        self.assertEqual(
            unique_names_by_page,
            {
                "Belts": ["Meginord's Girdle"],
                "Charms": ["Ngamahu's Chosen"],
            },
        )

    def test_maps_unique_item_placeholder_trade_stat_text(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {
                            "id": "explicit.stat_spirit_serpent",
                            "text": "Possessed by Spirit Of The Serpent for # seconds on use",
                        },
                        {
                            "id": "explicit.stat_spirit_boar",
                            "text": "Possessed by Spirit Of The Boar for # seconds on use",
                        },
                    ],
                }
            ]
        }
        trade_stat_index = build_trade_stat_index(trade_stats_payload)
        trade_stat_records = build_trade_stat_records(trade_stats_payload)

        patterns, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            ["Possessed by Spirit Of The [Azmeri Spirit] for (10-20) seconds on use"],
            trade_stat_index,
            trade_stat_records,
        )

        self.assertIn("Possessed by Spirit Of The Serpent for # seconds on use", patterns)
        self.assertEqual(
            stat_ids,
            ["explicit.stat_spirit_boar", "explicit.stat_spirit_serpent"],
        )

    def test_expands_mages_legacy_placeholder_to_trade_variants(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {"id": "explicit.stat_legacy|1", "text": "Legacy of Amethyst"},
                        {"id": "explicit.stat_legacy|2", "text": "Legacy of Basalt"},
                    ],
                }
            ]
        }

        patterns, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            ["Legacy of Mages Legacy"],
            build_trade_stat_index(trade_stats_payload),
            build_trade_stat_records(trade_stats_payload),
            include_unmatched_patterns=False,
        )

        self.assertTrue({"Legacy of Amethyst", "Legacy of Basalt"}.issubset(patterns))
        self.assertEqual(stat_ids, ["explicit.stat_legacy|1", "explicit.stat_legacy|2"])

    def test_maps_verified_poe2db_unique_item_stat_template_to_trade_stat(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {
                            "id": "explicit.stat_radius_passives",
                            "text": "Passives in Radius can be Allocated without being connected to your tree",
                        }
                    ],
                }
            ]
        }

        patterns, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            [
                "Passives in Radius of Passive Skill can be Allocated without being connected to your tree",
                "Passives in Radius of Passive Skills can be Allocated without being connected to your tree",
            ],
            build_trade_stat_index(trade_stats_payload),
            build_trade_stat_records(trade_stats_payload),
        )

        self.assertEqual(
            patterns,
            ["Passives in Radius can be Allocated without being connected to your tree"],
        )
        self.assertEqual(stat_ids, ["explicit.stat_radius_passives"])

    def test_maps_poe2db_tablet_gold_in_map_to_trade_area_stat(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {
                            "id": "explicit.stat_gold_found_in_area",
                            "text": "#% increased Gold found in this Area",
                        }
                    ],
                }
            ]
        }

        patterns, stat_ids = map_affix_text_to_trade_stat_ids(
            "<span class='mod-value'>(25-35)</span>% increased Gold found in Map",
            build_trade_stat_index(trade_stats_payload),
        )

        self.assertEqual(patterns, ["#% increased Gold found in Map"])
        self.assertEqual(stat_ids, ["explicit.stat_gold_found_in_area"])

    def test_maps_verified_tablet_modifier_sources_to_trade_stats(self) -> None:
        source_stat_ids = {
            "TowerAdditionalShrine1": ["explicit.stat_1468737867", "explicit.stat_2017682521"],
            "TowerAdditionalStrongbox1": ["explicit.stat_2017682521", "explicit.stat_3240183538"],
            "TowerAdditionalEssence1": ["explicit.stat_395808938"],
            "TowerRareChestCount1": ["explicit.stat_231864447"],
            "TowerAdditionalStoneCircle": ["explicit.stat_2839545956"],
            "TowerBreachAdditionalRares": ["explicit.stat_3762913035"],
            "TowerDeliriumFogPersistence": ["explicit.stat_3350944114"],
            "TowerRitualRerollCostIncrease": ["explicit.stat_2282052746"],
            "TowerRitualDeferCostIncrease": ["explicit.stat_1345835998"],
            "TowerRitualAdditionalReroll": ["explicit.stat_120737942"],
            "TowerMapBossAdditionalShrine": ["explicit.stat_3042527515"],
            "TowerMapBossAdditionalEssence": ["explicit.stat_2162684861"],
        }
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {"id": stat_id, "text": stat_id}
                        for stat_ids in source_stat_ids.values()
                        for stat_id in stat_ids
                    ],
                }
            ]
        }
        trade_stat_index = build_trade_stat_index(trade_stats_payload)

        for source, expected_stat_ids in source_stat_ids.items():
            _, stat_ids = map_affix_to_trade_stat_ids(
                {"text": "Unmatched tablet modifier", "hover": f"?s=Data\\Mods/{source}"},
                trade_stat_index,
            )
            self.assertEqual(stat_ids, expected_stat_ids)

        _, family_stat_ids = map_affix_to_trade_stat_ids(
            {
                "text": "Unmatched tablet modifier",
                "families": ["MapAdditionalShrine"],
                "hover": "https://cdn.poe2db.tw/cache2/us/Poe_Data_Mods_hover/abc123",
            },
            trade_stat_index,
        )
        self.assertEqual(family_stat_ids, source_stat_ids["TowerAdditionalShrine1"])

    def test_includes_local_trade_stats_for_local_affixes(self) -> None:
        trade_stat_index = {
            "# to maximum energy shield": {"explicit.stat_global_es", "fractured.stat_global_es"},
            "# to maximum energy shield (local)": {
                "explicit.stat_4052037485",
                "fractured.stat_4052037485",
                "desecrated.stat_4052037485",
                "rune.stat_4052037485",
            },
        }

        patterns, stat_ids = map_affix_to_trade_stat_ids(
            {
                "text_html": "+(10-17) to maximum Energy Shield",
                "hover": "?s=Data%5CMods%2FLocalIncreasedEnergyShield1",
            },
            trade_stat_index,
        )

        self.assertIn("# to maximum Energy Shield (Local)", patterns)
        self.assertIn("explicit.stat_4052037485", stat_ids)
        self.assertIn("fractured.stat_4052037485", stat_ids)
        self.assertIn("desecrated.stat_4052037485", stat_ids)
        self.assertIn("rune.stat_4052037485", stat_ids)
        self.assertIn("explicit.stat_global_es", stat_ids)

    def test_does_not_add_local_trade_stats_for_global_affixes(self) -> None:
        trade_stat_index = {
            "# to maximum energy shield": {"explicit.stat_global_es"},
            "# to maximum energy shield (local)": {"explicit.stat_4052037485"},
        }

        patterns, stat_ids = map_affix_to_trade_stat_ids(
            {
                "text_html": "+(10-17) to maximum Energy Shield",
                "hover": "?s=Data%5CMods%2FIncreasedEnergyShield1",
            },
            trade_stat_index,
        )

        self.assertNotIn("# to maximum Energy Shield (Local)", patterns)
        self.assertEqual(stat_ids, ["explicit.stat_global_es"])

    def test_expands_passive_skill_placeholder_to_official_keystone_variants(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {
                            "id": "explicit.stat_radius_passives",
                            "text": "Passives in Radius can be Allocated without being connected to your tree",
                        },
                        {
                            "id": "explicit.stat_2422708892|64601",
                            "text": "Passives in Radius of Hollow Palm Technique can be Allocated\nwithout being connected to your tree",
                        },
                        {
                            "id": "explicit.stat_2422708892|18684",
                            "text": "Passives in Radius of Avatar of Fire can be Allocated\nwithout being connected to your tree",
                        },
                    ],
                }
            ]
        }

        _, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            ["Passives in Radius of Passive Skill can be Allocated without being connected to your tree"],
            build_trade_stat_index(trade_stats_payload),
            build_trade_stat_records(trade_stats_payload),
        )

        self.assertEqual(
            stat_ids,
            [
                "explicit.stat_2422708892|18684",
                "explicit.stat_2422708892|64601",
                "explicit.stat_radius_passives",
            ],
        )

    def test_expands_allocates_passive_skill_placeholder_to_official_variants(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {"id": "explicit.allocates|1", "text": "Allocates Hollow Palm Technique"},
                        {"id": "explicit.allocates|2", "text": "Allocates Giant's Blood"},
                        {"id": "explicit.other", "text": "Allocates # Sinister Jewel sockets"},
                    ],
                }
            ]
        }

        _, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            ["Allocates Passive Skill"],
            build_trade_stat_index(trade_stats_payload),
            build_trade_stat_records(trade_stats_payload),
        )

        self.assertEqual(stat_ids, ["explicit.allocates|1", "explicit.allocates|2"])

    def test_expands_random_keystone_passive_skill_to_verified_keystones(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {"id": "explicit.keystone|1", "text": "Hollow Palm Technique"},
                        {"id": "explicit.keystone|2", "text": "Giant's Blood"},
                        {"id": "explicit.other", "text": "Unrelated Passive"},
                    ],
                }
            ]
        }

        _, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            ["Random 1 Keystone Passive Skill [1,33]"],
            build_trade_stat_index(trade_stats_payload),
            build_trade_stat_records(trade_stats_payload),
            verified_keystone_names={"Hollow Palm Technique", "Giant's Blood"},
        )

        self.assertEqual(stat_ids, ["explicit.keystone|1", "explicit.keystone|2"])

    def test_groups_verified_unique_stats_by_trade_base_type(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {
                            "id": "explicit.stat_radius_passives",
                            "text": "Passives in Radius can be Allocated without being connected to your tree",
                        },
                        {
                            "id": "explicit.stat_other_diamond",
                            "text": "Other Diamond Modifier",
                        },
                    ],
                },
                {
                    "id": "skill",
                    "entries": [
                        {
                            "id": "skill.parry",
                            "text": "Grants Skill: Level # Parry",
                        },
                    ],
                }
            ]
        }
        cache = {
            "version": 1,
            "pages": {
                "From_Nothing": {
                    "us": {
                        "itemModTextsVersion": 2,
                        "itemModTexts": [
                            "Passives in Radius of Passive Skills can be Allocated without being connected to your tree",
                            "Grants Skill: Parry",
                        ],
                    }
                },
                "Other_Diamond": {
                    "us": {
                        "itemModTextsVersion": 2,
                        "itemModTexts": ["Other Diamond Modifier"],
                    }
                },
            },
        }
        aliases, artifacts = build_unique_item_type_artifacts(
            {
                "result": [
                    {
                        "entries": [
                            {
                                "name": "From Nothing",
                                "type": "Diamond",
                                "text": "From Nothing Diamond",
                                "flags": {"unique": True},
                            },
                            {
                                "name": "Other Diamond",
                                "type": "Diamond",
                                "text": "Other Diamond Diamond",
                                "flags": {"unique": True},
                            },
                        ]
                    }
                ]
            },
            cache,
            build_trade_stat_index(trade_stats_payload),
            build_trade_stat_records(trade_stats_payload),
            trade_skill_stat_index=build_trade_skill_stat_index(trade_stats_payload),
        )

        self.assertEqual(aliases["from nothing diamond"], "diamond")
        self.assertEqual(
            artifacts["diamond"]["allowedStatIds"],
            ["explicit.stat_other_diamond", "explicit.stat_radius_passives", "skill.parry"],
        )
        self.assertIn("Grants Skill: Level # Parry", artifacts["diamond"]["allowedPatterns"])

    def test_adds_verified_localized_unique_names_to_selection_and_type_indexes(self) -> None:
        selections = {
            "from nothing diamond": {"kind": "page", "id": "Ruby"},
            "existing source": {"kind": "page", "id": "Ruby"},
            "现有本地名": {"kind": "page", "id": "Diamond"},
        }
        types = {
            "from nothing diamond": "diamond",
            "existing source": "diamond",
            "现有本地名": "other",
        }

        add_verified_unique_item_localized_selection_aliases(
            selections,
            types,
            {
                "From Nothing Diamond": {"zh_CN": "无根之源 宝钻", "zh_TW": "從無到有 鑽石"},
                "Existing Source": {"zh_TW": "现有本地名"},
            },
        )

        self.assertEqual(selections["從無到有 鑽石".lower()], {"kind": "page", "id": "Ruby"})
        self.assertEqual(types["從無到有 鑽石".lower()], "diamond")
        self.assertEqual(selections["现有本地名"], {"kind": "page", "id": "Diamond"})
        self.assertEqual(types["现有本地名"], "other")

    def test_does_not_wildcard_untrusted_bracket_text(self) -> None:
        trade_stats_payload = {
            "result": [
                {
                    "id": "explicit",
                    "entries": [
                        {
                            "id": "explicit.stat_life",
                            "text": "+# to maximum Life",
                        },
                        {
                            "id": "explicit.stat_mana",
                            "text": "+# to maximum Mana",
                        },
                    ],
                }
            ]
        }
        trade_stat_index = build_trade_stat_index(trade_stats_payload)
        trade_stat_records = build_trade_stat_records(trade_stats_payload)

        patterns, stat_ids = map_trade_stat_texts_to_trade_stat_ids(
            ["[Custom Desecrated prefix]"],
            trade_stat_index,
            trade_stat_records,
            include_unmatched_patterns=False,
        )

        self.assertEqual(patterns, [])
        self.assertEqual(stat_ids, [])

    def test_splits_poe2db_combined_mods_and_maps_each_trade_stat(self) -> None:
        trade_stat_index = build_trade_stat_index(
            {
                "result": [
                    {
                        "id": "explicit",
                        "entries": [
                            {
                                "id": "explicit.stat_pack_size",
                                "text": "#% reduced Pack Size in Map",
                            },
                            {
                                "id": "explicit.stat_waystones",
                                "text": "#% increased Quantity of Waystones found in Map",
                            },
                            {
                                "id": "explicit.stat_shrine",
                                "text": "Map contains # additional Shrine",
                            },
                        ],
                    }
                ]
            }
        )

        patterns, stat_ids = map_affix_text_to_trade_stat_ids(
            "% reduced Pack Size in Map<br>"
            "% increased Quantity of <a href='Waystones'>Waystones</a> found in Map<br>"
            "Map contains <span class='mod-value'>1</span> additional Shrines",
            trade_stat_index,
        )

        self.assertEqual(
            patterns,
            [
                "#% reduced Pack Size in Map",
                "#% increased Quantity of Waystones found in Map",
                "Map contains # additional Shrines",
            ],
        )
        self.assertEqual(
            stat_ids,
            [
                "explicit.stat_pack_size",
                "explicit.stat_shrine",
                "explicit.stat_waystones",
            ],
        )

    def test_keeps_duplicate_official_groups_for_same_text(self) -> None:
        trade_stat_index = build_trade_stat_index(
            {
                "result": [
                    {
                        "id": "explicit",
                        "entries": [
                            {
                                "id": "explicit.stat_pack_size",
                                "text": "#% increased Pack Size in Map",
                            }
                        ],
                    },
                    {
                        "id": "enchant",
                        "entries": [
                            {
                                "id": "enchant.stat_pack_size",
                                "text": "#% increased Pack Size in Map",
                            }
                        ],
                    },
                ]
            }
        )

        _, stat_ids = map_affix_text_to_trade_stat_ids(
            "<span class='mod-value'>(5-7)</span>% increased Pack Size in Map",
            trade_stat_index,
        )

        self.assertEqual(
            stat_ids,
            [
                "enchant.stat_pack_size",
                "explicit.stat_pack_size",
            ],
        )

    def test_canonicalizes_missing_numeric_percent_placeholders(self) -> None:
        self.assertEqual(
            canonicalize_stat_text("% reduced Pack Size in Map"),
            "#% reduced Pack Size in Map",
        )

    def test_split_affix_stat_lines_preserves_br_boundaries(self) -> None:
        self.assertEqual(
            split_affix_stat_lines("First<br/>Second<br />Third"),
            ["First", "Second", "Third"],
        )

    def test_extracts_granted_skill_names_from_poe2db_item_page(self) -> None:
        artifacts = parse_page_html_artifacts(
            """
            <a class="whiteitem Sceptre" href="Rattling_Sceptre">Rattling Sceptre</a>
            <div class="implicitMod">
              <img class="grantsSkill"/>
              Grants Skill: <a class="gem_blue" href="/us/Skeletal_Warrior">Skeletal Warrior</a>
            </div>
            <div class="implicitMod">
              <img class="grantsSkill">
              Grants Skill: Level 13 <a class="gem_blue" href="/us/Lightning_Bolt">Lightning Bolt</a>
            </div>
            """
        )

        self.assertEqual(artifacts.item_names, ["Rattling Sceptre"])
        self.assertEqual(artifacts.granted_skill_names, ["Skeletal Warrior", "Lightning Bolt"])

    def test_filters_page_item_names_by_item_class_code(self) -> None:
        artifacts = parse_page_html_artifacts(
            """
            <a class="whiteitem UtilityFlask" href="Thawing_Charm">Thawing Charm</a>
            <a class="whiteitem Belt" href="Rawhide_Belt">Rawhide Belt</a>
            <a class="whiteitem SoulCore" href="Rune_of_Acrobatics">Rune of Acrobatics</a>
            """,
            item_class_code="UtilityFlask",
        )

        self.assertEqual(artifacts.item_names, ["Thawing Charm"])

    def test_extracts_unique_item_mod_texts_from_poe2db_item_page(self) -> None:
        artifacts = parse_page_html_artifacts(
            """
            <div class="implicitMod">Used when you become Frozen</div>
            <div class="explicitMod">
              Energy Shield Recharge starts on use
            </div>
            """
        )

        self.assertEqual(
            artifacts.item_mod_texts,
            [
                "Used when you become Frozen",
                "Energy Shield Recharge starts on use",
            ],
        )

    def test_preserves_word_boundaries_across_unique_item_mod_line_breaks(self) -> None:
        artifacts = parse_page_html_artifacts(
            '<div class="explicitMod">Passives in Radius can be Allocated<br>without being connected to your tree</div>'
        )

        self.assertEqual(
            artifacts.item_mod_texts,
            ["Passives in Radius can be Allocated without being connected to your tree"],
        )

    def test_adds_poe2db_granted_skills_to_page_categories(self) -> None:
        trade_skill_stat_index = build_trade_skill_stat_index(
            {
                "result": [
                    {
                        "id": "skill",
                        "entries": [
                            {
                                "id": "skill.summon_skeleton_warrior",
                                "text": "Grants Skill: Level # Skeletal Warrior Minion",
                            },
                            {
                                "id": "skill.discipline",
                                "text": "Grants Skill: Level # Discipline",
                            },
                        ],
                    }
                ]
            }
        )
        granted_patterns, granted_stat_ids = map_granted_skill_names_to_trade_stats(
            ["Skeletal Warrior", "Discipline"],
            trade_skill_stat_index,
        )
        page_categories = build_page_categories(
            [
                PageArtifacts(
                    page_slug="Sceptres",
                    page_group="Sceptres",
                    page_url="https://poe2db.tw/us/Sceptres#ModifiersCalc",
                    baseitem_name="Sceptres",
                    allowed_patterns=[],
                    allowed_stat_ids=[],
                    item_names=[],
                )
            ],
            {},
            {"Sceptres": granted_patterns},
            {"Sceptres": granted_stat_ids},
        )

        self.assertEqual(
            page_categories["Sceptres"]["allowedPatterns"],
            [
                "Grants Skill: Level # Discipline",
                "Grants Skill: Level # Skeletal Warrior Minion",
            ],
        )
        self.assertEqual(
            page_categories["Sceptres"]["allowedStatIds"],
            [
                "skill.discipline",
                "skill.summon_skeleton_warrior",
            ],
        )


if __name__ == "__main__":
    unittest.main()
