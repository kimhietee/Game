import pygame
import json
import os
import sys
import time

# --- iOS / cross-platform CWD fix (Approach A safety net) ---
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from path_helper import resource_path




import random
from global_vars import (IMMEDIATE_RUN, FONT_PATH,
    width, height, icon, FPS, clock, screen, hero1, hero2, fire_wizard_icon, wanderer_magician_icon, fire_knight_icon, wind_hashashin_icon,
    white, red, black, green, cyan2, gold, play_button_img, text_box_img, loading_button_img, menu_button_img, SPECIAL_DURATION, DISABLE_SPECIAL_REDUCE,
    DEFAULT_WIDTH, DEFAULT_HEIGHT, scale, center_pos, font_size,
    DISABLE_HEAL_REGEN, DEFAULT_HEALTH_REGENERATION, DEFAULT_MANA_REGENERATION,
    LOW_HP, LITERAL_HEALTH_DEAD,
    DEFAULT_CHAR_SIZE, DEFAULT_CHAR_SIZE_2, DEFAULT_ANIMATION_SPEED, DEFAULT_ANIMATION_SPEED_FOR_JUMPING,
    JUMP_DELAY, RUNNING_SPEED,
    X_POS_SPACING, DEFAULT_X_POS, DEFAULT_Y_POS, SPACING_X, START_OFFSET_X, SKILL_Y_OFFSET,
    ICON_WIDTH, ICON_HEIGHT,
    DEFAULT_GRAVITY, DEFAULT_JUMP_FORCE, JUMP_LOGIC_EXECUTE_ANIMATION,
    WHITE_BAR_SPEED_HP, WHITE_BAR_SPEED_MANA, TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
    PLAYER_1, PLAYER_2, PLAYER_1_SELECTED_HERO, PLAYER_2_SELECTED_HERO, PLAYER_1_ICON, PLAYER_2_ICON,
    attack_display, MULT, dmg_mult, loading_screen_bg, no_swap
)
from global_vars import SHOW_HITBOX

import global_vars


from button import ImageButton, ImageInfo, ModalObject, draw_black_screen, create_title, RectButton, create_bordered_title, create_timed_title
import heroes as main
import global_vars




# from Animate_BG import BackgroundHandler

import Animate_BG

import key
from player import display_inputs, _DynamicVolumeSound, sync_all_sfx_volumes
import loader as Save
import dev_mode

# Keybinds will be loaded after user login


