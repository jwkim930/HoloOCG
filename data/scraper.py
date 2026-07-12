from typing import Literal
import requests
import json
import os
import warnings
from time import sleep
import inspect
import unicodedata

from definitions import ROOT_DIR

from bs4 import BeautifulSoup

EN_ROOT = "https://en.hololive-official-cardgame.com"
JP_ROOT = "https://hololive-official-cardgame.com"


def asciify(text):
    if isinstance(text, str):
        return unicodedata.normalize("NFKC", text)
    return text


def scrape(url: str, mode: Literal['oshi', 'holomem', 'support', 'cheer'], save: str = None):
    """
    Scrape card information and image from the webpage.
    The scraped data are saved as files.

    :param url: The URL of the card page.
    :param mode: The card type to scrape.
    :param save: The directory to save the files in. If set to None (default),
                 It will be saved to the appropriate folders in data.
                 Cannot be None if called outside the file.
    """
    frame = inspect.currentframe().f_back
    if save is None and os.path.abspath(frame.f_code.co_filename) != os.path.abspath(__file__):
        raise ValueError("parameter save must be set if called outside the file")
    if EN_ROOT in url:
        language = "en"
    else:
        language = "jp"

    page = requests.get(url)
    soup = BeautifulSoup(page.content, 'html.parser')

    info = soup.find('div', class_='info').find('dl')

    color_alt_to_name = {
        "白": "white",
        "緑": "green",
        "赤": "red",
        "青": "blue",
        "紫": "purple",
        "黄": "yellow",
        "◇": "neutral",
        "青赤": "blue&red"
    }

    keyword_alt_to_name = {
        "Bloom Effect": "bloom",
        "ブルームエフェクト": "bloom",
        "Collab Effect": "collab",
        "コラボエフェクト": "collab",
        "Gift": "gift",
        "ギフト": "gift"
    }

    support_subtype_to_name = {
        "Fan": 'fan',
        "ファン": 'fan',
        "Event": 'event',
        "イベント": 'event',
        "Tool": 'tool',
        "ツール": 'tool',
        "Mascot": 'mascot',
        "マスコット": 'mascot',
        "Item": 'item',
        "アイテム": 'item',
        "Staff": 'staff',
        "スタッフ": 'staff'
    }

    result = {
        "id": soup.find('p', class_='number').contents[1].text.strip(),
        language: {"name": soup.find('h1', class_='name').text.strip()}
    }

    # card info
    match mode:
        case "oshi":
            if language == "en":
                card_type = "Card Type"
                rarity = "Rarity"
                card_set = "Card Set"
                color = "Color"
            else:
                card_type = "カードタイプ"
                rarity = "レアリティ"
                card_set = "収録商品"
                color = "色"
            for dt in info.find_all('dt'):
                dt_text = dt.text.strip()
                sib = dt.find_next_sibling()
                if dt_text == card_type:
                    assert sib.text.strip() == "Oshi" if language == "en" else "推しホロメン", "incorrect card type"
                    result["type"] = "oshi"
                elif dt_text == rarity:
                    result[language]["rarities"] = sib.text.strip()
                elif dt_text == card_set:
                    result[language]["cardset"] = [s.strip() for s in sib.text.strip().split('\n')]
                elif dt_text == color:
                    result["color"] = color_alt_to_name[sib.find("img").get("alt")]
                elif dt_text == "LIFE":
                    result["life"] = int(sib.text.strip())

            # skill info
            result["skill_powers"] = {}
            result[language]["skills"] = {}

            oshi_skill = soup.find('div', class_='oshi skill')
            if oshi_skill:
                text = str(oshi_skill.contents[1]).strip()
                i = text.index(']')
                if "：" in text:
                    # old standard
                    oshi_power = text[text.index("：") + 1:i]
                else:
                    oshi_power = text[text.index(":") + 1:i]
                if '消費' in oshi_power:
                    # older standard
                    oshi_power = '-' + oshi_power[:-2]
                result["skill_powers"]["oshi"] = int(oshi_power)
                result[language]["skills"]["oshi"] = {}
                i = text.index('<span>')
                j = text.index('</span>')
                result[language]["skills"]["oshi"]["name"] = text[i+6:j]
                result[language]["skills"]["oshi"]["effect"] = text[j+7:-4]

            sp_skill = soup.find('div', class_='sp skill')
            if sp_skill:
                text = str(sp_skill.contents[1]).strip()
                i = text.index(']')
                if "：" in text:
                    # old standard
                    sp_power = text[text.index("：") + 1:i]
                else:
                    sp_power = text[text.index(":") + 1:i]
                if '消費' in sp_power:
                    # older standard
                    sp_power = '-' + sp_power[:-2]
                result["skill_powers"]["sp"] = int(sp_power)
                result[language]["skills"]["sp"] = {}
                i = text.index('<span>')
                j = text.index('</span>')
                result[language]["skills"]["sp"]["name"] = text[i + 6:j]
                result[language]["skills"]["sp"]["effect"] = text[j + 7:-4]

            stage_skill = soup.find('div', class_='stage skill')
            if stage_skill:
                text = str(stage_skill.contents[1]).strip()
                # no holopower required for stage skill
                result[language]["skills"]["stage"] = {}
                i = text.index('<span>')
                j = text.index('</span>')
                result[language]["skills"]["stage"]["name"] = text[i + 6:j]
                result[language]["skills"]["stage"]["effect"] = text[j + 7:-4]
        case "holomem":
            # also has info detail
            info_detail = soup.find('div', class_='info').find('dl', class_="info_Detail")
            if language == "en":
                # under info
                card_type = "Card Type"
                tag = "Tag"
                rarity = "Rarity"
                card_set = "Card Set"
                # under info detail
                color = "Color"
                hp = "HP"
                level = "Bloom Level"
                baton = "Baton Pass"
            else:
                card_type = "カードタイプ"
                tag = "タグ"
                rarity = "レアリティ"
                card_set = "収録商品"
                color = "色"
                hp = "HP"
                level = "Bloomレベル"
                baton = "バトンタッチ"
            for dt in info.find_all('dt'):
                dt_text = dt.text.strip()
                sib = dt.find_next_sibling()
                if dt_text == card_type:
                    if (sib.text.strip() == "holomem" and language == "en") or (sib.text.strip() == "ホロメン" and language == "jp"):
                        result["type"] = "holomem"
                        result["buzz"] = False
                    elif (sib.text.strip() == "Buzz holomem" and language == "en") or (sib.text.strip() == "Buzzホロメン" and language == "jp"):
                        result["type"] = "holomem"
                        result["buzz"] = True
                    else:
                        raise AssertionError(f"incorrect card type: {sib.text.strip()}")
                elif dt_text == tag:
                    result[language]["tags"] = [dd.text[1:] for dd in sib.find_all('a')]
                elif dt_text == rarity:
                    result[language]["rarities"] = sib.text.strip()
                elif dt_text == card_set:
                    result[language]["cardset"] = [s.strip() for s in sib.text.strip().split('\n')]
            for dt in info_detail.find_all('dt'):
                dt_text = dt.text.strip()
                sib = dt.find_next_sibling()
                if dt_text == color:
                    result["color"] = color_alt_to_name[sib.find("img").get("alt")]
                elif dt_text == hp:
                    result["hp"] = int(sib.text.strip())
                elif dt_text == level:
                    result["level"] = sib.text.strip().lower()
                elif dt_text == baton:
                    result["baton"] = {}
                    for colors in sib.find_all('img'):
                        c = color_alt_to_name[colors.get('alt')]
                        if c in result["baton"]:
                            result["baton"][c] += 1
                        else:
                            result["baton"][c] = 1

            # keyword info
            keyword_infos = soup.find_all('div', class_="keyword")
            result[language]["keywords"] = []
            if keyword_infos:
                for keyword_info in keyword_infos:
                    keyword = keyword_info.find_all('p')[1]
                    result[language]["keywords"].append({
                        "type": keyword_alt_to_name[keyword.find('img').get('alt')],
                        "name": keyword.find('span').text.strip(),
                        "effect": keyword.text.split('\n')[1].strip()
                    })
            # arts info
            arts_infos = soup.find_all('div', class_="sp arts")
            result["arts"] = []
            result[language]["arts"] = []
            if arts_infos:
                for arts_info in arts_infos:
                    arts_text = arts_info.find_all('p')[1].text.strip()
                    cost = {}
                    for color in arts_info.find('span').find_all('img'):
                        if color.get('alt') not in color_alt_to_name:
                            continue
                        c = color_alt_to_name[color.get('alt')]
                        if c not in cost:
                            cost[c] = 1
                        else:
                            cost[c] += 1
                    arts_text_elems = arts_text.split('\n')[0].split('　')
                    arts_name, damage = '　'.join(arts_text_elems[:-1]), arts_text_elems[-1]
                    bonus_damage = damage[-1] == '+'
                    if bonus_damage:
                        damage = damage[:-1]
                    tokkou_info = soup.find("span", class_="tokkou").find('img')
                    tokkou_dict = {}
                    if tokkou_info:
                        tc, td = tokkou_info.get('alt').split('+')
                        tokkou_dict["color"] = color_alt_to_name[tc]
                        tokkou_dict["damage"] = int(td)

                    result["arts"].append({
                        "cost": cost,
                        "damage": int(damage),
                        "tokkou": tokkou_dict,
                        "bonus": bonus_damage
                    })
                    result[language]["arts"].append({
                        "name": arts_name,
                        "effect": arts_text.split('\n')[1].strip() if '\n' in arts_text else ""
                    })
            # extra info
            extra_info = soup.find('div', class_="extra")
            result[language]["extra"] = ""
            if extra_info:
                result[language]["extra"] = extra_info.find_all('p')[1].text.strip()
        case "support":
            if language == "en":
                card_type = "Card Type"
                rarity = "Rarity"
                card_set = "Card Set"
                ability = "Ability Text"
            else:
                card_type = "カードタイプ"
                rarity = "レアリティ"
                card_set = "収録商品"
                ability = "能力テキスト"
            for dt in info.find_all('dt'):
                dt_text = dt.text.strip()
                sib = dt.find_next_sibling()
                if dt_text == card_type:
                    tp = sib.text.strip()
                    assert '・' in tp, "incorrect card type"
                    tp = tp.split('・')
                    assert len(tp) in {2, 3}, "unrecognizable support type"
                    t = tp[0].strip()
                    st = tp[1].strip()
                    if len(tp) == 3 and tp[2].strip() == 'LIMITED':
                        result['limited'] = True
                    else:
                        result['limited'] = False
                    assert t == "Support" if language == "en" else "サポート", "incorrect card type"
                    assert st in support_subtype_to_name, f"invalid support card subtype: {st}"
                    result['type'] = 'support'
                    result['subtype'] = support_subtype_to_name[st]
                elif dt_text == rarity:
                    result[language]["rarities"] = sib.text.strip()
                elif dt_text == card_set:
                    result[language]["cardset"] = [s.strip() for s in sib.text.strip().split('\n')]
                elif dt_text == ability:
                    txt = sib.text.strip()
                    if "LIMITED" in txt:
                        txt = txt[:txt.index("LIMITED")].rstrip()
                    result[language]["effect"] = txt
        case "cheer":
            if language == "en":
                card_type = "Card Type"
                rarity = "Rarity"
                card_set = "Card Set"
                ability = "Ability Text"
                color = "Color"
            else:
                card_type = "カードタイプ"
                rarity = "レアリティ"
                card_set = "収録商品"
                ability = "能力テキスト"
                color = "色"
            for dt in info.find_all('dt'):
                dt_text = dt.text.strip()
                sib = dt.find_next_sibling()
                if dt_text == card_type:
                    assert sib.text.strip() == "Cheer" if language == "en" else "エール", "incorrect card type"
                    result['type'] = 'cheer'
                elif dt_text == rarity:
                    result[language]["rarities"] = sib.text.strip()
                elif dt_text == card_set:
                    result[language]["cardset"] = [s.strip() for s in sib.text.strip().split('\n')]
                elif dt_text == ability:
                    result[language]["effect"] = sib.text.strip()
                elif dt_text == color:
                    result["color"] = color_alt_to_name[sib.find("img").get("alt")]

    # reformat rarities
    result[language]["rarities"] = [result[language]["rarities"]] * len(result[language]["cardset"])

    # extract and save card image
    img_url = (EN_ROOT if language == "en" else JP_ROOT) + soup.find('div', class_='img w100').find('img').get(
        'src').strip()
    img = requests.get(img_url).content
    img_filename = img_url.split('/')[-1]
    if not save:
        # add to appropriate directories
        img_filename = os.path.join(ROOT_DIR, "data", "card_images", language, img_filename)
    else:
        img_filename = os.path.join(save, img_filename)
    if os.path.isfile(img_filename):
        with open(img_filename, "r+b") as f:
            if f.read() != img:
                warnings.warn(f"the file {img_filename} already exists")
                response = input("Override? (Y/N)").lower()
                if response == 'y':
                    f.seek(0)
                    f.truncate()
                    f.write(img)
                    print(f"card image overridden to {os.path.abspath(img_filename)}")
                else:
                    print("card image not saved")
            else:
                print("same image already exists")
    else:
        with open(img_filename, "wb") as f:
            f.write(img)
            print(f"card image saved to {os.path.abspath(img_filename)}")

    # save data
    filename = f"{result["id"]}.json"
    if save is None:
        # add to appropriate directories
        match result["type"]:
            case "oshi":
                filename = os.path.join("cards", "oshi", filename)
            case "holomem":
                filename = os.path.join("cards", result["level"], filename)
            case "support":
                filename = os.path.join("cards", "support", filename)
            case "cheer":
                filename = os.path.join("cards", "cheer", filename)
    else:
        filename = os.path.join(save, filename)

    # add image path
    if not save or os.path.commonprefix([os.path.abspath(save), ROOT_DIR]):
        # leave only the relative project path for image
        img_filename = os.path.relpath(os.path.abspath(img_filename), ROOT_DIR)
    result[language]["images"] = [img_filename] * len(result[language]["cardset"])

    # reformat cardset for promotion cards
    for i in range(len(result[language]["rarities"])):
        if result[language]["rarities"][i] == "P":
            img_name = os.path.split(result[language]["images"][i])[-1].replace('_', ' ').strip()
            suffix = ' '.join(img_name.split()[1:]).strip()
            suffix = suffix[:suffix.rfind('.')]
            result[language]["cardset"][i] += f" {suffix}"

    if not os.path.isfile(filename):
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(json.dumps(result, indent=2, ensure_ascii=False))
            print(f"result saved to {os.path.abspath(filename)}")
    else:
        with open(filename, 'r+', encoding='utf-8') as f:
            old_result = json.loads(f.read())
            # check common values
            if mode == 'oshi':
                common_values = ["id", "skill_powers", "type", "color", "life"]
            elif mode == 'holomem':
                common_values = ["id", "type", "color", "buzz", "hp", "level", "baton", "arts"]
            elif mode == 'support':
                common_values = ["id", "type", "subtype", "limited"]
            elif mode == 'cheer':
                common_values = ["id", "type", "color"]
            for k in common_values:
                assert asciify(result[k]) == asciify(old_result[k]), f"data with key {k} have different value"
            if language not in old_result:
                old_result[language] = result[language]
                # save result
                f.seek(0)
                f.truncate()
                f.write(json.dumps(old_result, indent=2, ensure_ascii=False))
                print(f"language data {language} added")
            else:
                # check mandatory value
                print(f"language data {language} already exists: update rarities, cardsets, and images")
                assert asciify(result[language]["name"]) == asciify(old_result[language]["name"]), "data with key name have different value"
                match result["type"]:
                    case "oshi":
                        assert asciify(result[language]["skills"]) == asciify(old_result[language]["skills"]), "data with key skills have different value"
                    case "holomem":
                        for k in ["tags", "keywords", "arts", "extra"]:
                            assert asciify(result[language][k]) == asciify(old_result[language][k]), f"data with key {k} have different value"
                    case "support" | "cheer":
                        # ignore whitespace for checks
                        assert asciify("".join(result[language]["effect"].split())) == asciify("".join(old_result[language]["effect"].split())), "data with key effect have different value"
                # check for duplicates
                i = 0
                while i < len(result[language]["rarities"]):
                    r = result[language]["rarities"][i]
                    c = result[language]["cardset"][i]
                    im = result[language]["images"][i]
                    for j in range(len(old_result[language]["rarities"])):
                        olr = old_result[language]["rarities"][j]
                        olc = old_result[language]["cardset"][j]
                        olim = old_result[language]["images"][j]
                        if r == olr and c == olc and im == olim:
                            # duplicate entry, do not add
                            result[language]["rarities"].pop(i)
                            result[language]["cardset"].pop(i)
                            result[language]["images"].pop(i)
                            # adjust index for looping
                            i -= 1
                            break
                    i += 1
                # add remaining ones
                if not result[language]["rarities"]:
                    print("no new language data added")
                else:
                    old_result[language]["rarities"].extend(result[language]["rarities"])
                    old_result[language]["cardset"].extend(result[language]["cardset"])
                    old_result[language]["images"].extend(result[language]["images"])
                    # save result
                    f.seek(0)
                    f.truncate()
                    f.write(json.dumps(old_result, indent=2, ensure_ascii=False))
                    print(f"{len(result[language]["rarities"])} new language data added")

    sleep(0.5)  # to reduce server load

