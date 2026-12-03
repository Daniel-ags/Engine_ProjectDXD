from app.engine import fonts
from app.engine.game_menus.menu_components.generic_menu.grid_choice import (
    MIN_TITLE_WRAP_WIDTH, GridChoiceMenu, wrap_title)
from app.engine.graphics.text.text_renderer import text_width
from app.tests.engine_harness import EngineTestCase


def title_wider_than(width: int) -> str:
    '''Words of plain text that together are just wider than `width` pixels'''
    words = []
    while text_width('text', ' '.join(words)) <= width:
        words.append('word')
    return ' '.join(words)


class TitleTestCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        fonts.load_fonts(headless=True)


class WrapTitleTests(TitleTestCase):
    def test_no_title(self):
        self.assertEqual(wrap_title(None, 200), [])
        self.assertEqual(wrap_title('', 200), [])

    def test_explicit_breaks(self):
        self.assertEqual(wrap_title('One{br}Two{break}Three\nFour', 200),
                         ['One', 'Two', 'Three', 'Four'])

    def test_blank_line(self):
        self.assertEqual(wrap_title('One{br}{br}Two', 200), ['One', '', 'Two'])

    def test_long_title_wraps(self):
        lines = wrap_title(title_wider_than(200), 200)
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertLessEqual(text_width('text', line), 200)

    def test_colour_carries_across_lines(self):
        lines = wrap_title('<red>%s</>' % title_wider_than(200), 200)
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertTrue(line.startswith('<red>'), line)
            self.assertTrue(line.endswith('</>'), line)

    def test_colour_carries_across_break(self):
        self.assertEqual(wrap_title('<red>One{br}Two</> Three', 200),
                         ['<red>One</>', '<red>Two</> Three'])


class GridChoiceTitleTests(TitleTestCase):
    def test_narrow_menu_wraps_at_minimum(self):
        title = title_wider_than(MIN_TITLE_WRAP_WIDTH)
        menu = GridChoiceMenu(['Yes', 'No'], title=title, size=(1, 2))
        self.assertEqual(len(menu._title_lines), 2)

    def test_wide_grid_keeps_title_on_one_line(self):
        title = title_wider_than(MIN_TITLE_WRAP_WIDTH)
        grid_width = text_width('text', title) + 10
        menu = GridChoiceMenu(['Yes', 'No'], title=title, size=(2, 1), row_width=grid_width // 2 + 1)
        self.assertEqual(menu._title_lines, [title])