# LEADERBOARD CLASS
# LEADERBOARD CLASS (now draws ONLY the leaderboard table/panel itself)
class Leaderboard:
    def __init__(self):
        # ================================================================
        # LAYOUT CONSTANTS (still fully adjustable here)
        # ================================================================
        self.LEADERBOARD_WIDTH = 450
        self.LEADERBOARD_HEIGHT = 600

        # Column offsets from panel_left (no overlap, WR% removed)
        self.col_rank_offset = 30
        self.col_name_offset = 100
        self.col_games_offset = 235
        self.col_wins_offset = 280 + 50
        self.col_loss_offset = 345 + 50

        self.font_title = global_vars.get_font(48)
        self.font_header = global_vars.get_font(20)
        self.font_data = global_vars.get_font(22)
        self.font_helper = global_vars.get_font(18)   # smallest font for bottom texts

        self.sort_mode = "wins"
        self.sort_order = "desc"

        self.ITEMS_PER_PAGE = global_vars.LEADERBOARD_PER_PAGE  # you will set this to 5

        self.leaderboard_page = 1

        # Fetch data ONCE (snapshot - never changes while the leaderboard is open)
        self.raw_data = Save.get_leaderboard_data()

    def update(self, screen, x, y, mouse_pos, mouse_press, events):
        """
        Call this every frame from your game loop.
        Draws ONLY the leaderboard panel/table (no background).
        
        - x, y = top-left position of the entire leaderboard panel
        - mouse_pos, mouse_press = current pygame.mouse.get_pos() and get_pressed()
        - events = the list returned by pygame.event.get() in your main loop
        
        Returns:
            "back" if ESC or menu_button was clicked
            None otherwise
        """
        # ====================== LAYOUT (now driven by passed x, y) ======================
        # print(x, y)
        panel_left = x
        panel_top = y

        # Vertical layout inside the panel
        title_y = panel_top + 30
        header_y = panel_top + 65
        row_start_y = header_y + 35
        row_height = 45

        # Buttons positioned exactly as before (just before the 8th player + 75 px down)
        button_y = row_start_y + 7 * row_height + 50

        # Create buttons every frame with current position
        leaderboard_prev_button = RectButton(
            panel_left + 40, button_y,
            global_vars.FONT_PATH, int(height * 0.025), (0, 255, 0), "<", height_position=0
        )
        leaderboard_next_button = RectButton(
            panel_left + self.LEADERBOARD_WIDTH - 80, button_y,
            global_vars.FONT_PATH, int(height * 0.025), (0, 255, 0), ">", height_position=0
        )

        # ====================== SORTING ======================
        if self.sort_mode == "wins":
            key_func = lambda user: user[3]  # games_won
        else:
            key_func = lambda user: user[2]  # games_played

        reverse = self.sort_order == "desc"
        data = sorted(self.raw_data, key=key_func, reverse=reverse)

        total_leaderboard_pages = ((len(data) - 1) // self.ITEMS_PER_PAGE) + 1 if len(data) > 0 else 1

        # ====================== EVENT HANDLING ======================
        back_requested = False

        for event in events:
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()

            # print(x, y)

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    back_requested = True
                elif event.key == pygame.K_w:
                    self.sort_mode = "wins"
                elif event.key == pygame.K_g:
                    self.sort_mode = "games"
                elif event.key == pygame.K_UP:
                    self.sort_order = "asc"
                elif event.key == pygame.K_DOWN:
                    self.sort_order = "desc"

            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    back_requested = True
                    main_menu()
                if leaderboard_next_button.is_clicked(event.pos):
                    if self.leaderboard_page < total_leaderboard_pages:
                        self.leaderboard_page += 1
                if leaderboard_prev_button.is_clicked(event.pos):
                    if self.leaderboard_page > 1:
                        self.leaderboard_page -= 1

        # ====================== PANEL (the leaderboard table itself) ======================
        panel_surface = pygame.Surface((self.LEADERBOARD_WIDTH, self.LEADERBOARD_HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(panel_surface, (20, 20, 30, 150), (0, 0, self.LEADERBOARD_WIDTH, self.LEADERBOARD_HEIGHT), border_radius=-1)
        pygame.draw.rect(panel_surface, (180, 140, 40, 150), (0, 0, self.LEADERBOARD_WIDTH, self.LEADERBOARD_HEIGHT), 3, border_radius=-1)
        screen.blit(panel_surface, (panel_left, panel_top))
        # panel_rect = pygame.Rect(panel_left, panel_top, self.LEADERBOARD_WIDTH, self.LEADERBOARD_HEIGHT)
        # pygame.draw.rect(screen, (20, 20, 30), panel_rect, border_radius=-1) # 12
        # pygame.draw.rect(screen, (180, 140, 40), panel_rect, 3, border_radius=-1)

        # ====================== TITLE ======================
        title_surf = self.font_title.render(" LEADERBOARD ", True, (255, 220, 120))
        title_rect = title_surf.get_rect(center=(10 + panel_left + self.LEADERBOARD_WIDTH // 2, title_y))
        screen.blit(title_surf, title_rect)

        # ====================== HEADERS ======================
        headers = [
            ("RANK", panel_left + self.col_rank_offset),
            ("PLAYER", panel_left + self.col_name_offset),
            ("GAMES", panel_left + self.col_games_offset),
            ("W", panel_left + self.col_wins_offset),
            ("L", panel_left + self.col_loss_offset),
        ]
        for text, x_pos in headers:
            surf = self.font_header.render(text, True, (255, 255, 200))
            screen.blit(surf, (x_pos, header_y))

        # Header separator line
        pygame.draw.line(screen, (150, 120, 80),
                         (panel_left + 15, header_y + 25),
                         (panel_left + self.LEADERBOARD_WIDTH - 15, header_y + 25), 2)

        # ====================== ROWS ======================
        if len(data) == 0:
            no_user = self.font_data.render("No warriors found...", True, (255, 120, 120))
            screen.blit(no_user, no_user.get_rect(center=(panel_left + self.LEADERBOARD_WIDTH // 2, panel_top + 280)))
        else:
            start_idx = (self.leaderboard_page - 1) * self.ITEMS_PER_PAGE
            end_idx = start_idx + self.ITEMS_PER_PAGE
            page_data = data[start_idx:end_idx]

            for idx, user in enumerate(page_data):
                uid, name, gp, gw, gl = user
                actual_rank = start_idx + idx + 1

                # Limit name to 10 characters + "..."
                display_name = (name[:10] + "...") if len(name) > 10 else name

                row_y = row_start_y + (idx * row_height)
                row_rect = pygame.Rect(panel_left + 15, row_y - 4, self.LEADERBOARD_WIDTH - 30, row_height - 8)

                # Row background
                pygame.draw.rect(screen, (35, 35, 50), row_rect, border_radius=6)

                # Top 3 medal borders
                if idx == 0:
                    rank_color = (255, 215, 0)
                    # pygame.draw.rect(screen, rank_color, row_rect, 2, border_radius=6)
                elif idx == 1:
                    rank_color = (192, 192, 192)
                    # pygame.draw.rect(screen, rank_color, row_rect, 2, border_radius=6)
                elif idx == 2:
                    rank_color = (205, 127, 50)
                    # pygame.draw.rect(screen, rank_color, row_rect, 2, border_radius=6)
                else:
                    rank_color = (220, 220, 220)

                # Current user highlight
                if global_vars.username and global_vars.username == name:
                    pygame.draw.rect(screen, (100, 150, 255), row_rect, 3, border_radius=6)

                row_values = [
                    str(actual_rank),
                    display_name,
                    str(gp),
                    str(gw),
                    str(gl),
                ]

                row_colors = [
                    rank_color,
                    (120, 255, 255),
                    (200, 200, 200),
                    (100, 255, 100),
                    (255, 120, 120),
                ]

                row_positions = [
                    panel_left + self.col_rank_offset,
                    panel_left + self.col_name_offset,
                    panel_left + self.col_games_offset,
                    panel_left + self.col_wins_offset,
                    panel_left + self.col_loss_offset,
                ]

                for value, x_pos, color in zip(row_values, row_positions, row_colors):
                    surf = self.font_data.render(str(value), True, color)
                    screen.blit(surf, (x_pos, row_y))

        # ====================== BOTTOM UI ======================
        # Buttons visual update + draw
        prev_pressed = leaderboard_prev_button.is_clicked(mouse_pos) and mouse_press[0]
        leaderboard_prev_button.update(mouse_pos, prev_pressed)
        leaderboard_prev_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)

        next_pressed = leaderboard_next_button.is_clicked(mouse_pos) and mouse_press[0]
        leaderboard_next_button.update(mouse_pos, next_pressed)
        leaderboard_next_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)

        # Sort indicator and helper text
        sort_y = button_y + 50
        # sort_indicator = self.font_helper.render(f"Sorting: {self.sort_mode.upper()} ({self.sort_order.upper()})", True, (180, 220, 100))
        # screen.blit(sort_indicator, (panel_left + 15, sort_y))

        # info_text = f"[W] Wins  [G] Games  [^] Asc  [v] Desc"
        # info = self.font_helper.render(info_text, True, (200, 200, 150))
        # info_rect = info.get_rect(center=(panel_left + self.LEADERBOARD_WIDTH // 2, sort_y + 23))
        # screen.blit(info, info_rect)

        # Page indicator
        page_y = panel_top + self.LEADERBOARD_HEIGHT - 28
        page_indicator = self.font_helper.render(f"Page {self.leaderboard_page}/{total_leaderboard_pages}", True, (200, 200, 150))
        screen.blit(page_indicator, page_indicator.get_rect(center=(panel_left + self.LEADERBOARD_WIDTH // 2, page_y)))

        # Global menu button
        menu_button.draw(screen, mouse_pos)

        # Return signal
        if back_requested:
            return "back"
        return None


# from heroes import player_selection, p1_select, p2_select, hero1_group, hero2_group
# from heroes import Fire_Wizard, Wanderer_Magician, Fire_Knight, Wind_Hashashin
# from player_selector import PlayerSelector
# # from global_vars import (
#     width, height, icon, FPS, clock, screen, hero1, hero2,
#     white, red, black, green, cyan2, gold,
#     DEFAULT_WIDTH, DEFAULT_HEIGHT,
#     DISABLE_HEAL_REGEN, DEFAULT_HEALTH_REGENERATION, DEFAULT_MANA_REGENERATION,
#     LOW_HP, LITERAL_HEALTH_DEAD,
#     DEFAULT_CHAR_SIZE, DEFAULT_CHAR_SIZE_2, DEFAULT_ANIMATION_SPEED, DEFAULT_ANIMATION_SPEED_FOR_JUMPING,
#     JUMP_DELAY, RUNNING_SPEED,
#     X_POS_SPACING, DEFAULT_X_POS, DEFAULT_Y_POS, SPACING_X, START_OFFSET_X, SKILL_Y_OFFSET,
#     ICON_WIDTH, ICON_HEIGHT,
#     DEFAULT_GRAVITY, DEFAULT_JUMP_FORCE, JUMP_LOGIC_EXECUTE_ANIMATION,
#     WHITE_BAR_SPEED_HP, WHITE_BAR_SPEED_MANA, TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
#     PLAYER_1, PLAYER_2, PLAYER_1_SELECTED_HERO, PLAYER_2_SELECTED_HERO, PLAYER_1_ICON, PLAYER_2_ICON,
#     attack_display, MULT, dmg_mult
# )



# from heroes import Fire_Wizard, Wanderer_Magicianoo

# The hero selection logic need to be at the main file :))d


# # Declaration of the eobject sprites (Single instance)
# fire_wizard = main.Fire_Wizard(PLAYER_2)
# wanderer_magician = main.Wanderer_Magician(PLAYER_1)

# # Group of objects sprites (Multiple instances)
# fire_wizard_group = main.pygame.sprite.Group()
# fire_wizard_group.add(fire_wizard)

# wanderer_magician_group = main.pygame.sprite.Group()
# wanderer_magician_group.add(wanderer_magician)
    
#basic attack
#ultimate regen
#increase mana every attack
#hook       

pygame.font.init()

MENU_MUSIC = resource_path('assets/audios/price-of-freedom-33106.mp3')
GAME_MUSIC_1 = resource_path('assets/audios/intense-battle-scene-115478.mp3')
GAME_MUSIC_2 = resource_path('assets/audios/z-battle-227609.mp3')

MENU_FADE_DURATION = 1000  # in milliseconds
GAME_FADE_IN = 1500

# Centralized music/audio state so menu music never resets needlessly and battle music/SFX always stop on exit.
_CURRENT_MUSIC_TRACK = None  # None | 'menu' | 'battle_1' | 'battle_2'


def sync_music_volume():
    """Apply live MAIN_VOLUME and MUTE cleanly to the active music track and all live SFX."""
    try:
        if global_vars.MUTE:
            pygame.mixer.music.set_volume(0.0)
        else:
            scale = 0.5 if _CURRENT_MUSIC_TRACK in ('battle_1', 'battle_2') else 1.0
            pygame.mixer.music.set_volume(max(0.0, min(1.0, float(global_vars.MAIN_VOLUME) * scale)))
    except Exception:
        pass
    sync_all_sfx_volumes()


def ensure_menu_music(fade_ms=1200):
    """Play MENU_MUSIC without resetting it if already playing in menu screens."""
    global _CURRENT_MUSIC_TRACK
    pygame.time.set_timer(pygame.USEREVENT + 1, 0)
    pygame.time.set_timer(pygame.USEREVENT + 3, 0)
    pygame.mixer.music.set_endevent()
    if _CURRENT_MUSIC_TRACK == 'menu' and pygame.mixer.music.get_busy():
        sync_music_volume()
        return
    try:
        pygame.mixer.music.stop()
        pygame.mixer.music.load(MENU_MUSIC)
        _CURRENT_MUSIC_TRACK = 'menu'
        sync_music_volume()
        pygame.mixer.music.play(loops=-1, fade_ms=0 if global_vars.MUTE else fade_ms)
        sync_music_volume()
    except Exception:
        pass


def start_battle_music(force_restart=False):
    """Switch cleanly to battle music (Track 1 -> Track 2 via music endevent)."""
    global _CURRENT_MUSIC_TRACK
    pygame.time.set_timer(pygame.USEREVENT + 1, 0)
    pygame.time.set_timer(pygame.USEREVENT + 3, 0)
    if not force_restart and _CURRENT_MUSIC_TRACK in ('battle_1', 'battle_2') and pygame.mixer.music.get_busy():
        sync_music_volume()
        return
    try:
        pygame.mixer.stop()
        pygame.mixer.music.stop()
        pygame.mixer.music.load(GAME_MUSIC_1)
        _CURRENT_MUSIC_TRACK = 'battle_1'
        sync_music_volume()
        pygame.mixer.music.set_endevent(pygame.USEREVENT)
        pygame.mixer.music.play(loops=0, fade_ms=0 if global_vars.MUTE else GAME_FADE_IN)
        sync_music_volume()
    except Exception:
        pass


def advance_battle_music_if_needed():
    """Transition from GAME_MUSIC_1 to looping GAME_MUSIC_2 on pygame.USEREVENT."""
    global _CURRENT_MUSIC_TRACK
    if _CURRENT_MUSIC_TRACK == 'battle_1':
        try:
            pygame.mixer.music.set_endevent()
            pygame.mixer.music.load(GAME_MUSIC_2)
            _CURRENT_MUSIC_TRACK = 'battle_2'
            sync_music_volume()
            pygame.mixer.music.play(loops=-1, fade_ms=0 if global_vars.MUTE else GAME_FADE_IN)
            sync_music_volume()
        except Exception:
            pass


def stop_ingame_audio(restore_menu_music=True):
    """Stop all lingering in-game SFX channels/timers and optionally restore menu music."""
    pygame.time.set_timer(pygame.USEREVENT + 1, 0)
    pygame.time.set_timer(pygame.USEREVENT + 3, 0)
    pygame.mixer.music.set_endevent()
    try:
        pygame.mixer.stop()
    except Exception:
        pass
    if restore_menu_music:
        ensure_menu_music(fade_ms=1000)
    else:
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass

winner = None
battle_result_recorded = False  # Flag to prevent recording win multiple times per battle
paused = False





w_gap = 0.1
h_gap = 0.133
base_width = 0.1
base_height = 0.33

button_width = width * 0.046875
button_height = button_width
width_half = width*0.45











#BUTTONS SHEEEEEEEESH 


# fade()
loading = ImageButton(
    image_path=loading_button_img,
    pos=center_pos,
    scale=0.8,
    text='',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

# Menu button to return to menu()
menu_button = ImageButton(
    image_path=menu_button_img,
    pos=(60, 25),
    scale=0.9,
    text='',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)



register_button = ImageButton(
    image_path=text_box_img,
    pos=(width * 0.4, height * 0.85),
    scale=0.9,
    text='REGISTER',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

ingame_menu_button = ImageButton(
    image_path=menu_button_img,
    pos=(50, 15),
    scale=0.9,
    text='',
    font_path=global_vars.FONT_PATH,  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

# main_menu()
play_button = ImageButton(
    image_path=play_button_img,
    pos=center_pos,
    scale=scale,
    text='',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)
central_offset = 270

# menu()
campaign_button = ImageButton(
    image_path=text_box_img,
    pos=(center_pos[0], center_pos[1]-60),
    scale=scale,
    text='Campaign',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING,
    hover_move=0
)

#_____ for campaign
coming_soon_button = ImageButton(
    image_path=text_box_img,
    pos=(center_pos[0], center_pos[1]-60),
    scale=scale*0.95,
    text='Coming Soon',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING,
    hover_move=0,
    alpha=(0.75, 1)
)


single_button = ImageButton(
    image_path=text_box_img,
    pos=(center_pos[0], center_pos[1]),
    scale=scale,
    text='Single Player',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

multiplayer_button = ImageButton(
    image_path=text_box_img,
    pos=(center_pos[0], center_pos[1]+60),
    scale=scale,
    text='Multiplayer',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

# --------------------------


# Login Button from menu page
login_button = ImageButton(
    image_path=text_box_img,
    pos=(width - 100, height - 50),
    scale=scale*0.8,
    text='LOGIN',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)
control_button = ImageButton(
    image_path=text_box_img,
    pos=(300, height - 50),
    scale=scale*0.8,
    text='Controls',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

settings_button = ImageButton(
    image_path=text_box_img,
    pos=(100, height - 50),
    scale=scale*0.8,
    text='Settings',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

# ---------------



leaderboard_button = ImageButton(
    image_path=text_box_img,
    pos=(width - 300, height - 50),
    scale=scale * 0.8,
    text='LEADERBOARD',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size*0.95,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

# info_button = ImageButton(
#     image_path=text_box_img,
#     pos=(width - 100, height - 100),
#     scale=scale*0.8,
#     text='Game Info',
#     font_path=r'assets\font\slkscr.ttf',  # or any other font path
#     font_size=font_size*0.8,  # dynamic size ~29 at 720p
#     text_color='white',
#     text_anti_alias=global_vars.TEXT_ANTI_ALIASING
# )


has_changes = False
def show_confirmation_modals(font=None):
    # Use cached font if not provided
    if font is None:
        font = global_vars.get_font(60)

    if no_swap:
        create_title('(The existing key will be leave empty)', font, 0.5, height * 0.5)
    else:
        create_title('(The existing key will be swapped)', font, 0.5, height * 0.5)
    # create_title('Key already in use', font, 1, height * 0.40, color=(150,150,150))
    # create_title('Key already in use', font, 1, height * 0.40, color=(150,10,10))
    color=(150,150,150)
    
    create_title('Key already in use', font, 1, height * 0.40, color)
        
def save_before_exiting_modal(font=None):
    if font is None:
        font = global_vars.get_font(60)
    create_title('Save before exiting!', font, 0.5, height * 0.95, x_offset=width*0.35)
   
    



def show_controls(font=None):
    # Display controls title
    draw_black_screen(0.2,size=(width*0.05, height * 0.2, width*0.44, height*0.65))
    draw_black_screen(0.2,size=(width*0.45 + width*0.05, height * 0.2,  width*0.44, height*0.65))
    if font is None:
        font = global_vars.get_font(40)
    create_title('CONTROLS', global_vars.get_font(60), 1, height * 0.1)
    
    # Player 1 Controls
    create_title('Player 1:', font, 1, height * 0.25, angle=0, x_offset=width *0.33)

    # Player 2 Controls
    create_title('Player 2:', font, 1, height * 0.25, angle=0, x_offset=((width *0.33) + (width * 0.9)))
    


    w_margin = 0.143
    h_margin = 0.02

    # width_half = width*0.5
    
    create_title("Attack", font, 0.5, height * (base_height - h_margin), color=white, angle=0, x_offset=width*(base_width + w_margin))
    create_title("Special", font, 0.5, height * ((base_height + h_gap) - h_margin), color=white, angle=0, x_offset=width*(base_width + w_margin))
    

    create_title("Move", font, 0.5, height * ((base_height + h_gap) - h_margin - 0.03), color=white, angle=0, x_offset=width*((base_width + 2*w_gap) + w_margin))
    create_title("Left", font, 0.5, height * ((base_height + h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 2*w_gap) + w_margin))
    

    create_title("Jump", font, 0.5, height * ((base_height - h_margin)), color=white, angle=0, x_offset=width*((base_width + 4*w_gap) + w_margin))

    create_title("Move", font, 0.5, height * ((base_height + h_gap) - h_margin - 0.03), color=white, angle=0, x_offset=width*((base_width + 6*w_gap) + w_margin))
    create_title("Right", font, 0.5, height * ((base_height + h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 6*w_gap) + w_margin))
    
    
    create_title("Skill 1", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width) + w_margin))
    create_title("Skill 2", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 2*w_gap) + w_margin))
    create_title("Skill 3", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 4*w_gap) + w_margin))
    create_title("Skill 4", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 6*w_gap) + w_margin))




    create_title("Attack", font, 0.5, height * (base_height - h_margin), color=white, angle=0, x_offset=width*(base_width + w_margin) + width_half*2)
    create_title("Special", font, 0.5, height * ((base_height + h_gap) - h_margin), color=white, angle=0, x_offset=width*(base_width + w_margin) + width_half*2)
    

    create_title("Move", font, 0.5, height * ((base_height + h_gap) - h_margin - 0.03), color=white, angle=0, x_offset=width*((base_width + 2*w_gap) + w_margin) + width_half*2)
    create_title("Left", font, 0.5, height * ((base_height + h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 2*w_gap) + w_margin) + width_half*2)
    

    create_title("Jump", font, 0.5, height * ((base_height - h_margin)), color=white, angle=0, x_offset=width*((base_width + 4*w_gap) + w_margin) + width_half*2)

    create_title("Move", font, 0.5, height * ((base_height + h_gap) - h_margin - 0.03), color=white, angle=0, x_offset=width*((base_width + 6*w_gap) + w_margin) + width_half*2)
    create_title("Right", font, 0.5, height * ((base_height + h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 6*w_gap) + w_margin) + width_half*2)
    
    
    create_title("Skill 1", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width) + w_margin) + width_half*2)
    create_title("Skill 2", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 2*w_gap) + w_margin) + width_half*2)
    create_title("Skill 3", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 4*w_gap) + w_margin) + width_half*2)
    create_title("Skill 4", font, 0.5, height * ((base_height + 2.5*h_gap) - h_margin), color=white, angle=0, x_offset=width*((base_width + 6*w_gap) + w_margin) + width_half*2)

    if getattr(global_vars, 'ENABLE_UNIVERSAL_DASH', False) or getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False):
        kb = key.read_settings()
        for p_idx, x_off in (('p1', 0), ('p2', width_half * 2)):
            parts = []
            if getattr(global_vars, 'ENABLE_UNIVERSAL_DASH', False):
                d_label = display_inputs(kb.get(f'dash_{p_idx}', (0, 'SHIFT'))[1])
                parts.append(f"Dash:{d_label}")
            if getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False):
                a1 = display_inputs(kb.get(f'active_item_1_{p_idx}', (0, '1'))[1])
                a2 = display_inputs(kb.get(f'active_item_2_{p_idx}', (0, '2'))[1])
                parts.append(f"Items:{a1}/{a2}")
            if parts:
                create_title("  ".join(parts), font, 0.45, height * 0.815, color=gold, angle=0, x_offset=width * (base_width + 3 * w_gap) + x_off)








import loader as Save

from typing import Callable, Any

def fade(background:pygame.Surface, action:Callable[[Any], Any], fade_duration=MENU_FADE_DURATION, immediate_load=False):
    '''Uses current single background frame to cover the current screen with current background,
    displays loading image and fading into provided function.

    - background: Single background image (must be a surface).

    - action: Function to be called after fade

    - fade_duration: How long to turn screen black.

    - immediate_load: If True, calls the assigned function immediately (displays loading, no black fade).'''
    # background = pygame.transform.scale(
    #     pygame.image.load(r'assets\backgrounds\12.png').convert(), (width, height))

    fade_overlay = pygame.Surface((width, height))
    fade_overlay.fill((0, 0, 0))
    fade_alpha = 0
    fading = True
    fade_start_time = pygame.time.get_ticks()

    while True:
        for event in main.pygame.event.get():
            if event.type == main.pygame.QUIT:
                main.pygame.quit()
                exit()

        if fading:
            screen.blit(background, (0, 0))
            loading.draw(screen, pygame.mouse.get_pos())
            current_time = pygame.time.get_ticks()
            # pygame.time.get_ticks()
            fade_elapsed = current_time - fade_start_time
            fade_alpha = min(255, int((fade_elapsed / fade_duration) * 255))
            fade_overlay.set_alpha(fade_alpha)
            screen.blit(fade_overlay, (0, 0)) if not immediate_load else None
            # print(fade_alpha, not immediate_load)
            if fade_alpha >= 255 and not immediate_load:
                end_result = action()
                fading = False
                return end_result
            if fade_alpha >= 10 and immediate_load: # load function immediately (just displaying first frame)
                end_result = action()
                fading = False
                return end_result
            
        pygame.display.update()
        main.clock.tick(main.FPS)

# def counter(itemlist): # this one is a dud
#     count = 0
#     for item in itemlist:
#         if item.is_selected():
#             count += 1
#     # print(count)
#     return count



def item_list(itemlist): # at least it works, not reusable tho
    value_list = []
    for i, item in enumerate(itemlist):
        if item.is_selected():
            value_list.append(item)
    return value_list


def draw_grid(screen, width=1280, height=720, grid_size=35, color=(100, 100, 100)):
    cell_width = width // grid_size
    cell_height = height // grid_size

    font = global_vars.get_font(20, None)

    for i in range(grid_size + 1):
        # Vertical lines
        x = i * cell_width
        # pygame.draw.line(screen, color, (x, 0), (x, height), 1)

        # Horizontal lines
        y = i * cell_height
        pygame.draw.line(screen, color, (0, y), (width, y), 1)

    for row in range(grid_size):
        for col in range(grid_size):
            x = (col + 1) * cell_width
            y = row * cell_height

            # Reverse Y: higher numbers at the top
            reversed_y = height - y
            # pos_text = f"{x}, {reversed_y}"
            pos_text = f"{reversed_y}"

            text_surface = font.render(pos_text, global_vars.TEXT_ANTI_ALIASING, (150, 150, 255))
            screen.blit(text_surface, (x - 5, y + 2))


        
# def map_selection():

#     font = pygame.font.Font(fr'assets\font\slkscr.ttf', 100)
#     default_size = ((main.width * main.DEFAULT_HEIGHT) / (main.height * main.DEFAULT_WIDTH))

#     while True:
#         keys = pygame.key.get_pressed()
#         mouse_pos = pygame.mouse.get_pos()
#         mouse_press = pygame.mouse.get_pressed()
#         key_press = pygame.key.get_pressed()

#         main.screen.fill((0, 0, 0))
#         for event in pygame.event.get():
#             if event.type == pygame.QUIT:
#                 pygame.quit()
#                 exit()   

#             if event.type == pygame.MOUSEBUTTONDOWN:
#                 if play_button.is_clicked(event.pos):
#                     # fade(background, menu)
#                     return
#             if keys[pygame.K_RETURN]:
#                 return

        # main.screen.blit(background, (0, 0))
        # Animate_BG.waterfall_night_bg.display(screen, speed=50) if not global_vars.SMOOTH_BG else Animate_BG.smooth_waterfall_night_bg.display(screen, speed=50)
        # create_title('Map Selection', font, default_size, height * 0.1)
        # menu_button.draw(screen, mouse_pos)

        # pygame.display.update()
        # xaxa.tick(main.FPS)
def run_background(bg):
    bg.display(screen)
import time

# ── Phase D: host-authoritative state sync ──
# Render runs at 60 FPS; this is only how often the host SENDS snapshots over the
# socket. 30Hz halves bandwidth/CPU and is gentler on a slow (WiFi) client; bump
# to 60 to A/B test tighter sync on a fast link.
NET_STATE_TICK_HZ = 30
NET_STATE_TICK_MS = 1000 / NET_STATE_TICK_HZ
NET_INTERP_DELAY_S = 0.045


def _extract_cc_meta_from_sources(sources):
    """Extract compact JSON-safe CC metadata [hero_name, is_sp, skill_idx, skill_name, rem_s, max_s]."""
    best_rem = None
    best_meta = None
    for src in (sources or ()):
        if src is None or (hasattr(src, 'alive') and not src.alive()):
            continue
        frames = getattr(src, 'frames', None)
        fdur = float(getattr(src, 'frame_duration', 0) or 0)
        rep = int(getattr(src, 'repeat_animation', 1) or 1)
        rem_s, max_s = None, None
        if frames and fdur > 0:
            tot = max(1, len(frames) * rep)
            cur = int(getattr(src, 'current_repeat', 0) or 0) * len(frames) + int(getattr(src, 'frame_index', 0) or 0)
            max_s = round((tot * fdur) / 1000.0, 2)
            rem_s = round(max(0.0, ((tot - cur) * fdur) / 1000.0), 2)
        if best_meta is None or (rem_s is not None and (best_rem is None or rem_s > best_rem)):
            caster = getattr(src, 'who_attacks', None)
            h_name = getattr(src, '_source_hero_name', None) or (
                caster.__class__.__name__.replace('_', ' ') if caster is not None else None
            )
            is_sp = getattr(src, '_source_is_special', None)
            if is_sp is None:
                is_sp = bool(getattr(caster, 'special_active', False)) if caster is not None else False
            sk_idx = getattr(src, '_source_skill_idx', None)
            sk_name = getattr(src, '_source_skill_name', None)
            best_rem = rem_s
            best_meta = [h_name, bool(is_sp), sk_idx, sk_name, rem_s, max_s]
    return best_meta


def serialize_hero(h):
    """Snapshot the crucial, host-authoritative state of one hero using relative timers."""
    now_ticks = pygame.time.get_ticks()
    paused_total = getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
    now_sec = (now_ticks - paused_total) / 1000.0
    now_unpaused_ms = now_ticks - paused_total

    imm_rem = (
        max(0, int(getattr(h, 'immortality_duration', 0) - now_unpaused_ms))
        if getattr(h, 'immortality_activated', False)
        else 0
    )
    invis_rem = (
        max(0, int(getattr(h, 'invisible_duration', 0) - now_ticks))
        if getattr(h, 'invisible', False)
        else 0
    )
    fly_rem = (
        max(0, int(getattr(h, 'flying_duration', 0) - now_ticks))
        if getattr(h, 'flying', False)
        else 0
    )
    atk_hasted = bool(getattr(h, 'atk_hasted', False))
    haste_rem = (
        max(0, int(getattr(h, 'atk_haste_duration', 0) - now_unpaused_ms))
        if atk_hasted
        else 0
    )
    reviving = bool(getattr(h, 'reviving', False))
    revive_dur = int(getattr(h, 'revive_duration_ms', 4000))
    revive_rem = max(0, (int(getattr(h, 'revive_start_time', 0)) + revive_dur) - now_unpaused_ms) if reviving else 0
    rev_invuln_dur = int(getattr(h, '_revive_invuln_dur_ms', 5000) or 5000)
    rev_invuln_rem = max(0, int(getattr(h, '_revive_invuln_until', 0) or 0) - now_unpaused_ms)
    shackle_dur = int(getattr(h, '_shackle_immune_dur_ms', 1500) or 1500)
    shackle_rem = max(0, int(getattr(h, '_shackle_immune_until', 0) or 0) - now_unpaused_ms)
    dmg_imm_rem = max(0, int(getattr(h, 'damage_immune_until', 0)) - now_unpaused_ms)
    out_zero_rem = max(0, int(getattr(h, 'outgoing_damage_zero_until', 0)) - now_unpaused_ms)
    gw_rem = max(0, int(getattr(h, 'grievous_wounds_until', 0)) - now_unpaused_ms)

    lb_active = bool(getattr(h, '_last_breath_active', False))
    lb_dur_s = float(getattr(h, '_last_breath_dur_s', 5.0) or 5.0)
    lb_rem_ms = max(0, int(round((float(getattr(h, '_last_breath_end_time_s', now_sec)) - now_sec) * 1000.0))) if lb_active else 0

    sb_stacks = [
        st for st in (getattr(h, '_slow_burn_stacks', None) or ())
        if st.get('ticks_left', 0) > 0 and now_unpaused_ms < st.get('expires_at', 0)
    ]
    sb_count = len(sb_stacks)
    sb_rem_ms = max(0, int(max(st['expires_at'] for st in sb_stacks) - now_unpaused_ms)) if sb_count > 0 else 0

    me_pool = float(getattr(h, '_mana_essence_pool', 0.0) or 0.0)
    me_ticks = int(getattr(h, '_mana_essence_ticks_left', 0) or 0)
    me_rem_ms = max(0, int(getattr(h, '_mana_essence_end_ms', 0) or 0) - now_unpaused_ms) if (me_pool > 0.001 and me_ticks > 0) else 0

    cc_meta = {}
    if getattr(h, 'stunned', False):
        m = _extract_cc_meta_from_sources([getattr(h, '_stun_source', None)])
        if m is not None:
            cc_meta['stunned'] = m
    if getattr(h, 'frozen', False):
        m = _extract_cc_meta_from_sources(getattr(h, '_freeze_sources', None))
        if m is not None:
            cc_meta['frozen'] = m
    if getattr(h, 'rooted', False):
        m = _extract_cc_meta_from_sources(getattr(h, '_root_sources', None))
        if m is not None:
            cc_meta['rooted'] = m
    if getattr(h, 'slowed', False):
        raw_sl = getattr(h, '_slow_sources', None) or []
        sl_srcs = [s for s in raw_sl if getattr(s, 'status_effect', None) != 'enemy_stick']
        m = _extract_cc_meta_from_sources(sl_srcs)
        if m is not None:
            cc_meta['slowed'] = m
    if getattr(h, 'silenced', False):
        m = _extract_cc_meta_from_sources(getattr(h, '_silence_sources', None))
        if m is not None:
            cc_meta['silenced'] = m

    basic_interval = h.calculate_basic_attack_interval() if hasattr(h, 'calculate_basic_attack_interval') else 500
    basic_elapsed = now_ticks - getattr(h, 'last_basic_attack_time', -999999)
    basic_cd_rem = max(0, int(basic_interval - basic_elapsed))

    items_cd = []
    for it in getattr(h, 'items', []) or []:
        cd_s = float(getattr(it, 'cooldown', 0) or 0)
        if cd_s > 0:
            rem_s = max(0.0, cd_s - (now_sec - float(getattr(it, 'last_used', 0.0))))
        else:
            rem_s = 0.0
        items_cd.append(rem_s)

    return {
        # ─────────────────────────────
        # Core Resources
        # ─────────────────────────────
        'health': h.health,
        'mana': h.mana,
        'special': h.special,
        'temp_hp': h.temp_hp,

        'max_health': h.max_health,
        'max_mana': h.max_mana,
        'max_temp_hp': getattr(h, 'max_temp_hp', 0),

        # ─────────────────────────────
        # Position & Movement
        # ─────────────────────────────
        'x': h.x_pos,
        'y': h.y_pos,
        'yv': h.y_velocity,

        'jump': h.jumping,
        'running': h.running,
        'facing_right': h.facing_right,
        'dashing': bool(getattr(h, 'dashing', False)),
        'ult_rushing': bool(getattr(h, '_ult_rushing', False)),

        'speed': h.speed,
        'speed_multiplier': getattr(h, 'speed_multiplier', 1.0),

        # ─────────────────────────────
        # Status Effects & Hero Buffs
        # ─────────────────────────────
        'frozen': h.frozen,
        'rooted': h.rooted,

        'slowed': h.slowed,
        'slow_speed': h.slow_speed,

        'silenced': h.silenced,
        'stunned': h.stunned,
        'cc_meta': cc_meta,

        'hasted': bool(getattr(h, 'hasted', False) or atk_hasted),
        'atk_hasted': atk_hasted,
        'atk_haste_remaining_ms': haste_rem,
        'haste_is_special': bool(getattr(h, '_haste_is_special', False)),
        'haste_max_s': float(getattr(h, '_haste_max_s', 0.0) or 0.0),
        'flying': bool(getattr(h, 'flying', False)),
        'flying_remaining_ms': fly_rem,
        'flying_is_special': bool(getattr(h, '_flying_is_special', False)),
        'flying_max_s': float(getattr(h, '_flying_max_s', 0.0) or 0.0),
        'invisible': bool(getattr(h, 'invisible', False)),
        'invisible_remaining_ms': invis_rem,
        'invisible_is_special': bool(getattr(h, '_invisible_is_special', False)),
        'invisible_max_s': float(getattr(h, '_invisible_max_s', 0.0) or 0.0),
        'casting_invisible': bool(getattr(h, 'casting_invisible', False)),
        'sp_cast_is_special': bool(getattr(h, '_sp_cast_is_special', False)),

        # ─────────────────────────────
        # Attack States
        # ─────────────────────────────
        'attacking1': h.attacking1,
        'attacking2': h.attacking2,
        'attacking3': h.attacking3,

        'attacking4': h.sp_attacking,
        'basic_attacking': h.basic_attacking,

        'special_active': h.special_active,
        'basic_cd_remaining_ms': basic_cd_rem,

        # Forest Ranger Arrow Volley state
        'jump_attack_pending': bool(getattr(h, 'jump_attack_pending', False)),
        'jump_done': bool(getattr(h, 'jump_done', True)),

        # death sync
        'dead': h.is_dead() if hasattr(h, 'is_dead') else False,

        # ─────────────────────────────
        # Immortality & Items & Buffs
        # ─────────────────────────────
        'immortality_activated': h.immortality_activated,
        'immortality_duration': h.immortality_duration,
        'immortality_remaining_ms': imm_rem,
        'reviving': reviving,
        'revive_remaining_ms': revive_rem,
        'revive_duration_ms': revive_dur,
        'revive_invuln_remaining_ms': rev_invuln_rem,
        'revive_invuln_dur_ms': rev_invuln_dur,
        'shackle_immune_remaining_ms': shackle_rem,
        'shackle_immune_dur_ms': shackle_dur,
        'last_breath_active': lb_active,
        'last_breath_remaining_ms': lb_rem_ms,
        'last_breath_dur_s': lb_dur_s,
        'slow_burn_count': sb_count,
        'slow_burn_remaining_ms': sb_rem_ms,
        'mana_essence_pool': round(me_pool, 2),
        'mana_essence_ticks_left': me_ticks,
        'mana_essence_remaining_ms': me_rem_ms,
        'damage_immune_remaining_ms': dmg_imm_rem,
        'outgoing_zero_remaining_ms': out_zero_rem,
        'grievous_wounds_remaining_ms': gw_rem,
        'grievous_wounds_reduction': getattr(h, 'grievous_wounds_reduction', 0.0) if gw_rem > 0 else 0.0,
        'banner_temp_hp': getattr(h, 'banner_temp_hp', 0.0),
        'banner_static_temp_hp': getattr(h, 'banner_static_temp_hp', 0.0),
        'banner_regenerating': bool(getattr(h, '_banner_regenerating', False)),
        'wrench_temp_hp': getattr(h, 'wrench_temp_hp', 0.0),
        'spell_barrier': getattr(h, 'spell_barrier', 0.0),
        'physical_barrier': getattr(h, 'physical_barrier', 0.0),
        'max_spell_barrier': getattr(h, 'max_spell_barrier', 0.0),
        'max_physical_barrier': getattr(h, 'max_physical_barrier', 0.0),
        'items_cd': items_cd,

        # ─────────────────────────────
        # Cooldowns
        # ─────────────────────────────
        'skills_cd': [
            skill.get_skill_cooldown()
            for skill in h.attacks
        ],

        'special_skills_cd': [
            skill.get_skill_cooldown()
            for skill in h.attacks_special
        ],
    }


def serialize_hero_movement(h):
    """Slim P2->P1 snapshot containing only fields read by the host."""
    return {
        'x': h.x_pos,
        'y': h.y_pos,
        'yv': h.y_velocity,
        'jump': h.jumping,
        'running': h.running,
        'facing_right': h.facing_right,
        'dashing': bool(getattr(h, 'dashing', False)),
    }


def serialize_summon(s):
    """Serialize one host summon instance for LAN P2 mirror rendering."""
    return {
        'id': getattr(s, 'net_id', 0),
        'type': getattr(s, 'summon_type', 'skeleton'),
        'player_type': getattr(s, 'player_type', 1),
        'name': getattr(s, 'name', 'Summon'),
        'x': s.x_pos,
        'y': s.y_pos,
        'facing_right': bool(getattr(s, 'facing_right', True)),
        'running': bool(getattr(s, 'running', False)),
        'attacking': bool(getattr(s, 'attacking', False)),
        'atk_seq': int(getattr(s, '_net_attack_seq', 0)),
        'health': float(s.health),
        'max_health': float(s.max_health),
        'temp_hp': float(getattr(s, 'temp_hp', 0.0)),
        'frozen': bool(getattr(s, 'frozen', False)),
        'rooted': bool(getattr(s, 'rooted', False)),
        'slowed': bool(getattr(s, 'slowed', False)),
        'stunned': bool(getattr(s, 'stunned', False)),
        'silenced': bool(getattr(s, 'silenced', False)),
    }


def apply_summons_state(summons_data, hero1, hero2):
    """Reconcile P2's mirror summons in global_vars.summon_display against host state."""
    from summon import SummonManager, get_summon_class

    if summons_data is None:
        return

    existing_by_id = {
        getattr(s, 'net_id', 0): s
        for s in list(global_vars.summon_display)
        if getattr(s, 'net_id', 0)
    }
    seen_ids = set()

    for entry in summons_data:
        nid = entry.get('id')
        if not nid:
            continue
        seen_ids.add(nid)
        pt = entry.get('player_type', 1)
        owner = hero1 if pt == 1 else hero2
        opp = hero2 if pt == 1 else hero1
        enemies = [opp] if opp is not None else []

        s = existing_by_id.get(nid)
        if s is None:
            summon_cls = get_summon_class(entry.get('type', 'skeleton'))
            s = SummonManager.spawn(
                summon_cls,
                owner=owner,
                enemy_list=enemies,
                x=entry.get('x'),
                y=entry.get('y'),
                net_id=nid,
            )
            s.name = entry.get('name', s.name)

        s.x_pos = entry.get('x', s.x_pos)
        s.y_pos = entry.get('y', s.y_pos)
        s.facing_right = entry.get('facing_right', s.facing_right)
        s.running = entry.get('running', False)
        s.health = entry.get('health', s.health)
        s.max_health = entry.get('max_health', s.max_health)
        s.temp_hp = entry.get('temp_hp', 0.0)
        s.frozen = entry.get('frozen', False)
        s.rooted = entry.get('rooted', False)
        s.slowed = entry.get('slowed', False)
        s.stunned = entry.get('stunned', False)
        s.silenced = entry.get('silenced', False)

        atk_seq = int(entry.get('atk_seq', 0))
        if atk_seq > getattr(s, '_last_synced_attack_seq', 0):
            s._last_synced_attack_seq = atk_seq
            if hasattr(s, 'trigger_mirror_attack_visual'):
                s.trigger_mirror_attack_visual()
        elif not entry.get('attacking', False) and not s.attacking:
            s.attacking = False

        s._sync_rect_to_pos()

    for nid, s in existing_by_id.items():
        if nid not in seen_ids:
            SummonManager._unregister_summon(s)
            s._despawned = True
            s.kill()


def _reconstruct_relative_timers(h, s, now_ticks, now_sec):
    """Apply host-relative timers, buff/debuff metadata, and aura VFX onto P2 using P2's local clock."""
    now_unpaused_ms = now_ticks - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)

    if hasattr(h, 'immortality_activated'):
        h.immortality_activated = bool(s.get('immortality_activated', h.immortality_activated))
        if h.immortality_activated and 'immortality_remaining_ms' in s:
            h.immortality_duration = now_ticks + int(s['immortality_remaining_ms'])
        elif not h.immortality_activated:
            h.immortality_duration = 0

    if hasattr(h, 'invisible'):
        h.invisible = bool(s.get('invisible', False))
        if h.invisible and 'invisible_remaining_ms' in s:
            h.invisible_duration = now_ticks + int(s['invisible_remaining_ms'])
        elif not h.invisible:
            h.invisible_duration = 0
    if hasattr(h, 'casting_invisible') and 'casting_invisible' in s:
        h.casting_invisible = bool(s['casting_invisible'])
    if 'invisible_is_special' in s:
        h._invisible_is_special = bool(s['invisible_is_special'])
    if 'invisible_max_s' in s and float(s['invisible_max_s']) > 0.0:
        h._invisible_max_s = float(s['invisible_max_s'])

    if hasattr(h, 'flying'):
        h.flying = bool(s.get('flying', False))
        if h.flying and 'flying_remaining_ms' in s:
            h.flying_duration = now_ticks + int(s['flying_remaining_ms'])
        elif not h.flying:
            h.flying_duration = 0
    if 'flying_is_special' in s:
        h._flying_is_special = bool(s['flying_is_special'])
    if 'flying_max_s' in s and float(s['flying_max_s']) > 0.0:
        h._flying_max_s = float(s['flying_max_s'])

    if hasattr(h, 'atk_hasted') and 'atk_hasted' in s:
        h.atk_hasted = bool(s['atk_hasted'])
        if h.atk_hasted and 'atk_haste_remaining_ms' in s:
            h.atk_haste_duration = now_unpaused_ms + int(s['atk_haste_remaining_ms'])
        elif not h.atk_hasted:
            h.atk_haste_duration = 0
    if 'haste_is_special' in s:
        h._haste_is_special = bool(s['haste_is_special'])
    if 'haste_max_s' in s and float(s['haste_max_s']) > 0.0:
        h._haste_max_s = float(s['haste_max_s'])
    if 'sp_cast_is_special' in s:
        h._sp_cast_is_special = bool(s['sp_cast_is_special'])
    if 'ult_rushing' in s and hasattr(h, '_ult_rushing'):
        h._ult_rushing = bool(s['ult_rushing'])

    if 'items_cd' in s and getattr(h, 'items', None):
        for i, rem_s in enumerate(s['items_cd']):
            if i < len(h.items):
                it = h.items[i]
                cd_s = float(getattr(it, 'cooldown', 0) or 0)
                if cd_s > 0:
                    if rem_s == 0 and (now_sec - float(getattr(it, 'last_used', 0.0))) < 0.35:
                        continue
                    it.last_used = now_sec - max(0.0, cd_s - float(rem_s))

    if hasattr(h, 'reviving'):
        rev = bool(s.get('reviving', False))
        h.reviving = rev
        if rev:
            dur_ms = int(s.get('revive_duration_ms', getattr(h, 'revive_duration_ms', 4000)))
            rem_ms = int(s.get('revive_remaining_ms', 0))
            h.revive_duration_ms = max(1, dur_ms)
            h.revive_start_time = now_unpaused_ms - max(0, dur_ms - rem_ms)
            h._revive_last_tick_ms = now_unpaused_ms
        else:
            h.revive_start_time = 0

    if 'revive_invuln_remaining_ms' in s:
        r_rem = int(s['revive_invuln_remaining_ms'])
        h._revive_invuln_dur_ms = int(s.get('revive_invuln_dur_ms', 5000) or 5000)
        h._revive_invuln_until = (now_unpaused_ms + r_rem) if r_rem > 0 else 0

    if 'shackle_immune_remaining_ms' in s:
        sh_rem = int(s['shackle_immune_remaining_ms'])
        h._shackle_immune_dur_ms = int(s.get('shackle_immune_dur_ms', 1500) or 1500)
        h._shackle_immune_until = (now_unpaused_ms + sh_rem) if sh_rem > 0 else 0

    if 'last_breath_active' in s:
        lb_on = bool(s['last_breath_active'])
        h._last_breath_active = lb_on
        if lb_on:
            h._last_breath_dur_s = float(s.get('last_breath_dur_s', 5.0) or 5.0)
            h._last_breath_end_time_s = now_sec + (max(0, int(s.get('last_breath_remaining_ms', 0))) / 1000.0)
        else:
            h._last_breath_end_time_s = 0.0

    if 'mana_essence_remaining_ms' in s:
        me_rem = int(s['mana_essence_remaining_ms'])
        me_pool = float(s.get('mana_essence_pool', 0.0) or 0.0)
        me_ticks = int(s.get('mana_essence_ticks_left', 0) or 0)
        if me_rem > 0 and me_pool > 0.001 and me_ticks > 0:
            h._mana_essence_pool = me_pool
            h._mana_essence_ticks_left = me_ticks
            h._mana_essence_end_ms = now_unpaused_ms + me_rem
        else:
            h._mana_essence_pool = 0.0
            h._mana_essence_ticks_left = 0
            h._mana_essence_end_ms = 0

    for attr, rem_key in (
        ('damage_immune_until', 'damage_immune_remaining_ms'),
        ('outgoing_damage_zero_until', 'outgoing_zero_remaining_ms'),
        ('grievous_wounds_until', 'grievous_wounds_remaining_ms'),
    ):
        if rem_key in s:
            rem = int(s[rem_key])
            setattr(h, attr, (now_unpaused_ms + rem) if rem > 0 else 0)
    if 'grievous_wounds_reduction' in s:
        h.grievous_wounds_reduction = float(s['grievous_wounds_reduction'])

    # Mirror Venom Vial Grievous Wounds aura VFX on P2
    if 'grievous_wounds_remaining_ms' in s:
        gw_rem = int(s['grievous_wounds_remaining_ms'])
        gw_vfx = getattr(h, '_grievous_vfx', None)
        if gw_rem > 0 and not (hasattr(h, 'is_dead') and h.is_dead()):
            if gw_vfx is None or not gw_vfx.alive():
                try:
                    import player as _pl
                    _pl.apply_grievous_wounds_effect(
                        h,
                        duration_ms=gw_rem,
                        reduction=float(s.get('grievous_wounds_reduction', 0.50)),
                        dps=0.0,
                    )
                except Exception:
                    pass
        elif gw_vfx is not None and gw_vfx.alive():
            try:
                gw_vfx.kill_self()
            except Exception:
                gw_vfx.kill()
            h._grievous_vfx = None

    # Mirror Fire Wizard Slow Burn debuff HUD stacks + flame aura VFX on P2
    if 'slow_burn_count' in s:
        sb_cnt = int(s.get('slow_burn_count', 0) or 0)
        sb_rem = int(s.get('slow_burn_remaining_ms', 0) or 0)
        sb_vfx = getattr(h, '_slow_burn_vfx', None)
        if sb_cnt > 0 and sb_rem > 0 and not (hasattr(h, 'is_dead') and h.is_dead()):
            exp_ms = now_unpaused_ms + sb_rem
            h._slow_burn_stacks = [{'ticks_left': 1, 'expires_at': exp_ms} for _ in range(sb_cnt)]
            if getattr(h, '_slow_burn_icon', None) is None:
                try:
                    cands = list(h.enemy) if isinstance(getattr(h, 'enemy', None), (list, tuple)) else ([h.enemy] if getattr(h, 'enemy', None) is not None else [])
                    for c in cands:
                        if c is not None and getattr(c, 'has_slow_burn_trait', False) and len(getattr(c, 'attacks', ())) > 1:
                            h._slow_burn_icon = getattr(c.attacks[1], 'skill_img', None)
                            break
                except Exception:
                    pass
            if sb_vfx is None or not sb_vfx.alive():
                try:
                    import player as _pl
                    sb_frames = _pl._get_slow_burn_vfx_frames()
                    if sb_frames:
                        bx, by = h.get_body_center() if hasattr(h, 'get_body_center') else h.hitbox_rect.center
                        sb_vfx = main.Attack_Display(
                            x=bx, y=by,
                            frames=sb_frames,
                            frame_duration=28,
                            repeat_animation=999,
                            dmg=0, final_dmg=0,
                            who_attacks=h, who_attacked=[],
                            speed=0, moving=False, heal=False,
                            continuous_dmg=False, per_end_dmg=(False, False),
                            disable_collide=True, stun=(False, 0),
                            sound=(False, None, None, None), kill_collide=False,
                            follow=(False, True), follow_self=True, follow_offset=(0, 0),
                        )
                        h._slow_burn_vfx = sb_vfx
                        attack_display.add(sb_vfx)
                except Exception:
                    pass
        else:
            h._slow_burn_stacks = []
            if sb_vfx is not None and sb_vfx.alive():
                try:
                    sb_vfx.kill_self()
                except Exception:
                    sb_vfx.kill()
                h._slow_burn_vfx = None

    if 'cc_meta' in s:
        ccm = s.get('cc_meta')
        h._net_cc_meta = {'ts': now_unpaused_ms, 'entries': ccm} if ccm else None

    for pool in (
        'banner_temp_hp',
        'banner_static_temp_hp',
        'wrench_temp_hp',
        'spell_barrier',
        'physical_barrier',
        'max_spell_barrier',
        'max_physical_barrier',
    ):
        if pool in s and hasattr(h, pool):
            setattr(h, pool, float(s[pool]))
    if 'banner_regenerating' in s:
        h._banner_regenerating = bool(s['banner_regenerating'])


