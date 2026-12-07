import os
import sys
import json
import time
import math
import random
import pygame

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

pygame.init()
try:
    pygame.mixer.init()
    AUDIO_AVAILABLE = True
except pygame.error:
    AUDIO_AVAILABLE = False

# -------------------- CONFIGURATION --------------------

BASE_WIDTH, BASE_HEIGHT = 960, 540
FPS = 60

# Change to "lantern" to play as Jack-o'-Lantern instead of Jack Frost
CHARACTER = "frost"

settings = {
    "fullscreen": True,
    "music_volume": 0.6,
    "sfx_volume": 0.7,
    "difficulty": "Normal",  # Easy, Normal, Hard
}

DIFFICULTY_CONFIG = {
    "Easy": {"lives": 4, "time_bonus": 20, "enemy_speed": 1.6, "boss_hp": 4},
    "Normal": {"lives": 4, "time_bonus": 0, "enemy_speed": 2.4, "boss_hp": 6},
    "Hard": {"lives": 4, "time_bonus": -15, "enemy_speed": 3.2, "boss_hp": 8},
}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_FILE = os.path.join(BASE_DIR, "records.json")
PROGRESS_FILE = os.path.join(BASE_DIR, "progress.json")


def asset_path(*parts):
    return os.path.join(BASE_DIR, *parts)


def create_screen():
    flags = pygame.FULLSCREEN | pygame.SCALED if settings["fullscreen"] else pygame.SCALED
    return pygame.display.set_mode((BASE_WIDTH, BASE_HEIGHT), flags)


screen = create_screen()
pygame.display.set_caption("Jack Frost: Demon Dash")
clock = pygame.time.Clock()


# -------------------- HIGH SCORE / MACCA RECORD & PROGRESS SAVING --------------------

def load_records():
    if os.path.isfile(SAVE_FILE):
        try:
            with open(SAVE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data[:5]
        except (OSError, json.JSONDecodeError):
            pass
    return []


def save_record(name, macca, cleared):
    records = load_records()
    clean_name = name.strip() or "NAHOBINO"
    records.append({
        "name": clean_name[:12],
        "macca": int(macca),
        "difficulty": settings["difficulty"],
        "status": "CLEAR" if cleared else "FALLEN",
    })
    records.sort(key=lambda r: r["macca"], reverse=True)
    records = records[:5]
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2)
    except OSError:
        pass
    return records


def load_progress():
    if os.path.isfile(PROGRESS_FILE):
        try:
            with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return {"game_cleared": bool(data.get("game_cleared", False))}
        except (OSError, json.JSONDecodeError):
            pass
    return {"game_cleared": False}


def save_progress(cleared):
    progress = {"game_cleared": bool(cleared)}
    try:
        with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
            json.dump(progress, f, indent=2)
    except OSError:
        pass
    return progress


# -------------------- SMART ASSET LOADING --------------------

def find_file(stem, search_dirs, exts):
    for folder in search_dirs:
        full_dir = asset_path(*folder.split("/")) if folder else BASE_DIR
        if not os.path.isdir(full_dir):
            continue
        for ext in exts:
            candidate = os.path.join(full_dir, stem + ext)
            if os.path.isfile(candidate):
                return candidate
        for fname in os.listdir(full_dir):
            lower = fname.lower()
            if lower.startswith(stem.lower()) and lower.endswith(exts):
                return os.path.join(full_dir, fname)
    return None


def find_image_file(stem, search_dirs):
    return find_file(stem, search_dirs, (".png", ".jpg", ".jpeg", ".webp", ".bmp"))


def find_video_file(stem, search_dirs):
    return find_file(stem, search_dirs, (".mp4", ".avi", ".mov", ".mkv", ".webm"))


def auto_crop_and_clean(surf):
    w, h = surf.get_size()
    has_alpha_holes = False
    for x in (0, w - 1):
        for y in (0, h - 1):
            if surf.get_at((x, y)).a < 250:
                has_alpha_holes = True
                break

    if not has_alpha_holes:
        corners = [surf.get_at((0, 0)), surf.get_at((w - 1, 0)), surf.get_at((0, h - 1)), surf.get_at((w - 1, h - 1))]
        bg = corners[0]
        if all(abs(c.r - bg.r) < 15 and abs(c.g - bg.g) < 15 and abs(c.b - bg.b) < 15 for c in corners):
            is_white = bg.r > 235 and bg.g > 235 and bg.b > 235
            is_black = bg.r < 20 and bg.g < 20 and bg.b < 20
            if is_white or is_black:
                cleaned = surf.copy()
                for px in range(w):
                    for py in range(h):
                        c = cleaned.get_at((px, py))
                        if abs(c.r - bg.r) < 22 and abs(c.g - bg.g) < 22 and abs(c.b - bg.b) < 22:
                            cleaned.set_at((px, py), (0, 0, 0, 0))
                surf = cleaned

    mask = pygame.mask.from_surface(surf)
    rects = mask.get_bounding_rects()
    if rects:
        bounds = rects[0].unionall(rects[1:])
        if bounds.width > 4 and bounds.height > 4:
            surf = surf.subsurface(bounds).copy()
    return surf


