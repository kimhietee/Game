"""
campaign_bg.py — Lazy-loaded Campaign background manager with LRU caching and parallax scrolling.

Supports all 5 background modes defined in `campaign_backgrounds.json`:
  - `animate_bg`: Existing preloaded Animate_BG instances
  - `frames`:     Numbered frame folders (loaded on demand)
  - `gif`:        Animated GIFs extracted via Pillow on demand
  - `static`:     Single PNG/JPG images (supports wide panoramic panning)
  - `parallax`:   Multi-layer PNG sheets tiled horizontally at per-layer speed factors
"""

from collections import OrderedDict
import os

from PIL import Image, ImageSequence
import pygame

import Animate_BG
import campaign_level_data as cld
import global_vars
from global_vars import DEFAULT_Y_POS, height, width
from path_helper import resource_path


class _BaseBgAsset:
    """Common interface for cached Campaign background renderables."""

    def __init__(self, entry: dict, arena_width: int, parallax_speed: float):
        self.entry = entry
        self.arena_width = max(width, int(arena_width or width))
        self.parallax_speed = float(parallax_speed if parallax_speed is not None else 0.40)
        sz = entry.get("size") or [width, int(DEFAULT_Y_POS)]
        self.target_w = max(1, int(sz[0]))
        self.target_h = max(1, int(sz[1]))
        pos = entry.get("pos") or [0, 0]
        self.pos_x = int(pos[0])
        self.pos_y = int(pos[1])

    def _blit_single_layer(self, surface: pygame.Surface, surf: pygame.Surface,
                           camera_x: float, parallax_speed: float):
        bg_w, bg_h = surf.get_size()
        if self.arena_width <= width or bg_w <= 0:
            surface.blit(surf, (self.pos_x, self.pos_y))
            return

        if bg_w > width:
            # Panoramic wide texture: smoothly map camera_x in [0 .. arena_width - width]
            # across [0 .. bg_w - width] without tiling seams.
            max_cam = max(1.0, float(self.arena_width - width))
            max_src = max(0, bg_w - width)
            ratio = max(0.0, min(1.0, float(camera_x) / max_cam))
            src_x = int(round(ratio * max_src))
            surface.blit(surf, (0, self.pos_y), area=pygame.Rect(src_x, 0, width, bg_h))
            return

        # Standard viewport-sized artwork tiled horizontally with parallax factor
        shift = int(round(float(camera_x) * parallax_speed)) % bg_w
        x = -shift
        while x < width:
            surface.blit(surf, (x, self.pos_y))
            x += bg_w

    def draw(self, surface: pygame.Surface, camera_x: float = 0.0,
             parallax_speed: float = None, speed_ms: int = None):
        raise NotImplementedError


class _AnimateBgAdapter(_BaseBgAsset):
    def __init__(self, entry: dict, arena_width: int, parallax_speed: float):
        super().__init__(entry, arena_width, parallax_speed)
        attr = str(entry.get("attr", "waterfall_bg"))
        self.bg_obj = getattr(Animate_BG, attr, Animate_BG.waterfall_bg)

    def draw(self, surface: pygame.Surface, camera_x: float = 0.0,
             parallax_speed: float = None, speed_ms: int = None):
        spd = speed_ms if speed_ms is not None else getattr(self.bg_obj, "speed", 60)
        if not getattr(global_vars, "PAUSED", False) and getattr(self.bg_obj, "frames", None):
            now = pygame.time.get_ticks()
            if now - self.bg_obj.last_update_time > (spd or 60):
                self.bg_obj.current_frame = (self.bg_obj.current_frame + 1) % len(self.bg_obj.frames)
                self.bg_obj.last_update_time = now

        frames = getattr(self.bg_obj, "frames", None) or []
        if not frames:
            surface.fill((16, 20, 28))
            return

        frame = frames[self.bg_obj.current_frame % len(frames)]
        if self.arena_width <= width:
            pos = getattr(self.bg_obj, "pos", (self.pos_x, self.pos_y))
            surface.blit(frame, (pos[0], pos[1]))
        else:
            p_spd = self.parallax_speed if parallax_speed is None else float(parallax_speed)
            orig_pos = getattr(self.bg_obj, "pos", (self.pos_x, self.pos_y))
            self.pos_y = int(orig_pos[1])
            self._blit_single_layer(surface, frame, camera_x, p_spd)