def apply_hero_state(h, s, x=None, y=None):
    """Apply a serialized hero state snapshot to a live hero object."""
    if h is None or s is None:
        return

    now_ticks = pygame.time.get_ticks()
    now_sec = (now_ticks - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)) / 1000.0

    # ── Core Resources ──
    h.health = s.get('health', h.health)
    h.mana = s.get('mana', h.mana)
    h.special = s.get('special', h.special)
    h.temp_hp = s.get('temp_hp', h.temp_hp)
    h.max_health = s.get('max_health', h.max_health)
    h.max_mana = s.get('max_mana', h.max_mana)
    if hasattr(h, 'max_temp_hp'):
        h.max_temp_hp = s.get('max_temp_hp', h.max_temp_hp)
    if s.get('dead', False) and h.health > 0:
        h.health = 0

    # ── Position & Movement ──
    h.x_pos = x if x is not None else s.get('x', h.x_pos)
    h.y_pos = y if y is not None else s.get('y', h.y_pos)
    h.y_velocity = s.get('yv', h.y_velocity)
    h.jumping = s.get('jump', h.jumping)
    h.facing_right = s.get('facing_right', h.facing_right)
    h.running = s.get('running', h.running)
    h.speed = s.get('speed', h.speed)
    if hasattr(h, 'dashing'):
        h.dashing = bool(s.get('dashing', h.dashing))
    if hasattr(h, 'speed_multiplier'):
        h.speed_multiplier = s.get('speed_multiplier', h.speed_multiplier)

    # ── Status Effects & Relative Timers ──
    h.frozen = s.get('frozen', h.frozen)
    h.rooted = s.get('rooted', h.rooted)
    h.slowed = s.get('slowed', h.slowed)
    h.slow_speed = s.get('slow_speed', h.slow_speed)
    h.silenced = s.get('silenced', h.silenced)
    h.stunned = s.get('stunned', h.stunned)
    if hasattr(h, 'hasted'):
        h.hasted = bool(s.get('hasted', False))
    _reconstruct_relative_timers(h, s, now_ticks, now_sec)

    # ── Attacking States (protect freshly replayed skill_event animations from stale False snapshots) ──
    a1 = bool(s.get('attacking1', h.attacking1))
    a2 = bool(s.get('attacking2', h.attacking2))
    a3 = bool(s.get('attacking3', h.attacking3))
    a4 = bool(s.get('attacking4', h.sp_attacking))
    ab = bool(s.get('basic_attacking', h.basic_attacking))

    h._host_attacking1      = a1
    h._host_attacking2      = a2
    h._host_attacking3      = a3
    h._host_sp_attacking    = a4
    h._host_basic_attacking = ab

    ev_guard = now_ticks < int(getattr(h, '_p2_event_anim_until', 0) or 0)
    if ev_guard:
        if h.attacking1 and not a1:
            a1 = True
        if h.attacking2 and not a2:
            a2 = True
        if h.attacking3 and not a3:
            a3 = True
        if h.sp_attacking and not a4:
            a4 = True
        if h.basic_attacking and not ab:
            ab = True

    if a1 and not h.attacking1:
        h.player_atk1_index = 0
        h.player_atk1_index_flipped = 0
        if hasattr(h, 'player_atk1_2nd_index'):
            h.player_atk1_2nd_index = 0
            h.player_atk1_2nd_index_flipped = 0
    if a2 and not h.attacking2:
        h.player_atk2_index = 0
        h.player_atk2_index_flipped = 0
    if a3 and not h.attacking3:
        h.player_atk3_index = 0
        h.player_atk3_index_flipped = 0
    if a4 and not h.sp_attacking:
        h.player_sp_index = 0
        h.player_sp_index_flipped = 0
        if getattr(h, 'target', None) is None and hasattr(h, 'single_target'):
            h.single_target()
    if ab and not h.basic_attacking:
        h.player_basic_index = 0
        h.player_basic_index_flipped = 0

    h.attacking1      = a1
    h.attacking2      = a2
    h.attacking3      = a3
    h.sp_attacking    = a4
    h.basic_attacking = ab
    h.special_active  = bool(s.get('special_active', h.special_active))

    if 'basic_cd_remaining_ms' in s and hasattr(h, 'calculate_basic_attack_interval'):
        b_interval = h.calculate_basic_attack_interval()
        h.last_basic_attack_time = now_ticks - max(0, int(b_interval - int(s['basic_cd_remaining_ms'])))

    if hasattr(h, 'jump_attack_pending') and 'jump_attack_pending' in s:
        h.jump_attack_pending = bool(s['jump_attack_pending'])
    if hasattr(h, 'jump_done') and 'jump_done' in s:
        h.jump_done = bool(s['jump_done'])

    # ── Cooldowns ──
    for i, cd in enumerate(s.get('skills_cd', [])):
        if i < len(h.attacks):
            skill = h.attacks[i]
            elapsed = max(0, skill.cooldown - int(cd))
            skill.last_used_time = now_ticks - elapsed
            skill.remaining_ms = cd

    for i, cd in enumerate(s.get('special_skills_cd', [])):
        if i < len(h.attacks_special):
            skill = h.attacks_special[i]
            elapsed = max(0, skill.cooldown - int(cd))
            skill.last_used_time = now_ticks - elapsed
            skill.remaining_ms = cd

    if hasattr(h, '_sync_rect_to_pos'):
        h._sync_rect_to_pos()


def apply_hero_game_state(h, s):
    """Apply ONLY authoritative game-state fields (HP/mana/special/status/CDs)
    to P2's own hero, letting P2 control movement & attacks locally with RTT-aware protection windows."""
    if h is None or s is None:
        return

    now_ticks = pygame.time.get_ticks()
    now_sec = (now_ticks - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)) / 1000.0
    nc = global_vars.active_net_client
    protect_ms = nc.get_cd_protect_ms() if (nc is not None and hasattr(nc, 'get_cd_protect_ms')) else 350

    # ── Core resources (authoritative from host) ──
    h.health     = s.get('health', h.health)
    h.mana       = s.get('mana', h.mana)
    h.special    = s.get('special', h.special)
    h.temp_hp    = s.get('temp_hp', h.temp_hp)
    h.max_health = s.get('max_health', h.max_health)
    h.max_mana   = s.get('max_mana', h.max_mana)
    if hasattr(h, 'max_temp_hp'):
        h.max_temp_hp = s.get('max_temp_hp', h.max_temp_hp)
    if s.get('dead', False) and h.health > 0:
        h.health = 0

    # Sync special_active with RTT-aware local activation protection so rapid toggle doesn't fight in-flight input
    if 'special_active' in s:
        local_sp_t = getattr(h, '_local_special_activate_time', -10000)
        if not (not s['special_active'] and h.special_active and (now_ticks - local_sp_t) < protect_ms):
            h.special_active = bool(s['special_active'])

    # ── Status effects ──
    h.frozen     = s.get('frozen', h.frozen)
    h.rooted     = s.get('rooted', h.rooted)
    h.slowed     = s.get('slowed', h.slowed)
    h.slow_speed = s.get('slow_speed', h.slow_speed)
    h.silenced   = s.get('silenced', h.silenced)
    if 'speed_multiplier' in s and hasattr(h, 'speed_multiplier'):
        h.speed_multiplier = s.get('speed_multiplier', h.speed_multiplier)

    # ── Host-authoritative position reconciliation during hard CC, revive, or ult rush ──
    is_stun = bool(s.get('stunned', False))
    h.stunned = is_stun
    if is_stun:
        h.jumping = True

    host_pos_lock = (
        is_stun
        or bool(h.frozen)
        or bool(h.rooted)
        or bool(s.get('reviving', False))
        or bool(s.get('ult_rushing', False))
    )
    if host_pos_lock and 'x' in s and 'y' in s:
        h.x_pos = s['x']
        h.y_pos = s['y']
        h.y_velocity = s.get('yv', 0)
        if hasattr(h, '_sync_rect_to_pos'):
            h._sync_rect_to_pos()
    elif s.get('dashing', False) and 'x' in s and abs(float(h.x_pos) - float(s['x'])) > 120.0:
        h.x_pos = s['x']
        h.y_pos = s.get('y', h.y_pos)
        if hasattr(h, '_sync_rect_to_pos'):
            h._sync_rect_to_pos()

    if hasattr(h, 'hasted'):
        h.hasted = bool(s.get('hasted', False))
    _reconstruct_relative_timers(h, s, now_ticks, now_sec)

    if 'basic_cd_remaining_ms' in s and hasattr(h, 'calculate_basic_attack_interval'):
        b_rem = int(s['basic_cd_remaining_ms'])
        if not (b_rem == 0 and (now_ticks - getattr(h, 'last_basic_attack_time', -999999)) < protect_ms):
            b_interval = h.calculate_basic_attack_interval()
            h.last_basic_attack_time = now_ticks - max(0, int(b_interval - b_rem))

    # ── Cooldowns (RTT-aware local-input protection window) ──
    for i, cd in enumerate(s.get('skills_cd', [])):
        if i < len(h.attacks):
            skill = h.attacks[i]
            if cd == 0 and skill.get_skill_cooldown() > 0 and skill.time_since_use() < protect_ms:
                continue
            elapsed = max(0, skill.cooldown - int(cd))
            skill.last_used_time = now_ticks - elapsed
            skill.remaining_ms   = cd
    for i, cd in enumerate(s.get('special_skills_cd', [])):
        if i < len(h.attacks_special):
            skill = h.attacks_special[i]
            if cd == 0 and skill.get_skill_cooldown() > 0 and skill.time_since_use() < protect_ms:
                continue
            elapsed = max(0, skill.cooldown - int(cd))
            skill.last_used_time = now_ticks - elapsed
            skill.remaining_ms   = cd


def emit_skill_events_for_host(net_client, hero1):
    """Host (P1) only: emit special activation edge event (skills 1-5 are emitted
    at cast time inside Player.reset_skill_cooldown)."""
    if net_client is None or hero1 is None:
        return
    prev_sp = getattr(hero1, '_host_prev_special_active', False)
    cur_sp = bool(getattr(hero1, 'special_active', False))
    if (not prev_sp) and cur_sp:
        net_client.send_skill_event(
            hero=1,
            skill=6,
            special_active=True,
            x=getattr(hero1, 'x_pos', None),
            y=getattr(hero1, 'y_pos', None),
            facing_right=getattr(hero1, 'facing_right', True),
            jumping=getattr(hero1, 'jumping', False),
            flying=getattr(hero1, 'flying', False),
            invisible=getattr(hero1, 'invisible', False),
        )
    hero1._host_prev_special_active = cur_sp


def consume_skill_events_for_p2(net_client, hero1, hero2):
    """P2 only: replay host skill_event packets losslessly so visuals/sounds fire
    regardless of snapshot timing or synced cooldowns (for hero1 always, and for
    hero2 whenever P2 missed firing a Host-confirmed skill locally)."""
    if net_client is None or hero1 is None:
        return
    events = net_client.pop_skill_events()
    if not events:
        return

    now_ticks = pygame.time.get_ticks()
    protect_ms = net_client.get_cd_protect_ms() if hasattr(net_client, 'get_cd_protect_ms') else 350

    for ev in events:
        ev_hero = ev.get('hero')
        skill = ev.get('skill')
        if skill not in (1, 2, 3, 4, 5, 6):
            continue

        if ev_hero == 1:
            target_h = hero1
        elif ev_hero == 2 and hero2 is not None and skill in (1, 2, 3, 4, 5):
            # Skip replay if P2 already fired this exact skill locally within protect_ms
            sp_flag = bool(ev.get('special_active', hero2.special_active))
            casts = getattr(hero2, '_p2_local_cast_ms', None) or {}
            last_local_t = casts.get((skill, sp_flag), -999999)
            if (now_ticks - last_local_t) < max(550, protect_ms + 180):
                continue
            target_h = hero2
        else:
            continue

        # Save state we temporarily relax to allow lossless replay
        saved_mana = target_h.mana
        saved_special = target_h.special
        saved_special_active = target_h.special_active
        saved_frozen = target_h.frozen
        saved_silenced = target_h.silenced
        saved_stunned = target_h.stunned
        saved_reviving = getattr(target_h, 'reviving', False)
        saved_basic_t = getattr(target_h, 'last_basic_attack_time', 0)

        try:
            target_h._replaying_skill_event = True
            if ev_hero == 1:
                if ev.get('x') is not None:
                    target_h.x_pos = ev['x']
                if ev.get('y') is not None:
                    target_h.y_pos = ev['y']
                if ev.get('facing_right') is not None:
                    target_h.facing_right = bool(ev['facing_right'])
                if ev.get('jumping') is not None:
                    target_h.jumping = bool(ev['jumping'])
                if hasattr(target_h, 'flying') and ev.get('flying') is not None:
                    target_h.flying = bool(ev['flying'])
                if hasattr(target_h, 'invisible') and ev.get('invisible') is not None:
                    target_h.invisible = bool(ev['invisible'])
                if hasattr(target_h, '_sync_rect_to_pos'):
                    target_h._sync_rect_to_pos()

            target_h.frozen = False
            target_h.silenced = False
            target_h.stunned = False
            target_h.reviving = False
            target_h.attacking1 = target_h.attacking2 = target_h.attacking3 = False
            target_h.sp_attacking = False
            target_h.basic_attacking = False
            if hasattr(target_h, '_ult_rushing'):
                target_h._ult_rushing = False
            target_h.mana = max(target_h.max_mana, 9999)

            if skill == 6:
                target_h.special_active = False
                target_h.special = max(getattr(target_h, 'max_special', 100), 9999)
                target_h.input(False, False, False, False, False, False, False, False, True)
            else:
                sp_active = bool(ev.get('special_active', target_h.special_active))
                target_h.special_active = sp_active
                # Forest Ranger Arrow Volley launches 400ms after jump press; trigger volley immediately on replay
                if skill == 3 and not sp_active and hasattr(target_h, 'arrow_volley_offset'):
                    target_h.jump_attack_pending = True
                    target_h.jump_attack_time = 0
                    target_h.jump_done = False
                    target_h.jump_time = now_ticks + 1300
                    target_h.get_jump_pos = target_h.y_pos
                else:
                    atk_list = target_h.attacks_special if sp_active else target_h.attacks
                    idx = skill - 1
                    saved_cd = None
                    if 0 <= idx < len(atk_list):
                        saved_cd = atk_list[idx].last_used_time
                        atk_list[idx].last_used_time = -999999
                    target_h.last_basic_attack_time = -999999
                    if getattr(target_h, 'target', None) is None and hasattr(target_h, 'single_target'):
                        target_h.single_target()

                    args = [False] * 9
                    if 1 <= skill <= 4:
                        args[skill - 1] = True
                    elif skill == 5:
                        args[7] = True
                    target_h.input(*args)

                    # Restore slot cooldown if input() did not reset it
                    if saved_cd is not None and atk_list[idx].last_used_time == -999999:
                        atk_list[idx].last_used_time = saved_cd
            if ev_hero == 1:
                target_h._p2_event_anim_until = now_ticks + 220
        finally:
            target_h._replaying_skill_event = False
            target_h.mana = saved_mana
            if skill != 6:
                target_h.special = saved_special
                target_h.special_active = saved_special_active
            target_h.frozen = saved_frozen
            target_h.silenced = saved_silenced
            target_h.stunned = saved_stunned
            target_h.reviving = saved_reviving
            if skill != 5:
                target_h.last_basic_attack_time = saved_basic_t


def _find_vfx_item(owner, bonus_keys):
    """Find an equipped or catalog item matching any key in `bonus_keys` that carries attack_frames."""
    for src_list in (getattr(owner, 'items', None) or (), getattr(main, 'items', None) or ()):
        for it in src_list:
            btypes = getattr(it, 'bonus_type', ()) or ()
            if any(k in btypes for k in bonus_keys) and getattr(it, 'attack_frames', None):
                return it
    return None


