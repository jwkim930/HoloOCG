# HoloOCG

A virtual tabletop for **Hololive Official Card Game** (hololive OCG). Play the card game on your PC with a friend over LAN, or practice solo with both sides on one device.

This is not a full rules engine -- it's a digital table where you freely move cards, draw, shuffle, and manage the board yourself, with convenience features like automatic LIFE setup, damage tracking, and turn management.

## Requirements

- **Python 3.10+**
- **Meiryo** font installed (bundled with Windows; on other OSes, install it manually for Japanese text support)

## Setup

1. Clone or download the repository.

2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

3. **Card data and images** are not included in the repository to avoid redistributing copyrighted materials (e.g. card images). Configure and run the scraper to download them from the official card list:
   ```
   python data/scraper.py
   ```
   This will populate `data/cards/` with card JSON files and `data/card_images/` with card art. Please refer to the [scraper tutorial section](#how-to-use-scraper.py).

## Running the Game

After setting `test_mode` parameter in engine (`True` means local mode, `False` means LAN multiplayer), run `main.py`.

```
python main.py
```

The main menu has four options:

| Button | Description |
|--------|-------------|
| **Start Game** | Start a game. In local mode (`test_mode=True` in `main.py`), you pick decks for both sides. In network mode (default), you'll be taken to the connection screen to host or join. |
| **Build Deck** | Open the deck builder to create and save decks. |
| **Language** | Toggle between English and Japanese. |
| **Exit** | Close the application. |

### LAN Multiplayer

With `test_mode=False` (the default), clicking **Start Game** opens the connection screen:

1. **Host Game** -- starts a lobby and displays your IP address and port. Share these with your opponent.
2. **Join Game** -- enter the host's IP address and click **Connect**.

Once connected, both players select their decks and ready up. The host goes first.

Both players must have the same card data files. If one side is missing card data that the other player's deck uses, a warning will be shown.

## How to Play

This app gives you a virtual table -- you are responsible for following the game rules yourself.

### Game Start
After deck selection, the board is set up automatically:
- Oshi card is placed on the Oshi zone
- Main deck and cheer deck are shuffled
- LIFE cards are dealt face-down from the cheer deck (count is determined by your oshi card)

From there, draw cards, place holomems, and play as you would with physical cards.

### Controls

**Left-click** a card or pile to select it. **Left-click again** on a selected card to open its context menu with available actions.

Common context menu actions:

| Action | Description                                                         |
|--------|---------------------------------------------------------------------|
| Draw 1 / Draw N | Draw cards from the main deck to hand                               |
| Place Face Up/Down | Place a holomem from hand to a stage position                       |
| Bloom | Bloom a holomem on top of another on stage                          |
| To Deck / To Deck Bottom | Return a card to the top or bottom of the deck                      |
| All to Deck | Return all hand cards to the deck                                   |
| To Archive | Send a card to the archive                                          |
| To Hand | Return a card from archive to hand                                  |
| Use | Play a support card from hand                                       |
| Show | Select cards from your hand to reveal to your opponent              |
| Attach | Send a cheer or support card from the board to a holomem            |
| Damage / Reset HP | Track damage on a holomem; the Damage button adds the damage amount |
| Rest / Wake | Toggle a holomem's resting state                                    |
| Flip | Flip a card face-up or face-down                                    |
| Move | Move a holomem to a different stage position                        |
| Peek Top | Look at the top card(s) of a deck                                   |
| Shuffle | Shuffle a deck                                                      |

**End Turn** and **Die Toss** buttons are on the board.

## Tips

* For card effects requiring revealing card(s) from your deck, we recommend archiving the cards, letting the opponent check, then move them to your hand.
* If you must play a 1st/2nd Holomem directly without blooming, archive it and use the option "To Stage".

## Project Structure

```
HoloOCG/
  main.py              # Entry point
  definitions.py       # Window size, font, root path
  requirements.txt     # Python dependencies
  data/
    scraper.py         # Downloads card data and images
    cards/             # Card JSON data (by type)
    card_images/       # Card art (en/ and jp/)
    other_images/      # Board background, card backs, logo
  src/
    backend/           # Game logic (engine, board, cards, actions, networking)
    ui/                # Display, menus, deck builder, locale files
  tests/               # Unit tests
```

## How to use scraper.py

The scraper downloads card data (JSON) and card images from the official Hololive OCG card list website. It must be run from the `data/` directory or from the project root.

### Initial setup

Running the scraper directly creates the necessary directories and is the easiest way to get started:

```
python data/scraper.py
```

This creates the folder structure under `data/cards/` and `data/card_images/` but does not scrape anything by default. You need to add `scrape()` or `scrape_from_list()` calls in the `if __name__ == "__main__":` block at the bottom of the file.

### Scraping a single card

Use `scrape()` with a direct card page URL and the card's type:

```python
scrape("https://hololive-official-cardgame.com/cardlist/?cardno=hBP03-001", "oshi")
```

The `mode` parameter must match the card type on the page:
- `"oshi"` -- Oshi cards
- `"holomem"` -- Holomem cards (Debut, 1st, 2nd, Spot)
- `"support"` -- Support cards (Event, Tool, Mascot, Fan, Item, Staff)
- `"cheer"` -- Cheer cards

The card JSON and image are saved to the appropriate subdirectories automatically.

### Scraping from a search result

Use `scrape_from_list()` to scrape all cards from a card list search page at once:

```python
scrape_from_list("https://hololive-official-cardgame.com/cardlist/?id=505&...", "support")
```

All cards in the search result **must be the same type** (e.g. all support cards). The site returns at most 15 cards per search, so keep your filters narrow.

If a search URL returns too many results, you can save the HTML to a file and use the `from_file` parameter instead:

```python
scrape_from_list("", "holomem", from_file="path/to/saved_page.html")
```

Please note that in some browsers, "save to HTML" doesn't seem to save the data newly added by JavaScript. To circumvent this, we recommend the following steps:
1. Load all search results by scrolling to the bottom of the page.
2. Open the HTML console (F12)
3. Copy the HTML header (`<!Doctype html>`) and the content (`<html> ... </html>`)
4. Paste the content to a text editor, and save it as a .html file.

### Bilingual data

Card JSON files support both English and Japanese. If you scrape the same card from both the EN and JP sites, the scraper merges the language data into a single file. **Scrape JP first** -- some EN pages have typos that can cause issues.

For example, to get both languages for a card set:
```python
# JP first
scrape_from_list("https://hololive-official-cardgame.com/cardlist/?...", "holomem")
# Then EN
scrape_from_list("https://en.hololive-official-cardgame.com/cardlist/?...", "holomem")
```

### Notes

- The scraper sleeps 0.5 seconds between requests to reduce server load.
- If a card image already exists and differs, you will be prompted to confirm the overwrite.
- If a card JSON already exists, the scraper verifies that shared fields (id, color, HP, etc.) match before merging language data.

## License

This project is a fan-made tool and is not affiliated with or endorsed by COVER Corporation or the Hololive Official Card Game.

All card data and images are property of their respective rights holders and are downloaded directly from the official card list website via the included scraper.
