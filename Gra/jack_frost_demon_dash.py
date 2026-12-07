import pygame
import sys
import time

pygame.init()

# -------------------- SETTINGS --------------------

WIDTH, HEIGHT = 800, 450
FPS = 60

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Jack Frost: Demon Dash")

clock = pygame.time.Clock()

CHARACTER = "frost"  # Change to "lantern" for Jack-o'-Lantern

PLAYER_COLOR = (100, 220, 255) if CHARACTER == "frost" else (255, 150, 30)

# Put your own music files in a folder named "music".
MUSIC = [
    "music/title.ogg",
    "music/level1.ogg",
    "music/level2.ogg",
    "music/level3.ogg",
    "music/boss.ogg"
]

# -------------------- LEVEL DATA --------------------

levels = [
    {
        "name": "Abandoned Tokyo",
        "platforms": [
            (0, 410, 600, 40), (700, 410, 600, 40),
            (1400, 410, 600, 40), (250, 320, 130, 20),
            (480, 250, 140, 20), (850, 330, 130, 20),
            (1100, 260, 160, 20), (1500, 320, 150, 20)
        ],
        "enemies": [(350, 380), (950, 380), (1200, 230)],
        "goal": 1850,
        "boss": None
    },
    {
        "name": "The Demon World",
        "platforms": [
            (0, 410, 450, 40), (550, 410, 450, 40),
            (1100, 410, 400, 40), (1600, 410, 400, 40),
            (200, 300, 120, 20), (650, 290, 130, 20),
            (900, 220, 130, 20), (1200, 300, 130, 20),
            (1500, 240, 150, 20), (1750, 310, 120, 20)
        ],
        "enemies": [(300, 270), (750, 260), (1300, 270), (1700, 380)],
        "goal": 1900,
        "boss": None
    },
    {
        "name": "The Cathedral",
        "platforms": [
            (0, 410, 500, 40), (500, 410, 500, 40),
            (1000, 410, 1000, 40), (250, 300, 150, 20),
            (650, 300, 150, 20), (1100, 300, 150, 20)
        ],
        "enemies": [(350, 380), (850, 380)],
        "goal": None,
        "boss": (1550, 330)
    }
]

# -------------------- PLAYER AND GAME STATE --------------------

player = pygame.Rect(60, 340, 32, 45)
speed = 5
jump_power = -13
gravity = 0.6
velocity_y = 0
on_ground = False

lives = 3
level_index = 0
camera_x = 0
game_state = "title"

platforms = []
enemies = []
boss = None
boss_health = 3
level_start = 0


def load_music(number):
    """Load and loop a music track. The game still works without music files."""
    try:
        pygame.mixer.music.load(MUSIC[number])
        pygame.mixer.music.play(-1)
    except (pygame.error, IndexError):
        pass


def load_level(index):
    global enemies, platforms, boss, boss_health
    global velocity_y, level_start

    data = levels[index]
    platforms = [pygame.Rect(p) for p in data["platforms"]]
    enemies = [pygame.Rect(x, y, 35, 30) for x, y in data["enemies"]]

    boss = None
    boss_health = 3

    if data["boss"]:
        boss = pygame.Rect(data["boss"][0], data["boss"][1], 90, 80)

    player.x = 60
    player.y = 340
    velocity_y = 0
    level_start = time.time()

    if index == 2:
        load_music(4)
    else:
        load_music(index + 1)


def draw_text(text, x, y, size=36, color=(255, 255, 255)):
    selected_font = pygame.font.Font(None, size)
    image = selected_font.render(text, True, color)
    screen.blit(image, (x, y))


# -------------------- MAIN GAME LOOP --------------------

load_music(0)

