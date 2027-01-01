import pygame
import re
from global_vars import get_font, screen, width, height, white, TEXT_ANTI_ALIASING
import math
import time
import global_vars
from path_helper import resource_path

def draw_black_screen(opacity, color=(0,0,0), size=(0, 0, width, height)):
    base_opacity = 255 * opacity
    rect = pygame.Rect(pygame.Rect(size[0], size[1], size[2], size[3]))
    overlay = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)

    # Fill it with the color + alpha
    overlay.fill((color[0],color[1],color[2], base_opacity))

    # Blit it on the target surface
    screen.blit(overlay, rect.topleft)

def create_title(text, font=None, scale=1, y_offset=100, color=white, angle=0, x_offset=width, x_real_offset=0, modify_xpos=False):
    title = pygame.transform.rotozoom(font.render(f'{text}', TEXT_ANTI_ALIASING, color), angle, scale)
    title_rect = title.get_rect(center = (x_offset / 2 + x_real_offset, y_offset))
    if modify_xpos is not False and modify_xpos is not None:
        title_rect.x = modify_xpos

    screen.blit(title, title_rect)

def create_bordered_title(text, font=None, scale=1, y_offset=100, color=white, angle=0, x_offset=width, x_real_offset=0, border_color=(20, 20, 30), border_thickness=2, modify_xpos=False):
    main_surf = font.render(str(text), TEXT_ANTI_ALIASING, color)
    border_surf = font.render(str(text), TEXT_ANTI_ALIASING, border_color)
    
    main_title = pygame.transform.rotozoom(main_surf, angle, scale)
    border_title = pygame.transform.rotozoom(border_surf, angle, scale)
    
    title_rect = main_title.get_rect(center=(x_offset / 2 + x_real_offset, y_offset))
    if modify_xpos is not False and modify_xpos is not None:
        title_rect.x = modify_xpos
    
    offsets = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)]
    for dx, dy in offsets:
        screen.blit(border_title, (title_rect.x + dx * border_thickness, title_rect.y + dy * border_thickness))
    
    screen.blit(main_title, title_rect)

def create_timed_title(text, start_time, duration=1000, font=None, scale=1, y_offset=100, color=white, angle=0, x_offset=width, x_real_offset=0):
    current_time = pygame.time.get_ticks()

    if current_time - start_time < duration:
        title = pygame.transform.rotozoom(font.render(f'{text}', TEXT_ANTI_ALIASING, color), angle, scale)
        title_rect = title.get_rect(center = (x_offset / 2 + x_real_offset, y_offset))
        screen.blit(title, title_rect)
    else:
        return None
    
        
