import os
import sys
import time
import random
import pygame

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
    "Easy": {"lives": 5, "time": 120, "enemy_speed": 1.6, "boss_hp": 3},
    "Normal": {"lives": 3, "time": 100, "enemy_speed": 2.4, "boss_hp": 4},
    "Hard": {"lives": 2, "time": 80, "enemy_speed": 3.2, "boss_hp": 5},
}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def asset_path(*parts):
    return os.path.join(BASE_DIR, *parts)


def create_screen():
    flags = pygame.FULLSCREEN | pygame.SCALED if settings["fullscreen"] else pygame.SCALED
    return pygame.display.set_mode((BASE_WIDTH, BASE_HEIGHT), flags)


screen = create_screen()
pygame.display.set_caption("Jack Frost: Demon Dash")
clock = pygame.time.Clock()


# -------------------- SMART ASSET LOADING --------------------

def find_image_file(stem, search_dirs):
    """Find an image even if the extension is .png, .jpg, .jpeg, .webp or if Windows hid/doubled extensions."""
    exts = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
    for folder in search_dirs:
        full_dir = asset_path(*folder.split("/")) if folder else BASE_DIR
        if not os.path.isdir(full_dir):
            continue
        # Direct match first
        for ext in exts:
            candidate = os.path.join(full_dir, stem + ext)
            if os.path.isfile(candidate):
                return candidate
        # Case-insensitive / double-extension match (e.g. jack_frost.png.png or Jack_Frost.PNG)
        for fname in os.listdir(full_dir):
            lower = fname.lower()
            if lower.startswith(stem.lower()) and lower.endswith(exts):
                return os.path.join(full_dir, fname)
    return None


def auto_crop_and_clean(surf):
    """Trim empty transparent padding and remove solid white/black box backgrounds if present."""
    w, h = surf.get_size()
    # Check if image already has real transparency
    has_alpha_holes = False
    for x in (0, w - 1):
        for y in (0, h - 1):
            if surf.get_at((x, y)).a < 250:
                has_alpha_holes = True
                break

    if not has_alpha_holes:
        # Sample corners to detect solid background color (white or pure black)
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
            # Preserve aspect ratio within target_size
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


def load_background(stem, search_dirs, top_color, bottom_color):
    found = find_image_file(stem, search_dirs)
    if found:
        try:
            img = pygame.image.load(found).convert()
            print(f"[OK] Loaded background '{stem}' from: {found}")
            return pygame.transform.smoothscale(img, (BASE_WIDTH, BASE_HEIGHT))
        except pygame.error as err:
            print(f"[WARN] Failed loading background '{found}': {err}")

    surf = pygame.Surface((BASE_WIDTH, BASE_HEIGHT))
    for y in range(BASE_HEIGHT):
        ratio = y / BASE_HEIGHT
        r = int(top_color[0] * (1 - ratio) + bottom_color[0] * ratio)
        g = int(top_color[1] * (1 - ratio) + bottom_color[1] * ratio)
        b = int(top_color[2] * (1 - ratio) + bottom_color[2] * ratio)
        pygame.draw.line(surf, (r, g, b), (0, y), (BASE_WIDTH, y))
    return surf


def load_sound(rel_path):
    if not AUDIO_AVAILABLE:
        return None
    full_path = asset_path(*rel_path.split("/"))
    if os.path.exists(full_path):
        try:
            return pygame.mixer.Sound(full_path)
        except pygame.error:
            return None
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
        (135, 125),
        (140, 35, 95),
        "BOSS",
    ),
}

BACKGROUNDS = {
    "tokyo": load_background("tokyo", ["assets/backgrounds", "assets", ""], (25, 20, 50), (75, 45, 95)),
    "demon_world": load_background("demon_world", ["assets/backgrounds", "assets", ""], (45, 12, 20), (115, 30, 35)),
    "cathedral": load_background("cathedral", ["assets/backgrounds", "assets", ""], (18, 25, 48), (60, 80, 120)),
}

