class Player:
    def __init__(self, lang: str):
        lang = lang.upper()
        if lang not in ["EN", "JP"]:
            raise ValueError("invalid language: " + lang)
        self.lang = lang