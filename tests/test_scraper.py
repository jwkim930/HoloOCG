from unittest import TestCase
import os
import shutil
import json

from data.scraper import scrape, scrape_from_list
from definitions import ROOT_DIR
from typing import Any


test_dir = os.path.join(ROOT_DIR, "tests", "temp")
with open(os.path.join(ROOT_DIR, "data", "cards", "cheer_scheme.json")) as f:
    cheer_scheme = json.loads(f.read())
with open(os.path.join(ROOT_DIR, "data", "cards", "holomem_scheme.json")) as f:
    holomem_scheme = json.loads(f.read())
with open(os.path.join(ROOT_DIR, "data", "cards", "oshi_scheme.json")) as f:
    oshi_scheme = json.loads(f.read())
with open(os.path.join(ROOT_DIR, "data", "cards", "support_scheme.json")) as f:
    support_scheme = json.loads(f.read())


def check_scheme(d: dict, scheme: dict) -> tuple[bool, str]:
    """
    Checks if d agrees with the scheme.

    :param d: The JSON object (dict) to check the scheme for.
    :param scheme: The correct JSON scheme (dict).
    :return: (is_valid, error_message) - True with empty string if valid,
             False with error description otherwise.
    """

    def check_value(data_value: Any, schema_value: Any, path: str = "") -> tuple[bool, str]:
        """
        Recursively check if data_value matches schema_value.

        :param data_value: The actual value from the data
        :param schema_value: The expected schema pattern
        :param path: Current path for error messages
        :return: (is_valid, error_message)
        """

        def parse_literal(schema_value: str) -> list[str] | None:
            """
            If schema_value is a string containing '|', parse it as a set of allowed literals.
            Returns None if it's not a literal pattern.
            """
            if isinstance(schema_value, str) and '|' in schema_value:
                return schema_value.split('|')
            return None

        # handle literal strings with "|" (e.g., "white|green|red")
        if isinstance(schema_value, str):
            literals = parse_literal(schema_value)
            if literals is not None:
                if data_value not in literals:
                    return False, f"{path}: value '{data_value}' not in allowed literals {literals}"
                return True, ""
            # regular string, just check type
            if not isinstance(data_value, str):
                return False, f"{path}: expected string, got {type(data_value).__name__}"
            return True, ""

        # handle booleans
        if isinstance(schema_value, bool):
            if not isinstance(data_value, bool):
                return False, f"{path}: expected bool, got {type(data_value).__name__}"
            return True, ""

        # handle numbers
        if isinstance(schema_value, (int, float)):
            if not isinstance(data_value, (int, float)) or isinstance(data_value, bool):
                return False, f"{path}: expected number, got {type(data_value).__name__}"
            return True, ""

        # handle dicts
        if isinstance(schema_value, dict):
            if not isinstance(data_value, dict):
                return False, f"{path}: expected dict, got {type(data_value).__name__}"
            for key, sub_schema in schema_value.items():
                if key not in data_value:
                    if 'neutral' in schema_value:
                        # value should be colors, check possible values
                        for k in data_value.keys():
                            if k not in schema_value:
                                return False, f"{path}: invalid color {k}"
                    else:
                        return False, f"{path}: missing required key '{key}'"
                elif key == "tokkou" and not data_value["tokkou"]:
                    # the content can be empty, ignore schema
                    continue
                else:
                    sub_path = f"{path}.{key}" if path else key
                    valid, error = check_value(data_value[key], sub_schema, sub_path)
                    if not valid:
                        return False, error
            return True, ""

        # handle lists
        if isinstance(schema_value, list):
            if not isinstance(data_value, list):
                return False, f"{path}: expected list, got {type(data_value).__name__}"

            if len(schema_value) == 0:
                return True, ""

            # first element is the pattern
            element_schema = schema_value[0]
            for i, element in enumerate(data_value):
                sub_path = f"{path}[{i}]"
                valid, error = check_value(element, element_schema, sub_path)
                if not valid:
                    return False, error
            return True, ""

        # handle None
        if schema_value is None:
            if data_value is not None:
                return False, f"{path}: expected None, got {type(data_value).__name__}"
            return True, ""

        return True, ""

    errors = []

    for key, schema_value in scheme.items():
        if key == 'jp':
            continue
        if key == 'en':
            # use 'en' schema for both languages
            en_schema = scheme['en']
            for lang in ['en', 'jp']:
                if lang not in d:
                    continue
                if not isinstance(d[lang], dict):
                    errors.append(f"{lang}: expected dict, got {type(d[lang]).__name__}")
                    continue

                for lang_key, lang_schema_value in en_schema.items():
                    if lang_key not in d[lang]:
                        errors.append(f"{lang}.{lang_key}: missing required key")
                        continue
                    valid, error = check_value(d[lang][lang_key], lang_schema_value, f"{lang}.{lang_key}")
                    if not valid:
                        errors.append(error)
            continue

        # regular key checking
        if key not in d:
            errors.append(f"{key}: missing required key")
            continue

        valid, error = check_value(d[key], schema_value, key)
        if not valid:
            errors.append(error)

    # check for extra keys
    for key in d.keys():
        if key not in scheme:
            errors.append(f"{key}: unexpected key not in schema")

    if errors:
        return False, "; ".join(errors)
    return True, ""


