"""
campaign.py — Campaign Mode UI, level flow, platform arena, and combat loop.

Navigation flow managed by start_campaign():
    Level Select  ->  Hero & Item Select  ->  Campaign Gameplay
                                                ├─ Retry (same level & loadout)
                                                ├─ Next Level (keep loadout)
                                                ├─ Change Hero (same level)
                                                └─ Levels (back to Level Select)
"""

import copy
import sys

import pygame

import Animate_BG
import global_vars
from global_vars import (
    width, height, FPS, clock, screen,
    PLAYER_1, DEFAULT_Y_POS, MAX_ITEM, TEXT_ANTI_ALIASING,
    attack_display, item_equip_hashmap, text_box_img, menu_button_img,
    font_size, DEFAULT_WIDTH, DEFAULT_HEIGHT, white, gold,
)
import heroes as main
from button import ImageButton, RectButton, create_title, create_bordered_title, draw_black_screen
from arena_platform import (
    clear_platforms,
    draw_platforms,
    load_platforms_from_list,
    shift_platform_timers,
    update_platforms,
)
from wave_manager import (
    CAMPAIGN_LEVELS,
    MAX_CAMPAIGN_LEVEL,
    WaveManager,
    build_level_platforms,
    get_level_info,
)


# ──────────────────────────────────────────────────────────────────────────────
#  SHARED UI BUTTONS
# ──────────────────────────────────────────────────────────────────────────────
def _make_text_button(pos, text, scale=0.82):
    return ImageButton(
        image_path=text_box_img,
        pos=pos,
        scale=scale,
        text=text,
        font_path=global_vars.FONT_PATH,
        font_size=font_size,
        text_color='white',
        text_anti_alias=TEXT_ANTI_ALIASING,
    )


campaign_back_button = ImageButton(
    image_path=menu_button_img,
    pos=(60, 25),
    scale=0.9,
    text='',
    font_path=global_vars.FONT_PATH,
    font_size=font_size,
    text_color='white',
    text_anti_alias=TEXT_ANTI_ALIASING,
)

campaign_ingame_button = ImageButton(
    image_path=menu_button_img,
    pos=(50, 15),
    scale=0.9,
    text='',
    font_path=global_vars.FONT_PATH,
    font_size=font_size,
    text_color='white',
    text_anti_alias=TEXT_ANTI_ALIASING,
)

campaign_start_button = _make_text_button((width / 2, height * 0.90), 'START LEVEL', scale=0.85)

campaign_slot_button = ImageButton(
    image_path=global_vars.resource_path('assets/UI/slot.png'),
    pos=(400, height - 20),
    scale=1,
    text='',
    font_path=global_vars.FONT_PATH,
    font_size=font_size,
    text_color='white',
    text_anti_alias=TEXT_ANTI_ALIASING,
    hover_move=0,
)


# ──────────────────────────────────────────────────────────────────────────────
#  HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def get_hero_display_name(class_name: str) -> str:
    return ' '.join(class_name.split('_'))


def _clear_attacks():
    """Cleanly remove every active Attack_Display (releasing any CC statuses)."""
    for atk in list(attack_display):
        if hasattr(atk, 'kill_self'):
            atk.kill_self()
        else:
            atk.kill()
    attack_display.empty()


def _shift_attack_timers(dt: int):
    """Freeze Attack_Display delays and animation ticks across a pause."""
    for atk in attack_display:
        if hasattr(atk, 'shift_timers'):
            atk.shift_timers(dt)


def _format_clock(seconds: int) -> str:
    mins = max(0, int(seconds)) // 60
    secs = max(0, int(seconds)) % 60
    return f"{mins:02d}:{secs:02d}"


def _build_overlay_buttons(specs):
    """Build horizontally centered buttons from a list of (action_id, label) tuples."""
    n = len(specs)
    spacing = int(width * 0.175)
    start_x = width / 2 - spacing * (n - 1) / 2
    y = int(height * 0.62)
    return [(action, _make_text_button((start_x + i * spacing, y), label, scale=0.78))
            for i, (action, label) in enumerate(specs)]


