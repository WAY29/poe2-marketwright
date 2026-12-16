import asyncio
import unittest
import sys
from pathlib import Path
from unittest.mock import patch

SCRIPT_ROOT = Path(__file__).resolve().parents[1]
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from poe2_scraper import (
    DEFAULT_HEADERS,
    add_required_modifier_links,
    build_async_client,
    filter_modifier_links,
    discover_modifier_links,
    extract_modsview_payload,
    fetch_text,
    flatten_affixes,
    is_missing_modsview,
    page_slug_from_url,
    scrape_page,
)


class BrowserClientTests(unittest.IsolatedAsyncioTestCase):
    @patch("poe2_scraper.fetch_text", return_value="<html><title>Tower Shields</title></html>")
    async def test_shield_catalogues_require_current_modsview(self, _fetch) -> None:
        with self.assertRaisesRegex(ValueError, "Unable to find ModsView"):
            await scrape_page(0, "https://poe2db.tw/us/Tower_Shields", None, asyncio.Semaphore(1), None)
        _fetch.return_value = '<script>new ModsView({"normal":[]})</script>'
        with self.assertRaisesRegex(ValueError, "Empty ModsView"):
            await scrape_page(0, "https://poe2db.tw/us/Targes", None, asyncio.Semaphore(1), None)
        _fetch.return_value = '<script>new ModsView({"normal":[{"Name":"Strong","Level":"1"}]})</script>'
        result = await scrape_page(0, "https://poe2db.tw/us/Crest_Shields", None, asyncio.Semaphore(1), None)
        self.assertEqual(result.summary["page_slug"], "Crest_Shields")
        self.assertEqual(result.affixes[0]["page_slug"], "Crest_Shields")

    @patch("poe2_scraper.AsyncSession")
    def test_builds_a_chrome_impersonating_client(self, async_session: object) -> None:
        build_async_client(4)

        async_session.assert_called_once_with(
            headers=DEFAULT_HEADERS,
            impersonate="chrome",
            max_clients=4,
        )

    async def test_reads_and_checks_curl_cffi_response(self) -> None:
        class Response:
            text = "<html>ok</html>"

            def __init__(self) -> None:
                self.checked = False

            def raise_for_status(self) -> None:
                self.checked = True

        class Client:
            def __init__(self, response: Response) -> None:
                self.response = response

            async def get(self, url: str, allow_redirects: bool, timeout: int) -> Response:
                self.url = url
                self.allow_redirects = allow_redirects
                self.timeout = timeout
                return self.response

        response = Response()
        client = Client(response)
        self.assertEqual(await fetch_text(client, "https://poe2db.tw/us/From_Nothing"), "<html>ok</html>")
        self.assertTrue(response.checked)
        self.assertTrue(client.allow_redirects)
        self.assertEqual(client.timeout, 30)


class ExtractModsViewPayloadTests(unittest.TestCase):
    def test_extracts_embedded_modsview_json(self) -> None:
        html = """
        <html>
          <body>
            <script>
              $(function() {
                new ModsView({
                  "baseitem": {
                    "href": "Amulets",
                    "link_name": "<a href=\\"Amulets\\">Amulets</a>"
                  },
                  "gen": {
                    "1": "Prefix",
                    "2": "Suffix"
                  },
                  "normal": [
                    {
                      "Name": "of the Brute",
                      "Level": "1",
                      "ModGenerationTypeID": "2",
                      "str": "<span class='mod-value'>+(5-8)</span> to Strength",
                      "DropChance": "1000",
                      "ModFamilyList": ["Strength"]
                    }
                  ]
                });
              });
            </script>
          </body>
        </html>
        """

        payload = extract_modsview_payload(html)

        self.assertEqual(payload["baseitem"]["href"], "Amulets")
        self.assertEqual(payload["gen"]["1"], "Prefix")
        self.assertEqual(payload["normal"][0]["Name"], "of the Brute")


class DiscoverModifierLinksTests(unittest.TestCase):
    def test_discovers_relative_and_absolute_modifierscalc_links(self) -> None:
        html = """
        <div class="itemList">
          <a href="/us/Amulets#ModifiersCalc">Amulets</a>
          <a href="Rings#ModifiersCalc">Rings</a>
          <a href="https://poe2db.tw/us/Belts#ModifiersCalc">Belts</a>
          <a href="/us/Modifiers">Modifiers</a>
        </div>
        """

        links = discover_modifier_links(html, "https://poe2db.tw/us/Modifiers")

        self.assertEqual(
            links,
            [
                "https://poe2db.tw/us/Amulets#ModifiersCalc",
                "https://poe2db.tw/us/Rings#ModifiersCalc",
                "https://poe2db.tw/us/Belts#ModifiersCalc",
            ],
        )

    def test_discovers_extra_modsview_pages_without_modifierscalc_anchor(self) -> None:
        html = """
        <div class="itemList">
          <a href="/us/Waystones_low_tier">Waystones(Low)</a>
          <a href="/us/Waystones_mid_tier">Waystones(Mid)</a>
          <a href="/us/Waystones_top_tier">Waystones(Top)</a>
          <a href="/us/Strongbox">Strongbox</a>
          <a href="/us/Relics">Relics</a>
          <a href="/us/Inscribed_Ultimatum">Inscribed Ultimatum</a>
          <a href="/us/Quality">Quality</a>
        </div>
        """

        links = discover_modifier_links(html, "https://poe2db.tw/us/Modifiers")

        self.assertEqual(
            links,
            [
                "https://poe2db.tw/us/Waystones_low_tier",
                "https://poe2db.tw/us/Waystones_mid_tier",
                "https://poe2db.tw/us/Waystones_top_tier",
                "https://poe2db.tw/us/Strongbox",
                "https://poe2db.tw/us/Relics",
                "https://poe2db.tw/us/Inscribed_Ultimatum",
            ],
        )


