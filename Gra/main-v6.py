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
    "fullscreen": False,
    "music_volume": 0.6,
    "sfx_volume": 0.7,
    "difficulty": "Normal",  # Easy, Normal, Hard
}

DIFFICULTY_CONFIG = {
    "Easy": {"lives": 5, "time_bonus": 20, "enemy_speed": 1.6, "boss_hp": 4},
    "Normal": {"lives": 3, "time_bonus": 0, "enemy_speed": 2.4, "boss_hp": 6},
    "Hard": {"lives": 2, "time_bonus": -15, "enemy_speed": 3.2, "boss_hp": 8},
}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_FILE = os.path.join(BASE_DIR, "records.json")


def asset_path(*parts):
    return os.path.join(BASE_DIR, *parts)


def create_screen():
    flags = pygame.FULLSCREEN | pygame.SCALED if settings["fullscreen"] else pygame.SCALED
    return pygame.display.set_mode((BASE_WIDTH, BASE_HEIGHT), flags)


screen = create_screen()
pygame.display.set_caption("Jack Frost: Demon Dash")
clock = pygame.time.Clock()


# -------------------- HIGH SCORE / MACCA RECORD SAVING --------------------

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

# Cutscene & extra images placed exactly as requested:
# - intro_reel.mp4 (or intro_reel image): plays at the start of the Opening Movie
# - jack_deal_1 / jack_deal_2: Jack Frost meme slides in the Opening Movie
# - beelzebub_intro: plays right before the Level 4 Beelzebub boss fight
# - ending_finale: SMT demon group artwork at the end of the Ending Movie & Credits
CUTSCENES = {
    "jack_deal_1": load_cutscene_card(["jack_deal_1", "image_246368", "intro_meme1"], CUTSCENE_DIRS, fallback_bg=tokyo_bg),
    "jack_deal_2": load_cutscene_card(["jack_deal_2", "image_246387", "intro_meme2"], CUTSCENE_DIRS, fallback_bg=demon_bg),
    "beelzebub_intro": load_cutscene_card(["beelzebub_intro", "image_2462f1", "boss_intro"], CUTSCENE_DIRS, fallback_bg=boss_arena_bg),
    "ending_finale": load_cutscene_card(["ending_finale", "image_246400", "finale"], CUTSCENE_DIRS, fallback_bg=title_bg),
}

INTRO_REEL_PATH = find_video_file("intro_reel", ["assets/cutscenes", "assets/videos", "assets", ""])
if INTRO_REEL_PATH:
    print(f"[OK] Found intro reel video: {INTRO_REEL_PATH}")
else:
    print("[INFO] No 'intro_reel.mp4' found in assets/cutscenes -> using built-in SMT III Vortex World intro animation.")

BACKGROUNDS = {
    "title": title_bg,
    "tokyo": tokyo_bg,
    "demon_world": demon_bg,
    "cathedral": cathedral_bg,
    "boss_arena": boss_arena_bg,
    "jack_deal_1": CUTSCENES["jack_deal_1"],
    "jack_deal_2": CUTSCENES["jack_deal_2"],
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
    "title": "music/title.ogg",
    "level1": "music/level1.ogg",
    "level2": "music/level2.ogg",
    "level3": "music/level3.ogg",
    "boss": "music/boss.ogg",
}

current_track = None


def play_music(track_key):
    global current_track
    if not AUDIO_AVAILABLE or current_track == track_key:
        return
    rel_path = MUSIC_TRACKS.get(track_key)
    if not rel_path:
        return
    full_path = asset_path(*rel_path.split("/"))
    if os.path.exists(full_path):
        try:
            pygame.mixer.music.load(full_path)
            pygame.mixer.music.set_volume(settings["music_volume"])
            pygame.mixer.music.play(-1)
            current_track = track_key
        except pygame.error:
            pass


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
        "goal_x": 2030,
        "boss": None,
    },
    {
        "name": "Level 2: The Demon World",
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
        "goal_x": 2610,
        "boss": None,
    },
    {
        "name": "Level 3: The Cathedral",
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
        "goal_x": 3160,
        "boss": None,
    },
    {
        "name": "Level 4: Throne of Beelzebub",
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
            "When nobody buys his stash, Jack Frost decides to take",
            "all the Macca in Tokyo by force instead!",
        ],
        "accent": (255, 220, 95),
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

