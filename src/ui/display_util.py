import pygame

def render_text_fit(text: str, max_width: int, font_name: str, font_size: int, color: tuple) -> pygame.Surface:
    """Render text, shrinking font size if needed to fit within max_width."""
    font = pygame.font.SysFont(font_name, font_size)

    surface = font.render(text, True, color)
    if surface.get_width() <= max_width:
        return surface

    # shrink font until it fits
    for size in range(font_size - 2, 10, -2):
        font = pygame.font.SysFont(font_name, size)
        surface = font.render(text, True, color)
        if surface.get_width() <= max_width:
            return surface

    return surface


def _split_text_for_wrap(text: str) -> list[str]:
    """Split text into wrappable units (words for English, characters for Japanese)."""
    units = []
    current_word = []

    for char in text:
        # newline - flush current word and add newline marker
        if char == '\n':
            if current_word:
                units.append(''.join(current_word))
                current_word = []
            units.append('\n')
        # check if character is CJK (Japanese/Chinese/Korean)
        elif '\u4e00' <= char <= '\u9fff' or \
             '\u3040' <= char <= '\u309f' or \
             '\u30a0' <= char <= '\u30ff' or \
             '\uff00' <= char <= '\uffef':
            # CJK character - flush current word and add char separately
            if current_word:
                units.append(''.join(current_word))
                current_word = []
            units.append(char)
        elif char == ' ':
            # space - flush current word
            if current_word:
                units.append(''.join(current_word))
                current_word = []
            units.append(' ')
        else:
            # regular character - add to current word
            current_word.append(char)

    if current_word:
        units.append(''.join(current_word))

    return units


def _calc_wrapped_height(text: str, max_width: int, font_name: str, font_size: int) -> int:
    """Calculate the height needed for wrapped text at a given font size."""
    font = pygame.font.SysFont(font_name, font_size)
    line_height = font.get_linesize()

    units = _split_text_for_wrap(text)
    num_lines = 1
    current_line = ""

    for unit in units:
        if unit == '\n':
            # explicit newline - start new line
            num_lines += 1
            current_line = ""
            continue
        test_line = current_line + unit
        test_width = font.size(test_line)[0]
        if test_width <= max_width:
            current_line = test_line
        else:
            if current_line:
                num_lines += 1
            current_line = unit.lstrip()

    return num_lines * line_height


def find_consistent_font_size(texts: list[str], max_width: int, max_height: int,
                                font_name: str, font_size: int, header_count: int = 0, header_height: int = 45,
                                spacing: int = 10) -> int:
    """Find the largest font size that fits all texts within max_height.

    Args:
        texts: list of effect/skill texts to display
        max_width: maximum width for text
        max_height: maximum total height available
        font_name: the name of the system font
        font_size: the base font size
        header_count: number of headers (art/skill names) that take fixed space
        header_height: height per header
        spacing: spacing between sections
    """
    base_size = font_size
    min_size = 12

    # height used by headers and spacing
    fixed_height = header_count * header_height + (len(texts) - 1) * spacing

    for fs in range(base_size, min_size - 1, -2):
        total_text_height = sum(_calc_wrapped_height(t, max_width, font_name, fs) for t in texts if t)
        if fixed_height + total_text_height <= max_height:
            return fs

    return min_size


def render_text_wrapped(text: str, max_width: int, color: tuple, font_name: str,
                        max_height: int = 0, font_size: int = 0) -> tuple[list[pygame.Surface], int]:
    """Render text wrapped to multiple lines, shrinking font if needed.

    Returns a tuple of (list of line surfaces, line height).
    If font_size is specified, uses that size directly without auto-shrinking.
    """
    if font_size > 0:
        # use specified font size
        font = pygame.font.SysFont(font_name, font_size)
        line_height = font.get_linesize()

        units = _split_text_for_wrap(text)
        lines = []
        current_line = ""

        for unit in units:
            if unit == '\n':
                # explicit newline - flush current line and start new
                if current_line:
                    lines.append(font.render(current_line.strip(), True, color))
                else:
                    lines.append(font.render("", True, color))
                current_line = ""
                continue
            test_line = current_line + unit
            test_surface = font.render(test_line, True, color)
            if test_surface.get_width() <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(font.render(current_line.strip(), True, color))
                current_line = unit.lstrip()

        if current_line:
            lines.append(font.render(current_line.strip(), True, color))

        return lines, line_height

    # auto-shrink mode
    min_size = 12

    for size in range(font_size, min_size - 1, -2):
        font = pygame.font.SysFont(font_name, size)
        line_height = font.get_linesize()

        units = _split_text_for_wrap(text)
        lines = []
        current_line = ""

        for unit in units:
            if unit == '\n':
                # explicit newline - flush current line and start new
                if current_line:
                    lines.append(font.render(current_line.strip(), True, color))
                else:
                    lines.append(font.render("", True, color))
                current_line = ""
                continue
            test_line = current_line + unit
            test_surface = font.render(test_line, True, color)
            if test_surface.get_width() <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(font.render(current_line.strip(), True, color))
                current_line = unit.lstrip()

        if current_line:
            lines.append(font.render(current_line.strip(), True, color))

        total_height = len(lines) * line_height
        if max_height <= 0 or total_height <= max_height:
            return lines, line_height

    return lines, line_height