class _AnimatedFramesAsset(_BaseBgAsset):
    def __init__(self, entry: dict, arena_width: int, parallax_speed: float):
        super().__init__(entry, arena_width, parallax_speed)
        self.frames = []
        self.current_frame = 0
        self.last_update = pygame.time.get_ticks()
        self.default_speed_ms = max(20, int(entry.get("speed_ms", 60) or 60))
        self._load_frames()

    def _load_frames(self):
        folder = resource_path(str(self.entry.get("folder", "")))
        prefix = str(self.entry.get("prefix", ""))
        ext = str(self.entry.get("ext", ".png"))
        count = max(1, int(self.entry.get("count", 1) or 1))
        start = int(self.entry.get("start", 1))
        pad = max(0, int(self.entry.get("pad", 0) or 0))

        for i in range(start, start + count):
            num_str = f"{i:0{pad}d}" if pad > 0 else str(i)
            fp = os.path.join(folder, f"{prefix}{num_str}{ext}")
            try:
                raw = pygame.image.load(fp).convert()
                scaled = pygame.transform.scale(raw, (self.target_w, self.target_h))
                self.frames.append(scaled)
            except Exception:
                break

    def draw(self, surface: pygame.Surface, camera_x: float = 0.0,
             parallax_speed: float = None, speed_ms: int = None):
        if not self.frames:
            surface.fill((16, 20, 28))
            return
        spd = max(20, int(speed_ms if speed_ms is not None else self.default_speed_ms))
        if len(self.frames) > 1 and not getattr(global_vars, "PAUSED", False):
            now = pygame.time.get_ticks()
            if now - self.last_update >= spd:
                self.current_frame = (self.current_frame + 1) % len(self.frames)
                self.last_update = now
        p_spd = self.parallax_speed if parallax_speed is None else float(parallax_speed)
        self._blit_single_layer(surface, self.frames[self.current_frame], camera_x, p_spd)


class _GifAsset(_BaseBgAsset):
    def __init__(self, entry: dict, arena_width: int, parallax_speed: float):
        super().__init__(entry, arena_width, parallax_speed)
        self.frames = []
        self.frame_delays = []
        self.current_frame = 0
        self.last_update = pygame.time.get_ticks()
        self.default_speed_ms = max(25, int(entry.get("speed_ms", 80) or 80))
        self._load_gif()

    def _load_gif(self):
        fp = resource_path(str(self.entry.get("file", "")))
        if not os.path.isfile(fp):
            return
        try:
            with Image.open(fp) as gif:
                for raw_frame in ImageSequence.Iterator(gif):
                    rgba = raw_frame.convert("RGBA")
                    surf = pygame.image.frombytes(rgba.tobytes(), rgba.size, "RGBA").convert()
                    if surf.get_size() != (self.target_w, self.target_h):
                        surf = pygame.transform.scale(surf, (self.target_w, self.target_h))
                    self.frames.append(surf)
                    dur = int(raw_frame.info.get("duration", self.default_speed_ms) or self.default_speed_ms)
                    self.frame_delays.append(max(25, min(250, dur)))
        except Exception as exc:
            print(f"[CampaignBG] Failed to load GIF '{fp}': {exc}")

    def draw(self, surface: pygame.Surface, camera_x: float = 0.0,
             parallax_speed: float = None, speed_ms: int = None):
        if not self.frames:
            surface.fill((16, 20, 28))
            return
        if len(self.frames) > 1 and not getattr(global_vars, "PAUSED", False):
            delay = speed_ms if speed_ms is not None else self.frame_delays[self.current_frame]
            now = pygame.time.get_ticks()
            if now - self.last_update >= max(20, int(delay)):
                self.current_frame = (self.current_frame + 1) % len(self.frames)
                self.last_update = now
        p_spd = self.parallax_speed if parallax_speed is None else float(parallax_speed)
        self._blit_single_layer(surface, self.frames[self.current_frame], camera_x, p_spd)


class _StaticAsset(_BaseBgAsset):
    def __init__(self, entry: dict, arena_width: int, parallax_speed: float):
        super().__init__(entry, arena_width, parallax_speed)
        self.surface = None
        self._load_static()

    def _load_static(self):
        fp = resource_path(str(self.entry.get("file", "")))
        if not os.path.isfile(fp):
            return
        try:
            raw = pygame.image.load(fp).convert()
            rw, rh = raw.get_size()
            if self.arena_width > width and rh > 0:
                scaled_w = max(self.target_w, int(round(rw * (self.target_h / float(rh)))))
                draw_w = min(self.arena_width, scaled_w) if scaled_w > width * 1.15 else self.target_w
            else:
                draw_w = self.target_w
            self.surface = pygame.transform.scale(raw, (max(1, draw_w), self.target_h))
        except Exception as exc:
            print(f"[CampaignBG] Failed to load static BG '{fp}': {exc}")

    def draw(self, surface: pygame.Surface, camera_x: float = 0.0,
             parallax_speed: float = None, speed_ms: int = None):
        if self.surface is None:
            surface.fill((16, 20, 28))
            return
        p_spd = self.parallax_speed if parallax_speed is None else float(parallax_speed)
        self._blit_single_layer(surface, self.surface, camera_x, p_spd)


