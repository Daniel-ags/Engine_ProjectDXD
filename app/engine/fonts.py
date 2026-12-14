from typing import Dict, Tuple
from app.data.resources.resources import RESOURCES
from app.data.resources.fonts import (
    DEFAULT_FONT_ASSIGNMENTS, get_default_font_for_role, get_default_color_for_role
)
from app.engine import bmpfont
from app.utilities.typing import NID

# Load in default, uncolored fonts
FONT: Dict[NID, bmpfont.BmpFont] = {}
NORMAL_FONT_COLORS = set()


def get_font(role: NID, fallback: NID = 'text') -> bmpfont.BmpFont:
    """Return FONT[role] if present, falling back lazily to FONT[fallback], FONT['text'], or any loaded font."""
    if role in FONT:
        return FONT[role]
    if fallback in FONT:
        return FONT[fallback]
    if 'text' in FONT:
        return FONT['text']
    return next(iter(FONT.values()))


def load_fonts(headless: bool = False):
    """Load all fonts from RESOURCES into the FONT registry and apply UI assignments."""
    global FONT
    FONT.clear()

    STANDARD_ENGINE_COLORS = (
        'white', 'black', 'blue', 'green', 'red', 'orange',
        'grey', 'gray', 'yellow', 'brown', 'purple', 'navy'
    )

    # 1. Load each physical font under its original NID into isolated raw maps
    raw_fonts: Dict[NID, bmpfont.BmpFont] = {}
    raw_colored: Dict[Tuple[NID, str], bmpfont.BmpFont] = {}
    for font in RESOURCES.fonts.values():
        bmp_font = bmpfont.BmpFont(font, headless=headless)
        raw_fonts[font.nid] = bmp_font
        FONT[font.nid] = bmp_font
        for color_name in font.palettes:
            colored_bmp = bmp_font.with_default_color(color_name)
            raw_colored[(font.nid, color_name)] = colored_bmp
            FONT[f'{font.nid}-{color_name}'] = colored_bmp
        # Sync grey and gray spellings for physical fonts
        if (font.nid, 'grey') in raw_colored and (font.nid, 'gray') not in raw_colored:
            raw_colored[(font.nid, 'gray')] = raw_colored[(font.nid, 'grey')]
            FONT[f'{font.nid}-gray'] = raw_colored[(font.nid, 'grey')]
        elif (font.nid, 'gray') in raw_colored and (font.nid, 'grey') not in raw_colored:
            raw_colored[(font.nid, 'grey')] = raw_colored[(font.nid, 'gray')]
            FONT[f'{font.nid}-grey'] = raw_colored[(font.nid, 'gray')]

    # 2. Apply semantic UI role aliases configured in Font Editor (sorted for deterministic behavior)
    user_assignments = RESOURCES.fonts.ui_assignments or {}
    all_roles = sorted(set(DEFAULT_FONT_ASSIGNMENTS.keys()).union(user_assignments.keys()))

    for role_key in all_roles:
        val = user_assignments.get(role_key)
        explicit_color = None
        if isinstance(val, dict):
            target_nid = val.get('font') or get_default_font_for_role(role_key)
            explicit_color = val.get('color')
            chosen_color = explicit_color or get_default_color_for_role(role_key)
        elif isinstance(val, (list, tuple)) and len(val) >= 2:
            target_nid = val[0]
            explicit_color = val[1]
            chosen_color = explicit_color
        elif isinstance(val, str):
            target_nid = val
            chosen_color = get_default_color_for_role(role_key)
        else:
            target_nid = get_default_font_for_role(role_key)
            chosen_color = get_default_color_for_role(role_key)

        if target_nid not in raw_fonts:
            default_fallback = get_default_font_for_role(role_key)
            if default_fallback in raw_fonts:
                target_nid = default_fallback
            elif 'text' in raw_fonts:
                target_nid = 'text'
            else:
                target_nid = next(iter(raw_fonts), None)
        if not target_nid:
            continue

        target_bmp = raw_fonts[target_nid]
        target_prefab = RESOURCES.fonts.get(target_nid)
        is_redirected_physical = (role_key in raw_fonts and target_nid != role_key)

        # Remove stale color keys from the original physical font when redirected elsewhere
        if is_redirected_physical:
            prefix = f'{role_key}-'
            for stale_key in [k for k in FONT if k.startswith(prefix)]:
                del FONT[stale_key]

        # Preserve a physical font's own default_color when the role is not explicitly overridden
        if explicit_color is None and role_key == target_nid:
            FONT[role_key] = target_bmp
        elif chosen_color and target_prefab and chosen_color in target_prefab.palettes:
            FONT[role_key] = raw_colored.get((target_nid, chosen_color)) or target_bmp.with_default_color(chosen_color)
        else:
            FONT[role_key] = target_bmp

        if target_prefab:
            for color_name in target_prefab.palettes:
                FONT[f'{role_key}-{color_name}'] = (
                    raw_colored.get((target_nid, color_name)) or target_bmp.with_default_color(color_name)
                )

        # Grey / gray equivalence
        if f'{role_key}-grey' in FONT and f'{role_key}-gray' not in FONT:
            FONT[f'{role_key}-gray'] = FONT[f'{role_key}-grey']
        elif f'{role_key}-gray' in FONT and f'{role_key}-grey' not in FONT:
            FONT[f'{role_key}-grey'] = FONT[f'{role_key}-gray']

        # Safe fallback for standard engine colors on semantic roles and redirected physical roles
        if role_key not in raw_fonts or is_redirected_physical:
            for std_color in STANDARD_ENGINE_COLORS:
                full_key = f'{role_key}-{std_color}'
                if full_key not in FONT:
                    FONT[full_key] = FONT[role_key]

    # 3. Propagate dialogue style roles to legacy inline font tag names (<bconvo>, <iconvo>, <nconvo>)
    DIALOGUE_STYLE_ALIASES = (
        ('convo_bold', 'bconvo'),
        ('convo_italic', 'iconvo'),
        ('convo_narrow', 'nconvo'),
    )
    for role_key, legacy_key in DIALOGUE_STYLE_ALIASES:
        if role_key in FONT:
            role_bmp = FONT[role_key]
            is_redirected_legacy = (
                legacy_key in raw_fonts
                and role_bmp.font_info is not raw_fonts[legacy_key].font_info
            )
            if is_redirected_legacy:
                legacy_prefix = f'{legacy_key}-'
                for stale_key in [k for k in FONT if k.startswith(legacy_prefix)]:
                    del FONT[stale_key]
            FONT[legacy_key] = role_bmp
            role_prefab = role_bmp.font_info
            if role_prefab:
                for color_name in role_prefab.palettes:
                    key = f'{role_key}-{color_name}'
                    if key in FONT:
                        FONT[f'{legacy_key}-{color_name}'] = FONT[key]
                if f'{legacy_key}-grey' in FONT and f'{legacy_key}-gray' not in FONT:
                    FONT[f'{legacy_key}-gray'] = FONT[f'{legacy_key}-grey']
                elif f'{legacy_key}-gray' in FONT and f'{legacy_key}-grey' not in FONT:
                    FONT[f'{legacy_key}-grey'] = FONT[f'{legacy_key}-gray']
            if legacy_key not in raw_fonts or is_redirected_legacy:
                for std_color in STANDARD_ENGINE_COLORS:
                    full_key = f'{legacy_key}-{std_color}'
                    if full_key not in FONT:
                        FONT[full_key] = FONT.get(f'{role_key}-{std_color}', role_bmp)

    text_nid = RESOURCES.fonts.get_assignment('text')
    text_prefab = RESOURCES.fonts.get(text_nid) or RESOURCES.fonts.get('text')
    NORMAL_FONT_COLORS.clear()
    NORMAL_FONT_COLORS.update(text_prefab.palettes.keys() if text_prefab else {'white'})


def get_text_color_options() -> list[str]:
    text_nid = RESOURCES.fonts.get_assignment('text')
    text_font = RESOURCES.fonts.get(text_nid) or RESOURCES.fonts.get('text')
    if not text_font or not text_font.palettes:
        return ['white']
    return list(text_font.palettes.keys())