def calc_centered_spacing(zone_width: int, item_width: int, count: int,
                          max_no_overlap: int = 3) -> tuple[int, int]:
    """
    Calculate start position offset and spacing for centered items.

    Used for centering cards in a zone, handling overlap when there are too many items.

    Args:
        zone_width: Width of the zone to center items in
        item_width: Width of each item
        count: Number of items
        max_no_overlap: Maximum items that fit without overlapping

    Returns:
        (offset_from_zone_x, spacing) - offset is from zone's left edge
    """
    if count <= 0:
        return 0, 0

    max_width = max_no_overlap * item_width

    if count <= max_no_overlap:
        # No overlap - center the items
        total_width = count * item_width
        offset = (zone_width - total_width) // 2
        spacing = item_width
    else:
        # Overlap cards to fit in max_width
        offset = (zone_width - max_width) // 2
        spacing = (max_width - item_width) // (count - 1) if count > 1 else 0

    return offset, spacing


def get_rotated_surface(surface: pygame.Surface, width: int, height: int,
                        sideways: bool = False, upsidedown: bool = False) -> pygame.Surface:
    """
    Scale and rotate a surface based on orientation flags.

    Args:
        surface: The source surface to transform
        width: Target width (before rotation)
        height: Target height (before rotation)
        sideways: If True, rotate 90 degrees (or 270 if also upsidedown)
        upsidedown: If True, rotate 180 degrees

    Returns:
        Transformed pygame.Surface
    """
    if sideways and upsidedown:
        # Scale to rotated dimensions, then rotate 270 degrees
        scaled = pygame.transform.scale(surface, (height, width))
        return pygame.transform.rotate(scaled, 270)
    elif sideways:
        # Scale to rotated dimensions, then rotate 90 degrees
        scaled = pygame.transform.scale(surface, (height, width))
        return pygame.transform.rotate(scaled, 90)
    elif upsidedown:
        # Scale to original dimensions, then rotate 180 degrees
        scaled = pygame.transform.scale(surface, (width, height))
        return pygame.transform.rotate(scaled, 180)
    else:
        return pygame.transform.scale(surface, (width, height))


# Highlight colors used throughout the UI
HIGHLIGHT_COLORS = {
    "selection": (255, 200, 0),      # Yellow - selected card
    "bloom": (255, 100, 150),        # Pink - valid bloom targets
    "cheer": (255, 180, 100),        # Orange - valid cheer targets
    "support": (100, 255, 100),      # Green - valid support attachment targets
    "move": (100, 180, 255),         # Blue - valid move destinations
    "placement": (200, 200, 100),    # Light yellow - placement zones
    "show": (0, 200, 255),            # Cyan - show to opponent selection
}


def draw_card_highlight(screen: pygame.Surface, x: int, y: int,
                        width: int, height: int, highlight_type: str,
                        border_width: int = 3, padding: int = 2):
    """
    Draw a highlight rectangle around a card.

    Args:
        screen: Surface to draw on
        x, y: Card position
        width, height: Card dimensions
        highlight_type: Type of highlight (see HIGHLIGHT_COLORS keys)
        border_width: Width of the highlight border
        padding: Padding around the card
    """
    color = HIGHLIGHT_COLORS.get(highlight_type, HIGHLIGHT_COLORS["selection"])
    highlight_rect = pygame.Rect(x - padding, y - padding,
                                  width + padding * 2, height + padding * 2)
    pygame.draw.rect(screen, color, highlight_rect, border_width)