def consume_vfx_events_for_p2(net_client, hero1, hero2):
    """P2 only: spawn host-authoritative item/trait VFX events so on-hit & passive item visuals always render."""
    if net_client is None or not hasattr(net_client, 'pop_vfx_events'):
        return
    events = net_client.pop_vfx_events()
    if not events:
        return

    _ITEM_KIND_MAP = {
        'siegebreaker':    (('shatter_cleaver',), False, 28),
        'mercy_flintlock': (('execute_basic_atk',), False, 28),
        'titans_fang':     (('max_hp_on_hit',), False, 30),
        'mana_leech':      (('mana_burn_flat', 'mana_burn_per'), False, 28),
        'last_breath':     (('heal_when_low',), True, 125),
        'ancient_elixir':  (('immortality',), True, 100),
        'unbound_shackle': (('unbound_shackle',), True, 66.67),
        'wrench':          (('temp_hp_increase',), True, 66.66),
        'crimson_orb':     (('physical_barrier_increase',), True, 32),
        'arcane_orb':      (('spell_barrier_increase',), True, 32),
        'elixir':          (('elixir_restore_hp', 'elixir_restore_mana'), True, 38),
        'iron_bulwark':    (('disable_guard',), True, 24),
    }

    for ev in events:
        kind = ev.get('kind')
        t_hero = hero1 if ev.get('target_hero') == 1 else hero2
        s_hero = hero1 if ev.get('source_hero') == 1 else hero2
        extra = ev.get('extra') or {}
        if t_hero is None:
            continue

        if kind == 'crit_popup':
            t_hero._hp_crit_popup = True
            continue

        if kind == 'burning_fury':
            bf_item = _find_vfx_item(s_hero or t_hero, ('spawn_flame',))
            if bf_item is None:
                continue
            positions = extra.get('positions') or []
            if not positions:
                cx = t_hero.rect.centerx
                positions = [[cx + dx, main.DEFAULT_Y_POS - 28] for dx in (-150, -50, 50, 150)]
            bf_icon = getattr(bf_item, 'image', None)
            opp_list = [hero2] if (s_hero is hero1 and hero2 is not None) else ([hero1] if hero1 is not None else [])
            for fx, fy in positions:
                bf_atk = main.Attack_Display(
                    x=fx, y=fy,
                    frames=bf_item.attack_frames,
                    frame_duration=getattr(bf_item, 'attack_frame_duration', 93.75),
                    repeat_animation=getattr(bf_item, 'attack_repeat', 1),
                    dmg=0, final_dmg=0,
                    who_attacks=s_hero or t_hero, who_attacked=opp_list,
                    speed=0, moving=False, heal=False,
                    continuous_dmg=False, per_end_dmg=(False, False),
                    disable_collide=True, stun=(False, 0),
                    sound=(False, None, None, None), kill_collide=False,
                    follow=(False, False), follow_self=False, follow_offset=(0, 0),
                    hitbox_scale_x=0.3, hitbox_scale_y=0.6,
                    status_effect='item_enemy_zone',
                )
                bf_atk._source_item_key = 'burning_fury'
                bf_atk._source_skill_icon = bf_icon
                attack_display.add(bf_atk)
            continue

        spec = _ITEM_KIND_MAP.get(kind)
        if spec is None:
            continue
        bonus_keys, follow_self_flag, default_fd = spec
        item_owner = t_hero if follow_self_flag else (s_hero or t_hero)
        it = _find_vfx_item(item_owner, bonus_keys)
        if it is None:
            continue

        frames = it.attack_frames
        if kind == 'mercy_flintlock' and extra.get('negative', False):
            frames = getattr(it, 'attack_frames_negative', None) or frames
        fd = getattr(it, 'attack_frame_duration', default_fd)
        rep = getattr(it, 'attack_repeat', 1)

        if kind == 'unbound_shackle':
            dur_ms = int(extra.get('dur_ms', 2000) or 2000)
            n_frames = max(1, len(frames))
            rep = max(1, int(rep))
            fd = max(16.0, dur_ms / float(n_frames * rep))
            while fd > 100.0:
                rep += 1
                fd = max(16.0, dur_ms / float(n_frames * rep))

        bx, by = t_hero.get_body_center() if hasattr(t_hero, 'get_body_center') else t_hero.hitbox_rect.center
        attack_display.add(main.Attack_Display(
            x=bx, y=by,
            frames=frames,
            frame_duration=fd,
            repeat_animation=rep,
            dmg=0, final_dmg=0,
            who_attacks=t_hero if follow_self_flag else (s_hero or t_hero),
            who_attacked=[] if follow_self_flag else t_hero,
            speed=0, moving=False, heal=False,
            continuous_dmg=False, per_end_dmg=(False, False),
            disable_collide=True, stun=(False, 0),
            sound=(False, None, None, None), kill_collide=False,
            follow=(False, True), follow_self=follow_self_flag, follow_offset=(0, 0),
        ))


def interp_xy(history_or_prev, latest, t0_or_key, t1_or_render=None, hero_key=None, render_time=None):
    """Lerp a hero's (x, y) cleanly across snapshot history or a (prev, latest) pair.

    Supports both:
    - interp_xy(history_list, latest, hero_key, render_time)
    - interp_xy(prev, latest, t0, t1, hero_key, render_time)
    """
    if latest is None:
        return None, None

    # Detect 4-arg history call: (history_list, latest, hero_key_str, render_time_float)
    if isinstance(t0_or_key, str):
        history = history_or_prev or []
        h_key = t0_or_key
        r_time = t1_or_render if t1_or_render is not None else time.monotonic()

        valid = [
            (ts, st[h_key])
            for ts, st in history
            if isinstance(st, dict) and st.get(h_key) is not None
        ]
        if len(valid) >= 2:
            # Find bracketing pair (t0 <= r_time <= t1) or fall back to newest pair
            for i in range(len(valid) - 1):
                ts0, s0 = valid[i]
                ts1, s1 = valid[i + 1]
                if ts0 <= r_time <= ts1 and ts1 > ts0:
                    a = (r_time - ts0) / (ts1 - ts0)
                    return s0['x'] + (s1['x'] - s0['x']) * a, s0['y'] + (s1['y'] - s0['y']) * a
            ts0, s0 = valid[-2]
            ts1, s1 = valid[-1]
            if ts1 > ts0:
                a = max(0.0, min(1.0, (r_time - ts0) / (ts1 - ts0)))
                return s0['x'] + (s1['x'] - s0['x']) * a, s0['y'] + (s1['y'] - s0['y']) * a

        ls = latest.get(h_key)
        return (ls['x'], ls['y']) if ls is not None else (None, None)

    # 6-arg backward-compatible fallback: (prev, latest, t0, t1, hero_key, render_time)
    ls = latest.get(hero_key)
    if ls is None:
        return None, None
    ps = history_or_prev.get(hero_key) if history_or_prev else None
    t0 = t0_or_key
    t1 = t1_or_render
    if ps is not None and t1 > t0:
        a = (render_time - t0) / (t1 - t0)
        a = 0.0 if a < 0 else 1.0 if a > 1 else a
        return ps['x'] + (ls['x'] - ps['x']) * a, ps['y'] + (ls['y'] - ps['y']) * a
    return ls['x'], ls['y']

def game(bg=None, net_client=None):
    global winner, paused, battle_result_recorded
    paused = False
    global_vars.LAN_PAUSE_OPEN = False
    if global_vars.active_net_client is not None:
        global_vars.active_net_client.phase = 'playing'
        global_vars.active_net_client.reset_match_state()  # clears stale snapshots/rematch/winner flags; keeps cube_seed

    _last_state_send_1 = 0   # Phase D: throttle host -> client state snapshots (30Hz)
    _last_state_send_2 = 0
    _last_sent_keys = None
    _last_input_send_ms = 0
    _last_hp_reported = None
    _last_ping_ms = 0
    _ping_font = global_vars.get_font(22)

    
    start_battle_music()
    battle_result_recorded = False  # Reset for new game
    # bg_list = [
    #     r'assets\backgrounds\1.png',
    #     r'assets\backgrounds\2.png',
    #     r'assets\backgrounds\3.png',
    #     r'assets\backgrounds\4.jpg',
    #     r'assets\backgrounds\13.jpg',
    #     r'assets\backgrounds\14.png',
    #     r'assets\backgrounds\15.png',
    #     r'assets\backgrounds\16.png',
    #     r'assets\backgrounds\17.png'
    # ]
    # print(f'hahahahaa [{random.randint(0, len(bg_list)-1)}')
    # background = main.pygame.transform.scale(
    #     pygame.image.load(bg_list[random.randint(0, len(bg_list)-1)]).convert(), (main.width, main.DEFAULT_Y_POS + (720*1.1 - 720)))
    # ground = main.pygame.transform.scale(
    #     main.pygame.image.load(r'assets\backgrounds\10.jpg').convert(), (main.width, main.height))
    ground = pygame.Rect(0, main.DEFAULT_Y_POS, 2121, 1111)
    
    start_time = pygame.time.get_ticks()
    timer_font = global_vars.get_font(50)  # Timer font

    cube_sound = _DynamicVolumeSound(
        pygame.mixer.Sound(resource_path('assets/sound effects/wanderer_magician/shine-8-268901 1.mp3')),
        scale=0.8
    )

    cubes = [
        {'fall': -500, 'x': random.randint(20, int(main.width - 20)), 'color': 'Green', 'image': pygame.image.load(resource_path('assets/icons/hp bonus.png')).convert_alpha(), 'bonus_type': 'health', 'bonus_amount': 10, 'sound': cube_sound},
        {'fall': -300, 'x': random.randint(20, int(main.width - 20)), 'color': 'Blue', 'image': pygame.image.load(resource_path('assets/icons/mana bonus.png')).convert_alpha(), 'bonus_type': 'mana', 'bonus_amount': 30, 'sound': cube_sound},
        {'fall': -700, 'x': random.randint(20, int(main.width - 20)), 'color': 'Yellow', 'image': pygame.image.load(resource_path('assets/icons/special bonus.png')).convert_alpha(), 'bonus_type': 'special', 'bonus_amount': 15, 'sound': cube_sound},
    ]
    global_vars.ACTIVE_CUBES = cubes
    
    # In LAN mode, use the shared seed from the server so both clients generate
    # identical initial cube X positions — no broadcast needed, no race condition.
    if global_vars.active_net_client is not None and global_vars.active_net_client.cube_seed is not None:
        _cube_rng = random.Random(global_vars.active_net_client.cube_seed)
        _cube_x = [_cube_rng.randint(20, int(main.width - 20)) for _ in cubes]
        print(f"[CUBE SYNC] Using shared seed {global_vars.active_net_client.cube_seed}, X positions: {_cube_x}")
        for i, cube in enumerate(cubes):
            cube['x'] = _cube_x[i]
    else:
        print("[CUBE SYNC] No shared seed — using local random (local/offline mode)")
    
    FREEZE_SPECIAL = False
    freeze_toggled = True

    final_elapsed_time = None
    paused_start_time = None
    total_paused_duration = 0
    global_vars.PAUSED = False
    global_vars.PAUSED_TOTAL_DURATION = 0
    global_vars.PAUSED_START = None

    #testing purposes
    #testing
    # main.hero1.x_pos += 250
    # main.hero2.x_pos -= 150

    

    # Import keybinds as data from json
    
    bot_pos = 200

    for p1 in main.hero1_group:
        # p1.x_pos = random.randint(50, 100)
        p1.x_pos = 300
    for p2 in main.hero2_group:
        # p2.x_pos = random.randint(width-100, width-50)
        p2.x_pos = width-300


    while True:
        global_vars.FRAME_COUNTER += 1
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        key_press = pygame.key.get_pressed()
        _dev_heroes = [h for h in (main.hero1, main.hero2, getattr(main, 'hero3', None)) if h is not None]

        current_time = pygame.time.get_ticks()

        # Handle pause timing correctly by accumulating paused durations.
        if not paused or global_vars.active_net_client is not None:
            # If we have a paused_start_time it means we just resumed; accumulate the paused duration (local only)
            if not global_vars.active_net_client and paused_start_time is not None :
                total_paused_duration += (current_time - paused_start_time)
                paused_start_time = None

            # Update global_vars so other modules (like heroes) can read paused totals
            global_vars.PAUSED = False
            global_vars.PAUSED_TOTAL_DURATION = total_paused_duration
            global_vars.PAUSED_START = None

            if winner is None:
                # Elapsed time excludes total paused duration
                elapsed_time = (current_time - start_time - total_paused_duration) // 1000
            else:
                # Freeze final elapsed time when a winner is determined
                if final_elapsed_time is None:
                    final_elapsed_time = (current_time - start_time - total_paused_duration) // 1000
                elapsed_time = final_elapsed_time
        else:
            # When entering paused state, record when pause started (local mode only))
            if paused_start_time is None:
                paused_start_time = current_time
                global_vars.PAUSED = True
                global_vars.PAUSED_START = paused_start_time

        global_vars.LAN_PAUSE_OPEN = bool(paused and global_vars.active_net_client is not None)
        battle_end_result = None
        
        if global_vars.active_net_client is not None:
            if global_vars.active_net_client.opponent_left:
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                stop_ingame_audio(restore_menu_music=True)
                return 'opponent_left'
                
            if global_vars.active_net_client.rematch_confirmed:
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                global_vars.active_net_client.reset_match_state()
                pygame.mixer.stop()
                reset_all()
                return 'rematch'

        for event in main.pygame.event.get():
            if event.type == main.pygame.QUIT:
                stop_ingame_audio(restore_menu_music=False)
                if global_vars.active_net_client is not None:
                    global_vars.active_net_client.disconnect()
                main.pygame.quit()
                exit()

            if event.type == pygame.USEREVENT:
                advance_battle_music_if_needed()

            # if keys[pygame.K_ESCAPE]:
            #     return

            if keys[pygame.K_ESCAPE]:
                paused = True
            # if event.type == pygame.MOUSEBUTTONDOWN:
            #     if menu_button.is_clicked(event.pos):
            #         return    
            if event.type == pygame.MOUSEBUTTONDOWN:
                if ingame_menu_button.is_clicked(event.pos):
                    paused = True
                elif not paused and winner is None and event.button == 1:
                    dev_mode.handle_dev_click(event.pos)

            if event.type == pygame.KEYDOWN and not paused and winner is None:
                dev_mode.handle_dev_keydown(event, _dev_heroes, reset_callback=reset_all)

            # if FREEZE_SPECIAL: 
            #     main.hero1.special_active = True
            #     main.hero2.special_active = True
            #     main.hero1.special += 0.001
            #     main.hero2.special += 0.001
            # elsed:
            #     pass

        # print(FREEZE_SPECIAL)
                
# -------------------------------------------------------------------------------------
        
        
        if not paused or global_vars.active_net_client is not None:
            # Background
            # Animate_BG.waterfall_bg.display(screen)
            # Animate_BG.lava_bg.display(screen)
            # Animate_BG.dark_forest_bg.display(screen)
            
            run_background(main.map_selected)
            draw_black_screen(0.4,size=(0, 0, width, height*0.165))
            # main.screen.blit(background, (0, -(720*1.05 - 720)))

            draw_grid(screen) if global_vars.SHOW_GRID else None

            # print(main.hero1.health, main.hero1.max_health)
            # draws animated cloud background (lag)
            # animated_bg.update()
            # animated_bg.draw(screen)
            
            # main.screen.blit(ground, (0,main.DEFAULT_Y_POS))

            # Ground
            pygame.draw.rect(main.screen, main.black, ground)


            # Draw selected hero icons in-game (top corners)
            for selector in main.p1_select:
                if selector.is_selected():
                    selector.draw_icon(center_pos=(75, 75), hero_sp=main.hero1.is_special_active())  # Top-left
                    # main.hero1.draw_profile(center_pos=(75, 75), hero_sp=main.hero1.is_special_active())

            for selector in main.p2_select:
                if selector.is_selected():
                    selector.draw_icon(center_pos=(width - 75, 75), hero_sp=main.hero2.is_special_active())  # Top-right
                    # main.hero2.draw_profile(center_pos=(width - 75, 75), hero_sp=main.hero2.is_special_active())

            for i, item in enumerate(main.hero1.items):
                item.draw_icon((150+(50*i), 100), small='smallest')
            for i, item in enumerate(main.hero2.items):
                item.draw_icon((main.width-(150+(50*i)), 100), small='smallest')
        
            # ── Phase 2: apply pending cube updates from server ──
            if global_vars.active_net_client is not None:
                for update in global_vars.active_net_client.pop_cube_updates():
                    ci = update['index']
                    cubes[ci]['fall'] = update['fall']
                    cubes[ci]['x'] = update['x']
                    
                    if global_vars.active_net_client.my_player_type == 2 and update.get('hero_hit') is not None:
                        target = main.hero1 if update['hero_hit'] == 1 else main.hero2
                        btype = update.get('bonus_type')
                        bamount = update.get('bonus_amount')
                        if 0 <= ci < len(cubes) and cubes[ci].get('sound'):
                            cubes[ci]['sound'].play()
                        if btype == 'health':
                            target.health = min(target.max_health, target.health + bamount)
                        elif btype == 'mana':
                            prev_m = target.mana
                            target.mana = min(target.max_mana, target.mana + bamount)
                            actual = target.mana - prev_m
                            if actual > 0:
                                target.display_damage(actual, interval=30, color=cyan2, size=50)
                        elif btype == 'special':
                            prev_sp = target.special
                            target.special = min(target.max_special, target.special + bamount)
                            actual = target.special - prev_sp
                            if actual > 0:
                                target.display_damage(actual, interval=30, color=gold, size=50)

            for i, cube in enumerate(cubes):
                cube['fall'], cube['x'] = handle_cube(
                    pygame.Rect(cube['x'], cube['fall'], 25, 25),
                    cube['fall'],
                    cube['x'],
                    cube['color'],
                    cube['image'],
                    main.hero1,
                    main.hero2,
                    cube['bonus_type'],
                    cube['bonus_amount'],
                    cube['sound'],
                    cube_index=i,
                    net_client=global_vars.active_net_client
                )




            minutes = elapsed_time // 60
            seconds = elapsed_time % 60
            timer_text = timer_font.render(f"[{minutes:02d}:{seconds:02d}]", global_vars.TEXT_ANTI_ALIASING, main.white)

            main.screen.blit(timer_text, (main.width / 2.3, 30))  # Display timer at the top-left corner

            if global_vars.active_net_client is not None and global_vars.active_net_client.phase == 'playing':
                _rtt = float(getattr(global_vars.active_net_client, 'rtt_ms', 0.0) or 0.0)
                if _rtt > 0.0:
                    _ping_label = f"PING: {int(round(_rtt))}ms"
                    _ping_color = (110, 235, 130) if _rtt < 50.0 else ((245, 215, 90) if _rtt <= 120.0 else (245, 95, 95))
                else:
                    _ping_label = "PING: --"
                    _ping_color = (190, 190, 190)
                _ping_surf = _ping_font.render(_ping_label, global_vars.TEXT_ANTI_ALIASING, _ping_color)
                main.screen.blit(_ping_surf, (main.width / 2 - _ping_surf.get_width() / 2, 78))
            
            ingame_menu_button.draw(main.screen, mouse_pos)
            
            #drawing the hp and mana icon
            main.draw_hp_mana_icons()

            #drawing the damage display
            x = 0

            
            

            
            # ── NETWORK INPUT INJECTION ──────────────────────────────
            if global_vars.active_net_client is not None and global_vars.active_net_client.phase == 'playing':
                p1_keys, p2_keys = global_vars.active_net_client.get_inputs()
                my_type = global_vars.active_net_client.my_player_type

                # Own hero reads local inputs directly; opponent uses latched get_opponent_keys().
                if my_type == 1:
                    main.hero1._net_keys = p1_keys
                    main.hero2._net_keys = global_vars.active_net_client.get_opponent_keys()
                else:
                    main.hero1._net_keys = global_vars.active_net_client.get_opponent_keys()
                    main.hero2._net_keys = p2_keys
                global_vars.active_net_client.consume_opponent_presses()

                # Send MY keys (all-False while LAN Pause overlay is open so keys/clicks don't leak)
                if getattr(global_vars, 'LAN_PAUSE_OPEN', False):
                    my_keys = {
                        'left': False, 'right': False, 'up': False,
                        'basic': False, 'skill1': False, 'skill2': False,
                        'skill3': False, 'skill4': False, 'special': False,
                        'dash': False, 'active1': False, 'active2': False,
                    }
                else:
                    keybinds = key.read_settings()
                    raw_keys = pygame.key.get_pressed()
                    local_hero = main.hero1 if my_type == 1 else main.hero2
                    m_keys = (
                        local_hero.get_mouse_skill_inputs(frame_id=global_vars.FRAME_COUNTER)
                        if local_hero is not None and hasattr(local_hero, 'get_mouse_skill_inputs')
                        else {}
                    )
                    dash_k = keybinds.get('dash_p1', (pygame.K_LSHIFT, 'LSHIFT'))[0]
                    a1_k = keybinds.get('active_item_1_p1', (pygame.K_1, '1'))[0]
                    a2_k = keybinds.get('active_item_2_p1', (pygame.K_2, '2'))[0]
                    my_keys = {
                        'left':    bool(raw_keys[keybinds['left_move_p1'][0]]),
                        'right':   bool(raw_keys[keybinds['right_move_p1'][0]]),
                        'up':      bool(raw_keys[keybinds['jump_p1'][0]]),
                        'basic':   bool(raw_keys[keybinds['basic_atk_p1'][0]]) or bool(m_keys.get('basic', False)),
                        'skill1':  bool(raw_keys[keybinds['skill_1_p1'][0]]) or bool(m_keys.get('skill1', False)),
                        'skill2':  bool(raw_keys[keybinds['skill_2_p1'][0]]) or bool(m_keys.get('skill2', False)),
                        'skill3':  bool(raw_keys[keybinds['skill_3_p1'][0]]) or bool(m_keys.get('skill3', False)),
                        'skill4':  bool(raw_keys[keybinds['skill_4_p1'][0]]) or bool(m_keys.get('skill4', False)),
                        'special': bool(raw_keys[keybinds['sp_skill_p1'][0]]) or bool(m_keys.get('special', False)),
                        'dash':    bool(getattr(global_vars, 'ENABLE_UNIVERSAL_DASH', False) and raw_keys[dash_k]),
                        'active1': bool(getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False) and raw_keys[a1_k]),
                        'active2': bool(getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False) and raw_keys[a2_k]),
                    }
                _now_ms_in = pygame.time.get_ticks()
                if my_type == 2 and main.hero2 is not None:
                    _cast_rising = any(
                        my_keys.get(k, False) and not (_last_sent_keys or {}).get(k, False)
                        for k in ('skill1', 'skill2', 'skill3', 'skill4', 'basic', 'special')
                    )
                    if _cast_rising:
                        global_vars.active_net_client.send_state({
                            'h2': serialize_hero_movement(main.hero2),
                        })
                        _last_state_send_2 = _now_ms_in

                if my_keys != _last_sent_keys or (_now_ms_in - _last_input_send_ms) >= 100:
                    global_vars.active_net_client.send_input(my_keys)
                    _last_sent_keys = dict(my_keys)
                    _last_input_send_ms = _now_ms_in

                # P1 is the HP authority — edge-send hero HPs only when changed or lethal
                if global_vars.active_net_client.my_player_type == 1 and winner is None:
                    _hp_pair = (round(main.hero1.health, 1), round(main.hero2.health, 1))
                    if _hp_pair != _last_hp_reported or main.hero1.health <= 0 or main.hero2.health <= 0:
                        global_vars.active_net_client.send_report_hp(main.hero1.health, main.hero2.health)
                        _last_hp_reported = _hp_pair

                if (_now_ms_in - _last_ping_ms) >= 1000:
                    global_vars.active_net_client.send_ping()
                    _last_ping_ms = _now_ms_in
                    
            else:
                # Normal local mode — clear net_keys so keyboard works
                if hasattr(main, 'hero1') and main.hero1 is not None: main.hero1._net_keys = None
                if hasattr(main, 'hero2') and main.hero2 is not None:
                    main.hero2._net_keys = None
                    main.hero2._host_use_p2_pos = False
                # for skill in enumerate(main.hero1.attacks):
                #     print(f'skill {skill[0]+1} [{round(skill[1].get_skill_cooldown(), 2)}]', end="")
                #     print()
                # if main.hero1.special_active:
                #     for skill in enumerate(main.hero1.attacks_special):
                #         print(f'special skill {skill[0]+1} [{round(skill[1].get_skill_cooldown(), 2)}]', end="")
                #         print()
                # print('-------')

                # skill 1 [0]
                # skill 2 [17048]
                # skill 3 [0]
                # skill 4 [0]
                # skill 5 [0]
                # skill 6 [0]
                # special skill 1 [6614]
                # special skill 2 [0]
                # special skill 3 [0]
                # special skill 4 [0]
                # special skill 5 [662.19]

                
            # ── END NETWORK INPUT INJECTION ──────────────────────────

            # detect if anyone left
            if global_vars.active_net_client is not None and global_vars.active_net_client.opponent_left:
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                global_vars.active_net_client.opponent_left = False
                global_vars.active_net_client.disconnect()
                global_vars.active_net_client = None
                return 'opponent_left'

            # Safety net: detect silent disconnection (connection dropped without
            # opponent_left message — e.g. host process killed, network failure)
            if global_vars.active_net_client is not None and global_vars.active_net_client.phase == 'disconnected':
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                global_vars.active_net_client.disconnect()
                global_vars.active_net_client = None
                return 'opponent_left'
            
            x1_sync, y1_sync = None, None
            if global_vars.active_net_client is not None and global_vars.active_net_client.phase == 'playing':
                state_hist, latest_st = global_vars.active_net_client.get_state_history()
                render_time = time.monotonic() - global_vars.active_net_client.get_interp_delay_s()

                if global_vars.active_net_client.my_player_type == 1 and main.hero2 is not None:
                    fresh_h2 = (time.monotonic() - getattr(global_vars.active_net_client, '_last_state_arrival', 0.0)) < 0.25
                    host_locked = bool(
                        main.hero2.stunned
                        or main.hero2.frozen
                        or main.hero2.rooted
                        or getattr(main.hero2, 'reviving', False)
                        or getattr(main.hero2, 'dashing', False)
                        or getattr(main.hero2, '_ult_rushing', False)
                        or getattr(main.hero2, 'sp_attacking', False)
                    )
                    h2_recv = latest_st.get('h2') if latest_st is not None else None
                    if h2_recv:
                        main.hero2._host_use_p2_pos = bool(fresh_h2 and not host_locked)
                        if not host_locked:
                            x2, y2 = interp_xy(state_hist, latest_st, 'h2', render_time)
                            if x2 is not None:
                                main.hero2.x_pos = x2
                            if y2 is not None:
                                main.hero2.y_pos = y2
                            main.hero2.y_velocity = h2_recv.get('yv', main.hero2.y_velocity)
                        main.hero2.jumping = h2_recv.get('jump', main.hero2.jumping)
                        main.hero2.facing_right = h2_recv.get('facing_right', main.hero2.facing_right)
                        main.hero2.running = h2_recv.get('running', main.hero2.running)
                        if hasattr(main.hero2, '_sync_rect_to_pos'):
                            main.hero2._sync_rect_to_pos()
                    else:
                        main.hero2._host_use_p2_pos = False

                if global_vars.active_net_client.my_player_type == 2:
                    if latest_st is not None:
                        x1_sync, y1_sync = interp_xy(state_hist, latest_st, 'h1', render_time)
                        apply_hero_state(main.hero1, latest_st.get('h1'), x1_sync, y1_sync)
                        apply_hero_game_state(main.hero2, latest_st.get('h2'))
                        if 'summons' in latest_st:
                            apply_summons_state(latest_st.get('summons', []), main.hero1, main.hero2)
                    # Replay discrete skill & item VFX events AFTER applying snapshot state
                    # so a slightly older 30Hz snapshot cannot cancel a fresh cast animation.
                    consume_skill_events_for_p2(global_vars.active_net_client, main.hero1, main.hero2)
                    consume_vfx_events_for_p2(global_vars.active_net_client, main.hero1, main.hero2)

                # ── Send own-hero state to server ─────────────────────────────────
                _now_ms = pygame.time.get_ticks()
                if global_vars.active_net_client.my_player_type == 1:
                    if _now_ms - _last_state_send_1 >= NET_STATE_TICK_MS:
                        global_vars.active_net_client.send_state({
                            'h1': serialize_hero(main.hero1),
                            'h2': serialize_hero(main.hero2),
                            'summons': [
                                serialize_summon(s)
                                for s in global_vars.summon_display
                                if not s.is_dead()
                            ],
                        })
                        _last_state_send_1 = _now_ms

                if global_vars.active_net_client.my_player_type == 2:
                    if _now_ms - _last_state_send_2 >= NET_STATE_TICK_MS:
                        global_vars.active_net_client.send_state({
                            'h2': serialize_hero_movement(main.hero2),
                        })
                        _last_state_send_2 = _now_ms


            # Developer Mode per-frame effects (e.g. No-Cooldown mode)
            dev_mode.apply_dev_frame_effects(_dev_heroes)

            # Update and draw heroes
            main.hero2_group.draw(main.screen)
            main.hero2_group.update()
            

            main.hero1_group.draw(main.screen)
            main.hero1_group.update()

            if global_vars.active_net_client is not None and global_vars.active_net_client.phase == 'playing':
                if global_vars.active_net_client.my_player_type == 1:
                    emit_skill_events_for_host(global_vars.active_net_client, main.hero1)
                elif x1_sync is not None and y1_sync is not None and main.hero1 is not None:
                    # Re-pin interpolated host position after P2 hero1.update() gravity tick
                    main.hero1.x_pos = x1_sync
                    main.hero1.y_pos = y1_sync
                    if hasattr(main.hero1, '_sync_rect_to_pos'):
                        main.hero1._sync_rect_to_pos()

            # Update & draw active summons (no-op when empty)
            if global_vars.summon_display:
                from summon import SummonManager
                SummonManager.sync_enemy_lists(
                    [h for h in (main.hero1, main.hero2, getattr(main, 'hero3', None)) if h is not None]
                )
                SummonManager.update(main.screen)
                SummonManager.draw(main.screen)

            for hero in main.hero1_group:
                hero.show_skill_info(main.screen, mouse_pos)
            for hero in main.hero2_group:
                hero.show_skill_info(main.screen, mouse_pos)

            # Update anddddddddddddd draw attacks
            attack_display.update()
            attack_display.draw(main.screen)

            # In-game equipped item hover tooltips (drawn on top of entities/attacks)
            for _hero_ref, _anchor in ((main.hero1, 'topleft'), (main.hero2, 'topright')):
                if _hero_ref is not None and getattr(_hero_ref, 'items', None):
                    for _it in _hero_ref.items:
                        if getattr(_it, 'ingame_rect', None) and _it.ingame_rect.collidepoint(mouse_pos):
                            _it.update(mouse_pos, anchor=_anchor, include_live_cd=True)

            # In-game hero portrait hover tooltips (live dynamic stats, Item Stats, Trait)
            for _sels, _hero_ref, _anchor in (
                (main.p1_select, main.hero1, 'topleft'),
                (main.p2_select, main.hero2, 'topright'),
            ):
                if _hero_ref is not None:
                    for _sel in _sels:
                        if _sel.is_selected() and getattr(_sel, 'ingame_rect', None) and _sel.ingame_rect.collidepoint(mouse_pos):
                            _hero_ref.show_ingame_hero_tooltip(main.screen, mouse_pos, anchor=_anchor, icon_surface=_sel.profile)
                            break

            # In-game active buff/debuff icons below mana bars (with draining square border + hover tooltip)
            if main.hero1 is not None:
                main.hero1.draw_status_effects(main.screen, mouse_pos)
            if main.hero2 is not None:
                main.hero2.draw_status_effects(main.screen, mouse_pos)

            # Developer Mode HUD badge, active toggle pills, action toast & hover guide
            dev_mode.draw_dev_hud(main.screen, mouse_pos, mode='pvp')

            
            

            # Update and draw Wanderer Magician
            # main.hero3_group.draw(main.screen)
            # main.hero3_group.update()
            # if hero2 is not None:
            #     if hero2.target is not None:
            #         print(hero2.target.name, hero2.target.player_type, 'hero2')
            # {("Burner"), ("damage") ("$damage", "red")}

            
            # Bot logic: only in single-player mode AND not in a LAN session.
            # The active_net_client guard prevents bot AI from overriding hero2
            # on the non-host client where hero2 is a real remote player.
            if (
                global_vars.SINGLE_MODE_ACTIVE
                and global_vars.active_net_client is None
                and not (dev_mode.is_dev_mode_active() and getattr(global_vars, 'DEV_FREEZE_ENEMIES', False))
            ):
                if global_vars.HERO1_BOT:
                    main.hero1.bot_logic()  # Add bot logic for hero1
                main.hero2.bot_logic()
                if hasattr(main, 'hero3') and main.hero3 is not None:
                    main.hero3.bot_logic()


            if winner is None:
                if global_vars.active_net_client is not None:
                    # LAN: server declares winner, not local logic
                    if global_vars.active_net_client.declared_winner is not None:
                        winner = global_vars.active_net_client.declared_winner
                else:
                    # Local mode: unchanged logic
                    if main.hero1.is_dead() and main.hero2.is_dead():
                        if global_vars.SINGLE_MODE_ACTIVE and hasattr(main, 'hero3') and main.hero3 is not None:
                            if main.hero3.is_dead():
                                winner = 'hero1'
                            else:
                                winner = None
                        else:
                            winner = 'hero1'
                    elif main.hero1.is_dead():
                        winner = 'hero2'
                    elif main.hero2.is_dead():
                        # In single player mode, check if all enemies are dead
                        if global_vars.SINGLE_MODE_ACTIVE and hasattr(main, 'hero3') and main.hero3 is not None:
                            if main.hero3.is_dead():
                                winner = 'hero1'
                            else:
                                winner = None
                        else:
                            winner = 'hero1'
                    elif global_vars.SINGLE_MODE_ACTIVE and hasattr(main, 'hero3') and main.hero3 is not None:
                        # In single player mode with 2 enemies, player wins only if both enemies are dead
                        if main.hero2.is_dead() and main.hero3.is_dead():
                            winner = 'hero1'
                        else:
                            winner = None
                    else:
                        winner = None
                

            # For displaying mana and special bonus (already on player class)
            # main.hero1.update_damage_numbers(main.screen)
            # main.hero2.update_damage_numbers(main.screen)
            # main.hero3.update_damage_numbers(main.screen)

            # main.hero2.health = 1 if not main.hero2.is_dead() else 0
            battle_end_result = battle_end(mouse_pos, mouse_press)
            pause_result = pause(mouse_pos, mouse_press)
            if pause_result == 'opponent_left' or battle_end_result == 'opponent_left':
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                stop_ingame_audio(restore_menu_music=True)
                return 'opponent_left'
            if pause_result == 'back_to_menu' or battle_end_result == 'back_to_menu':
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                stop_ingame_audio(restore_menu_music=True)
                return 'back_to_menu'
            if pause_result == 'restart':
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                pygame.mixer.stop()
                return 'restart'

        else: # completely pause if only offline
            pause_result = pause(mouse_pos, mouse_press)
            if pause_result == 'opponent_left' or battle_end_result == 'opponent_left':
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                stop_ingame_audio(restore_menu_music=True)
                return 'opponent_left'
            if pause_result == 'back_to_menu' or battle_end_result == 'back_to_menu':
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                stop_ingame_audio(restore_menu_music=True)
                return 'back_to_menu'
            if pause_result == 'restart':
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                pygame.mixer.stop()
                return 'restart'

        
        




        #draw distance
        # main.hero2.draw_distance(main.hero1_group)
        # hero1.draw_hitbox(screen)
        # Save.update_user_win(global_vars.user_id)
        main.pygame.display.update()
        main.clock.tick(main.FPS)
        # xaxa.tick(10000)



