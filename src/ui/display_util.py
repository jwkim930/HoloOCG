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