SFX = {
    "jump": load_sound("sounds/jump.wav"),
    "hit": load_sound("sounds/hit.wav"),
    "stomp": load_sound("sounds/stomp.wav"),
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


# -------------------- 3 SEPARATE LEVELS + 4TH BOSS LEVEL --------------------

LEVELS = [
    {
        "name": "Level 1: Abandoned Tokyo",
        "bg": "tokyo",
        "music": "level1",
        "platform_color": (70, 65, 95),
        "trim_color": (145, 135, 195),
        "platforms": [
            (0, 480, 700, 60),
            (800, 480, 650, 60),
            (1560, 480, 740, 60),
            (280, 380, 160, 22),
            (540, 300, 170, 22),
            (940, 370, 160, 22),
            (1210, 290, 180, 22),
            (1680, 370, 170, 22),
            (1960, 300, 160, 22),
        ],
        "enemies": [
            {"x": 420, "y": 430, "min_x": 320, "max_x": 640},
            {"x": 1020, "y": 430, "min_x": 840, "max_x": 1380},
            {"x": 1250, "y": 240, "min_x": 1215, "max_x": 1345},
            {"x": 1820, "y": 430, "min_x": 1620, "max_x": 2150},
        ],
        "macca": [(340, 340), (610, 260), (1000, 330), (1290, 250), (1750, 330), (2020, 260)],
        "goal_x": 2200,
        "boss": None,
    },
    {
        "name": "Level 2: The Demon World",
        "bg": "demon_world",
        "music": "level2",
        "platform_color": (95, 38, 45),
        "trim_color": (215, 95, 95),
        "platforms": [
            (0, 480, 500, 60),
            (620, 480, 480, 60),
            (1230, 480, 460, 60),
            (1820, 480, 580, 60),
            (240, 370, 140, 22),
            (460, 280, 130, 22),
            (740, 360, 150, 22),
            (1000, 270, 150, 22),
            (1340, 350, 150, 22),
            (1600, 260, 150, 22),
            (1950, 360, 160, 22),
        ],
        "enemies": [
            {"x": 300, "y": 430, "min_x": 160, "max_x": 450},
            {"x": 790, "y": 430, "min_x": 640, "max_x": 1040},
            {"x": 1040, "y": 220, "min_x": 1005, "max_x": 1105},
            {"x": 1400, "y": 430, "min_x": 1250, "max_x": 1630},
            {"x": 2000, "y": 430, "min_x": 1850, "max_x": 2260},
        ],
        "macca": [(300, 330), (510, 240), (800, 320), (1060, 230), (1400, 310), (1660, 220), (2010, 320)],
        "goal_x": 2300,
        "boss": None,
    },
    {
        "name": "Level 3: The Cathedral",
        "bg": "cathedral",
        "music": "level3",
        "platform_color": (52, 68, 102),
        "trim_color": (135, 185, 245),
        "platforms": [
            (0, 480, 460, 60),
            (580, 480, 420, 60),
            (1130, 480, 440, 60),
            (1700, 480, 620, 60),
            (220, 370, 140, 22),
            (430, 280, 130, 22),
            (720, 360, 140, 22),
            (960, 270, 140, 22),
            (1260, 350, 150, 22),
            (1520, 270, 140, 22),
            (1840, 360, 160, 22),
        ],
        "enemies": [
            {"x": 280, "y": 430, "min_x": 150, "max_x": 410},
            {"x": 660, "y": 430, "min_x": 600, "max_x": 940},
            {"x": 1000, "y": 220, "min_x": 965, "max_x": 1055},
            {"x": 1320, "y": 430, "min_x": 1160, "max_x": 1510},
            {"x": 1920, "y": 430, "min_x": 1750, "max_x": 2120},
        ],
        "macca": [(280, 330), (480, 240), (780, 320), (1020, 230), (1320, 310), (1580, 230), (1900, 320)],
        "goal_x": 2220,
        "boss": None,
    },
    {
        "name": "Level 4: Throne of Beelzebub",
        "bg": "cathedral",
        "music": "boss",
        "platform_color": (82, 34, 72),
        "trim_color": (230, 115, 195),
        "platforms": [
            # Single dedicated boss arena
            (0, 480, 960, 60),
            (130, 355, 170, 22),
            (395, 275, 170, 22),
            (660, 355, 170, 22),
        ],
        "enemies": [],
        "macca": [(200, 315), (470, 235), (730, 315)],
        "goal_x": None,
        "boss": {"x": 700, "y": 355, "min_x": 80, "max_x": 760},
    },
]


# -------------------- GAME STATE & HELPERS --------------------

font_title = pygame.font.Font(None, 74)
font_large = pygame.font.Font(None, 52)
font_med = pygame.font.Font(None, 36)
font_small = pygame.font.Font(None, 26)

game_state = "menu"  # menu, settings, playing, paused, gameover, win
menu_index = 0
settings_index = 0
pause_index = 0

player_rect = pygame.Rect(80, 380, 44, 56)
vel_x = 0.0
vel_y = 0.0
facing_right = True
on_ground = False
invuln_timer = 0.0

lives = 3
score = 0
level_index = 0
level_start_time = 0.0
paused_elapsed = 0.0
pause_started_at = 0.0
camera_x = 0

platforms = []
enemies = []
macca_items = []
boss = None


def draw_centered_text(text, y, font, color=(255, 255, 255)):
    surf = font.render(text, True, color)
    rect = surf.get_rect(center=(BASE_WIDTH // 2, y))
    screen.blit(surf, rect)


def start_new_game():
    global lives, score, level_index, game_state
    cfg = DIFFICULTY_CONFIG[settings["difficulty"]]
    lives = cfg["lives"]
    score = 0
    level_index = 0
    load_level(0)
    game_state = "playing"


def load_level(idx):
    global platforms, enemies, macca_items, boss
    global vel_x, vel_y, on_ground, invuln_timer
    global level_start_time, paused_elapsed, camera_x

    data = LEVELS[idx]
    cfg = DIFFICULTY_CONFIG[settings["difficulty"]]

    platforms = [pygame.Rect(p) for p in data["platforms"]]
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

    if data["boss"]:
        b = data["boss"]
        boss = {
            "rect": pygame.Rect(b["x"], b["y"], 125, 120),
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
    camera_x = 0
    paused_elapsed = 0.0
    level_start_time = time.time()

    play_music(data["music"])


def damage_player():
    global lives, invuln_timer, game_state, vel_y
    if invuln_timer > 0:
        return
    play_sfx("hit")
    lives -= 1
    invuln_timer = 1.5
    vel_y = -9.0
    if lives <= 0:
        game_state = "gameover"


def respawn_from_pit():
    global lives, vel_x, vel_y, invuln_timer, game_state
    play_sfx("hit")
    lives -= 1
    if lives <= 0:
        game_state = "gameover"
        return
    player_rect.x = 80
    player_rect.y = 360
    vel_x = 0.0
    vel_y = 0.0
    invuln_timer = 1.5


# -------------------- MAIN LOOP --------------------

play_music("title")

while True:
    dt = clock.tick(FPS) / 1000.0

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            pygame.quit()
            sys.exit()

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F11:
                settings["fullscreen"] = not settings["fullscreen"]
                screen = create_screen()

            # -------- MAIN MENU INPUT --------
            if game_state == "menu":
                if event.key in (pygame.K_UP, pygame.K_w):
                    menu_index = (menu_index - 1) % 3
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    menu_index = (menu_index + 1) % 3
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if menu_index == 0:
                        start_new_game()
                    elif menu_index == 1:
                        settings_index = 0
                        game_state = "settings"
                    elif menu_index == 2:
                        pygame.quit()
                        sys.exit()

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

            # -------- GAME OVER / WIN INPUT --------
            elif game_state in ("gameover", "win"):
                if event.key == pygame.K_RETURN:
                    start_new_game()
                elif event.key == pygame.K_ESCAPE:
                    play_music("title")
                    game_state = "menu"

    # ==================== UPDATE & RENDER ====================

    if game_state == "menu":
        screen.blit(BACKGROUNDS["tokyo"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 10, 28, 175))
        screen.blit(overlay, (0, 0))

        draw_centered_text("JACK FROST", 115, font_title, (120, 225, 255))
        draw_centered_text("DEMON DASH", 172, font_large, (255, 255, 255))

        options = ["New Game", "Settings", "Quit"]
        for i, label in enumerate(options):
            color = (255, 230, 95) if i == menu_index else (210, 215, 235)
            prefix = "> " if i == menu_index else "  "
            draw_centered_text(prefix + label, 275 + i * 50, font_med, color)

        draw_centered_text("Arrows/WASD: Move | Space: Jump | F11: Fullscreen", 485, font_small, (170, 180, 210))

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

        # Timer check
        elapsed = (time.time() - level_start_time) - paused_elapsed
        remaining_time = max(0, cfg["time"] - int(elapsed))
        if remaining_time <= 0:
            game_state = "gameover"

        # Sonic-inspired horizontal acceleration & friction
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

        # Horizontal movement & platform collisions
        player_rect.x += int(round(vel_x))
        if player_rect.left < 0:
            player_rect.left = 0
            vel_x = 0.0
        if data["boss"] and player_rect.right > BASE_WIDTH:
            player_rect.right = BASE_WIDTH
            vel_x = 0.0

        for plat in platforms:
            if player_rect.colliderect(plat):
                if vel_x > 0:
                    player_rect.right = plat.left
                elif vel_x < 0:
                    player_rect.left = plat.right
                vel_x = 0.0

        # Gravity & vertical collisions
        vel_y = min(16.0, vel_y + 0.65)
        player_rect.y += int(round(vel_y))
        on_ground = False

        for plat in platforms:
            if player_rect.colliderect(plat):
                if vel_y > 0:
                    player_rect.bottom = plat.top
                    vel_y = 0.0
                    on_ground = True
                elif vel_y < 0:
                    player_rect.top = plat.bottom
                    vel_y = 0.0

        # Pit fall check
        if player_rect.top > BASE_HEIGHT + 40:
            respawn_from_pit()

        # Collectible Macca
        for coin in macca_items[:]:
            if player_rect.colliderect(coin):
                macca_items.remove(coin)
                score += 100

        # Demon enemies (Pixie)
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
                else:
                    damage_player()

        # Level 4 Boss (Beelzebub)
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
                    vel_y = -12.5
                    score += 500
                    play_sfx("stomp")
                    if boss["hp"] <= 0:
                        game_state = "win"
                else:
                    damage_player()

        # Level Goal (Levels 1, 2, 3 -> leads into Level 4 Boss)
        if data["goal_x"] and player_rect.centerx >= data["goal_x"]:
            score += remaining_time * 10
            level_index += 1
            if level_index < len(LEVELS):
                load_level(level_index)
            else:
                game_state = "win"

        # Camera follow (fixed arena camera on Level 4 Boss)
        if data["boss"]:
            camera_x = 0
        else:
            target_cam = max(0, player_rect.centerx - BASE_WIDTH // 2)
            camera_x += int((target_cam - camera_x) * 0.15)

        # -------------------- DRAW GAMEPLAY --------------------
        bg = BACKGROUNDS[data["bg"]]
        parallax_x = -(camera_x // 4) % BASE_WIDTH
        screen.blit(bg, (parallax_x - BASE_WIDTH, 0))
        screen.blit(bg, (parallax_x, 0))

        tint = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        tint.fill((0, 0, 0, 55))
        screen.blit(tint, (0, 0))

        # Platforms
        for plat in platforms:
            r = plat.move(-camera_x, 0)
            if r.right < 0 or r.left > BASE_WIDTH:
                continue
            pygame.draw.rect(screen, data["platform_color"], r, border_radius=4)
            pygame.draw.rect(screen, data["trim_color"], (r.x, r.y, r.width, 6), border_radius=3)

        # Macca coins
        for coin in macca_items:
            r = coin.move(-camera_x, 0)
            pygame.draw.circle(screen, (255, 215, 65), r.center, 10)
            pygame.draw.circle(screen, (255, 250, 180), r.center, 5)

        # Goal Portal
        if data["goal_x"]:
            gx = data["goal_x"] - camera_x
            pygame.draw.rect(screen, (110, 235, 255), (gx, 360, 22, 120), border_radius=8)
            pygame.draw.rect(screen, (255, 255, 255), (gx + 5, 370, 12, 100), border_radius=5)

        # Enemies
        for enemy in enemies:
            er = enemy["rect"].move(-camera_x, 0)
            bob = int(4 * pygame.math.Vector2(1, 0).rotate_rad(time.time() * 6 + enemy["bob_offset"]).y)
            sprite = SPRITES["pixie"]
            if enemy["dir"] < 0:
                sprite = pygame.transform.flip(sprite, True, False)
            screen.blit(sprite, (er.x - 2, er.y - 4 + bob))

        # Boss
        if boss:
            br = boss["rect"].move(-camera_x, 0)
            if boss["hurt_timer"] <= 0 or int(time.time() * 18) % 2 == 0:
                bsprite = SPRITES["beelzebub"]
                if boss["dir"] > 0:
                    bsprite = pygame.transform.flip(bsprite, True, False)
                screen.blit(bsprite, (br.x - 5, br.y - 5))

        # Player
        if invuln_timer <= 0 or int(time.time() * 16) % 2 == 0:
            pr = player_rect.move(-camera_x, 0)
            psprite = SPRITES["player"]
            if not facing_right:
                psprite = pygame.transform.flip(psprite, True, False)
            screen.blit(psprite, (pr.x - 4, pr.y - 6))

        # HUD Bar
        hud_bg = pygame.Surface((BASE_WIDTH, 48), pygame.SRCALPHA)
        hud_bg.fill((10, 12, 26, 175))
        screen.blit(hud_bg, (0, 0))

        screen.blit(font_small.render(data["name"], True, (140, 225, 255)), (18, 14))
        screen.blit(font_small.render(f"Lives: {lives}", True, (255, 255, 255)), (360, 14))
        screen.blit(font_small.render(f"Macca: {score}", True, (255, 220, 95)), (490, 14))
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

    elif game_state == "gameover":
        screen.fill((28, 10, 18))
        draw_centered_text("GAME OVER", 180, font_title, (255, 85, 95))
        draw_centered_text(f"Final Macca: {score}", 260, font_med, (255, 220, 95))
        draw_centered_text("Press ENTER to Retry | ESC for Main Menu", 340, font_small, (215, 220, 235))

    elif game_state == "win":
        screen.fill((14, 28, 46))
        draw_centered_text("VICTORY!", 170, font_title, (110, 255, 185))
        draw_centered_text("Beelzebub has been defeated!", 245, font_med, (255, 255, 255))
        draw_centered_text(f"Final Macca: {score}", 295, font_med, (255, 220, 95))
        draw_centered_text("Press ENTER to Play Again | ESC for Main Menu", 365, font_small, (215, 220, 235))

    pygame.display.flip()