def scrape_from_list(url: str, mode: Literal['oshi', 'holomem', 'support', 'cheer'], save: str = None, from_file: str = None):
    """
    Scrape card information and image from a search result.
    The scraped data are saved as files.
    The cards in the search result MUST contain ONLY ONE card type,
    it will crash midway otherwise.
    It seems that only the first 15 cards are retrieved,
    so keep the list length modest.
    It seems like some EN pages have typos, so collect JP data first.

    :param url: The URL of the search result.
    :param mode: The card type to scrape for.
    :param save: The directory to save the files in. If set to None (default),
                 It will be saved to the appropriate folders in data.
                 Cannot be None if called outside the file.
    :param from_file: If set to a file path, url is ignored and the list is loaded
                      from an HTML file instead. Use if it's impossible to make
                      a list that's short enough.
    """
    if from_file is None:
        page = requests.get(url).content
    else:
        with open(from_file, 'r', encoding='utf-8') as f:
            page = f.read()
    soup = BeautifulSoup(page, 'html.parser')
    assert soup.find('div', class_='info') is None, "the url is probably for a card, not a search result"
    card_list = soup.find('ul', class_="cardlist-Result_List cardlist-Result_List_Gallery")
    assert card_list is not None, "no card found in the search result"
    print(f"{len(card_list.find_all('li'))} cards found")
    for li in card_list.find_all('li'):
        card_url = li.find('a').get('href')
        if EN_ROOT in url:
            card_url = EN_ROOT + card_url
        else:
            card_url = JP_ROOT + card_url
        scrape(card_url, mode, save)


if __name__ == "__main__":
    for dirname in ["en", "jp"]:
        path = os.path.join("card_images", dirname)
        if not os.path.isdir(path):
            os.makedirs(path)
    for dirname in ["1st", "2nd", "cheer", "debut", "oshi", "spot", "support"]:
        path = os.path.join("cards", dirname)
        if not os.path.isdir(path):
            os.makedirs(path)
    link = "https://hololive-official-cardgame.com/cardlist/?id=2032&%2Fcardlist%2Fcardsearch_ex=&keyword=&attribute%5B0%5D=all&expansion_name=&card_kind%5B0%5D=all&rare%5B0%5D=P&bloom_level%5B0%5D=all&view=image"
    test_directory = os.getcwd()
    scrape(link, "holomem")
    # scrape_from_list(link, "cheer")
