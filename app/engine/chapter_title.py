from app.constants import WINWIDTH, WINHEIGHT
from app.data.database.database import DB

from app.engine.sprites import SPRITES
from app.engine.sound import get_sound_thread
from app.engine.fonts import get_font
from app.engine.state import State
from app.engine import background, image_mods, engine

from app.engine.game_state import game

class ChapterTitleState(State):
    name = 'chapter_title'

    sigil1 = engine.convert_alpha_surface(SPRITES.get('chapter_title_sigil'))
    sigil2 = engine.convert_alpha_surface(SPRITES.get('chapter_title_sigil2'))

    def start(self):
        """
        Displays the chapter title screen
        """
        self.state = 'begin'
        self.wait_time = engine.get_time()

        self.bg = background.TransitionBackground(SPRITES.get('chapter_title_bg'), fade=False)
        orig_ribbon = SPRITES.get('chapter_title_ribbon')
        if orig_ribbon and orig_ribbon.get_width() != WINWIDTH:
            self.ribbon = engine.transform_scale(orig_ribbon, (WINWIDTH, orig_ribbon.get_height()))
        else:
            self.ribbon = orig_ribbon

        orig_banner = SPRITES.get('chapter_title_banner')
        if orig_banner and orig_banner.get_width() != WINWIDTH:
            self.banner_sprite = engine.transform_scale(orig_banner, (WINWIDTH, orig_banner.get_height()))
        else:
            self.banner_sprite = orig_banner

        self.sigil_fade = 0
        self.banner_grow_y = 6
        self.banner_grow_x = 0
        self.banner_fade = 0

        # Fade in music
        self.music_flag = False
        if game.memory.get('chapter_title_music'):
            song = get_sound_thread().fade_in(game.memory.get('chapter_title_music'))
            if song:
                self.music_flag = True
        if not self.music_flag:
            song = get_sound_thread().fade_in('Chapter Sound')
            if song:
                self.music_flag = True

        self.title = game.memory.get('chapter_title_title')
        if not self.title:
            self.title = game.level.name

        game.state.change('transition_in')
        return 'repeat'

    def take_input(self, event):
        if event in ('START', 'SELECT', 'BACK'):
            if self.music_flag:
                get_sound_thread().stop()
            game.state.change('transition_pop')
            self.state = 'end'
            return 'repeat'

    def update(self):
        current_time = engine.get_time()

        if self.state == 'begin':
            if current_time - self.wait_time > 50 * 16:
                self.state = 'sigil'
                self.wait_time = current_time

        elif self.state == 'sigil':
            self.sigil_fade = (current_time - self.wait_time) / 1100
            if self.sigil_fade >= 1:
                self.sigil_fade = 1
                self.state = 'banner_grow_x'

        elif self.state == 'banner_grow_x':
            self.banner_grow_x += 10
            if self.banner_grow_x >= WINWIDTH:
                self.banner_grow_x = WINWIDTH
                self.state = 'banner_grow_y'

        elif self.state == 'banner_grow_y':
            self.banner_grow_y += 2
            if self.banner_grow_y >= self.ribbon.get_height():
                self.banner_grow_y = self.ribbon.get_height()
                self.state = 'ribbon_fade_in'

        elif self.state == 'ribbon_fade_in':
            self.banner_fade += 0.02
            if self.banner_fade >= 1:
                self.banner_fade = 1
                self.wait_time = current_time
                self.state = 'wait'

        elif self.state == 'wait':
            if current_time - self.wait_time > 5000:
                self.state = 'sigil_out'

        elif self.state == 'sigil_out':
            self.sigil_fade -= .02
            if self.sigil_fade <= 0:
                self.sigil_fade = 0
                self.state = 'ribbon_close'
                if self.music_flag:
                    get_sound_thread().fade_to_stop()

        elif self.state == 'ribbon_close':
            self.banner_grow_y -= 2
            if self.banner_grow_y <= 0:
                self.banner_grow_y = 0
                self.state = 'end'
                game.state.change('transition_pop')

        elif self.state == 'end':
            pass

    def draw(self, surf):
        engine.fill(surf, (0, 0, 0))
        if DB.ui_screens and DB.ui_screens.find_by_target('chapter_title'):
            from app.engine.ui import DEFAULT_RENDERER, build_chapter_title_context, get_runtime_viewport
            ctx = build_chapter_title_context(
                game, getattr(self, 'title', ''),
                phase_state=getattr(self, 'state', 'wait'),
                sigil_fade=getattr(self, 'sigil_fade', 1.0),
                banner_fade=getattr(self, 'banner_fade', 1.0),
            )

            def _bg(dest, _rect, _elem, _ctx):
                if getattr(self, 'bg', None):
                    self.bg.update()
                    self.bg.draw(dest)

            def _sigil(dest, rect, _elem, _ctx):
                sigil_outline = image_mods.make_translucent(self.sigil1, 1 - self.sigil_fade)
                sigil_middle = image_mods.make_translucent(self.sigil2, 1 - self.sigil_fade)
                cx = rect[0] + (rect[2] - sigil_outline.get_width()) // 2
                cy = rect[1] + (rect[3] - sigil_outline.get_height()) // 2
                dest.blit(sigil_outline, (cx + 1, cy + 1))
                dest.blit(sigil_middle, (cx, cy))

            def _ribbon(dest, rect, _elem, _ctx):
                if self.state in ('ribbon_fade_in', 'wait', 'ribbon_close', 'sigil_out', 'end') and self.banner_grow_y > 0:
                    new_ribbon = engine.copy_surface(self.ribbon)
                    title_font = get_font('chapter_title', 'chapter-yellow')
                    name_width = title_font.width(self.title)
                    position = (new_ribbon.get_width() // 2 - name_width // 2, self.ribbon.get_height() // 2 - 6)
                    title_font.blit(self.title, new_ribbon, position)
                    sub = (0, (self.ribbon.get_height() - self.banner_grow_y) // 2, self.ribbon.get_width(), self.banner_grow_y)
                    new_ribbon = engine.subsurface(new_ribbon, sub)
                    dest.blit(new_ribbon, (rect[0] + (rect[2] - new_ribbon.get_width()) // 2,
                                           rect[1] + (rect[3] - new_ribbon.get_height()) // 2))

            def _banner(dest, rect, _elem, _ctx):
                if self.banner_grow_x > 0 and self.banner_grow_y > 0:
                    raw_banner = getattr(self, 'banner_sprite', None) or SPRITES.get('chapter_title_banner')
                    if raw_banner and rect[2] > 0 and raw_banner.get_width() != rect[2]:
                        raw_banner = engine.transform_scale(raw_banner, (rect[2], raw_banner.get_height()))
                    b_surf = image_mods.make_translucent(raw_banner, self.banner_fade)
                    bw = min(b_surf.get_width(), self.banner_grow_x)
                    bh = min(b_surf.get_height(), self.banner_grow_y)
                    b_surf = engine.subsurface(b_surf, (0, 0, bw, bh))
                    dest.blit(b_surf, (rect[0] + (rect[2] - bw) // 2, rect[1] + (rect[3] - bh) // 2))

            rendered = DEFAULT_RENDERER.render_target(
                'chapter_title', ctx,
                viewport=get_runtime_viewport(game),
                slot_renderers={'background': _bg, 'sigil': _sigil, 'ribbon': _ribbon, 'banner': _banner},
                use_cache=False,
            )
            if rendered is not None:
                sx, sy, _, _ = rendered.layout.screen_rect
                surf.blit(rendered.surface, (sx, sy))
                return surf

        self.bg.update()
        self.bg.draw(surf)

        # # Draw sigil
        sigil_outline = image_mods.make_translucent(self.sigil1, 1 - self.sigil_fade)
        sigil_middle = image_mods.make_translucent(self.sigil2, 1 - self.sigil_fade)
        center_x = WINWIDTH//2 - sigil_outline.get_width()//2
        center_y = WINHEIGHT//2 - sigil_outline.get_height()//2
        surf.blit(sigil_outline, (center_x + 1, center_y + 1))
        surf.blit(sigil_middle, (center_x, center_y))

        # # Draw ribbon
        if self.state in ('ribbon_fade_in', 'wait', 'ribbon_close', 'sigil_out', 'end'):
            new_ribbon = engine.copy_surface(self.ribbon)
            title_font = get_font('chapter_title', 'chapter-yellow')
            name_width = title_font.width(self.title)
            position = (new_ribbon.get_width()//2 - name_width//2, self.ribbon.get_height()//2 - 6)
            title_font.blit(self.title, new_ribbon, position)
            rect = (0, (self.ribbon.get_height() - self.banner_grow_y)//2, self.ribbon.get_width(), self.banner_grow_y)
            new_ribbon = engine.subsurface(new_ribbon, rect)
            engine.blit_center(surf, new_ribbon)

        # # Draw banner
        banner_sprite = getattr(self, 'banner_sprite', None) or SPRITES.get('chapter_title_banner')
        if banner_sprite.get_width() != WINWIDTH:
            banner_sprite = engine.transform_scale(banner_sprite, (WINWIDTH, banner_sprite.get_height()))
        banner = image_mods.make_translucent(banner_sprite, self.banner_fade)
        banner = engine.subsurface(banner, (0, 0, self.banner_grow_x, self.banner_grow_y))
        engine.blit_center(surf, banner)

        return surf
