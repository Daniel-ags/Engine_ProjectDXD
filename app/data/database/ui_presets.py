from __future__ import annotations

from typing import Callable, Dict

from app import constants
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


def create_unit_info_preset(nid: str = 'unit_info') -> UIScreenPrefab:
    """Editable clone matching UIView.create_unit_info (minimug)."""
    return UIScreenPrefab(
        nid=nid,
        name='Unit Info (Minimug)',
        desc='Overrides the map hover unit info window. Delete or disable to use the built-in renderer.',
        target='unit_info',
        enabled=True,
        design_width=constants.WINWIDTH,
        design_height=constants.WINHEIGHT,
        bounds_mode='map_viewport',
        h_align='left',
        v_align='top',
        x=0,
        y=0,
        width=122,
        height=48,
        width_mode='px',
        height_mode='px',
        elements=[
            SpriteElement(nid='bg', sprite='unit_info_bg', width=122, height=48),
            PortraitElement(
                nid='chibi',
                portrait_source='context_unit',
                display_mode='chibi',
                x=7,
                y=8,
                width=32,
                height=32,
            ),
            TextElement(
                nid='name',
                x=39,
                y=8,
                width=58,
                height=16,
                width_mode='px',
                height_mode='px',
                text='{unit_display_name}',
                font_mode='font',
                font='info',
                color='grey',
                text_align='center',
            ),
            SpriteElement(nid='hp_label', sprite='unit_info_hp', x=40, y=24, width=16, height=8),
            SpriteElement(nid='hp_slash', sprite='unit_info_slash', x=72, y=25, width=7, height=7),
            TextElement(
                nid='current_hp',
                x=52,
                y=20,
                width=20,
                height=16,
                width_mode='px',
                height_mode='px',
                text='{current_hp}',
                font_mode='font',
                font='info',
                color='grey',
                text_align='right',
            ),
            TextElement(
                nid='max_hp',
                x=78,
                y=20,
                width=18,
                height=16,
                width_mode='px',
                height_mode='px',
                text='{max_hp}',
                font_mode='font',
                font='info',
                color='grey',
                text_align='right',
            ),
            BarElement(
                nid='hp_bar',
                x=42,
                y=34,
                width=53,
                height=5,
                value_expr='current_hp',
                max_expr='max(1, max_hp)',
                bg_sprite='health_bar2_bg',
                fill_sprite='health_bar2',
                fill_offset_x=1,
                fill_offset_y=1,
            ),
            IconElement(
                nid='weapon_icon',
                x=98,
                y=16,
                width=16,
                height=16,
                icon_source='expr',
                expr='weapon',
            ),
        ],
    )


def create_tile_info_preset(nid: str = 'tile_info') -> UIScreenPrefab:
    """Editable clone matching UIView.build_tile_info (normal and destructible terrain)."""
    return UIScreenPrefab(
        nid=nid,
        name='Tile Info',
        desc='Overrides the map terrain info box. Includes groups for normal and destructible tiles.',
        target='tile_info',
        enabled=True,
        design_width=constants.WINWIDTH,
        design_height=constants.WINHEIGHT,
        bounds_mode='map_viewport',
        h_align='right',
        v_align='bottom',
        x=-5,
        y=-3,
        width=45,
        height=44,
        width_mode='px',
        height_mode='px',
        elements=[
            GroupElement(
                nid='normal_tile',
                condition='current_hp is None',
                h_align='stretch',
                v_align='stretch',
                children=[
                    SpriteElement(
                        nid='normal_bg',
                        sprite='tile_info_quick_opaque',
                        width=45,
                        height=44,
                        opacity=0.9,
                    ),
                    TextElement(
                        nid='tile_def',
                        x=18,
                        y=17,
                        width=23,
                        height=12,
                        width_mode='px',
                        height_mode='px',
                        text='{tile_def}',
                        font_mode='role',
                        font='small',
                        text_align='right',
                    ),
                    TextElement(
                        nid='tile_avoid',
                        x=18,
                        y=25,
                        width=23,
                        height=12,
                        width_mode='px',
                        height_mode='px',
                        text='{tile_avoid}',
                        font_mode='role',
                        font='small',
                        text_align='right',
                    ),
                ],
            ),
            GroupElement(
                nid='destructible_tile',
                condition='current_hp is not None',
                h_align='stretch',
                v_align='stretch',
                children=[
                    SpriteElement(
                        nid='destructible_bg',
                        sprite='tile_info_destructible_opaque',
                        width=45,
                        height=44,
                        opacity=0.9,
                    ),
                    SpriteElement(
                        nid='attackable_icon',
                        sprite='icon_attackable_terrain',
                        x=7,
                        y=21,
                        width=16,
                        height=16,
                    ),
                    TextElement(
                        nid='tile_hp',
                        x=20,
                        y=24,
                        width=16,
                        height=12,
                        width_mode='px',
                        height_mode='px',
                        text='{current_hp}',
                        font_mode='role',
                        font='small',
                        text_align='right',
                    ),
                ],
            ),
            TextElement(
                nid='terrain_name',
                x=0,
                y=6,
                width=45,
                height=16,
                width_mode='px',
                height_mode='px',
                text='{terrain_name}',
                font_mode='role',
                font='text',
                text_align='center',
            ),
        ],
    )


def create_obj_info_preset(nid: str = 'obj_info') -> UIScreenPrefab:
    """Editable clone matching UIView.build_obj_info (auto-sizing goal box)."""
    return UIScreenPrefab(
        nid=nid,
        name='Objective Info',
        desc='Overrides the map goal box. Auto-sizes to fit {objective_text}.',
        target='obj_info',
        enabled=True,
        design_width=constants.WINWIDTH,
        design_height=constants.WINHEIGHT,
        bounds_mode='map_viewport',
        h_align='right',
        v_align='top',
        x=-4,
        y=1,
        width=80,
        height=27,
        width_mode='auto',
        height_mode='auto',
        elements=[
            PanelElement(
                nid='bg',
                h_align='stretch',
                v_align='top',
                x=0,
                y=3,
                width=80,
                height=24,
                width_mode='auto',
                height_mode='auto',
                pad_x=10,
                pad_y=4,
                sprite='menu_bg_base',
                scale_mode='slice9',
                shimmer='menu_shimmer1',
                opacity=0.9,
                children=[
                    TextElement(
                        nid='objective',
                        h_align='center',
                        v_align='center',
                        text='{objective_text}',
                        font_mode='role',
                        font='text',
                        text_align='center',
                        line_spacing=16,
                    ),
                ],
            ),
            SpriteElement(
                nid='top_gem',
                sprite='combat_gem_blue',
                h_align='center',
                v_align='top',
                x=0,
                y=0,
                width=22,
                height=5,
                opacity=0.9,
            ),
        ],
    )


