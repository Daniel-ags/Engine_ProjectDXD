from app.constants import WINWIDTH, WINHEIGHT
from app.engine.sound import get_sound_thread
from app.engine.sprites import SPRITES
from app.engine.fonts import get_font
from app.engine.state import MapState

from app.engine import menus, action, base_surf, engine, banner
from app.engine.game_state import game

class TextEntryState(MapState):
    name = 'text_entry'
    transparent = True
    keyboard_mode_sprite = SPRITES.get('focus_fade')

    def start(self):
        self.constant_id, self.header, self.character_limit, illegal_characters, \
            self.force_entry, self.default_string, self.minimum_character_limit \
            = game.memory['text_entry']
        self.menu = menus.KeyboardMenu(self.header, self.character_limit, illegal_characters)
        self.bg_surf, self.topleft = self.create_bg_surf()
        self.keyboard_mode = False
        
        if self.default_string is not None:
            for c in self.default_string:
                self.menu.updateName(c)

        game.state.change('transition_in')
        return 'repeat'

    def begin(self):
        self.fluid.reset_on_change_state()

    def create_bg_surf(self):
        header_font = get_font('ui_choice', 'text')
        width_of_header = header_font.width(self.header) + 16
        menu_width = self.menu.get_menu_width()
        width = max(width_of_header, menu_width)
        menu_height = self.menu.get_menu_height()
        height = menu_height + header_font.height
        backsurf = getattr(self.menu, 'backsurf', None)
        if backsurf is not None:
            height = min(height, max(16, backsurf.get_height() - 42))
        bg_surf = base_surf.create_base_surf(width, height, 'menu_bg_base')
        topleft = getattr(self.menu, 'topleft', ((WINWIDTH - width) // 2, (WINHEIGHT - height) // 2))
        return bg_surf, topleft

    def _back(self):
        if len(self.menu.name) > 0:
            self.menu.updateName('back')
            get_sound_thread().play_sfx('Select 4')
        else:
            get_sound_thread().play_sfx('Error')

    def _add(self, selection):
        if len(self.menu.name) < self.menu.character_limit \
               and selection \
               and selection in self.menu.all_legal_characters():
            self.menu.updateName(selection)
            get_sound_thread().play_sfx('Select 1')
        else:
            get_sound_thread().play_sfx('Error')

    def take_input(self, event):
        if self.keyboard_mode:
            for pg_event in engine.events:
                if pg_event.type == engine.KEYDOWN:
                    if pg_event.key == engine.key_map['enter']:
                        self.keyboard_mode = False
                        break
                    elif pg_event.key == engine.key_map['backspace']:
                        self._back()
                    else:
                        self._add(pg_event.unicode)
        else:
            for pg_event in engine.events:
                if pg_event.type == engine.KEYDOWN:
                    if pg_event.key == engine.key_map['enter']:
                        self.keyboard_mode = True

            first_push = self.fluid.update()
            directions = self.fluid.get_directions()

            self.menu.handle_mouse()
            if 'RIGHT' in directions:
                if self.menu.move_right(first_push):
                    get_sound_thread().play_sfx('Select 6')
            elif 'LEFT' in directions:
                if self.menu.move_left(first_push):
                    get_sound_thread().play_sfx('Select 6')
            if 'DOWN' in directions:
                if self.menu.move_down(first_push):
                    get_sound_thread().play_sfx('Select 6')
            elif 'UP' in directions:
                if self.menu.move_up(first_push):
                    get_sound_thread().play_sfx('Select 6')

            if event == 'BACK':
                self._back()

            elif event == 'SELECT':
                selection = self.menu.get_current()
                if selection:
                    self._add(selection)

            elif event == 'START':
                if len(self.menu.name) < self.minimum_character_limit:
                    get_sound_thread().play_sfx('Error')
                    alert = banner.Custom(f"Enter at least {self.minimum_character_limit} characters!")
                    game.alerts.append(alert)
                    game.state.change('alert')
                else:
                    get_sound_thread().play_sfx('Select 2')
                    game.memory['text_entry_menu'] = (self.constant_id, self.menu.name)
                    game.state.change('text_confirm')

            #Exits text entry without saving a value. Dev must dictate whether this is available by setting the flag in the event.
            elif event == 'AUX' and not self.force_entry:
                game.state.change('transition_pop')

    def update(self):
        if self.menu:
            self.menu.update()

    def draw(self, surf):
        surf.blit(self.bg_surf, self.topleft)
        if self.menu:
            self.menu.draw(surf)
        if self.keyboard_mode:
            fade = self.keyboard_mode_sprite
            if fade and (fade.get_width() < WINWIDTH or fade.get_height() < WINHEIGHT):
                fade = engine.transform_scale(fade, (WINWIDTH, WINHEIGHT))
            if fade:
                surf.blit(fade, (0, 0))
        return surf

class TextConfirmState(MapState):
    name = 'text_confirm'
    transparent = True

    def start(self):
        self.header = 'Finish text entry?'
        options_list = ['Yes', 'No']
        self.orientation = 'vertical'
        self.menu = menus.Choice(None, options_list, 'center', None)
        self.bg_surf, self.topleft = self.create_bg_surf()
        self.menu.topleft = (self.topleft[0], self.topleft[1] + get_font('ui_choice', 'text').height)

    def create_bg_surf(self):
        header_font = get_font('ui_choice', 'text')
        width_of_header = header_font.width(self.header) + 16
        menu_width = self.menu.get_menu_width()
        width = max(width_of_header, menu_width)
        menu_height = self.menu.get_menu_height() if self.orientation == 'vertical' else header_font.height + 8
        height = menu_height + header_font.height
        bg_surf = base_surf.create_base_surf(width, height, 'menu_bg_base')
        topleft = (WINWIDTH//2 - width//2, WINHEIGHT//2 - height//2)
        return bg_surf, topleft

    def take_input(self, event):
        self.menu.handle_mouse()
        if (event == 'RIGHT' and self.orientation == 'horizontal') or \
                (event == 'DOWN' and self.orientation == 'vertical'):
            if self.menu.move_down():
                get_sound_thread().play_sfx('Select 6')
        elif (event == 'LEFT' and self.orientation == 'horizontal') or \
                (event == 'UP' and self.orientation == 'vertical'):
            if self.menu.move_up():
                get_sound_thread().play_sfx('Select 6')

        elif event == 'BACK':
            get_sound_thread().play_sfx('Error')

        elif event == 'SELECT':
            get_sound_thread().play_sfx('Select 1')
            selection = self.menu.get_current()
            if selection == 'Yes':
                constant_id, text = game.memory['text_entry_menu']
                action.do(action.SetGameVar(constant_id, text))
                action.do(action.SetGameVar('last_response_entered', text))
                game.state.change('transition_double_pop')
            else:
                game.state.back()

    def update(self):
        self.menu.update()

    def draw(self, surf):
        surf.blit(self.bg_surf, self.topleft)
        get_font('ui_choice', 'text').blit(self.header, surf, (self.topleft[0] + 4, self.topleft[1] + 4))

        # Place Menu on background
        self.menu.draw(surf)
        return surf