# ──────────────────────────────────────────────────────────────────────────────
#  SCREEN 1: LEVEL SELECT
# ──────────────────────────────────────────────────────────────────────────────
def campaign_level_select():
    """
    Display available campaign missions driven from CAMPAIGN_LEVELS.
    Returns chosen level int (e.g. 1 or 2), or 'back_to_menu'.
    """
    title_font = global_vars.get_font(52)
    header_font = global_vars.get_font(26)
    info_font = global_vars.get_font(17)
    badge_font = global_vars.get_font(19)
    default_size = ((width * DEFAULT_HEIGHT) / (height * DEFAULT_WIDTH))

    level_ids = sorted(CAMPAIGN_LEVELS.keys())
    card_w = int(width * 0.38)
    card_h = int(height * 0.50)
    gap = int(width * 0.04)
    total_w = len(level_ids) * card_w + max(0, len(level_ids) - 1) * gap
    start_x = (width - total_w) // 2
    card_y = int(height * 0.28)

    cards = [
        (lid, pygame.Rect(start_x + i * (card_w + gap), card_y, card_w, card_h))
        for i, lid in enumerate(level_ids)
    ]

    while True:
        mouse_pos = pygame.mouse.get_pos()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return 'back_to_menu'
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if campaign_back_button.is_clicked(event.pos):
                    return 'back_to_menu'
                for lid, rect in cards:
                    if rect.collidepoint(event.pos):
                        return lid

        # Background
        Animate_BG.waterfall_day_bg.display(screen, speed=60)
        draw_black_screen(0.38)

        # Header
        create_bordered_title("CAMPAIGN MODE", title_font, default_size, int(height * 0.13))
        sub_surf = header_font.render("SELECT A MISSION", TEXT_ANTI_ALIASING, (220, 225, 235))
        screen.blit(sub_surf, sub_surf.get_rect(center=(width // 2, int(height * 0.20))))

        # Level Cards
        for lid, rect in cards:
            cfg = CAMPAIGN_LEVELS[lid]
            hovered = rect.collidepoint(mouse_pos)
            bg_color = cfg['bg_hover'] if hovered else cfg['bg_idle']
            border_color = cfg['accent'] if hovered else cfg['border_idle']

            card_surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            card_surf.fill(bg_color)
            screen.blit(card_surf, rect.topleft)
            pygame.draw.rect(screen, border_color, rect, 3, border_radius=12)

            tx = rect.x + 24
            screen.blit(header_font.render(cfg['title'], TEXT_ANTI_ALIASING, white), (tx, rect.y + 22))

            diff_color = (80, 255, 130) if cfg['difficulty'] == 'NORMAL' else (255, 150, 90)
            badge = badge_font.render(f"UNLOCKED  |  {cfg['difficulty']}", TEXT_ANTI_ALIASING, diff_color)
            screen.blit(badge, (tx, rect.y + 62))

            env_surf = info_font.render(f"Environment: {cfg['environment']}", TEXT_ANTI_ALIASING, (190, 210, 230))
            screen.blit(env_surf, (tx, rect.y + 104))

            for idx, line in enumerate(cfg['highlights']):
                line_color = (245, 210, 115) if idx == 0 else (210, 210, 215)
                screen.blit(info_font.render(f"- {line}", TEXT_ANTI_ALIASING, line_color),
                            (tx, rect.y + 148 + idx * 32))

            cta_text = "CLICK TO ENTER >>" if hovered else "[ SELECT LEVEL ]"
            cta_color = cfg['accent'] if hovered else (160, 165, 175)
            screen.blit(badge_font.render(cta_text, TEXT_ANTI_ALIASING, cta_color), (tx, rect.bottom - 44))

        campaign_back_button.draw(screen, mouse_pos)

        pygame.display.update()
        clock.tick(FPS)


# ──────────────────────────────────────────────────────────────────────────────
#  SCREEN 2: HERO & ITEM SELECT
# ──────────────────────────────────────────────────────────────────────────────
def campaign_hero_select(level: int):
    """
    Player 1 hero and item selection screen for Campaign Mode.
    Returns (selected_hero_class, equipped_items_list, selector_ref) or 'back_to_levels'.
    """
    font = global_vars.get_font(46)
    default_size = (((width * 0.2) * DEFAULT_HEIGHT) / ((height * 0.2) * DEFAULT_WIDTH))

    addd = int(width * 0.0079)
    yposlower = int(height * 0.10417)
    yposupper = int(height * 0.2778)

    xpos1 = width - int(yposlower * 7) + addd
    xpos2 = width - int(yposlower * 5.5) + addd
    xpos3 = width - int(yposlower * 4) + addd
    xpos4 = width - int(yposlower * 2.5) + addd
    xpos5 = width - int(yposlower) + addd

    p1_select = [
        main.PlayerSelector(main.fire_wizard_icon, (xpos1, height - yposlower), main.Fire_Wizard),
        main.PlayerSelector(main.wanderer_magician_icon, (xpos2, height - yposlower), main.Wanderer_Magician),
        main.PlayerSelector(main.fire_knight_icon, (xpos3, height - yposlower), main.Fire_Knight),
        main.PlayerSelector(main.phantom_assassin_icon, (xpos4, height - yposlower), main.Phantom_Assassin),
        main.PlayerSelector(main.chthulu_icon, (xpos5, height - yposlower), main.Chthulu),
        main.PlayerSelector(main.wind_hashashin_icon, (xpos3, height - yposupper), main.Wind_Hashashin),
        main.PlayerSelector(main.water_princess_icon, (xpos2, height - yposupper), main.Water_Princess),
        main.PlayerSelector(main.forest_ranger_icon, (xpos1, height - yposupper), main.Forest_Ranger),
        main.PlayerSelector(main.yurei_icon, (xpos4, height - yposupper), main.Yurei),
    ]

    upper = height * 0.76
    item_gap_x = width * 0.05859375
    item_gap_y = 100

    def position_alignment_Y(max_width: int, indexed: int):
        baseline = main.item_max_y * max_width
        indexed = (indexed - 1) % baseline
        new_indexed = 1 + (indexed - max_width * (indexed // max_width))
        return (item_gap_x * new_indexed, height - (upper - (item_gap_y * (indexed // max_width))))

    p1_items = []
    for idx, item_obj in enumerate(main.items):
        pos = position_alignment_Y(main.item_spacing_w, idx + 1)
        p1_items.append(main.PlayerSelector(
            item_obj.image,
            pos,
            item_obj,
            small=True,
            static_pos=(width - (width * 1.1), pos[1]),
        ))

    main.p1_items = p1_items
    main.p2_items = []
    main.item_page = 1

    equipped_items = main.EquippedItem(p1_items)
    next_page_button = RectButton((width / 3.5), height * 0.75, global_vars.FONT_PATH,
                                  int(height * 0.025), (0, 255, 0), ">", height_position=0)
    back_page_button = RectButton((width / 6), height * 0.75, global_vars.FONT_PATH,
                                  int(height * 0.025), (0, 255, 0), "<", height_position=0)

    selected_hero_class = None
    selected_selector_ref = None

    main.paginating(False, True)
    level_name = get_level_info(level)['short_name']

    while True:
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()

        start_triggered = False

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return 'back_to_levels'
                if event.key in (pygame.K_RETURN, pygame.K_SPACE) and selected_hero_class is not None:
                    start_triggered = True
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if campaign_back_button.is_clicked(event.pos):
                    return 'back_to_levels'
                if selected_hero_class is not None:
                    if next_page_button.is_clicked(event.pos):
                        main.paginating(True)
                    if back_page_button.is_clicked(event.pos):
                        main.paginating(False)
                    if campaign_start_button.is_clicked(event.pos):
                        start_triggered = True

        screen.fill((0, 0, 0))
        Animate_BG.waterfall_night_bg.display(screen, speed=50)

        create_bordered_title(f"CAMPAIGN LEVEL {level} - {level_name}", font, default_size * 0.75, int(height * 0.08))
        if selected_hero_class is None:
            create_title("CHOOSE YOUR HERO", font, default_size * 0.55, int(height * 0.14), color=(255, 220, 100))
        else:
            hero_name = get_hero_display_name(selected_hero_class.__name__)
            create_title(f"HERO: {hero_name} | CHOOSE ITEMS", font, default_size * 0.55, int(height * 0.14), color=(100, 255, 180))

        campaign_back_button.draw(screen, mouse_pos)
        campaign_slot_button.draw(screen, mouse_pos)

        # Update all hero selectors
        for selector in p1_select:
            selector.update(mouse_pos, mouse_press, p1_select, max_selected=1)

        selected_selector_ref = next((s for s in p1_select if s.is_selected()), None)
        selected_hero_class = selected_selector_ref.get_associated() if selected_selector_ref is not None else None

        # Draw item picker when a hero is chosen
        if selected_selector_ref is not None:
            create_title(f"Page {main.item_page}", font, 0.45, height * 0.78, modify_xpos=width * 0.22)
            next_page_button.update(mouse_pos, next_page_button.is_clicked(mouse_pos) and mouse_press[0])
            next_page_button.draw(screen, TEXT_ANTI_ALIASING)

            back_page_button.update(mouse_pos, back_page_button.is_clicked(mouse_pos) and mouse_press[0])
            back_page_button.draw(screen, TEXT_ANTI_ALIASING)

            selected_selector_ref.set_position((75, int(height - (height * 0.07))))

            for item in p1_items:
                item.update(mouse_pos, mouse_press, p1_items, max_selected=MAX_ITEM)
                if item.selected and item not in equipped_items.item:
                    indexed = len(equipped_items.item)
                    if indexed < len(item_equip_hashmap):
                        item.set_position((item_equip_hashmap[indexed], int(height - (height * 0.139))))
                        equipped_items.add(item)
            equipped_items.update()

            for item in p1_items:
                item.draw()

            campaign_start_button.draw(screen, mouse_pos)

        # Hover tooltips drawn on top of everything
        for selector in p1_select:
            if selector.hovered:
                selector.show_hover_tooltip(mouse_pos)
        if selected_selector_ref is not None:
            for item in p1_items:
                if item.hovered:
                    item.class_item.update(mouse_pos)

        if start_triggered and selected_hero_class is not None:
            return selected_hero_class, list(equipped_items.item), selected_selector_ref

        pygame.display.update()
        clock.tick(FPS)


# ──────────────────────────────────────────────────────────────────────────────
#  SCREEN 3: IN-GAME COMBAT SCENE
# ──────────────────────────────────────────────────────────────────────────────
def campaign_game(level: int, hero_class, equipped_items_list, selector_ref=None):
    """
    Run a single campaign level attempt.
    Returns one of: 'retry', 'next_level', 'change_hero', 'back_to_levels'.
    """
    level_cfg = get_level_info(level)
    bg = getattr(Animate_BG, level_cfg['bg_attr'], Animate_BG.waterfall_bg)
    level_name = level_cfg['title']

    # Build fresh hero instance
    hero1 = hero_class(PLAYER_1, [])
    hero1.items = []
    for item_sel in equipped_items_list:
        try:
            hero1.items.append(copy.copy(item_sel.get_associated()))
        except Exception:
            pass
    hero1.apply_item_bonuses()

    # Bind hero globals cleanly (clear any leftover PvP heroes)
    main.hero1 = hero1
    main.hero2 = None
    if hasattr(main, 'hero3'):
        main.hero3 = None
    main.hero1_group = pygame.sprite.Group(hero1)
    main.hero2_group = pygame.sprite.Group()

    # Reset match/pause globals and hero cooldowns, then apply campaign spawn pos
    main.reset_all()
    hero1.x_pos = int(width * 0.25)
    hero1.y_pos = DEFAULT_Y_POS
    hero1.on_platform = None
    hero1.campaign_damage_mult = 1.0
    hero1.rect.midbottom = (int(hero1.x_pos), int(hero1.y_pos))
    hero1.update_hitbox()

    _clear_attacks()
    clear_platforms()
    load_platforms_from_list(build_level_platforms(level, width, DEFAULT_Y_POS))

    wm = WaveManager(level=level, hero=hero1, screen_width=width, ground_y=DEFAULT_Y_POS)
    hero1.enemy = [e for e in wm.enemy_group if not e.is_dead()]

    ground_rect = pygame.Rect(0, int(DEFAULT_Y_POS), width, height - int(DEFAULT_Y_POS))

    # Fonts
    timer_font = global_vars.get_font(26)
    banner_font = global_vars.get_font(22)
    overlay_title_font = global_vars.get_font(54)
    overlay_sub_font = global_vars.get_font(22)
    default_size = ((width * DEFAULT_HEIGHT) / (height * DEFAULT_WIDTH))

    # Overlay buttons
    pause_buttons = _build_overlay_buttons([
        ('resume', 'Resume'),
        ('retry', 'Retry'),
        ('back_to_levels', 'Levels'),
    ])
    victory_specs = []
    if level < MAX_CAMPAIGN_LEVEL:
        victory_specs.append(('next_level', 'Next Level'))
    victory_specs.extend([
        ('retry', 'Retry'),
        ('change_hero', 'Heroes'),
        ('back_to_levels', 'Levels'),
    ])
    victory_buttons = _build_overlay_buttons(victory_specs)
    defeat_buttons = _build_overlay_buttons([
        ('retry', 'Retry'),
        ('change_hero', 'Heroes'),
        ('back_to_levels', 'Levels'),
    ])

    paused = False
    start_time = pygame.time.get_ticks()
    paused_start_time = None
    total_paused_duration = 0
    final_elapsed_sec = None

    outcome = None            # None | 'victory' | 'defeat'
    hero_death_time = None
    DEFEAT_DELAY_MS = 750
    frozen_frame = None

    def _enter_pause(now_ms):
        nonlocal paused, paused_start_time, frozen_frame
        paused = True
        paused_start_time = now_ms
        global_vars.PAUSED = True
        global_vars.PAUSED_START = now_ms
        frozen_frame = screen.copy()

    def _exit_pause(now_ms):
        nonlocal paused, paused_start_time, total_paused_duration, frozen_frame, hero_death_time
        if paused_start_time is not None:
            dt = now_ms - paused_start_time
            total_paused_duration += dt
            wm.shift_timers(dt)
            shift_platform_timers(dt)
            _shift_attack_timers(dt)
            if global_vars.summon_display:
                from summon import SummonManager
                SummonManager.shift_timers(dt)
            if hero_death_time is not None:
                hero_death_time += dt
        paused = False
        paused_start_time = None
        global_vars.PAUSED = False
        global_vars.PAUSED_START = None
        global_vars.PAUSED_TOTAL_DURATION = total_paused_duration
        frozen_frame = None

    try:
        while True:
            global_vars.FRAME_COUNTER += 1
            now = pygame.time.get_ticks()
            mouse_pos = pygame.mouse.get_pos()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    if outcome is not None:
                        return 'back_to_levels'
                    if paused:
                        _exit_pause(now)
                    else:
                        _enter_pause(now)

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if outcome is not None:
                        active_btns = victory_buttons if outcome == 'victory' else defeat_buttons
                        for action, btn in active_btns:
                            if btn.is_clicked(event.pos):
                                return action
                    elif paused:
                        for action, btn in pause_buttons:
                            if btn.is_clicked(event.pos):
                                if action == 'resume':
                                    _exit_pause(now)
                                else:
                                    return action
                    else:
                        if campaign_ingame_button.is_clicked(event.pos):
                            _enter_pause(now)

            # Active gameplay frame
            if not paused and outcome is None:
                # 1. Background, top HUD backdrop, ground, and platforms
                bg.display(screen, speed=60)
                draw_black_screen(0.35, size=(0, 0, width, int(height * 0.165)))
                pygame.draw.rect(screen, (22, 22, 22), ground_rect)
                pygame.draw.line(screen, (55, 65, 60), (0, int(DEFAULT_Y_POS)), (width, int(DEFAULT_Y_POS)), 2)

                update_platforms()
                draw_platforms(screen)

                # 2. Sync hero enemy list before updating enemies & hero
                hero1.enemy = [e for e in wm.enemy_group if not e.is_dead()]

                # 3. Enemies: update AI/physics then draw sprites + mini HUD
                wm.update()
                wm.draw(screen)

                # 4. Hero: draw sprite then update (inputs, physics, platform landing, bars)
                main.hero1_group.draw(screen)
                main.hero1_group.update()

                # 4b. Active summons (no-op when empty)
                if global_vars.summon_display:
                    from summon import SummonManager
                    SummonManager.sync_enemy_lists([hero1] + list(wm.enemy_group))
                    SummonManager.update(screen)
                    SummonManager.draw(screen)

                # 5. Active attacks: update collisions/animations then draw on top of entities
                attack_display.update()
                attack_display.draw(screen)

                # 6. Hero profile icon, equipped items, HP/Mana icons, skill tooltips
                if selector_ref is not None:
                    selector_ref.draw_icon(center_pos=(75, 75), hero_sp=hero1.is_special_active())
                for i, it in enumerate(hero1.items):
                    it.draw_icon((150 + (50 * i), 100), small='smallest')
                screen.blit(main.hp_icon, main.hp_icon_p1_rect)
                screen.blit(main.mana_icon, main.mana_icon_p1_rect)
                hero1.show_skill_info(screen, mouse_pos)
                for it in hero1.items:
                    if getattr(it, 'ingame_rect', None) and it.ingame_rect.collidepoint(mouse_pos):
                        it.update(mouse_pos, anchor='topleft', include_live_cd=True)

                # 7. Pause button, Timer, Level Banner, and Wave HUD
                campaign_ingame_button.draw(screen, mouse_pos)

                if final_elapsed_sec is None:
                    elapsed_sec = (now - start_time - total_paused_duration) // 1000
                else:
                    elapsed_sec = final_elapsed_sec
                timer_surf = timer_font.render(f"[{_format_clock(elapsed_sec)}]", TEXT_ANTI_ALIASING, white)
                screen.blit(timer_surf, (width // 2 - timer_surf.get_width() // 2, 20))

                level_surf = banner_font.render(level_name, TEXT_ANTI_ALIASING, (255, 215, 100))
                screen.blit(level_surf, (width // 2 - level_surf.get_width() // 2, 54))

                wm.draw_hud(screen)

                # 8. Check win / loss transitions
                if wm.is_complete():
                    final_elapsed_sec = elapsed_sec
                    outcome = 'victory'
                    frozen_frame = screen.copy()
                elif hero1.is_dead():
                    if hero_death_time is None:
                        hero_death_time = now
                        final_elapsed_sec = elapsed_sec
                    elif now - hero_death_time >= DEFEAT_DELAY_MS:
                        outcome = 'defeat'
                        frozen_frame = screen.copy()

            elif paused and outcome is None:
                if frozen_frame is not None:
                    screen.blit(frozen_frame, (0, 0))
                draw_black_screen(0.62)
                create_bordered_title("PAUSED", overlay_title_font, default_size, int(height * 0.36))
                sub = overlay_sub_font.render(f"{level_name}  |  {wm.wave_label()}", TEXT_ANTI_ALIASING, (210, 215, 225))
                screen.blit(sub, sub.get_rect(center=(width // 2, int(height * 0.46))))
                for _, btn in pause_buttons:
                    btn.draw(screen, mouse_pos)

            else:
                # Victory or Defeat modal overlay
                if frozen_frame is not None:
                    screen.blit(frozen_frame, (0, 0))
                draw_black_screen(0.66)

                elapsed_display = _format_clock(final_elapsed_sec if final_elapsed_sec is not None else 0)
                if outcome == 'victory':
                    create_bordered_title("LEVEL COMPLETE!", overlay_title_font, default_size,
                                          int(height * 0.33), color=(110, 255, 130))
                    summary = f"{level_name}   |   Time: {elapsed_display}"
                    active_btns = victory_buttons
                else:
                    create_bordered_title("DEFEAT", overlay_title_font, default_size,
                                          int(height * 0.33), color=(255, 85, 85))
                    summary = f"Reached {wm.wave_label()}   |   Survived: {elapsed_display}"
                    active_btns = defeat_buttons

                sum_surf = overlay_sub_font.render(summary, TEXT_ANTI_ALIASING, gold if outcome == 'victory' else (225, 200, 200))
                screen.blit(sum_surf, sum_surf.get_rect(center=(width // 2, int(height * 0.45))))

                for _, btn in active_btns:
                    btn.draw(screen, mouse_pos)

            pygame.display.update()
            clock.tick(FPS)

    finally:
        wm.cleanup()
        _clear_attacks()
        if global_vars.summon_display:
            from summon import SummonManager
            SummonManager.clear()
        clear_platforms()
        global_vars.PAUSED = False
        global_vars.PAUSED_START = None
        global_vars.PAUSED_TOTAL_DURATION = 0
        hero1.on_platform = None
        hero1.campaign_damage_mult = 1.0


# ──────────────────────────────────────────────────────────────────────────────
#  ENTRY POINT
# ──────────────────────────────────────────────────────────────────────────────
def start_campaign():
    """
    Main entry point for Campaign mode called from gameloop.py.
    Manages Level Select -> Hero Select -> Gameplay (with Retry / Next Level).
    """
    while True:
        level_res = campaign_level_select()
        if level_res == 'back_to_menu':
            return 'back_to_menu'

        level = level_res

        while True:
            hero_res = campaign_hero_select(level)
            if hero_res == 'back_to_levels':
                break

            selected_hero_class, equipped_items, selector_ref = hero_res

            while True:
                game_res = campaign_game(level, selected_hero_class, equipped_items, selector_ref)
                if game_res == 'retry':
                    continue
                if game_res == 'next_level' and level < MAX_CAMPAIGN_LEVEL:
                    level += 1
                    continue
                if game_res == 'change_hero':
                    break
                # 'back_to_levels' or fallback
                level = None
                break

            if level is None:
                break