def load_sprite(stem, search_dirs, target_size, fallback_color, label=""):
    found = find_image_file(stem, search_dirs)
    if found:
        try:
            raw = pygame.image.load(found).convert_alpha()
            cleaned = auto_crop_and_clean(raw)
            cw, ch = cleaned.get_size()
            scale = min(target_size[0] / cw, target_size[1] / ch)
            new_size = (max(1, int(cw * scale)), max(1, int(ch * scale)))
            scaled = pygame.transform.smoothscale(cleaned, new_size)
            canvas = pygame.Surface(target_size, pygame.SRCALPHA)
            canvas.blit(scaled, ((target_size[0] - new_size[0]) // 2, target_size[1] - new_size[1]))
            print(f"[OK] Loaded sprite '{stem}' from: {found}")
            return canvas
        except pygame.error as err:
            print(f"[WARN] Failed loading '{found}': {err}")
    else:
        print(f"[INFO] Sprite '{stem}' not found in {search_dirs} -> using fallback.")

    surf = pygame.Surface(target_size, pygame.SRCALPHA)
    pygame.draw.rect(surf, fallback_color, (0, 0, target_size[0], target_size[1]), border_radius=8)
    pygame.draw.rect(surf, (255, 255, 255), (0, 0, target_size[0], target_size[1]), 2, border_radius=8)
    if label:
        f = pygame.font.Font(None, max(16, min(26, target_size[1] // 3)))
        txt = f.render(label, True, (255, 255, 255))
        surf.blit(txt, txt.get_rect(center=(target_size[0] // 2, target_size[1] // 2)))
    return surf


def load_background(stem, search_dirs, top_color, bottom_color, fallback_bg=None):
    found = find_image_file(stem, search_dirs)
    if found:
        try:
            img = pygame.image.load(found).convert()
            print(f"[OK] Loaded background '{stem}' from: {found}")
            return pygame.transform.smoothscale(img, (BASE_WIDTH, BASE_HEIGHT))
        except pygame.error as err:
            print(f"[WARN] Failed loading background '{found}': {err}")

    if fallback_bg is not None:
        return fallback_bg

    surf = pygame.Surface((BASE_WIDTH, BASE_HEIGHT))
    for y in range(BASE_HEIGHT):
        ratio = y / BASE_HEIGHT
        r = int(top_color[0] * (1 - ratio) + bottom_color[0] * ratio)
        g = int(top_color[1] * (1 - ratio) + bottom_color[1] * ratio)
        b = int(top_color[2] * (1 - ratio) + bottom_color[2] * ratio)
        pygame.draw.line(surf, (r, g, b), (0, y), (BASE_WIDTH, y))
    return surf


def load_cutscene_card(stems, search_dirs, fallback_bg=None):
    """Loads a cutscene image scaled nicely onto a dark 960x540 cinematic frame without stretching."""
    for stem in stems:
        found = find_image_file(stem, search_dirs)
        if found:
            try:
                img = pygame.image.load(found).convert()
                iw, ih = img.get_size()
                scale = min(BASE_WIDTH / iw, BASE_HEIGHT / ih)
                nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
                scaled = pygame.transform.smoothscale(img, (nw, nh))
                canvas = pygame.Surface((BASE_WIDTH, BASE_HEIGHT))
                canvas.fill((8, 10, 22))
                canvas.blit(scaled, ((BASE_WIDTH - nw) // 2, (BASE_HEIGHT - nh) // 2))
                print(f"[OK] Loaded cutscene '{stem}' from: {found}")
                return canvas
            except pygame.error as err:
                print(f"[WARN] Failed loading cutscene '{found}': {err}")
    return fallback_bg


def load_sound(stems, search_dirs):
    if not AUDIO_AVAILABLE:
        return None
    for stem in stems:
        found = find_file(stem, search_dirs, (".wav", ".ogg", ".mp3"))
        if found:
            try:
                print(f"[OK] Loaded sound '{stem}' from: {found}")
                return pygame.mixer.Sound(found)
            except pygame.error:
                pass
    return None


PLAYER_STEM = "jack_frost" if CHARACTER == "frost" else "jack_lantern"

def build_press_turn_emblem(size=(28, 28)):
    """Builds the SMT Press Turn beast/dragon crest (from image_56b6be.png) or loads press_turn.png if present."""
    found = find_image_file("press_turn", ["assets/ui", "assets/cutscenes", "assets", ""])
    if not found:
        found = find_image_file("image_56b6be", ["assets/ui", "assets/cutscenes", "assets", ""])
    if found:
        try:
            raw = pygame.image.load(found).convert_alpha()
            cleaned = auto_crop_and_clean(raw)
            return pygame.transform.smoothscale(cleaned, size)
        except pygame.error:
            pass

    # Crisp vector rendering of the SMT Press Turn beast crest
    surf = pygame.Surface((64, 64), pygame.SRCALPHA)
    spine_pts = [
        (26, 16), (36, 8), (38, 14), (48, 12), (46, 19), (56, 23),
        (50, 28), (59, 35), (50, 36), (52, 45), (42, 46), (40, 58),
        (30, 46), (36, 42), (32, 37), (41, 35), (43, 27), (35, 25)
    ]
    pygame.draw.polygon(surf, (78, 52, 148), [(x + 2, y + 2) for x, y in spine_pts])
    pygame.draw.polygon(surf, (132, 96, 224), spine_pts)
    pygame.draw.polygon(surf, (205, 180, 255), spine_pts, 2)

    head_pts = [
        (4, 10), (26, 20), (47, 19), (36, 33), (35, 38),
        (28, 38), (27, 43), (22, 42), (18, 45), (18, 34),
        (5, 24), (16, 25)
    ]
    pygame.draw.polygon(surf, (58, 38, 118), [(x + 2, y + 2) for x, y in head_pts])
    pygame.draw.polygon(surf, (158, 126, 242), head_pts)
    pygame.draw.polygon(surf, (225, 210, 255), head_pts, 2)

    eye_pts = [(22, 33), (29, 29), (27, 35), (23, 36)]
    pygame.draw.polygon(surf, (24, 14, 58), eye_pts)
    return pygame.transform.smoothscale(surf, size)


PRESS_TURN_ICON = build_press_turn_emblem((28, 28))
PRESS_TURN_DIM = PRESS_TURN_ICON.copy()
PRESS_TURN_DIM.fill((65, 65, 85, 85), special_flags=pygame.BLEND_RGBA_MULT)

SPRITES = {
    "player": load_sprite(
        PLAYER_STEM,
        ["assets/characters", "assets", ""],
        (52, 62),
        (90, 210, 255) if CHARACTER == "frost" else (255, 145, 30),
        "FROST" if CHARACTER == "frost" else "PYRO",
    ),
    "pixie": load_sprite(
        "pixie",
        ["assets/enemies", "assets", ""],
        (48, 52),
        (220, 90, 170),
        "PIXIE",
    ),
    "beelzebub": load_sprite(
        "beelzebub",
        ["assets/bosses", "assets/enemies", "assets", ""],
        (140, 130),
        (140, 35, 95),
        "BOSS",
    ),
}

tokyo_bg = load_background("tokyo", ["assets/backgrounds", "assets", ""], (25, 20, 50), (75, 45, 95))
demon_bg = load_background("demon_world", ["assets/backgrounds", "assets", ""], (45, 12, 20), (115, 30, 35))
cathedral_bg = load_background("cathedral", ["assets/backgrounds", "assets", ""], (18, 25, 48), (60, 80, 120))
title_bg = load_background("title", ["assets/backgrounds", "assets", ""], (14, 16, 42), (48, 30, 85), fallback_bg=tokyo_bg)
boss_arena_bg = load_background("boss_arena", ["assets/backgrounds", "assets", ""], (35, 10, 30), (95, 22, 55), fallback_bg=cathedral_bg)

CUTSCENE_DIRS = ["assets/cutscenes", "assets/backgrounds", "assets", ""]

CUTSCENES = {
    "jack_deal_1": load_cutscene_card(["jack_deal_1", "image_246368", "intro_meme1"], CUTSCENE_DIRS, fallback_bg=tokyo_bg),
    "jack_deal_2": load_cutscene_card(["jack_deal_2", "image_246387", "intro_meme2"], CUTSCENE_DIRS, fallback_bg=demon_bg),
    "jack_divorce": load_cutscene_card(["jack_divorce", "image_56b9c5", "intro_meme3"], CUTSCENE_DIRS, fallback_bg=cathedral_bg),
    "beelzebub_intro": load_cutscene_card(["beelzebub_intro", "image_2462f1", "boss_intro"], CUTSCENE_DIRS, fallback_bg=boss_arena_bg),
    "ending_finale": load_cutscene_card(["ending_finale", "image_246400", "finale"], CUTSCENE_DIRS, fallback_bg=title_bg),
}

def find_any_intro_video():
    video_exts = (".mp4", ".avi", ".mov", ".mkv", ".webm", ".wmv", ".m4v")
    roots = [BASE_DIR, os.getcwd()]
    rel_dirs = [
        ("assets", "videos"),
        ("assets", "cutscenes"),
        ("assets",),
        (),
    ]
    stems = ("intro_reel", "opening_reel", "intro", "opening", "smt3", "nocturne")
    for root in roots:
        for parts in rel_dirs:
            folder = os.path.join(root, *parts) if parts else root
            if not os.path.isdir(folder):
                continue
            for stem in stems:
                for ext in video_exts:
                    cand = os.path.join(folder, stem + ext)
                    if os.path.isfile(cand):
                        return cand
            for fname in sorted(os.listdir(folder)):
                if fname.lower().endswith(video_exts):
                    return os.path.join(folder, fname)
    return None

INTRO_REEL_PATH = find_any_intro_video()
if INTRO_REEL_PATH:
    print(f"[OK] Found intro reel video: {INTRO_REEL_PATH} (cv2={'YES' if CV2_AVAILABLE else 'NO'})")
else:
    print("[INFO] No intro video found -> using built-in SMT III Vortex World intro animation.")

BACKGROUNDS = {
    "title": title_bg,
    "tokyo": tokyo_bg,
    "demon_world": demon_bg,
    "cathedral": cathedral_bg,
    "boss_arena": boss_arena_bg,
    "jack_deal_1": CUTSCENES["jack_deal_1"],
    "jack_deal_2": CUTSCENES["jack_deal_2"],
    "jack_divorce": CUTSCENES["jack_divorce"],
    "beelzebub_intro": CUTSCENES["beelzebub_intro"],
    "ending_finale": CUTSCENES["ending_finale"],
}

SFX = {
    "jump": load_sound(["jump"], ["sounds", "assets/sounds", ""]),
    "hit": load_sound(["hit"], ["sounds", "assets/sounds", ""]),
    "stomp": load_sound(["stomp"], ["sounds", "assets/sounds", ""]),
    "macca": load_sound(["magatsuhi", "macca", "collect"], ["sounds", "assets/sounds", ""]),
    "bufu": load_sound(["bufu", "ice", "shoot"], ["sounds", "assets/sounds", ""]),
}

MUSIC_TRACKS = {
    "title": ["title"],
    "world_map": ["world_map", "map", "vortex_world", "select", "title"],
    "level1": ["level1", "tokyo"],
    "level2": ["level2", "demon_world"],
    "level3": ["level3", "cathedral"],
    "boss": ["boss", "beelzebub"],
    "ending": ["ending", "finale", "victory", "title"],
    "credits": ["credits", "staff_roll", "ending", "title"],
}

current_track = None


def play_music(track_key):
    global current_track
    if not AUDIO_AVAILABLE:
        return
    stems = MUSIC_TRACKS.get(track_key, [track_key])
    if isinstance(stems, str):
        stems = [stems]
    found_path = None
    for stem in stems:
        found_path = find_file(stem, ["music", "assets/music", "sounds", "assets/sounds", ""], (".ogg", ".mp3", ".wav"))
        if found_path:
            break
    if not found_path or current_track == found_path:
        return
    try:
        pygame.mixer.music.load(found_path)
        pygame.mixer.music.set_volume(settings["music_volume"])
        pygame.mixer.music.play(-1)
        current_track = found_path
        print(f"[OK] Playing music '{track_key}' -> {found_path}")
    except pygame.error as err:
        print(f"[WARN] Could not play music '{found_path}': {err}")


def play_sfx(sfx_key):
    snd = SFX.get(sfx_key)
    if snd:
        snd.set_volume(settings["sfx_volume"])
        snd.play()


def apply_audio_volumes():
    if AUDIO_AVAILABLE:
        pygame.mixer.music.set_volume(settings["music_volume"])


# -------------------- 3 VARIED LEVELS + 4TH BOSS LEVEL --------------------

LEVELS = [
    {
        "name": "Level 1: Abandoned Tokyo",
        "map_title": "SHINJUKU — ABANDONED TOKYO",
        "map_desc": "Ruined highways & fractured towers bathed in twilight.",
        "map_pos": (180, 360),
        "bg": "tokyo",
        "music": "level1",
        "base_time": 90,
        "platform_color": (70, 65, 95),
        "trim_color": (145, 135, 195),
        "platforms": [
            (0, 480, 680, 60),
            (790, 480, 620, 60),
            (1520, 480, 620, 60),
            (260, 385, 160, 22),
            (500, 305, 160, 22),
            (920, 375, 160, 22),
            (1180, 295, 170, 22),
            (1640, 375, 170, 22),
        ],
        "moving_platforms": [
            {"x": 1410, "y": 350, "w": 110, "h": 20, "axis": "y", "range": 70, "speed": 1.6},
        ],
        "spikes": [
            (980, 464, 64, 16),
        ],
        "springs": [
            (610, 464),
        ],
        "enemies": [
            {"x": 420, "y": 430, "min_x": 310, "max_x": 620},
            {"x": 1100, "y": 430, "min_x": 1055, "max_x": 1350},
            {"x": 1700, "y": 430, "min_x": 1560, "max_x": 1920},
        ],
        "macca": [(330, 345), (570, 265), (990, 335), (1250, 255), (1710, 335)],
        "magatsuhi": [(440, 435), (1130, 435), (1830, 335)],
        "goal_x": 2030,
        "boss": None,
    },
    {
        "name": "Level 2: The Demon World",
        "map_title": "AMALA NETWORK — THE DEMON WORLD",
        "map_desc": "Crimson chasms patrolled by swift fairy squadrons.",
        "map_pos": (385, 250),
        "bg": "demon_world",
        "music": "level2",
        "base_time": 110,
        "platform_color": (95, 38, 45),
        "trim_color": (215, 95, 95),
        "platforms": [
            (0, 480, 460, 60),
            (720, 480, 420, 60),
            (1420, 480, 440, 60),
            (2120, 480, 600, 60),
            (220, 375, 130, 22),
            (410, 285, 130, 22),
            (850, 360, 140, 22),
            (1540, 355, 140, 22),
            (1780, 265, 140, 22),
            (2260, 360, 160, 22),
        ],
        "moving_platforms": [
            {"x": 540, "y": 410, "w": 120, "h": 20, "axis": "x", "range": 90, "speed": 2.0},
            {"x": 1180, "y": 360, "w": 120, "h": 20, "axis": "x", "range": 110, "speed": 2.3},
            {"x": 1930, "y": 330, "w": 110, "h": 20, "axis": "y", "range": 85, "speed": 2.0},
        ],
        "spikes": [
            (800, 464, 64, 16),
            (1620, 464, 80, 16),
            (2210, 464, 64, 16),
        ],
        "springs": [
            (380, 464),
            (1470, 464),
        ],
        "enemies": [
            {"x": 260, "y": 430, "min_x": 150, "max_x": 360},
            {"x": 920, "y": 430, "min_x": 875, "max_x": 1090},
            {"x": 1720, "y": 430, "min_x": 1710, "max_x": 1820},
            {"x": 2340, "y": 430, "min_x": 2285, "max_x": 2520},
        ],
        "macca": [(280, 335), (465, 245), (910, 320), (1230, 310), (1600, 315), (1840, 225), (2330, 320)],
        "magatsuhi": [(350, 435), (1020, 435), (1690, 315), (2420, 435)],
        "goal_x": 2610,
        "boss": None,
    },
    {
        "name": "Level 3: The Cathedral",
        "map_title": "OBELISK — THE CATHEDRAL",
        "map_desc": "Soaring Magatsuhi spires leading to the high sanctum.",
        "map_pos": (595, 315),
        "bg": "cathedral",
        "music": "level3",
        "base_time": 130,
        "platform_color": (52, 68, 102),
        "trim_color": (135, 185, 245),
        "platforms": [
            (0, 480, 440, 60),
            (620, 480, 360, 60),
            (1260, 480, 380, 60),
            (2040, 480, 420, 60),
            (2680, 480, 600, 60),
            (230, 370, 130, 22),
            (420, 270, 130, 22),
            (730, 345, 130, 22),
            (1360, 355, 140, 22),
            (1560, 255, 140, 22),
            (2160, 340, 140, 22),
            (2820, 355, 160, 22),
        ],
        "moving_platforms": [
            {"x": 1010, "y": 370, "w": 115, "h": 20, "axis": "y", "range": 95, "speed": 2.2},
            {"x": 1740, "y": 310, "w": 120, "h": 20, "axis": "x", "range": 120, "speed": 2.6},
            {"x": 2470, "y": 370, "w": 115, "h": 20, "axis": "x", "range": 100, "speed": 2.4},
        ],
        "spikes": [
            (680, 464, 64, 16),
            (1310, 464, 80, 16),
            (2100, 464, 80, 16),
            (2750, 464, 80, 16),
        ],
        "springs": [
            (375, 464),
            (920, 464),
            (2380, 464),
        ],
        "enemies": [
            {"x": 250, "y": 430, "min_x": 140, "max_x": 350},
            {"x": 790, "y": 430, "min_x": 755, "max_x": 900},
            {"x": 1450, "y": 430, "min_x": 1400, "max_x": 1590},
            {"x": 2230, "y": 430, "min_x": 2190, "max_x": 2360},
            {"x": 2920, "y": 430, "min_x": 2840, "max_x": 3080},
        ],
        "macca": [
            (285, 330), (475, 230), (785, 305), (1060, 290),
            (1420, 315), (1620, 215), (2220, 300), (2890, 315)
        ],
        "magatsuhi": [(360, 435), (880, 435), (1500, 435), (2300, 435), (2980, 435)],
        "goal_x": 3160,
        "boss": None,
    },
    {
        "name": "Level 4: Throne of Beelzebub",
        "map_title": "KAGUTSUCHI TOWER — THRONE OF BEELZEBUB",
        "map_desc": "Final showdown against the Lord of the Flies.",
        "map_pos": (785, 195),
        "bg": "boss_arena",
        "music": "boss",
        "base_time": 100,
        "platform_color": (82, 34, 72),
        "trim_color": (230, 115, 195),
        "platforms": [
            (0, 480, 960, 60),
            (110, 355, 165, 22),
            (398, 270, 165, 22),
            (685, 355, 165, 22),
        ],
        "moving_platforms": [],
        "spikes": [],
        "springs": [
            (45, 464),
            (885, 464),
        ],
        "enemies": [],
        "macca": [(185, 315), (475, 230), (760, 315)],
        "magatsuhi": [(260, 435), (480, 435), (700, 435)],
        "goal_x": None,
        "boss": {"x": 700, "y": 350, "min_x": 90, "max_x": 740},
    },
]


# -------------------- OPENING, BOSS INTRO, ENDING & CREDITS --------------------

OPENING_SLIDES = [
    {
        "bg": "jack_deal_1",
        "speaker": "SHINJUKU TERMINAL — JACK FROST",
        "title": "A SHADY OFFER IN THE VORTEX WORLD",
        "lines": [
            '"Hee-ho! Wanna buy some... hardcore Magatsuhi, ho?"',
            "In the ruined corridors of Tokyo, Jack Frost tries to fund",
            "his expedition to the Throne of Creation.",
        ],
        "accent": (110, 240, 170),
    },
    {
        "bg": "jack_deal_2",
        "speaker": "JACK FROST",
        "title": "NO REFUNDS IN THE DEMON WORLD!",
        "lines": [
            '"Buy it or I\'ll melt myself right here, ho!"',
            "Nobody is buying—and Jack Frost is running out of time!",
        ],
        "accent": (255, 220, 95),
    },
    {
        "bg": "jack_divorce",
        "speaker": "JACK FROST",
        "title": "THE REAL REASON FOR THE HEIST",
        "lines": [
            '"Help me pay for divorce papers, ho!"',
            "Desperate for Macca, Jack Frost sets out to raid Tokyo",
            "and claim Beelzebub's treasure hoard!",
        ],
        "accent": (165, 235, 185),
    },
    {
        "bg": "title",
        "speaker": "JACK FROST",
        "title": "THE HEE-HO EXPEDITION BEGINS!",
        "lines": [
            '"Time to dash across Tokyo and freeze Beelzebub, ho!"',
            "Armed with Bufu ice magic and nimble jumps, Jack Frost",
            "charges toward the Cathedral!",
        ],
        "accent": (110, 230, 255),
    },
]

BOSS_INTRO_SLIDE = {
    "bg": "beelzebub_intro",
    "speaker": "LORD OF THE FLIES — BEELZEBUB",
    "title": "TRIAL OF THE THRONE",
    "lines": [
        '"No, I would rather put your might to the test."',
        '"Show me the power upon which Lord Lucifer pins his hope!"',
    ],
    "accent": (125, 210, 255),
}

ENDING_SLIDES = [
    {
        "bg": "boss_arena",
        "speaker": "NARRATOR",
        "title": "THE LORD OF FLIES FALLS",
        "lines": [
            "With a final freezing strike, Beelzebub dissolves into",
            "swirling Magatsuhi across the shattered Cathedral floor.",
            "The oppressive demonic pressure over Tokyo lifts at last.",
        ],
        "accent": (235, 120, 200),
    },
    {
        "bg": "tokyo",
        "speaker": "JACK FROST",
        "title": "A NEW WORLD OF ICE & SNOW",
        "lines": [
            '"Hee-ho! The Throne of Creation is mine now, ho!"',
            "Guided by the gathered Macca and Magatsuhi, Jack Frost",
            "remakes the ruined wasteland into a chilly paradise for all.",
        ],
        "accent": (120, 225, 255),
    },
    {
        "bg": "ending_finale",
        "speaker": "ENDING — HEE-HO GENESIS",
        "title": "ALL DEMONS UNITED IN THE VORTEX WORLD!",
        "lines": [
            "From Jack Frost and Pyro Jack to Raidou and the Demi-fiend,",
            "the entire demon horde celebrates under the frosty sky!",
        ],
        "accent": (120, 255, 190),
    },
]

CREDITS_ENTRIES = [
    ("HEADER", "JACK FROST: DEMON DASH"),
    ("ROLE", "A Shin Megami Tensei Fan Platformer"),
    ("SPACE", ""),
    ("HEADER", "STARRING"),
    ("ROLE", "Jack Frost  —  The Hee-Ho Hero"),
    ("ROLE", "Pixie  —  Mischievous Fairy Patrol"),
    ("ROLE", "Beelzebub  —  Lord of the Flies"),
    ("SPACE", ""),
    ("HEADER", "STAGE LOCATIONS"),
    ("ROLE", "Level 1  —  Abandoned Tokyo"),
    ("ROLE", "Level 2  —  The Demon World"),
    ("ROLE", "Level 3  —  The Cathedral"),
    ("ROLE", "Level 4  —  Throne of Beelzebub"),
    ("SPACE", ""),
    ("HEADER", "GAME DESIGN & CODE"),
    ("ROLE", "Created & Directed by You"),
    ("ROLE", "Powered by Python & Pygame"),
    ("SPACE", ""),
    ("HEADER", "SPECIAL THANKS"),
    ("ROLE", "Atlus & Shin Megami Tensei"),
    ("ROLE", "Every Demon Hunter Who Played!"),
    ("SPACE", ""),
    ("HEADER", "HEE-HO!"),
]


# -------------------- GAME STATE & HELPERS --------------------

font_title = pygame.font.Font(None, 74)
font_large = pygame.font.Font(None, 52)
font_med = pygame.font.Font(None, 36)
font_small = pygame.font.Font(None, 26)
font_tiny = pygame.font.Font(None, 22)

# States: opening_reel, opening, menu, name_entry, world_map, settings, playing, paused, boss_intro, ending, credits, gameover, win
game_state = "opening_reel"
menu_index = 0
settings_index = 0
pause_index = 0

player_name = "JACK"
records = load_records()
progress = load_progress()
record_saved_this_run = False

# Press Turn Health System (4 glowing Press Turn icons)
MAX_PRESS_TURNS = 4
lives = MAX_PRESS_TURNS
turn_break_anim = 0.0
turn_break_slot = -1

# SMT MP & Magatsuhi Orb System
MAX_MP = 100
player_mp = MAX_MP
BUFU_MP_COST = 5
MAGATSUHI_MP_RESTORE = 20

# SMT Kagutsuchi Moon Phase System (0/8 NEW -> 1/8..7/8 -> 8/8 FULL -> 7/8..1/8 -> 0/8)
MOON_CYCLE = [
    (0, "NEW"),
    (1, "1/8"),
    (2, "2/8"),
    (3, "3/8"),
    (4, "HALF"),
    (5, "5/8"),
    (6, "6/8"),
    (7, "7/8"),
    (8, "FULL"),
    (7, "7/8"),
    (6, "6/8"),
    (5, "5/8"),
    (4, "HALF"),
    (3, "3/8"),
    (2, "2/8"),
    (1, "1/8"),
]
moon_cycle_idx = 2  # Starts at 2/8 waxing crescent just like SMT III & SMT V screenshots
moon_phase_timer = 0.0
MOON_STEP_SECONDS = 8.0  # Advances one moon phase every 8 seconds of active play
moon_flash_anim = 0.0

# World Map Walker state
map_selected_idx = 0
map_walker_x = float(LEVELS[0]["map_pos"][0])
map_walker_y = float(LEVELS[0]["map_pos"][1])
map_facing_right = True

# Screen Transition state (SMT diagonal/iris wipe)
transition_active = False
transition_phase = "in"  # "in" (covering screen) -> callback -> "out" (revealing screen)
transition_alpha = 0.0
transition_speed = 900.0
transition_callback = None

player_rect = pygame.Rect(80, 380, 44, 56)
vel_x = 0.0
vel_y = 0.0
facing_right = True
on_ground = False
invuln_timer = 0.0
bufu_cooldown = 0.0

score = 0
level_index = 0
level_start_time = 0.0
paused_elapsed = 0.0
pause_started_at = 0.0
camera_x = 0

static_platforms = []
moving_platforms = []
spikes = []
springs = []
enemies = []
macca_items = []
magatsuhi_orbs = []
projectiles = []
ice_particles = []
frost_rings = []
popups = []
boss = None

# Cutscene & Reel state
reel_cap = None
reel_timer = 0.0
reel_fps = 30.0
reel_frame_acc = 0.0
reel_surface = None

opening_slide_idx = 0
opening_timer = 0.0
boss_intro_timer = 0.0
ending_slide_idx = 0
ending_timer = 0.0
ending_snow = []
credits_scroll_y = float(BASE_HEIGHT + 40)
credits_from_ending = False


def draw_centered_text(text, y, font, color=(255, 255, 255)):
    surf = font.render(text, True, color)
    rect = surf.get_rect(center=(BASE_WIDTH // 2, y))
    screen.blit(surf, rect)


def start_transition(callback, speed=950.0):
    """Triggers a smooth SMT-style screen wipe before executing callback()."""
    global transition_active, transition_phase, transition_alpha, transition_speed, transition_callback
    if transition_active:
        return
    transition_active = True
    transition_phase = "in"
    transition_alpha = 0.0
    transition_speed = speed
    transition_callback = callback


def update_and_draw_transition(dt):
    global transition_active, transition_phase, transition_alpha, transition_callback
    if not transition_active:
        return

    if transition_phase == "in":
        transition_alpha += transition_speed * dt
        if transition_alpha >= 255.0:
            transition_alpha = 255.0
            if transition_callback:
                cb = transition_callback
                transition_callback = None
                cb()
            transition_phase = "out"
    elif transition_phase == "out":
        transition_alpha -= transition_speed * dt
        if transition_alpha <= 0.0:
            transition_alpha = 0.0
            transition_active = False
            return

    prog = transition_alpha / 255.0
    overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
    overlay.fill((6, 9, 22, int(transition_alpha)))
    screen.blit(overlay, (0, 0))

    # Glowing cyan/gold SMT slash bars sweeping across during transition
    bar_h = int(18 * prog)
    if bar_h > 0:
        pygame.draw.rect(screen, (95, 225, 255), (0, 0, BASE_WIDTH, bar_h))
        pygame.draw.rect(screen, (95, 225, 255), (0, BASE_HEIGHT - bar_h, BASE_WIDTH, bar_h))
        slash_x = int(BASE_WIDTH * (1.0 - prog)) if transition_phase == "in" else int(BASE_WIDTH * prog)
        pygame.draw.line(screen, (140, 240, 255), (slash_x, 0), (slash_x - 140, BASE_HEIGHT), 3)


def spawn_popup(world_x, world_y, text, color=(130, 235, 255), subtext=""):
    popups.append({
        "x": float(world_x),
        "y": float(world_y),
        "text": text,
        "subtext": subtext,
        "color": color,
        "timer": 0.95,
    })


def spawn_ice_trail(world_x, world_y):
    ice_particles.append({
        "x": float(world_x) + random.uniform(-4, 4),
        "y": float(world_y) + random.uniform(-5, 5),
        "vx": random.uniform(-1.2, 1.2),
        "vy": random.uniform(-1.5, 0.8),
        "size": random.uniform(2.5, 5.0),
        "life": random.uniform(0.22, 0.38),
        "max_life": 0.38,
        "color": random.choice([(130, 240, 255), (210, 250, 255), (80, 195, 255)]),
        "shard": False,
    })


def spawn_ice_shatter(world_x, world_y):
    """Spawns a burst of crystalline ice shards + expanding frost shockwave ring."""
    frost_rings.append({
        "x": float(world_x),
        "y": float(world_y),
        "radius": 6.0,
        "max_radius": 46.0,
        "life": 0.28,
        "max_life": 0.28,
    })
    for _ in range(16):
        angle = random.uniform(0, math.pi * 2)
        speed = random.uniform(2.5, 8.5)
        life = random.uniform(0.32, 0.58)
        ice_particles.append({
            "x": float(world_x),
            "y": float(world_y),
            "vx": math.cos(angle) * speed,
            "vy": math.sin(angle) * speed - 1.5,
            "size": random.uniform(4.0, 8.0),
            "life": life,
            "max_life": life,
            "color": random.choice([(110, 235, 255), (255, 255, 255), (75, 190, 255), (185, 248, 255)]),
            "shard": True,
            "rot": random.uniform(0, 6.28),
            "rot_speed": random.uniform(-10.0, 10.0),
        })


def cast_bufu():
    global bufu_cooldown, player_mp
    if bufu_cooldown > 0:
        return
    if player_mp < BUFU_MP_COST:
        spawn_popup(player_rect.centerx, player_rect.top - 14, "NO MP!", (255, 115, 130))
        return
    player_mp = max(0, player_mp - BUFU_MP_COST)
    bufu_cooldown = 0.32
    play_sfx("bufu")
    direction = 1 if facing_right else -1
    spawn_x = player_rect.right + 4 if facing_right else player_rect.left - 22
    projectiles.append({
        "rect": pygame.Rect(spawn_x, player_rect.centery - 9, 22, 18),
        "vx": direction * 11.5,
        "life": 0.85,
        "trail_acc": 0.0,
    })
    spawn_ice_trail(spawn_x + 10, player_rect.centery)


def close_reel():
    global reel_cap, reel_surface
    if reel_cap is not None:
        try:
            reel_cap.release()
        except Exception:
            pass
        reel_cap = None
    reel_surface = None


def _decode_cv2_frame_to_surface(frame_bgr):
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    fh, fw = frame_rgb.shape[:2]
    scale = min(BASE_WIDTH / fw, BASE_HEIGHT / fh)
    nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))
    resized = cv2.resize(frame_rgb, (nw, nh), interpolation=cv2.INTER_AREA)
    surf = pygame.image.frombuffer(resized.tobytes(), (nw, nh), "RGB")
    canvas = pygame.Surface((BASE_WIDTH, BASE_HEIGHT))
    canvas.fill((0, 0, 0))
    canvas.blit(surf, ((BASE_WIDTH - nw) // 2, (BASE_HEIGHT - nh) // 2))
    return canvas


def start_opening_movie():
    """Starts the SMT III Conception intro reel first, followed by the 4 opening story panels."""
    global game_state, reel_cap, reel_timer, reel_fps, reel_frame_acc, reel_surface
    global opening_slide_idx, opening_timer
    close_reel()
    reel_timer = 0.0
    reel_frame_acc = 0.0
    opening_slide_idx = 0
    opening_timer = 0.0
    play_music("title")
    video_path = INTRO_REEL_PATH or find_any_intro_video()
    if video_path:
        if not CV2_AVAILABLE:
            print("[WARN] opencv-python (cv2) is not installed! Install it with: pip install opencv-python")
        else:
            cap = cv2.VideoCapture(video_path)
            if cap.isOpened():
                ret, first_frame = cap.read()
                if ret and first_frame is not None:
                    reel_cap = cap
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    reel_fps = fps if fps and 1 < fps < 240 else 30.0
                    reel_surface = _decode_cv2_frame_to_surface(first_frame)
                    print(f"[OK] Playing intro reel video ({reel_fps:.1f} FPS): {video_path}")
                else:
                    print(f"[WARN] Opened '{video_path}' but could not read first frame.")
                    cap.release()
            else:
                print(f"[WARN] cv2.VideoCapture failed to open: {video_path}")
    game_state = "opening_reel"


def finish_opening_reel():
    """Finishes the intro reel and transitions to the opening story slides (jack_deal_1 -> jack_deal_2 -> jack_divorce -> title)."""
    def _to_slides():
        global game_state, opening_slide_idx, opening_timer
        close_reel()
        opening_slide_idx = 0
        opening_timer = 0.0
        game_state = "opening"
    start_transition(_to_slides, speed=1100.0)


def finish_opening_slides():
    """Finishes the opening story slides and transitions to the Main Menu."""
    def _to_menu():
        global game_state
        game_state = "menu"
    start_transition(_to_menu, speed=1100.0)


def start_credits(from_ending=False):
    def _to_credits():
        global game_state, credits_scroll_y, credits_from_ending
        credits_from_ending = from_ending
        game_state = "credits"
        credits_scroll_y = float(BASE_HEIGHT + 40)
        play_music("credits")
    start_transition(_to_credits, speed=950.0)


def open_world_map(initial_idx=0):
    def _to_map():
        global game_state, map_selected_idx, map_walker_x, map_walker_y
        map_selected_idx = max(0, min(len(LEVELS) - 1, initial_idx))
        tx, ty = LEVELS[map_selected_idx]["map_pos"]
        map_walker_x = float(tx)
        map_walker_y = float(ty)
        play_music("world_map")
        game_state = "world_map"
    start_transition(_to_map, speed=1050.0)


def start_new_game(start_level=0):
    def _begin():
        global lives, score, level_index, game_state, record_saved_this_run, turn_break_anim, turn_break_slot
        global player_mp
        lives = MAX_PRESS_TURNS
        player_mp = MAX_MP
        turn_break_anim = 0.0
        turn_break_slot = -1
        global moon_cycle_idx, moon_phase_timer, moon_flash_anim
        moon_cycle_idx = 2
        moon_phase_timer = 0.0
        moon_flash_anim = 0.0
        score = 0
        level_index = start_level
        record_saved_this_run = False
        load_level(start_level)
        if LEVELS[start_level]["boss"]:
            global pause_started_at, boss_intro_timer
            pause_started_at = time.time()
            boss_intro_timer = 0.0
            game_state = "boss_intro"
        else:
            game_state = "playing"
    start_transition(_begin, speed=1050.0)


def trigger_gameover():
    global game_state, records, record_saved_this_run
    game_state = "gameover"
    if not record_saved_this_run:
        records = save_record(player_name, score, cleared=False)
        record_saved_this_run = True


def start_ending_movie():
    def _to_ending():
        global game_state, ending_slide_idx, ending_timer, ending_snow, records, record_saved_this_run, progress
        if not record_saved_this_run:
            records = save_record(player_name, score, cleared=True)
            record_saved_this_run = True
        progress = save_progress(True)
        game_state = "ending"
        ending_slide_idx = 0
        ending_timer = 0.0
        ending_snow = [
            [random.uniform(0, BASE_WIDTH), random.uniform(0, BASE_HEIGHT), random.uniform(1.5, 4.0), random.uniform(35, 95)]
            for _ in range(70)
        ]
        play_music("ending")
    start_transition(_to_ending, speed=900.0)


def load_level(idx):
    global static_platforms, moving_platforms, spikes, springs, enemies, macca_items
    global projectiles, ice_particles, frost_rings, popups, boss
    global vel_x, vel_y, on_ground, invuln_timer, bufu_cooldown
    global level_start_time, paused_elapsed, camera_x

    data = LEVELS[idx]
    cfg = DIFFICULTY_CONFIG[settings["difficulty"]]

    static_platforms = [pygame.Rect(p) for p in data["platforms"]]
    moving_platforms = [
        {
            "rect": pygame.Rect(mplat["x"], mplat["y"], mplat["w"], mplat["h"]),
            "start_x": mplat["x"],
            "start_y": mplat["y"],
            "axis": mplat["axis"],
            "range": mplat["range"],
            "speed": mplat["speed"],
            "dir": 1,
            "dx": 0,
            "dy": 0,
        }
        for mplat in data["moving_platforms"]
    ]
    spikes = [pygame.Rect(s) for s in data["spikes"]]
    springs = [pygame.Rect(sx, sy, 32, 16) for sx, sy in data["springs"]]

    enemies = [
        {
            "rect": pygame.Rect(e["x"], e["y"], 44, 48),
            "min_x": e["min_x"],
            "max_x": e["max_x"],
            "dir": random.choice([-1, 1]),
            "speed": cfg["enemy_speed"],
            "bob_offset": random.uniform(0, 6.28),
        }
        for e in data["enemies"]
    ]
    macca_items = [pygame.Rect(x, y, 24, 24) for x, y in data["macca"]]
    magatsuhi_orbs = [pygame.Rect(x, y, 22, 22) for x, y in data.get("magatsuhi", [])]
    projectiles = []
    ice_particles = []
    frost_rings = []
    popups = []

    if data["boss"]:
        b = data["boss"]
        boss = {
            "rect": pygame.Rect(b["x"], b["y"], 130, 125),
            "min_x": b["min_x"],
            "max_x": b["max_x"],
            "dir": -1,
            "speed": cfg["enemy_speed"] * 1.25,
            "hp": cfg["boss_hp"],
            "max_hp": cfg["boss_hp"],
            "hurt_timer": 0.0,
        }
    else:
        boss = None

    player_rect.x = 80
    player_rect.y = 380
    vel_x = 0.0
    vel_y = 0.0
    on_ground = False
    invuln_timer = 0.0
    bufu_cooldown = 0.0
    camera_x = 0
    paused_elapsed = 0.0
    level_start_time = time.time()

    play_music(data["music"])


def damage_player():
    global lives, invuln_timer, vel_y, turn_break_anim, turn_break_slot
    if invuln_timer > 0:
        return
    play_sfx("hit")
    lives -= 1
    turn_break_slot = max(0, lives)
    turn_break_anim = 0.55
    invuln_timer = 1.5
    vel_y = -9.5
    spawn_popup(player_rect.centerx, player_rect.top - 14, "TURN LOST!", (255, 110, 120))
    if lives <= 0:
        trigger_gameover()


def respawn_from_pit():
    global lives, vel_x, vel_y, invuln_timer, turn_break_anim, turn_break_slot
    play_sfx("hit")
    lives -= 1
    turn_break_slot = max(0, lives)
    turn_break_anim = 0.55
    if lives <= 0:
        trigger_gameover()
        return
    player_rect.x = 80
    player_rect.y = 360
    vel_x = 0.0
    vel_y = 0.0
    invuln_timer = 1.5


def draw_press_turn_icons(start_x, center_y, current_turns, max_turns=4):
    """Draws the iconic SMT Press Turn beast emblems (from image_56b6be.png) for Jack Frost's health."""
    t = time.time()
    for i in range(max_turns):
        cx = start_x + i * 32
        cy = center_y
        active = i < current_turns
        breaking = (i == turn_break_slot and turn_break_anim > 0)

        if active:
            bob_y = int(1.5 * math.sin(t * 5.0 + i * 0.9))
            aura = pygame.Surface((34, 34), pygame.SRCALPHA)
            pygame.draw.circle(aura, (135, 100, 240, 65), (17, 17), 15)
            screen.blit(aura, (cx - 17, cy - 17 + bob_y))
            screen.blit(PRESS_TURN_ICON, (cx - 14, cy - 14 + bob_y))
        elif breaking:
            scale = 1.0 + (0.55 - turn_break_anim) * 1.1
            sz = max(4, int(28 * scale))
            flash_icon = pygame.transform.smoothscale(PRESS_TURN_ICON, (sz, sz))
            flash_icon.fill((255, 95, 125, int(255 * (turn_break_anim / 0.55))), special_flags=pygame.BLEND_RGBA_MULT)
            screen.blit(flash_icon, (cx - sz // 2, cy - sz // 2))
        else:
            screen.blit(PRESS_TURN_DIM, (cx - 14, cy - 14))


def draw_moon_widget(x, y):
    """Draws the SMT III / SMT V top-left Kagutsuchi Moon Phase counter capsule (e.g. 2/8, FULL, NEW)."""
    phase_num, phase_label = MOON_CYCLE[moon_cycle_idx]
    is_waning = moon_cycle_idx > 8
    is_full = phase_num == 8
    is_new = phase_num == 0

    # Sleek angled SMT III Nocturne / SMT V crescent pill capsule
    pill_w, pill_h = 132, 38
    pill_surf = pygame.Surface((pill_w, pill_h), pygame.SRCALPHA)

    # Outer metallic violet/blue gradient-like pill
    outer_pts = [(14, 2), (pill_w - 18, 2), (pill_w - 2, pill_h // 2), (pill_w - 18, pill_h - 2), (14, pill_h - 2), (2, pill_h // 2)]
    inner_pts = [(16, 5), (pill_w - 20, 5), (pill_w - 6, pill_h // 2), (pill_w - 20, pill_h - 5), (16, pill_h - 5), (6, pill_h // 2)]

    border_col = (255, 225, 115) if is_full else ((125, 155, 235) if not is_new else (95, 105, 145))
    if moon_flash_anim > 0:
        border_col = (255, 255, 255)

    pygame.draw.polygon(pill_surf, (18, 22, 46, 215), outer_pts)
    pygame.draw.polygon(pill_surf, border_col, outer_pts, 2)
    pygame.draw.polygon(pill_surf, (34, 42, 82, 195), inner_pts)
    screen.blit(pill_surf, (x, y))

    # Moon disc on the left side of the pill
    mcx, mcy = x + 23, y + pill_h // 2
    mr = 13

    # Subtle golden/white corona glow around the moon
    glow_r = mr + 4 + (int(2 * math.sin(time.time() * 6)) if is_full else 0)
    glow_surf = pygame.Surface((glow_r * 2 + 4, glow_r * 2 + 4), pygame.SRCALPHA)
    glow_alpha = 95 if is_full else (55 if phase_num > 0 else 25)
    glow_rgb = (255, 230, 120) if is_full else (210, 225, 255)
    pygame.draw.circle(glow_surf, (*glow_rgb, glow_alpha), (glow_r + 2, glow_r + 2), glow_r)
    screen.blit(glow_surf, (mcx - glow_r - 2, mcy - glow_r - 2))

    # Dark moon shadow base
    pygame.draw.circle(screen, (22, 24, 38), (mcx, mcy), mr)

    # Lit lunar fraction (0/8 to 8/8)
    if phase_num > 0:
        lit_col = (255, 238, 135) if is_full else (238, 235, 195)
        if phase_num == 8:
            pygame.draw.circle(screen, lit_col, (mcx, mcy), mr - 1)
        else:
            # Render accurate waxing/waning crescent or gibbous onto a small alpha surface
            msurf = pygame.Surface((mr * 2, mr * 2), pygame.SRCALPHA)
            frac = phase_num / 8.0
            for py in range(-mr + 1, mr):
                half_chord = math.sqrt(max(0.0, (mr - 1) ** 2 - py ** 2))
                if not is_waning:
                    # Waxing: lit from right edge toward left
                    x_right = mr + half_chord
                    x_left = mr + half_chord * (1.0 - 2.0 * frac)
                else:
                    # Waning: lit from left edge toward right
                    x_left = mr - half_chord
                    x_right = mr - half_chord * (1.0 - 2.0 * frac)
                if x_right > x_left:
                    pygame.draw.line(msurf, lit_col, (int(round(x_left)), mr + py), (int(round(x_right)), mr + py))
            screen.blit(msurf, (mcx - mr, mcy - mr))

    pygame.draw.circle(screen, (215, 225, 248), (mcx, mcy), mr, 1)

    # Phase fraction text (e.g. "2/8", "HALF", "FULL", "NEW")
    txt_col = (255, 235, 120) if is_full else ((155, 175, 210) if is_new else (245, 248, 255))
    lbl_shadow = font_small.render(phase_label, True, (8, 10, 22))
    lbl = font_small.render(phase_label, True, txt_col)
    screen.blit(lbl_shadow, (x + 46, y + 11))
    screen.blit(lbl, (x + 45, y + 10))


def draw_smt_hud(stage_name, remaining_time):
    """Draws an SMT III / SMT V inspired battle & exploration HUD."""
    # 1. Top-left Kagutsuchi Moon Phase counter + Stage subtitle
    draw_moon_widget(14, 10)
    stage_shadow = font_tiny.render(stage_name.upper(), True, (8, 10, 22))
    stage_lbl = font_tiny.render(stage_name.upper(), True, (185, 225, 255))
    screen.blit(stage_shadow, (19, 53))
    screen.blit(stage_lbl, (18, 52))

    # 2. Top-right Press Turn row + "PLAYER" header + Action/Time badge (like image_571bbb.jpg & image_571b9e.jpg)
    # Angled dark translucent backing strip on top-right
    tr_panel = pygame.Surface((420, 56), pygame.SRCALPHA)
    pygame.draw.polygon(tr_panel, (12, 16, 36, 175), [(28, 0), (420, 0), (420, 52), (0, 52)])
    pygame.draw.line(tr_panel, (115, 185, 255, 190), (28, 0), (0, 52), 2)
    pygame.draw.line(tr_panel, (115, 185, 255, 190), (0, 52), (420, 52), 2)
    screen.blit(tr_panel, (BASE_WIDTH - 420, 0))

    # 4 Press Turn icons
    draw_press_turn_icons(BASE_WIDTH - 375, 25, lives, MAX_PRESS_TURNS)

    # "PLAYER" tag + Time crystal badge on far right
    player_tag = font_tiny.render("PLAYER", True, (150, 215, 255))
    screen.blit(player_tag, (BASE_WIDTH - 242, 7))
    name_tag = font_small.render(player_name, True, (240, 248, 255))
    screen.blit(name_tag, (BASE_WIDTH - 242, 24))

    # Circular SMT V Action-style Time counter on the top-right corner
    tcx, tcy = BASE_WIDTH - 34, 26
    time_ring_col = (255, 95, 105) if remaining_time <= 15 else (110, 225, 255)
    pygame.draw.circle(screen, (16, 24, 48), (tcx, tcy), 21)
    pygame.draw.circle(screen, time_ring_col, (tcx, tcy), 21, 2)
    pygame.draw.circle(screen, (255, 255, 255), (tcx, tcy), 16, 1)
    t_str = str(remaining_time)
    t_surf = font_small.render(t_str, True, (255, 115, 120) if remaining_time <= 15 else (255, 255, 255))
    screen.blit(t_surf, t_surf.get_rect(center=(tcx, tcy + 1)))

    # 3. Bottom-right SMT Party/Status Card (Jack Frost portrait, HP/Turns bar, Macca, Bufu ready gauge)
    card_w, card_h = 228, 66
    cx, cy = BASE_WIDTH - card_w - 12, BASE_HEIGHT - card_h - 10
    card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
    pygame.draw.rect(card, (12, 18, 38, 195), (0, 0, card_w, card_h), border_radius=6)
    # Subtle green/cyan SMT V status tint bar at the top of the card
    pygame.draw.rect(card, (38, 145, 115, 160), (2, 2, card_w - 4, 18), border_top_left_radius=5, border_top_right_radius=5)
    pygame.draw.rect(card, (115, 215, 255, 210), (0, 0, card_w, card_h), 2, border_radius=6)
    screen.blit(card, (cx, cy))

    # Mini Jack Frost portrait inside card
    mini_portrait = pygame.transform.smoothscale(SPRITES["player"], (46, 54))
    screen.blit(mini_portrait, (cx + 6, cy + 6))

    # Card header: Name + Demon Race ("Fairy")
    screen.blit(font_tiny.render(player_name, True, (255, 255, 255)), (cx + 58, cy + 4))
    race_lbl = font_tiny.render("Fairy", True, (195, 255, 225))
    screen.blit(race_lbl, (cx + card_w - race_lbl.get_width() - 8, cy + 4))

    # HP / Press Turn bar (SMT green bar)
    screen.blit(font_tiny.render("HP", True, (135, 255, 185)), (cx + 58, cy + 25))
    hp_bar_x, hp_bar_y, hp_bar_w = cx + 84, cy + 28, 92
    pygame.draw.rect(screen, (22, 36, 48), (hp_bar_x, hp_bar_y, hp_bar_w, 7), border_radius=3)
    hp_fill = int(hp_bar_w * max(0, lives) / MAX_PRESS_TURNS)
    if hp_fill > 0:
        pygame.draw.rect(screen, (85, 245, 155), (hp_bar_x, hp_bar_y, hp_fill, 7), border_radius=3)
    hp_num = font_tiny.render(f"{lives}/{MAX_PRESS_TURNS}", True, (235, 255, 245))
    screen.blit(hp_num, (cx + card_w - hp_num.get_width() - 8, cy + 24))

    # MP gauge (0 - 100, Bufu costs 5 MP)
    screen.blit(font_tiny.render("MP", True, (125, 215, 255)), (cx + 58, cy + 43))
    mp_ratio = max(0.0, min(1.0, player_mp / MAX_MP))
    pygame.draw.rect(screen, (22, 32, 56), (hp_bar_x, cy + 46, 78, 7), border_radius=3)
    mp_fill = int(78 * mp_ratio)
    if mp_fill > 0:
        pygame.draw.rect(screen, (95, 205, 255), (hp_bar_x, cy + 46, mp_fill, 7), border_radius=3)

    mp_num = font_tiny.render(f"{player_mp}/{MAX_MP}", True, (205, 240, 255))
    screen.blit(mp_num, (cx + card_w - mp_num.get_width() - 8, cy + 42))

    # Top-center-left SMT Macca Emblem Pill (authentic SMT diamond-coin M symbol + higher Macca readout)
    mc_x, mc_y = 158, 12
    mc_pill = pygame.Surface((158, 34), pygame.SRCALPHA)
    pygame.draw.rect(mc_pill, (16, 20, 42, 205), (0, 0, 158, 34), border_radius=6)
    pygame.draw.rect(mc_pill, (245, 200, 75, 210), (0, 0, 158, 34), 2, border_radius=6)
    screen.blit(mc_pill, (mc_x, mc_y))
    draw_macca_symbol(mc_x + 18, mc_y + 17, 11)
    macca_val = font_small.render(f"{score:,}", True, (255, 232, 115))
    screen.blit(macca_val, (mc_x + 36, mc_y + 8))

    # 4. Bottom-left SMT Skill / Control prompt bar (like image_571b9e.jpg)
    help_bar = pygame.Surface((390, 26), pygame.SRCALPHA)
    pygame.draw.polygon(help_bar, (10, 14, 30, 175), [(0, 0), (374, 0), (390, 26), (0, 26)])
    pygame.draw.line(help_bar, (110, 195, 255, 170), (0, 0), (374, 0), 1)
    screen.blit(help_bar, (0, BASE_HEIGHT - 26))
    screen.blit(font_tiny.render("SPACE: Jump   |   X / Z: Bufu (Ice)   |   ESC: Pause", True, (215, 230, 250)), (12, BASE_HEIGHT - 21))


def draw_macca_symbol(cx, cy, r=12):
    """Draws the iconic Shin Megami Tensei Macca currency symbol (gold octagonal/diamond coin with central M glyph)."""
    # Outer octagonal gold coin rim
    oct_pts = []
    for i in range(8):
        ang = math.radians(22.5 + i * 45)
        oct_pts.append((cx + int(round(math.cos(ang) * r)), cy + int(round(math.sin(ang) * r))))
    pygame.draw.polygon(screen, (195, 135, 25), [(x + 1, y + 1) for x, y in oct_pts])
    pygame.draw.polygon(screen, (255, 212, 65), oct_pts)
    pygame.draw.polygon(screen, (255, 248, 185), oct_pts, 2)

    # Inner dark-gold diamond recess
    ir = max(4, int(r * 0.68))
    dia_pts = [(cx, cy - ir), (cx + ir, cy), (cx, cy + ir), (cx - ir, cy)]
    pygame.draw.polygon(screen, (135, 88, 14), dia_pts)
    pygame.draw.polygon(screen, (255, 235, 130), dia_pts, 1)

    # Stylized SMT 'M' rune inside the Macca coin
    mw = max(3, int(r * 0.42))
    mh = max(3, int(r * 0.38))
    m_pts = [
        (cx - mw, cy + mh),
        (cx - mw, cy - mh),
        (cx, cy + 1),
        (cx + mw, cy - mh),
        (cx + mw, cy + mh),
    ]
    pygame.draw.lines(screen, (255, 248, 195), False, m_pts, 2)


def draw_magatsuhi_orb(cx, cy, t):
    """Draws a floating yellow SMT V Magatsuhi orb that restores MP."""
    pulse = 2.0 * math.sin(t * 7.0 + cx * 0.04)
    r_outer = int(13 + pulse)
    glow = pygame.Surface((r_outer * 2 + 8, r_outer * 2 + 8), pygame.SRCALPHA)
    pygame.draw.circle(glow, (255, 225, 55, 75), (r_outer + 4, r_outer + 4), r_outer + 2)
    pygame.draw.circle(glow, (255, 240, 115, 145), (r_outer + 4, r_outer + 4), max(6, r_outer - 3))
    screen.blit(glow, (cx - r_outer - 4, cy - r_outer - 4))
    pygame.draw.circle(screen, (255, 215, 45), (cx, cy), 8)
    pygame.draw.circle(screen, (255, 255, 220), (cx - 2, cy - 2), 3)


def draw_terminal(gx, ground_y=480):
    """Draws the cylindrical SMT III Nocturne Terminal pillar with glowing blue rune bands & electric arcs (image_56a342.png)."""
    t = time.time()

    # Stepped circular stone/metal base pedestal
    pygame.draw.rect(screen, (52, 56, 68), (gx - 34, ground_y - 12, 68, 12), border_radius=3)
    pygame.draw.rect(screen, (78, 84, 98), (gx - 26, ground_y - 19, 52, 7), border_radius=2)
    pygame.draw.rect(screen, (112, 120, 138), (gx - 18, ground_y - 24, 36, 5), border_radius=2)

    # Glowing blue plasma core column (top & bottom necks)
    pygame.draw.rect(screen, (75, 165, 255), (gx - 8, ground_y - 118, 16, 94))
    pygame.draw.rect(screen, (185, 235, 255), (gx - 4, ground_y - 118, 8, 94))

    # Central dark metallic cylinder drum with 3 glowing blue rune tiers
    drum_rect = pygame.Rect(gx - 20, ground_y - 104, 40, 72)
    pygame.draw.rect(screen, (36, 44, 62), drum_rect, border_radius=4)
    pygame.draw.rect(screen, (95, 125, 175), drum_rect, 2, border_radius=4)

    # 3 tiers of scrolling glowing blue glyph matrices
    for tier in range(3):
        ty = drum_rect.top + 6 + tier * 23
        pygame.draw.rect(screen, (22, 48, 92), (drum_rect.left + 3, ty, drum_rect.width - 6, 17), border_radius=2)
        for col_i in range(6):
            gx_cell = drum_rect.left + 5 + col_i * 5
            flicker = 165 + int(85 * math.sin(t * 8.0 + tier * 1.7 + col_i * 1.1))
            rune_col = (70, min(255, flicker), 255)
            pygame.draw.rect(screen, rune_col, (gx_cell, ty + 3, 3, 5))
            pygame.draw.rect(screen, rune_col, (gx_cell, ty + 10, 3, 4))

    # Top overhead canopy disc
    pygame.draw.rect(screen, (62, 68, 82), (gx - 14, ground_y - 122, 28, 6), border_radius=2)
    pygame.draw.rect(screen, (88, 96, 114), (gx - 26, ground_y - 128, 52, 6), border_radius=3)
    pygame.draw.rect(screen, (125, 136, 158), (gx - 38, ground_y - 134, 76, 6), border_radius=3)

    # Crackling blue electric arcs around the cylinder
    for arc_i in range(3):
        phase = t * 9.0 + arc_i * 2.1
        side = -1 if arc_i % 2 == 0 else 1
        p1 = (gx + side * 18, ground_y - 96 + arc_i * 24)
        p2 = (gx + side * (25 + int(5 * math.sin(phase))), ground_y - 84 + arc_i * 22)
        p3 = (gx + side * 16, ground_y - 70 + arc_i * 20)
        pygame.draw.lines(screen, (95, 195, 255), False, [p1, p2, p3], 2)

    lbl = font_tiny.render("TERMINAL", True, (130, 215, 255))
    screen.blit(lbl, lbl.get_rect(center=(gx, ground_y - 148)))


def draw_smt3_vortex_reel(t):
    """Built-in SMT III: Nocturne Vortex World / Kagutsuchi intro reel animation."""
    screen.fill((6, 5, 14))
    cx, cy = BASE_WIDTH // 2, BASE_HEIGHT // 2 - 20

    pulse = 1.0 + 0.08 * math.sin(t * 5.0)
    for radius, col in [(135, (45, 18, 65)), (100, (95, 35, 95)), (68, (185, 85, 110)), (44, (255, 225, 180))]:
        pygame.draw.circle(screen, col, (cx, cy - 30), int(radius * pulse))

    for r in range(180, 560, 48):
        offset = int((t * 35) % 48)
        pygame.draw.circle(screen, (70, 45, 110), (cx, cy + 260), r + offset, 1)

    for angle_deg in range(-75, 80, 15):
        rad = math.radians(angle_deg - 90)
        bx = cx + int(math.cos(rad) * 210)
        by = cy + 160 + int(math.sin(rad) * 140)
        pygame.draw.rect(screen, (14, 12, 26), (bx - 12, by - 38, 24, 52))

    if t < 3.0:
        draw_centered_text("SHIN MEGAMI TENSEI III", 85, font_med, (215, 195, 245))
        draw_centered_text("NOCTURNE — THE CONCEPTION", 122, font_small, (255, 150, 175))
    else:
        draw_centered_text("THE VORTEX WORLD AWAKENS", 85, font_med, (130, 230, 255))
        draw_centered_text("ONLY ONE HERO CAN CLAIM THE THRONE...", 122, font_small, (255, 230, 120))


def get_menu_options():
    opts = ["New Game"]
    if progress.get("game_cleared", False):
        opts.append("Select Stage (Map)")
    opts.extend(["Opening Movie", "Credits", "Settings", "Quit"])
    return opts


# -------------------- MAIN LOOP --------------------

start_opening_movie()

while True:
    dt = clock.tick(FPS) / 1000.0
    if turn_break_anim > 0:
        turn_break_anim = max(0.0, turn_break_anim - dt)

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            close_reel()
            pygame.quit()
            sys.exit()

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F11:
                settings["fullscreen"] = not settings["fullscreen"]
                screen = create_screen()

            # Block navigation inputs mid-transition
            if transition_active:
                continue

            # -------- OPENING REEL INPUT --------
            if game_state == "opening_reel":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    finish_opening_reel()
                elif event.key == pygame.K_ESCAPE:
                    def _skip_to_menu():
                        global game_state
                        close_reel()
                        game_state = "menu"
                    start_transition(_skip_to_menu, speed=1100.0)

            # -------- OPENING SLIDES INPUT --------
            elif game_state == "opening":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    opening_slide_idx += 1
                    opening_timer = 0.0
                    if opening_slide_idx >= len(OPENING_SLIDES):
                        opening_slide_idx = len(OPENING_SLIDES) - 1
                        finish_opening_slides()
                elif event.key == pygame.K_ESCAPE:
                    finish_opening_slides()

            # -------- BOSS INTRO INPUT --------
            elif game_state == "boss_intro":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT, pygame.K_ESCAPE):
                    def _start_boss():
                        global game_state, paused_elapsed
                        paused_elapsed += time.time() - pause_started_at
                        game_state = "playing"
                    start_transition(_start_boss, speed=1200.0)

            # -------- CREDITS INPUT --------
            elif game_state == "credits":
                if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                    def _leave_credits():
                        global game_state
                        game_state = "win" if credits_from_ending else "menu"
                    start_transition(_leave_credits, speed=1000.0)

            # -------- MAIN MENU INPUT --------
            elif game_state == "menu":
                opts = get_menu_options()
                menu_index %= len(opts)
                if event.key in (pygame.K_UP, pygame.K_w):
                    menu_index = (menu_index - 1) % len(opts)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    menu_index = (menu_index + 1) % len(opts)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    chosen = opts[menu_index]
                    if chosen == "New Game":
                        def _to_name():
                            global game_state
                            game_state = "name_entry"
                        start_transition(_to_name, speed=1150.0)
                    elif chosen == "Select Stage (Map)":
                        open_world_map(0)
                    elif chosen == "Opening Movie":
                        start_transition(start_opening_movie, speed=1050.0)
                    elif chosen == "Credits":
                        start_credits(from_ending=False)
                    elif chosen == "Settings":
                        def _to_settings():
                            global game_state, settings_index
                            settings_index = 0
                            game_state = "settings"
                        start_transition(_to_settings, speed=1150.0)
                    elif chosen == "Quit":
                        pygame.quit()
                        sys.exit()

            # -------- SMT WORLD MAP STAGE SELECT INPUT --------
            elif game_state == "world_map":
                if event.key == pygame.K_ESCAPE:
                    def _back_menu():
                        global game_state
                        game_state = "menu"
                    start_transition(_back_menu, speed=1050.0)
                elif event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_UP, pygame.K_w):
                    map_selected_idx = (map_selected_idx - 1) % len(LEVELS)
                elif event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN, pygame.K_s):
                    map_selected_idx = (map_selected_idx + 1) % len(LEVELS)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    start_new_game(start_level=map_selected_idx)

            # -------- NAME ENTRY INPUT --------
            elif game_state == "name_entry":
                if event.key == pygame.K_ESCAPE:
                    def _back_from_name():
                        global game_state
                        game_state = "menu"
                    start_transition(_back_from_name, speed=1150.0)
                elif event.key == pygame.K_RETURN:
                    if not player_name.strip():
                        player_name = "JACK"
                    start_new_game(0)
                elif event.key == pygame.K_BACKSPACE:
                    player_name = player_name[:-1]
                else:
                    ch = event.unicode
                    if ch and ch.isprintable() and ord(ch) >= 32 and len(player_name) < 12:
                        player_name += ch.upper()

            # -------- SETTINGS INPUT --------
            elif game_state == "settings":
                if event.key in (pygame.K_UP, pygame.K_w):
                    settings_index = (settings_index - 1) % 5
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    settings_index = (settings_index + 1) % 5
                elif event.key == pygame.K_ESCAPE:
                    def _back_set():
                        global game_state
                        game_state = "menu"
                    start_transition(_back_set, speed=1150.0)
                elif event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d, pygame.K_RETURN):
                    step = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
                    if settings_index == 0:
                        settings["fullscreen"] = not settings["fullscreen"]
                        screen = create_screen()
                    elif settings_index == 1:
                        settings["music_volume"] = round(min(1.0, max(0.0, settings["music_volume"] + step * 0.1)), 1)
                        apply_audio_volumes()
                    elif settings_index == 2:
                        settings["sfx_volume"] = round(min(1.0, max(0.0, settings["sfx_volume"] + step * 0.1)), 1)
                    elif settings_index == 3:
                        diffs = ["Easy", "Normal", "Hard"]
                        idx = (diffs.index(settings["difficulty"]) + step) % len(diffs)
                        settings["difficulty"] = diffs[idx]
                    elif settings_index == 4 and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        def _back_set2():
                            global game_state
                            game_state = "menu"
                        start_transition(_back_set2, speed=1150.0)

            # -------- PLAYING INPUT --------
            elif game_state == "playing":
                if event.key == pygame.K_ESCAPE:
                    pause_started_at = time.time()
                    pause_index = 0
                    game_state = "paused"
                elif event.key in (pygame.K_SPACE, pygame.K_UP, pygame.K_w) and on_ground:
                    vel_y = -14.2
                    on_ground = False
                    play_sfx("jump")
                elif event.key in (pygame.K_x, pygame.K_z, pygame.K_j, pygame.K_LCTRL):
                    cast_bufu()

            # -------- PAUSE MENU INPUT --------
            elif game_state == "paused":
                if event.key == pygame.K_ESCAPE:
                    paused_elapsed += time.time() - pause_started_at
                    game_state = "playing"
                elif event.key in (pygame.K_UP, pygame.K_w):
                    pause_index = (pause_index - 1) % 3
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    pause_index = (pause_index + 1) % 3
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if pause_index == 0:
                        paused_elapsed += time.time() - pause_started_at
                        game_state = "playing"
                    elif pause_index == 1:
                        settings["fullscreen"] = not settings["fullscreen"]
                        screen = create_screen()
                    elif pause_index == 2:
                        def _quit_to_menu():
                            global game_state
                            play_music("title")
                            game_state = "menu"
                        start_transition(_quit_to_menu, speed=1050.0)

            # -------- ENDING MOVIE INPUT --------
            elif game_state == "ending":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    ending_slide_idx += 1
                    ending_timer = 0.0
                    if ending_slide_idx >= len(ENDING_SLIDES):
                        ending_slide_idx = len(ENDING_SLIDES) - 1
                        start_credits(from_ending=True)
                elif event.key == pygame.K_ESCAPE:
                    start_credits(from_ending=True)

            # -------- GAME OVER / WIN INPUT --------
            elif game_state in ("gameover", "win"):
                if event.key == pygame.K_RETURN:
                    start_new_game(0)
                elif event.key == pygame.K_m and progress.get("game_cleared", False):
                    open_world_map(level_index)
                elif event.key == pygame.K_ESCAPE:
                    def _to_menu_end():
                        global game_state
                        play_music("title")
                        game_state = "menu"
                    start_transition(_to_menu_end, speed=1050.0)

    # ==================== UPDATE & RENDER ====================

    if game_state == "opening_reel":
        reel_timer += dt
        if reel_cap is not None:
            reel_frame_acc += dt
            frame_step = 1.0 / reel_fps
            while reel_frame_acc >= frame_step:
                reel_frame_acc -= frame_step
                ret, frame = reel_cap.read()
                if not ret or frame is None:
                    if not transition_active:
                        finish_opening_reel()
                    break
                reel_surface = _decode_cv2_frame_to_surface(frame)

            if reel_surface is not None:
                screen.blit(reel_surface, (0, 0))
            else:
                draw_smt3_vortex_reel(reel_timer)
        else:
            if reel_timer >= 6.0 and not transition_active:
                finish_opening_reel()
            draw_smt3_vortex_reel(reel_timer)

        if game_state == "opening_reel":
            pygame.draw.rect(screen, (5, 7, 16), (0, BASE_HEIGHT - 36, BASE_WIDTH, 36))
            draw_centered_text("ENTER: Next Scene  |  ESC: Skip to Title", BASE_HEIGHT - 18, font_tiny, (180, 195, 225))

    elif game_state == "opening":
        opening_timer += dt
        if opening_timer >= 6.5 and not transition_active:
            opening_timer = 0.0
            opening_slide_idx += 1
            if opening_slide_idx >= len(OPENING_SLIDES):
                opening_slide_idx = len(OPENING_SLIDES) - 1
                finish_opening_slides()

        slide = OPENING_SLIDES[opening_slide_idx]
        bg = BACKGROUNDS[slide["bg"]]

        zoom = 1.0 + 0.05 * (opening_timer / 6.5)
        zw, zh = int(BASE_WIDTH * zoom), int(BASE_HEIGHT * zoom)
        scaled_bg = pygame.transform.smoothscale(bg, (zw, zh))
        screen.blit(scaled_bg, ((BASE_WIDTH - zw) // 2, (BASE_HEIGHT - zh) // 2))

        pygame.draw.rect(screen, (5, 7, 16), (0, 0, BASE_WIDTH, 42))
        pygame.draw.rect(screen, (5, 7, 16), (0, BASE_HEIGHT - 158, BASE_WIDTH, 158))
        pygame.draw.line(screen, slide["accent"], (0, BASE_HEIGHT - 158), (BASE_WIDTH, BASE_HEIGHT - 158), 2)

        if slide["bg"] == "title":
            portrait = pygame.transform.smoothscale(SPRITES["player"], (95, 112))
            screen.blit(portrait, (55, BASE_HEIGHT - 138))
            text_x = 180
        else:
            text_x = 70

        screen.blit(font_small.render(slide["speaker"], True, slide["accent"]), (text_x, BASE_HEIGHT - 144))
        screen.blit(font_med.render(slide["title"], True, (255, 255, 255)), (text_x, BASE_HEIGHT - 116))

        chars_visible = int(opening_timer * 44)
        for idx, line in enumerate(slide["lines"]):
            shown = line[:max(0, chars_visible)]
            chars_visible -= len(line)
            screen.blit(font_small.render(shown, True, (220, 230, 245)), (text_x, BASE_HEIGHT - 78 + idx * 24))

        screen.blit(font_small.render("ENTER: Next  |  ESC: Skip Intro", True, (150, 165, 195)), (BASE_WIDTH - 265, 12))

    elif game_state == "boss_intro":
        boss_intro_timer += dt
        if boss_intro_timer >= 6.0 and not transition_active:
            def _auto_boss():
                global game_state, paused_elapsed
                paused_elapsed += time.time() - pause_started_at
                game_state = "playing"
            start_transition(_auto_boss, speed=1200.0)

        bg = BACKGROUNDS[BOSS_INTRO_SLIDE["bg"]]
        zoom = 1.0 + 0.05 * (boss_intro_timer / 6.0)
        zw, zh = int(BASE_WIDTH * zoom), int(BASE_HEIGHT * zoom)
        scaled_bg = pygame.transform.smoothscale(bg, (zw, zh))
        screen.blit(scaled_bg, ((BASE_WIDTH - zw) // 2, (BASE_HEIGHT - zh) // 2))

        pygame.draw.rect(screen, (5, 7, 16), (0, 0, BASE_WIDTH, 42))
        pygame.draw.rect(screen, (5, 7, 16), (0, BASE_HEIGHT - 142, BASE_WIDTH, 142))
        pygame.draw.line(screen, BOSS_INTRO_SLIDE["accent"], (0, BASE_HEIGHT - 142), (BASE_WIDTH, BASE_HEIGHT - 142), 2)

        screen.blit(font_small.render(BOSS_INTRO_SLIDE["speaker"], True, BOSS_INTRO_SLIDE["accent"]), (65, BASE_HEIGHT - 128))
        screen.blit(font_med.render(BOSS_INTRO_SLIDE["title"], True, (255, 255, 255)), (65, BASE_HEIGHT - 100))

        chars_visible = int(boss_intro_timer * 46)
        for idx, line in enumerate(BOSS_INTRO_SLIDE["lines"]):
            shown = line[:max(0, chars_visible)]
            chars_visible -= len(line)
            screen.blit(font_small.render(shown, True, (225, 235, 250)), (65, BASE_HEIGHT - 64 + idx * 25))

        screen.blit(font_small.render("ENTER: Fight!  |  ESC: Skip", True, (150, 165, 195)), (BASE_WIDTH - 235, 12))

    elif game_state == "credits":
        screen.blit(BACKGROUNDS["ending_finale"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((8, 10, 24, 195))
        screen.blit(overlay, (0, 0))

        keys = pygame.key.get_pressed()
        scroll_speed = 115.0 if (keys[pygame.K_DOWN] or keys[pygame.K_s]) else 48.0
        credits_scroll_y -= scroll_speed * dt

        y_cursor = credits_scroll_y
        for kind, text in CREDITS_ENTRIES:
            if kind == "SPACE":
                y_cursor += 32
                continue
            if -40 <= y_cursor <= BASE_HEIGHT + 40:
                if kind == "HEADER":
                    draw_centered_text(text, int(y_cursor), font_med, (120, 225, 255))
                else:
                    draw_centered_text(text, int(y_cursor), font_small, (235, 240, 250))
            y_cursor += 36

        if y_cursor < -40 and not transition_active:
            def _end_cred():
                global game_state
                game_state = "win" if credits_from_ending else "menu"
            start_transition(_end_cred, speed=1000.0)

        pygame.draw.rect(screen, (6, 8, 18), (0, 0, BASE_WIDTH, 40))
        pygame.draw.rect(screen, (6, 8, 18), (0, BASE_HEIGHT - 38, BASE_WIDTH, 38))
        draw_centered_text("Hold DOWN to Fast-Forward  |  ENTER / ESC: Continue", BASE_HEIGHT - 19, font_tiny, (175, 190, 220))

    elif game_state == "menu":
        screen.blit(BACKGROUNDS["title"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((8, 10, 26, 165))
        screen.blit(overlay, (0, 0))

        draw_centered_text("JACK FROST", 62, font_title, (120, 225, 255))
        draw_centered_text("DEMON DASH", 110, font_large, (255, 255, 255))

        options = get_menu_options()
        menu_index %= len(options)
        spacing = 32 if len(options) >= 6 else 36
        for i, label in enumerate(options):
            color = (255, 230, 95) if i == menu_index else (215, 220, 240)
            prefix = "> " if i == menu_index else "  "
            draw_centered_text(prefix + label, 160 + i * spacing, font_med, color)

        if records:
            box_rect = pygame.Rect(BASE_WIDTH // 2 - 220, 368, 440, 118)
            box_surf = pygame.Surface((box_rect.width, box_rect.height), pygame.SRCALPHA)
            box_surf.fill((12, 16, 36, 185))
            screen.blit(box_surf, box_rect.topleft)
            pygame.draw.rect(screen, (110, 200, 255), box_rect, 1, border_radius=6)
            draw_centered_text("TOP MACCA RECORDS", 384, font_tiny, (255, 220, 95))
            for idx, rec in enumerate(records[:4]):
                row = f"{idx + 1}. {rec['name']:<12}  {rec['macca']} Macca  [{rec['difficulty']}]"
                draw_centered_text(row, 406 + idx * 20, font_tiny, (220, 230, 245))

        draw_centered_text("Arrows/WASD: Move | Space: Jump | X/Z: Bufu | F11: Fullscreen", 514, font_tiny, (180, 190, 220))

    elif game_state == "world_map":
        # SMT III / V Style Overworld Vortex Map with walkable Jack Frost cursor
        screen.fill((10, 12, 24))
        t = time.time()

        # Subtle Vortex World radar grid & curved horizon arcs
        for gx in range(0, BASE_WIDTH, 48):
            pygame.draw.line(screen, (20, 28, 52), (gx, 0), (gx, BASE_HEIGHT), 1)
        for gy in range(0, BASE_HEIGHT, 48):
            pygame.draw.line(screen, (20, 28, 52), (0, gy), (BASE_WIDTH, gy), 1)

        pygame.draw.circle(screen, (28, 36, 70), (BASE_WIDTH // 2, BASE_HEIGHT + 160), 470, 2)
        pygame.draw.circle(screen, (22, 28, 56), (BASE_WIDTH // 2, BASE_HEIGHT + 160), 340, 1)

        # Kagutsuchi beacon in top-right sky
        pygame.draw.circle(screen, (45, 70, 125), (845, 95), 36)
        pygame.draw.circle(screen, (130, 225, 255), (845, 95), 22)

        # Smoothly walk Jack Frost along the Leyline path toward the selected node
        tx, ty = LEVELS[map_selected_idx]["map_pos"]
        dx = tx - map_walker_x
        dy = ty - map_walker_y
        dist = math.hypot(dx, dy)
        if dist > 2.0:
            step = min(dist, 360.0 * dt)
            map_walker_x += (dx / dist) * step
            map_walker_y += (dy / dist) * step
            if abs(dx) > 1.0:
                map_facing_right = dx > 0
        else:
            map_walker_x, map_walker_y = float(tx), float(ty)

        # Draw glowing Leyline roads connecting the 4 areas
        for idx in range(len(LEVELS) - 1):
            p1 = LEVELS[idx]["map_pos"]
            p2 = LEVELS[idx + 1]["map_pos"]
            pygame.draw.line(screen, (35, 85, 130), p1, p2, 8)
            pygame.draw.line(screen, (105, 225, 255), p1, p2, 2)
            # Animated Magatsuhi pulse traveling along the road
            prog = (t * 0.7 + idx * 0.3) % 1.0
            px = int(p1[0] + (p2[0] - p1[0]) * prog)
            py = int(p1[1] + (p2[1] - p1[1]) * prog)
            pygame.draw.circle(screen, (200, 250, 255), (px, py), 4)

        # Draw each playable area node
        for idx, lvl in enumerate(LEVELS):
            nx, ny = lvl["map_pos"]
            selected = (idx == map_selected_idx)
            node_col = (255, 225, 95) if selected else (95, 220, 255)
            ring_r = 22 + int(3 * math.sin(t * 6)) if selected else 16

            pygame.draw.circle(screen, (16, 22, 44), (nx, ny), ring_r)
            pygame.draw.circle(screen, node_col, (nx, ny), ring_r, 3 if selected else 2)
            pygame.draw.circle(screen, node_col, (nx, ny), 6)

            tag = font_tiny.render(f"AREA 0{idx + 1}", True, node_col)
            screen.blit(tag, tag.get_rect(center=(nx, ny + 32)))

        # Draw Jack Frost walking on the map!
        bob = int(3 * abs(math.sin(t * 10))) if dist > 2.0 else int(2 * math.sin(t * 4))
        walker_sprite = pygame.transform.smoothscale(SPRITES["player"], (44, 52))
        if not map_facing_right:
            walker_sprite = pygame.transform.flip(walker_sprite, True, False)
        screen.blit(walker_sprite, (int(map_walker_x) - 22, int(map_walker_y) - 54 - bob))

        # Top & Bottom SMT HUD bars
        pygame.draw.rect(screen, (6, 8, 18), (0, 0, BASE_WIDTH, 48))
        pygame.draw.line(screen, (95, 220, 255), (0, 48), (BASE_WIDTH, 48), 2)
        screen.blit(font_med.render("VORTEX WORLD — STAGE SELECT", True, (125, 230, 255)), (24, 12))

        sel_lvl = LEVELS[map_selected_idx]
        pygame.draw.rect(screen, (6, 8, 18), (0, BASE_HEIGHT - 102, BASE_WIDTH, 102))
        pygame.draw.line(screen, (255, 225, 95), (0, BASE_HEIGHT - 102), (BASE_WIDTH, BASE_HEIGHT - 102), 2)
        screen.blit(font_med.render(sel_lvl["map_title"], True, (255, 230, 105)), (28, BASE_HEIGHT - 90))
        screen.blit(font_small.render(sel_lvl["map_desc"], True, (215, 225, 245)), (28, BASE_HEIGHT - 56))
        screen.blit(font_tiny.render("LEFT/RIGHT: Walk Between Areas  |  ENTER: Enter Area  |  ESC: Main Menu", True, (155, 175, 210)), (28, BASE_HEIGHT - 26))

    elif game_state == "name_entry":
        screen.blit(BACKGROUNDS["title"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((8, 10, 26, 185))
        screen.blit(overlay, (0, 0))

        draw_centered_text("ENTER YOUR NAME", 145, font_large, (120, 225, 255))
        draw_centered_text("Your Macca record will be saved under this name", 195, font_small, (200, 210, 235))

        input_box = pygame.Rect(BASE_WIDTH // 2 - 190, 240, 380, 58)
        pygame.draw.rect(screen, (18, 24, 52), input_box, border_radius=8)
        pygame.draw.rect(screen, (120, 225, 255), input_box, 2, border_radius=8)

        cursor = "_" if int(time.time() * 2.5) % 2 == 0 else ""
        draw_centered_text(player_name + cursor, 269, font_large, (255, 235, 110))

        draw_centered_text("Type Name (Max 12 chars)  |  ENTER: Start  |  ESC: Back", 355, font_small, (180, 195, 225))

    elif game_state == "settings":
        screen.blit(BACKGROUNDS["cathedral"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 12, 30, 190))
        screen.blit(overlay, (0, 0))

        draw_centered_text("SETTINGS", 90, font_large, (120, 225, 255))

        items = [
            f"Display Mode: {'Fullscreen' if settings['fullscreen'] else 'Windowed'}",
            f"Music Volume: {int(settings['music_volume'] * 100)}%",
            f"SFX Volume: {int(settings['sfx_volume'] * 100)}%",
            f"Difficulty: {settings['difficulty']}",
            "Back to Main Menu",
        ]
        for i, text in enumerate(items):
            color = (255, 230, 95) if i == settings_index else (220, 225, 240)
            prefix = "> " if i == settings_index else "  "
            draw_centered_text(prefix + text, 190 + i * 52, font_med, color)

        draw_centered_text("Left/Right to adjust | Enter to select | ESC to return", 490, font_small, (170, 180, 210))

    elif game_state == "playing":
        data = LEVELS[level_index]
        cfg = DIFFICULTY_CONFIG[settings["difficulty"]]

        if invuln_timer > 0:
            invuln_timer = max(0.0, invuln_timer - dt)
        if bufu_cooldown > 0:
            bufu_cooldown = max(0.0, bufu_cooldown - dt)
        if moon_flash_anim > 0:
            moon_flash_anim = max(0.0, moon_flash_anim - dt)

        moon_phase_timer += dt
        if moon_phase_timer >= MOON_STEP_SECONDS:
            moon_phase_timer -= MOON_STEP_SECONDS
            moon_cycle_idx = (moon_cycle_idx + 1) % len(MOON_CYCLE)
            moon_flash_anim = 0.45
            _, m_lbl = MOON_CYCLE[moon_cycle_idx]
            if m_lbl == "FULL":
                spawn_popup(player_rect.centerx, player_rect.top - 22, "FULL KAGUTSUCHI!", (255, 235, 115), "+2,500 Macca")
                score += 2500
            elif m_lbl == "NEW":
                spawn_popup(player_rect.centerx, player_rect.top - 22, "NEW MOON", (165, 190, 245))

        level_time_limit = max(45, data["base_time"] + cfg["time_bonus"])
        elapsed = (time.time() - level_start_time) - paused_elapsed
        remaining_time = max(0, level_time_limit - int(elapsed))
        if remaining_time <= 0:
            trigger_gameover()

        for mplat in moving_platforms:
            r = mplat["rect"]
            old_x, old_y = r.x, r.y
            if mplat["axis"] == "x":
                r.x += int(round(mplat["dir"] * mplat["speed"]))
                if r.x >= mplat["start_x"] + mplat["range"]:
                    r.x = mplat["start_x"] + mplat["range"]
                    mplat["dir"] = -1
                elif r.x <= mplat["start_x"] - mplat["range"]:
                    r.x = mplat["start_x"] - mplat["range"]
                    mplat["dir"] = 1
            else:
                r.y += int(round(mplat["dir"] * mplat["speed"]))
                if r.y >= mplat["start_y"] + mplat["range"]:
                    r.y = mplat["start_y"] + mplat["range"]
                    mplat["dir"] = -1
                elif r.y <= mplat["start_y"] - mplat["range"]:
                    r.y = mplat["start_y"] - mplat["range"]
                    mplat["dir"] = 1
            mplat["dx"] = r.x - old_x
            mplat["dy"] = r.y - old_y

        all_platforms = static_platforms + [mplat["rect"] for mplat in moving_platforms]

        keys = pygame.key.get_pressed()
        accel = 0.65
        friction = 0.84
        max_speed = 6.2

        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            vel_x = max(-max_speed, vel_x - accel)
            facing_right = False
        elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            vel_x = min(max_speed, vel_x + accel)
            facing_right = True
        else:
            vel_x *= friction
            if abs(vel_x) < 0.15:
                vel_x = 0.0

        previous_bottom = player_rect.bottom

        player_rect.x += int(round(vel_x))
        if player_rect.left < 0:
            player_rect.left = 0
            vel_x = 0.0
        if data["boss"] and player_rect.right > BASE_WIDTH:
            player_rect.right = BASE_WIDTH
            vel_x = 0.0

        for plat in all_platforms:
            if player_rect.colliderect(plat):
                if vel_x > 0:
                    player_rect.right = plat.left
                elif vel_x < 0:
                    player_rect.left = plat.right
                vel_x = 0.0

        vel_y = min(16.0, vel_y + 0.65)
        player_rect.y += int(round(vel_y))
        on_ground = False

        for plat in all_platforms:
            if player_rect.colliderect(plat):
                if vel_y > 0:
                    player_rect.bottom = plat.top
                    vel_y = 0.0
                    on_ground = True
                elif vel_y < 0:
                    player_rect.top = plat.bottom
                    vel_y = 0.0

        if on_ground:
            foot_probe = player_rect.move(0, 2)
            for mplat in moving_platforms:
                if foot_probe.colliderect(mplat["rect"]):
                    player_rect.x += mplat["dx"]
                    player_rect.y += mplat["dy"]

        for sp in springs:
            if player_rect.colliderect(sp) and vel_y >= 0:
                player_rect.bottom = sp.top
                vel_y = -18.5
                on_ground = False
                play_sfx("jump")

        for spk in spikes:
            if player_rect.colliderect(spk):
                damage_player()

        if player_rect.top > BASE_HEIGHT + 40:
            respawn_from_pit()

        for coin in macca_items[:]:
            if player_rect.colliderect(coin):
                macca_items.remove(coin)
                score += 500
                play_sfx("macca")
                spawn_popup(coin.centerx, coin.top - 6, "+500 MACCA", (255, 225, 95))

        for orb in magatsuhi_orbs[:]:
            if player_rect.colliderect(orb):
                magatsuhi_orbs.remove(orb)
                gained = min(MAX_MP - player_mp, MAGATSUHI_MP_RESTORE)
                player_mp = min(MAX_MP, player_mp + MAGATSUHI_MP_RESTORE)
                play_sfx("macca")
                lbl = f"+{gained} MP" if gained > 0 else "MP MAX!"
                spawn_popup(orb.centerx, orb.top - 8, lbl, (255, 240, 95), "MAGATSUHI")
                # In the Beelzebub boss fight, replenish Magatsuhi orbs if all are collected so you never get soft-locked on MP
                if data["boss"] and not magatsuhi_orbs:
                    magatsuhi_orbs.extend([pygame.Rect(x, y, 22, 22) for x, y in data.get("magatsuhi", [])])

        # Update Bufu projectiles + trail particles + shatter effects
        for proj in projectiles[:]:
            proj["rect"].x += int(round(proj["vx"]))
            proj["life"] -= dt
            proj["trail_acc"] += dt
            if proj["trail_acc"] >= 0.025:
                proj["trail_acc"] = 0.0
                spawn_ice_trail(proj["rect"].centerx, proj["rect"].centery)

            if proj["life"] <= 0:
                spawn_ice_shatter(proj["rect"].centerx, proj["rect"].centery)
                projectiles.remove(proj)
                continue

            if any(proj["rect"].colliderect(p) for p in all_platforms):
                spawn_ice_shatter(proj["rect"].centerx, proj["rect"].centery)
                projectiles.remove(proj)
                continue

            hit_enemy = False
            for enemy in enemies[:]:
                if proj["rect"].colliderect(enemy["rect"]):
                    spawn_ice_shatter(enemy["rect"].centerx, enemy["rect"].centery)
                    enemies.remove(enemy)
                    score += 1000
                    play_sfx("stomp")
                    spawn_popup(enemy["rect"].centerx, enemy["rect"].top - 10, "WEAK!", (115, 240, 255), "+1,000 Macca")
                    hit_enemy = True
                    break
            if hit_enemy:
                projectiles.remove(proj)
                continue

            if boss and proj["rect"].colliderect(boss["rect"]):
                spawn_ice_shatter(proj["rect"].centerx, proj["rect"].centery)
                projectiles.remove(proj)
                if boss["hurt_timer"] <= 0:
                    boss["hp"] -= 1
                    boss["hurt_timer"] = 0.55
                    boss["speed"] += 0.35
                    score += 1500
                    play_sfx("stomp")
                    spawn_popup(boss["rect"].centerx, boss["rect"].top - 12, "WEAK!", (115, 240, 255), "+1,500 Macca")
                    if boss["hp"] <= 0 and not transition_active:
                        score += remaining_time * 50
                        start_ending_movie()

        # Update ice particles & frost rings
        for pt in ice_particles[:]:
            pt["x"] += pt["vx"]
            pt["y"] += pt["vy"]
            if pt["shard"]:
                pt["vy"] += 0.25
                pt["rot"] += pt["rot_speed"] * dt
            pt["life"] -= dt
            if pt["life"] <= 0:
                ice_particles.remove(pt)

        for ring in frost_rings[:]:
            ring["life"] -= dt
            prog = 1.0 - max(0.0, ring["life"] / ring["max_life"])
            ring["radius"] = 6.0 + (ring["max_radius"] - 6.0) * prog
            if ring["life"] <= 0:
                frost_rings.remove(ring)

        for pop in popups[:]:
            pop["y"] -= 42 * dt
            pop["timer"] -= dt
            if pop["timer"] <= 0:
                popups.remove(pop)

        for enemy in enemies[:]:
            er = enemy["rect"]
            er.x += int(round(enemy["dir"] * enemy["speed"]))
            if er.x <= enemy["min_x"]:
                er.x = enemy["min_x"]
                enemy["dir"] = 1
            elif er.x >= enemy["max_x"]:
                er.x = enemy["max_x"]
                enemy["dir"] = -1

            if player_rect.colliderect(er):
                if vel_y > 0 and previous_bottom <= er.top + 14:
                    enemies.remove(enemy)
                    vel_y = -10.5
                    score += 1000
                    play_sfx("stomp")
                    spawn_popup(er.centerx, er.top - 10, "+1,000 Macca", (255, 230, 120))
                else:
                    damage_player()

        if boss:
            br = boss["rect"]
            if boss["hurt_timer"] > 0:
                boss["hurt_timer"] = max(0.0, boss["hurt_timer"] - dt)

            br.x += int(round(boss["dir"] * boss["speed"]))
            if br.x <= boss["min_x"]:
                br.x = boss["min_x"]
                boss["dir"] = 1
            elif br.x >= boss["max_x"]:
                br.x = boss["max_x"]
                boss["dir"] = -1

            if player_rect.colliderect(br):
                if vel_y > 0 and previous_bottom <= br.top + 22 and boss["hurt_timer"] <= 0:
                    boss["hp"] -= 1
                    boss["hurt_timer"] = 0.7
                    boss["speed"] += 0.5
                    vel_y = -13.0
                    score += 2000
                    play_sfx("stomp")
                    spawn_popup(br.centerx, br.top - 12, "+2,000 Macca", (255, 230, 120))
                    if boss["hp"] <= 0 and not transition_active:
                        score += remaining_time * 50
                        start_ending_movie()
                else:
                    damage_player()

        # Reach Terminal at end of stage -> smooth transition to next stage
        if data["goal_x"] and abs(player_rect.centerx - data["goal_x"]) <= 28 and not transition_active:
            score += remaining_time * 50
            next_idx = level_index + 1
            if next_idx < len(LEVELS):
                def _advance_level(target=next_idx):
                    global level_index, game_state, pause_started_at, boss_intro_timer
                    level_index = target
                    load_level(level_index)
                    if LEVELS[level_index]["boss"]:
                        pause_started_at = time.time()
                        boss_intro_timer = 0.0
                        game_state = "boss_intro"
                start_transition(_advance_level, speed=1100.0)
            else:
                start_ending_movie()

        if data["boss"]:
            camera_x = 0
        else:
            target_cam = max(0, player_rect.centerx - BASE_WIDTH // 2)
            camera_x += int((target_cam - camera_x) * 0.15)

        bg = BACKGROUNDS[data["bg"]]
        parallax_x = -(camera_x // 4) % BASE_WIDTH
        screen.blit(bg, (parallax_x - BASE_WIDTH, 0))
        screen.blit(bg, (parallax_x, 0))

        tint = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        tint.fill((0, 0, 0, 50))
        screen.blit(tint, (0, 0))

        for plat in static_platforms:
            r = plat.move(-camera_x, 0)
            if r.right < 0 or r.left > BASE_WIDTH:
                continue
            pygame.draw.rect(screen, data["platform_color"], r, border_radius=4)
            pygame.draw.rect(screen, data["trim_color"], (r.x, r.y, r.width, 6), border_radius=3)

        for mplat in moving_platforms:
            r = mplat["rect"].move(-camera_x, 0)
            if r.right < 0 or r.left > BASE_WIDTH:
                continue
            pygame.draw.rect(screen, (95, 110, 145), r, border_radius=5)
            pygame.draw.rect(screen, (140, 230, 255), (r.x, r.y, r.width, 5), border_radius=3)

        for spk in spikes:
            r = spk.move(-camera_x, 0)
            if r.right < 0 or r.left > BASE_WIDTH:
                continue
            tooth_w = 16
            for tx in range(r.left, r.right, tooth_w):
                pts = [(tx, r.bottom), (tx + tooth_w // 2, r.top), (tx + tooth_w, r.bottom)]
                pygame.draw.polygon(screen, (235, 65, 85), pts)
                pygame.draw.polygon(screen, (255, 200, 210), pts, 1)

        for sp in springs:
            r = sp.move(-camera_x, 0)
            if r.right < 0 or r.left > BASE_WIDTH:
                continue
            pygame.draw.rect(screen, (60, 65, 85), (r.x + 4, r.y + 6, r.width - 8, 10))
            pygame.draw.rect(screen, (255, 95, 70), (r.x, r.y, r.width, 7), border_radius=3)

        now_t = time.time()
        for coin in macca_items:
            r = coin.move(-camera_x, 0)
            bob = int(2 * math.sin(now_t * 5.5 + coin.x * 0.05))
            draw_macca_symbol(r.centerx, r.centery + bob, 12)

        for orb in magatsuhi_orbs:
            r = orb.move(-camera_x, 0)
            bob = int(3 * math.sin(now_t * 6.5 + orb.x * 0.07))
            draw_magatsuhi_orb(r.centerx, r.centery + bob, now_t)

        if data["goal_x"]:
            draw_terminal(data["goal_x"] - camera_x, 480)

        for enemy in enemies:
            er = enemy["rect"].move(-camera_x, 0)
            bob = int(4 * math.sin(time.time() * 6 + enemy["bob_offset"]))
            sprite = SPRITES["pixie"]
            if enemy["dir"] < 0:
                sprite = pygame.transform.flip(sprite, True, False)
            screen.blit(sprite, (er.x - 2, er.y - 4 + bob))

        if boss:
            br = boss["rect"].move(-camera_x, 0)
            if boss["hurt_timer"] <= 0 or int(time.time() * 18) % 2 == 0:
                bsprite = SPRITES["beelzebub"]
                if boss["dir"] > 0:
                    bsprite = pygame.transform.flip(bsprite, True, False)
                screen.blit(bsprite, (br.x - 5, br.y - 5))

        # Render Bufu frost shockwave rings & ice particles
        for ring in frost_rings:
            rx = int(ring["x"] - camera_x)
            ry = int(ring["y"])
            pygame.draw.circle(screen, (150, 245, 255), (rx, ry), int(ring["radius"]), 2)

        for pt in ice_particles:
            px = int(pt["x"] - camera_x)
            py = int(pt["y"])
            ratio = max(0.0, pt["life"] / pt["max_life"])
            sz = max(1, int(pt["size"] * ratio))
            if pt["shard"]:
                rot = pt["rot"]
                pts = [
                    (px + int(math.cos(rot) * sz * 1.6), py + int(math.sin(rot) * sz * 1.6)),
                    (px + int(math.cos(rot + 1.57) * sz * 0.7), py + int(math.sin(rot + 1.57) * sz * 0.7)),
                    (px + int(math.cos(rot + 3.14) * sz * 1.6), py + int(math.sin(rot + 3.14) * sz * 1.6)),
                    (px + int(math.cos(rot + 4.71) * sz * 0.7), py + int(math.sin(rot + 4.71) * sz * 0.7)),
                ]
                pygame.draw.polygon(screen, pt["color"], pts)
                pygame.draw.polygon(screen, (255, 255, 255), pts, 1)
            else:
                pygame.draw.circle(screen, pt["color"], (px, py), sz)

        # Render Bufu ice crystals with outer frost glow
        for proj in projectiles:
            pr = proj["rect"].move(-camera_x, 0)
            cx, cy = pr.center
            glow_pts = [(cx, cy - 14), (cx + 17, cy), (cx, cy + 14), (cx - 17, cy)]
            ice_pts = [(cx, cy - 10), (cx + 13, cy), (cx, cy + 10), (cx - 13, cy)]
            pygame.draw.polygon(screen, (45, 145, 235), glow_pts)
            pygame.draw.polygon(screen, (125, 238, 255), ice_pts)
            pygame.draw.polygon(screen, (255, 255, 255), ice_pts, 2)

        if invuln_timer <= 0 or int(time.time() * 16) % 2 == 0:
            pr = player_rect.move(-camera_x, 0)
            psprite = SPRITES["player"]
            if not facing_right:
                psprite = pygame.transform.flip(psprite, True, False)
            screen.blit(psprite, (pr.x - 4, pr.y - 6))

        for pop in popups:
            sx = int(pop["x"] - camera_x)
            sy = int(pop["y"])
            shadow = font_med.render(pop["text"], True, (10, 15, 35))
            main_txt = font_med.render(pop["text"], True, pop["color"])
            screen.blit(shadow, shadow.get_rect(center=(sx + 2, sy + 2)))
            screen.blit(main_txt, main_txt.get_rect(center=(sx, sy)))
            if pop["subtext"]:
                sub = font_tiny.render(pop["subtext"], True, (255, 235, 130))
                screen.blit(sub, sub.get_rect(center=(sx, sy + 20)))

        # SMT III / SMT V Style Battle & Exploration HUD
        draw_smt_hud(data["name"], remaining_time)

        if boss:
            bar_w = 240
            bar_x = BASE_WIDTH // 2 - bar_w // 2
            pygame.draw.rect(screen, (50, 20, 35), (bar_x, 58, bar_w, 18), border_radius=5)
            fill_w = int(bar_w * (boss["hp"] / boss["max_hp"]))
            pygame.draw.rect(screen, (225, 55, 95), (bar_x, 58, fill_w, 18), border_radius=5)
            pygame.draw.rect(screen, (255, 255, 255), (bar_x, 58, bar_w, 18), 2, border_radius=5)
            draw_centered_text("BEELZEBUB", 88, font_small, (255, 180, 200))

    elif game_state == "ending":
        ending_timer += dt
        if ending_timer >= 6.5 and not transition_active:
            ending_timer = 0.0
            ending_slide_idx += 1
            if ending_slide_idx >= len(ENDING_SLIDES):
                ending_slide_idx = len(ENDING_SLIDES) - 1
                start_credits(from_ending=True)

        slide = ENDING_SLIDES[ending_slide_idx]
        bg = BACKGROUNDS[slide["bg"]]

        zoom = 1.0 + 0.05 * (ending_timer / 6.5)
        zw, zh = int(BASE_WIDTH * zoom), int(BASE_HEIGHT * zoom)
        scaled_bg = pygame.transform.smoothscale(bg, (zw, zh))
        screen.blit(scaled_bg, ((BASE_WIDTH - zw) // 2, (BASE_HEIGHT - zh) // 2))

        for flake in ending_snow:
            flake[1] += flake[3] * dt
            flake[0] += math.sin(time.time() * 2 + flake[1] * 0.02) * 18 * dt
            if flake[1] > BASE_HEIGHT:
                flake[1] = -5
                flake[0] = random.uniform(0, BASE_WIDTH)
            pygame.draw.circle(screen, (220, 245, 255), (int(flake[0]), int(flake[1])), int(flake[2]))

        pygame.draw.rect(screen, (5, 7, 16), (0, 0, BASE_WIDTH, 42))
        pygame.draw.rect(screen, (5, 7, 16), (0, BASE_HEIGHT - 158, BASE_WIDTH, 158))
        pygame.draw.line(screen, slide["accent"], (0, BASE_HEIGHT - 158), (BASE_WIDTH, BASE_HEIGHT - 158), 2)

        if ending_slide_idx == 1:
            portrait = pygame.transform.smoothscale(SPRITES["player"], (95, 112))
            screen.blit(portrait, (55, BASE_HEIGHT - 138))
            text_x = 180
        else:
            text_x = 70

        screen.blit(font_small.render(slide["speaker"], True, slide["accent"]), (text_x, BASE_HEIGHT - 144))
        screen.blit(font_med.render(slide["title"], True, (255, 255, 255)), (text_x, BASE_HEIGHT - 116))

        chars_visible = int(ending_timer * 42)
        for idx, line in enumerate(slide["lines"]):
            shown = line[:max(0, chars_visible)]
            chars_visible -= len(line)
            screen.blit(font_small.render(shown, True, (220, 230, 245)), (text_x, BASE_HEIGHT - 78 + idx * 24))

        screen.blit(font_small.render("ENTER: Next  |  ESC: Skip", True, (150, 165, 195)), (BASE_WIDTH - 235, 12))

    elif game_state == "paused":
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 12, 28, 185))
        screen.blit(overlay, (0, 0))

        draw_centered_text("PAUSED", 140, font_large, (120, 225, 255))
        pause_opts = [
            "Resume",
            f"Toggle Fullscreen ({'On' if settings['fullscreen'] else 'Off'})",
            "Quit to Main Menu",
        ]
        for i, label in enumerate(pause_opts):
            color = (255, 230, 95) if i == pause_index else (220, 225, 240)
            prefix = "> " if i == pause_index else "  "
            draw_centered_text(prefix + label, 240 + i * 50, font_med, color)

    elif game_state in ("gameover", "win"):
        is_win = game_state == "win"
        screen.fill((14, 28, 46) if is_win else (28, 10, 18))
        title_txt = "HEE-HO GENESIS!" if is_win else "GAME OVER"
        title_col = (110, 255, 185) if is_win else (255, 85, 95)

        draw_centered_text(title_txt, 85, font_title, title_col)
        draw_centered_text(f"{player_name} — Final Macca: {score}", 150, font_med, (255, 220, 95))

        draw_centered_text("SAVED MACCA RECORDS", 215, font_small, (140, 225, 255))
        for idx, rec in enumerate(records[:5]):
            highlight = (255, 240, 120) if rec["name"] == player_name and rec["macca"] == score else (215, 225, 240)
            row = f"#{idx + 1}  {rec['name']:<12}  {rec['macca']} Macca   ({rec['difficulty']} - {rec['status']})"
            draw_centered_text(row, 250 + idx * 28, font_small, highlight)

        footer = "ENTER: Play Again  |  M: Vortex World Map  |  ESC: Main Menu" if progress.get("game_cleared", False) else "Press ENTER to Play Again | ESC for Main Menu"
        draw_centered_text(footer, 455, font_small, (190, 200, 225))

    update_and_draw_transition(dt)
    pygame.display.flip()