def leaderboard():

    leaderboard_ui = Leaderboard()
    load_sword_login_bg = False
    
    # leaderboard_ui.update()
    while True:
        events = pygame.event.get()

        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        key_press = pygame.key.get_pressed()

        current_time = pygame.time.get_ticks()
        for event in events:
            if event.type == main.pygame.QUIT:
                main.pygame.quit()
                exit()

            if keys[pygame.K_ESCAPE]:
                return
            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    return


        if not load_sword_login_bg:
            Animate_BG.sword_login.load_frames_type2()
            load_sword_login_bg = True
        Animate_BG.sword_login.display(screen, speed=10)


        leaderboard_ui.update(
            screen=main.screen,
            x=width // 2 + 100,
            y=75,
            # x=mouse_pos[0],
            # y=mouse_pos[1],
            mouse_pos=mouse_pos,
            mouse_press=mouse_press,
            events=events
        )




        main.pygame.display.update()
        main.clock.tick(main.FPS)

def handle_cube(cube, cube_fall, cube_x, cube_color, cube_image, hero1, hero2, bonus_type, bonus_amount, sound, cube_index=0, net_client=None):
    """
    Handles the logic for a single cube.

    Args:
        cube: The `pygame.Rect` object representing the cube.
        cube_fall: The current y-position of the cube.
        cube_x: The current x-position of the cube.
        cube_color: The color of the cube (for debugging purposes).
        cube_image: The image to render for the cube.
        hero1: The first hero object.
        hero2: The second hero object.
        bonus_type: The type of bonus ('health', 'mana', 'special').
        bonus_amount: The amount of the bonus to apply.

    Returns:
        Updated cube_fall and cube_x values.
    """
    if cube_fall < main.DEFAULT_Y_POS - 20:
        cube_fall += 1
        cube = pygame.Rect(cube_x, cube_fall, 25, 25)
        cube_hitbox = pygame.rect.Rect(cube.x, cube.y, cube.width * (cube.width * .07), cube.height * (cube.height * .07))

        scaled_image = pygame.transform.scale(cube_image, (cube.width * (cube.width * .07), cube.height * (cube.height * .07)))
        main.screen.blit(scaled_image, cube)
        if SHOW_HITBOX:
            pygame.draw.rect(main.screen, 'Red', cube_hitbox, 1)


        # Collision detection — only P1 (authority) or local games apply bonuses and reset
        if cube_hitbox.colliderect(hero1.hitbox_rect):
            if global_vars.active_net_client is None or global_vars.active_net_client.my_player_type == 1:
                sound.play()
                if bonus_type == 'health':
                    hero1.health = min(hero1.max_health, hero1.health + bonus_amount)
                elif bonus_type == 'mana':
                    prev = hero1.mana
                    hero1.mana = min(hero1.max_mana, hero1.mana + bonus_amount)
                    actual = hero1.mana - prev
                    if actual > 0:
                        hero1.display_damage(actual, interval=30, color=cyan2, size=50)
                elif bonus_type == 'special':
                    prev = hero1.special
                    hero1.special = min(hero1.max_special, hero1.special + bonus_amount)
                    actual = hero1.special - prev
                    if actual > 0:
                        hero1.display_damage(actual, interval=30, color=gold, size=50)

                cube_x = random.randint(20, int(main.width - 20))
                cube_fall = random.randint(-2000, -500)
                if global_vars.active_net_client is not None:
                    global_vars.active_net_client.send_cube_reset(cube_index, cube_fall, cube_x, hero_hit=1, bonus_type=bonus_type, bonus_amount=bonus_amount)

        elif cube_hitbox.colliderect(hero2.hitbox_rect):
            if global_vars.active_net_client is None or global_vars.active_net_client.my_player_type == 1:
                sound.play()
                if bonus_type == 'health':
                    hero2.health = min(hero2.max_health, hero2.health + bonus_amount)
                elif bonus_type == 'mana':
                    prev = hero2.mana
                    hero2.mana = min(hero2.max_mana, hero2.mana + bonus_amount)
                    actual = hero2.mana - prev
                    if actual > 0:
                        hero2.display_damage(actual, interval=30, color=cyan2, size=50)
                elif bonus_type == 'special':
                    prev = hero2.special
                    hero2.special = min(hero2.max_special, hero2.special + bonus_amount)
                    actual = hero2.special - prev
                    if actual > 0:
                        hero2.display_damage(actual, interval=30, color=gold, size=50)

                cube_x = random.randint(20, int(main.width - 20))
                cube_fall = random.randint(-2000, -500)
                if global_vars.active_net_client is not None:
                    global_vars.active_net_client.send_cube_reset(cube_index, cube_fall, cube_x, hero_hit=2, bonus_type=bonus_type, bonus_amount=bonus_amount)
    else:
        if global_vars.active_net_client is not None:
            if global_vars.active_net_client.my_player_type == 1:
                cube_x = random.randint(20, int(main.width - 20))
                cube_fall = -150
                global_vars.active_net_client.send_cube_reset(cube_index, cube_fall, cube_x, hero_hit=None, bonus_type=None, bonus_amount=None)
        else:
            cube_x = random.randint(20, int(main.width - 20))
            cube_fall = -150

    return cube_fall, cube_x

menu_game = ImageButton(
    image_path=text_box_img,
    pos=(width/2-(width*0.075), height*0.475),
    scale=0.8,
    text='menu',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)