def create_ornate_banner_preset(nid: str = 'Custom Banner') -> UIScreenPrefab:
    """Responsive DXD ornate overlay example using safe_area and semantic font roles."""
    return UIScreenPrefab(
        nid=nid,
        name='Ornate Banner (Example)',
        desc='Responsive event overlay showcasing create_ornate_base_surf and semantic font roles.',
        target='custom',
        enabled=True,
        design_width=constants.WINWIDTH,
        design_height=constants.WINHEIGHT,
        bounds_mode='safe_area',
        h_align='center',
        v_align='top',
        x=0,
        y=8,
        width=184,
        height=32,
        width_mode='px',
        height_mode='px',
        elements=[
            PanelElement(
                nid='frame',
                h_align='stretch',
                v_align='stretch',
                sprite='menu_bg_base',
                gems='diagonal',
                gem_type='small',
                opacity=0.9,
                children=[
                    TextElement(
                        nid='label',
                        h_align='center',
                        v_align='center',
                        text='Custom Banner',
                        font_mode='role',
                        font='ui_banner',
                        text_align='center',
                    ),
                ],
            ),
        ],
    )


def create_info_menu_shell_preset(nid: str = 'info_menu_shell') -> UIScreenPrefab:
    """Responsive Info Menu shell with custom-sliced 96x86 background and slots."""
    return UIScreenPrefab(
        nid=nid,
        name='Info Menu Shell (384×240)',
        desc='Overrides the Info Menu frame. Slices info_menu_background preserving the 96×86 portrait corner.',
        target='info_menu',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='screen',
        h_align='stretch',
        v_align='stretch',
        elements=[
            SpriteElement(
                nid='bg',
                source='panorama',
                sprite='info_menu_background',
                scale_mode='custom_slice',
                slice_l=96,
                slice_t=86,
                slice_r=0,
                slice_b=0,
                h_align='stretch',
                v_align='stretch',
            ),
            GroupElement(
                nid='left_column',
                x=0,
                y=0,
                width=96,
                v_align='stretch',
                children=[
                    SlotElement(nid='portrait', slot_name='portrait', x=8, y=8, width=80, height=72, placeholder_label='Portrait'),
                    TextElement(
                        nid='unit_name',
                        x=4,
                        y=80,
                        width=88,
                        height=16,
                        width_mode='px',
                        text='{unit_display_name}',
                        font_mode='role',
                        font='ui_info',
                        text_align='center',
                        help_text='{unit_desc}',
                    ),
                    TextElement(
                        nid='class_name',
                        x=8,
                        y=102,
                        width=80,
                        height=16,
                        width_mode='px',
                        text='{class_name}',
                        font_mode='role',
                        font='ui_info',
                        help_text='{class_desc}',
                    ),
                    TextElement(
                        nid='lv_exp',
                        x=8,
                        y=118,
                        width=80,
                        height=16,
                        width_mode='px',
                        text='Lv {level}  E {exp}',
                        font_mode='role',
                        font='ui_info',
                        color='yellow',
                        help_text='{lv_desc}',
                    ),
                    SlotElement(nid='hp_section', slot_name='hp_section', x=8, y=136, width=64, height=16, placeholder_label='HP'),
                    SlotElement(nid='map_sprite', slot_name='map_sprite', x=64, y=104, width=32, height=32, placeholder_label='Sprite'),
                ],
            ),
            GroupElement(
                nid='header_group',
                h_align='stretch',
                x=96,
                margin_right=8,
                y=0,
                height=24,
                children=[
                    SlotElement(nid='page_arrows', slot_name='page_arrows', h_align='stretch', x=6, margin_right=36, y=3, height=16, placeholder_label='Arrows'),
                    SlotElement(nid='page_header', slot_name='page_header', h_align='center', y=4, width=104, height=16, placeholder_label='Title'),
                    TextElement(
                        nid='page_counter',
                        h_align='right',
                        x=-4,
                        y=6,
                        text='{page_counter}',
                        font_mode='role',
                        font='small',
                        text_align='right',
                    ),
                ],
            ),
            SlotElement(
                nid='page_content',
                slot_name='page_content',
                h_align='stretch',
                v_align='stretch',
                x=96,
                y=24,
                margin_right=4,
                margin_bottom=4,
                placeholder_label='Page Content',
            ),
        ],
        resolution_overrides=[
            UIResolutionOverride(
                nid='compact_gba',
                max_width=240,
                target_nid='header_group',
                overrides={'margin_right': 0},
            ),
            UIResolutionOverride(
                nid='compact_content',
                max_width=240,
                target_nid='page_content',
                overrides={'margin_right': 0, 'margin_bottom': 0},
            ),
        ],
    )


def create_info_page_stats_preset(nid: str = 'info_page_stats') -> UIScreenPrefab:
    """Declarative Personal Data / Stats Info Menu page using a 2-column Repeater and DXD stat_color."""
    return UIScreenPrefab(
        nid=nid,
        name='Personal Data',
        desc='Custom Info Menu stats page powered by RepeaterElement and stat_color(). Press AUX to toggle growths.',
        target='info_menu_page',
        enabled=True,
        page_id='personal_data',
        page_order=0,
        page_logo='info_title_personal_data',
        design_width=288,
        design_height=216,
        h_align='stretch',
        v_align='stretch',
        pad_x=4,
        pad_y=4,
        elements=[
            RepeaterElement(
                nid='stats_grid',
                items_expr='stat_rows',
                item_var='entry',
                index_var='idx',
                layout_mode='grid',
                grid_columns=2,
                grid_cell_w=64,
                grid_cell_h=16,
                spacing_x=4,
                spacing_y=2,
                h_align='stretch',
                v_align='stretch',
                children=[
                    GroupElement(
                        nid='stat_row',
                        width=64,
                        height=16,
                        h_align='stretch',
                        help_text='{e:entry["desc"]}',
                        children=[
                            TextElement(
                                nid='stat_name',
                                x=2,
                                y=0,
                                text='{e:entry["name"]}',
                                font_mode='role',
                                font='ui_info',
                                color='yellow',
                                color_expr='stat_color(entry["nid"])',
                            ),
                            TextElement(
                                nid='stat_val',
                                h_align='right',
                                x=-2,
                                y=0,
                                text='{e:entry["display"]}',
                                font_mode='role',
                                font='ui_info',
                                color='blue',
                                text_align='right',
                            ),
                        ],
                    ),
                ],
            ),
        ],
        resolution_overrides=[
            UIResolutionOverride(
                nid='wide_stats',
                min_width=220,
                target_nid='stats_grid',
                overrides={'grid_cell_w': 108, 'spacing_x': 12},
            ),
        ],
    )


