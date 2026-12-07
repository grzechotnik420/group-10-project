with open("main-v4_3.py", "r", encoding="utf-8") as f:
    src = f.read()

# 1. Add OPENING_SLIDES and CREDITS_ENTRIES right after ENDING_SLIDES
opening_and_credits_data = '''
# -------------------- OPENING MOVIE & CREDITS --------------------

OPENING_SLIDES = [
    {
        "bg": "tokyo",
        "speaker": "PROLOGUE — THE CONCEPTION",
        "title": "TOKYO HAS FALLEN",
        "lines": [
            "A sudden cataclysm shattered the modern skyline,",
            "turning Tokyo into a wasteland ruled by warring demons.",
            "Ancient Leyline Founts pulse across the ruined streets.",
        ],
        "accent": (145, 135, 255),
    },
    {
        "bg": "demon_world",
        "speaker": "THREAT IN THE CATHEDRAL",
        "title": "THE LORD OF FLIES AWAKENS",
        "lines": [
            "From the depths of the Demon World, Beelzebub",
            "claims the Throne and hoards the city's Magatsuhi.",
            "Only one frosty hero dares to dash into the chaos...",
        ],
        "accent": (235, 95, 135),
    },
    {
        "bg": "title",
        "speaker": "JACK FROST",
        "title": "ENTER THE FROST HERO!",
        "lines": [
            '"Hee-ho! Leave it to me, ho! Time to freeze some demons!"',
            "Armed with Bufu ice magic and nimble jumps, Jack Frost",
            "sets out across Tokyo to reclaim the Throne!",
        ],
        "accent": (110, 230, 255),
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
'''

src = src.replace(
    "# -------------------- GAME STATE & HELPERS --------------------",
    opening_and_credits_data + "\n# -------------------- GAME STATE & HELPERS --------------------"
)

# 2. Update game_state comment & add opening/credits state variables
src = src.replace(
    'game_state = "menu"  # menu, name_entry, settings, playing, paused, ending, gameover, win',
    'game_state = "opening"  # opening, menu, name_entry, settings, playing, paused, ending, credits, gameover, win'
)

src = src.replace(
    "# Ending movie state\nending_slide_idx = 0\nending_timer = 0.0\nending_snow = []",
    """# Opening, Ending & Credits state
opening_slide_idx = 0
opening_timer = 0.0
ending_slide_idx = 0
ending_timer = 0.0
ending_snow = []
credits_scroll_y = float(BASE_HEIGHT + 40)"""
)

# 3. Add start_opening_movie() and start_credits() helpers
helpers_addition = '''
def start_opening_movie():
    global game_state, opening_slide_idx, opening_timer
    game_state = "opening"
    opening_slide_idx = 0
    opening_timer = 0.0
    play_music("title")


def start_credits():
    global game_state, credits_scroll_y
    game_state = "credits"
    credits_scroll_y = float(BASE_HEIGHT + 40)
    play_music("title")
'''

src = src.replace(
    "def start_new_game():",
    helpers_addition + "\ndef start_new_game():"
)

# 4. Update Main Menu options to 4 items: New Game, Opening Movie, Credits, Settings (or 5 with Quit)
old_menu_input = '''            # -------- MAIN MENU INPUT --------
            if game_state == "menu":
                if event.key in (pygame.K_UP, pygame.K_w):
                    menu_index = (menu_index - 1) % 3
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    menu_index = (menu_index + 1) % 3
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if menu_index == 0:
                        game_state = "name_entry"
                    elif menu_index == 1:
                        settings_index = 0
                        game_state = "settings"
                    elif menu_index == 2:
                        pygame.quit()
                        sys.exit()'''

new_menu_input = '''            # -------- OPENING MOVIE INPUT --------
            if game_state == "opening":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    opening_slide_idx += 1
                    opening_timer = 0.0
                    if opening_slide_idx >= len(OPENING_SLIDES):
                        game_state = "menu"
                elif event.key == pygame.K_ESCAPE:
                    game_state = "menu"

            # -------- CREDITS INPUT --------
            elif game_state == "credits":
                if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                    game_state = "menu"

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
                        start_credits()
                    elif menu_index == 3:
                        settings_index = 0
                        game_state = "settings"
                    elif menu_index == 4:
                        pygame.quit()
                        sys.exit()'''

assert old_menu_input in src, "old_menu_input not found"
src = src.replace(old_menu_input, new_menu_input)

# 5. Transition from ending movie into credits instead of straight to win
old_ending_input = '''            # -------- ENDING MOVIE INPUT --------
            elif game_state == "ending":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    ending_slide_idx += 1
                    ending_timer = 0.0
                    if ending_slide_idx >= len(ENDING_SLIDES):
                        game_state = "win"
                elif event.key == pygame.K_ESCAPE:
                    game_state = "win"'''

new_ending_input = '''            # -------- ENDING MOVIE INPUT --------
            elif game_state == "ending":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    ending_slide_idx += 1
                    ending_timer = 0.0
                    if ending_slide_idx >= len(ENDING_SLIDES):
                        start_credits()
                elif event.key == pygame.K_ESCAPE:
                    start_credits()'''

assert old_ending_input in src, "old_ending_input not found"
src = src.replace(old_ending_input, new_ending_input)

old_ending_auto = '''        if ending_timer >= 6.5:
            ending_timer = 0.0
            ending_slide_idx += 1
            if ending_slide_idx >= len(ENDING_SLIDES):
                game_state = "win"
                continue'''

