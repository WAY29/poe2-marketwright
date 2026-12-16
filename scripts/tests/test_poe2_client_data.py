import asyncio
import sys
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_extension_data import main
from poe2_client_data import ClientDataError, ClientItemNames, magic_name_translations


def write_table(path, records, *, words=False):
    table = path.stem.split("-", 1)[1]
    width = {"Words": 64, "BaseItemTypes": 365, "Mods": 693, "ItemClasses": 150, "ActiveSkills": 348, "ClientStrings": 52}[table]
    rows = bytearray(width * len(records))
    heap = bytearray(b"\xbb" * 8)

    def write_string(field, text):
        pack_into("<Q", rows, field, len(heap))
        heap.extend(text.encode("utf-16le") + b"\0\0")

    for i, (identity, internal, display) in enumerate(records):
        row = i * width
        if words:
            word_type, word_id = identity
            pack_into("<I", rows, row, word_type)
            pack_into("<I", rows, row + 44, word_id)
            write_string(row + 4, internal)
            write_string(row + 48, display)
        elif table == "Mods":
            generation, level = identity
            write_string(row, internal)
            pack_into("<I", rows, row + 26, level)
            write_string(row + 98, display)
            pack_into("<I", rows, row + 106, generation)
        else:
            write_string(row, internal)
            write_string(row + (32 if table == "BaseItemTypes" else 8), display)
    path.write_bytes(pack("<I", len(records)) + rows + heap)


class ClientDataTests(unittest.TestCase):
    def test_matches_display_names_by_identity_and_rejects_ambiguous_or_untranslated_names(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            write_table(root / "en-Words.datc64", [
                ((6, 1), "The Dancing Mirage", "Vow of Naoma"),
                ((6, 2), "Untranslated", "Untranslated"),
                ((6, 3), "Twin", "Ambiguous"),
                ((6, 4), "Other Twin", "Ambiguous"),
                ((1, 1), "Gloom", "Gloom"),
                ((2, 1), " Ward", " Ward"),
                ((2, 2), " Stone", " Stone"),
                ((2, 3), " Stone", " Stone"),
            ], words=True)
            write_table(root / "zh_TW-Words.datc64", [
                ((2, 3), " Stone", " 石肌"),
                ((2, 2), " Stone", "贈禮"),
                ((2, 1), " Ward", " 真實之衛"),
                ((1, 1), "Gloom", "昏暗"),
                ((6, 4), "Other Twin", "右"),
                ((6, 3), "Twin", "左"),
                ((6, 2), "Untranslated", "Untranslated"),
                ((6, 1), "The Dancing Mirage", "納歐瑪之誓"),
            ], words=True)
            write_table(root / "en-BaseItemTypes.datc64", [
                (None, "Metadata/Items/BodyArmours/1", "Wayfarer Jacket"),
                (None, "Metadata/Items/BodyArmours/2", "Runemastered Wayfarer Jacket"),
                (None, "Metadata/Items/Gems/1", "Verified Gem"),
                (None, "Metadata/Items/Gems/2", "Ambiguous Gem"),
                (None, "Metadata/Items/Gems/3", "Ambiguous Gem"),
            ])
            write_table(root / "zh_TW-BaseItemTypes.datc64", [
                (None, "Metadata/Items/Gems/3", "歧義二"),
                (None, "Metadata/Items/Gems/1", "已核對寶石"),
                (None, "Metadata/Items/BodyArmours/2", "符煉旅人外衣"),
                (None, "Metadata/Items/BodyArmours/1", "旅人外衣"),
                (None, "Metadata/Items/Gems/2", "歧義一"),
            ])

            for locale in ("en", "zh_TW"):
                def add_table(table, rows):
                    entries = [(identity, internal, en if locale == "en" else tw) for identity, internal, en, tw in rows]
                    write_table(root / f"{locale}-{table}.datc64", entries if locale == "en" else entries[::-1])

                add_table("Mods", [
                    ((1, 46), "AddedPhysicalDamage5", "Gleaming", "熠熠的"),
                    ((2, 18), "GlobalMeleeSkillGemLevelWeapon2", "of Dueling", "決鬥之"),
                    ((3, 46), "Other", "Gleaming", "無關"),
                ])
                add_table("ItemClasses", [(None, "One Hand Sword", "One Hand Swords", "單手劍")])
                add_table("ClientStrings", [
                    (None, "ItemDisplayFlaskManaRecoveryNSeconds", "Recovers {0} Mana over {1} Seconds", "{1} 秒內恢復 {0} 魔力"),
                    (None, "ItemDisplayMissing", "Costs {0}", "消耗"),
                    (None, "OtherContext", "Level", "其他"),
                ])
                add_table("ActiveSkills", [
                    (None, "shrapnel_trap_throw", "Shrapnel Trap", "破片陷阱"),
                    (None, "shrapnel_trap", "Shrapnel Trap", "破片陷阱"),
                ])
            names = ClientItemNames.from_tables(root)

        self.assertEqual(names.names, {"Vow of Naoma": "納歐瑪之誓"})
        self.assertEqual(names.bases["Verified Gem"], "已核對寶石")
        self.assertNotIn("Ambiguous Gem", names.bases)
        self.assertEqual(names.trade_label("Vow of Naoma", "Wayfarer Jacket"), "納歐瑪之誓 旅人外衣")
        self.assertEqual(names.trade_label("Vow of Naoma", "Runemastered Wayfarer Jacket"), "納歐瑪之誓 符煉旅人外衣")
        self.assertEqual(names.rare_names, {"prefixes": {"Gloom": "昏暗"}, "suffixes": {" Ward": " 真實之衛"}})
        self.assertEqual(names.magic_names, {"prefixes": {"Gleaming": "熠熠的"}, "suffixes": {"of Dueling": "決鬥之"}})
        self.assertEqual(names.skills, {"Shrapnel Trap": "破片陷阱"})
        self.assertEqual(names.properties, {
            "One Hand Sword": "單手劍", "Recovers {0} Mana over {1} Seconds": "{1} 秒內恢復 {0} 魔力",
        })

    def test_magic_names_use_level_only_to_resolve_conflicting_labels(self):
        self.assertEqual(magic_name_translations([
            ("Fecund", 32, "豐饒的"), ("Fecund", 65, "豐饒的"),
            ("Flaming", 46, "火焰的"), ("Flaming", 33, "烈火之"),
            ("Flaming", 1, "火焰的"), ("Flaming", 1, "烈火之"),
            ("Unknown", 8, "Unknown"), ("Missing", 1, ""),
        ]), {"Fecund": "豐饒的", "Flaming|46": "火焰的", "Flaming|33": "烈火之"})

    def test_rejects_unrecognized_table_layout(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "en-Words.datc64").write_bytes(pack("<I", 1) + b"\xbb" * 8)
            with self.assertRaisesRegex(ClientDataError, "expected 64-byte DATC64 rows"):
                ClientItemNames.from_tables(root)

    def test_missing_libggpk3_stops_build_before_fetching_trade_data(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "Content.ggpk"
            archive.touch()
            args = ["build_extension_data.py", "--client-data", str(archive), "--libggpk3-dir", str(root / "missing")]
            stderr = StringIO()
            with patch.object(sys, "argv", args), redirect_stderr(stderr), patch("build_extension_data.fetch_trade_stats") as fetch:
                with self.assertRaises(SystemExit) as error:
                    asyncio.run(main())
            self.assertEqual(error.exception.code, 2)
            self.assertIn("--libggpk3-dir", stderr.getvalue())
            self.assertIn("LibBundledGGPK3.dll", stderr.getvalue())
            fetch.assert_not_called()