def create_info_page_skills_preset(nid: str = 'info_page_skills') -> UIScreenPrefab:
    """Declarative DXD Skills Info Menu page splitting unique, class, status, and personal skills."""
    def _skill_section(prefix: str, title: str, items_expr: str, cols: int, max_items: int) -> GroupElement:
        return GroupElement(
            nid=f'{prefix}_section',
            layout_mode='list_v',
            spacing_y=2,
            h_align='stretch',
            height_mode='auto',
            children=[
                TextElement(
                    nid=f'{prefix}_label',
                    text=title,
                    font_mode='role',
                    font='small',
                    color='yellow',
                ),
                RepeaterElement(
                    nid=f'{prefix}_grid',
                    items_expr=items_expr,
                    item_var='entry',
                    index_var='idx',
                    max_items=max_items,
                    layout_mode='grid',
                    grid_columns=cols,
                    grid_cell_w=20,
                    grid_cell_h=20,
                    spacing_x=2,
                    spacing_y=2,
                    h_align='stretch',
                    height_mode='auto',
                    children=[
                        IconElement(
                            nid=f'{prefix}_icon',
                            icon_source='expr',
                            expr='entry',
                            width=16,
                            height=16,
                            help_text='{e:entry.desc or entry.name}',
                        ),
                    ],
                ),
            ],
        )

    return UIScreenPrefab(
        nid=nid,
        name='Skills',
        desc='DXD Skills page using RepeaterElement grids for unique, class, status, and personal skills.',
        target='info_menu_page',
        enabled=True,
        page_id='skills',
        page_order=3,
        page_logo='skills',
        design_width=288,
        design_height=216,
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=4,
        layout_mode='list_v',
        spacing_y=4,
        elements=[
            _skill_section('unique', 'Unique', 'unique_skills', 1, 1),
            _skill_section('class', 'Class', 'class_skills', 4, 4),
            _skill_section('status', 'Status', 'status_skills', 6, 6),
            _skill_section('personal', 'Personal ({e:len(personal_skills)}/{max_skills})', 'personal_skills', 6, 12),
        ],
    )


def create_info_page_equipment_preset(nid: str = 'info_page_equipment') -> UIScreenPrefab:
    """Declarative Equipment & Combat Stats Info Menu page editable piece by piece."""
    def _stat_pair(prefix: str, label: str, val_expr: str, help_expr: str, x: int, y: int) -> GroupElement:
        return GroupElement(
            nid=f'{prefix}_row',
            x=x,
            y=y,
            width=120,
            height=16,
            help_text=help_expr,
            children=[
                TextElement(nid=f'{prefix}_lbl', x=0, y=0, text=label, font_mode='role', font='ui_info', color='yellow'),
                TextElement(nid=f'{prefix}_val', h_align='right', x=-4, y=0, text=val_expr, font_mode='role', font='ui_info', text_align='right'),
            ],
        )

    return UIScreenPrefab(
        nid=nid,
        name='Equipment',
        desc='Editable Equipment & Combat Stats Info Menu page using RepeaterElement and rich ItemHelpDialog.',
        target='info_menu_page',
        enabled=True,
        page_id='equipment',
        page_order=1,
        page_logo='info_title_items',
        design_width=278,
        design_height=199,
        h_align='stretch',
        v_align='stretch',
        elements=[
            RepeaterElement(
                nid='items_list',
                items_expr='equipment_rows',
                item_var='entry',
                index_var='idx',
                x=8,
                y=6,
                width=262,
                height=104,
                layout_mode='list_v',
                spacing_y=2,
                max_items=6,
                children=[
                    GroupElement(
                        nid='item_row',
                        width=240,
                        height=16,
                        help_text='{e:entry["help_token"]}',
                        children=[
                            IconElement(nid='item_icon', icon_source='expr', expr='entry["item"]', x=0, y=0, width=16, height=16),
                            TextElement(nid='item_name', x=20, y=0, text='{e:entry["name"]}', font_mode='role', font='ui_info'),
                            TextElement(nid='item_uses', h_align='right', x=-4, y=0, text='{e:entry["uses_text"]}', font_mode='role', font='ui_info', color='blue', text_align='right'),
                        ],
                    ),
                ],
            ),
            PanelElement(nid='combat_divider', x=8, y=120, width=262, height=1, sprite=None, bg_color=[100, 90, 80, 255]),
            _stat_pair('atk', 'Atk', '{combat_atk}', '{atk_desc}', 8, 130),
            _stat_pair('hit', 'Hit', '{combat_hit}', '{hit_desc}', 8, 150),
            _stat_pair('crit', 'Crit', '{combat_crit}', '{crit_desc}', 8, 170),
            _stat_pair('avoid', 'Avoid', '{combat_avoid}', '{avoid_desc}', 142, 130),
            _stat_pair('as', 'AS', '{combat_as}', '{as_desc}', 142, 150),
            _stat_pair('rng', 'Rng', '{combat_rng}', '{rng_desc}', 142, 170),
        ],
    )


def create_info_page_supports_preset(nid: str = 'info_page_supports') -> UIScreenPrefab:
    """Declarative Weapon Ranks & Supports Info Menu page editable piece by piece."""
    return UIScreenPrefab(
        nid=nid,
        name='Supports & WEXP',
        desc='Editable Weapon Mastery and Support Partners page using RepeaterElement.',
        target='info_menu_page',
        enabled=True,
        page_id='supports_wlvl',
        page_order=2,
        page_logo='info_title_weapon',
        design_width=278,
        design_height=199,
        h_align='stretch',
        v_align='stretch',
        elements=[
            RepeaterElement(
                nid='wexp_grid',
                items_expr='wexp_rows',
                item_var='entry',
                index_var='idx',
                x=8,
                y=6,
                width=262,
                height=44,
                layout_mode='grid',
                grid_columns=2,
                grid_cell_w=126,
                grid_cell_h=18,
                spacing_x=8,
                spacing_y=4,
                max_items=4,
                children=[
                    GroupElement(
                        nid='wexp_row',
                        width=126,
                        height=18,
                        help_text='{e:entry["desc"]}',
                        children=[
                            IconElement(nid='wexp_icon', icon_source='expr', expr='entry["weapon_obj"]', x=0, y=0, width=16, height=16),
                            BarElement(
                                nid='wexp_bar',
                                x=20,
                                y=6,
                                width=76,
                                height=5,
                                value_expr='entry["progress_pct"]',
                                max_expr='100',
                                bg_sprite=None,
                                fill_sprite=None,
                                bg_color=[48, 44, 58, 220],
                                fill_color=[96, 196, 255, 255],
                            ),
                            TextElement(nid='wexp_rank', h_align='right', x=-2, y=0, text='{e:entry["rank"]}', font_mode='role', font='ui_info', color='blue', text_align='right'),
                        ],
                    ),
                ],
            ),
            RepeaterElement(
                nid='supports_grid',
                items_expr='support_rows',
                item_var='entry',
                index_var='idx',
                x=8,
                y=62,
                width=262,
                height=120,
                layout_mode='grid',
                grid_columns=2,
                grid_cell_w=126,
                grid_cell_h=18,
                spacing_x=8,
                spacing_y=4,
                max_items=6,
                children=[
                    GroupElement(
                        nid='support_row',
                        width=126,
                        height=18,
                        help_text='{e:entry["affinity_desc"]}',
                        children=[
                            IconElement(nid='sup_affinity', icon_source='expr', expr='entry["affinity"]', x=0, y=0, width=16, height=16),
                            TextElement(nid='sup_name', x=18, y=0, text='{e:entry["partner_name"]}', font_mode='role', font='narrow'),
                            TextElement(nid='sup_rank', h_align='right', x=-4, y=0, text='{e:entry["rank"]}', font_mode='role', font='ui_info', color='yellow', text_align='right'),
                        ],
                    ),
                ],
            ),
        ],
    )


