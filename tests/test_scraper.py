from unittest import TestCase
import os
import shutil
import json

from data.scraper import scrape
from definitions import ROOT_DIR


test_dir = os.path.join(ROOT_DIR, "tests", "temp")
with open(os.path.join(ROOT_DIR, "data", "cards", "cheer_scheme.json")) as f:
    cheer_scheme = json.loads(f.read())
with open(os.path.join(ROOT_DIR, "data", "cards", "holomem_scheme.json")) as f:
    holomem_scheme = json.loads(f.read())
with open(os.path.join(ROOT_DIR, "data", "cards", "oshi_scheme.json")) as f:
    oshi_scheme = json.loads(f.read())
with open(os.path.join(ROOT_DIR, "data", "cards", "support_scheme.json")) as f:
    support_scheme = json.loads(f.read())


def check_scheme(d: dict, scheme: dict) -> bool:
    """
    Checks if d agrees with the scheme.
    :param d: The JSON object (dict) to check the scheme for.
    :param scheme: The correct JSON scheme (dict).
    :return: True if d is consistent with scheme, False otherwise.
    """
    for k in scheme.keys():
        if k in ['en', 'jp']:
            for lang in ['en', 'jp']:
                if lang in d:
                    for kk in scheme[lang].keys():
                        if kk not in d[lang]:
                            return False
                        if type(scheme[lang][kk]) is not type(d[lang][kk]):
                            return False
            continue
        if k not in d:
            return False
        if type(scheme[k]) is not type(d[k]):
            return False
    return True


class WithTeardown(TestCase):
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


class TestOshi(WithTeardown):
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
        self.assertTrue(check_scheme(d, oshi_scheme))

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
        self.assertTrue(check_scheme(d, oshi_scheme))


class TestHolomem(WithTeardown):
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
        self.assertTrue(check_scheme(d, holomem_scheme))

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
        self.assertTrue(check_scheme(d, holomem_scheme))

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
        self.assertTrue(check_scheme(d, holomem_scheme))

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
        self.assertTrue(check_scheme(d, holomem_scheme))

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
        self.assertTrue(check_scheme(d, holomem_scheme))