from app.constants import WINWIDTH, WINHEIGHT
from app.data.database.database import DB

from app.engine.sound import get_sound_thread
from app.engine.sprites import SPRITES
from app.engine.state import State
from app.engine import background, image_mods, engine

from app.engine.game_state import game

class GameOverState(State):
    name = 'game_over'

    game_over_fade = engine.convert_alpha_surface(SPRITES.get('game_over_fade'))
    def start(self):
        """
        Displays the game over screen for a little transition,
        then cut to start screen
        """
        initial_state = 'text_fade_in'
        self.state = initial_state
        self.text_transparency = 1
        # Music
        if game.game_vars.get('_music_game_over'):
            get_sound_thread().fade_in(game.game_vars.get('_music_game_over'))
        elif DB.constants.value('music_game_over'):
            get_sound_thread().fade_in(DB.constants.value('music_game_over'))

        self.text_surf = SPRITES.get('game_over_text')

        fade = SPRITES.get('game_over_fade')
        if fade:
            fade = engine.convert_alpha_surface(fade)
            if fade.get_size() != (WINWIDTH, WINHEIGHT):
                self.game_over_fade = engine.transform_scale(fade, (WINWIDTH, WINHEIGHT))
            else:
                self.game_over_fade = fade
        else:
            self.game_over_fade = None

        self.bg = background.TransitionBackground(SPRITES.get('game_over_bg'))
        game.memory['transition_speed'] = 0.1
        game.state.change('transition_in')
        return 'repeat'

    def take_input(self, event):
        if self.state == 'stasis' and event:
            # Any input returns to start screen
            game.memory['next_state'] = 'title_start'
            game.state.change('transition_to')

    def update(self):
        if self.state == 'text_fade_in':
            self.text_transparency -= .02
            if self.text_transparency <= 0:
                self.text_transparency = 0
                self.state = 'bg_fade_in'
                self.bg.set_update(engine.get_time())
        elif self.state == 'bg_fade_in':
            if self.bg.update():
                self.state = 'stasis'
        elif self.state == 'stasis':
            self.bg.update()

    def draw(self, surf):
        engine.fill(surf, (0, 0, 0))
        if DB.ui_screens and DB.ui_screens.find_by_target('game_over'):
            from app.engine.ui import DEFAULT_RENDERER, build_game_over_context, get_runtime_viewport
            ctx = build_game_over_context(
                game,
                phase_state=getattr(self, 'state', 'stasis'),
                text_transparency=getattr(self, 'text_transparency', 0.0),
            )

            def _bg(dest, _rect, _elem, _ctx):
                if getattr(self, 'bg', None):
                    self.bg.draw(dest)

            def _title_sprite(dest, rect, _elem, _ctx):
                t_surf = getattr(self, 'text_surf', None)
                if t_surf is not None:
                    ts = image_mods.make_translucent(t_surf, getattr(self, 'text_transparency', 0.0))
                    dest.blit(ts, (rect[0] + (rect[2] - ts.get_width()) // 2,
                                   rect[1] + (rect[3] - ts.get_height()) // 2))

            def _fade_overlay(dest, rect, _elem, _ctx):
                if getattr(self, 'game_over_fade', None):
                    dest.blit(self.game_over_fade, (rect[0], rect[1]))

            rendered = DEFAULT_RENDERER.render_target(
                'game_over', ctx,
                viewport=get_runtime_viewport(game),
                slot_renderers={'background': _bg, 'title_sprite': _title_sprite, 'fade_overlay': _fade_overlay},
                use_cache=False,
            )
            if rendered is not None:
                sx, sy, _, _ = rendered.layout.screen_rect
                surf.blit(rendered.surface, (sx, sy))
                return surf

        self.bg.draw(surf)
        text_surf = image_mods.make_translucent(self.text_surf, self.text_transparency)
        engine.blit_center(surf, text_surf)
        if hasattr(self, 'game_over_fade') and self.game_over_fade:
            surf.blit(self.game_over_fade, (0, 0))
        return surf