def create_objective_menu_preset(nid: str = 'objective_menu') -> UIScreenPrefab:
    """Responsive Objective Menu combining slots with a 2-column party count grid."""
    return UIScreenPrefab(
        nid=nid,
        name='Objective Menu (Responsive)',
        desc='Overrides the Status / Objective menu with anchored panels and a Repeater grid for party counts.',
        target='objective_menu',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=6,
        elements=[
            PanelElement(
                nid='header_bar',
                h_align='stretch',
                v_align='top',
                height=32,
                sprite='menu_bg_base',
                gems='diagonal',
                opacity=0.92,
                pad_x=10,
                pad_y=6,
                children=[
                    TextElement(nid='chapter_title', h_align='left', v_align='center', text='{chapter_name}', font_mode='role', font='chapter'),
                    TextElement(nid='seed_txt', h_align='right', v_align='center', text='Turn {turncount}   {money}G   {playtime}', font_mode='role', font='ui_info', color='yellow', text_align='right'),
                ],
            ),
            PanelElement(
                nid='conditions_panel',
                h_align='stretch',
                v_align='stretch',
                x=0,
                y=40,
                margin_right=124,
                margin_bottom=4,
                sprite='menu_bg_base',
                opacity=0.9,
                pad_x=6,
                pad_y=6,
                children=[
                    SlotElement(nid='conditions_table', slot_name='conditions_table', h_align='stretch', v_align='stretch', placeholder_label='Conditions Table'),
                ],
            ),
            RepeaterElement(
                nid='party_grid',
                items_expr='party_boxes',
                layout_mode='grid',
                grid_columns=2,
                grid_cell_w=56,
                grid_cell_h=24,
                spacing_x=4,
                spacing_y=4,
                h_align='right',
                v_align='top',
                x=0,
                y=40,
                width=116,
                height=52,
                children=[
                    PanelElement(
                        nid='party_card',
                        h_align='stretch',
                        v_align='stretch',
                        sprite='menu_bg_base',
                        pad_x=4,
                        pad_y=4,
                        children=[
                            TextElement(nid='p_lbl', h_align='left', v_align='center', text='{e:entry["label"]}', font_mode='role', font='small', color='yellow'),
                            TextElement(nid='p_cnt', h_align='right', v_align='center', text='{e:entry["count"]}', font_mode='role', font='ui_info', color='blue', text_align='right'),
                        ],
                    ),
                ],
            ),
            PanelElement(
                nid='leader_panel',
                h_align='right',
                v_align='bottom',
                x=0,
                y=-4,
                width=116,
                height=56,
                sprite='menu_bg_white',
                opacity=0.95,
                pad_x=6,
                pad_y=6,
                children=[
                    SlotElement(nid='leader_sprite', slot_name='leader_map_sprite', x=0, y=4, width=32, height=32, placeholder_label='Leader'),
                    TextElement(nid='leader_name', x=34, y=2, text='{unit_display_name}', font_mode='role', font='ui_info'),
                    TextElement(nid='leader_hp', x=34, y=18, text='HP {current_hp}/{max_hp}', font_mode='role', font='ui_info', color='blue'),
                ],
            ),
        ],
    )


def create_attack_info_preset(nid: str = 'attack_info') -> UIScreenPrefab:
    """Compact combat forecast panel with weapon icon and advantage arrow slots."""
    return UIScreenPrefab(
        nid=nid,
        name='Attack Forecast (Compact)',
        desc='Overrides the battle forecast window. Uses slots for dynamic weapon icons and triangle arrows.',
        target='attack_info',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='map_viewport',
        h_align='left',
        v_align='top',
        x=4,
        y=4,
        width=112,
        height=104,
        elements=[
            PanelElement(
                nid='bg',
                h_align='stretch',
                v_align='stretch',
                sprite='menu_bg_base',
                gems='top_left',
                opacity=0.92,
                pad_x=6,
                pad_y=6,
                children=[
                    TextElement(nid='atk_name', x=20, y=0, width=76, width_mode='px', text='{attacker_name}', font_mode='role', font='ui_combat', text_align='center'),
                    SlotElement(nid='atk_icon', slot_name='attacker_weapon_icon', x=0, y=0, width=16, height=16, placeholder_label='W1'),
                    SlotElement(nid='atk_arrow', slot_name='attacker_adv_arrow', x=12, y=6, width=7, height=10, placeholder_label='^'),
                    TextElement(nid='row_hp', h_align='stretch', y=20, text='{e_hp}   HP   {hp}', font_mode='role', font='ui_combat', text_align='center'),
                    TextElement(nid='row_mt', h_align='stretch', y=36, text='{e_mt}   Mt   {mt}', font_mode='role', font='ui_combat', text_align='center'),
                    TextElement(nid='row_hit', h_align='stretch', y=52, text='{e_hit}  Hit  {hit}', font_mode='role', font='ui_combat', text_align='center'),
                    TextElement(nid='row_crit', condition='crit_flag', h_align='stretch', y=66, text='{e_crit}  Crt  {crit}', font_mode='role', font='small', color='yellow', text_align='center'),
                    TextElement(nid='def_name', x=0, y=76, width=76, width_mode='px', text='{defender_name}', font_mode='role', font='small', text_align='center'),
                    SlotElement(nid='def_icon', slot_name='defender_weapon_icon', h_align='right', v_align='bottom', width=16, height=16, placeholder_label='W2'),
                    SlotElement(nid='def_arrow', slot_name='defender_adv_arrow', h_align='right', v_align='bottom', x=-12, width=7, height=10, placeholder_label='v'),
                ],
            ),
        ],
    )