rematch_game = ImageButton(
    image_path=text_box_img,
    pos=(width/2+(width*0.075), height*0.475),
    scale=0.8,
    text='rematch',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

resume_game = ImageButton(
    image_path=text_box_img,
    pos=(width/2+(width*0.075), height*0.475),
    scale=0.8,
    text='resume',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

restart_game = ImageButton(
    image_path=text_box_img,
    pos=(width/2+(width*0.075), height*0.575),
    scale=0.8,
    text='restart',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

in_game_settings_button = ImageButton(
    image_path=text_box_img,
    pos=(width/2-(width*0.075), height*0.575),
    scale=0.8,
    text='Settings',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size*0.8,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)
def battle_end(mouse_pos, mouse_press, font=None, default_size = ((width * DEFAULT_HEIGHT) / (height * DEFAULT_WIDTH)),):
    global paused, battle_result_recorded
    if font is None:
        font = global_vars.get_font(100)
    if winner is not None:
        if winner == 'hero1':
            create_title('PLAYER 1 WINS!!!', font, default_size - 0.55, height * 0.40)
        elif winner == 'hero2':
            create_title('PLAYER 2 WINS!!!', font, default_size - 0.55, height * 0.40)

        # Single Player ML Bot continual online learning (runs strictly once per match)
        if global_vars.SINGLE_MODE_ACTIVE and global_vars.active_net_client is None and not battle_result_recorded:
            try:
                from bot_ml.controller import notify_single_player_match_end
                notify_single_player_match_end(winner, main.hero1, main.hero2, getattr(main, 'hero3', None))
            except Exception as exc:
                print(f"[MLBot] Online learning hook skipped ({exc})")
            battle_result_recorded = True

        # Record win/loss once per match (attribute accurately to local account in LAN)
        if not global_vars.SINGLE_MODE_ACTIVE and global_vars.logged_in and global_vars.user_id is not None and not battle_result_recorded:
            if global_vars.active_net_client is not None:
                my_pt = global_vars.active_net_client.my_player_type
                i_won = (winner == 'hero1' and my_pt == 1) or (winner == 'hero2' and my_pt == 2)
                if i_won:
                    Save.update_user_win(global_vars.user_id)
                else:
                    Save.update_user_loss(global_vars.user_id)
            else:
                if winner == 'hero1':
                    Save.update_user_win(global_vars.user_id)
                    if global_vars.logged_in2 and global_vars.user_id2 is not None:
                        Save.update_user_loss(global_vars.user_id2)
                elif winner == 'hero2':
                    Save.update_user_loss(global_vars.user_id)
                    if global_vars.logged_in2 and global_vars.user_id2 is not None:
                        Save.update_user_win(global_vars.user_id2)
            battle_result_recorded = True

        menu_game.draw(screen, mouse_pos)
        rematch_game.draw(screen, mouse_pos)
        if mouse_press[0] and menu_game.is_clicked(mouse_pos):
            paused = False
            global_vars.LAN_PAUSE_OPEN = False
            if global_vars.active_net_client is not None:
                was_opp_left = global_vars.active_net_client.opponent_left
                global_vars.active_net_client.disconnect()
                global_vars.active_net_client = None
                return 'opponent_left' if was_opp_left else 'back_to_menu'
            return 'back_to_menu'

        if mouse_press[0] and rematch_game.is_clicked(mouse_pos):
            paused = False
            global_vars.LAN_PAUSE_OPEN = False
            if global_vars.active_net_client is not None:
                if not global_vars.active_net_client.my_rematch_sent:
                    global_vars.active_net_client.send_rematch_request()
            else:
                reset_all()
                return "rematch"
            
        if global_vars.active_net_client is not None:
            status_font = global_vars.get_font(30)
            if global_vars.active_net_client.my_rematch_sent:
                t = status_font.render("Rematch request sent!", True, (100, 255, 100))
                screen.blit(t, (width // 2 - t.get_width() // 2, int(height * 0.55)))
            if global_vars.active_net_client.opponent_rematch_sent:
                t = status_font.render("Opponent requested a rematch!", True, (255, 200, 100))
                screen.blit(t, (width // 2 - t.get_width() // 2, int(height * 0.60)))

def pause(mouse_pos, mouse_press, font=None, default_size = ((width * DEFAULT_HEIGHT) / (height * DEFAULT_WIDTH)),):
    global paused
    if font is None:
        font = global_vars.get_font(100)
    if paused:
        create_title('PAUSED', font, default_size - 0.55, height * 0.40)

        menu_game.draw(screen, mouse_pos)
        resume_game.draw(screen, mouse_pos)
        if global_vars.active_net_client is None:
            restart_game.draw(screen, mouse_pos)
            in_game_settings_button.draw(screen, mouse_pos)
        if mouse_press[0] and menu_game.is_clicked(mouse_pos):
            paused = False
            global_vars.LAN_PAUSE_OPEN = False
            if global_vars.active_net_client is not None:
                global_vars.active_net_client.disconnect()
                global_vars.active_net_client = None
                return 'back_to_menu'
            return 'back_to_menu'

        if mouse_press[0] and resume_game.is_clicked(mouse_pos):
            paused = False
            global_vars.LAN_PAUSE_OPEN = False

        if global_vars.active_net_client is None:
            if mouse_press[0] and restart_game.is_clicked(mouse_pos):
                paused = False
                global_vars.LAN_PAUSE_OPEN = False
                reset_all()
                return 'restart'

            if mouse_press[0] and in_game_settings_button.is_clicked(mouse_pos):
                settings(in_game=True)


            

sync_music_volume()



def menu():
    """Main Hub menu (Campaign, Single Player, Multiplayer, Settings, Controls, Login, Leaderboard)."""
    ensure_menu_music(fade_ms=1200)

    # background = main.pygame.transform.scale(
    #     pygame.image.load(r'assets\backgrounds\9.png').convert(), (main.width, main.height))

    font = global_vars.get_font(100)
    default_size = ((main.width * main.DEFAULT_HEIGHT) / (main.height * main.DEFAULT_WIDTH))

    _lan_connecting = False

    while True:
        events = pygame.event.get()
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        key_press = pygame.key.get_pressed()

        main.screen.fill((0, 0, 0))
        for event in events:
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()   
                pass

            if event.type == pygame.KEYDOWN and event.key == pygame.K_F1:
                if not _lan_connecting and global_vars.active_net_client is None:
                    _lan_connecting = True
                    # multiplayer_menu keeps the survivor in the lobby and shows
                    # its own 'Opponent Left' banner; it only returns when the
                    # player chooses to leave the lobby.
                    main.multiplayer_menu()   # Minecraft-style Host / Join
                    _lan_connecting = False
                    ensure_menu_music(fade_ms=1000)

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    main_menu()
                
            if event.type == pygame.MOUSEBUTTONDOWN:
                if single_button.is_clicked(event.pos):
                    global_vars.SINGLE_MODE_ACTIVE = True
                    main.player_selection()
                    ensure_menu_music(fade_ms=1000)
            
            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    main_menu()
                
            if event.type == pygame.MOUSEBUTTONDOWN:
                if multiplayer_button.is_clicked(event.pos):
                    _lan_connecting = True
                    main.multiplayer_menu()
                    _lan_connecting = False
                    ensure_menu_music(fade_ms=1000)
                                 
            if event.type == pygame.MOUSEBUTTONDOWN:
                pass

            if event.type == pygame.MOUSEBUTTONDOWN:
                if control_button.is_clicked(event.pos):
                    fade(Animate_BG.waterfall_day_bg.frames[0], controls, 300, True)
                
            if event.type == pygame.MOUSEBUTTONDOWN:
                if settings_button.is_clicked(event.pos):
                    settings()
                
            if event.type == pygame.MOUSEBUTTONDOWN:
                if campaign_button.is_clicked(event.pos):
                    fade(Animate_BG.waterfall_day_bg.frames[0], campaign, 300, True)
                    ensure_menu_music(fade_ms=1000)

            if event.type == pygame.MOUSEBUTTONDOWN:
                if login_button.is_clicked(event.pos):
                    fade(Animate_BG.waterfall_day_bg.frames[0], login, 300, True)
            
            if event.type == pygame.MOUSEBUTTONDOWN:
                # pass
                if leaderboard_button.is_clicked(event.pos):
                    fade(Animate_BG.waterfall_day_bg.frames[0], leaderboard, 300, True)      

            if keys[pygame.K_SPACE]:
                main.player_selection()

            if keys[pygame.K_KP_ENTER]:
                main.multiplayer_menu()
                
            if keys[pygame.K_r]:
                main.player_selection()
                
            if keys[pygame.K_e]:
                controls()
        
        Animate_BG.waterfall_day_bg.display(screen, speed=50)
        create_bordered_title('Maine Menu', font, default_size, main.height * 0.2)
        single_button.draw(main.screen, mouse_pos)
        multiplayer_button.draw(main.screen, mouse_pos)

        login_button.draw(main.screen,mouse_pos)
        control_button.draw(main.screen,mouse_pos)

        settings_button.draw(main.screen,mouse_pos)
        login_button.draw(main.screen, mouse_pos)
        leaderboard_button.draw(main.screen, mouse_pos)

        menu_button.draw(main.screen, mouse_pos)
        

        campaign_button.draw(main.screen, mouse_pos)


        # result = leaderboard_ui.update(
        #                     screen=main.screen,
        #                     x=50,
        #                     y=75,
        #                     # x=mouse_pos[0],
        #                     # y=mouse_pos[1],
        #                     mouse_pos=mouse_pos,
        #                     mouse_press=mouse_press,
        #                     events=events
        #                 )


        

        # print(global_vars.MAIN_VOLUME)
        pygame.display.update()
        main.clock.tick(main.FPS)

def campaign():
    import campaign as campaign_mode
    return campaign_mode.start_campaign()


load_sword_login_bg = False

def login():

    #variables
    global load_sword_login_bg
    username_input = ""
    password_input = ""
    usernamereg_input = ""
    passwordreg_input = ""
    username_clicked = False
    password_clicked = False
    usernamereg_clicked = False
    passwordreg_clicked = False
    
    # Player 2 login variables
    username_input_p2 = ""
    password_input_p2 = ""
    username_clicked_p2 = False
    password_clicked_p2 = False
    p2_login_field_offset = 80
    p2_label_y_offset = 20  # Offset to position label above the field

    login_button_width = width * 0.4
    login_button_height = 50
    username_limit_char = [1, 20]
    password_limit_char = [8, 20]
    typing_gap = 1500
    typing = False
    font = global_vars.get_font(60)
    
    # Popup message tracking
    popup_message = ""
    popup_type = ""  # "success", "error", "info"
    popup_show_time = 0
    popup_duration = 3500  # 3.5 seconds - increased duration for better visibility

    userreg = RectButton(width*0.5 - int(login_button_width/2), 
                            height*2, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                            (50, 255, 255), username_input + (("|" if typing else "") if username_clicked and len(username_input) <= username_limit_char[1] else ""), 
                            
                            login_button_width, 
                            login_button_height, 
                            0)
    passreg = RectButton(width*0.5 - int(login_button_width/2), 
                            height*2, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                            (50, 255, 255), username_input + (("|" if typing else "") if username_clicked and len(username_input) <= username_limit_char[1] else ""), 
                            
                            login_button_width, 
                            login_button_height, 
                            0)
    

    userreg_but1 = RectButton(width*0.5 - int(login_button_width/2), 
                            height*2, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                            (50, 255, 255), username_input + (("|" if typing else "") if username_clicked and len(username_input) <= username_limit_char[1] else ""), 
                            
                            80, 
                            40, 
                            0)
    

    userreg_but2 = RectButton(width*0.8 - int(login_button_width/2), 
                            height*2, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                            (50, 255, 255), username_input + (("|" if typing else "") if username_clicked and len(username_input) <= username_limit_char[1] else ""), 
                            
                            80, 
                            40, 
                            0)

    register_modal = ModalObject((width * 0.5, height * 1.5),(width*0.7,height*0.7),   inputobject=[userreg, passreg], buttons = [reg_back, reg_register], button_gap = 0.5, button_bottom_gap= 0, Title = "Register")
    
    Username = RectButton(width*0.5 - int(login_button_width/2), 
                            height*0.4, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                            (50, 255, 255), username_input + (("|" if typing else "") if username_clicked and len(username_input) <= username_limit_char[1] else ""), 
                            
                            login_button_width, 
                            login_button_height, 
                            0)
        
    Password = RectButton(width*0.5 - int(login_button_width/2), 
                            height*0.6, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 
                            (50, 255, 255), ("*" * len(password_input)) + (("|" if typing else "") if password_clicked and len(password_input) <= password_limit_char[1] else ""), 
                            login_button_width, 
                            login_button_height, 
                            0)
    register_opacity = 0
    
    login_option = ImageButton(
        image_path=text_box_img,
        pos=(width * 0.6, height * 0.85),
        scale=0.9,
        text='LOGIN',
        font_path=r'assets\font\slkscr.ttf',
        font_size=font_size,
        text_color='white',
        text_anti_alias=global_vars.TEXT_ANTI_ALIASING
    )
    # Logout button (only visible when logged in)
    logout_button = ImageButton(
        image_path=text_box_img,
        pos=(width * 0.4, height * 0.85),
        scale=0.9,
        text='LOGOUT',
        font_path=r'assets\font\slkscr.ttf',
        font_size=font_size,
        text_color='white',
        text_anti_alias=global_vars.TEXT_ANTI_ALIASING
    )
    
    # Login button for Player 2 (only visible when Player 1 is logged in and Player 2 is not)
    login_button_p2 = ImageButton(
        image_path=text_box_img,
        pos=(width * 0.6, height * 0.85),
        scale=0.9,
        text='LOGIN',
        font_path=r'assets\font\slkscr.ttf',
        font_size=font_size,
        text_color='white',
        text_anti_alias=global_vars.TEXT_ANTI_ALIASING
    )
    
    # Logout button for Player 2 (only visible when Player 2 is logged in)
    logout_button_p2 = ImageButton(
        image_path=text_box_img,
        pos=(width * 0.6, height * 0.85),
        scale=0.9,
        text='LOGOUT',
        font_path=r'assets\font\slkscr.ttf',
        font_size=font_size,
        text_color='white',
        text_anti_alias=global_vars.TEXT_ANTI_ALIASING
    )
    
    while True:
        
        Username = RectButton(width*0.5 - int(login_button_width/2), 
                            height*0.4, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                            (50, 255, 255), username_input + (("|" if typing else "") if username_clicked and len(username_input) <= username_limit_char[1] else ""), 
                            
                            login_button_width, 
                            login_button_height, 
                            0)
        Password = RectButton(width*0.5 - int(login_button_width/2), 
                            height*0.6, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 
                            (50, 255, 255), ("*" * len(password_input)) + (("|" if typing else "") if password_clicked and len(password_input) <= password_limit_char[1] else ""), 
                            login_button_width, 
                            login_button_height, 
                            0)
        
        # Player 2 Input Fields (for P2 login)
        Username_p2 = RectButton(
                            width*0.5 - int(login_button_width/2),
                            height*0.4 + p2_login_field_offset,   # SAME as P1 + offset
                            r'assets\font\slkscr.ttf',
                            int(height * 0.05),
                            (50, 255, 255),
                            username_input_p2 + (("|" if typing else "") if username_clicked_p2 and len(username_input_p2) <= username_limit_char[1] else ""),
                            login_button_width,
                            login_button_height,
                            0)

        Password_p2 = RectButton(
                            width*0.5 - int(login_button_width/2),
                            height*0.55 + p2_login_field_offset,   # SAME as P1 + offset
                            r'assets\font\slkscr.ttf',
                            int(height * 0.05),
                            (50, 255, 255),
                            ("*" * len(password_input_p2)) + (("|" if typing else "") if password_clicked_p2 and len(password_input_p2) <= password_limit_char[1] else ""),
                            login_button_width,
                            login_button_height,
                            0)

        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        

        if not load_sword_login_bg:
            Animate_BG.sword_login.load_frames_type2()
            load_sword_login_bg = True
        Animate_BG.sword_login.display(screen, speed=10)
        

        #typing indicator
        if (pygame.time.get_ticks() % typing_gap) > typing_gap/2:
            typing = True
        else: 
            typing = False

        # Check if popup should still be shown
        if popup_message and (pygame.time.get_ticks() - popup_show_time) > popup_duration:
            popup_message = ""
            popup_type = ""

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()  
            if keys[pygame.K_ESCAPE]:
                return
            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    return
                
                # Logout button handling for Player 1
                if global_vars.logged_in and logout_button.is_clicked(event.pos):
                    global_vars.logged_in = False
                    global_vars.username = None
                    global_vars.user_id = None
                    global_vars.current_user_controls = None
                    username_input = ""
                    password_input = ""
                    popup_message = "Player 1 logged out successfully!"
                    popup_type = "success"
                    popup_show_time = pygame.time.get_ticks()
                    continue
                
                # Logout button handling for Player 2
                if global_vars.logged_in2 and logout_button_p2.is_clicked(event.pos):
                    global_vars.logged_in2 = False
                    global_vars.username2 = None
                    global_vars.user_id2 = None
                    global_vars.current_user_controls2 = None
                    username_input_p2 = ""
                    password_input_p2 = ""
                    popup_message = "Player 2 logged out successfully!"
                    popup_type = "success"
                    popup_show_time = pygame.time.get_ticks()
                    continue
                
                # Login button for Player 2 (only clickable when P1 is logged in and P2 is not)
                if global_vars.logged_in and not global_vars.logged_in2 and login_button_p2.is_clicked(event.pos):
                    # Check if we're already in the login fields (try to login)
                    if username_clicked_p2 or password_clicked_p2 or len(username_input_p2) > 0:
                        # Processing login credentials for Player 2
                        if len(username_input_p2) == 0:
                            popup_message = "Please enter Player 2 username"
                            popup_type = "error"
                            popup_show_time = pygame.time.get_ticks()
                        else:
                            user = Save.login_check(username_input_p2)
                            if user == None:
                                popup_message = "Player 2: No account found"
                                popup_type = "error"
                                popup_show_time = pygame.time.get_ticks()
                            else:
                                if user[2] == Save.hash_pw(password_input_p2):
                                    # Login successful for Player 2
                                    global_vars.logged_in2 = True
                                    global_vars.username2 = user[1]
                                    global_vars.user_id2 = user[0]
                                    # Load user-specific keybinds for Player 2
                                    global_vars.current_user_controls2 = key.read_settings()
                                    popup_message = f"Welcome {global_vars.username2}! (Player 2)"
                                    popup_type = "success"
                                    popup_show_time = pygame.time.get_ticks()
                                    username_input_p2 = ""
                                    password_input_p2 = ""
                                    username_clicked_p2 = False
                                    password_clicked_p2 = False
                                else:
                                    popup_message = "Player 2: Wrong password"
                                    popup_type = "error"
                                    popup_show_time = pygame.time.get_ticks()
                    else:
                        # First click on login button - activate fields
                        username_clicked_p2 = True
                        password_clicked_p2 = False
                        continue
                
                if Username.is_clicked(event.pos) and not register_modal.selected and not global_vars.logged_in:
                    username_clicked = not username_clicked
                    password_clicked = False
                if Password.is_clicked(event.pos) and not register_modal.selected and not global_vars.logged_in:
                    password_clicked = not password_clicked
                    username_clicked = False
                
                # Player 2 input field handling (when P1 is logged in and P2 is not, and username_clicked_p2 is True)
                if Username_p2.is_clicked(event.pos) and global_vars.logged_in and not global_vars.logged_in2 and not register_modal.selected:
                    username_clicked_p2 = not username_clicked_p2
                    password_clicked_p2 = False
                if Password_p2.is_clicked(event.pos) and global_vars.logged_in and not global_vars.logged_in2 and not register_modal.selected:
                    password_clicked_p2 = not password_clicked_p2
                    username_clicked_p2 = False

                if userreg.is_clicked(event.pos) and register_modal.selected:
                    usernamereg_clicked = not usernamereg_clicked
                    passwordreg_clicked = False
                if passreg.is_clicked(event.pos) and register_modal.selected:
                    passwordreg_clicked = not passwordreg_clicked
                    usernamereg_clicked = False

                if reg_register.is_clicked(event.pos) and register_modal.selected:

                    error_message = None

                    # --- Validate username ---
                    if not (username_limit_char[0] <= len(usernamereg_input) <= username_limit_char[1]):
                        error_message = "Username length must be 1-20 chars"

                    # --- Validate password ---
                    elif not (password_limit_char[0] <= len(passwordreg_input) <= password_limit_char[1]):
                        error_message = "Password too short (min 8 chars)"

                    # --- Attempt registration ---
                    else:
                        success = Save.register(usernamereg_input, Save.hash_pw(passwordreg_input))
                        if not success:
                            error_message = "Username already exists!"

                    # --- Handle result ---
                    if error_message:
                        popup_message = error_message
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()
                        register_modal.close_modal()

                        # Reset inputs safely
                        usernamereg_clicked = False
                        passwordreg_clicked = False
                        typing = False  # prevents freeze bug

                        usernamereg_input = ""
                        passwordreg_input = ""

                    else:
                        popup_message = "User registered successfully!"
                        popup_type = "success"
                        popup_show_time = pygame.time.get_ticks()

                        register_modal.close_modal()

                        # Reset inputs safely
                        usernamereg_clicked = False
                        passwordreg_clicked = False
                        typing = False  # prevents freeze bug

                        usernamereg_input = ""
                        passwordreg_input = ""

                        
                if login_option.is_clicked(event.pos) and not register_modal.selected and not global_vars.logged_in:
                    if len(username_input) == 0:
                        popup_message = "Please enter username"
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()
                    else:
                        user = Save.login_check(username_input)
                        if user == None:
                            popup_message = "No account found"
                            popup_type = "error"
                            popup_show_time = pygame.time.get_ticks()
                        else:
                            if user[2] == Save.hash_pw(password_input):
                                # Login successful
                                global_vars.logged_in = True
                                global_vars.username = user[1]
                                global_vars.user_id = user[0]
                                # Load user-specific keybinds
                                global_vars.current_user_controls = key.read_settings()
                                popup_message = f"Welcome {global_vars.username}! (Player 1)"
                                popup_type = "success"
                                popup_show_time = pygame.time.get_ticks()
                                username_input = ""
                                password_input = ""
                            else:
                                popup_message = "Wrong password"
                                popup_type = "error"
                                popup_show_time = pygame.time.get_ticks()

                if register_button.is_clicked(event.pos) and not register_modal.selected and not global_vars.logged_in:
                    Save.show_all_user()
                    # Animate register modal to center
                    register_modal.open_modal()
                    usernamereg_clicked = False
                    passwordreg_clicked = False
                    password_clicked = False
                    username_clicked = False
                    password_input = ""
                    username_input = ""
                    usernamereg_input = ""
                    passwordreg_input = ""
                    continue  # Skip rest of event processing for this frame

            if username_clicked and not register_modal.selected:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_BACKSPACE:
                        username_input = username_input[:-1]
                    elif event.key == pygame.K_RETURN:
                        pass
                    elif len(username_input) <= username_limit_char[1]:
                        username_input += event.unicode
                    else:
                        popup_message = "Max username length reached"
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()

            if password_clicked and not register_modal.selected:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_BACKSPACE:
                        password_input = password_input[:-1]
                    elif event.key == pygame.K_RETURN:
                        pass
                    elif len(password_input) <= password_limit_char[1]:
                        password_input += event.unicode
                    else:
                        popup_message = "Max password length reached"
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()

            if usernamereg_clicked and register_modal.selected:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_BACKSPACE:
                        usernamereg_input = usernamereg_input[:-1]
                    elif event.key == pygame.K_RETURN:
                        pass
                    elif len(usernamereg_input) <= username_limit_char[1]:
                        usernamereg_input += event.unicode
                    else:
                        popup_message = "Max username length reached"
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()

            if passwordreg_clicked and register_modal.selected:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_BACKSPACE:
                        passwordreg_input = passwordreg_input[:-1]
                    elif event.key == pygame.K_RETURN:
                        pass
                    elif len(passwordreg_input) <= password_limit_char[1]:
                        passwordreg_input += event.unicode
                    else:
                        popup_message = "Max password length reached"
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()
            
            # Player 2 keyboard input handling
            if username_clicked_p2 and global_vars.logged_in and not global_vars.logged_in2:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_BACKSPACE:
                        username_input_p2 = username_input_p2[:-1]
                    elif event.key == pygame.K_RETURN:
                        pass
                    elif len(username_input_p2) <= username_limit_char[1]:
                        username_input_p2 += event.unicode
                    else:
                        popup_message = "Max username length reached"
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()

            if password_clicked_p2 and global_vars.logged_in and not global_vars.logged_in2:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_BACKSPACE:
                        password_input_p2 = password_input_p2[:-1]
                    elif event.key == pygame.K_RETURN:
                        pass
                    elif len(password_input_p2) <= password_limit_char[1]:
                        password_input_p2 += event.unicode
                    else:
                        popup_message = "Max password length reached"
                        popup_type = "error"
                        popup_show_time = pygame.time.get_ticks()
        

        Username.text = username_input + (("|" if typing else "") if username_clicked and len(username_input) <= username_limit_char[1] else "")
        
        Password.text = ("*" * len(password_input)) + (("|" if typing else "") if password_clicked and len(password_input) <= password_limit_char[1] else "")
        
        userreg.text = usernamereg_input + (("|" if typing else "") if usernamereg_clicked and len(usernamereg_input) <= username_limit_char[1] else "")
        
        passreg.text = ("*" * len(passwordreg_input)) + (("|" if typing else "") if passwordreg_clicked and len(passwordreg_input) <= password_limit_char[1] else "")
        
        # Player 2 input text updates
        Username_p2.text = username_input_p2 + (("|" if typing else "") if username_clicked_p2 and len(username_input_p2) <= username_limit_char[1] else "")
        Password_p2.text = ("*" * len(password_input_p2)) + (("|" if typing else "") if password_clicked_p2 and len(password_input_p2) <= password_limit_char[1] else "")
        

        
        draw_black_screen(0.5,size=(width*0.2, height * 0.2, width*0.6, height*0.6))

        create_title('FIGHTING KIMHIEE', font , 1, height * 0.1, angle=0, x_offset=width)

        # Show different UI based on login status for Player 1
        if global_vars.logged_in:
            # Show Player 1 logged in status with success color
            create_title(f'P1 Logged In: Welcome, {global_vars.username}!', font , 0.45, height * 0.32, angle=0, x_offset=width, color=green)
            logout_button.draw(screen, mouse_pos)
            
            # Show Player 2 login fields immediately when Player 1 is logged in
            if global_vars.logged_in2:
                # Both players logged in - show Player 2 info
                create_title(f'P2 Logged In: Welcome, {global_vars.username2}!', font , 0.45, height * 0.42, angle=0, x_offset=width, color=green)
                logout_button_p2.draw(screen, mouse_pos)
            else:
                # Player 1 logged in, showing Player 2 login fields
                create_title('Player 2 Login:', font , 0.5, height * 0.36, angle=0, x_offset=width)
                create_title('Username', font , 0.5, height * 0.4 + p2_login_field_offset - p2_label_y_offset, angle=0, x_offset=width*0.74)
                create_title('Password', font , 0.5, height * 0.55 + p2_login_field_offset - p2_label_y_offset, angle=0, x_offset=width*0.74)
                
                Username_p2.update(mouse_pos, username_clicked_p2)
                Username_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
                
                Password_p2.update(mouse_pos, password_clicked_p2)
                Password_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
                
                # Show LOGIN button for Player 2 login submission (not LOGIN P2)
                login_button_p2.text = 'LOGIN'
                login_button_p2.draw(screen, mouse_pos)
        else:
            # Player 1 not logged in - show login fields
            create_title('Username', font , 0.5, height * 0.35, angle=0, x_offset=width*0.74)
            create_title('Password', font , 0.5, height * 0.55, angle=0, x_offset=width*0.74)

            Password.update(mouse_pos, password_clicked)
            Password.draw(screen, global_vars.TEXT_ANTI_ALIASING)

            Username.update(mouse_pos, username_clicked)
            Username.draw(screen, global_vars.TEXT_ANTI_ALIASING)

            userreg.update(mouse_pos, usernamereg_clicked)
            passreg.update(mouse_pos, passwordreg_clicked)

            login_option.draw(screen, mouse_pos)
            register_button.draw(screen, mouse_pos)
        
        menu_button.draw(screen, mouse_pos)
        
        # Calculate opacity based on modal state AFTER event processing
        if register_modal.selected:
            register_opacity = 0.5
        else:
            register_opacity = 0
        
        draw_black_screen(register_opacity)
        register_modal.update(mouse_pos, mouse_press, None, max_selected=1)

        # Draw popup message if active
        if popup_message:
            if popup_type == "success":
                popup_color = green
            elif popup_type == "error":
                popup_color = red
            else:
                popup_color = white
            
            # Make popup message larger and more visible for success
            if popup_type == "success":
                create_title(popup_message, font, 0.6, height * 0.5, color=popup_color, angle=0, x_offset=width)
            else:
                create_title(popup_message, font, 0.5, height * 0.5, color=popup_color, angle=0, x_offset=width)
        
        pygame.display.update()
        main.clock.tick(main.FPS)
        



#-------------------------------------START-----------------------------------------

keybinds = ImageButton(
    image_path=text_box_img,
    pos=(width/2 + width*0.08, height*0.9),
    scale=0.8 * (width/1280),
    text='Save Keys',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)


reset_keybinds = ImageButton(
    image_path=text_box_img,
    pos=(width/2 - width*0.08, height*0.9),
    scale = 0.8 * (width/1280),
    text='Default Keys',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)


swapconfirm_yes = ImageButton(
    image_path=text_box_img,
    pos=(width/2 + width*0.08, height*1.2),
    scale=0.8,
    text='Replace Key',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

swapconfirm_no = ImageButton(
    image_path=text_box_img,
    pos=(width/2 - width*0.08, height*1.2),
    scale=0.8,
    text='Back',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=font_size,  # dynamic size ~29 at 720p,
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)

reg_back = ImageButton(
            image_path=text_box_img,
            pos=(center_pos[0] * 0.8, height * 3),
            scale=1,
            text="Back",
            font_path=FONT_PATH,
            font_size=font_size,
            text_color='white',
            text_anti_alias=global_vars.TEXT_ANTI_ALIASING
        )

reg_register = ImageButton(
            image_path=text_box_img,
            pos=(center_pos[0] * 1.2, height * 3),
            scale=1,
            text="Register",
            font_path=FONT_PATH,
            font_size=font_size,
            text_color='white',
            text_anti_alias=global_vars.TEXT_ANTI_ALIASING
        )
        








#-------------------------------------END-----------------------------------------

can_click = True
opacity = 0
display_confirmation = False
load_green_bg = False
def controls(can_click = can_click, opacity=opacity, display_confirmation = display_confirmation, has_changes = has_changes):
    global load_green_bg
#-------------------------------------START-----------------------------------------
    # command_img = main.pygame.transform.scale(
    #     pygame.image.load(r'assets\command image.png').convert(), (main.width/2, main.height))
    # control_img = main.pygame.transform.scale(
    #     pygame.image.load(r'assets\control image.png').convert(), (main.width/2, main.height))
    # (text, font=None, scale=1, y_offset=100, color=white, angle=0)
   
    
    Keybinds_keys = key.read_settings()    
 
    new_key = [Keybinds_keys[x] for x in Keybinds_keys]

    
   

    basic_atk_btn_p1 = RectButton(width*base_width, height*base_height, r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[4][1]),button_width,button_height,0)
    sp_skill_btn_p1 = RectButton(width*base_width, height*(base_height + h_gap) , r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[5][1]),button_width,button_height,0)


   
    skill_1_btn_p1 = RectButton(width*base_width,               height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[0][1]),button_width,button_height,0)
    skill_2_btn_p1 = RectButton(width*(base_width + w_gap),       height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[1][1]),button_width,button_height,0)
    skill_3_btn_p1 = RectButton(width*(base_width + (w_gap *2)),  height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[2][1]),button_width,button_height,0)
    skill_4_btn_p1 = RectButton(width*(base_width + (w_gap *3)),  height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[3][1]),button_width,button_height,0)

    
    left_move_btn_p1 = RectButton(width*(base_width + w_gap), height*(base_height + h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[7][1]),button_width,button_height,0)
    jump_btn_p1 = RectButton(width*(base_width + 2*w_gap), height*(base_height), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[6][1]),button_width,button_height,0)
    right_move_btn_p1 = RectButton(width*(base_width + 3*w_gap) , height*(base_height + h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[8][1]),button_width,button_height,0)


    # w_gap = 0.1
    # h_gap = 0.133
    # base_width = 0.1
    # base_height = 0.33

    # button_width = 60
    # button_height = 60
    
    skill_1_btn_p2 = RectButton(width*base_width + width_half,               height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[9][1]),button_width,button_height,0)
    skill_2_btn_p2 = RectButton(width*(base_width + w_gap) + width_half,       height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[10][1]),button_width,button_height,0)
    skill_3_btn_p2 = RectButton(width*(base_width + (w_gap *2)) + width_half,  height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[11][1]),button_width,button_height,0)
    skill_4_btn_p2 = RectButton(width*(base_width + (w_gap *3)) + width_half,  height*(base_height + 2.5*h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[12][1]),button_width,button_height,0)


    basic_atk_btn_p2 = RectButton(width*base_width + width_half, height*base_height, r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[13][1]),button_width,button_height,0)
    sp_skill_btn_p2 = RectButton(width*base_width + width_half, height*(base_height + h_gap) , r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[14][1]),button_width,button_height,0)


    left_move_btn_p2 = RectButton(width*(base_width + w_gap) + width_half, height*(base_height + h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[16][1]),button_width,button_height,0)
    jump_btn_p2 = RectButton(width*(base_width + 2*w_gap)+ width_half, height*(base_height), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[15][1]),button_width,button_height,0)
    right_move_btn_p2 = RectButton(width*(base_width + 3*w_gap) + width_half, height*(base_height + h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), display_inputs(new_key[17][1]),button_width,button_height,0)

    temp_button = RectButton(width*(base_width + 2*w_gap)+ width_half, height*(base_height + h_gap), r'assets\font\slkscr.ttf', int(height * 0.05), (0, 255, 0), "UwU",button_width,button_height,0)
    
   



    key_list = [
    skill_1_btn_p1,
    skill_2_btn_p1,
    skill_3_btn_p1, 
    skill_4_btn_p1, 
    basic_atk_btn_p1,
    sp_skill_btn_p1, 
    jump_btn_p1, 
    left_move_btn_p1,
    right_move_btn_p1, 
    skill_1_btn_p2, 
    skill_2_btn_p2,
    skill_3_btn_p2, 
    skill_4_btn_p2, 
    basic_atk_btn_p2, 
    sp_skill_btn_p2,
    jump_btn_p2,
    left_move_btn_p2,
    right_move_btn_p2
    ]

