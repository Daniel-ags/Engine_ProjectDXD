from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app import constants
from app.data.database.ui_screens import (
    GroupElement,
    PanelElement,
    RepeaterElement,
    SpriteElement,
    TextElement,
    UIScreenPrefab,
)
from app.engine.ui.layout import resolve_layout
from app.engine.ui.viewport import (
    get_runtime_viewport,
    make_centered_map_viewport,
    make_viewport,
)


class UILayoutTests(unittest.TestCase):
    def test_anchors_adapt_between_240x160_and_384x240(self):
        screen = UIScreenPrefab(
            nid='s',
            h_align='stretch',
            v_align='stretch',
            elements=[
                SpriteElement(nid='tl', h_align='left', v_align='top', x=4, y=2, width=10, height=10),
                SpriteElement(nid='br', h_align='right', v_align='bottom', x=-5, y=-3, width=20, height=12),
                SpriteElement(nid='ctr', h_align='center', v_align='center', width=40, height=20),
                PanelElement(nid='right_pane', h_align='stretch', v_align='stretch', x=96, y=0, margin_right=0, margin_bottom=0),
            ],
        )
        l_gba = resolve_layout(screen, make_viewport(240, 160))
        self.assertEqual((0, 0, 240, 160), l_gba.screen_rect)
        self.assertEqual((4, 2, 10, 10), l_gba.by_nid['tl'].rect)
        self.assertEqual((215, 145, 20, 12), l_gba.by_nid['br'].rect)
        self.assertEqual((100, 70, 40, 20), l_gba.by_nid['ctr'].rect)
        self.assertEqual((96, 0, 144, 160), l_gba.by_nid['right_pane'].rect)

        l_dxd = resolve_layout(screen, make_viewport(384, 240))
        self.assertEqual((0, 0, 384, 240), l_dxd.screen_rect)
        self.assertEqual((359, 225, 20, 12), l_dxd.by_nid['br'].rect)
        self.assertEqual((172, 110, 40, 20), l_dxd.by_nid['ctr'].rect)
        self.assertEqual((96, 0, 288, 240), l_dxd.by_nid['right_pane'].rect)

    def test_map_viewport_bounds_with_centered_small_map(self):
        vp = make_centered_map_viewport(384, 240, 15, 10, tile_w=16, tile_h=16)
        self.assertEqual((72, 40, 240, 160), vp.map_rect)

        screen = UIScreenPrefab(
            nid='hud',
            bounds_mode='map_viewport',
            h_align='right',
            v_align='bottom',
            x=-5,
            y=-3,
            width=45,
            height=44,
        )
        layout = resolve_layout(screen, vp)
        self.assertEqual((72 + 240 - 45 - 5, 40 + 160 - 44 - 3, 45, 44), layout.screen_rect)

    def test_safe_area_matches_screen_positions_edge_margin(self):
        vp = make_viewport(384, 240)
        # (384 - 240) // 4 == 36
        self.assertEqual((36, 0, 312, 240), vp.safe_rect)
        screen = UIScreenPrefab(nid='banner', bounds_mode='safe_area', h_align='stretch', v_align='top', height=24)
        layout = resolve_layout(screen, vp)
        self.assertEqual((36, 0, 312, 24), layout.screen_rect)

    def test_get_runtime_viewport_reads_dynamic_constants_and_negative_camera(self):
        fake_game = SimpleNamespace(
            tilemap=SimpleNamespace(width=15, height=10),
            camera=SimpleNamespace(get_x=lambda: -4.5, get_y=lambda: -2.5),
        )
        with patch.object(constants, 'WINWIDTH', 384), patch.object(constants, 'WINHEIGHT', 240):
            vp = get_runtime_viewport(fake_game)
        self.assertEqual((0, 0, 384, 240), vp.screen_rect)
        self.assertEqual((72, 40, 240, 160), vp.map_rect)

    def test_auto_sized_slice9_panel_rounds_up_to_multiple_of_8(self):
        screen = UIScreenPrefab(
            nid='obj',
            width_mode='auto',
            height_mode='auto',
            elements=[
                PanelElement(
                    nid='bg',
                    h_align='stretch',
                    v_align='top',
                    y=3,
                    width_mode='auto',
                    height_mode='auto',
                    pad_x=10,
                    pad_y=4,
                    sprite='menu_bg_base',
                    scale_mode='slice9',
                    children=[TextElement(nid='lbl', text='Seize gate', h_align='center', v_align='center')],
                ),
                SpriteElement(nid='gem', h_align='center', v_align='top', width=22, height=5),
            ],
        )

        def measure(elem, _max_w):
            if elem.nid == 'lbl':
                return (53, 16)
            return (elem.width, elem.height)

        layout = resolve_layout(screen, make_viewport(384, 240), measure_fn=measure)
        # 53 + 20 = 73 -> rounded up to 80; 16 + 8 = 24 -> stays 24; + y=3 -> 27
        self.assertEqual((80, 27), layout.screen_rect[2:])
        self.assertEqual((0, 3, 80, 24), layout.by_nid['bg'].rect)
        self.assertEqual((29, 0, 22, 5), layout.by_nid['gem'].rect)
        self.assertEqual((10, 7, 53, 16), (layout.by_nid['lbl'].rect[0] - 3, layout.by_nid['lbl'].rect[1], 53, 16))

    def test_percent_position_and_hidden_elements_skipped(self):
        screen = UIScreenPrefab(
            nid='pct',
            width=200,
            height=100,
            elements=[
                SpriteElement(nid='a', pos_unit='percent', x=25, y=50, width=50, height=20, width_mode='percent', height_mode='percent'),
                GroupElement(nid='hidden', visible=False, children=[SpriteElement(nid='child')]),
            ],
        )
        layout = resolve_layout(screen, make_viewport(384, 240))
        self.assertEqual((50, 50, 100, 20), layout.by_nid['a'].rect)
        self.assertNotIn('hidden', layout.by_nid)
        self.assertNotIn('child', layout.by_nid)

    def test_list_v_and_list_h_with_auto_sizing_and_spacing(self):
        screen = UIScreenPrefab(
            nid='lists',
            width=240,
            height=160,
            elements=[
                GroupElement(
                    nid='vbox',
                    layout_mode='list_v',
                    pad_x=4,
                    pad_y=3,
                    spacing_y=5,
                    width_mode='auto',
                    height_mode='auto',
                    children=[
                        SpriteElement(nid='v1', width=20, height=10),
                        SpriteElement(nid='v_hidden', width=99, height=99, visible=False),
                        SpriteElement(nid='v2', width=36, height=12),
                    ],
                ),
                GroupElement(
                    nid='hbox',
                    y=50,
                    layout_mode='list_h',
                    pad_x=2,
                    pad_y=4,
                    spacing_x=6,
                    width_mode='auto',
                    height_mode='auto',
                    children=[
                        SpriteElement(nid='h1', width=14, height=10),
                        SpriteElement(nid='h2', width=22, height=18),
                    ],
                ),
            ],
        )
        layout = resolve_layout(screen, make_viewport(240, 160))
        self.assertEqual((0, 0, 44, 33), layout.by_nid['vbox'].rect)
        self.assertEqual((4, 3, 20, 10), layout.by_nid['v1'].rect)
        self.assertEqual((4, 18, 36, 12), layout.by_nid['v2'].rect)
        self.assertNotIn('v_hidden', layout.by_nid)

        self.assertEqual((0, 50, 46, 26), layout.by_nid['hbox'].rect)
        self.assertEqual((2, 54, 14, 10), layout.by_nid['h1'].rect)
        self.assertEqual((22, 54, 22, 18), layout.by_nid['h2'].rect)

    def test_grid_fixed_auto_cols_cell_size_and_variable_row_height(self):
        screen = UIScreenPrefab(
            nid='grid_test',
            h_align='stretch',
            v_align='stretch',
            elements=[
                GroupElement(
                    nid='fixed',
                    layout_mode='grid',
                    grid_columns=2,
                    grid_cell_w=30,
                    grid_cell_h=0,
                    spacing_x=4,
                    spacing_y=6,
                    width_mode='auto',
                    height_mode='auto',
                    children=[
                        SpriteElement(nid='a', width=20, height=10),
                        SpriteElement(nid='b', width=20, height=18),
                        SpriteElement(nid='c', width=20, height=8),
                    ],
                ),
                GroupElement(
                    nid='autofit',
                    h_align='stretch',
                    y=60,
                    layout_mode='grid',
                    grid_columns=0,
                    grid_cell_w=40,
                    grid_cell_h=12,
                    spacing_x=10,
                    spacing_y=4,
                    height_mode='auto',
                    children=[SpriteElement(nid=f'k{i}', width=40, height=12) for i in range(4)],
                ),
            ],
        )
        # 2 cols * 30 + 4 = 64; row0 max=18, row1 max=8, gap=6 -> 32
        narrow = resolve_layout(screen, make_viewport(100, 160))
        self.assertEqual((0, 0, 64, 32), narrow.by_nid['fixed'].rect)
        self.assertEqual((0, 0, 20, 10), narrow.by_nid['a'].rect)
        self.assertEqual((34, 0, 20, 18), narrow.by_nid['b'].rect)
        self.assertEqual((0, 24, 20, 8), narrow.by_nid['c'].rect)
        # At width=100, (100+10)//(40+10) == 2 cols -> 2 rows
        self.assertEqual((50, 60, 40, 12), narrow.by_nid['k1'].rect)
        self.assertEqual((0, 76, 40, 12), narrow.by_nid['k2'].rect)

        # At width=200, (200+10)//50 == 4 cols -> 1 row
        wide = resolve_layout(screen, make_viewport(200, 160))
        self.assertEqual((150, 60, 40, 12), wide.by_nid['k3'].rect)

    def test_children_fn_expands_without_mutating_prefab(self):
        rep = RepeaterElement(nid='rep', layout_mode='list_v', spacing_y=2, width_mode='auto', height_mode='auto', children=[SpriteElement(nid='tpl', width=10, height=10)])
        screen = UIScreenPrefab(nid='s', width=100, height=100, elements=[rep])
        ephemeral = [SpriteElement(nid=f'rep[{i}].tpl', width=10, height=10) for i in range(3)]
        layout = resolve_layout(
            screen, make_viewport(100, 100),
            children_fn=lambda e: ephemeral if e is rep else e.children,
        )
        self.assertEqual((0, 0, 10, 34), layout.by_nid['rep'].rect)
        self.assertEqual((0, 24, 10, 10), layout.by_nid['rep[2].tpl'].rect)
        self.assertEqual(['tpl'], [c.nid for c in rep.children])


if __name__ == '__main__':
    unittest.main()
