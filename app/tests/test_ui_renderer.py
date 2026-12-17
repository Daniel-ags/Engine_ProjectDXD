import logging
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pygame

from app import sprites
from app.data.database.database import DB
from app.data.database.ui_presets import (
    BUILTIN_PRESETS,
    create_attack_info_preset,
    create_item_description_preset,
    create_level_up_preset,
    create_obj_info_preset,
    create_tile_info_preset,
    create_unit_info_preset,
)
from app.data.database.ui_screens import (
    BarElement,
    BattlePreviewElement,
    ButtonElement,
    GroupElement,
    IconElement,
    MenuElement,
    PanelElement,
    PortraitElement,
    RadialMenuElement,
    RepeaterElement,
    SlotElement,
    SpriteElement,
    TextElement,
    UIResolutionOverride,
    UIScreenPrefab,
)
from app.data.resources.resources import RESOURCES
from app.data.serialization.versions import CURRENT_SERIALIZATION_VERSION
from app.engine import engine, fonts, sprites as engine_sprites
from app.engine.ui.context import UIContext
from app.engine.ui.help import build_help_inspector, register_with_info_graph
from app.engine.ui.overrides import apply_resolution_overrides
from app.engine.ui.renderer import UIRenderer, scale_surface
from app.engine.ui.viewport import make_viewport
from app.events import event_functions, event_validators


class UIRendererHeadlessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        if not pygame.font.get_init():
            pygame.font.init()
        RESOURCES.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)
        DB.load('default.ltproj', CURRENT_SERIALIZATION_VERSION)
        engine_sprites.load_images()
        fonts.load_fonts(headless=not engine.has_display())

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def tearDown(self):
        DB.ui_screens.clear()

    def test_round_trip_all_element_types(self):
        screen = UIScreenPrefab(
            nid='full',
            name='Full',
            target='custom',
            enabled=False,
            design_width=384,
            design_height=240,
            bounds_mode='safe_area',
            elements=[
                PanelElement(nid='p', sprite=None, bg_color=[10, 20, 30, 200], gems='diagonal', gem_type='brown', scale_mode='custom_slice', slice_l=96, slice_t=86),
                SpriteElement(nid='s', source='panorama', sprite=None, use_subrect=True, sub_x=1, sub_y=2, sub_w=8, sub_h=9, flip_x=True, flip_y=True),
                TextElement(nid='t', text='Hello {name}', font_mode='role', font='ui_banner', color='', text_align='center', wrap=True, line_spacing=14),
                BarElement(nid='b', value_expr='5', max_expr='10', bg_sprite=None, fill_sprite=None, bg_color=[1, 2, 3, 255], fill_color=[4, 5, 6, 255], direction='rtl'),
                IconElement(nid='i', icon_source='icons16', icon_nid=None, icon_index=[2, 3]),
                PortraitElement(nid='pt', portrait_source='portrait', source_nid=None, display_mode='portrait_fit', flip_x=True),
                GroupElement(nid='g', condition='True', layout_mode='list_v', spacing_y=3, children=[TextElement(nid='nested', text='Child', color_expr="'yellow'")]),
                SlotElement(nid='sl', slot_name='page_content', slot_args='foo=1', placeholder_label='Content'),
                RepeaterElement(nid='rp', items_expr='stat_rows', item_var='row', index_var='i', max_items=8, layout_mode='grid', grid_columns=2, grid_cell_w=60, grid_cell_h=16, children=[TextElement(nid='r_lbl', text='{e:row["name"]}')]),
                ButtonElement(nid='btn', label='Go', action_type='set_game_var', action_arg='flag', action_value='1', close_on_action=True, disabled_condition='False'),
                MenuElement(nid='mn', menu_style='grid_choice', title='Pick', options=['a|A', 'b|B'], columns=2, rows=2, result_var='choice', action_type='call_event', action_arg='ev1'),
                RadialMenuElement(nid='rm', center_option='Fight', ring_options=['N', 'E', 'S', 'W'], radius_x=90, radius_y=60, result_var='rad'),
                BattlePreviewElement(nid='bp', unit_expr='unit', class_expr='preview_class', offset_x=12, offset_y=-4, show_platform=False),
            ],
            transparent=False,
            allow_back=False,
            page_id='custom_page',
            page_order=5,
            page_logo='skills',
            resolution_overrides=[
                UIResolutionOverride(nid='gba', max_width=240, target_nid='rp', overrides={'grid_columns': 1, 'visible': False}),
            ],
        )
        saved = screen.save()
        restored = UIScreenPrefab.restore(saved)
        self.assertEqual(saved, restored.save())
        self.assertFalse(restored.enabled)
        self.assertIsInstance(restored.find_element('p'), PanelElement)
        self.assertIsNone(restored.find_element('p').sprite)
        self.assertEqual('diagonal', restored.find_element('p').gems)
        self.assertIsInstance(restored.find_element('nested'), TextElement)
        self.assertEqual("'yellow'", restored.find_element('nested').color_expr)
        self.assertIsInstance(restored.find_element('sl'), SlotElement)
        self.assertIsInstance(restored.find_element('rp'), RepeaterElement)
        self.assertEqual('custom_page', restored.page_id)
        self.assertEqual(5, restored.page_order)
        self.assertEqual(1, len(restored.resolution_overrides))
        self.assertEqual(False, restored.resolution_overrides[0].overrides['visible'])
        self.assertFalse(restored.transparent)
        self.assertFalse(restored.allow_back)
        self.assertIsInstance(restored.find_element('btn'), ButtonElement)
        self.assertIsInstance(restored.find_element('mn'), MenuElement)
        self.assertIsInstance(restored.find_element('rm'), RadialMenuElement)
        self.assertIsInstance(restored.find_element('bp'), BattlePreviewElement)

    def test_custom_slice_preserves_top_left_corner_pixels(self):
        src = engine.create_surface((20, 20), transparent=True)
        src.fill((0, 0, 255, 255))
        src.fill((255, 0, 0, 255), (0, 0, 6, 4))
        src.set_at((5, 3), (0, 255, 0, 255))
        scaled = scale_surface(src, 60, 40, 'custom_slice', slice_l=6, slice_r=2, slice_t=4, slice_b=2)
        self.assertEqual((60, 40), scaled.get_size())
        self.assertEqual((0, 255, 0, 255), tuple(scaled.get_at((5, 3))))
        self.assertEqual((0, 0, 255, 255), tuple(scaled.get_at((6, 3))))
        self.assertEqual((0, 0, 255, 255), tuple(scaled.get_at((30, 20))))

    def test_all_builtin_presets_render_cleanly(self):
        from app.editor.ui_editor.ui_assets import build_mock_context
        renderer = UIRenderer()
        for size in ((240, 160), (384, 240)):
            vp = make_viewport(*size)
            for label, factory in BUILTIN_PRESETS.items():
                with self.subTest(preset=label, size=size):
                    screen = factory()
                    before = screen.save()
                    ctx = build_mock_context(DB)
                    res = renderer.render_screen(screen, ctx, viewport=vp, use_cache=False, show_placeholders=True)
                    self.assertGreater(res.surface.get_width(), 0)
                    self.assertGreater(res.surface.get_height(), 0)
                    self.assertEqual({}, res.errors)
                    self.assertEqual(before, screen.save())

        # Destructible tile branch
        vp = make_viewport(384, 240)
        tile = create_tile_info_preset()
        ctx_hp = build_mock_context(DB, terrain_hp=25)
        res_hp = renderer.render_screen(tile, ctx_hp, viewport=vp, use_cache=False)
        self.assertIn('destructible_tile', res_hp.layout.by_nid)
        self.assertNotIn('normal_tile', res_hp.layout.by_nid)
        self.assertEqual({}, res_hp.errors)

    def test_renderer_cache_hits_and_invalidates_on_value_viewport_and_generation(self):
        screen = UIScreenPrefab(
            nid='cached',
            width=80,
            height=24,
            elements=[TextElement(nid='lbl', text='HP {hp}', font_mode='role', font='ui_info')],
        )
        renderer = UIRenderer()
        vp1 = make_viewport(240, 160)
        r1 = renderer.render_screen(screen, UIContext(local_args={'hp': 10}), viewport=vp1, use_cache=True)
        r2 = renderer.render_screen(screen, UIContext(local_args={'hp': 10}), viewport=vp1, use_cache=True)
        self.assertIs(r1.surface, r2.surface)

        r3 = renderer.render_screen(screen, UIContext(local_args={'hp': 9}), viewport=vp1, use_cache=True)
        self.assertIsNot(r1.surface, r3.surface)

        r4 = renderer.render_screen(screen, UIContext(local_args={'hp': 9}), viewport=make_viewport(384, 240), use_cache=True)
        self.assertIsNot(r3.surface, r4.surface)

        engine.reset_cached_surfaces()
        r5 = renderer.render_screen(screen, UIContext(local_args={'hp': 9}), viewport=make_viewport(384, 240), use_cache=True)
        self.assertIsNot(r4.surface, r5.surface)

    def test_invalid_expression_is_captured_without_crashing(self):
        screen = UIScreenPrefab(
            nid='bad',
            width=80,
            height=24,
            elements=[TextElement(nid='t', text='{e:1/0}')],
        )
        res = UIRenderer().render_screen(screen, UIContext(), viewport=make_viewport(240, 160), use_cache=False)
        self.assertIn('t', res.errors)

    def test_uiview_opt_in_override_and_fallback(self):
        from app.engine.ui_view import UIView
        view = UIView()
        # Fallback when DB.ui_screens is empty
        default_obj = view.build_obj_info(('Seize gate',))
        self.assertGreater(default_obj.get_width(), 0)

        # Override with custom fixed-size obj_info screen
        override = UIScreenPrefab(nid='custom_obj', target='obj_info', width=140, height=32, elements=[PanelElement(nid='p', h_align='stretch', v_align='stretch', sprite=None, bg_color=[20, 20, 20, 255])])
        DB.ui_screens.append(override)
        overridden_obj = view.build_obj_info(('Seize gate',))
        self.assertEqual((140, 32), overridden_obj.get_size())

        # Tile & unit overrides also match cleanly
        DB.ui_screens.append(create_tile_info_preset())
        tile_surf = view.build_tile_info(DB.terrain[0].nid, None)
        self.assertEqual((45, 44), tile_surf.get_size())

        DB.ui_screens.append(create_unit_info_preset())
        from app.editor.ui_editor.ui_assets import _SampleUnitProxy
        unit_surf = view.create_unit_info(_SampleUnitProxy(DB.units[0], DB))
        self.assertEqual((122, 48), unit_surf.get_size())

    def test_show_and_hide_ui_event_functions_and_validator(self):
        screen = DB.ui_screens.create_new(DB)
        validator = event_validators.UIScreen(DB, RESOURCES)
        self.assertEqual(screen.nid, validator.validate(screen.nid, None))
        self.assertIsNone(validator.validate('does_not_exist', None))

        fake_event = SimpleNamespace(
            ui_overlays=[],
            foreground_ui_overlays=[],
            logger=logging.getLogger('test_ui'),
        )
        event_functions.show_ui(fake_event, screen.nid, nid='b', z_level=5)
        event_functions.show_ui(fake_event, screen.nid, nid='a', z_level=1, position=(12, 8))
        event_functions.show_ui(fake_event, screen.nid, flags={'foreground'})
        self.assertEqual(['a', 'b'], [e[0] for e in fake_event.ui_overlays])
        self.assertEqual((12, 8), fake_event.ui_overlays[0][2])
        self.assertEqual([screen.nid], [e[0] for e in fake_event.foreground_ui_overlays])

        event_functions.hide_ui(fake_event, 'a')
        event_functions.hide_ui(fake_event, screen.nid, flags={'foreground'})
        self.assertEqual(['b'], [e[0] for e in fake_event.ui_overlays])
        self.assertEqual([], fake_event.foreground_ui_overlays)

    def test_slot_repeater_color_expr_and_overrides(self):
        called = []
        screen = UIScreenPrefab(
            nid='dyn',
            width=200,
            height=120,
            elements=[
                SlotElement(nid='sl', slot_name='demo', x=4, y=4, width=32, height=16),
                RepeaterElement(
                    nid='rep',
                    x=4,
                    y=24,
                    width=160,
                    height=60,
                    items_expr='rows',
                    max_items=2,
                    layout_mode='list_v',
                    spacing_y=2,
                    children=[
                        TextElement(
                            nid='lbl',
                            text='{e:entry["name"]}',
                            color_expr='stat_color(entry["nid"])',
                            help_text='{e:entry["desc"]}',
                        ),
                    ],
                ),
            ],
            resolution_overrides=[
                UIResolutionOverride(nid='o1', max_width=240, target_nid='rep', overrides={'max_items': 1}),
                UIResolutionOverride(nid='o2', max_width=240, target_nid='', overrides={'width': 180}),
            ],
        )
        before = screen.save()
        stat_nid = DB.stats[0].nid
        rows = [
            {'nid': stat_nid, 'name': 'A', 'desc': 'Help A'},
            {'nid': stat_nid, 'name': 'B', 'desc': 'Help B'},
            {'nid': stat_nid, 'name': 'C', 'desc': 'Help C'},
        ]
        renderer = UIRenderer()
        # Wide viewport: no overrides match, max_items=2
        res_wide = renderer.render_screen(
            screen, UIContext(local_args={'rows': rows}),
            viewport=make_viewport(384, 240),
            slot_renderers={'demo': lambda d, r, e, c: called.append(r)},
            use_cache=False,
        )
        self.assertEqual([(4, 4, 32, 16)], called)
        self.assertEqual(0, res_wide.applied_override_count)
        self.assertEqual(2, len(res_wide.help_regions))
        self.assertEqual('lbl', res_wide.template_nid_map['rep[0].lbl'])
        self.assertNotIn('rep[2].lbl', res_wide.layout.by_nid)
        self.assertEqual((4, 4, 32, 16), res_wide.slot_rect_in_viewport('demo'))

        # Narrow viewport: both overrides apply without mutating prefab
        res_narrow = renderer.render_screen(
            screen, UIContext(local_args={'rows': rows}),
            viewport=make_viewport(240, 160),
            use_cache=False,
            show_placeholders=True,
        )
        self.assertEqual(2, res_narrow.applied_override_count)
        self.assertEqual(180, res_narrow.layout.screen_rect[2])
        self.assertEqual(1, len(res_narrow.help_regions))
        self.assertEqual(before, screen.save())
        self.assertIs(screen, apply_resolution_overrides(screen, make_viewport(384, 240)))

        # Empty repeater renders safely with placeholder
        res_empty = renderer.render_screen(
            screen, UIContext(local_args={'rows': []}),
            viewport=make_viewport(384, 240),
            use_cache=False,
            show_placeholders=True,
        )
        self.assertEqual({}, res_empty.errors)
        self.assertEqual([], res_empty.help_regions)

        # DXD stat_color respects growth_colors even when growths=False
        stat_obj = DB.stats[0]
        orig_gc, orig_cs, orig_col = stat_obj.growth_colors, stat_obj.colored_stat, stat_obj.stat_color
        try:
            stat_obj.growth_colors = True
            stat_obj.colored_stat = False
            stat_obj.stat_color = None
            unit = SimpleNamespace(team='player', growths={stat_nid: 95})
            col, err = UIContext(unit=unit).eval_expr(f'stat_color("{stat_nid}")')
            self.assertIsNone(err)
            self.assertEqual('yellow-green', col)
            stat_obj.colored_stat = True
            stat_obj.stat_color = 'blue'
            col_std, _ = UIContext(unit=unit).eval_expr(f'stat_color("{stat_nid}", False)')
            col_grw, _ = UIContext(unit=unit).eval_expr(f'stat_color("{stat_nid}", True)')
            self.assertEqual('blue', col_std)
            self.assertEqual('yellow-green', col_grw)
        finally:
            stat_obj.growth_colors, stat_obj.colored_stat, stat_obj.stat_color = orig_gc, orig_cs, orig_col

    def test_help_regions_info_graph_and_help_inspector(self):
        from app.engine.info_menu.info_graph import InfoGraph
        from app.engine.ui.help import HelpRegion
        ig = InfoGraph()
        # Empty custom page must not raise IndexError on set_transition_in
        ig.set_current_state('empty_custom_page')
        ig.set_transition_in()

        regions = [
            HelpRegion('a', (10, 20, 40, 16), 'First'),
            HelpRegion('b', (60, 20, 40, 16), 'Second'),
            HelpRegion('empty', (0, 0, 10, 10), ''),
        ]
        count = register_with_info_graph(ig, regions, 'custom', offset=(96, 24))
        self.assertEqual(2, count)
        ig.set_current_state('custom')
        self.assertEqual(2, len(ig.registry['custom']))
        inspector = build_help_inspector(regions, offset=(96, 24), play_sfx=False)
        self.assertEqual(2, len(inspector._parsed_targets))
        self.assertEqual(((100, 44), (114, 60), 'First'), inspector._parsed_targets[0])
        self.assertIsNotNone(inspector.dialog)

    def test_info_menu_dynamic_pages_ordering_and_filtering(self):
        from app.engine.info_menu.info_menu_state import InfoMenuState
        from app.editor.ui_editor.ui_assets import _SampleUnitProxy
        state = InfoMenuState()
        state._init()
        unit = _SampleUnitProxy(DB.units[0], DB)
        unit.skills = []
        state.unit = unit
        state.growth_flag = False
        # Default built-in pages when empty
        default_ids = [pid for pid, _ in state._resolve_pages(unit)]
        self.assertIn('personal_data', default_ids)
        self.assertIn('skills', default_ids)

        # Custom ordered & filtered pages
        DB.ui_screens.append(UIScreenPrefab(nid='p_second', target='info_menu_page', page_id='second', page_order=20))
        DB.ui_screens.append(UIScreenPrefab(nid='p_hidden', target='info_menu_page', page_id='hidden', page_order=1, condition='False'))
        DB.ui_screens.append(UIScreenPrefab(nid='p_first', target='info_menu_page', page_id='first', page_order=5))
        DB.ui_screens.append(UIScreenPrefab(nid='p_off', target='info_menu_page', page_id='off', page_order=0, enabled=False))
        state._refresh_pages(unit)
        self.assertEqual(['first', 'second'], state.page_ids)

    def test_level_up_headless_import_and_phase2_uiview_overrides(self):
        from app.engine.level_up import LevelUpScreen, SkillSwapLevelUpState
        from app.engine.ui_view import ItemDescriptionPanel, UIView
        from app.editor.ui_editor.ui_assets import _SampleUnitProxy

        self.assertIsNotNone(LevelUpScreen.bg_top)
        self.assertIsNotNone(SkillSwapLevelUpState)

        unit = _SampleUnitProxy(DB.units[0], DB)
        defender = _SampleUnitProxy(DB.units[min(1, len(DB.units) - 1)], DB)
        weapon = unit.get_weapon() or DB.items[0]

        # LevelUpScreen custom draw
        DB.ui_screens.append(create_level_up_preset())
        klass = DB.classes.get(unit.klass)
        lu = LevelUpScreen(None, unit, {DB.stats[0].nid: 1}, 1, 2, klass)
        lu.screen_scroll_offset = 0
        lu.current_spark = 0
        surf = engine.create_surface((240, 160), transparent=True)
        with patch('app.engine.level_up.game', SimpleNamespace(tilemap=None, camera=None)):
            out = lu.draw(surf)
        self.assertIs(surf, out)

        # UIView attack_info / spell_info / ItemDescriptionPanel opt-in overrides
        view = UIView()
        DB.ui_screens.append(create_attack_info_preset())
        DB.ui_screens.append(UIScreenPrefab(nid='custom_spell', target='spell_info', width=88, height=40, elements=[PanelElement(nid='bg', h_align='stretch', v_align='stretch', sprite=None, bg_color=[10, 10, 40, 255])]))
        DB.ui_screens.append(create_item_description_preset())

        fake_game = SimpleNamespace(
            tilemap=None, camera=None, rng_mode=None, teams=DB.teams,
            cursor=SimpleNamespace(position=(0, 0)),
        )
        with patch('app.engine.ui_view.game', fake_game), \
             patch('app.engine.ui_view.resolve_weapon', return_value=defender.get_weapon()), \
             patch('app.engine.ui_view.combat_calcs.compute_damage', return_value=10), \
             patch('app.engine.ui_view.combat_calcs.compute_damage_before_resist', return_value=14), \
             patch('app.engine.ui_view.combat_calcs.compute_resist', return_value=4), \
             patch('app.engine.ui_view.combat_calcs.compute_hit', return_value=85), \
             patch('app.engine.ui_view.combat_calcs.compute_crit', return_value=5), \
             patch('app.engine.ui_view.combat_calcs.can_counterattack', return_value=False), \
             patch('app.engine.ui_view.item_system.is_weapon', return_value=True), \
             patch('app.engine.ui_view.item_system.weapon_type', return_value=None), \
             patch('app.engine.ui_view.item_funcs.available', return_value=True), \
             patch('app.engine.ui_view.combat_calcs.damage', return_value=12), \
             patch('app.engine.ui_view.combat_calcs.accuracy', return_value=90), \
             patch('app.engine.ui_view.combat_calcs.crit_accuracy', return_value=5), \
             patch('app.engine.ui_view.combat_calcs.avoid', return_value=20), \
             patch('app.engine.ui_view.combat_calcs.attack_speed', return_value=10):
            atk_surf = view.create_attack_info(unit, weapon, defender)
            self.assertEqual((112, 104), atk_surf.get_size())
            self.assertIsNotNone(view._attack_info_custom)

            spell = SimpleNamespace(name='Fire', hit=90, nid='Fire')
            sp_surf = view.create_spell_info(unit, spell, defender)
            self.assertEqual((88, 40), sp_surf.get_size())
            self.assertIsNotNone(view._spell_info_custom)

            panel = ItemDescriptionPanel(unit, weapon)
            desc_surf = panel.create_surf()
            self.assertEqual((112, 64), desc_surf.get_size())
            self.assertIsNotNone(panel._custom_result)

    def test_custom_ui_state_actions_menus_radial_and_help_inspector(self):
        from app.engine.ui.custom_state import CustomUIState
        sub = UIScreenPrefab(nid='sub_scr', target='custom', elements=[ButtonElement(nid='b_back', label='Back', action_type='back')])
        main_scr = UIScreenPrefab(
            nid='main_scr',
            target='custom',
            transparent=True,
            allow_back=True,
            h_align='stretch',
            v_align='stretch',
            elements=[
                ButtonElement(nid='b_var', x=10, y=10, label='Set', action_type='set_game_var', action_arg='my_var', action_value='42', help_text='Sets my_var'),
                ButtonElement(nid='b_open', x=10, y=40, label='Open', action_type='open_screen', action_arg='sub_scr'),
                ButtonElement(nid='b_ev', x=10, y=70, label='Ev', action_type='call_event', action_arg='TestEv', close_on_action=True),
                MenuElement(nid='mn_choice', x=100, y=10, menu_style='choice', options=['v1|One', 'v2|Two'], result_var='m_res'),
                RadialMenuElement(nid='rm_test', x=100, y=80, width=100, height=60, center_option='Go', ring_options=['Top', 'Bot'], result_var='r_res'),
            ],
        )
        DB.ui_screens.append(sub)
        DB.ui_screens.append(main_scr)

        state_ops = []
        triggered = []
        fake_game = SimpleNamespace(
            memory={'custom_ui': {'screen_nid': 'main_scr', 'local_args': {}}},
            game_vars={},
            action_log=None,
            level=SimpleNamespace(nid='0'),
            tilemap=None,
            camera=None,
            target_system=None,
            query_engine=SimpleNamespace(func_dict={}),
            state=SimpleNamespace(
                back=lambda: state_ops.append('back'),
                change=lambda s: state_ops.append(('change', s)),
            ),
            events=SimpleNamespace(
                trigger_specific_event=lambda nid, **kw: triggered.append((nid, kw.get('local_args', {}).get('selection'))),
            ),
        )
        fake_sfx = SimpleNamespace(play_sfx=lambda *_a, **_k: None)
        fake_inp = SimpleNamespace(get_mouse_position=lambda: None, is_pressed=lambda *_a, **_k: False)
        fake_ev = SimpleNamespace(nid='TestEv')
        with patch('app.engine.ui.custom_state.game', fake_game), \
             patch('app.engine.ui.custom_state.get_sound_thread', return_value=fake_sfx), \
             patch('app.engine.ui.custom_state.get_input_manager', return_value=fake_inp), \
             patch('app.engine.menus.get_input_manager', return_value=fake_inp), \
             patch('app.engine.menus.get_sound_thread', return_value=fake_sfx), \
             patch('app.engine.sound.get_sound_thread', return_value=fake_sfx), \
             patch.object(DB.events, 'get_by_nid_or_name', return_value=[fake_ev]):
            st = CustomUIState()
            st.start()
            self.assertTrue(st.transparent)
            self.assertEqual(['b_var', 'b_open', 'b_ev', 'mn_choice', 'rm_test'], st.focus_order)

            # INFO opens HelpInspector, BACK closes HelpInspector (not state)
            st.take_input('INFO')
            self.assertIsNotNone(st.help_inspector)
            st.take_input('BACK')
            self.assertIsNone(st.help_inspector)
            self.assertEqual([], state_ops)

            # Button 0: set_game_var
            st.take_input('SELECT')
            self.assertEqual(42, fake_game.game_vars['my_var'])

            # Move to Button 1: open_screen
            st.take_input('DOWN')
            st.take_input('SELECT')
            self.assertIn(('change', 'custom_ui'), state_ops)
            self.assertEqual('sub_scr', fake_game.memory['custom_ui']['screen_nid'])

            # Move to Button 2: call_event + close_on_action
            st.take_input('DOWN')
            st.take_input('SELECT')
            self.assertEqual([('TestEv', 'Ev')], triggered)
            self.assertEqual('back', state_ops[-1])

            # Move to MenuElement (choice) and select index 1 -> 'v2'
            st.take_input('DOWN')
            st.take_input('DOWN')  # moves menu cursor down
            st.take_input('SELECT')
            self.assertEqual('v2', fake_game.game_vars['m_res'])

            # AUX moves focus to RadialMenuElement
            st.take_input('AUX')
            self.assertEqual('rm_test', st._focused_nid())
            st.take_input('UP')  # ring index 0 ('Top')
            st.take_input('BACK')  # returns to center without popping state
            self.assertEqual('CENTER', st.live_widgets['rm_test'].selection)
            st.take_input('SELECT')
            self.assertEqual('Go', fake_game.game_vars['r_res'])

            # Draw headless
            surf = engine.create_surface((240, 160), transparent=True)
            st.update()
            st.draw(surf)

            # BACK now closes CustomUIState
            prev_len = len(state_ops)
            st.take_input('BACK')
            self.assertEqual(prev_len + 1, len(state_ops))

    def test_persistent_huds_save_load_and_open_ui_event(self):
        import pickle
        from app.engine.game_state import GameState
        from app.engine.ui.hud import draw_persistent_huds

        hud_scr = UIScreenPrefab(
            nid='my_hud',
            target='custom',
            width=64,
            height=20,
            elements=[PanelElement(nid='p', h_align='stretch', v_align='stretch', sprite=None, bg_color=[200, 30, 30, 255])],
        )
        DB.ui_screens.append(hud_scr)
        gs = GameState()
        gs.build_new()

        fake_event = SimpleNamespace(
            game=gs,
            unit=None,
            unit2=None,
            position=None,
            local_args={'tag': 'ok'},
            ui_overlays=[],
            foreground_ui_overlays=[],
            state='running',
            logger=logging.getLogger('test_hud'),
        )
        event_functions.show_ui(fake_event, 'my_hud', nid='h1', position=(4, 6), z_level=2, flags={'persistent'})
        self.assertEqual(1, len(gs.active_ui_huds))
        self.assertEqual('h1', gs.active_ui_huds[0]['nid'])

        # Pickle round-trip matching save.py
        s_dict, _ = gs.save()
        blob = pickle.dumps(s_dict['active_ui_huds'])
        restored_huds = pickle.loads(blob)
        gs2 = GameState()
        gs2.build_new()
        s_dict2, _ = gs2.save()
        s_dict2['active_ui_huds'] = restored_huds
        gs2.load(s_dict2)
        self.assertEqual(gs.active_ui_huds, gs2.active_ui_huds)

        # Draws onto gameplay surface, hidden on title_start
        gs2.state.load_states(['free'])
        surf = engine.create_surface((240, 160), transparent=True)
        draw_persistent_huds(surf, gs2)
        self.assertEqual((200, 30, 30, 255), tuple(surf.get_at((10, 10))))

        gs2.state.load_states(['title_start'])
        surf_title = engine.create_surface((240, 160), transparent=True)
        draw_persistent_huds(surf_title, gs2)
        self.assertEqual(0, surf_title.get_at((10, 10))[3])

        # hide_ui persistent removes it
        fake_event.game = gs2
        event_functions.hide_ui(fake_event, 'h1', flags={'persistent'})
        self.assertEqual([], gs2.active_ui_huds)

        # open_ui queues CustomUIState and pauses event
        event_functions.open_ui(fake_event, 'my_hud', args='k=val,n=2')
        self.assertEqual('paused', fake_event.state)
        self.assertEqual('my_hud', gs2.memory['custom_ui']['screen_nid'])
        self.assertEqual('val', gs2.memory['custom_ui']['local_args']['k'])

    def test_phase3_flow_screens_headless_opt_in_draw(self):
        from app.engine.chapter_title import ChapterTitleState
        from app.engine.game_over import GameOverState
        from app.engine.victory_screen import VictoryState
        from app.engine.title_screen import TitleMainState, TitleStartState
        from app.engine.promotion import PromotionChoiceState
        from app.engine.prep import PrepMainState
        from app.engine.base import BaseMainState, BaseSkillsManageState
        from app.engine.trade import TradeState
        from app.engine.menus import RadialMenu
        from app.editor.ui_editor.ui_assets import _SampleUnitProxy

        for target in (
            'chapter_title', 'game_over', 'victory', 'title_start', 'title_main',
            'promotion_choice', 'prep_main', 'base_main', 'base_skills_manage', 'trade',
        ):
            DB.ui_screens.append(UIScreenPrefab(
                nid=f'ov_{target}', target=target, width=100, height=40,
                elements=[PanelElement(nid='p', h_align='stretch', v_align='stretch', sprite=None, bg_color=[10, 180, 40, 255])],
            ))

        unit = _SampleUnitProxy(DB.units[0], DB)
        fake_game = SimpleNamespace(tilemap=None, camera=None, turncount=5, level=None, game_vars={}, get_money=lambda: 100)
        surf = engine.create_surface((240, 160), transparent=True)

        with patch('app.engine.chapter_title.game', fake_game):
            ct = ChapterTitleState('chapter_title')
            ct.title = 'Ch 1'
            ct.draw(surf)
        with patch('app.engine.game_over.game', fake_game):
            go = GameOverState('game_over')
            go.draw(surf)
        with patch('app.engine.victory_screen.game', fake_game), \
             patch('app.engine.state.MapState.draw', side_effect=lambda s: s, create=True):
            vic = VictoryState('victory')
            vic.num_frame = 20
            vic.mvp_name = 'Hero'
            vic.draw(surf)
        with patch('app.engine.title_screen.game', fake_game):
            TitleStartState('title_start').draw(surf)
            tm = TitleMainState('title_main')
            tm.position_x = 120
            tm.state = 'normal'
            tm.transition = 100
            tm.draw(surf)
        with patch('app.engine.promotion.game', fake_game):
            pc = PromotionChoiceState('promotion_choice')
            pc.started = True
            pc.unit = unit
            pc.class_options = [unit.klass]
            pc.menu = SimpleNamespace(get_current_index=lambda: 0)
            pc.draw(surf)
        with patch('app.engine.prep.game', fake_game), \
             patch('app.engine.state.State.draw', side_effect=lambda s: s, create=True):
            pm = PrepMainState('prep_main')
            pm.menu = RadialMenu('Fight', ['Units'])
            pm.active_modal = None
            pm.sub_menu = None
            pm.draw(surf)
        with patch('app.engine.base.game', fake_game), \
             patch('app.engine.state.State.draw', side_effect=lambda s: s, create=True):
            bm = BaseMainState('base_main')
            bm.bg = None
            bm.menu = None
            bm.draw(surf)
            bs = BaseSkillsManageState('base_skills_manage')
            bs.bg = None
            bs.unit = unit
            bs.equipped_skills = []
            bs.personal_skills = []
            bs.current_pane = 'personal'
            bs.personal_menu = None
            bs.class_menu = None
            bs.help_dialog = None
            bs.draw(surf)
        with patch('app.engine.trade.game', fake_game), \
             patch('app.engine.state.MapState.draw', side_effect=lambda s: s, create=True):
            tr = TradeState('trade')
            tr.initiator = unit
            tr.partner = unit
            tr.menu = None
            tr.draw(surf)

    def test_info_menu_help_dlgs_follow_moved_and_cross_page_slots(self):
        from app.data.database.ui_presets import create_info_menu_shell_preset
        from app.engine.info_menu.info_graph import InfoGraph
        from app.engine.info_menu.info_menu_state import InfoMenuState
        from app.engine.objects.unit import UnitObject

        shell = create_info_menu_shell_preset()
        # Page 1 (personal_data) includes an equipment slot shifted to x=120, y=10
        page1 = UIScreenPrefab(
            nid='p_stats_plus_eq',
            name='Stats+Eq',
            target='info_menu_page',
            enabled=True,
            page_id='personal_data',
            page_order=0,
            h_align='stretch',
            v_align='stretch',
            elements=[
                SlotElement(nid='eq_on_p1', slot_name='equipment', x=120, y=10, width=140, height=160),
            ],
        )
        # Page 2 (equipment) places the same equipment slot at x=0, y=0
        page2 = UIScreenPrefab(
            nid='p_eq_only',
            name='Equipment',
            target='info_menu_page',
            enabled=True,
            page_id='equipment',
            page_order=1,
            h_align='stretch',
            v_align='stretch',
            elements=[
                SlotElement(nid='eq_on_p2', slot_name='equipment', x=0, y=0, width=200, height=160),
            ],
        )
        # Page 3 (custom page_id) places a wexp slot at x=16, y=48
        page3 = UIScreenPrefab(
            nid='p_custom_wexp',
            name='Custom',
            target='info_menu_page',
            enabled=True,
            page_id='custom_combo',
            page_order=2,
            h_align='stretch',
            v_align='stretch',
            elements=[
                SlotElement(nid='wexp_on_custom', slot_name='wexp', x=16, y=48, width=200, height=48),
            ],
        )
        DB.ui_screens.append(shell)
        DB.ui_screens.append(page1)
        DB.ui_screens.append(page2)
        DB.ui_screens.append(page3)

        unit = UnitObject.from_prefab(DB.units[0])
        if not unit.wexp and DB.weapons:
            unit.wexp[DB.weapons[0].nid] = 31

        state = InfoMenuState('info_menu')
        state._init()
        state.unit = unit
        state.scroll_units = [unit]
        state.growth_flag = False
        state.info_graph = InfoGraph()
        state.info_flag = False
        state.bg = None
        state.logo = None
        state.mouse_indicator = SimpleNamespace(draw=lambda _s: None)
        state.build_arrows()
        state.transition = None
        state.transition_counter = 0
        state.transparency = 0
        state.scroll_offset_x = 0
        state.scroll_offset_y = 0
        state._refresh_pages(unit)
        state.reset_surfs()
        state.state = 'personal_data'
        state.info_graph.set_current_state('personal_data')

        fake_game = SimpleNamespace(
            tilemap=None, camera=None, game_vars={}, supports=SimpleNamespace(get_pairs=lambda _n: []),
            get_unit=lambda _n: None,
        )
        surf = engine.create_surface((384, 240))
        with patch('app.engine.info_menu.info_menu_state.game', fake_game):
            # Draw page 1 -> equipment slot BBs must land in 'personal_data' at shifted x (not 'equipment'!)
            state.draw(surf)
            p1_bbs = state.info_graph.registry['personal_data']
            p1_eq_xs = [bb.aabb[0] for bb in p1_bbs if bb.aabb[0] >= 200]
            self.assertGreater(len(p1_eq_xs), 0, 'Equipment slot on personal_data must register BBs in personal_data')

            # Switch to page 2 -> equipment slot BBs must land in 'equipment' at unshifted x (not poisoned by page 1!)
            state.state = 'equipment'
            state.info_graph.set_current_state('equipment')
            state.draw(surf)
            p2_bbs = state.info_graph.registry['equipment']
            p2_eq_xs = [bb.aabb[0] for bb in p2_bbs if 96 <= bb.aabb[0] < 160]
            self.assertGreater(len(p2_eq_xs), 0, 'Equipment slot on page 2 must register at page 2 x, not page 1 x')
            self.assertEqual(min(p1_eq_xs) - min(p2_eq_xs), 120)

            # Switch to custom page 3 -> both shell ('all') BBs AND moved wexp slot BBs must land in 'custom_combo'
            state.state = 'custom_combo'
            state.info_graph.set_current_state('custom_combo')
            state.draw(surf)
            p3_bbs = state.info_graph.registry['custom_combo']
            self.assertTrue(any(bb.aabb[0] < 96 for bb in p3_bbs), 'Shell help BBs must exist on custom page_id')
            self.assertTrue(any(bb.aabb[0] >= 100 and bb.aabb[1] >= 70 for bb in p3_bbs), 'Moved wexp slot BBs must register in custom_combo')


if __name__ == '__main__':
    unittest.main()
