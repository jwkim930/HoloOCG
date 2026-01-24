import requests
import json
import os
import warnings

from bs4 import BeautifulSoup

link = "https://hololive-official-cardgame.com/cardlist/?id=565&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=all&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
mode = "oshi"   # one of oshi, holomem, support, cheer
test = False

EN_ROOT = "https://en.hololive-official-cardgame.com"
JP_ROOT = "https://hololive-official-cardgame.com"
if EN_ROOT in link:
    language = "en"
else:
    language = "jp"

page = requests.get(link)
soup = BeautifulSoup(page.content, 'html.parser')

info = soup.find('div', class_='info').find('dl')
oshi_skill = soup.find('div', class_='oshi skill')
sp_skill = soup.find('div', class_='sp skill')

color_alt_to_name = {
    "白": "white",
    "緑": "green",
    "赤": "red",
    "青": "blue",
    "紫": "purple",
    "黄": "yellow",
    "◇": "neutral"
}

result = {
    "id": soup.find('p', class_='number').contents[1].text.strip(),
    "skill_powers": {},
    language: {"name": soup.find('h1', class_='name').text.strip()}
}

match mode:
    case "oshi":
        # card info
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
                assert sib.text.strip().lower() == "oshi" if language == "en" else "推しホロメン", "incorrect card type"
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
        text = oshi_skill.contents[1].text.strip()
        i = text.index(']')
        j = text.index('[', i)
        result["skill_powers"]["oshi"] = int(text[text.index("：")+1:i])
        result[language]["skills"] = {}
        result[language]["skills"]["oshi"] = {}
        result[language]["skills"]["oshi"]["name"] = text[i+1:j]
        result[language]["skills"]["oshi"]["effect"] = text[j:]

        text = sp_skill.contents[1].text.strip()
        i = text.index(']')
        j = text.index('[', i)
        result["skill_powers"]["sp"] = int(text[text.index("：") + 1:i])
        result[language]["skills"]["sp"] = {}
        result[language]["skills"]["sp"]["name"] = text[i + 1:j]
        result[language]["skills"]["sp"]["effect"] = text[j:]
    case "holomem":
        pass
    case "support":
        pass
    case "cheer":
        pass

# reformat rarities
result[language]["rarities"] = [result[language]["rarities"]] * len(result[language]["cardset"])

# save data
filename = f"{result["id"]}.json"
if not test:
    # add to appropriate directories
    match result["type"]:
        case "oshi":
            filename = os.path.join("cards", "oshi", filename)
        case "holomem":
            filename = os.path.join("cards", result["level"], filename)
        case "support":
            filename = os.path.join("cards", "support", filename)
        case "cheer":
            filename = os.path.join("card", "cheer", filename)

if not os.path.isfile(filename):
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"result saved to {os.path.abspath(filename)}")
else:
    with open(filename, 'r+', encoding='utf-8') as f:
        old_result = json.loads(f.read())
        # check common values
        for k in ["id", "skill_powers", "type", "color", "life"]:
            assert result[k] == old_result[k], f"data with key {k} have different value"
        if language not in old_result:
            old_result[language] = result[language]
            # save result
            f.seek(0)
            f.truncate()
            f.write(json.dumps(old_result, indent=2, ensure_ascii=False))
            print(f"language data {language} added")
        else:
            # check mandatory value
            print(f"language data {language} already exists: update rarities and cardsets")
            assert result[language]["name"] == old_result[language]["name"], "data with key name have different value"
            match result["type"]:
                case "oshi":
                    assert result[language]["skills"] == old_result[language]["skills"], "data with key skills have different value"
                case "holomem":
                    for k in ["tags", "keywords", "arts", "extra"]:
                        assert result[k] == old_result[k], f"data with key {k} have different value"
                case "support" | "cheer":
                    assert result[language]["effect"] == old_result[language]["effect"], "data with key effect have different value"
            # check for duplicates
            i = 0
            while i < len(result[language]["rarities"]):
                r = result[language]["rarities"][i]
                c = result[language]["cardset"][i]
                for j in range(len(old_result[language]["rarities"])):
                    olr = old_result[language]["rarities"][j]
                    olc = old_result[language]["cardset"][j]
                    if r == olr and c == olc:
                        # duplicate entry, do not add
                        result[language]["rarities"].pop(i)
                        result[language]["cardset"].pop(i)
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
                # save result
                f.seek(0)
                f.truncate()
                f.write(json.dumps(old_result, indent=2, ensure_ascii=False))
                print(f"{len(result[language]["rarities"])} new language data added")

# extract and save card image
img_url = (EN_ROOT if language == "en" else JP_ROOT) + soup.find('div', class_='img w100').find('img').get('src').strip()
img = requests.get(img_url).content
filename = img_url.split('/')[-1]
if not test:
    # add to appropriate directories
    filename = os.path.join("card_images", language, filename)
if os.path.isfile(filename):
    with open(filename, "r+b") as f:
        if f.read() != img:
            warnings.warn(f"the file {filename} already exists")
            response = input("Override? (Y/N)").lower()
            if response == 'y':
                f.seek(0)
                f.truncate()
                f.write(img)
                print(f"card image overridden to {os.path.abspath(filename)}")
            else:
                print("card image not saved")
        else:
            print("same image already exists")
else:
    with open(filename, "wb") as f:
        f.write(img)
        print(f"card image saved to {os.path.abspath(filename)}")