class MyTestCase(TestCase):
    def tearDown(self):
        # empty temp
        for item in os.listdir(test_dir):
            path = os.path.join(test_dir, item)
            if os.path.isfile(path):
                os.remove(path)
                pass
            elif os.path.isdir(path):
                shutil.rmtree(path)
        super().tearDown()

    def assertScheme(self, obj: dict, scheme: dict):
        result, msg = check_scheme(obj, scheme)
        self.assertTrue(result, msg)


class TestOshi(MyTestCase):
    def test_simple(self):
        """
        EN, LIFE 5, white
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=580&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=Oshi&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'oshi', test_dir)
        cardname = os.path.join(test_dir, "hBP03-001.json")
        imagename = os.path.join(test_dir, "EN_hBP03-001_OSR.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, oshi_scheme)

    def test_simple_jp(self):
        """
        JP, LIFE 6, yellow
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=570&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=%E6%8E%A8%E3%81%97%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'oshi', test_dir)
        cardname = os.path.join(test_dir, "hBP03-006.json")
        imagename = os.path.join(test_dir, "hBP03-006_OSR.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, oshi_scheme)

    def test_compound(self):
        """
        Add different rarities.
        EN, LIFE 5, purple.
        """
        # OSR
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=584&keyword=hBP03-005&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Oshi&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'oshi', test_dir)
        cardname = os.path.join(test_dir, "hBP03-005.json")
        imagename = os.path.join(test_dir, "EN_hBP03-005_OSR.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, oshi_scheme)
        # OUR
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=702&keyword=hBP03-005&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Oshi&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'oshi', test_dir)
        imagename = os.path.join(test_dir, "EN_hBP03-005_OUR.png")
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, oshi_scheme)
        # SEC
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=703&keyword=hBP03-005&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Oshi&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'oshi', test_dir)
        imagename = os.path.join(test_dir, "EN_hBP03-005_SEC.png")
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, oshi_scheme)

    def test_languages(self):
        """
        Test adding both EN and JP.
        LIFE 6, blue, OSR.
        """
        # jp
        url = "https://hololive-official-cardgame.com/cardlist/?id=271&keyword=hBP02-004&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=all&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'oshi', test_dir)
        cardname = os.path.join(test_dir, "hBP02-004.json")
        imagename = os.path.join(test_dir, "hBP02-004_OSR.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertTrue("jp" in d)
        self.assertFalse("en" in d)
        self.assertScheme(d, oshi_scheme)
        # en
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=304&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=notmix&expansion_name=&card_kind%5B0%5D=Oshi&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'oshi', test_dir)
        cardname = os.path.join(test_dir, "hBP02-004.json")
        imagename = os.path.join(test_dir, "EN_hBP02-004_OSR.png")
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertTrue("jp" in d)
        self.assertTrue("en" in d)
        self.assertScheme(d, oshi_scheme)

    def test_from_list(self):
        """
        JP, 3 cards from search result
        """
        url = "https://hololive-official-cardgame.com/cardlist/cardsearch/?keyword=&attribute%5B%5D=%E8%B5%A4&expansion_name=hBP03&card_kind%5B%5D=%E6%8E%A8%E3%81%97%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&rare%5B%5D=all&bloom_level%5B%5D=all&parallel%5B%5D=all"
        scrape_from_list(url, 'oshi', test_dir)
        cardname = os.path.join(test_dir, "hBP03-003.json")
        imagename_1 = os.path.join(test_dir, "hBP03-003_OSR.png")
        imagename_2 = os.path.join(test_dir, "hBP03-003_OUR.png")
        imagename_3 = os.path.join(test_dir, "hBP03-003_SEC.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename_1))
        self.assertTrue(os.path.isfile(imagename_2))
        self.assertTrue(os.path.isfile(imagename_3))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertTrue("jp" in d)
        self.assertScheme(d, oshi_scheme)


class TestHolomem(MyTestCase):
    def test_simple(self):
        """
        JP, one skill with no text, no extra
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=596&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&card_kind%5B1%5D=Buzz%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'holomem', test_dir)
        cardname = os.path.join(test_dir, "hBP03-032.json")
        imagename = os.path.join(test_dir, "hBP03-032_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, holomem_scheme)

    def test_two_skills(self):
        """
        EN, two skills with no text, no extra
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=590&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=holomem&card_kind%5B1%5D=Buzz+holomem&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'holomem', test_dir)
        cardname = os.path.join(test_dir, "hBP03-011.json")
        imagename = os.path.join(test_dir, "EN_hBP03-011_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, holomem_scheme)

    def test_debut_skilltext(self):
        """
        JP, one skill with text, with extra (debut)
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=573&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&card_kind%5B1%5D=Buzz%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'holomem', test_dir)
        cardname = os.path.join(test_dir, "hBP03-009.json")
        imagename = os.path.join(test_dir, "hBP03-009_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, holomem_scheme)

    def test_keyword(self):
        """
        EN, one skill with no text, no extra, with keyword (collab)
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=589&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=holomem&card_kind%5B1%5D=Buzz+holomem&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'holomem', test_dir)
        cardname = os.path.join(test_dir, "hBP03-010.json")
        imagename = os.path.join(test_dir, "EN_hBP03-010_U.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, holomem_scheme)

    def test_tokkou(self):
        """
        JP, one skill with text and tokkou, no extra, with keyword (gift)
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=594&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&card_kind%5B1%5D=Buzz%E3%83%9B%E3%83%AD%E3%83%A1%E3%83%B3&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'holomem', test_dir)
        cardname = os.path.join(test_dir, "hBP03-030.json")
        imagename = os.path.join(test_dir, "hBP03-030_RR.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, holomem_scheme)

    def test_buzz(self):
        """
        EN, one skill with text, extra (buzz), with keyword (collab)
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=723&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Buzz+holomem&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'holomem', test_dir)
        cardname = os.path.join(test_dir, "hBP03-023.json")
        imagename = os.path.join(test_dir, "EN_hBP03-023_SR.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, holomem_scheme)


class TestSupport(MyTestCase):
    def test_event(self):
        """
        EN, event, not limited
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=666&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Support&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'support', test_dir)
        cardname = os.path.join(test_dir, "hBP03-087.json")
        imagename = os.path.join(test_dir, "EN_hBP03-087_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, support_scheme)

    def test_fan(self):
        """
        JP, fan, not limited
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=1581&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=%E3%82%B5%E3%83%9D%E3%83%BC%E3%83%88&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'support', test_dir)
        cardname = os.path.join(test_dir, "hBP06-104.json")
        imagename = os.path.join(test_dir, "hBP06-104_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, support_scheme)

    def test_tool(self):
        """
        EN, tool, not limited
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=845&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Support&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'support', test_dir)
        cardname = os.path.join(test_dir, "hSD06-011.json")
        imagename = os.path.join(test_dir, "EN_hSD06-011_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, support_scheme)

    def test_mascot(self):
        """
        JP, mascot, not limited
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=1578&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=%E3%82%B5%E3%83%9D%E3%83%BC%E3%83%88&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'support', test_dir)
        cardname = os.path.join(test_dir, "hBP06-101.json")
        imagename = os.path.join(test_dir, "hBP06-101_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, support_scheme)

    def test_item(self):
        """
        EN, item, not limited
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=18&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Support&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'support', test_dir)
        cardname = os.path.join(test_dir, "hBP01-104.json")
        imagename = os.path.join(test_dir, "EN_hBP01-104_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, support_scheme)

    def test_staff(self):
        """
        JP, staff, limited
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=1145&keyword=%E3%82%B9%E3%82%BF%E3%83%83%E3%83%95&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=%E3%82%B5%E3%83%9D%E3%83%BC%E3%83%88&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'support', test_dir)
        cardname = os.path.join(test_dir, "hSD01-016.json")
        imagename = os.path.join(test_dir, "hSD01-016_02_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, support_scheme)


class TestCheer(MyTestCase):
    def test_simple(self):
        """
        JP, basic cheer
        """
        url = "https://hololive-official-cardgame.com/cardlist/?id=169&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=%E3%82%A8%E3%83%BC%E3%83%AB&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'cheer', test_dir)
        cardname = os.path.join(test_dir, "hY02-001.json")
        imagename = os.path.join(test_dir, "hY02-001_C.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, cheer_scheme)

    def test_promotion(self):
        """
        EN, promo card (no text on image)
        """
        url = "https://en.hololive-official-cardgame.com/cardlist/?id=289&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=Cheer&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
        scrape(url, 'cheer', test_dir)
        cardname = os.path.join(test_dir, "hY01-008.json")
        imagename = os.path.join(test_dir, "EN_hY01-008_P.png")
        self.assertTrue(os.path.isfile(cardname))
        self.assertTrue(os.path.isfile(imagename))
        with open(cardname, 'r', encoding='utf-8') as f:
            d = json.loads(f.read())
        self.assertScheme(d, cheer_scheme)
