import requests
import json
import os
import warnings

from bs4 import BeautifulSoup

link = "https://en.hololive-official-cardgame.com/cardlist/?id=580&keyword=&attribute%5B0%5D=all&expansion_name=hBP03&card_kind%5B0%5D=all&rare%5B0%5D=all&bloom_level%5B0%5D=all&parallel%5B0%5D=all&view=image"
mode = "oshi"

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
                result["type"] = sib.text.strip()
                assert result["type"] == "Oshi", "incorrect en type"
            elif dt_text == rarity:
                result[language]["rarities"] = sib.text.strip()
            elif dt_text == card_set:
                result[language]["cardset"] = [s.strip() for s in sib.text.strip().split('\n')]
            elif dt_text == color:
                result["color"] = color_alt_to_name[sib.find("img").get("alt")]
            elif dt_text == "LIFE":
                result["life"] = sib.text.strip()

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

print(json.dumps(result, indent=2))

# extract and save card image
img_url = (EN_ROOT if language == "en" else JP_ROOT) + soup.find('div', class_='img w100').find('img').get('src').strip()
filename = f"{result["id"]}.{img_url.split('.')[-1]}"
if os.path.isfile(filename):
    warnings.warn(f"the file {filename} already exists; this is overridden with the new image")
with open(filename, "wb") as f:
    f.write(requests.get(img_url).content)
print(f"card image saved to {os.path.abspath(filename)}")