# States: opening_reel, opening, menu, name_entry, settings, playing, paused, boss_intro, ending, credits, gameover, win
game_state = "opening_reel"
menu_index = 0
settings_index = 0
pause_index = 0

player_name = "JACK"
records = load_records()
record_saved_this_run = False

player_rect = pygame.Rect(80, 380, 44, 56)
vel_x = 0.0
vel_y = 0.0
facing_right = True
on_ground = False
invuln_timer = 0.0
bufu_cooldown = 0.0

lives = 3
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
projectiles = []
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


def spawn_popup(world_x, world_y, text, color=(130, 235, 255), subtext=""):
    popups.append({
        "x": float(world_x),
        "y": float(world_y),
        "text": text,
        "subtext": subtext,
        "color": color,
        "timer": 0.95,
    })


def cast_bufu():
    global bufu_cooldown
    if bufu_cooldown > 0:
        return
    bufu_cooldown = 0.42
    play_sfx("bufu")
    direction = 1 if facing_right else -1
    spawn_x = player_rect.right + 4 if facing_right else player_rect.left - 22
    projectiles.append({
        "rect": pygame.Rect(spawn_x, player_rect.centery - 9, 20, 18),
        "vx": direction * 11.5,
        "life": 0.85,
    })


def close_reel():
    global reel_cap, reel_surface
    if reel_cap is not None:
        reel_cap.release()
        reel_cap = None
    reel_surface = None


def start_opening_movie():
    global game_state, opening_slide_idx, opening_timer, reel_cap, reel_timer, reel_fps, reel_frame_acc, reel_surface
    close_reel()
    opening_slide_idx = 0
    opening_timer = 0.0
    reel_timer = 0.0
    reel_frame_acc = 0.0
    play_music("title")

    if INTRO_REEL_PATH and CV2_AVAILABLE:
        cap = cv2.VideoCapture(INTRO_REEL_PATH)
        if cap.isOpened():
            reel_cap = cap
            fps = cap.get(cv2.CAP_PROP_FPS)
            reel_fps = fps if fps and fps > 1 else 30.0
            game_state = "opening_reel"
            return
    # Fallback to built-in SMT III Vortex World Conception reel
    game_state = "opening_reel"


def finish_opening_reel():
    global game_state, opening_slide_idx, opening_timer
    close_reel()
    opening_slide_idx = 0
    opening_timer = 0.0
    game_state = "opening"


def start_credits(from_ending=False):
    global game_state, credits_scroll_y, credits_from_ending
    credits_from_ending = from_ending
    game_state = "credits"
    credits_scroll_y = float(BASE_HEIGHT + 40)
    play_music("title")


def start_new_game():
    global lives, score, level_index, game_state, record_saved_this_run
    cfg = DIFFICULTY_CONFIG[settings["difficulty"]]
    lives = cfg["lives"]
    score = 0
    level_index = 0
    record_saved_this_run = False
    load_level(0)
    game_state = "playing"


def trigger_gameover():
    global game_state, records, record_saved_this_run
    game_state = "gameover"
    if not record_saved_this_run:
        records = save_record(player_name, score, cleared=False)
        record_saved_this_run = True


def start_ending_movie():
    global game_state, ending_slide_idx, ending_timer, ending_snow, records, record_saved_this_run
    if not record_saved_this_run:
        records = save_record(player_name, score, cleared=True)
        record_saved_this_run = True
    game_state = "ending"
    ending_slide_idx = 0
    ending_timer = 0.0
    ending_snow = [
        [random.uniform(0, BASE_WIDTH), random.uniform(0, BASE_HEIGHT), random.uniform(1.5, 4.0), random.uniform(35, 95)]
        for _ in range(70)
    ]
    play_music("title")