class FlattenAffixesTests(unittest.TestCase):
    def test_flattens_page_affixes_with_plain_text(self) -> None:
        payload = {
            "baseitem": {
                "href": "Amulets",
                "link_name": '<a class="ItemClasses" href="Amulets">Amulets</a>',
            },
            "opt": {
                "ItemClassesCode": "Amulet",
                "ItemClassesID": 4,
            },
            "gen": {
                "1": "Prefix",
                "2": "Suffix",
            },
            "normal": [
                {
                    "Name": "of the Brute",
                    "Level": "1",
                    "ModGenerationTypeID": "2",
                    "str": "<span class='mod-value'>+(5-8)</span> to <a href='Strength'>Strength</a>",
                    "DropChance": "1000",
                    "Code": "Strength1",
                    "ModFamilyList": ["Strength"],
                    "spawn_no": ["amulet", "default"],
                    "mod_no": [
                        "<span class='badge bg-primary'>Attribute</span>",
                    ],
                }
            ],
            "essence": [],
        }

        affixes = flatten_affixes(
            page_url="https://poe2db.tw/us/Amulets#ModifiersCalc",
            payload=payload,
        )

        self.assertEqual(len(affixes), 1)
        self.assertEqual(affixes[0]["page_slug"], "Amulets")
        self.assertEqual(affixes[0]["item_class_code"], "Amulet")
        self.assertEqual(affixes[0]["affix_group"], "normal")
        self.assertEqual(affixes[0]["generation_type"], "suffix")
        self.assertEqual(affixes[0]["text"], "+(5-8) to Strength")
        self.assertEqual(affixes[0]["tags"], ["Attribute"])

    def test_uses_url_slug_for_split_file_safe_page_slug(self) -> None:
        payload = {
            "baseitem": {
                "href": "Gloves",
                "link_name": '<a class="ItemClasses" href="Gloves">Gloves</a>',
            },
            "opt": {
                "ItemClassesCode": "Gloves",
                "ItemClassesID": 22,
            },
            "gen": {
                "1": "Prefix",
                "2": "Suffix",
            },
            "normal": [
                {
                    "Name": "of the Brute",
                    "Level": "1",
                    "ModGenerationTypeID": "2",
                    "str": "<span class='mod-value'>+(5-8)</span> to Strength",
                    "DropChance": "1000",
                }
            ],
        }

        affixes = flatten_affixes(
            page_url="https://poe2db.tw/us/Gloves_str#ModifiersCalc",
            payload=payload,
        )

        self.assertEqual(affixes[0]["page_slug"], "Gloves_str")


class FilterModifierLinksTests(unittest.TestCase):
    def test_filters_equipment_scope_by_page_slug(self) -> None:
        links = [
            "https://poe2db.tw/us/Claws#ModifiersCalc",
            "https://poe2db.tw/us/Rings#ModifiersCalc",
            "https://poe2db.tw/us/Waystones_low_tier",
            "https://poe2db.tw/us/Life_Flasks#ModifiersCalc",
            "https://poe2db.tw/us/Bucklers#ModifiersCalc",
        ]

        filtered = filter_modifier_links(links, scope="equipment")

        self.assertEqual(
            filtered,
            [
                "https://poe2db.tw/us/Claws#ModifiersCalc",
                "https://poe2db.tw/us/Rings#ModifiersCalc",
                "https://poe2db.tw/us/Bucklers#ModifiersCalc",
            ],
        )


class RequiredModifierLinksTests(unittest.TestCase):
    def test_current_shield_pages_are_required_once_in_both_scopes(self) -> None:
        completed = add_required_modifier_links(["https://poe2db.tw/us/Targes#ModifiersCalc"], "https://poe2db.tw/us/Modifiers")
        for scope in ("all", "equipment"):
            slugs = list(map(page_slug_from_url, filter_modifier_links(completed, scope)))
            for name in ("Tower_Shields", "Targes", "Crest_Shields"):
                self.assertEqual(slugs.count(name), 1)

    def test_appends_jewel_pages_missing_from_the_modifiers_index(self) -> None:
        links = [
            "https://poe2db.tw/us/Amulets#ModifiersCalc",
            "https://poe2db.tw/us/Diamond",
        ]

        completed = add_required_modifier_links(links, "https://poe2db.tw/us/Modifiers")

        self.assertEqual(completed[0], links[0])
        self.assertEqual(completed[1], links[1])
        self.assertIn("https://poe2db.tw/us/Ruby", completed)
        self.assertIn("https://poe2db.tw/us/Time-Lost_Sapphire", completed)
        self.assertEqual(1, sum(1 for link in completed if page_slug_from_url(link) == "Diamond"))

    def test_missing_modsview_is_a_skippable_index_false_positive(self) -> None:
        self.assertTrue(is_missing_modsview(ValueError("Unable to find ModsView payload in page")))
        self.assertFalse(is_missing_modsview(ValueError("Unterminated ModsView JSON payload")))


if __name__ == "__main__":
    unittest.main()
