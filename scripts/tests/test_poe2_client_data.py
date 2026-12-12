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
from poe2_client_data import ClientDataError, ClientUniqueNames


def write_table(path, records, *, unique):
    width = 64 if unique else 365
    rows = bytearray(width * len(records))
    heap = bytearray(b"\xbb" * 8)

    def write_string(field, text):
        pack_into("<Q", rows, field, len(heap))
        heap.extend(text.encode("utf-16le") + b"\0\0")

    for i, (identity, internal, display) in enumerate(records):
        row = i * width
        if unique:
            pack_into("<I", rows, row, 6)
            pack_into("<I", rows, row + 44, identity)
            write_string(row + 4, internal)
            write_string(row + 48, display)
        else:
            write_string(row, internal)
            write_string(row + 32, display)
    path.write_bytes(pack("<I", len(records)) + rows + heap)


class ClientDataTests(unittest.TestCase):
    def test_matches_display_names_by_identity_and_rejects_ambiguous_or_untranslated_names(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            write_table(root / "en-Words.datc64", [
                (1, "The Dancing Mirage", "Vow of Naoma"),
                (2, "Untranslated", "Untranslated"),
                (3, "Twin", "Ambiguous"),
                (4, "Other Twin", "Ambiguous"),
            ], unique=True)
            write_table(root / "zh_TW-Words.datc64", [
                (4, "Other Twin", "右"),
                (3, "Twin", "左"),
                (2, "Untranslated", "Untranslated"),
                (1, "The Dancing Mirage", "納歐瑪之誓"),
            ], unique=True)
            write_table(root / "en-BaseItemTypes.datc64", [
                (None, "Metadata/Items/BodyArmours/1", "Wayfarer Jacket"),
                (None, "Metadata/Items/BodyArmours/2", "Runemastered Wayfarer Jacket"),
                (None, "Metadata/Items/Gems/1", "Verified Gem"),
                (None, "Metadata/Items/Gems/2", "Ambiguous Gem"),
                (None, "Metadata/Items/Gems/3", "Ambiguous Gem"),
            ], unique=False)
            write_table(root / "zh_TW-BaseItemTypes.datc64", [
                (None, "Metadata/Items/Gems/3", "歧義二"),
                (None, "Metadata/Items/Gems/1", "已核對寶石"),
                (None, "Metadata/Items/BodyArmours/2", "符煉旅人外衣"),
                (None, "Metadata/Items/BodyArmours/1", "旅人外衣"),
                (None, "Metadata/Items/Gems/2", "歧義一"),
            ], unique=False)

            names = ClientUniqueNames.from_tables(root)

        self.assertEqual(names.names, {"Vow of Naoma": "納歐瑪之誓"})
        self.assertEqual(names.bases["Verified Gem"], "已核對寶石")
        self.assertNotIn("Ambiguous Gem", names.bases)
        self.assertEqual(names.trade_label("Vow of Naoma", "Wayfarer Jacket"), "納歐瑪之誓 旅人外衣")
        self.assertEqual(names.trade_label("Vow of Naoma", "Runemastered Wayfarer Jacket"), "納歐瑪之誓 符煉旅人外衣")

    def test_rejects_unrecognized_table_layout(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "en-Words.datc64").write_bytes(pack("<I", 1) + b"\xbb" * 8)
            with self.assertRaisesRegex(ClientDataError, "expected 64-byte DATC64 rows"):
                ClientUniqueNames.from_tables(root)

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