new_ending_auto = '''        if ending_timer >= 6.5:
            ending_timer = 0.0
            ending_slide_idx += 1
            if ending_slide_idx >= len(ENDING_SLIDES):
                start_credits()
                continue'''

assert old_ending_auto in src, "old_ending_auto not found"
src = src.replace(old_ending_auto, new_ending_auto)

# 6. Update Main Menu render & add Opening + Credits render blocks
old_menu_render = '''    if game_state == "menu":
        screen.blit(BACKGROUNDS["title"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((8, 10, 26, 165))
        screen.blit(overlay, (0, 0))

        draw_centered_text("JACK FROST", 85, font_title, (120, 225, 255))
        draw_centered_text("DEMON DASH", 140, font_large, (255, 255, 255))

        options = ["New Game", "Settings", "Quit"]
        for i, label in enumerate(options):
            color = (255, 230, 95) if i == menu_index else (215, 220, 240)
            prefix = "> " if i == menu_index else "  "
            draw_centered_text(prefix + label, 215 + i * 44, font_med, color)

        # Saved Macca Records Leaderboard box
        if records:
            box_rect = pygame.Rect(BASE_WIDTH // 2 - 220, 355, 440, 130)
            box_surf = pygame.Surface((box_rect.width, box_rect.height), pygame.SRCALPHA)
            box_surf.fill((12, 16, 36, 185))
            screen.blit(box_surf, box_rect.topleft)
            pygame.draw.rect(screen, (110, 200, 255), box_rect, 1, border_radius=6)
            draw_centered_text("TOP MACCA RECORDS", 372, font_tiny, (255, 220, 95))
            for idx, rec in enumerate(records[:4]):
                row = f"{idx + 1}. {rec['name']:<12}  {rec['macca']} Macca  [{rec['difficulty']}]"
                draw_centered_text(row, 396 + idx * 21, font_tiny, (220, 230, 245))

        draw_centered_text("Arrows/WASD: Move | Space: Jump | X/Z: Bufu | F11: Fullscreen", 512, font_tiny, (180, 190, 220))'''

new_menu_render = '''    if game_state == "opening":
        opening_timer += dt
        if opening_timer >= 6.0:
            opening_timer = 0.0
            opening_slide_idx += 1
            if opening_slide_idx >= len(OPENING_SLIDES):
                game_state = "menu"
                continue

        slide = OPENING_SLIDES[opening_slide_idx]
        bg = BACKGROUNDS[slide["bg"]]

        zoom = 1.0 + 0.07 * (opening_timer / 6.0)
        zw, zh = int(BASE_WIDTH * zoom), int(BASE_HEIGHT * zoom)
        scaled_bg = pygame.transform.smoothscale(bg, (zw, zh))
        screen.blit(scaled_bg, ((BASE_WIDTH - zw) // 2, (BASE_HEIGHT - zh) // 2))

        # Cinematic letterbox bars
        pygame.draw.rect(screen, (5, 7, 16), (0, 0, BASE_WIDTH, 46))
        pygame.draw.rect(screen, (5, 7, 16), (0, BASE_HEIGHT - 165, BASE_WIDTH, 165))
        pygame.draw.line(screen, slide["accent"], (0, BASE_HEIGHT - 165), (BASE_WIDTH, BASE_HEIGHT - 165), 2)

        if opening_slide_idx == 2:
            portrait = pygame.transform.smoothscale(SPRITES["player"], (95, 112))
            screen.blit(portrait, (55, BASE_HEIGHT - 142))
            text_x = 180
        else:
            text_x = 70

        screen.blit(font_small.render(slide["speaker"], True, slide["accent"]), (text_x, BASE_HEIGHT - 148))
        screen.blit(font_med.render(slide["title"], True, (255, 255, 255)), (text_x, BASE_HEIGHT - 120))

        chars_visible = int(opening_timer * 44)
        for idx, line in enumerate(slide["lines"]):
            shown = line[:max(0, chars_visible)]
            chars_visible -= len(line)
            screen.blit(font_small.render(shown, True, (220, 230, 245)), (text_x, BASE_HEIGHT - 82 + idx * 24))

        screen.blit(font_small.render("ENTER: Next  |  ESC: Skip Intro", True, (150, 165, 195)), (BASE_WIDTH - 265, 14))

    elif game_state == "credits":
        screen.blit(BACKGROUNDS["cathedral"], (0, 0))
        overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
        overlay.fill((8, 10, 24, 205))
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

        # Once credits finish scrolling off top, return to menu
        if y_cursor < -40:
            game_state = "menu"

        # Top/bottom fade bars + prompt
        pygame.draw.rect(screen, (6, 8, 18), (0, 0, BASE_WIDTH, 40))
        pygame.draw.rect(screen, (6, 8, 18), (0, BASE_HEIGHT - 38, BASE_WIDTH, 38))
        draw_centered_text("Hold DOWN to Fast-Forward  |  ENTER / ESC: Back to Menu", BASE_HEIGHT - 19, font_tiny, (175, 190, 220))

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

        # Saved Macca Records Leaderboard box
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

        draw_centered_text("Arrows/WASD: Move | Space: Jump | X/Z: Bufu | F11: Fullscreen", 514, font_tiny, (180, 190, 220))'''

assert old_menu_render in src, "old_menu_render not found"
src = src.replace(old_menu_render, new_menu_render)

with open("main-v5.py", "w", encoding="utf-8") as f:
    f.write(src)

import py_compile
py_compile.compile("main-v5.py", doraise=True)
print("Successfully compiled main-v5.py")