class ImageButton:
    """Clickable image button with optional text label, hover bounce, and exact pixel sizing.

    Prefer `custom_size=(width, height)` for explicit dimensions (`fku` / `scale_val` are
    kept as backwards-compatible aliases for legacy callers).
    """

    def __init__(self, image_path, pos, scale, text, font_path, font_size, text_color, move_y=0, hover_move=2, fku=False, scale_val=(0,0), alpha=(1,1), text_anti_alias=True, y_margin=0, pixel_scale=False, custom_size=None):
        # Load and scale the image
        self.hover_pos = pos
        
        self.hover_move = hover_move
        self.fku = fku
        self.scale_val = scale_val
        self.custom_size = custom_size
        self.alpha = alpha

        if isinstance(image_path, pygame.Surface):
            loaded = image_path.copy()
        else:
            loaded = pygame.image.load(image_path).convert_alpha()

        target_size = custom_size
        if target_size is None and self.fku and self.scale_val and self.scale_val[0] > 0 and self.scale_val[1] > 0:
            target_size = self.scale_val

        if target_size and target_size[0] > 0 and target_size[1] > 0:
            self.original_image = pygame.transform.scale(loaded, (int(target_size[0]), int(target_size[1])))
        else:
            self.original_image = loaded

        if pixel_scale:
            if scale != 1:
                w, h = self.original_image.get_size()
                self.image = pygame.transform.scale(
                    self.original_image,
                    (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                )
            else:
                self.image = self.original_image.copy()
        else:
            self.image = pygame.transform.rotozoom(self.original_image, 0, scale)

        self.image.set_alpha(int(self.alpha[0] * 255))
        self.rect = self.image.get_rect(center=pos)
        self.button_height = self.rect.height
        self.height_from_B = self.button_height  # Backwards-compatible alias for ModalObject
        self.text_anti_alias = text_anti_alias
    
        
        
        
        
        # Text
        self.text = text 
        self.font = get_font(int(font_size*7.142857142857143), font_path) # Font size = 100
        self.text_color = text_color

        text_surf = self.font.render(self.text, self.text_anti_alias, self.text_color)
        text_surf.set_alpha(int(self.alpha[1] * 255))

        self.text_surf = pygame.transform.rotozoom(text_surf, 0, 0.2)
        # self.text_surf = text_surf
        self.text_rect = self.text_surf.get_rect(center=self.rect.center)
        
        self.y_margin =  y_margin
        
    def draw(self, screen, mouse_pos):
        if self.rect.collidepoint(mouse_pos):
            self.rect.centery = self.hover_pos[1] + self.hover_move 
            self.text_rect.centery = self.hover_pos[1] + self.hover_move
        else:
            self.rect.centery = self.hover_pos[1]
            self.text_rect.centery = self.hover_pos[1]
        
        # Draw the image and text
        screen.blit(self.image, self.rect)
        screen.blit(self.text_surf, self.text_rect)



    def set_position(self, center): # this is the original position 
        dx = center[0] - self.rect.centerx 
        dy = center[1] - self.rect.centery - self.y_margin

        #----------


        self.rect.move_ip(dx, dy)
        self.hover_pos = (center[0], center[1] + self.y_margin)
        # self.text_rect.move_ip(dx, dy)
        #----------

        
        # print(dx, dy)

        self.rect.center = center

        self.hover_pos = (center)
        # self.hover_pos[1] += dy

        self.text_rect.x += dx
        self.text_rect.y += dy



    # Input below can only be checked at pygame.event.MOUSEBUTTON... or any input involving event
    def is_clicked(self, mouse_pos):
        # Check if button is clicked
        if self.rect.collidepoint(mouse_pos):
            return True
        return False
    
    # self.rect.colliderect()
    def is_hovered(self, mouse_pos):
        # Check if button is hovered
        if self.rect.collidepoint(mouse_pos):
            return True
        return False
    

    def animate(self,screen, keyframe):
        self.rect = self.image.get_rect(center=keyframe)
        screen.blit(self.image, self.rect)

        screen.blit(self.text_surf, self.text_rect)



# class Button:
#     def __init__(self, image_path:str, position:tuple[int, int], image_size:int, text:str, font_path:str, text_size:int, text_color:str):
#         self.image = pygame.transform.rotozoom(pygame.image.load(image_path).convert_alpha(), 0, image_size)
#         self.image_rect = self.image.get_rect(center = position)
        
#         font_size = int(text_size*7.142857142857143)
        
#         self.font = get_font(font_size, font_path)

#         # not scaled (font already scaled)
#         text_surf = self.font.render(self.text, self.text_anti_alias, self.text_color)
#         text_scale = 0.2
#         # scaled again
#         self.text_surf = pygame.transform.rotozoom(text_surf, 0, text_scale)
    

    
class ImageInfo:
    def __init__(self, image_path, pos, scale, text, text1, text2, font_path, font_size, text_color, move_y=0, hover_move=2):
        # Load and scale the image
        self.original_image = pygame.image.load(image_path).convert_alpha()
        self.image = pygame.transform.rotozoom(self.original_image, 0, scale)
        self.rect = self.image.get_rect(center=pos)

        self.hover_pos = pos
        self.hover_move = hover_move
        
        # Text
        self.text = text
        self.text1 = text1
        self.text2 = text2

        self.font = pygame.font.Font(font_path, int(font_size*7.142857142857143)) # Font size = 100
        self.text_color = text_color

        self.text_surf = pygame.transform.rotozoom(self.font.render(self.text, self.text_anti_alias, self.text_color), 0, 0.2)
        self.text_rect = self.text_surf.get_rect(center=self.rect.center)
        
        self.text_surf1 = pygame.transform.rotozoom(self.font.render(self.text1, self.text_anti_alias, self.text_color), 0, 0.2)
        self.text_rect1 = self.text_surf.get_rect(center=(self.rect.centerx, self.rect.centery + 50))

        self.text_surf2 = pygame.transform.rotozoom(self.font.render(self.text2, self.text_anti_alias, self.text_color), 0, 0.2)
        self.text_rect2 = self.text_surf.get_rect(center=(self.rect.centerx, self.rect.centery + 100))

    def draw(self, screen, mouse_pos):
        if self.rect.collidepoint(mouse_pos):
            self.rect.centery = self.hover_pos[1] + self.hover_move 
            self.text_rect.centery = self.hover_pos[1] + self.hover_move
        else:
            self.rect.centery = self.hover_pos[1]
            self.text_rect.centery = self.hover_pos[1]
        
        # Draw the image and text
        screen.blit(self.image, self.rect)


        screen.blit(self.text_surf, self.text_rect)
        screen.blit(self.text_surf1, self.text_rect1)
        screen.blit(self.text_surf2, self.text_rect2)

    


    def is_clicked(self, mouse_pos):
        # Check if button is clicked
        if self.rect.collidepoint(mouse_pos):
            return True
        return False




class RectButton:
    def __init__(self, x:int, y:int, font:str, font_size:int, color:str, text:str, width:int=40, height:int=40, height_position:int=40):
        self.rect = pygame.Rect(x, y, width, height)
        self.font = pygame.font.Font(font, font_size)
        self.color = color
        self.text = text
        self.height_position = height_position
        self.rect_color = self.color
        self.x = x
        self.y = y
        self.width = width
        self.height_from_B = height + height_position
        self.height = height

        self.button_clicked = False
        self.button_hovered = False

        self.done_clicking = False
        self.enabled = False
    

        

    def set_position(self, pos: tuple):
        self.rect = pygame.Rect(pos[0] - self.width/2, pos[1], self.width, self.height)



    def draw(self, screen:pygame.Surface, text_anti_alias):
        pygame.draw.rect(screen, self.rect_color, self.rect)
        self.text_surf = self.font.render(self.text, text_anti_alias, 'white')
        self.text_rect = self.text_surf.get_rect(center=(self.rect.centerx, self.rect.centery-self.height_position))
        screen.blit(self.text_surf, self.text_rect)
        # pygame.draw.rect(screen, self.rect_color, self.rect)

    def is_clicked(self, mouse_pos): #only detects if the mouse is in the rect
        if self.rect.collidepoint(mouse_pos):
            return True
        return False
    
    def is_switched(self, value=True , switch=True):
        if value and switch:
            self.enabled = not self.enabled
        if not switch:
            self.enabled = value
            # print(self.enabled)
        return self.enabled


        return self.enabled
    def is_hovered(self, mouse_pos):
        if self.rect.collidepoint(mouse_pos):
            return True
        return False
    def toggle(self, variable):
        return not variable
    
    def change_color(self, default=False, hovered=False, active=False, active_hovered=False):
        if active_hovered: # 200
            self.rect_color = (self.color[0]/1.275, self.color[1]/1.275, self.color[2]/1.275)

        elif active: # 150  
            self.rect_color = (self.color[0]/1.7, self.color[1]/1.7, self.color[2]/1.7)
        elif hovered: # 75
            self.rect_color = (self.color[0]/3.4, self.color[1]/3.4, self.color[2]/3.4)

        elif default:
            self.rect_color = (30,30,30)


     
    def update(self, mouse_pos, variable):
        if self.is_hovered(mouse_pos) and variable:
            self.change_color(active_hovered=True)
   

        elif variable:
            self.change_color(active=True)
  
        elif self.is_hovered(mouse_pos):
            self.change_color(hovered=True)

        else:
            self.change_color(default=True)

        

        # print(default, hovered, active, active_hovered)
    # def associate_value(self):
    #     return self.variable
    # def mouse_pressed(self, mouse_pos, pressed):
    #     return True if pressed else False

    # def update(self, screen:pygame.Surface, text_anti_alias, text, activate, variable=None, lambda_func=None):
    #     self.text = self.font.render(text, text_anti_alias, 'white')
        # for event in pygame.event.get():
        #     if event.type == pygame.MOUSEBUTTONDOWN:
        #         if button_hovered:
        #             self.button_clicked = not self.button_clicked

        # keys = pygame.key.get_pressed()
        # mouse_pos = pygame.mouse.get_pos()
        # mouse_press = pygame.mouse.get_pressed()
        # key_press = pygame.key.get_pressed()
        # button_hovered = self.rect.collidepoint(mouse_pos)
        # for event in event_handler:

        #     if event.type == pygame.MOUSEBUTTONDOWN:
        #         if button_hovered:
        #             self.button_clicked = not self.button_clicked
                # self.do














import global_vars as g





class ModalObject:
    """
    Clickable selector for heroes, items, or maps with smooth movement on select.
    """
    # Default sizes
    PROFILE_SIZE = (75, 75)        # Heroes
    INGAME_SIZE = (50, 50)          # Items (your old size)
    DECOR_SIZE_LARGE = (85, 85)
    DECOR_OFFSET_LARGE = (42, 42)
    DECOR_SIZE_SMALL = (60, 60)
    DECOR_OFFSET_SMALL = (30,30)
    DECOR_SIZE_SMALLEST = (30, 30)

    DESELECT_Y_OFFSET = -45

    def __init__(self, center_pos, size:tuple=(120,120),  inputobject:list=[], buttons:list=[], button_gap = 0.2, button_bottom_gap = 0.2, Title = "", description = " ", opacity = 1):
        self.opacity = opacity
        self.size = size
        profile_size = size
        decor_offset = [12, 12]
        self.description = description

        self.profile_rect = pygame.Rect(*center_pos, *profile_size)
        self.profile_rect.center = center_pos

        self.decor_rect = pygame.Rect(
            self.profile_rect.centerx - decor_offset[0],
            self.profile_rect.centery - decor_offset[1],
            *size
        )

        self.button_gap = button_gap
        self.button_bottom_gap = size[1] * button_bottom_gap
        self.hovered = False

        self.original_pos = center_pos
        self.target_pos = center_pos
        self.move_speed = 0.1
        self.is_open = False
        self.selected = False

        self.disable_action = False

        # === NEW FLAGS FOR RELIABLE BEHAVIOUR ===
        self.closing = False
        self.confirmed = False          # button2 was clicked (register/assign key)
        self.move_back_variable = False
        self.can_move_back = True
        # =======================================

        self.highlight_offset = (0, -50)
        if len(buttons) > 1:
            self.button1 = buttons[0]
            self.button2 = buttons[1]
            
        self.inputobject = inputobject

        self.shake_count = 0
        self.shake_dir = False
        self.title = Title

    def open_modal(self):
        """Move modal to center with animation
        
        sets self.selected to True as set_position() is called with argument selectedval=True"""
        self.is_open = True
        self.closing = False
        self.confirmed = False
        self.move_speed = 0.04
        self.set_position((width // 2, height // 2), instant=False, selectedval=True)

    def close_modal(self):
        """Start smooth exit animation
        
        sets self.selected to False as set_position() is called with argument selectedval=True"""
        self.closing = True
        self.move_speed = 0.04
        self.set_position(self.original_pos, instant=False, selectedval=False)

    def shake_enable(self):
        gap = 0.1 if self.shake_dir else -0.1
        self.target_pos = (self.target_pos[0] * (1 + gap), self.target_pos[1])
        self.shake_dir = not self.shake_dir

    def shake(self, times):
        self.move_speed = 0.5
        self.shake_count = times
        self.shake_enable()
    
    def set_position(self, new_center, instant=False, selectedval:bool = False):
        self.selected = selectedval
        if instant:
            self.target_pos = new_center
            self._apply_position(new_center)
        else:
            self.target_pos = new_center

    def _apply_position(self, center):
        dx = center[0] - self.profile_rect.centerx
        dy = center[1] - self.profile_rect.centery

        self.profile_rect.center = center
        self.decor_rect.move_ip(dx, dy)
        
        button_gap_width = self.size[0] * self.button_gap / 2
        button_y = center[1] + self.size[1]/2 - self.button_bottom_gap
        
        self.button1.set_position((center[0] * (1-(self.button_gap/2)), (center[1] + self.size[1]/2 - self.button1.height_from_B) - self.button_bottom_gap))
        self.button2.set_position((center[0] * (1+(self.button_gap/2)), (center[1] + self.size[1]/2 - self.button1.height_from_B) - self.button_bottom_gap))
        
        input_y_offset = -30 if len(self.inputobject) > 0 else 0
        for num, i in enumerate(self.inputobject):
                i.set_position((center[0], center[1] + input_y_offset + 80 * num))

    @property
    def is_active(self):
        """Use this in gameloop.py to know when to draw the dark overlay"""
        return self.is_open or self.closing

    def update(self, mouse_pos, mouse_pressed, other_selectors, max_selected=g.MAX_ITEM):
        # Smooth movement
        if self.profile_rect.center != self.target_pos:
            current = [float(self.profile_rect.centerx), float(self.profile_rect.centery)]
            dx = self.target_pos[0] - current[0]
            dy = self.target_pos[1] - current[1]

            if abs(dx) <= 2 and abs(dy) <= 2:
                self.disable_action = self.selected
                self._apply_position(self.target_pos)

                if self.closing:
                    self.is_open = False
                    self.selected = False
                    self.closing = False
                    self.confirmed = False   # reset for next use

                if self.shake_count:
                    self.shake_count -= 1
                    self.shake_enable()
            else:
                if abs(dx) > 10:
                    current[0] += (dx * self.move_speed)
                else:
                    current[0] += (dx * 0.3)
                if abs(dy) > 10:
                    current[1] += (dy * self.move_speed)
                else:
                    current[1] += (dy * 0.3)
                self._apply_position((round(current[0]), round(current[1])))

        # Drawing
        self.draw()

        for i in self.inputobject:
            i.draw(screen, g.TEXT_ANTI_ALIASING)
        
        self.button1.draw(g.screen, mouse_pos)
        self.button2.draw(g.screen, mouse_pos)
        
        create_title(self.title, g.get_font(60), 1, self.profile_rect.centery - (height * 0.2), angle=0, x_offset=self.profile_rect.centerx * 2)
        create_title(self.description, g.get_font(60), 0.8, self.profile_rect.centery, angle=0, x_offset=self.profile_rect.centerx * 2)

        # Button handling
        if mouse_pressed[0] and self.button1.is_clicked(mouse_pos):
            self.close_modal()                    # Cancel always closes immediately

        if mouse_pressed[0] and self.button2.is_clicked(mouse_pos):
            self.move_back_variable = True
            self.can_move_back = False
            self.selected = False
            self.confirmed = True                 # Signal to gameloop.py - DO NOT close here

    def draw(self):
        color = g.gold if self.selected else g.white if self.hovered else g.black
        overlay = pygame.Surface(self.profile_rect.size, pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 255 * self.opacity))
        g.screen.blit(overlay, self.profile_rect.topleft)

    def draw_icon(self, center_pos, small=False, hero_sp=False):
        # unchanged from your original code
        profile = self.ingame_profile if small else self.profile
        size = self.INGAME_SIZE if small else self.PROFILE_SIZE
        offset = self.DECOR_OFFSET_SMALL if small else self.DECOR_OFFSET_LARGE
        border = self.DECOR_SIZE_SMALL if small else self.DECOR_SIZE_LARGE
        if small == 'smallest':
            offset = (15, 15)
            border = self.DECOR_SIZE_SMALLEST

        if hero_sp:
            color = g.gold
        elif hero_sp == 'item':
            color = g.cyan2
        else:
            color = g.black

        rect = profile.get_rect(center=center_pos)
        decor = pygame.Rect(rect.centerx - offset[0], rect.centery - offset[1], border[0], border[1])
        pygame.draw.rect(g.screen, color, decor)
        g.screen.blit(profile, rect)

        if hasattr(self.class_item, 'cooldown') and self.class_item.cooldown > 0 and not g.PAUSED:
            current_time = pygame.time.get_ticks() / 1000 - g.PAUSED_TOTAL_DURATION / 1000
            remaining = self.class_item.cooldown - (current_time - self.class_item.last_used)
            if remaining > 0:
                font = g.get_font(15)
                text = font.render(f"{math.ceil(remaining)}", True, g.red)
                g.screen.blit(text, (center_pos[0] - text.get_width()//2, center_pos[1] - 30))
            else:
                font = g.get_font(15)
                text = font.render("ready", True, g.green)
                g.screen.blit(text, (center_pos[0] - text.get_width()//2, center_pos[1] - 30))

    def is_selected(self):
        return self.selected

    def get_associated(self):
        return self.class_item

    # def show_hover_tooltip(self, position):
    #     """Display hero info tooltip on hover (if applicable)."""
    #     if (self.hovered and
    #         isinstance(self.class_item, type) and
    #         issubclass(self.class_item, g.Player)):
    #         hero_name = self.class_item.__name__.replace("_", " ")
    #         if hero_name in g.HERO_INFO:
                # info_bubble = ImageBro(
                #     image_path=text_box_img,
                #     pos=position,
                #     scale=2,
                #     text=f"{hero_name}, {HERO_INFO[hero_name]}",
                #     font_path=global_vars.FONT_PATH,
                #     font_size=font_size * 1.05,
                #     text_color='white',
                #     fku=True,
                #     scale_val=(150, 230),
                #     hover_move=0,
                #     player_info=True
                # )
                # info_bubble = ImageBro(
                #     image_path=g.text_box_img,
                #     pos=position,
                #     text=f"{hero_name}, {HERO_INFO[hero_name]}",
                #     font_path=g.FONT_PATH,
                #     font_size=g.font_size * 1.05,
                #     text_color='white',
                #     player_info=True,
                #     text_scale=1.3,  # Full size
                #     anchor='bottomright'
                # )
                # info_bubble.drawing_info(g.screen)






# forest_ranger_basic_skill = DisplaySkillInfo(
#     image_path=text_box_img,
#     pos=mouse_pos,  # Will be updated based on skill icon position
#     skill_name=self.skill_name,
#     skill_icon_path=self.skill_img,
#     stats=self.skill_stats,
#     info_text=self.skill_desc,
#     font_path=global_vars.FONT_PATH,
#     font_size=12,
#     anchor='midbottom'
# )







class DisplaySkillInfo:
    """
    Enhanced skill info display with icon, name, stats, and description.
    Shows custom formatted information when hovering over skill icons in game.

    Args:
        image_path: Path to background image
        pos: (x, y) position tuple
        skill_name: Name of the skill (displayed in larger font)
        skill_icon_path: Optional path to skill icon (displayed 75% smaller)
        stats: Optional dict of {stat_name: (value, color)} for stats display
               Colors: 'red', 'white', 'cyan', 'green' (default: 'red')
        info_text: Optional info description text with @ as manual line breaker
        font_path: Path to font file
        font_size: Base font size
        text_color: Default text color (default: 'white')
        padding: (pad_x, pad_y) tuple (default: (20, 20))
        min_size: Minimum (width, height) (default: (150, 100))
        anchor: Position anchor like 'topleft', 'topright' (default: 'topleft')
        fixed_size: Optional (width, height) for manual sizing
        text_scale: Font size multiplier (default: 1.0)
    """
    
    # Color palette
    COLOR_MAP = {
        'red': (220, 50, 50), # damage
        'white': (205, 205, 205), # neutral
        'cyan': (0, 255, 255), # mana 
        'green': (100, 200, 100), #heal
        'blueviolet': (138,43,226), # level 1
        'magenta': (255,0,255), # level 2   
        'orange': (255,165,0), # level 3
        'maize': (251,236,93), # mana refund
        'ruby': (224, 17, 95), # level 4
        'gold': (255, 215, 0),
        'yellow': (255, 230, 80),
        'gray': (160, 160, 160),
        'light_magenta': (224, 102, 255),
        'electric_cyan': (0, 229, 255),
        'magic_blue': (90, 195, 255),
        'light_crimson': (255, 105, 120),
        'forge_up': (115, 255, 165),
        'forge_gold': (255, 224, 96),
        'forge_cyan': (95, 245, 255),
    }

    _RICH_TEXT_RE = re.compile(r"\{\{([a-zA-Z0-9_]+)\|([^}]*)\}\}")
    _FORGE_TITLE_RE = re.compile(r"^(.*?)(\s+\+\d+)$")

    _BG_CACHE = {}
    _ICON_CACHE = {}
    
    def __init__(self, image_path, pos, skill_name, font_path=None, font_size=16, 
                 skill_icon_path=None, stats=None, info_text=None, note_text=None,
                 text_color='white', padding=(20, 20), min_size=(150, 100), 
                 anchor='topleft', fixed_size=None, text_scale=1.0, columns=1,
                 stat_font_bump=0, item_stat_rows=None, item_section_title="Item Stats"):
        """
        Initialize enhanced skill info display.
        """
        if isinstance(image_path, pygame.Surface):
            self.original_bg = image_path
        else:
            cached_bg = DisplaySkillInfo._BG_CACHE.get(image_path)
            if cached_bg is None:
                try:
                    cached_bg = pygame.image.load(image_path).convert_alpha()
                except Exception:
                    cached_bg = pygame.image.load(resource_path(image_path)).convert_alpha()
                DisplaySkillInfo._BG_CACHE[image_path] = cached_bg
            self.original_bg = cached_bg
        self.padding = padding
        self.anchor = anchor
        self.pos = pos
        self.columns = max(1, columns)  # Ensure at least 1 column
        
        # Font setup (title larger, base for description, small for Type, stat optionally bumped +1/+2px)
        self.base_font_size = int(font_size * text_scale)
        small_sz = int(self.base_font_size * 0.92) if font_path else int(self.base_font_size * 0.9)
        stat_sz = small_sz + int(stat_font_bump or 0)
        self.font = global_vars.get_font(self.base_font_size, font_path) if font_path else global_vars.get_font(self.base_font_size)
        self.font_large = global_vars.get_font(int(self.base_font_size * 1.4), font_path) if font_path else global_vars.get_font(int(self.base_font_size * 1.5))
        self.font_small = global_vars.get_font(small_sz, font_path) if font_path else global_vars.get_font(small_sz)
        self.font_stat = global_vars.get_font(stat_sz, font_path) if font_path else global_vars.get_font(stat_sz)
        self.text_color = self._parse_color(text_color)
        
        # Load and process skill icon
        self.skill_icon = None
        self.icon_scaled = None
        if skill_icon_path:
            try:
                if isinstance(skill_icon_path, pygame.Surface):
                    self.skill_icon = skill_icon_path
                else:
                    cached_icon = DisplaySkillInfo._ICON_CACHE.get(skill_icon_path)
                    if cached_icon is None:
                        try:
                            cached_icon = pygame.image.load(skill_icon_path).convert_alpha()
                        except Exception:
                            cached_icon = pygame.image.load(resource_path(skill_icon_path)).convert_alpha()
                        DisplaySkillInfo._ICON_CACHE[skill_icon_path] = cached_icon
                    self.skill_icon = cached_icon
                icon_size = (75, 75)
                self.icon_scaled = pygame.transform.smoothscale(self.skill_icon, icon_size)
            except Exception as exc:
                print('DisplaySkillInfo icon load error:', exc)
                self.skill_icon = None
                self.icon_scaled = None

        # Title + icon row (highlight trailing forge rank '+N' in forge_gold)
        self.title_surface = None
        if skill_name:
            m_title = self._FORGE_TITLE_RE.match(skill_name)
            if m_title:
                base_s = self.font_large.render(m_title.group(1), global_vars.TEXT_ANTI_ALIASING, self.text_color)
                rank_s = self.font_large.render(m_title.group(2), global_vars.TEXT_ANTI_ALIASING, self._parse_color('forge_gold'))
                th = max(base_s.get_height(), rank_s.get_height())
                self.title_surface = pygame.Surface((base_s.get_width() + rank_s.get_width(), max(1, th)), pygame.SRCALPHA)
                self.title_surface.blit(base_s, (0, (th - base_s.get_height()) // 2))
                self.title_surface.blit(rank_s, (base_s.get_width(), (th - rank_s.get_height()) // 2))
            else:
                self.title_surface = self.font_large.render(skill_name, global_vars.TEXT_ANTI_ALIASING, self.text_color)
        self.max_content_width = 0
        self.total_content_height = 0

        icon_w, icon_h = (0, 0)
        if self.icon_scaled:
            icon_w, icon_h = self.icon_scaled.get_size()

        title_w = self.title_surface.get_width() if self.title_surface else 0
        title_h = self.title_surface.get_height() if self.title_surface else 0

        self.first_row_height = max(icon_h, title_h)
        self.first_row_width = (icon_w + 10 + title_w) if self.icon_scaled and self.title_surface else max(icon_w, title_w)

        self.max_content_width = self.first_row_width
        self.total_content_height = self.first_row_height

        # Stats list (organized by columns)
        self.stat_surfaces = []
        self.stat_columns = []  # List of columns, each column is a list of stat rows
        
        if stats and isinstance(stats, dict):
            # Create stat surfaces
            all_stats = []
            for stat_name, stat_data in stats.items():
                row_font = self.font_small if stat_name == "Type" else self.font_stat
                stat_name_surf = row_font.render(f"{stat_name}: ", global_vars.TEXT_ANTI_ALIASING, self.text_color)
                # Support multi-colored value segments: {'Damage Barrier': [('30', 'gold'), ('15', 'magic_blue'), ...]}
                if (
                    isinstance(stat_data, (list, tuple))
                    and stat_data
                    and all(isinstance(seg, (list, tuple)) and len(seg) == 2 for seg in stat_data)
                ):
                    seg_surfs = [
                        row_font.render(str(seg_txt), global_vars.TEXT_ANTI_ALIASING, self._parse_color(seg_col))
                        for seg_txt, seg_col in stat_data
                    ]
                    sep_w = 8
                    total_w = sum(s.get_width() for s in seg_surfs) + sep_w * max(0, len(seg_surfs) - 1)
                    total_h = max((s.get_height() for s in seg_surfs), default=stat_name_surf.get_height())
                    stat_value_surf = pygame.Surface((max(1, total_w), max(1, total_h)), pygame.SRCALPHA)
                    sx = 0
                    for s in seg_surfs:
                        stat_value_surf.blit(s, (sx, (total_h - s.get_height()) // 2))
                        sx += s.get_width() + sep_w
                else:
                    if isinstance(stat_data, (tuple, list)):
                        stat_value, stat_color = stat_data
                    else:
                        stat_value = stat_data
                        stat_color = 'red'
                    color = self._parse_color(stat_color)
                    stat_value_surf = row_font.render(str(stat_value), global_vars.TEXT_ANTI_ALIASING, color)
                all_stats.append((stat_name_surf, stat_value_surf))
            
            # Distribute stats into columns
            if self.columns > 1:
                stats_per_col = (len(all_stats) + self.columns - 1) // self.columns
                for col_idx in range(self.columns):
                    start_idx = col_idx * stats_per_col
                    end_idx = start_idx + stats_per_col
                    self.stat_columns.append(all_stats[start_idx:end_idx])
            else:
                self.stat_columns = [all_stats]
            
            self.stat_surfaces = all_stats
            
            # Calculate dimensions for multi-column layout
            col_widths = []
            col_heights = []
            for col in self.stat_columns:
                col_width = 0
                col_height = 0
                for stat_name_surf, stat_value_surf in col:
                    row_width = stat_name_surf.get_width() + stat_value_surf.get_width()
                    col_width = max(col_width, row_width)
                    col_height += stat_name_surf.get_height() + 3
                col_widths.append(col_width)
                col_heights.append(col_height if col_height > 0 else 0)
            
            # Total width is sum of column widths (with spacing between columns)
            if col_widths:
                col_spacing = 20
                self.max_content_width = max(self.max_content_width, sum(col_widths) + (len(col_widths) - 1) * col_spacing)
                # Total height is the max height among columns
                self.total_content_height += (max(col_heights) + 10) if col_heights else 0

        # Middle section: Item Stats rows (optional list of (icon_surf, label, value, color))
        self.item_section_header = None
        self.item_stat_surfaces = []
        if item_stat_rows:
            self.item_section_header = self.font_stat.render(
                str(item_section_title), global_vars.TEXT_ANTI_ALIASING, self._parse_color('gold')
            )
            self.max_content_width = max(self.max_content_width, self.item_section_header.get_width())
            self.total_content_height += 12 + self.item_section_header.get_height() + 4
            icon_dim = max(12, self.font_stat.get_height())
            for row in item_stat_rows:
                icon_src, r_label, r_val, r_col = row
                mini_icon = None
                if icon_src is not None:
                    try:
                        mini_icon = pygame.transform.smoothscale(icon_src, (icon_dim, icon_dim))
                    except Exception:
                        mini_icon = None
                lbl_surf = self.font_stat.render(f"{r_label}: ", global_vars.TEXT_ANTI_ALIASING, self.text_color)
                val_surf = self.font_stat.render(str(r_val), global_vars.TEXT_ANTI_ALIASING, self._parse_color(r_col))
                row_w = (icon_dim + 6 if mini_icon is not None else 0) + lbl_surf.get_width() + val_surf.get_width()
                row_h = max(icon_dim if mini_icon is not None else 0, lbl_surf.get_height(), val_surf.get_height())
                self.item_stat_surfaces.append((mini_icon, lbl_surf, val_surf, row_h))
                self.max_content_width = max(self.max_content_width, row_w)
                self.total_content_height += row_h + 4

        # Info text (main description)
        self.info_lines = []
        if info_text and isinstance(info_text, str):
            raw_lines = [line.strip() for line in info_text.split('@')]
            while raw_lines and not raw_lines[0]:
                raw_lines.pop(0)
            while raw_lines and not raw_lines[-1]:
                raw_lines.pop()
            for line in raw_lines:
                if not line:
                    self.info_lines.append(None)
                    self.total_content_height += 8
                else:
                    info_surf = self._render_rich_line(line, self.font)
                    self.info_lines.append(info_surf)
                    self.max_content_width = max(self.max_content_width, info_surf.get_width())
                    self.total_content_height += info_surf.get_height() + 5

        # Secondary mechanic note lines (dim low-opacity white text on new line)
        self.note_lines = []
        if note_text and isinstance(note_text, str):
            raw_notes = [line.strip() for line in note_text.split('@')]
            while raw_notes and not raw_notes[0]:
                raw_notes.pop(0)
            while raw_notes and not raw_notes[-1]:
                raw_notes.pop()
            for line in raw_notes:
                if not line:
                    self.note_lines.append(None)
                    self.total_content_height += 6
                else:
                    note_surf = self._render_rich_line(line, self.font_small, base_color=(255, 255, 255))
                    note_surf = note_surf.convert_alpha()
                    note_surf.fill((255, 255, 255, 145), special_flags=pygame.BLEND_RGBA_MULT)
                    self.note_lines.append(note_surf)
                    self.max_content_width = max(self.max_content_width, note_surf.get_width())
                    self.total_content_height += note_surf.get_height() + 3

        # gap between sections
        if (self.stat_surfaces or self.item_stat_surfaces) and (self.info_lines or self.note_lines):
            self.total_content_height += 10
        if self.info_lines and self.note_lines:
            self.total_content_height += 6
        
        # Calculate background size
        if fixed_size:
            final_w, final_h = fixed_size
        else:
            needed_w = self.max_content_width + padding[0] * 2
            needed_h = self.total_content_height + padding[1] * 2

            final_w = max(needed_w, min_size[0])
            final_h = max(needed_h, min_size[1])

        self.background = pygame.transform.smoothscale(self.original_bg, (int(final_w), int(final_h*1.09)))

        # Position
        self.rect = self.background.get_rect()
        self.set_pos(pos, anchor)
    
    def set_pos(self, pos, anchor=None):
        """Reposition cached tooltip without rebuilding surfaces."""
        if anchor is not None:
            self.anchor = anchor
        self.pos = pos
        setattr(self.rect, self.anchor, pos)
        self.rect.clamp_ip(screen.get_rect())

    def _render_rich_line(self, line: str, font, base_color=None) -> pygame.Surface:
        """Render optional inline `{{color_key|text}}` highlights smoothly inside a line."""
        default_col = self.text_color if base_color is None else base_color
        if "{{" not in line:
            return font.render(line, global_vars.TEXT_ANTI_ALIASING, default_col)
        segments = []
        pos = 0
        for m in self._RICH_TEXT_RE.finditer(line):
            if m.start() > pos:
                segments.append((line[pos:m.start()], default_col))
            segments.append((m.group(2), self._parse_color(m.group(1))))
            pos = m.end()
        if pos < len(line):
            segments.append((line[pos:], default_col))
        if not segments:
            return font.render(line, global_vars.TEXT_ANTI_ALIASING, default_col)
        surfs = [font.render(txt, global_vars.TEXT_ANTI_ALIASING, col) for txt, col in segments if txt]
        if not surfs:
            return font.render("", global_vars.TEXT_ANTI_ALIASING, default_col)
        total_w = sum(s.get_width() for s in surfs)
        max_h = max(s.get_height() for s in surfs)
        out = pygame.Surface((max(1, total_w), max(1, max_h)), pygame.SRCALPHA)
        x = 0
        for s in surfs:
            out.blit(s, (x, (max_h - s.get_height()) // 2))
            x += s.get_width()
        return out

    def _parse_color(self, color):
        """Convert color name or tuple to RGB tuple."""
        if isinstance(color, str):
            return self.COLOR_MAP.get(color.lower(), (255, 255, 255))
        return color
    
    def drawing_info(self, screen):
        """Draw the skill info box with icon + title row, then stats/info below."""
        screen.blit(self.background, self.rect)

        y = self.rect.top + self.padding[1]
        x_base = self.rect.left + self.padding[0]

        # 1) First row: icon + title
        x = x_base
        if self.icon_scaled:
            icon_y = y + (self.first_row_height - self.icon_scaled.get_height()) // 2
            screen.blit(self.icon_scaled, (x, icon_y))
            x += self.icon_scaled.get_width() + 10

        if self.title_surface:
            title_y = y + (self.first_row_height - self.title_surface.get_height()) // 2
            screen.blit(self.title_surface, (x, title_y))

        y += self.first_row_height

        # 2) Stats lines below (multi-column layout)
        if self.stat_columns:
            y += 10
            col_x_positions = []
            current_x = x_base
            col_spacing = 20
            
            # Calculate column positions based on widths
            for col_idx, col in enumerate(self.stat_columns):
                col_x_positions.append(current_x)
                col_width = 0
                for stat_name_surf, stat_value_surf in col:
                    row_width = stat_name_surf.get_width() + stat_value_surf.get_width()
                    col_width = max(col_width, row_width)
                current_x += col_width + col_spacing
            
            # Draw each column
            max_col_height = 0
            for col_idx, col in enumerate(self.stat_columns):
                col_y = y
                for stat_name_surf, stat_value_surf in col:
                    screen.blit(stat_name_surf, (col_x_positions[col_idx], col_y))
                    screen.blit(stat_value_surf, (col_x_positions[col_idx] + stat_name_surf.get_width(), col_y))
                    col_y += stat_name_surf.get_height() + 3
                max_col_height = max(max_col_height, col_y - y)
            
            y += max_col_height

        # 2b) Middle Item Stats section (optional, with mini item icons)
        if self.item_section_header is not None and self.item_stat_surfaces:
            y += 12
            screen.blit(self.item_section_header, (x_base, y))
            y += self.item_section_header.get_height() + 4
            for mini_icon, lbl_surf, val_surf, row_h in self.item_stat_surfaces:
                rx = x_base
                if mini_icon is not None:
                    iy = y + (row_h - mini_icon.get_height()) // 2
                    screen.blit(mini_icon, (rx, iy))
                    rx += mini_icon.get_width() + 6
                ty = y + (row_h - lbl_surf.get_height()) // 2
                screen.blit(lbl_surf, (rx, ty))
                screen.blit(val_surf, (rx + lbl_surf.get_width(), ty))
                y += row_h + 4

        # 3) Info text lines below
        if self.info_lines:
            y += 10
            for info_surf in self.info_lines:
                if info_surf is None:
                    y += 8
                else:
                    screen.blit(info_surf, (x_base, y))
                    y += info_surf.get_height() + 5

        # 4) Secondary mechanic note lines (dim low-opacity white)
        if self.note_lines:
            y += 6 if self.info_lines else 10
            for note_surf in self.note_lines:
                if note_surf is None:
                    y += 6
                else:
                    screen.blit(note_surf, (x_base, y))
                    y += note_surf.get_height() + 3


# ============================================================================
# USAGE EXAMPLES FOR DisplaySkillInfo
# ============================================================================
"""
EXAMPLE 1: Basic skill info with icon, name, and stats
---------------------------------------------------
# Create skill info display with defaults
skill_info = DisplaySkillInfo(
    image_path='assets/text_box.png',
    pos=(400, 300),
    skill_name='Fireball',
    skill_icon_path='assets/skill_icons/fireball.png',
    stats={
        'Damage': (50, 'red'),
        'Cooldown': ('3s', 'white'),
        'Mana': (20, 'cyan')
    },
    info_text='A powerful fire spell @ that damages enemies @ in a small area',
    font_path='assets/fonts/myfont.ttf',
    font_size=12
)

# Draw when hovering
skill_info.drawing_info(screen)


EXAMPLE 2: Custom colors for stats
-----------------------------------
# Available colors: 'red', 'white', 'cyan', 'green'
skill_info = DisplaySkillInfo(
    image_path='assets/text_box.png',
    pos=(400, 300),
    skill_name='Healing Light',
    skill_icon_path='assets/skill_icons/heal.png',
    stats={
        'Healing': (30, 'green'),      # Green for healing
        'Range': ('5m', 'white'),
        'Cast Time': ('2s', 'white'),
        'Cooldown': ('5s', 'red')      # Red for cooldown
    },
    info_text='Restore health to an ally @ Radius: 3 meters',
    font_path='assets/fonts/myfont.ttf',
    font_size=12
)


EXAMPLE 3: No icon, just name and stats
----------------------------------------
skill_info = DisplaySkillInfo(
    image_path='assets/text_box.png',
    pos=(400, 300),
    skill_name='Ice Spike',
    stats={
        'Damage': (35, 'cyan'),
        'Cost': (15, 'cyan')
    },
    info_text='Create a spike of ice @ that pierces through enemies',
    font_path='assets/fonts/myfont.ttf',
    font_size=12
)


EXAMPLE 4: Advanced example with all features
----------------------------------------------
skill_info = DisplaySkillInfo(
    image_path='assets/text_box.png',
    pos=(mouse_pos[0], mouse_pos[1] - 200),  # Follow mouse
    skill_name='Meteor Strike',
    skill_icon_path='assets/skill_icons/meteor.png',
    stats={
        'Damage': (100, 'red'),
        'AoE': ('8m', 'white'),
        'Cast': ('1.5s', 'white'),
        'Cost': (50, 'cyan'),
        'CD': ('10s', 'red')
    },
    info_text='Summon meteors from the sky @ Devastating area damage @ @ Line breaks can be added multiple times',
    font_path='assets/fonts/myfont.ttf',
    font_size=12,
    padding=(25, 20),
    anchor='center'  # Center the tooltip at mouse position
)


KEY FEATURES:
=============
1. SKILL ICON (75% smaller):
   - Pass skill_icon_path to display skill icon
   - Icon is automatically scaled to 75% of original size
   - Centered horizontally in the info box

2. SKILL NAME (Larger Font):
   - Large font (130% of base size)
   - Displayed first in the info

3. STATS DICTIONARY:
   - Format: {'stat_name': (value, color)}
   - Colors: 'red', 'white', 'cyan', 'green'
   - Multiple stats can have different colors
   - Stats appear after name and icon
   - One space (10px) before stats section

4. INFO TEXT with @ Line Breaker:
   - Use @ to manually break lines
   - Example: 'This is line 1 @ This is line 2'
   - One space (10px) before info section

5. AUTOMATIC SIZING:
   - Automatically sizes based on content width
   - Use fixed_size=(width, height) to override
   - min_size parameter sets minimum dimensions

6. POSITIONING:
   - anchor options: 'topleft', 'topright', 'bottomleft', 'bottomright', 'center'
   - Position is automatically clamped to screen boundaries
   - Perfect for tooltips that follow mouse


COLOR OPTIONS REFERENCE:
=======================
- 'red':   (220, 50, 50)       # For damage, cooldowns, negatives
- 'white': (255, 255, 255)     # For neutral stats
- 'cyan':  (0, 255, 255)       # For mana, energy costs
- 'green': (100, 200, 100)     # For healing, buffs, positives
"""

# ============================================================================
# FOREST RANGER SKILL EXAMPLES (Sample Implementation)
# ============================================================================
"""
# These are example instances for Forest Ranger skill tooltips.
# Add these to your gameloop.py or wherever skill icons are displayed.

# SKILL 1: Piercing Shots (Basic Attack)
forest_ranger_basic_skill = DisplaySkillInfo(
    image_path='assets/UI/text_box_skill.png',
    pos=(0, 0),  # Will be updated based on skill icon position
    skill_name='Piercing Shots',
    skill_icon_path='assets/skill_icons/forest_ranger/basic_attack.png',
    stats={
        'Damage': (18, 'red'),
        'Attack Speed': ('6 frames', 'white'),
        'Range': ('Long', 'white')
    },
    info_text='Fire multiple arrows at enemies @ Arrows can stick and damage again @ High attack speed ranger attack',
    font_path='assets/fonts/myfont.ttf',
    font_size=12,
    anchor='topleft'
)

# SKILL 2: Power Shot (ATK1)
forest_ranger_atk1_skill = DisplaySkillInfo(
    image_path='assets/UI/text_box_skill.png',
    pos=(0, 0),
    skill_name='Power Shot',
    skill_icon_path='assets/skill_icons/forest_ranger/power_shot.png',
    stats={
        'Damage': (12, 'red'),
        'Cooldown': ('4 frames', 'white'),
        'Type': ('Single Hit', 'white')
    },
    info_text='A powerful charged shot @ Deals moderate damage in a straight line',
    font_path='assets/fonts/myfont.ttf',
    font_size=12,
    anchor='topleft'
)

# SKILL 3: Explosive Volley (ATK2)
forest_ranger_atk2_skill = DisplaySkillInfo(
    image_path='assets/UI/text_box_skill.png',
    pos=(0, 0),
    skill_name='Explosive Volley',
    skill_icon_path='assets/skill_icons/forest_ranger/explosive_volley.png',
    stats={
        'Damage': (35, 'red'),
        'Cooldown': ('40 frames', 'red'),
        'Area': ('Large', 'white'),
        'Cost': ('30 Mana', 'cyan')
    },
    info_text='Launch a barrage of explosive arrows @ Covers wide area with high damage @ Long cooldown but devastating impact',
    font_path='assets/fonts/myfont.ttf',
    font_size=12,
    anchor='topleft'
)

# SKILL 4: Trueshot (ATK3)
forest_ranger_atk3_skill = DisplaySkillInfo(
    image_path='assets/UI/text_box_skill.png',
    pos=(0, 0),
    skill_name='Trueshot',
    skill_icon_path='assets/skill_icons/forest_ranger/trueshot.png',
    stats={
        'Damage': (28, 'red'),
        'Cooldown': ('10 frames', 'white'),
        'Critical': ('High', 'red'),
        'Cost': ('20 Mana', 'cyan')
    },
    info_text='A perfectly aimed shot that never misses @ High critical chance @ Excellent for finishing weak enemies',
    font_path='assets/fonts/myfont.ttf',
    font_size=12,
    anchor='topleft'
)

# SKILL 5: Forest's Wrath (Special)
forest_ranger_special_skill = DisplaySkillInfo(
    image_path='assets/UI/text_box_skill.png',
    pos=(0, 0),
    skill_name=\"Forest's Wrath\",
    skill_icon_path='assets/skill_icons/forest_ranger/forest_wrath.png',
    stats={
        'Damage': (55, 'red'),
        'Duration': ('8 seconds', 'white'),
        'Cost': ('60 Special', 'cyan'),
        'Effect': ('AoE', 'green')
    },
    info_text='Summon the power of the ancient forest @ Rains arrows down on all enemies @ Scales with Intelligence and Mana',
    font_path='assets/fonts/myfont.ttf',
    font_size=12,
    anchor='topleft'
)


# USAGE IN GAMELOOP:
# ==================
# In your game loop, when hovering over Forest Ranger skills:
#
# if skill_icon_rect.collidepoint(mouse_pos):
#     # Update position to follow skill icon
#     forest_ranger_basic_skill.rect.topleft = (skill_icon_x - 200, skill_icon_y - 50)
#     forest_ranger_basic_skill.drawing_info(screen)
#
# Or for dynamic positioning:
#
# class SkillTooltip:
#     def __init__(self, skill_info, skill_icon_rect):
#         self.skill_info = skill_info
#         self.skill_icon_rect = skill_icon_rect
#     
#     def update_position(self, mouse_pos):
#         if self.skill_icon_rect.collidepoint(mouse_pos):
#             # Position tooltip relative to icon
#             pos = (self.skill_icon_rect.right + 10, self.skill_icon_rect.top - 10)
#             self.skill_info.rect.topleft = pos
#             self.skill_info.rect.clamp_ip(screen.get_rect())
#             return True
#         return False
#     
#     def draw(self, screen):
#         self.skill_info.drawing_info(screen)
"""
    