class _ParallaxAsset(_BaseBgAsset):
    def __init__(self, entry: dict, arena_width: int, parallax_speed: float):
        super().__init__(entry, arena_width, parallax_speed)
        bc = entry.get("base_color") or [18, 28, 24]
        self.base_color = tuple(int(c) for c in bc[:3])
        self.layers = []
        self._load_layers()

    def _load_layers(self):
        for layer_spec in self.entry.get("layers") or []:
            if not isinstance(layer_spec, dict):
                continue
            fp = resource_path(str(layer_spec.get("file", "")))
            if not os.path.isfile(fp):
                continue
            try:
                raw = pygame.image.load(fp).convert_alpha()
                rw, rh = raw.get_size()
                scale_h = self.target_h
                scale_w = max(width, int(round(rw * (scale_h / float(max(1, rh))))))
                surf = pygame.transform.scale(raw, (scale_w, scale_h))
                self.layers.append((surf, float(layer_spec.get("speed_factor", 0.35))))
            except Exception as exc:
                print(f"[CampaignBG] Failed to load parallax layer '{fp}': {exc}")

    def draw(self, surface: pygame.Surface, camera_x: float = 0.0,
             parallax_speed: float = None, speed_ms: int = None):
        surface.fill(self.base_color)
        for surf, layer_factor in self.layers:
            lw = max(1, surf.get_width())
            shift = int(round(float(camera_x) * layer_factor)) % lw
            x = -shift
            while x < width:
                surface.blit(surf, (x, self.pos_y))
                x += lw


class CampaignBackgroundManager:
    """Lazy-loading LRU cache (default capacity 3) for Campaign backgrounds."""

    def __init__(self, max_cache: int = 3):
        self.max_cache = max(1, int(max_cache))
        self._cache = OrderedDict()

    def clear_cache(self):
        self._cache.clear()

    def get(self, bg_id: str, arena_width: int = width, parallax_speed: float = 0.40) -> _BaseBgAsset:
        key = (str(bg_id or "waterfall_bg"), max(width, int(arena_width or width)), round(float(parallax_speed), 3))
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        entry = cld.BACKGROUND_CATALOG.get(bg_id) or cld.BACKGROUND_CATALOG.get("waterfall_bg") or {
            "id": "waterfall_bg",
            "mode": "animate_bg",
            "attr": "waterfall_bg",
            "size": [width, int(DEFAULT_Y_POS)],
            "pos": [0, 0],
        }
        mode = str(entry.get("mode", "animate_bg")).lower()
        if mode == "frames":
            asset = _AnimatedFramesAsset(entry, arena_width, parallax_speed)
        elif mode == "gif":
            asset = _GifAsset(entry, arena_width, parallax_speed)
        elif mode == "static":
            asset = _StaticAsset(entry, arena_width, parallax_speed)
        elif mode == "parallax":
            asset = _ParallaxAsset(entry, arena_width, parallax_speed)
        else:
            asset = _AnimateBgAdapter(entry, arena_width, parallax_speed)

        self._cache[key] = asset
        while len(self._cache) > self.max_cache:
            self._cache.popitem(last=False)
        return asset

    def draw(self, surface: pygame.Surface, bg_id: str, camera_x: float = 0.0,
             arena_width: int = width, parallax_speed: float = 0.40, speed_ms: int = None):
        asset = self.get(bg_id, arena_width=arena_width, parallax_speed=parallax_speed)
        asset.draw(surface, camera_x=camera_x, parallax_speed=parallax_speed, speed_ms=speed_ms)


_DEFAULT_BG_MANAGER = None


def get_bg_manager() -> CampaignBackgroundManager:
    global _DEFAULT_BG_MANAGER
    if _DEFAULT_BG_MANAGER is None:
        _DEFAULT_BG_MANAGER = CampaignBackgroundManager(max_cache=3)
    return _DEFAULT_BG_MANAGER