# ---------------------END--------------------------------------------------


    

    

    keyswap_cancel = RectButton(width*0.5 - int(80/2), 
                            height*2, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                                (255, 50, 50), "Cancel",    
                            button_width * 3, 
                            button_height, 
                            0)
    

    keyswap_replace = RectButton(width*0.8 - int(80/2), 
                            height*2, 
                            r'assets\font\slkscr.ttf', int(height * 0.05), 

                            (50, 255, 50), "Confirm", 
                            
                            button_height * 3, 
                            button_height, 
                            0)


    keyswap_modal = ModalObject((width * 0.5, height * 1.5),(width*0.7,height*0.7), buttons = [keyswap_cancel, keyswap_replace], button_gap = 0.5, Title = "Key Already in Use", opacity = 0.8, description = "Bind Hotkey?")
    
    
    while True:
        # print(keyswap_modal.disable_action)

        draw_black_screen(opacity)
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        key_press = pygame.key.get_pressed()
        
        
        main.screen.fill((0, 0, 0))
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()  
            if keys[pygame.K_ESCAPE]:
                key_list = keybind_select_reset(key_list)
                return
            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    return
                







# Added
#--------------------------------------------------------------------------------------------------
            #onClick, 
            if event.type == pygame.MOUSEBUTTONDOWN:
                if keybinds.is_clicked(mouse_pos):
                    keybinds_filename = key.get_keybinds_filename()
                    if os.path.exists(keybinds_filename):
                        # with open(keybinds_filename, "r") as f:
                        #     try:
                        data = Save.loadFile(keybinds_filename)
                        #     data = json.load(f)
                        # except json.JSONDecodeError:
                        #     print("Error")
                        
                        for count,i in enumerate(data):
                            # print(i)
                            # print(tuple(new_key[count]))
                            data[i] = tuple(new_key[count])

                        Save.saveFile(keybinds_filename, data)
                        # with open(keybinds_filename, "w") as f:
                        #     # print(data, "Data type")
                        #     json.dump(data, f, indent=4)

                        # f.close()
                    
                    else:
                        data = key.data
                        Save.saveFile(keybinds_filename, data)

                    has_changes = False
                    # print('Save keybinds') 

            if event.type == pygame.MOUSEBUTTONDOWN:
                if reset_keybinds.is_clicked(mouse_pos):
                    # print("Reset Key")
                    
                    temporary_list = []
                    for i in key.data:
                        temporary_list.append(key.data[i])
                    update_key_display(key_list, temporary_list)
                    new_key = temporary_list

            if event.type == pygame.MOUSEBUTTONDOWN:

                if keyswap_replace.is_clicked(mouse_pos):
                                # Check if True exists in detect and modal is open before proceeding
                                if True in detect and keyswap_modal.selected:
                                    display_keyswap_confirmation(False)
                                    indexed = key_store.index(key_name)
                                    detect_index = detect.index(True)
                                    temp = new_key[detect_index]
                                    new_key[detect_index] = (pygame.key.key_code(key_name), key_name)
                                    # Close the confirmation modal after successful key swap
                                    keyswap_modal.close_modal()

                                    if no_swap:
                                        new_key[indexed] = (200, " ")
                                    else:
                                        new_key[indexed] = temp
                                    for i in key_list:
                                        # print(i)
                                        i.is_switched(False, False)
                                    # Reset detect flags
                                    for idx in range(len(detect)):
                                        detect[idx] = False
                                    keybind_select_reset()
                                    has_changes = True
                                    update_key_display(key_list, new_key)
                                    can_click = True
                                    opacity = 0
                                    display_confirmation = False

            if event.type == pygame.MOUSEBUTTONDOWN:
                if keyswap_cancel.is_clicked(mouse_pos):
                    can_click = True
                    display_keyswap_confirmation(False)
                    opacity = 0
                    display_confirmation = False
                            



            detect = ([x for x in key.detect_key_skill.values()])
            if event.type == pygame.MOUSEBUTTONDOWN:
                # ([x for i,x in enumerate(key.detect_key_skill.values()) if i!= 0 ])
                
                if skill_1_btn_p1.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_skill_1_p1']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_1_p1'] = temp_value

                if skill_2_btn_p1.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_skill_2_p1']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_2_p1'] = temp_value

                if skill_3_btn_p1.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_skill_3_p1']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_3_p1'] = temp_value

                if skill_4_btn_p1.is_clicked(event.pos)and can_click:
                    temp_value = not key.detect_key_skill['read_skill_4_p1']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_4_p1'] = temp_value

               


                if basic_atk_btn_p1.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_basic_atk_p1']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_basic_atk_p1'] = temp_value

                if sp_skill_btn_p1.is_clicked(event.pos)and can_click:  
                    temp_value = not key.detect_key_skill['read_sp_skill_p1']  
                    refresh_key(key.detect_key_skill)            
                    key.detect_key_skill['read_sp_skill_p1'] = temp_value

                if jump_btn_p1.is_clicked(event.pos)and can_click:
                    temp_value = not key.detect_key_skill['read_jump_p1']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_jump_p1'] = temp_value
                if left_move_btn_p1.is_clicked(event.pos)and can_click:
                    temp_value = not key.detect_key_skill['read_left_move_p1']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_left_move_p1'] = temp_value

                if right_move_btn_p1.is_clicked(event.pos)and can_click:  
                    temp_value = not key.detect_key_skill['read_right_move_p1']     
                    refresh_key(key.detect_key_skill)           
                    key.detect_key_skill['read_right_move_p1'] = temp_value
                             #Player 2 settings

                if skill_1_btn_p2.is_clicked(event.pos)and can_click:
                    temp_value = not key.detect_key_skill['read_skill_1_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_1_p2'] = temp_value
                if skill_2_btn_p2.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_skill_2_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_2_p2'] = temp_value
                if skill_3_btn_p2.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_skill_3_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_3_p2'] = temp_value
                if skill_4_btn_p2.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_skill_4_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_skill_4_p2'] = temp_value
                if basic_atk_btn_p2.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_basic_atk_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_basic_atk_p2'] = temp_value

                if sp_skill_btn_p2.is_clicked(event.pos)and can_click:
                    temp_value = not key.detect_key_skill['read_sp_skill_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_sp_skill_p2'] = temp_value
                if jump_btn_p2.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_jump_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_jump_p2'] = temp_value
                if left_move_btn_p2.is_clicked(event.pos) and can_click:
                    temp_value = not key.detect_key_skill['read_left_move_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_left_move_p2'] = temp_value
                if right_move_btn_p2.is_clicked(event.pos)and can_click:
                    temp_value = not key.detect_key_skill['read_right_move_p2']
                    refresh_key(key.detect_key_skill)
                    key.detect_key_skill['read_right_move_p2'] = temp_value
    

        # print(type(keys))
            
            if any(detect):
                key_store = [x[1].upper() for x in new_key]
                for key_index in (key.status):
                    if keys[key_index] == True and can_click:
                        # print([x[1].upper() for x in new_key])
                        key_name = pygame.key.name(key_index).upper()
                        # if key_name == "UP":
                        #         key_name = "^"
                        # elif key_name == "DOWN":
                        #         key_name = r"\/"
                        # elif key_name  == "LEFT":
                        #         key_name = "<"
                        # elif key_name == "RIGHT":
                        #         key_name = ">"
                         
                        if key_name not in key_store:
                            
                        
                            # print(f"selected {pygame.key.name(key_index)}")
                            
                            
                            # print("has changes")
                            if True in detect:
                                detect_index = detect.index(True)
                                new_key[detect_index] = (key_index, key_name)
                                for i in key_list:
                                    # print(i)
                                    i.is_switched(False, False)
                                # Reset detect flags
                                for idx in range(len(detect)):
                                    detect[idx] = False
                                keybind_select_reset()
                                has_changes = True
                                update_key_display(key_list, new_key)
                        
                        else:
                            for index, item in enumerate(key.detect_key_skill):
                                if key.detect_key_skill[item] == True:
                                    if new_key[index][1] == key_name:
                                        keybind_select_reset()
                                        has_changes = True
                           
                                    else:
                                        draw_black_screen(0.5)
                                        # keyswap_modal.set_position((int(width * 0.5),int(height * 0.55)), False, True)
                                        keyswap_modal.open_modal()
                                        # print("watatas")
                                        display_confirmation = not True
                                        can_click = False
                                        opacity = 0.8
                                        
                       
                                    
                           
                        # break  # Remove to detect multiple
                    
                
                # for i in keys:
                #     if i in key.status:
                        
                    # for x,i in enumerate(keys):
                    #     if i == True:
                    #         print(x)
                        
        
        #------------------------
        #only load once because its so lag at game start
        if not load_green_bg:
            Animate_BG.green_bg.load_frames_type2()
            load_green_bg = True
        Animate_BG.green_bg.display(screen, speed=50)



        show_controls() #Show the controls in screen  




        keybinds.draw(screen, mouse_pos)

        reset_keybinds.draw(screen, mouse_pos)


        #functoinability
        skill_1_btn_p1.update(mouse_pos, key.detect_key_skill['read_skill_1_p1'])
        skill_2_btn_p1.update(mouse_pos, key.detect_key_skill['read_skill_2_p1'])
        skill_3_btn_p1.update(mouse_pos, key.detect_key_skill['read_skill_3_p1'])
        skill_4_btn_p1.update(mouse_pos, key.detect_key_skill['read_skill_4_p1'])


        basic_atk_btn_p1.update(mouse_pos, key.detect_key_skill['read_basic_atk_p1'])
        sp_skill_btn_p1.update(mouse_pos, key.detect_key_skill['read_sp_skill_p1'])

        jump_btn_p1.update(mouse_pos, key.detect_key_skill['read_jump_p1'])
        left_move_btn_p1.update(mouse_pos, key.detect_key_skill['read_left_move_p1'])
        right_move_btn_p1.update(mouse_pos, key.detect_key_skill['read_right_move_p1'])



        #Player 2 shesh


        skill_1_btn_p2.update(mouse_pos, key.detect_key_skill['read_skill_1_p2'])
        skill_2_btn_p2.update(mouse_pos, key.detect_key_skill['read_skill_2_p2'])
        skill_3_btn_p2.update(mouse_pos, key.detect_key_skill['read_skill_3_p2'])
        skill_4_btn_p2.update(mouse_pos, key.detect_key_skill['read_skill_4_p2'])


        basic_atk_btn_p2.update(mouse_pos, key.detect_key_skill['read_basic_atk_p2'])
        sp_skill_btn_p2.update(mouse_pos, key.detect_key_skill['read_sp_skill_p2'])

        jump_btn_p2.update(mouse_pos, key.detect_key_skill['read_jump_p2'])
        left_move_btn_p2.update(mouse_pos, key.detect_key_skill['read_left_move_p2'])
        right_move_btn_p2.update(mouse_pos, key.detect_key_skill['read_right_move_p2'])
        temp_button.update(mouse_pos, False)


        keyswap_cancel.update(mouse_pos, False)
        keyswap_replace.update(mouse_pos, False)




        

        #draw
        skill_1_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        skill_2_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        skill_3_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        skill_4_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)

        basic_atk_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        sp_skill_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        jump_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        left_move_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        right_move_btn_p1.draw(screen, global_vars.TEXT_ANTI_ALIASING)



        skill_1_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        skill_2_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        skill_3_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        skill_4_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)

        basic_atk_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        sp_skill_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        jump_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        left_move_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        right_move_btn_p2.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        # draw_black_screen(1)



        
        # skill_1_btn_p1.text = new_key[0][1]
        # skill_2_btn_p1.text = new_key[1][1]
        # skill_3_btn_p1.text = new_key[2][1]
        # skill_4_btn_p1.text = new_key[3][1]

        # basic_atk_btn_p1.text = new_key[4][1]
        # sp_skill_btn_p1.text = new_key[5][1]
        # jump_btn_p1.text = new_key[6][1]
        # left_move_btn_p1.text = new_key[7][1]
        # right_move_btn_p1.text = new_key[8][1]


        # skill_1_btn_p2.text = new_key[9][1]
        # skill_2_btn_p2.text = new_key[10][1]
        # skill_3_btn_p2.text = new_key[11][1]
        # skill_4_btn_p2.text = new_key[12][1]

        # basic_atk_btn_p2.text = new_key[13][1]
        # sp_skill_btn_p2.text = new_key[14][1]
        # jump_btn_p2.text = new_key[15][1]
        # left_move_btn_p2.text = new_key[16][1]
        # right_move_btn_p2.text = new_key[17][1]
        

        

        draw_black_screen(opacity)
        keyswap_modal.update(mouse_pos, mouse_press, None, max_selected=1)

        if display_confirmation:
            # print("display choice")
            display_keyswap_confirmation(True)
            
            
            # show_confirmation_modals()
            
            # print("Ni saka dapat ni")
        swapconfirm_yes.draw(screen, mouse_pos)
        swapconfirm_no.draw(screen, mouse_pos)



        if has_changes:
            
            save_before_exiting_modal()
            


#-------------------------------------END-----------------------------------------     



        
        # main.screen.blit(command_img, (0, 0))
        # main.screen.blit(control_img, (main.width/2, 0))
        menu_button.draw(screen, mouse_pos)

        pygame.display.update()
        main.clock.tick(main.FPS)


#-------------------------------------START-----------------------------------------


def update_key_display(key_list, new_key):
    
    for index,key in enumerate(key_list):
        key.text = display_inputs(new_key[index][1])




def keybind_select_reset(list_key:list=None):

    for detect_key in (key.detect_key_skill):
        # print(f"falsing {detect_key}")
        key.detect_key_skill[detect_key] = False
        



def refresh_key(list_key):
    for i in list_key:
        list_key[i] = False





def display_keyswap_confirmation(condition):
    if condition:
        swapconfirm_yes.hover_pos = ((width/2 + width*0.08),(height*0.6))
        swapconfirm_yes.rect = swapconfirm_yes.image.get_rect(center=((width/2 + width*0.08),(height*0.6)))

        swapconfirm_no.hover_pos = ((width/2 - width*0.08),(height*0.6))
        swapconfirm_no.rect = swapconfirm_no.image.get_rect(center=((width/2 - width*0.08),(height*0.6)))
    else:
        swapconfirm_yes.hover_pos = ((width/2 + width*0.08),(height*1.2))
        swapconfirm_yes.rect = swapconfirm_yes.image.get_rect(center=((width/2 + width*0.08),(height*1.2)))

        swapconfirm_no.hover_pos = ((width/2 - width*0.08),(height*1.2))
        swapconfirm_no.rect = swapconfirm_no.image.get_rect(center=((width/2 - width*0.08),(height*1.2)))




#---------------------------------------END-----------------------------------------













        


def info():
    hero_detail = main.pygame.transform.scale(
        pygame.image.load(resource_path('assets/hero info detail.png')).convert(), (main.width, main.height))
    hero_info = main.pygame.transform.scale(
        pygame.image.load(resource_path('assets/hero info dmg.png')).convert(), (main.width, main.height))

    next = ImageButton(
    image_path=text_box_img,
    pos=(main.width-80, 20),
    scale=0.75,
    text='Next',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=int(height * 0.02),  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)
    previous = ImageButton(
    image_path=text_box_img,
    pos=(main.width-80, 60),
    scale=0.75,
    text='previous',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=int(height * 0.02),  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)
    
    inffo = ImageButton(
    image_path=text_box_img,
    pos=(main.width-150, main.height/1.5),
    scale=0.75,
    text='burn damage = 5 for fire knight',
    font_path=r'assets\font\slkscr.ttf',  # or any other font path
    font_size=int(height * 0.015),  # dynamic size ~29 at 720p
    text_color='white',
    text_anti_alias=global_vars.TEXT_ANTI_ALIASING
)
    
    switch = False
    
    while True:
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        key_press = pygame.key.get_pressed()

        main.screen.fill((0, 0, 0))
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()  
            if keys[pygame.K_ESCAPE]:
                return
            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    return
            if event.type == pygame.MOUSEBUTTONDOWN:
                if next.is_clicked(event.pos) and not switch:
                    switch = True
                    
                if previous.is_clicked(event.pos) and switch:
                    switch = False
                    
                
        if switch:
            main.screen.blit(hero_detail, (0, 0))
        else:
            main.screen.blit(hero_info, (0, 0))

        menu_button.draw(screen, mouse_pos)
        next.draw(screen, mouse_pos)
        previous.draw(screen, mouse_pos)
        inffo.draw(screen, mouse_pos) if switch else None

        pygame.display.update()
        main.clock.tick(main.FPS)


def main_menu():
    """Title / Splash screen with the PLAY button; returns into menu()."""
    ensure_menu_music(fade_ms=1200)

    # background = main.pygame.transform.scale(
        # pygame.image.load(r'assets\backgrounds\8.png').convert(), (main.width, main.height))

    font = global_vars.get_font(100)
    default_size = ((main.width * main.DEFAULT_HEIGHT) / (main.height * main.DEFAULT_WIDTH))

    while True:
        # dev option
        if IMMEDIATE_RUN: # just a debug, does not matter anyway
            main.player_selection()
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        key_press = pygame.key.get_pressed()

        main.screen.fill((0, 0, 0))
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()   

            if event.type == pygame.MOUSEBUTTONDOWN:
                if play_button.is_clicked(event.pos):
                    return
            if keys[pygame.K_RETURN]:
                return
            if keys[pygame.K_KP_ENTER]:
                return

        # main.screen.blit(background, (0, 0))
        Animate_BG.dragon_bg.display(screen, speed=50)
        # Animate_BG.trees_bg.display(screen, speed=50)
        create_title('Fighting Kimhie', font, default_size, main.height * 0.2, color='Grey3')
        play_button.draw(main.screen, mouse_pos)

        pygame.display.update()
        main.clock.tick(main.FPS)

def reset_all():
    global fade_alpha, fading, fade_start_time, battle_result_recorded, winner, paused
    paused = False
    global_vars.PAUSED = False
    global_vars.LAN_PAUSE_OPEN = False
    global_vars.PAUSED_TOTAL_DURATION = 0
    global_vars.PAUSED_START = None
    battle_result_recorded = False  # Reset win tracking for new game
    winner = None  # Reset winner for new game
    # reset hero states
    heroes_to_reset = [x for x in getattr(main, 'hero1_group', [])] + [x for x in getattr(main, 'hero2_group', [])]
    if hasattr(main, 'hero3') and main.hero3 is not None:
        heroes_to_reset.append(main.hero3)
    for hero in heroes_to_reset:
        # clear public-style source sets (older code may use these)
        hero.freeze_sources = set()
        hero.root_sources = set()
        # clear internal status source lists used by `Player` methods
        for _src_attr in ('_freeze_sources', '_root_sources', '_slow_sources', '_silence_sources'):
            try:
                setattr(hero, _src_attr, [])
            except Exception:
                pass

        # clear status flags; we will also call remove_movement_status to trigger any cleanup logic
        hero.frozen = False
        hero.rooted = False
        hero.stunned = False
        hero._stun_source = None
        hero.slowed = False
        hero.silenced = False
        hero.grievous_wounds_until = 0
        hero._shackle_immune_until = 0
        hero._revive_invuln_until = 0
        hero._last_breath_active = False

        for _st_type in (1, 2, 3, 4):
            try:
                hero.remove_movement_status(_st_type, source=None)
            except Exception:
                pass

        if hasattr(hero, 'atk_hasted'):
            default_atk_speed_with_bonus = hero.get_atk_speed()
            if getattr(hero, 'was_hasted', False):
                hero.bonus_attack_speed_flat -= getattr(hero, 'haste_value', 0)
                hero.speed = getattr(hero, 'default_speed', hero.speed)
                hero.was_hasted = False
                hero.attack_speed = hero.calculate_effective_as()
                hero.basic_attack_cooldown = hero.calculate_basic_attack_interval()
                hero.attacks[4].cooldown = hero.basic_attack_cooldown
                hero.attacks_special[4].cooldown = hero.basic_attack_cooldown
            hero.atk_hasted = False
            hero.atk_haste_duration = 0
            hero.basic_attack_animation_speed = default_atk_speed_with_bonus

        if hasattr(hero, 'jump_attack_pending'):
            hero.jump_attack_pending = False
            hero.jump_done = True
            hero.get_jump_pos = 0
            hero.jump_time = 0
            hero.jump_attack_time = 0

        if getattr(hero, 'using_sp', False):
            hero.lifesteal += getattr(hero, 'hp_cost', 0)
            hero.using_sp = False
            hero.using_sp_duration = 0

        if hasattr(hero, 'invisible'):
            hero.invisible = False
            hero.casting_invisible = False
            hero.invisible_duration = 0
        if hasattr(hero, 'flying'):
            hero.flying = False
            hero.flying_duration = 0

        if hasattr(hero, 'player_atk1_2nd_index'):
            hero.player_atk1_2nd_index = 0
            hero.player_atk1_2nd_index_flipped = 0
        if hasattr(hero, 'player_surf_index'):
            hero.player_surf_index = 0
            hero.player_surf_index_flipped = 0

        if hasattr(hero, 'base_max_mana'):
            hero.max_mana = hero.base_max_mana

        if hasattr(hero, 'reset_dash'):
            hero.reset_dash()

        hero.y_velocity = 0
        hero.x_velocity = 0
        hero.running = False
        hero.facing_right = (getattr(hero, 'player_type', 1) == 1)
        hero.attacking1 = hero.attacking2 = hero.attacking3 = hero.sp_attacking = False
        hero.basic_attacking = False
        hero.special_active = False
        hero.animation_done = False

        hero._net_keys = None
        hero._prev_net_keys = {}
        hero._host_attacking1 = False
        hero._host_attacking2 = False
        hero._host_attacking3 = False
        hero._host_sp_attacking = False
        hero._host_basic_attacking = False
        hero._host_prev_special_active = False
        hero.last_basic_attack_time = -999999

        for attack in hero.attacks:
            attack.reduce_cd(True)
        for attack in hero.attacks_special:
            attack.reduce_cd(True)
        
        hero.health = hero.max_health
        hero.mana = hero.max_mana
        hero.special = 0
        hero.temp_hp = hero.max_temp_hp
        hero.last_health = hero.max_health
        hero.last_mana = hero.max_mana
        hero.last_temp_hp = hero.temp_hp
        if hasattr(hero, 'last_health_regen'):
            hero.health_regen = hero.last_health_regen

        if hasattr(hero, 'white_health_p1'):
            hero.white_health_p1 = hero.max_health
        if hasattr(hero, 'white_health_p2'):
            hero.white_health_p2 = hero.max_health

        if hasattr(hero, 'white_mana_p1'):
            hero.white_mana_p1 = hero.max_mana
        if hasattr(hero, 'white_mana_p2'):
            hero.white_mana_p2 = hero.max_mana

        hero.damage_numbers.clear()

        hero.x_pos = global_vars.X_POS_SPACING + random.randint(-20, 20) if hero.player_type == 1 else global_vars.DEFAULT_X_POS
        hero.y_pos = global_vars.DEFAULT_Y_POS
        hero.on_platform = None
        hero.campaign_damage_mult = 1.0
        
        hero.immortality_activated = False
        hero.immortality_duration = 0
        hero.reviving = False
        hero.revive_start_time = 0
        hero._revive_last_tick_ms = 0
        hero.banner_temp_hp = getattr(hero, 'banner_temp_hp_cap', 0.0)
        hero.wrench_temp_hp = 0.0
        hero.spell_barrier = getattr(hero, 'static_spell_barrier', 0.0)
        hero.physical_barrier = getattr(hero, 'static_physical_barrier', 0.0)
        hero.last_spell_barrier = hero.spell_barrier
        hero.last_physical_barrier = hero.physical_barrier
        hero.last_damage_taken_time = -999999.0
        hero._banner_last_tick_s = None
        hero._iron_bulwark_was_active = False
        hero._pending_crit_popup = False
        hero._hp_crit_popup = False
        hero._mana_essence_pool = 0.0
        hero._mana_essence_ticks_left = 0
        hero._mana_essence_next_tick_ms = 0
        hero._mana_essence_end_ms = 0
        hero.grievous_wounds_until = 0
        hero.grievous_wounds_reduction = 0.0
        hero._grievous_vfx = None
        hero._slow_burn_stacks = []
        hero._slow_burn_vfx = None
        hero.damage_immune_until = 0
        hero.outgoing_damage_zero_until = 0
        hero._revive_invuln_until = 0
        hero._shackle_immune_until = 0
        hero._last_breath_active = False
        hero._last_breath_remaining_base = 0.0
        hero._p2_local_cast_ms = {}
        hero._p2_event_anim_until = 0
        hero._net_cc_meta = None
        hero._host_use_p2_pos = False
        hero.last_universal_dash_time = -999999
        hero._prev_dash_key = False
        hero._prev_active_keys = [False, False]
        if hasattr(hero, '_mana_burn_icd'):
            hero._mana_burn_icd.clear()
        if hasattr(hero, '_damage_group_hits'):
            hero._damage_group_hits.clear()
        # Reset item cooldowns (Wrench, Crimson Orb, and Arcane Orb keep their 5s initial delay)
        now_sec = (pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)) / 1000.0
        for item in hero.items:
            if 'temp_hp_increase' in item.bonus_type:
                item.last_used = (now_sec - (item.cooldown - 5.0)) if item.cooldown > 0 else now_sec
                item._wrench_init = True
            elif 'physical_barrier_increase' in item.bonus_type:
                item.last_used = (now_sec - (item.cooldown - 5.0)) if item.cooldown > 0 else now_sec
                item._crimson_orb_init = True
            elif 'spell_barrier_increase' in item.bonus_type:
                item.last_used = (now_sec - (item.cooldown - 5.0)) if item.cooldown > 0 else now_sec
                item._arcane_orb_init = True
            else:
                item.last_used = -item.cooldown if item.cooldown > 0 else 0
        
        # Reset bot-specific attributes to ensure proper restart
        if hasattr(hero, 'target'):
            hero.target = None  # Force re-target selection on next update
        if hasattr(hero, 'botkey_skill1'):
            hero.botkey_skill1 = hero.botkey_skill2 = hero.botkey_skill3 = hero.botkey_skill4 = False
            hero.botkey_right = hero.botkey_left = hero.botkey_jump = False
            hero.botkey_attack = False
            hero.botkey_special = False
            hero.forcemove_left = hero.forcemove_right = False
        if hasattr(hero, 'state'):
            hero.state = ''
        if hasattr(hero, 'attack_state'):
            hero.attack_state = ''
        if hasattr(hero, 'ml_controller') and hero.ml_controller is not None:
            hero.ml_controller.reset_episode()
        
    attack_display.empty()
    global_vars.ACTIVE_CUBES = []
    from summon import SummonManager
    SummonManager.clear()