def create_item_description_preset(nid: str = 'item_description') -> UIScreenPrefab:
    """Ornate item description and weapon stat panel."""
    return UIScreenPrefab(
        nid=nid,
        name='Item Description (Ornate)',
        desc='Overrides the weapon/item hover panel using ornate DXD gems and the item_deltas slot.',
        target='item_description',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='map_viewport',
        h_align='right',
        v_align='bottom',
        x=-8,
        y=-8,
        width=112,
        height=64,
        elements=[
            PanelElement(
                nid='bg',
                h_align='stretch',
                v_align='stretch',
                sprite='menu_bg_base',
                gems='all',
                gem_type='small',
                opacity=0.92,
                pad_x=8,
                pad_y=8,
                children=[
                    SlotElement(nid='item_icon', slot_name='item_icon', x=0, y=0, width=16, height=16, placeholder_label='Ic'),
                    TextElement(nid='item_name', x=20, y=0, text='{item_name}', font_mode='role', font='ui_combat'),
                    SlotElement(nid='wtype_icon', slot_name='weapon_type_icon', h_align='right', y=0, width=16, height=16, placeholder_label='WT'),
                    GroupElement(
                        nid='weapon_stats',
                        condition='is_weapon and available',
                        h_align='stretch',
                        y=18,
                        height=30,
                        children=[
                            TextElement(nid='atk', x=0, y=0, text='Atk {damage}', font_mode='role', font='ui_combat', color='blue'),
                            TextElement(nid='hit', x=0, y=14, text='Hit {accuracy}', font_mode='role', font='ui_combat', color='blue'),
                            TextElement(nid='crit', h_align='right', y=0, text='Crt {crit}', font_mode='role', font='ui_combat', color='blue', text_align='right'),
                            TextElement(nid='avo', h_align='right', y=14, text='Avo {avoid}', font_mode='role', font='ui_combat', color='blue', text_align='right'),
                            SlotElement(nid='deltas', slot_name='item_deltas', h_align='stretch', v_align='stretch', placeholder_label='Deltas'),
                        ],
                    ),
                    TextElement(
                        nid='desc',
                        condition='not (is_weapon and available)',
                        h_align='stretch',
                        y=18,
                        height=30,
                        wrap=True,
                        line_spacing=12,
                        text='{item_desc}',
                        font_mode='role',
                        font='small',
                    ),
                ],
            ),
        ],
    )


def create_level_up_preset(nid: str = 'level_up') -> UIScreenPrefab:
    """Responsive Level Up screen with a 2-column Repeater over level_up_stats."""
    return UIScreenPrefab(
        nid=nid,
        name='Level Up (Responsive)',
        desc='Overrides LevelUpScreen with a responsive stat grid, portrait slot, and animations slot.',
        target='level_up',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='screen',
        h_align='stretch',
        v_align='stretch',
        elements=[
            SlotElement(nid='portrait', slot_name='portrait', h_align='right', v_align='bottom', x=-4, y=0, width=96, height=80, placeholder_label='Portrait'),
            PanelElement(
                nid='card',
                h_align='left',
                v_align='bottom',
                x=6,
                y=-8,
                width=168,
                height=104,
                sprite='menu_bg_base',
                gems='diagonal',
                opacity=0.95,
                pad_x=8,
                pad_y=8,
                children=[
                    TextElement(nid='class_lbl', x=0, y=0, text='{class_name}', font_mode='role', font='ui_level_up'),
                    TextElement(nid='lv_lbl', h_align='right', y=0, text='Lv {display_level}', font_mode='role', font='ui_level_up', color='yellow', text_align='right'),
                    RepeaterElement(
                        nid='stats_rep',
                        items_expr='level_up_stats',
                        layout_mode='grid',
                        grid_columns=2,
                        grid_cell_w=72,
                        grid_cell_h=16,
                        spacing_x=6,
                        spacing_y=2,
                        h_align='stretch',
                        y=20,
                        height=70,
                        children=[
                            GroupElement(
                                nid='lu_row',
                                h_align='stretch',
                                height=16,
                                children=[
                                    TextElement(nid='lu_name', x=0, y=0, text='{e:entry["name"]}', font_mode='role', font='ui_level_up', color='yellow', color_expr='entry["color"]'),
                                    TextElement(nid='lu_val', h_align='right', x=-18, y=0, text='{e:entry["value"]}', font_mode='role', font='ui_level_up', color='blue', text_align='right'),
                                    TextElement(nid='lu_gain', h_align='right', x=0, y=0, text='{e:entry["gain_text"]}', font_mode='role', font='small', color='green', text_align='right'),
                                ],
                            ),
                        ],
                    ),
                ],
            ),
            SlotElement(nid='animations', slot_name='animations', h_align='stretch', v_align='stretch', placeholder_label='Animations'),
        ],
        resolution_overrides=[
            UIResolutionOverride(
                nid='compact_card',
                max_width=240,
                target_nid='card',
                overrides={'width': 152},
            ),
            UIResolutionOverride(
                nid='compact_cell',
                max_width=240,
                target_nid='stats_rep',
                overrides={'grid_cell_w': 64, 'spacing_x': 4},
            ),
        ],
    )


def create_skill_swap_preset(nid: str = 'skill_swap_levelup') -> UIScreenPrefab:
    """Responsive DXD Skill Swap Level Up overlay using built-in interactive menu slots."""
    return UIScreenPrefab(
        nid=nid,
        name='Skill Swap (DXD)',
        desc='Overrides SkillSwapLevelUpState using slots for the equipped menu, hints, and confirm dialog.',
        target='skill_swap_levelup',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=8,
        elements=[
            PanelElement(
                nid='new_skill_panel',
                h_align='left',
                v_align='stretch',
                width=112,
                margin_bottom=30,
                sprite='menu_bg_base',
                gems='top_left',
                opacity=0.92,
                pad_x=6,
                pad_y=6,
                children=[
                    TextElement(nid='hdr', h_align='center', y=0, text='New Skill Learned', font_mode='role', font='ui_level_up', color='green', text_align='center'),
                    SlotElement(nid='new_icon', slot_name='new_skill_icon', x=0, y=16, width=16, height=16, placeholder_label='Sk'),
                    TextElement(nid='new_name', x=20, y=16, width=80, width_mode='px', text='{new_skill_name}', font_mode='role', font='narrow'),
                    TextElement(nid='new_desc', h_align='stretch', y=36, height=64, wrap=True, line_spacing=11, text='{new_skill_desc}', font_mode='role', font='narrow'),
                ],
            ),
            SlotElement(nid='button_hints', slot_name='button_hints', h_align='left', v_align='bottom', width=112, height=24, placeholder_label='Buttons'),
            PanelElement(
                nid='equipped_panel',
                h_align='stretch',
                v_align='stretch',
                x=118,
                margin_right=0,
                margin_bottom=0,
                sprite='menu_bg_base',
                gems='top_left',
                opacity=0.92,
                pad_x=6,
                pad_y=6,
                children=[
                    TextElement(nid='eq_hdr', x=2, y=0, text='Skills', font_mode='role', font='ui_level_up', color='yellow'),
                    TextElement(nid='slots_lbl', h_align='right', x=-2, y=0, text='Slots: {slots_count}', font_mode='role', font='ui_level_up', text_align='right'),
                    SlotElement(nid='equipped_menu', slot_name='equipped_menu', h_align='stretch', v_align='stretch', y=18, placeholder_label='Equipped Menu'),
                ],
            ),
            SlotElement(nid='confirm_dialog', slot_name='confirm_dialog', condition='confirming', h_align='center', v_align='center', width=136, height=56, placeholder_label='Confirm Dialog'),
        ],
    )