while True:
    clock.tick(FPS)

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            pygame.quit()
            sys.exit()

        if event.type == pygame.KEYDOWN:
            if game_state == "title" and event.key == pygame.K_RETURN:
                game_state = "playing"
                load_level(0)

            elif game_state in ("gameover", "win") and event.key == pygame.K_RETURN:
                lives = 3
                level_index = 0
                game_state = "playing"
                load_level(0)

    keys = pygame.key.get_pressed()

    # -------------------- TITLE SCREEN --------------------

    if game_state == "title":
        screen.fill((15, 15, 45))
        draw_text("JACK FROST:", 235, 120, 65)
        draw_text("DEMON DASH", 235, 180, 65, (100, 220, 255))
        draw_text("Press ENTER to start", 275, 300, 30)
        draw_text("Move: A/D or arrows | Jump: SPACE or UP", 180, 360, 24)

    # -------------------- GAMEPLAY --------------------

    elif game_state == "playing":
        data = levels[level_index]
        remaining_time = 100 - int(time.time() - level_start)

        if remaining_time <= 0:
            game_state = "gameover"

        previous_bottom = player.bottom

        # Horizontal movement
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            player.x -= speed
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            player.x += speed

        # Jump
        if (keys[pygame.K_SPACE] or keys[pygame.K_UP]) and on_ground:
            velocity_y = jump_power
            on_ground = False

        # Horizontal platform collision
        for platform in platforms:
            if player.colliderect(platform):
                if player.centerx < platform.centerx:
                    player.right = platform.left
                else:
                    player.left = platform.right

        # Gravity and vertical platform collision
        velocity_y += gravity
        player.y += int(velocity_y)
        on_ground = False

        for platform in platforms:
            if player.colliderect(platform):
                if velocity_y > 0:
                    player.bottom = platform.top
                    velocity_y = 0
                    on_ground = True
                elif velocity_y < 0:
                    player.top = platform.bottom
                    velocity_y = 0

        # Falling off the level
        if player.top > HEIGHT:
            lives -= 1
            player.x, player.y = 60, 340
            velocity_y = 0
            if lives <= 0:
                game_state = "gameover"

        # Enemies
        for enemy in enemies[:]:
            enemy.x += 2
            if enemy.x > 1300:
                enemy.x = 300

            if player.colliderect(enemy):
                if velocity_y > 0 and previous_bottom <= enemy.top + 10:
                    enemies.remove(enemy)
                    velocity_y = jump_power * 0.7
                else:
                    lives -= 1
                    player.x, player.y = 60, 340
                    velocity_y = 0
                    if lives <= 0:
                        game_state = "gameover"

        # Final boss
        if boss:
            boss.x += 2
            if boss.x > 1750 or boss.x < 1400:
                boss.x -= 4

            if player.colliderect(boss):
                if velocity_y > 0 and previous_bottom <= boss.top + 15:
                    boss_health -= 1
                    velocity_y = jump_power * 0.8
                else:
                    lives -= 1
                    player.x, player.y = 60, 340
                    velocity_y = 0
                    if lives <= 0:
                        game_state = "gameover"

            if boss_health <= 0:
                game_state = "win"

        # Finish a level
        if data["goal"] and player.x >= data["goal"]:
            level_index += 1
            load_level(level_index)

        # Camera follows the player
        camera_x = max(0, player.x - WIDTH // 2)

        # -------------------- DRAWING --------------------

        screen.fill((20, 20, 55))

        # Simple background decorations
        for i in range(10):
            x = i * 120 - (camera_x // 3) % 120
            pygame.draw.circle(screen, (55, 55, 100),
                               (x, 80 + (i % 3) * 40), 4)

        # Platforms
        for platform in platforms:
            rect = platform.move(-camera_x, 0)
            pygame.draw.rect(screen, (80, 65, 110), rect)
            pygame.draw.rect(screen, (150, 120, 180),
                             (rect.x, rect.y, rect.width, 5))

        # Enemies
        for enemy in enemies:
            pygame.draw.rect(screen, (200, 60, 90),
                             enemy.move(-camera_x, 0))

        # Boss
        if boss:
            pygame.draw.rect(screen, (150, 40, 100),
                             boss.move(-camera_x, 0))

        # Level exit
        if data["goal"]:
            pygame.draw.rect(
                screen, (255, 220, 50),
                (data["goal"] - camera_x, 340, 15, 70)
            )

        # Player
        pygame.draw.rect(screen, PLAYER_COLOR, player.move(-camera_x, 0))

        # HUD
        draw_text(data["name"], 20, 15, 30)
        draw_text(f"Time: {remaining_time}", 650, 15, 30)
        draw_text(f"Lives: {lives}", 20, 50, 25)

        if boss:
            draw_text(f"Boss HP: {boss_health}", 620, 50, 25)

    # -------------------- GAME OVER --------------------

    elif game_state == "gameover":
        screen.fill((40, 10, 25))
        draw_text("GAME OVER", 270, 150, 65, (255, 80, 80))
        draw_text("Press ENTER to try again", 245, 250, 30)

    # -------------------- VICTORY --------------------

    elif game_state == "win":
        screen.fill((15, 35, 55))
        draw_text("YOU WIN!", 300, 140, 65, (100, 255, 180))
        draw_text("The demons have been defeated!", 180, 220, 30)
        draw_text("Press ENTER to play again", 240, 300, 30)

    pygame.display.update()