# NOTE: The mute button does not use this function
from button import RectButton
def settings(in_game=False):
    global paused
    
    font = global_vars.get_font(100)
    default_size = ((main.width * main.DEFAULT_HEIGHT) / (main.height * main.DEFAULT_WIDTH)) / 1.5
    
    setting_font = global_vars.get_font(int(height * 0.025))
    
    volume_clicked = False
    mute_hovered = False

    # ================================================================
    # ORGANIZED LAYOUT (matches the image perfectly)
    # ================================================================
    # 1. LEFT: MUTE + Volume slider (exactly where it appears in the image)
    volume_bar_x = int(round(width * 0.08))  # left side
    volume_bar_y = int(round(height * 0.35))

    volume_limit = {'min': 100, 'max': 300}
    volume_span = volume_limit['max'] - volume_limit['min']
    clamped_vol = max(0.0, min(1.0, float(global_vars.MAIN_VOLUME)))
    current_volume = int(round(volume_bar_x + (clamped_vol * volume_span)))
    volume_button_rect = pygame.Rect(current_volume, volume_bar_y - 2, 13, 25)
    
    # Mute button (small square + label above, just like image)
    mute_rect = pygame.Rect(volume_bar_x - 65, volume_bar_y - 10, 40, 40)
    mute_clicked = global_vars.MUTE
    sync_music_volume()

    # Volume bar decor (black background bar)
    volume_bar_decor_rect = pygame.Rect(volume_bar_x - 5, volume_bar_y - 5,
                                        (volume_limit['max'] - volume_limit['min'] + 20), 30)

    # 2. CENTER UPPER: Hero bars (placed on the "bridge" area like in the image)
    hero_y = height * 0.48
    show_health_bar = RectButton(width * 0.30, hero_y,
                                 r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Hero Health Bar")
    show_mana_bar = RectButton(width * 0.50, hero_y,
                               r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Hero Mana Bar")
    show_special_bar = RectButton(width * 0.70, hero_y,
                                  r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Hero Special Bar")

    # 3. BOTTOM ROW: All 5 toggle options (evenly spaced, exactly as in the image)
    bottom_y = height - height * 0.20
    anti_alias_button = RectButton(width * 0.10, bottom_y, r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Text Anti-Aliasing")
    smooth_bg_button = RectButton(width * 0.28, bottom_y, r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Smooth Background")
    show_distance_button = RectButton(width * 0.46, bottom_y, r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Show Distance")
    show_hitbox_button = RectButton(width * 0.64, bottom_y, r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Show Hitbox")
    dev_mode_button = RectButton(width * 0.82, bottom_y, global_vars.FONT_PATH, int(height * 0.025), (255, 200, 40), "Developer Mode")

    opt_y = height - height * 0.10
    short_dash_button = RectButton(width * 0.18, opt_y, r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Short Dash (Beta)")
    active_items_button = RectButton(width * 0.40, opt_y, r'assets\font\slkscr.ttf', int(height * 0.025), (0, 255, 0), "Active Item Keys")
    ml_bot_ai_button = RectButton(width * 0.62, opt_y, global_vars.FONT_PATH, int(height * 0.025), (0, 215, 255), "ML Bot AI")
    bot_learn_button = RectButton(width * 0.84, opt_y, global_vars.FONT_PATH, int(height * 0.025), (0, 215, 255), "Bot Live Learn")

    # Official AI Updater row (persisted across restarts; zero-lag background sync)
    from bot_ml import ai_sync as _ai_sync
    ai_sync_y = height * 0.62
    auto_update_ai_button = RectButton(width * 0.36, ai_sync_y, global_vars.FONT_PATH, int(height * 0.025), (0, 215, 255), "Auto Update AI")
    update_ai_now_button = RectButton(width * 0.64, ai_sync_y, global_vars.FONT_PATH, int(height * 0.025), (255, 210, 60), "Update AI Now")
    ai_status_font = global_vars.get_font(int(height * 0.021))

    # Campaign Dev/Progression option (upper-right beside volume slider)
    unlock_campaign_button = RectButton(width * 0.72, height * 0.34, global_vars.FONT_PATH, int(height * 0.025), (255, 200, 40), "Unlock All Levels")

    while True:
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()
        key_press = pygame.key.get_pressed()

        main.screen.fill((0, 0, 0))
        mute_hovered = mute_rect.collidepoint(mouse_pos)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()   

            if keys[pygame.K_ESCAPE]:
                # if not in_game:
                return

            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    # if not in_game:
                    return
                
                # Mute toggle
                if mute_rect.collidepoint(event.pos):
                    mute_clicked = not mute_clicked
                    global_vars.MUTE = mute_clicked
                    sync_music_volume()
                
                # Volume drag start (knob or anywhere along the slider track)
                if volume_button_rect.collidepoint(event.pos) or volume_bar_decor_rect.collidepoint(event.pos):
                    volume_clicked = True

                # All toggle buttons
                if anti_alias_button.is_clicked(event.pos):
                    global_vars.TEXT_ANTI_ALIASING = anti_alias_button.toggle(global_vars.TEXT_ANTI_ALIASING)
                
                if smooth_bg_button.is_clicked(event.pos):
                    global_vars.SMOOTH_BG = smooth_bg_button.toggle(global_vars.SMOOTH_BG)
                
                if show_distance_button.is_clicked(event.pos):
                    global_vars.DRAW_DISTANCE = show_distance_button.toggle(global_vars.DRAW_DISTANCE)

                if show_hitbox_button.is_clicked(event.pos):
                    global_vars.SHOW_HITBOX = show_hitbox_button.toggle(global_vars.SHOW_HITBOX)

                if dev_mode_button.is_clicked(event.pos):
                    global_vars.DEV_MODE = dev_mode_button.toggle(global_vars.DEV_MODE)
                    if not global_vars.DEV_MODE:
                        dev_mode.reset_dev_toggles()

                if show_health_bar.is_clicked(event.pos):
                    global_vars.SHOW_MINI_HEALTH_BAR = show_health_bar.toggle(global_vars.SHOW_MINI_HEALTH_BAR)

                if show_mana_bar.is_clicked(event.pos):
                    global_vars.SHOW_MINI_MANA_BAR = show_mana_bar.toggle(global_vars.SHOW_MINI_MANA_BAR)

                if show_special_bar.is_clicked(event.pos):
                    global_vars.SHOW_MINI_SPECIAL_BAR = show_special_bar.toggle(global_vars.SHOW_MINI_SPECIAL_BAR)

                if short_dash_button.is_clicked(event.pos):
                    global_vars.ENABLE_UNIVERSAL_DASH = short_dash_button.toggle(global_vars.ENABLE_UNIVERSAL_DASH)

                if active_items_button.is_clicked(event.pos):
                    global_vars.ENABLE_ACTIVE_ITEMS = active_items_button.toggle(global_vars.ENABLE_ACTIVE_ITEMS)

                if ml_bot_ai_button.is_clicked(event.pos):
                    use_ml = ml_bot_ai_button.toggle(getattr(global_vars, 'BOT_AI_MODE', 'ml') == 'ml')
                    global_vars.BOT_AI_MODE = 'ml' if use_ml else 'legacy'
                    _ai_sync.save_globals_to_ai_settings()

                if bot_learn_button.is_clicked(event.pos):
                    global_vars.BOT_ONLINE_LEARNING = bot_learn_button.toggle(getattr(global_vars, 'BOT_ONLINE_LEARNING', False))
                    _ai_sync.save_globals_to_ai_settings()

                if auto_update_ai_button.is_clicked(event.pos):
                    global_vars.BOT_AI_AUTO_UPDATE = auto_update_ai_button.toggle(getattr(global_vars, 'BOT_AI_AUTO_UPDATE', True))
                    _ai_sync.save_globals_to_ai_settings()

                if update_ai_now_button.is_clicked(event.pos):
                    _ai_sync.start_background_update(force=True, in_match=in_game)

                if unlock_campaign_button.is_clicked(event.pos):
                    global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = unlock_campaign_button.toggle(
                        getattr(global_vars, 'CAMPAIGN_UNLOCK_ALL_LEVELS', True)
                    )

            elif event.type == pygame.MOUSEBUTTONUP:
                volume_clicked = False

        # ====================== VOLUME BAR LOGIC ======================
        if volume_clicked and not mute_clicked:
            volume_button_rect.x = mouse_pos[0]
            # Clamp volume slider
            if volume_button_rect.x >= volume_bar_x + volume_span:
                volume_button_rect.x = volume_bar_x + volume_span
            elif volume_button_rect.x <= volume_bar_x:
                volume_button_rect.x = volume_bar_x
            # Calculate and apply volume only when dragged so opening Settings never alters volume
            global_vars.MAIN_VOLUME = max(0.0, min(1.0, (volume_button_rect.x - volume_bar_x) / volume_span))
            sync_music_volume()

        volume_bar_rect = pygame.Rect(volume_bar_x, volume_bar_y, max(0, volume_button_rect.x - volume_bar_x), 20)

        # ====================== BACKGROUND ======================
        Animate_BG.waterfall_rainy_bg.display(screen, speed=50) if not global_vars.SMOOTH_BG else Animate_BG.smooth_waterfall_rainy_bg.display(screen, speed=50)
        create_title('Settings', font, default_size, main.height * 0.2, color='Grey3')

        # ====================== MUTE BUTTON (small square) ======================
        mute_color = (0, 75, 0) if mute_hovered else (30, 30, 30)
        if mute_clicked:
            mute_color = (0, 150, 0)
        if mute_clicked and mute_hovered:
            mute_color = (0, 200, 0)
        pygame.draw.rect(screen, mute_color, mute_rect)

        # Mute label above the square (exactly like the image)
        mute_text = setting_font.render('MUTE', global_vars.TEXT_ANTI_ALIASING, white)
        mute_text_rect = mute_text.get_rect(center=(mute_rect.centerx, mute_rect.centery - mute_rect.height - 5))
        screen.blit(mute_text, mute_text_rect)

        # ====================== VOLUME BAR + PERCENTAGE ======================
        pygame.draw.rect(screen, black, volume_bar_decor_rect)
        pygame.draw.rect(screen, white if not mute_clicked else black, volume_bar_rect)
        pygame.draw.rect(screen, 'Red' if not mute_clicked else black, volume_button_rect)

        # Volume percentage
        vol_num_rect = pygame.Rect(volume_bar_x + (volume_limit['max'] - volume_limit['min']) + 30, volume_bar_y - 5, 60, 30)
        pygame.draw.rect(screen, black, vol_num_rect)
        vol_num = int(round(global_vars.MAIN_VOLUME * 100)) if not mute_clicked else 0
        vol_num_font = global_vars.get_font(int(height * 0.025))
        vol_num_text = vol_num_font.render(f'{vol_num}%', global_vars.TEXT_ANTI_ALIASING, white)
        vol_num_text_rect = vol_num_text.get_rect(center=vol_num_rect.center)
        screen.blit(vol_num_text, vol_num_text_rect)

        # ====================== BUTTON UPDATES & DRAWING ======================
        # Hero bars (center upper)
        show_health_bar.update(mouse_pos, global_vars.SHOW_MINI_HEALTH_BAR)
        show_mana_bar.update(mouse_pos, global_vars.SHOW_MINI_MANA_BAR)
        show_special_bar.update(mouse_pos, global_vars.SHOW_MINI_SPECIAL_BAR)

        # Bottom row toggles
        anti_alias_button.update(mouse_pos, global_vars.TEXT_ANTI_ALIASING)
        smooth_bg_button.update(mouse_pos, global_vars.SMOOTH_BG)
        show_distance_button.update(mouse_pos, global_vars.DRAW_DISTANCE)
        show_hitbox_button.update(mouse_pos, global_vars.SHOW_HITBOX)
        dev_mode_button.update(mouse_pos, global_vars.DEV_MODE)
        short_dash_button.update(mouse_pos, global_vars.ENABLE_UNIVERSAL_DASH)
        active_items_button.update(mouse_pos, global_vars.ENABLE_ACTIVE_ITEMS)
        ml_bot_ai_button.update(mouse_pos, getattr(global_vars, 'BOT_AI_MODE', 'ml') == 'ml')
        bot_learn_button.update(mouse_pos, getattr(global_vars, 'BOT_ONLINE_LEARNING', False))
        _sync_st = _ai_sync.get_sync_status()
        auto_update_ai_button.update(mouse_pos, getattr(global_vars, 'BOT_AI_AUTO_UPDATE', True))
        update_ai_now_button.update(mouse_pos, bool(_sync_st.get('in_progress', False)))

        # Draw all buttons
        show_health_bar.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        show_mana_bar.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        show_special_bar.draw(screen, global_vars.TEXT_ANTI_ALIASING)

        auto_update_ai_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        update_ai_now_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        _st_kind = _sync_st.get('state', 'idle')
        if _st_kind in ('updated', 'up_to_date'):
            _st_col = (110, 255, 145)
        elif _st_kind in ('checking', 'downloading'):
            _st_col = (0, 225, 255)
        elif _st_kind in ('incompatible', 'error'):
            _st_col = (255, 185, 80)
        else:
            _st_col = (200, 210, 220)
        _st_msg = str(_sync_st.get('message', 'Official AI ready'))
        if _sync_st.get('pending_reload', False):
            _st_msg += " (applies next match)"
        _st_surf = ai_status_font.render(_st_msg, global_vars.TEXT_ANTI_ALIASING, _st_col)
        screen.blit(_st_surf, (width // 2 - _st_surf.get_width() // 2, int(height * 0.685)))

        unlock_campaign_button.update(mouse_pos, getattr(global_vars, 'CAMPAIGN_UNLOCK_ALL_LEVELS', True))
        unlock_campaign_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)

        anti_alias_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        smooth_bg_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        show_distance_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        show_hitbox_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        dev_mode_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        short_dash_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        active_items_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        ml_bot_ai_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)
        bot_learn_button.draw(screen, global_vars.TEXT_ANTI_ALIASING)

        menu_button.draw(screen, mouse_pos)

        if dev_mode_button.is_hovered(mouse_pos):
            dev_mode.draw_dev_settings_tooltip(screen, dev_mode_button.rect)
        elif unlock_campaign_button.is_hovered(mouse_pos):
            _uc_on = bool(getattr(global_vars, 'CAMPAIGN_UNLOCK_ALL_LEVELS', True))
            _tf = global_vars.get_font(16)
            _bf = global_vars.get_font(12)
            _st_c = (110, 245, 145) if _uc_on else (255, 165, 110)
            _rows = [
                _tf.render(f"UNLOCK ALL LEVELS ({'ON' if _uc_on else 'OFF'})", global_vars.TEXT_ANTI_ALIASING, _st_c),
                _bf.render("ON: Play any Campaign stage immediately.", global_vars.TEXT_ANTI_ALIASING, (230, 232, 236)),
                _bf.render("OFF: Clear Level N to unlock Level N+1.", global_vars.TEXT_ANTI_ALIASING, (230, 232, 236)),
                _bf.render("Cumulative Hero & Item pts still follow each level.", global_vars.TEXT_ANTI_ALIASING, (255, 224, 130)),
            ]
            _pw = max(s.get_width() for s in _rows) + 28
            _ph = sum(s.get_height() + 5 for s in _rows) + 22
            _tx = max(14, min(width - _pw - 14, unlock_campaign_button.rect.centerx - _pw // 2))
            _ty = min(height - _ph - 14, unlock_campaign_button.rect.bottom + 12)
            _panel = pygame.Surface((_pw, _ph), pygame.SRCALPHA)
            _panel.fill((16, 18, 26, 232))
            pygame.draw.rect(_panel, (175, 142, 62), (0, 0, _pw, _ph), 2)
            _ry = 12
            for _rs in _rows:
                _panel.blit(_rs, (14, _ry))
                _ry += _rs.get_height() + 5
            screen.blit(_panel, (_tx, _ty))

        pygame.display.update()
        main.clock.tick(main.FPS)



def show_dc_text(status=None, duration=5000):
    '''Self-contained "opponent left" notice. Shows for `duration` ms (or until
    the player presses ESC / clicks the menu button), then returns to the menu.
    Only meaningful when status == 'disconnected'.'''
    global load_sword_login_bg

    font = global_vars.get_font(60)
    status_start_time = pygame.time.get_ticks()

    while True:
        mouse_pos = pygame.mouse.get_pos()
        for event in pygame.event.get():
            if event.type == main.pygame.QUIT:
                main.pygame.quit()
                exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return
            if event.type == pygame.MOUSEBUTTONDOWN:
                if menu_button.is_clicked(event.pos):
                    return

        if not load_sword_login_bg:
            Animate_BG.sword_login.load_frames_type2()
            load_sword_login_bg = True
        Animate_BG.sword_login.display(screen, speed=10)

        create_title('lobby', font)
        if status == 'disconnected':
            create_timed_title('opponent left', status_start_time, duration, font, y_offset=150, color=red, scale=0.5)
            if pygame.time.get_ticks() - status_start_time >= duration:
                return

        menu_button.draw(screen, mouse_pos)

        main.pygame.display.update()
        main.clock.tick(main.FPS)


# Image Paths













if __name__ == '__main__':
    from heroes import lan_connect
    try:
        from bot_ml.ai_sync import apply_ai_settings_to_globals, start_background_update
        apply_ai_settings_to_globals()
        if getattr(global_vars, 'BOT_AI_AUTO_UPDATE', True):
            start_background_update(force=False, in_match=False)
    except Exception as _ai_boot_exc:
        print(f"[AISync] Startup init skipped: {_ai_boot_exc}")
    main_menu()
    menu()




import math

class AnimationUtils:
    @staticmethod
    def shake(element, strength, duration, clock):
        """
        Shake an element (e.g., button or image) with configurable strength and duration.

        Args:
            element: The element to shake (must have a `rect` attribute).
            strength: The maximum offset for the shake.
            duration: The duration of the shake in milliseconds.
            clock: The pygame clock to manage time.
        """
        start_time = pygame.time.get_ticks()
        original_pos = element.rect.topleft

        while pygame.time.get_ticks() - start_time < duration:
            offset_x = random.randint(-strength, strength)
            offset_y = random.randint(-strength, strength)
            element.rect.topleft = (original_pos[0] + offset_x, original_pos[1] + offset_y)
            yield
            element.rect.topleft = original_pos

    @staticmethod
    def sine_wave_animation(start, end, speed, time):
        """
        Create a sine wave animation for smooth oscillation.

        Args:
            start: The starting value.
            end: The ending value.
            speed: The speed of the oscillation.
            time: The current time (e.g., pygame.time.get_ticks()).

        Returns:
            The current value based on the sine wave.
        """
        amplitude = (end - start) / 2
        midpoint = (end + start) / 2
        return midpoint + amplitude * math.sin(speed * time)

# Example usage of animations in the menu
def animate_button_hover(button, mouse_pos):
    """
    Animate button hover effect (e.g., scaling).

    Args:
        button: The button to animate.
        mouse_pos: The current mouse position.
    """
    if button.is_hovered(mouse_pos):
        button.scale = AnimationUtils.sine_wave_animation(0.8, 1.0, 0.005, pygame.time.get_ticks())
    else:
        button.scale = 0.8

# Add support for textured backgrounds
def set_background_texture(screen, texture_path):
    """
    Set a textured background for the game screen.

    Args:
        screen: The pygame screen object.
        texture_path: The file path to the texture image.
    """
    texture = pygame.image.load(texture_path)
    texture = pygame.transform.scale(texture, screen.get_size())
    screen.blit(texture, (0, 0))

# Example usage in the game loop
# Replace the plain color background with a texture
background_texture_path = resource_path('assets/black sand.jpg')  # Replace with your texture file
# set_background_texture(screen, background_texture_path)

# Add animations for elements entering the screen
def animate_element_entry(element, start_pos, end_pos, speed):
    """
    Animate an element entering the screen from a start position to an end position.

    Args:
        element: The element to animate (must have a `rect` attribute).
        start_pos: The starting position (x, y).
        end_pos: The ending position (x, y).
        speed: The speed of the animation.
    """
    element.rect.topleft = start_pos
    while element.rect.topleft != end_pos:
        current_x, current_y = element.rect.topleft
        target_x, target_y = end_pos
        new_x = current_x + (target_x - current_x) * speed
        new_y = current_y + (target_y - current_y) * speed
        element.rect.topleft = (int(new_x), int(new_y))
        yield

# Re-export load_font from global_vars (single source of truth)
load_font = global_vars.load_font