def create_custom_interactive_menu_preset(nid: str = 'custom_menu') -> UIScreenPrefab:
    """Example interactive CustomUIState screen with Menu, Buttons, and HelpInspector tooltips."""
    return UIScreenPrefab(
        nid=nid,
        name='Custom Menu (Interactive)',
        desc='Interactive screen opened via `open_ui`. Press INFO (R) to inspect help_text tooltips.',
        target='custom',
        enabled=True,
        transparent=True,
        allow_back=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='center',
        v_align='center',
        width=184,
        height=120,
        elements=[
            PanelElement(
                nid='frame',
                h_align='stretch',
                v_align='stretch',
                sprite='menu_bg_base',
                gems='all',
                opacity=0.95,
                pad_x=8,
                pad_y=8,
                children=[
                    TextElement(nid='title', h_align='center', y=0, text='Custom Menu', font_mode='role', font='ui_banner', color='yellow', text_align='center'),
                    MenuElement(
                        nid='choices',
                        x=0,
                        y=18,
                        width=96,
                        height=64,
                        menu_style='choice',
                        options=['opt_a|Option A', 'opt_b|Option B', 'opt_c|Option C'],
                        result_var='custom_choice',
                        help_text='Pick an option using Up/Down and press Select.',
                    ),
                    ButtonElement(
                        nid='btn_close',
                        h_align='right',
                        v_align='bottom',
                        width=64,
                        height=24,
                        label='Close',
                        action_type='back',
                        help_text='Return to the previous state.',
                    ),
                ],
            ),
        ],
    )


def create_prep_main_preset(nid: str = 'prep_main') -> UIScreenPrefab:
    """Responsive DXD PrepMainState overlay using RadialMenuElement with breakpoint radii."""
    return UIScreenPrefab(
        nid=nid,
        name='Prep Main (Radial Menu)',
        desc='Overrides PrepMainState and drives the live DXD RadialMenu with anchored center and responsive radii.',
        target='prep_main',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='screen',
        h_align='stretch',
        v_align='stretch',
        elements=[
            PanelElement(
                nid='title_box',
                h_align='center',
                v_align='top',
                y=6,
                width=120,
                height=24,
                sprite='menu_bg_base',
                opacity=0.9,
                children=[
                    TextElement(nid='title_lbl', h_align='center', v_align='center', text='{title_text}', font_mode='role', font='ui_prep', color='yellow', text_align='center'),
                ],
            ),
            RadialMenuElement(
                nid='prep_radial',
                h_align='center',
                v_align='center',
                width=260,
                height=172,
                center_option='Fight',
                ring_options=['Units', 'Inventory', 'Save', 'System', 'Quit', 'Market', 'Support', 'Map'],
                radius_x=112,
                radius_y=68,
            ),
            SlotElement(nid='sub_menu', slot_name='sub_menu', h_align='center', v_align='center', width=128, height=72, placeholder_label='Sub Menu'),
        ],
        resolution_overrides=[
            UIResolutionOverride(
                nid='gba_radial',
                max_width=240,
                target_nid='prep_radial',
                overrides={'width': 210, 'height': 140, 'radius_x': 82, 'radius_y': 58},
            ),
        ],
    )


def create_promotion_choice_preset(nid: str = 'promotion_choice') -> UIScreenPrefab:
    """Responsive two-stage DXD PromotionChoiceState layout with BattlePreviewElement."""
    return UIScreenPrefab(
        nid=nid,
        name='Promotion Choice (DXD)',
        desc='Overrides PromotionChoiceState (Stage 1 class picker + Stage 2 stat bonuses) with BattlePreview.',
        target='promotion_choice',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=6,
        elements=[
            SlotElement(nid='platforms', slot_name='platforms', h_align='right', v_align='bottom', y=-56, width=168, height=40, placeholder_label='Platforms'),
            BattlePreviewElement(nid='preview', h_align='right', v_align='center', x=-8, y=-16, width=144, height=104, unit_expr='unit', class_expr='preview_class', offset_x=26, offset_y=0),
            GroupElement(
                nid='stage1',
                condition='not in_details',
                h_align='stretch',
                v_align='stretch',
                children=[
                    SlotElement(nid='header', slot_name='header', x=0, y=0, width=112, height=24, placeholder_label='Header'),
                    SlotElement(nid='class_menu', slot_name='class_menu', x=0, y=28, width=112, height=84, placeholder_label='Class Menu'),
                    SlotElement(nid='description', slot_name='description', h_align='stretch', v_align='bottom', height=44, placeholder_label='Description'),
                ],
            ),
            GroupElement(
                nid='stage2',
                condition='in_details',
                h_align='stretch',
                v_align='stretch',
                children=[
                    SlotElement(nid='name_card', slot_name='name_card', h_align='center', y=0, width=136, height=24, placeholder_label='Class Name'),
                    SlotElement(nid='skill_card', slot_name='skill_card', x=0, y=30, width=116, height=72, placeholder_label='Skills & WEXP'),
                    SlotElement(nid='stat_bonuses', slot_name='stat_bonuses', h_align='stretch', v_align='bottom', height=44, placeholder_label='Stat Bonuses'),
                    SlotElement(nid='inspector', slot_name='inspector', h_align='stretch', v_align='stretch', placeholder_label='Inspector'),
                    SlotElement(nid='confirm_dialog', slot_name='confirm_dialog', condition='confirming', h_align='center', v_align='center', width=144, height=56, placeholder_label='Confirm'),
                ],
            ),
        ],
    )


