from app.constants import WINWIDTH, WINHEIGHT
from app.data.database.database import DB

from app.engine.sound import get_sound_thread
from app.engine.sprites import SPRITES
from app.engine.fonts import get_font
from app.engine.state import MapState

from app.engine import base_surf, image_mods, text_funcs, engine
from app.engine.background import SpriteBackground
from app.engine.game_state import game

class VictoryState(MapState):
    name = 'victory'
    victory_surf = SPRITES.get('victory')
    vic_width, vic_height = victory_surf.get_size()
    num_transition_frames = 20

    def start(self):
        game.cursor.hide()
        img = SPRITES.get('focus_fade')
        if img:
            img = engine.convert_alpha_surface(img)
            if img.get_size() != (WINWIDTH, WINHEIGHT):
                img = engine.transform_scale(img, (WINWIDTH, WINHEIGHT))
            self.bg = SpriteBackground(img)
        else:
            self.bg = None

        self.state = 'init'
        self.stat_surf = self.create_stat_surf()

        self.victory_surf = SPRITES.get('victory')
        if self.victory_surf:
            self.vic_width, self.vic_height = self.victory_surf.get_size()
        else:
            self.vic_width, self.vic_height = 240, 72

        self.stat_surf_target = self.stat_surf.get_height() + 4
        self.num_frame = 0

        get_sound_thread().lower()
        # Check for an assigned sound
        if game.memory.get('victory_screen_sound'):
            get_sound_thread().play_sfx(game.memory.get('victory_screen_sound'))
            game.memory['victory_screen_sound'] = None  # Reset for later
        else:
            get_sound_thread().play_sfx('StageClear')

    def create_stat_surf(self):
        turns = str(game.turncount)
        mvp = game.records.get_mvp(game.level.nid)
        unit = DB.units.get(mvp)
        if unit:
            mvp = unit.name
        else:
            mvp = '--'
        self.mvp_name = mvp

        menu_width = 96
        bg = base_surf.create_base_surf(menu_width, 40, 'menu_bg_base')
        shimmer = SPRITES.get('menu_shimmer2')
        if shimmer:
            bg.blit(shimmer, (menu_width - 1 - shimmer.get_width(), 40 - 5 - shimmer.get_height()))
        bg = image_mods.make_translucent(bg, .1)

        turns_str = text_funcs.translate('Turns')
        mvp_str = text_funcs.translate('MVP')
        font_yellow = get_font('ui_victory-yellow', 'text-yellow')
        font_blue = get_font('ui_victory-blue', 'text-blue')
        font_yellow.blit(turns_str, bg, (4, 4))
        font_yellow.blit(mvp_str, bg, (4, 20))
        font_blue.blit_center(turns, bg, (menu_width - 40, 4))
        font_blue.blit_center(mvp, bg, (menu_width - 40, 20))

        return bg

    def take_input(self, event):
        if self.state == 'allow_input' and event in ('SELECT', 'START', 'BACK'):
            self.state = 'leave'
            get_sound_thread().unmute()
            self.bg.fade_out()
            game.state.back()
            # game.state.change('transition_pop')
            return 'repeat'

    def update(self):
        super().update()
        if self.state == 'init':
            self.num_frame += 1
            if self.num_frame >= self.num_transition_frames:
                self.num_frame = self.num_transition_frames
                self.state = 'allow_input'

    def draw(self, surf):
        surf = super().draw(surf)
        offset = self.num_frame / self.num_transition_frames

        if DB.ui_screens and DB.ui_screens.find_by_target('victory'):
            from app.engine.ui import DEFAULT_RENDERER, build_victory_context, get_runtime_viewport
            level = getattr(game, 'level', None)
            ctx = build_victory_context(
                game,
                turns=getattr(game, 'turncount', 0),
                mvp_name=getattr(self, 'mvp_name', '--'),
                chapter_name=getattr(level, 'name', '') if level is not None else '',
                progress=offset,
            )

            def _bg(dest, _rect, _elem, _ctx):
                if getattr(self, 'bg', None):
                    self.bg.draw(dest)

            def _victory_banner(dest, rect, _elem, _ctx):
                vic_surf = image_mods.make_translucent(self.victory_surf, 1 - offset)
                height = int(self.vic_height * offset)
                if height > 0 and rect[2] > 0:
                    vic_surf = engine.transform_scale(vic_surf, (rect[2], height))
                    dest.blit(vic_surf, (rect[0], rect[1] + (rect[3] - height) // 2))

            def _stat_card(dest, rect, _elem, _ctx):
                if getattr(self, 'stat_surf', None) is not None:
                    dest.blit(self.stat_surf, (rect[0] + (rect[2] - self.stat_surf.get_width()) // 2, rect[1]))

            rendered = DEFAULT_RENDERER.render_target(
                'victory', ctx,
                viewport=get_runtime_viewport(game),
                slot_renderers={'background': _bg, 'victory_banner': _victory_banner, 'stat_card': _stat_card},
                use_cache=False,
            )
            if rendered is not None:
                sx, sy, _, _ = rendered.layout.screen_rect
                surf.blit(rendered.surface, (sx, sy))
                return surf

        if self.bg:
            self.bg.draw(surf)

        pos = WINWIDTH//2 - self.stat_surf.get_width()//2, WINHEIGHT - (offset * self.stat_surf.get_height())
        surf.blit(self.stat_surf, pos)

        # Victory draw
        height = max(1, int(self.vic_height * offset))
        band_y = self.vic_height // 2 - height // 2
        # Draw translucent backdrop band across full screen width
        band = engine.create_surface((WINWIDTH, height), transparent=True)
        engine.fill(band, (0, 0, 0, int(204 * offset)))
        surf.blit(band, (0, band_y))

        # Center the victory emblem without horizontally distorting the lettering
        vic_surf = image_mods.make_translucent(self.victory_surf, 1 - offset)
        vic_scaled = engine.transform_scale(vic_surf, (self.vic_width, height))
        vic_x = (WINWIDTH - self.vic_width) // 2
        surf.blit(vic_scaled, (vic_x, band_y))

        return surf
