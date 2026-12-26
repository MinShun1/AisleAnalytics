"""Identity and design system: navigation registry, stylesheet tokens, readable colours."""
import re

from src.config import PROJECT_ROOT
from src.visualization import departments as dp
from src.visualization import store_directory as directory
from src.visualization import theme as t


def _contrast(a: str, b: str) -> float:
    """WCAG 2 contrast ratio of two hex colours."""
    def luminance(hex_colour: str) -> float:
        parts = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_every_page_has_exactly_one_department():
    pages = {p.name for p in (PROJECT_ROOT / "app_pages").glob("*.py")}
    assert sorted(d.path.rsplit("/", 1)[-1] for d in dp.DEPARTMENTS) == sorted(pages)
    assert [d.aisle for d in dp.DEPARTMENTS] == list(range(1, len(pages) + 1))
    assert {d.zone for d in dp.DEPARTMENTS} == set(dp.ZONES)


def test_stylesheet_uses_only_defined_tokens():
    css = t.stylesheet() + directory.styles()
    defined = set(re.findall(r"(--[\w-]+)\s*:", css))
    assert set(re.findall(r"var\((--[\w-]+)", css)) <= defined
    assert css.count("{") == css.count("}")


def test_store_directory_has_a_readable_slat_for_every_department():
    assert set(directory.PICTOGRAMS) == {d.aisle for d in dp.DEPARTMENTS}
    for zone in dp.ZONES:
        block = re.search(rf"\.st-key-board-{zone} {{([^}}]*)}}", t.stylesheet())[1]
        board = dict(re.findall(r"--([\w-]+): (#[0-9A-F]{6})", block))
        for slat in (board["slat"], board["slat-hover"]):
            assert min(_contrast("#FFFFFF", slat), _contrast(board["quiet"], slat)) >= 4.5, (zone, slat)
            assert _contrast(t.YELLOW, slat) >= 3    # aisle number: large text


def test_text_colours_are_readable():
    small = [(t.INK, t.SURFACE), (t.INK, t.SKY), (t.INK, t.YELLOW), (t.INK_2, t.SURFACE), (t.INK_2, t.PAGE),
             (t.BLUE_INK, t.SURFACE), (t.BLUE_INK, t.PAGE), (t.YELLOW_INK, t.YELLOW_TINT)]
    for text, surface in small:
        assert _contrast(text, surface) >= 4.5, (text, surface)
    assert _contrast("#FFFFFF", t.CLOUD) >= 3        # signboard: large text only