def create_title_start_preset(nid: str = 'title_start') -> UIScreenPrefab:
    """Responsive Title Start screen with centered logo and press-start slots."""
    return UIScreenPrefab(
        nid=nid,
        name='Title Start (Responsive)',
        desc='Overrides TitleStartState with anchored background, particles, logo, and press-start prompt.',
        target='title_start',
        enabled=True,
        design_width=384,
        design_height=240,
        h_align='stretch',
        v_align='stretch',
        elements=[
            SlotElement(nid='background', slot_name='background', h_align='stretch', v_align='stretch', placeholder_label='Background'),
            SlotElement(nid='particles', slot_name='particles', h_align='stretch', v_align='stretch', placeholder_label='Particles'),
            SlotElement(nid='logo', slot_name='logo', h_align='center', v_align='center', y=-28, width=200, height=72, placeholder_label='Logo'),
            SlotElement(nid='press_start', slot_name='press_start', h_align='center', v_align='bottom', y=-28, width=128, height=20, placeholder_label='Press Start'),
            TextElement(nid='attribution', x=6, v_align='bottom', y=-4, text='{attribution}', font_mode='role', font='text'),
        ],
    )


def create_title_main_preset(nid: str = 'title_main') -> UIScreenPrefab:
    """Responsive Title Main menu screen."""
    return UIScreenPrefab(
        nid=nid,
        name='Title Main (Responsive)',
        desc='Overrides TitleMainState with a centered main menu slot.',
        target='title_main',
        enabled=True,
        design_width=384,
        design_height=240,
        h_align='stretch',
        v_align='stretch',
        elements=[
            SlotElement(nid='background', slot_name='background', h_align='stretch', v_align='stretch', placeholder_label='Background'),
            SlotElement(nid='particles', slot_name='particles', h_align='stretch', v_align='stretch', placeholder_label='Particles'),
            SlotElement(nid='main_menu', slot_name='main_menu', h_align='center', v_align='center', width=144, height=112, placeholder_label='Main Menu'),
        ],
    )


def create_chapter_title_preset(nid: str = 'chapter_title') -> UIScreenPrefab:
    """Responsive Chapter Title screen."""
    return UIScreenPrefab(
        nid=nid,
        name='Chapter Title (Responsive)',
        desc='Overrides ChapterTitleState with centered sigil, ribbon, and banner slots.',
        target='chapter_title',
        enabled=True,
        design_width=384,
        design_height=240,
        h_align='stretch',
        v_align='stretch',
        elements=[
            SlotElement(nid='background', slot_name='background', h_align='stretch', v_align='stretch', placeholder_label='Background'),
            SlotElement(nid='sigil', slot_name='sigil', h_align='center', v_align='center', width=128, height=128, placeholder_label='Sigil'),
            SlotElement(nid='ribbon', slot_name='ribbon', h_align='center', v_align='center', width=240, height=32, placeholder_label='Ribbon'),
            SlotElement(nid='banner', slot_name='banner', h_align='center', v_align='center', width=240, height=32, placeholder_label='Banner'),
        ],
    )


def create_game_over_preset(nid: str = 'game_over') -> UIScreenPrefab:
    """Responsive Game Over screen."""
    return UIScreenPrefab(
        nid=nid,
        name='Game Over (Responsive)',
        desc='Overrides GameOverState with centered game-over title sprite.',
        target='game_over',
        enabled=True,
        design_width=384,
        design_height=240,
        h_align='stretch',
        v_align='stretch',
        elements=[
            SlotElement(nid='background', slot_name='background', h_align='stretch', v_align='stretch', placeholder_label='Background'),
            SlotElement(nid='title_sprite', slot_name='title_sprite', h_align='center', v_align='center', width=192, height=48, placeholder_label='Game Over'),
            SlotElement(nid='fade_overlay', slot_name='fade_overlay', h_align='stretch', v_align='stretch', placeholder_label='Fade'),
        ],
    )


def create_victory_preset(nid: str = 'victory') -> UIScreenPrefab:
    """Responsive Victory screen displaying turns and MVP."""
    return UIScreenPrefab(
        nid=nid,
        name='Victory (Responsive)',
        desc='Overrides VictoryState with responsive victory banner and turns/MVP summary card.',
        target='victory',
        enabled=True,
        design_width=384,
        design_height=240,
        h_align='stretch',
        v_align='stretch',
        elements=[
            SlotElement(nid='background', slot_name='background', h_align='stretch', v_align='stretch', placeholder_label='Fade'),
            SlotElement(nid='victory_banner', slot_name='victory_banner', h_align='stretch', v_align='center', y=-24, height=48, placeholder_label='Victory Banner'),
            PanelElement(
                nid='summary',
                h_align='center',
                v_align='bottom',
                y=-12,
                width=128,
                height=44,
                sprite='menu_bg_base',
                gems='diagonal',
                opacity=0.92,
                pad_x=8,
                pad_y=6,
                children=[
                    TextElement(nid='turns_lbl', x=0, y=0, text='Turns', font_mode='role', font='ui_victory', color='yellow'),
                    TextElement(nid='turns_val', h_align='right', y=0, text='{turns}', font_mode='role', font='ui_victory', color='blue', text_align='right'),
                    TextElement(nid='mvp_lbl', x=0, y=16, text='MVP', font_mode='role', font='ui_victory', color='yellow'),
                    TextElement(nid='mvp_val', h_align='right', y=16, text='{mvp_name}', font_mode='role', font='ui_victory', color='blue', text_align='right'),
                ],
            ),
        ],
    )


def create_base_main_preset(nid: str = 'base_main') -> UIScreenPrefab:
    """Responsive Base Main hub screen."""
    return UIScreenPrefab(
        nid=nid,
        name='Base Main (Responsive)',
        desc='Overrides BaseMainState with an anchored base menu and chapter/funds header.',
        target='base_main',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=8,
        pad_y=8,
        elements=[
            PanelElement(
                nid='header',
                h_align='stretch',
                v_align='top',
                height=24,
                sprite='menu_bg_base',
                opacity=0.9,
                pad_x=8,
                pad_y=4,
                children=[
                    TextElement(nid='chap', h_align='left', v_align='center', text='{chapter_name}', font_mode='role', font='ui_prep', color='yellow'),
                    TextElement(nid='gold', h_align='right', v_align='center', text='{money}G', font_mode='role', font='ui_prep', color='blue', text_align='right'),
                ],
            ),
            SlotElement(nid='base_menu', slot_name='base_menu', x=0, y=32, width=104, height=112, placeholder_label='Base Menu'),
        ],
    )