def load_level(idx):
    global static_platforms, moving_platforms, spikes, springs, enemies, macca_items, projectiles, popups, boss
    global vel_x, vel_y, on_ground, invuln_timer, bufu_cooldown
    global level_start_time, paused_elapsed, camera_x

    data = LEVELS[idx]
    cfg = DIFFICULTY_CONFIG[settings["difficulty"]]

    static_platforms = [pygame.Rect(p) for p in data["platforms"]]
    moving_platforms = [
        {
            "rect": pygame.Rect(mp["x"], mp["y"], mp["w"], mp["h"]),
            "start_x": mp["x"],
            "start_y": mp["y"],
            "axis": mp["axis"],
            "range": mp["range"],
            "speed": mp["speed"],
            "dir": 1,
            "dx": 0,
            "dy": 0,
        }
        for mp in data["moving_platforms"]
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
    macca_items = [pygame.Rect(x, y, 22, 22) for x, y in data["macca"]]
    projectiles = []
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
    global lives, invuln_timer, vel_y
    if invuln_timer > 0:
        return
    play_sfx("hit")
    lives -= 1
    invuln_timer = 1.5
    vel_y = -9.5
    if lives <= 0:
        trigger_gameover()


def respawn_from_pit():
    global lives, vel_x, vel_y, invuln_timer
    play_sfx("hit")
    lives -= 1
    if lives <= 0:
        trigger_gameover()
        return
    player_rect.x = 80
    player_rect.y = 360
    vel_x = 0.0
    vel_y = 0.0
    invuln_timer = 1.5


def draw_leyline_fount(gx, ground_y=480):
    """Draw an SMT V-inspired Leyline Fount / Terminal pillar at the end of a level."""
    t = time.time()
    pygame.draw.rect(screen, (55, 65, 95), (gx - 22, ground_y - 16, 44, 16), border_radius=3)
    pygame.draw.rect(screen, (110, 130, 175), (gx - 16, ground_y - 92, 32, 76), border_radius=6)
    pygame.draw.rect(screen, (180, 220, 255), (gx - 16, ground_y - 92, 32, 76), 2, border_radius=6)

    crystal_y = ground_y - 54 + int(3 * math.sin(t * 4.5))
    diamond = [
        (gx, crystal_y - 16),
        (gx + 11, crystal_y),
        (gx, crystal_y + 16),
        (gx - 11, crystal_y),
    ]
    pygame.draw.polygon(screen, (90, 235, 255), diamond)
    pygame.draw.polygon(screen, (255, 255, 255), diamond, 2)

    for ring_i in range(2):
        prog = (t * 0.9 + ring_i * 0.5) % 1.0
        ry = int(ground_y - 22 - prog * 78)
        rw = int(26 - prog * 10)
        pygame.draw.ellipse(screen, (140, 245, 255), (gx - rw, ry - 4, rw * 2, 8), 2)

    lbl = font_tiny.render("LEYLINE FOUNT", True, (180, 245, 255))
    screen.blit(lbl, lbl.get_rect(center=(gx, ground_y - 112)))


def draw_smt3_vortex_reel(t):
    """Built-in SMT III: Nocturne Vortex World / Kagutsuchi intro reel animation."""
    screen.fill((6, 5, 14))
    cx, cy = BASE_WIDTH // 2, BASE_HEIGHT // 2 - 20

    # Pulsing Kagutsuchi sun
    pulse = 1.0 + 0.08 * math.sin(t * 5.0)
    for radius, col in [(135, (45, 18, 65)), (100, (95, 35, 95)), (68, (185, 85, 110)), (44, (255, 225, 180))]:
        pygame.draw.circle(screen, col, (cx, cy - 30), int(radius * pulse))

    # Curved Vortex World horizon rings
    for r in range(180, 560, 48):
        offset = int((t * 35) % 48)
        pygame.draw.circle(screen, (70, 45, 110), (cx, cy + 260), r + offset, 1)

    # Silhouetted ruined towers around the inner rim
    for angle_deg in range(-75, 80, 15):
        rad = math.radians(angle_deg - 90)
        bx = cx + int(math.cos(rad) * 210)
        by = cy + 160 + int(math.sin(rad) * 140)
        pygame.draw.rect(screen, (14, 12, 26), (bx - 12, by - 38, 24, 52))

    # Title card fade-in
    if t < 3.0:
        draw_centered_text("SHIN MEGAMI TENSEI III", 85, font_med, (215, 195, 245))
        draw_centered_text("NOCTURNE — THE CONCEPTION", 122, font_small, (255, 150, 175))
    else:
        draw_centered_text("THE VORTEX WORLD AWAKENS", 85, font_med, (130, 230, 255))
        draw_centered_text("ONLY ONE HERO CAN CLAIM THE THRONE...", 122, font_small, (255, 230, 120))


# -------------------- MAIN LOOP --------------------

start_opening_movie()

while True:
    dt = clock.tick(FPS) / 1000.0

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            close_reel()
            pygame.quit()
            sys.exit()

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F11:
                settings["fullscreen"] = not settings["fullscreen"]
                screen = create_screen()

            # -------- OPENING REEL INPUT --------
            if game_state == "opening_reel":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    finish_opening_reel()
                elif event.key == pygame.K_ESCAPE:
                    close_reel()
                    game_state = "menu"

            # -------- OPENING SLIDES INPUT --------
            elif game_state == "opening":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    opening_slide_idx += 1
                    opening_timer = 0.0
                    if opening_slide_idx >= len(OPENING_SLIDES):
                        game_state = "menu"
                elif event.key == pygame.K_ESCAPE:
                    game_state = "menu"

            # -------- BOSS INTRO INPUT --------
            elif game_state == "boss_intro":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT, pygame.K_ESCAPE):
                    paused_elapsed += time.time() - pause_started_at
                    game_state = "playing"

            # -------- CREDITS INPUT --------
            elif game_state == "credits":
                if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                    game_state = "win" if credits_from_ending else "menu"

            # -------- MAIN MENU INPUT --------
            elif game_state == "menu":
                if event.key in (pygame.K_UP, pygame.K_w):
                    menu_index = (menu_index - 1) % 5
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    menu_index = (menu_index + 1) % 5
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if menu_index == 0:
                        game_state = "name_entry"
                    elif menu_index == 1:
                        start_opening_movie()
                    elif menu_index == 2:
                        start_credits(from_ending=False)
                    elif menu_index == 3:
                        settings_index = 0
                        game_state = "settings"
                    elif menu_index == 4:
                        pygame.quit()
                        sys.exit()

            # -------- NAME ENTRY INPUT --------
            elif game_state == "name_entry":
                if event.key == pygame.K_ESCAPE:
                    game_state = "menu"
                elif event.key == pygame.K_RETURN:
                    if not player_name.strip():
                        player_name = "JACK"
                    start_new_game()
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
                    game_state = "menu"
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
                        game_state = "menu"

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
                        play_music("title")
                        game_state = "menu"

            # -------- ENDING MOVIE INPUT --------
            elif game_state == "ending":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    ending_slide_idx += 1
                    ending_timer = 0.0
                    if ending_slide_idx >= len(ENDING_SLIDES):
                        start_credits(from_ending=True)
                elif event.key == pygame.K_ESCAPE:
                    start_credits(from_ending=True)

            # -------- GAME OVER / WIN INPUT --------
            elif game_state in ("gameover", "win"):
                if event.key == pygame.K_RETURN:
                    start_new_game()
                elif event.key == pygame.K_ESCAPE:
                    play_music("title")
                    game_state = "menu"

    # ==================== UPDATE & RENDER ====================

    if game_state == "opening_reel":
        reel_timer += dt
        if reel_cap is not None:
            reel_frame_acc += dt
            frame_step = 1.0 / reel_fps
            while reel_frame_acc >= frame_step:
                reel_frame_acc -= frame_step
                ret, frame = reel_cap.read()
                if not ret:
                    finish_opening_reel()
                    break
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                fh, fw = frame_rgb.shape[:2]
                scale = min(BASE_WIDTH / fw, BASE_HEIGHT / fh)
                nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))
                resized = cv2.resize(frame_rgb, (nw, nh), interpolation=cv2.INTER_AREA)
                surf = pygame.image.frombuffer(resized.tobytes(), (nw, nh), "RGB")
                canvas = pygame.Surface((BASE_WIDTH, BASE_HEIGHT))
                canvas.fill((0, 0, 0))
                canvas.blit(surf, ((BASE_WIDTH - nw) // 2, (BASE_HEIGHT - nh) // 2))
                reel_surface = canvas

            if game_state == "opening_reel" and reel_surface is not None:
                screen.blit(reel_surface, (0, 0))
        else:
            if reel_timer >= 6.0:
                finish_opening_reel()
                continue
            draw_smt3_vortex_reel(reel_timer)

        if game_state == "opening_reel":
            pygame.draw.rect(screen, (5, 7, 16), (0, BASE_HEIGHT - 36, BASE_WIDTH, 36))
            draw_centered_text("ENTER: Next Scene  |  ESC: Skip to Title", BASE_HEIGHT - 18, font_tiny, (180, 195, 225))

    elif game_state == "opening":
        opening_timer += dt
        if opening_timer >= 6.5:
            opening_timer = 0.0
            opening_slide_idx += 1
            if opening_slide_idx >= len(OPENING_SLIDES):
                game_state = "menu"
                continue

        slide = OPENING_SLIDES[opening_slide_idx]
        bg = BACKGROUNDS[slide["bg"]]

        zoom = 1.0 + 0.05 * (opening_timer / 6.5)
        zw, zh = int(BASE_WIDTH * zoom), int(BASE_HEIGHT * zoom)
        scaled_bg = pygame.transform.smoothscale(bg, (zw, zh))
        screen.blit(scaled_bg, ((BASE_WIDTH - zw) // 2, (BASE_HEIGHT - zh) // 2))

        pygame.draw.rect(screen, (5, 7, 16), (0, 0, BASE_WIDTH, 42))
        pygame.draw.rect(screen, (5, 7, 16), (0, BASE_HEIGHT - 158, BASE_WIDTH, 158))
        pygame.draw.line(screen, slide["accent"], (0, BASE_HEIGHT - 158), (BASE_WIDTH, BASE_HEIGHT - 158), 2)

        if opening_slide_idx == 2:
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
        if boss_intro_timer >= 6.0:
            paused_elapsed += time.time() - pause_started_at
            game_state = "playing"
            continue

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

        if y_cursor < -40:
            game_state = "win" if credits_from_ending else "menu"

        pygame.draw.rect(screen, (6, 8, 18), (0, 0, BASE_WIDTH, 40))
        pygame.draw.rect(screen, (6, 8, 18), (0, BASE_HEIGHT - 38, BASE_WIDTH, 38))
        draw_centered_text("Hold DOWN to Fast-Forward  |  ENTER / ESC: Continue", BASE_HEIGHT - 19, font_tiny, (175, 190, 220))

    elif game_state == "menu":
        screen.blit(BACKGROUNDS["title"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((8, 10, 26, 165))
        screen.blit(overlay, (0, 0))

        draw_centered_text("JACK FROST", 68, font_title, (120, 225, 255))
        draw_centered_text("DEMON DASH", 118, font_large, (255, 255, 255))

        options = ["New Game", "Opening Movie", "Credits", "Settings", "Quit"]
        for i, label in enumerate(options):
            color = (255, 230, 95) if i == menu_index else (215, 220, 240)
            prefix = "> " if i == menu_index else "  "
            draw_centered_text(prefix + label, 175 + i * 36, font_med, color)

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

        level_time_limit = max(45, data["base_time"] + cfg["time_bonus"])
        elapsed = (time.time() - level_start_time) - paused_elapsed
        remaining_time = max(0, level_time_limit - int(elapsed))
        if remaining_time <= 0:
            trigger_gameover()

        for mp in moving_platforms:
            r = mp["rect"]
            old_x, old_y = r.x, r.y
            if mp["axis"] == "x":
                r.x += int(round(mp["dir"] * mp["speed"]))
                if r.x >= mp["start_x"] + mp["range"]:
                    r.x = mp["start_x"] + mp["range"]
                    mp["dir"] = -1
                elif r.x <= mp["start_x"] - mp["range"]:
                    r.x = mp["start_x"] - mp["range"]
                    mp["dir"] = 1
            else:
                r.y += int(round(mp["dir"] * mp["speed"]))
                if r.y >= mp["start_y"] + mp["range"]:
                    r.y = mp["start_y"] + mp["range"]
                    mp["dir"] = -1
                elif r.y <= mp["start_y"] - mp["range"]:
                    r.y = mp["start_y"] - mp["range"]
                    mp["dir"] = 1
            mp["dx"] = r.x - old_x
            mp["dy"] = r.y - old_y

        all_platforms = static_platforms + [mp["rect"] for mp in moving_platforms]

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
            for mp in moving_platforms:
                if foot_probe.colliderect(mp["rect"]):
                    player_rect.x += mp["dx"]
                    player_rect.y += mp["dy"]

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
                score += 100
                play_sfx("macca")
                spawn_popup(coin.centerx, coin.top - 6, "+100", (255, 225, 95))

        for proj in projectiles[:]:
            proj["rect"].x += int(round(proj["vx"]))
            proj["life"] -= dt
            if proj["life"] <= 0:
                projectiles.remove(proj)
                continue

            if any(proj["rect"].colliderect(p) for p in all_platforms):
                projectiles.remove(proj)
                continue

            hit_enemy = False
            for enemy in enemies[:]:
                if proj["rect"].colliderect(enemy["rect"]):
                    enemies.remove(enemy)
                    score += 250
                    play_sfx("stomp")
                    spawn_popup(enemy["rect"].centerx, enemy["rect"].top - 10, "WEAK!", (115, 240, 255), "+250")
                    hit_enemy = True
                    break
            if hit_enemy:
                projectiles.remove(proj)
                continue

            if boss and proj["rect"].colliderect(boss["rect"]):
                projectiles.remove(proj)
                if boss["hurt_timer"] <= 0:
                    boss["hp"] -= 1
                    boss["hurt_timer"] = 0.55
                    boss["speed"] += 0.35
                    score += 350
                    play_sfx("stomp")
                    spawn_popup(boss["rect"].centerx, boss["rect"].top - 12, "WEAK!", (115, 240, 255), "+350")
                    if boss["hp"] <= 0:
                        score += remaining_time * 10
                        start_ending_movie()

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
                    score += 250
                    play_sfx("stomp")
                    spawn_popup(er.centerx, er.top - 10, "+250", (255, 230, 120))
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
                    score += 500
                    play_sfx("stomp")
                    spawn_popup(br.centerx, br.top - 12, "+500", (255, 230, 120))
                    if boss["hp"] <= 0:
                        score += remaining_time * 10
                        start_ending_movie()
                else:
                    damage_player()

        if data["goal_x"] and abs(player_rect.centerx - data["goal_x"]) <= 28:
            score += remaining_time * 10
            level_index += 1
            if level_index < len(LEVELS):
                load_level(level_index)
                if LEVELS[level_index]["boss"]:
                    pause_started_at = time.time()
                    boss_intro_timer = 0.0
                    game_state = "boss_intro"
                    continue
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

        for mp in moving_platforms:
            r = mp["rect"].move(-camera_x, 0)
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

        for coin in macca_items:
            r = coin.move(-camera_x, 0)
            pulse = int(2 * math.sin(time.time() * 6 + coin.x * 0.05))
            pygame.draw.circle(screen, (255, 215, 65), r.center, 10 + pulse)
            pygame.draw.circle(screen, (255, 250, 190), r.center, 5)

        if data["goal_x"]:
            draw_leyline_fount(data["goal_x"] - camera_x, 480)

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

        for proj in projectiles:
            pr = proj["rect"].move(-camera_x, 0)
            cx, cy = pr.center
            ice_pts = [(cx, cy - 10), (cx + 12, cy), (cx, cy + 10), (cx - 12, cy)]
            pygame.draw.polygon(screen, (95, 225, 255), ice_pts)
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

        hud_bg = pygame.Surface((BASE_WIDTH, 48), pygame.SRCALPHA)
        hud_bg.fill((10, 12, 26, 175))
        screen.blit(hud_bg, (0, 0))

        screen.blit(font_small.render(data["name"], True, (140, 225, 255)), (16, 14))
        screen.blit(font_small.render(f"{player_name}", True, (190, 245, 210)), (335, 14))
        screen.blit(font_small.render(f"Lives: {lives}", True, (255, 255, 255)), (495, 14))
        screen.blit(font_small.render(f"Macca: {score}", True, (255, 220, 95)), (615, 14))
        time_color = (255, 95, 95) if remaining_time <= 15 else (255, 255, 255)
        screen.blit(font_small.render(f"Time: {remaining_time}", True, time_color), (835, 14))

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
        if ending_timer >= 6.5:
            ending_timer = 0.0
            ending_slide_idx += 1
            if ending_slide_idx >= len(ENDING_SLIDES):
                start_credits(from_ending=True)
                continue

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

        draw_centered_text("Press ENTER to Play Again | ESC for Main Menu", 455, font_small, (190, 200, 225))

    pygame.display.flip()