def create_base_skills_manage_preset(nid: str = 'base_skills_manage') -> UIScreenPrefab:
    """Responsive DXD BaseSkillsManageState layout."""
    return UIScreenPrefab(
        nid=nid,
        name='Base Skills Manage (DXD)',
        desc='Overrides BaseSkillsManageState with header, dual skill menus, and footer slot.',
        target='base_skills_manage',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=6,
        elements=[
            PanelElement(
                nid='header',
                h_align='stretch',
                v_align='top',
                height=36,
                sprite='menu_bg_base',
                opacity=0.92,
                pad_x=6,
                pad_y=4,
                children=[
                    PortraitElement(nid='chibi', portrait_source='context_unit', display_mode='chibi', x=0, y=0, width=32, height=32),
                    TextElement(nid='uname', x=36, y=2, text='{unit_display_name}', font_mode='role', font='ui_prep'),
                    TextElement(nid='uclass', x=36, y=16, text='{class_name}', font_mode='role', font='small', color='yellow'),
                    TextElement(nid='slots', h_align='right', v_align='center', text='Slots: {slots_count}', font_mode='role', font='ui_prep', color='yellow', text_align='right'),
                ],
            ),
            SlotElement(nid='personal_menu', slot_name='personal_menu', x=0, y=42, width=112, v_align='stretch', margin_bottom=30, placeholder_label='Personal Skills'),
            SlotElement(nid='class_menu', slot_name='class_menu', h_align='right', y=42, width=112, v_align='stretch', margin_bottom=30, placeholder_label='Class Skills'),
            SlotElement(nid='footer', slot_name='footer', h_align='stretch', v_align='bottom', height=24, placeholder_label='Footer'),
            SlotElement(nid='help_dialog', slot_name='help_dialog', h_align='stretch', v_align='stretch', placeholder_label='Help'),
        ],
    )


def create_prep_pick_units_preset(nid: str = 'prep_pick_units') -> UIScreenPrefab:
    """Responsive PrepPickUnitsState layout."""
    return UIScreenPrefab(
        nid=nid,
        name='Prep Pick Units (Responsive)',
        desc='Overrides PrepPickUnitsState with anchored unit list, items, pick counter, and fatigue card.',
        target='prep_pick_units',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=6,
        elements=[
            SlotElement(nid='unit_items', slot_name='unit_items', x=0, y=38, width=104, height=96, placeholder_label='Unit Items'),
            SlotElement(nid='pick_card', slot_name='pick_card', h_align='right', y=0, width=132, height=24, placeholder_label='Pick Card'),
            SlotElement(nid='unit_menu', slot_name='unit_menu', h_align='right', y=30, width=132, height=96, placeholder_label='Unit Menu'),
            SlotElement(nid='fatigue_card', slot_name='fatigue_card', h_align='right', v_align='bottom', width=132, height=24, placeholder_label='Fatigue'),
        ],
    )


def create_prep_manage_preset(nid: str = 'prep_manage') -> UIScreenPrefab:
    """Responsive PrepManageState layout."""
    return UIScreenPrefab(
        nid=nid,
        name='Prep Manage (Responsive)',
        desc='Overrides PrepManageState / BaseManageState with anchored roster, items, quick actions, and funds.',
        target='prep_manage',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=6,
        elements=[
            SlotElement(nid='unit_menu', slot_name='unit_menu', h_align='stretch', y=0, height=64, placeholder_label='Unit Roster'),
            SlotElement(nid='unit_items', slot_name='unit_items', x=0, y=70, width=108, height=84, placeholder_label='Unit Items'),
            SlotElement(nid='quick_disp', slot_name='quick_disp', h_align='right', y=74, width=104, height=56, placeholder_label='Quick Actions'),
            SlotElement(nid='funds', slot_name='funds', h_align='right', v_align='bottom', width=80, height=20, placeholder_label='Funds'),
        ],
    )


def create_trade_preset(nid: str = 'trade') -> UIScreenPrefab:
    """Responsive Trade screen with dual portraits and inventory slots."""
    return UIScreenPrefab(
        nid=nid,
        name='Trade (Responsive)',
        desc='Overrides TradeState / CombatTradeState / PrepTradeState with anchored portraits and menus.',
        target='trade',
        enabled=True,
        design_width=384,
        design_height=240,
        bounds_mode='safe_area',
        h_align='stretch',
        v_align='stretch',
        pad_x=6,
        pad_y=4,
        elements=[
            SlotElement(nid='owner_portrait', slot_name='owner_portrait', x=8, y=0, width=96, height=64, placeholder_label='Owner'),
            SlotElement(nid='partner_portrait', slot_name='partner_portrait', h_align='right', x=-8, y=0, width=96, height=64, placeholder_label='Partner'),
            TextElement(nid='owner_name', x=8, y=2, text='{initiator_name}', font_mode='role', font='ui_choice', color='yellow'),
            TextElement(nid='partner_name', h_align='right', x=-8, y=2, text='{partner_name}', font_mode='role', font='ui_choice', color='yellow', text_align='right'),
            SlotElement(nid='owner_menu', slot_name='owner_menu', x=4, y=64, width=104, height=88, placeholder_label='Owner Items'),
            SlotElement(nid='partner_menu', slot_name='partner_menu', h_align='right', x=-4, y=64, width=104, height=88, placeholder_label='Partner Items'),
        ],
    )


BUILTIN_PRESETS: Dict[str, Callable[[], UIScreenPrefab]] = {
    'Unit Info (Minimug)': create_unit_info_preset,
    'Tile Info': create_tile_info_preset,
    'Objective Info': create_obj_info_preset,
    'Ornate Banner (Example)': create_ornate_banner_preset,
    'Custom Menu (Interactive)': create_custom_interactive_menu_preset,
    'Info Menu Shell (384×240)': create_info_menu_shell_preset,
    'Info Page: Stats (Repeater)': create_info_page_stats_preset,
    'Info Page: Equipment (Slot)': create_info_page_equipment_preset,
    'Info Page: Supports & WEXP (Slot)': create_info_page_supports_preset,
    'Info Page: Skills (DXD)': create_info_page_skills_preset,
    'Objective Menu (Responsive)': create_objective_menu_preset,
    'Attack Forecast (Compact)': create_attack_info_preset,
    'Item Description (Ornate)': create_item_description_preset,
    'Level Up (Responsive)': create_level_up_preset,
    'Skill Swap (DXD)': create_skill_swap_preset,
    'Promotion Choice (DXD)': create_promotion_choice_preset,
    'Prep Main (Radial Menu)': create_prep_main_preset,
    'Prep Pick Units (Responsive)': create_prep_pick_units_preset,
    'Prep Manage (Responsive)': create_prep_manage_preset,
    'Base Main (Responsive)': create_base_main_preset,
    'Base Skills Manage (DXD)': create_base_skills_manage_preset,
    'Trade (Responsive)': create_trade_preset,
    'Title Start (Responsive)': create_title_start_preset,
    'Title Main (Responsive)': create_title_main_preset,
    'Chapter Title (Responsive)': create_chapter_title_preset,
    'Game Over (Responsive)': create_game_over_preset,
    'Victory (Responsive)': create_victory_preset,
}
