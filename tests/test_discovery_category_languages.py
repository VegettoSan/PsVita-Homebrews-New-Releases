"""Regression fixtures, no network or publication."""
import unittest

from discovery_enrichment import classify_category, readme_purpose
from discovery_category_languages import normalize


IDS = {
    "games": ["platformer", "puzzle", "racing", "rpg", "board", "card", "rhythm", "strategy", "arcade"],
    "ports": ["rpg", "racing", "other"], "emulators": ["other"],
    "utilities": ["file-manager", "terminal", "calculator", "notes", "other"],
    "system": ["diagnostics", "recovery"], "media": ["video-player", "music-player"],
    "networking": ["messaging", "ftp", "web-browser"], "plugins": ["input", "other"],
    "customization": ["themes", "fonts"], "modding": ["translation", "textures"],
    "development": ["development-tools", "libraries"], "demos": ["proof-of-concept", "graphics-demo"],
    "education": ["learning", "mathematics", "language"], "accessibility": ["visual", "assistive-tools"],
    "preservation": ["archival", "preservation-tools"],
}
TAXONOMY = [{"id": cid, "subcategories": [{"id": sid} for sid in subs]}
            for cid, subs in IDS.items()]


class MultilingualClassifierTest(unittest.TestCase):
    def classify(self, description, readme="", kind="homebrew", taxonomy=TAXONOMY):
        return classify_category("", description, readme, kind, taxonomy)

    def test_directional_port_with_playable_race_evidence(self):
        fixtures = [
            ("Need for Speed III: Hot Pursuit, on the PS Vita",
             "A port of Need for Speed III: Hot Pursuit (1998) to the PS Vita, "
             "built on static recompilation. The release build uses the patch, "
             "so races run natively at 960x544 with in-race menus."),
            ("Dust Circuit", "A native port of Dust Circuit to the PlayStation Vita. "
             "Race against AI cars. Lap times are recorded."),
        ]
        for description, readme in fixtures:
            with self.subTest(description=description):
                result = self.classify(description, readme)
                self.assertEqual((result["category_id"], result["subcategory_ids"]), ("ports", ["racing"]))
                self.assertEqual(result["classification_source"], "v23_directional_racing_port")

    def test_race_evidence_never_identifies_a_tool_or_unreleased_plan_as_a_port(self):
        for description, readme in [
            ("Save editor for Dust Circuit on PS Vita",
             "A port of Dust Circuit to the PS Vita. Race against AI. Lap times are recorded."),
            ("Dust Circuit for Vita",
             "Planning: a port of Dust Circuit to the PS Vita. Race against AI. Lap times are recorded."),
            ("Dust Circuit for Vita", "A port of Dust Circuit to the PS Vita. Lap times are recorded."),
            ("Dust Circuit for Vita",
             "A port of Dust Circuit to PC. Race against AI. Lap times are recorded."),
        ]:
            with self.subTest(description=description, readme=readme):
                self.assertNotEqual(self.classify(description, readme).get("classification_source"),
                                    "v23_directional_racing_port")
        result = self.classify("Dust Circuit", "A port of Dust Circuit to the PS Vita. "
                               "Race against AI. Lap times are recorded.",
                               taxonomy=[{"id": "ports", "subcategories": [{"id": "other"}]}])
        self.assertNotIn("racing", result["subcategory_ids"])

    def test_v71_source_purpose_real_cases(self):
        taxonomy = [{"id": "ports", "subcategories": [{"id": x} for x in ("fps", "racing", "other")]},
                    {"id": "plugins", "subcategories": [{"id": x} for x in ("system", "networking", "other")]},
                    {"id": "utilities", "subcategories": [{"id": "installer"}]},
                    {"id": "networking", "subcategories": [{"id": "ftp"}]}]
        cases = [
            ("A port for PSVita of the Android Version of the Asphalt7",
             "A port of the Android version of **Asphalt 7: Heat** (Gameloft, v1.1.2h) to the PlayStation Vita.",
             "ports", "racing"),
            ("A port for PSVita of the Android Version of the Game Reckless Racing 3",
             "A port of the Android version of Reckless Racing 3 to the PlayStation Vita.\n60 fps; kubridge.skprx required.",
             "ports", "racing"),
            ("Sleep-prevention toggle for the PS Vita Quick Menu",
             "Caffeine for Vita adds a sleep-prevention toggle. The VPK installer includes QuickMenuReborn 2.5. The Quick Menu plugin remains installed.",
             "plugins", "system"),
            ("VitaShell-compatible FTP server toggle for the PS Vita Quick Menu",
             "FTP for Vita adds a VitaShell-compatible FTP server to the PS Vita Quick Menu. The installer includes QuickMenuReborn 2.5. The plugin remains installed.",
             "plugins", "networking"),
        ]
        for desc, body, cid, sid in cases:
            with self.subTest(desc=desc):
                result = self.classify(desc, body, taxonomy=taxonomy)
                self.assertEqual(result["state"], "suggested")
                self.assertEqual(result["category_id"], cid)
                self.assertEqual(result["subcategory_ids"], [sid])
        self.assertNotEqual(self.classify("Save editor for Asphalt 7", "Asphalt 7", taxonomy=taxonomy)["category_id"], "ports")
        self.assertNotEqual(self.classify("Quick Menu installer", "Includes QuickMenuReborn 2.5", taxonomy=taxonomy)["category_id"], "plugins")
        real_fps = self.classify("Game port of a first-person shooter", taxonomy=taxonomy)
        self.assertIn("fps", real_fps["subcategory_ids"])

    def test_v8_generic_product_and_other_fallback(self):
        from discovery_enrichment import classify_source_purpose
        taxonomy = [{"id": "ports", "subcategories": [{"id": x} for x in ("fps", "racing", "engine-port", "other")]},
                    {"id": "utilities", "subcategories": [{"id": "other"}]},
                    {"id": "emulators", "subcategories": [{"id": "other"}]}]
        cases = [
            ("Native PS Vita loader for an unfamiliar game", "It runs the game's own binary from your APK.", "other"),
            ("Reimplementation for PS Vita", "A standalone attempt at recreating the original game engine. Supply your own legally obtained copy of the games.", "engine-port"),
            ("A port for PSVita of the Android version of the game Example", "Runs at 60 FPS.", "other"),
        ]
        for desc, body, sub in cases:
            with self.subTest(desc=desc):
                r = classify_source_purpose("", desc, body, "", [], "homebrew", taxonomy)
                self.assertEqual((r["category_id"], r["subcategory_ids"]), ("ports", [sub]))
        for desc in ("Unknown project", "Save editor for a game", "Android to PS Vita port of an unknown project"):
            r = classify_source_purpose("racing game", desc, "", "", ["ports"], "homebrew", taxonomy)
            self.assertNotEqual(r["category_id"], "ports")
        r = classify_source_purpose("", "Native PS Vita port of a Game Boy Advance emulator",
                                    "Uses game files.", "", [], "homebrew", taxonomy)
        self.assertEqual(r["category_id"], "emulators")

    def test_all_categories_and_languages(self):
        cases = [
            ("Juego de plataformas para PS Vita", "games", "platformer"),
            ("Port de un juego de rol para PS Vita", "ports", "rpg"),
            ("Émulateur de console pour PS Vita", "emulators", None),
            ("Plugin de kernel para PS Vita", "plugins", None),
            ("Gerenciador de arquivos para PS Vita", "utilities", "file-manager"),
            ("Diagnóstico del sistema para PS Vita", "system", "diagnostics"),
            ("Lettore video per PS Vita", "media", "video-player"),
            ("Navigateur web pour PS Vita", "networking", "web-browser"),
            ("Gestore di temi per PS Vita", "customization", "themes"),
            ("Parche de traducción para PS Vita", "modding", "translation"),
            ("Entwicklungswerkzeug für PS Vita", "development", "development-tools"),
            ("Prova de conceito para PS Vita", "demos", "proof-of-concept"),
            ("Образовательное приложение для PS Vita", "education", "learning"),
            ("Lecteur d'écran pour PS Vita", "accessibility", "visual"),
            ("Arquivo histórico de software para PS Vita", "preservation", "archival"),
            ("PS Vita 音楽プレーヤー", "media", "music-player"),
            ("PS Vita 文件管理器", "utilities", "file-manager"),
            ("Offline encyclopedia for PS Vita", "education", None),
        ]
        for description, cid, sid in cases:
            with self.subTest(description=description):
                result = self.classify(description)
                self.assertEqual(result["state"], "suggested")
                self.assertEqual(result["category_id"], cid)
                if sid:
                    self.assertIn(sid, result["subcategory_ids"])

    def test_non_purpose_sections_and_negation(self):
        for header in ("Requisitos", "Características", "Dependências", "Fonctionnalités",
                       "Requisiti", "Funktionen", "Требования", "インストール", "依赖"):
            with self.subTest(header=header):
                result = self.classify("Proyecto PS Vita", "# Proyecto\n## " + header + "\nGestor de archivos")
                self.assertEqual(result["state"], "missing")
        for description in ("No es un gestor de archivos", "Requiere un gestor de archivos",
                            "Android to PS Vita port of an unknown project"):
            with self.subTest(description=description):
                self.assertNotEqual(self.classify(description)["state"], "suggested")

    def test_conflicts_and_canonical_taxonomy(self):
        self.assertEqual(self.classify("Gestor de archivos y reproductor de música")["state"], "ambiguous")
        self.assertEqual(self.classify("Gestor de archivos", taxonomy=[])["state"], "missing")
        result = self.classify("Gestor de archivos", taxonomy=[{"id": "utilities", "subcategories": []}])
        self.assertEqual(result["subcategory_ids"], [])
        self.assertNotEqual(self.classify("Port de un juego para PS Vita", kind="patch")["category_id"], "ports")
        self.assertNotEqual(self.classify("Port de un editor para PS Vita")["category_id"], "ports")
        self.assertEqual(self.classify("Emulador de terminal para PS Vita")["category_id"], "utilities")
        self.assertEqual(self.classify("Port de un juego de rol para PS Vita")["category_id"], "ports")

    def test_localized_description_and_target_direction(self):
        result = self.classify("Proyecto PS Vita", "# Nombre\n---\n## Descripción\nGestor de archivos\n## Requisitos\nReproductor de música")
        self.assertEqual(result["category_id"], "utilities")
        self.assertEqual(self.classify("Port de un emulador de PS Vita para Windows")["state"], "target_review")
        self.assertEqual(self.classify("PS Vita 不是文件管理器")["state"], "missing")

    def test_real_port_purpose_regressions(self):
        desc = "Port Nativo de Dungeon DeathBall, un RogueLike de DodgeBall"
        readme = "Port nativo de **Dungeon Deathball** para PlayStation Vita, escrito en C++17 desde cero (no es un emulador ni un wrapper de Unity). Todas las pantallas se reconstruyen a partir de los datos de interfaz del juego original, que se extraen de tu propia copia de Steam directamente en la consola."
        for text in (readme, "Port nativo de Dungeon Deathball para PS Vita. Datos del juego original.",
                     "# Dungeon Deathball PSVITA\n---\n## Español\n" + readme + "\n### Requisitos\nGestor de archivos"):
            result = self.classify(desc, text)
            self.assertEqual(result["category_id"], "ports")
        readme = "Might and Magic VI, VII and VIII on PlayStation Vita, through OpenYAMM.\nMMMerge Vita is an unofficial Vita port of OpenYAMM, bringing together the worlds of Might and Magic VI, VII and VIII. Vita controls and an in-game guide are included."
        result = self.classify("Might and Magic VI, VII and VIII on PlayStation Vita", readme)
        self.assertEqual(result["category_id"], "ports")
        self.assertIn("rpg", result["subcategory_ids"])
        for desc in (
            "Port nativo de un editor de partidas para PS Vita. Usa datos del juego original.",
            "Gestor de archivos para PS Vita. Copia los datos de interfaz del juego original.",
            "Port nativo de un proyecto desconocido para PS Vita",
            "Editor de partidas: Port nativo de Example para PS Vita. Datos del juego original.",
            "Port de un emulador de PS Vita para Windows",
        ):
            with self.subTest(desc=desc):
                self.assertNotEqual(self.classify(desc)["category_id"], "ports")
        self.assertEqual(self.classify("Proyecto PS Vita", "Datos de interfaz del juego original")["state"], "missing")
        self.assertEqual(self.classify("Juego original para PS Vita")["category_id"], "games")

    def test_v7_reviewed_subjects_and_advisory_similarity(self):
        from discovery_enrichment import classify_source_purpose
        from discovery_purpose import root_purpose, similarity_advice
        for desc in ("iOS to PSVita port of The Sims 3", "iOS to PS Vita port of Real Racing HD",
                     "iOS to PS Vita port of Ubisoft Rayman Fiesta Run",
                     "Native port of Temple Run for PlayStation Vita",
                     "An unofficial, native **iOS-to-PS Vita wrapper port** of *Temple Run* v1.5",
                     "Android to PS Vita port of Gameloft\x27s GT Racing Hyundai Edition",
                     "iOS to PS Vita port of H.A.W.X",
                     "An unofficial PlayStation Vita port of iOS Mushihimesama",
                     "Raptor Vita Port is a native PS Vita port of Raptor: Call of the Shadows"):
            with self.subTest(desc=desc):
                # Publisher prefix is optional; only explicit port claims count.
                result = self.classify(desc)
                self.assertEqual(result["category_id"], "ports")
        for desc in ("The Sims 3", "iOS to PS Vita port of The Sims 3 save editor",
                     "Temple Run asset builder for PS Vita"):
            self.assertNotEqual(self.classify(desc)["category_id"], "ports")
        opening, paths = root_purpose([("README.md", "# Project\n\n[Downloads](#d) · [Install](#i)\n\nNative port of Temple Run for PlayStation Vita.\n\n## Requirements\nFile manager"),
                                       ("README.es.md", "# Proyecto\n\nPort de un juego para PS Vita."),
                                       ("vendor/README.md", "Web browser for PS Vita.")])
        self.assertNotIn("Downloads", opening)
        self.assertNotIn("File manager", opening)
        self.assertNotIn("Web browser", opening)
        self.assertEqual(len(paths), 2)
        self.assertEqual(self.classify("一款在psvita上运行的现代风格的网易云播放器")["category_id"], "media")
        result = classify_source_purpose("", "Unknown project", "", "", ["emulator", "game"], "homebrew", TAXONOMY)
        self.assertEqual(result["state"], "missing")
        apps = [{"id": "sample", "category_id": "utilities", "description": "Manage encrypted files folders directories locally"}]
        advice = similarity_advice("Manage encrypted files folders directories", "", apps, TAXONOMY)
        self.assertEqual(advice[0]["app_id"], "sample")
        self.assertEqual(result["state"], "missing")

    def test_preservation_note_does_not_replace_technical_category(self):
        from discovery_enrichment import classify_source_purpose
        for phrase in ("Not for distribution.", "No redistribuir.", "Do not redistribute."):
            result = classify_source_purpose("", "Formula 1 inspired racer for PS Vita",
                phrase, "", [], "homebrew", TAXONOMY)
            self.assertEqual(result["state"], "suggested")
            self.assertEqual(result["category_id"], "games")
            self.assertIn("racing", result["subcategory_ids"])
            self.assertEqual(result["distribution_note"]["source"], "developer_source")

    def test_v11_executable_game_identity(self):
        from discovery_enrichment import classify_source_purpose
        cases = [
            ("Galaxy on Fire 3D · PS Vita IPA Loader",
             "This project is a loader that runs the iOS binary of Galaxy on Fire 3D directly on the PS Vita. It provides compatibility layers for Objective-C, OpenGL ES 1.1, audio and input, so the original ARMv6 executable runs without being rewritten."),
            ("Illusion of Gaia (SNES) native port: Linux, Windows, macOS, Switch, Android, 3DS and PS Vita. Bring your own ROM.",
             "A native PC and console port of Illusion of Gaia built on a static-recompilation framework, with languages, an MSU-1 soundtrack, HD scaling, New Game+ and more."),
            ("Native ports of The Need for Speed: Special Edition for Windows (64-bit), macOS, PlayStation 3 and PlayStation Vita, made by static recompilation of the original game program.",
             "The game runs natively without an emulator or compatibility layer."),
        ]
        for desc, body in cases:
            with self.subTest(description=desc):
                result = classify_source_purpose("", desc, body, "", [], "homebrew", TAXONOMY)
                self.assertEqual(result["category_id"], "ports")
                self.assertEqual(result["classification_source"], "v11_executable_game_product")
        for desc, body in [
            ("PS Vita IPA loader", "Install IPA files. Requires a separate game."),
            ("PS Vita save editor", cases[0][1]),
            ("PS Vita plugin for audio and input", cases[0][1]),
            ("Static recompilation compiler tool for PS Vita", cases[1][1]),
            ("Native port of a file manager for PS Vita", "Built with static recompilation. Bring your own ROM."),
        ]:
            with self.subTest(description=desc):
                result = classify_source_purpose("", desc, body, "", [], "homebrew", TAXONOMY)
                self.assertNotEqual(result.get("classification_source"), "v11_executable_game_product")

    def test_v12_playable_simulation_purpose(self):
        from discovery_enrichment import classify_source_purpose
        taxonomy = [
            {"id": "games", "subcategories": [{"id": "simulation"}, {"id": "other"}]},
            {"id": "ports", "subcategories": [{"id": "simulation"}, {"id": "engine-port"}, {"id": "other"}]},
            {"id": "development", "subcategories": [{"id": "other"}]},
            {"id": "utilities", "subcategories": [{"id": "other"}]},
        ]
        engine = "A life simulation engine for PlayStation Vita, compatible with The Sims Legacy Collection.\n\nVitaSim is a new engine, written from scratch for the PS Vita, that plays The Sims (2000) from the files of your own copy of The Sims Legacy Collection. It aims to look and behave as closely as possible to the original PC game."
        police = "An open-world, low-poly police simulator for the PS Vita, inspired by LSPDFR."
        for desc, body, cid, subs in [
            ("The Sims1 PC Legacy Collection for PS Vita", engine, "ports", ["engine-port", "simulation"]),
            (police, police + "\n\nAlmost everything you read is inside the game world.", "games", ["simulation"]),
        ]:
            with self.subTest(description=desc):
                result = classify_source_purpose("", desc, body, "", [], "homebrew", taxonomy)
                self.assertEqual(result["category_id"], cid)
                self.assertEqual(result["subcategory_ids"], subs)
                self.assertEqual(result["classification_source"], "v12_playable_simulation")
        for desc, body in [
            ("Game development library for PS Vita", engine),
            ("PS Vita asset editor", engine),
            ("Life simulation engine for PS Vita", "A reusable framework to develop games."),
            (police, "A rendering experiment; no playable simulation."),
        ]:
            with self.subTest(description=desc):
                result = classify_source_purpose("", desc, body, "", [], "homebrew", taxonomy)
                self.assertNotEqual(result.get("classification_source"), "v12_playable_simulation")

    def test_expanded_subcategory_evidence(self):
        from discovery_category_languages import expanded_subcategories
        from discovery_enrichment import classify_source_purpose
        taxonomy = [{"id":"ports","subcategories":[{"id":s} for s in ("sports","rhythm","fighting","horror","visual-novel","other")]},
                    {"id":"utilities","subcategories":[{"id":s} for s in ("homebrew-store","other")]}]
        for desc, tag in [("iOS to PSVita Port of PES 2011","sports"), ("PS Vita port of StepMania 5","rhythm")]:
            result = classify_source_purpose("", desc, "", "", [], "homebrew", taxonomy)
            self.assertEqual(result["category_id"], "ports")
            self.assertIn(tag, result["subcategory_ids"])
        self.assertEqual(expanded_subcategories("ports","A survival horror game","","other".split(),{"horror","survival","other"}),["horror","survival"])
        self.assertEqual(expanded_subcategories("ports","A platformer inspired by a horror game","",["platformer"],{"platformer","horror"}),["platformer"])
        self.assertEqual(expanded_subcategories("ports","A horror game","",["other"],{"other"}),[])
        self.assertEqual(expanded_subcategories("utilities","A homebrew store for PS Vita","",["other"],{"homebrew-store","other"}),["homebrew-store"])
        self.assertEqual(expanded_subcategories("media","Audiobookshelf client","",["audio"],{"audio","audiobooks"}),["audiobooks","audio"])

    def test_precise_emulator_platforms(self):
        from discovery_enrichment import classify_source_purpose
        from discovery_category_languages import expanded_subcategories
        ids = {"nintendo-3ds", "nintendo-ds", "amiga", "commodore",
               "commodore-64", "chip-8", "pico-8", "atari", "atari-lynx",
               "sega-model-1", "arcade", "macintosh", "ibm-pc", "zx-spectrum",
               "game-runtimes", "multi-system", "psp", "other"}
        taxonomy = [{"id":"emulators","subcategories":[{"id":x} for x in ids]}]
        cases = [
            ("Nintendo 3DS emulator for PS Vita", "nintendo-3ds"),
            ("Emulador de Nintendo 3DS para PS Vita", "nintendo-3ds"),
            ("Amiga 500/1200 emulator for PSVITA.", "amiga"),
            ("Commodore 64 emulator.", "commodore-64"),
            ("CHIP-8/SCHIP-8 emulator for PS Vita.", "chip-8"),
            ("Atari Lynx emulator for PS Vita.", "atari-lynx"),
            ("Sega Model 1 emulator for PS Vita.", "sega-model-1"),
            ("68k Macintosh emulator for PSVITA.", "macintosh"),
            ("Multiplatform x86 emulator.", "ibm-pc"),
            ("ZX Spectrum 48k emulator.", "zx-spectrum"),
        ]
        for desc, tag in cases:
            with self.subTest(description=desc):
                result = classify_source_purpose("", desc, "", "", [], "homebrew", taxonomy)
                self.assertEqual(result["category_id"], "emulators")
                self.assertEqual(result["subcategory_ids"][0], tag)
        self.assertEqual(expanded_subcategories("emulators", "A PICO-8 player for PS Vita", "", ["other"], ids), ["pico-8"])
        self.assertEqual(expanded_subcategories("emulators", "A MUGEN interpreter for PS Vita", "", ["other"], ids), ["game-runtimes"])
        self.assertEqual(expanded_subcategories("emulators", "A 3DS emulator for PS Vita inspired by a PSP emulator", "", ["other"], ids), ["nintendo-3ds"])
        self.assertEqual(expanded_subcategories("emulators", "Multi-system emulator for 3DS", "", ["multi-system"], ids)[0], "multi-system")
        self.assertEqual(expanded_subcategories("emulators", "A 3DS emulator for PS Vita", "", ["other"], {"other"}), [])

    def test_general_structured_purpose_and_intro_extraction(self):
        from discovery_purpose import root_purpose
        from discovery_enrichment import classify_source_purpose
        from discovery_category_languages import structured_product_purpose
        ids = {"ports": ["engine-port", "game-collection", "rpg", "strategy", "other"],
               "games": ["game-collection", "other"],
               "utilities": ["launcher", "other"],
               "education": ["programming", "other"],
               "networking": ["web-browser", "other"]}
        taxonomy = [{"id": k, "subcategories": [{"id": x} for x in v]} for k, v in ids.items()]
        source = "# Example\n\n- A PS Vita launcher with some mini apps/games.\n- Written in C language\n\n## Features\n- A music player for PS Vita.\n## Requirements\n- A file manager for PS Vita.\n"
        opening, _ = root_purpose([("README.md", source)])
        self.assertIn("launcher", opening)
        self.assertNotIn("music player", opening)
        self.assertNotIn("file manager", opening)
        fixtures = [
            ("Vita homebrew written in C", opening, "", "utilities", "launcher"),
            ("A native PS Vita client for a fantasy RPG", "It runs the live web game in an embedded runtime. Offline build of the game also supported.", "", "ports", None),
            ("A standalone engine reimplementation", "Recreating the game engine. Supply your own copy of the games.\nSupported platform: PlayStation Vita", "", "ports", "engine-port"),
            ("A tribute to a fictional console for PS Vita", "A pretend console with fifty cartridges built from scratch. Our own art and music.", "", "games", "game-collection"),
            ("Sorting exercise for PS Vita", "A trainer or visualizer for school students. Practice sorting algorithms and stack operations.", "", "education", "programming"),
            ("A Vita port using the Android engine data", "A Vita port using the same Android engine data.", "The game starts and gameplay works.", "ports", None),
            ("A port of a collection of eight games to PS Vita", "All games are playable offline.", "", "ports", "game-collection"),
        ]
        for desc, body, release, cid, tag in fixtures:
            with self.subTest(description=desc):
                result = structured_product_purpose(desc, body, "homebrew", taxonomy, release)
                self.assertIsNotNone(result)
                self.assertEqual(result["category_id"], cid)
                if tag:
                    self.assertIn(tag, result["subcategory_ids"])
        # Integration uses the same semantic result, with canonical IDs.
        result = classify_source_purpose("", "Vita homebrew written in C", opening, "", [], "homebrew", taxonomy)
        self.assertEqual(result["category_id"], "utilities")
        self.assertIn("launcher", result["subcategory_ids"])
        for desc, body in [
            ("A save editor for PS Vita", "It runs the live game in an embedded runtime."),
            ("A native PS Vita client for a game", "Shows stats and cloud saves."),
            ("A game development engine for PS Vita", "A library for creating games."),
            ("A generic browser for PS Vita", "It runs the live game in an embedded runtime."),
            ("An unknown project for PS Vita", "Requires an emulator and an original game."),
            ("A collection of screenshots for PS Vita", "Built from scratch."),
            ("An Android port for PS Vita", "Uses Android files."),
        ]:
            with self.subTest(negative=desc):
                self.assertIsNone(structured_product_purpose(desc, body, "homebrew", taxonomy))
        opening, _ = root_purpose([("README.md", "# Engine\nRecreating the engine.\n## Features\n- A launcher for PS Vita.\n### Platforms\n- Windows\n- PlayStation Vita (Tested on 3.65)\n## Requirements\n- A file manager\n")])
        self.assertIn("Supported platform: PlayStation Vita", opening)
        self.assertNotIn("launcher", opening)
        self.assertNotIn("file manager", opening)

    def test_v16_explicit_platform_and_genre_evidence(self):
        from discovery_purpose import root_purpose
        from discovery_category_languages import structured_product_purpose, expanded_subcategories
        taxonomy = [{"id":"ports","subcategories":[{"id":s} for s in ("engine-port","strategy","shooter","other")]},
                    {"id":"games","subcategories":[{"id":"game-collection"},{"id":"other"}]}]
        readme = "# Engine\nA standalone reimplementation of a game engine that runs on your own copy of the game.\n## Install\nDesktop instructions only.\n### PS Vita (early)\nThe project builds as a PS Vita app that plays in the Vita3K emulator.\n"
        opening, _ = root_purpose([("README.md",readme)])
        self.assertIn("Supported platform: PlayStation Vita (working build documented)",opening)
        result = structured_product_purpose("A standalone game engine reimplementation",opening,"homebrew",taxonomy)
        self.assertIsNotNone(result)
        self.assertEqual(result["category_id"],"ports")
        self.assertIn("engine-port",result["subcategory_ids"])
        future, _ = root_purpose([("README.md","# Engine\n## Install\n### PS Vita (early)\nThe app will build for PS Vita in the future.\n")])
        self.assertNotIn("working build documented",future)
        self.assertEqual(expanded_subcategories("ports","A twin-stick shooter for PS Vita","",["other"],{"shooter","other"}),["shooter"])
        self.assertEqual(expanded_subcategories("ports","A real-time strategy game for PS Vita","",["engine-port"],{"strategy","engine-port"}),["strategy","engine-port"])
        self.assertEqual(expanded_subcategories("ports","A platformer inspired by a twin-stick shooter","",["platformer"],{"platformer","shooter"}),["platformer"])
        self.assertIsNone(structured_product_purpose("A Vita port of an app","Download and update games.","homebrew",taxonomy))

    def test_v17_long_documents_and_sparse_product_evidence(self):
        from discovery_purpose import root_purpose, documented_vita_target, configured_game_launcher
        from discovery_enrichment import classify_source_purpose
        from discovery_category_languages import corroborated_sparse_product
        ids = {"ports":["engine-port","other"], "games":["other"],
               "utilities":["launcher","other"], "education":["programming","other"]}
        taxonomy = [{"id":k,"subcategories":[{"id":v} for v in vs]} for k,vs in ids.items()]
        intro = "A from-scratch reimplementation of the classic game engine that runs on your own copy of the game."
        doc = "# Engine\n" + intro + "\n## Install\n" + ("Desktop instructions only. " * 1400) + "\n### PS Vita (early)\nThe app builds as a PS Vita app that plays in the Vita3K emulator.\n"
        self.assertTrue(documented_vita_target(doc))
        opening, _ = root_purpose([("README.md",doc)])
        self.assertIn("Supported platform: PlayStation Vita",opening)
        def classify(desc, body, rel=""):
            return classify_source_purpose("",desc,body,rel,[],"homebrew",taxonomy)
        self.assertEqual(classify(intro,opening)["category_id"],"ports")
        self.assertFalse(documented_vita_target("### PS Vita (early)\nThe app will run on PS Vita in the future."))
        self.assertFalse(documented_vita_target("### PS Vita (early)\nRequires Vita3K to build the example."))
        self.assertFalse(documented_vita_target("\x60\x60\x60\n### PS Vita\nThe app runs on PS Vita.\n\x60\x60\x60"))
        self.assertTrue(configured_game_launcher("app0:core_libretro.self","ux0:Roms/GBA/demo.gba"))
        self.assertFalse(configured_game_launcher("app0:core_libretro.self","https://example.org/demo.gba"))
        self.assertFalse(configured_game_launcher("app0:../core_libretro.self","ux0:demo.gba"))
        body = "Verified source configuration: one Libretro core and one ROM path.\n\nPlay the demo of Space Adventure on your PS Vita with the power of RetroArch."
        result = classify("Space Adventure GBA Demo for PS Vita",body)
        self.assertEqual(result["category_id"],"utilities")
        self.assertIn("launcher",result["subcategory_ids"])
        self.assertIsNone(corroborated_sparse_product("Space Adventure GBA Demo for PS Vita",body.split("\n\n")[1],"","homebrew",taxonomy))
        result = classify("Algorithm Trainer for PSVita","Made to train myself for school.\nThis is not a tester, it's more like a trainer or a visualizer.\nUse bubble sort to reset stacks.")
        self.assertEqual(result["category_id"],"education")
        self.assertEqual(result["subcategory_ids"],["programming"])
        result = classify("Reverse-engineered source code of Ocean Journey with PSVita Port","Ocean Journey v2 is ported to PSVita.","Release title: Ocean Journey v2 game version")
        self.assertEqual(result["category_id"],"ports")
        self.assertIsNone(corroborated_sparse_product("Reverse-engineered source code of Ocean Journey with PSVita Port","Ocean Journey v2 is ported to PSVita.","Release title: Different Title game version","homebrew",taxonomy))
        result = classify("Little Delivery V0.1 for the Playstation Vita","Little Delivery V0.1 for the Playstation Vita.","Little Delivery V0.1 (First game)")
        self.assertEqual(result["category_id"],"games")
        self.assertIsNone(corroborated_sparse_product("Little Delivery V0.1 for PS Vita","Little Delivery V0.1 for PS Vita.","Different Title (First game)","homebrew",taxonomy))
        self.assertIsNone(corroborated_sparse_product("Little Delivery V0.1 for PS Vita","Little Delivery V0.1 for PS Vita.","Little Delivery first game supported","homebrew",taxonomy))

    def test_v18_affirmative_source_cases(self):
        import json
        from pathlib import Path
        from discovery_enrichment import classify_source_purpose
        # Full canonical taxonomy snapshot, not a reduced test-only set.
        taxonomy = json.loads((Path(__file__).parent/"fixtures/category_revision18_taxonomy.json").read_text("utf-8"))
        rows = json.loads((Path(__file__).parent/"fixtures/category_revision18.json").read_text("utf-8"))
        self.assertGreaterEqual(len(rows), 15)
        for row in rows:
            with self.subTest(project=row["project"]):
                result = classify_source_purpose("",row["description"],row["opening"],
                    row["release_intro"],row["topics"],"homebrew",taxonomy)
                self.assertEqual(result["state"], "suggested")
                self.assertEqual(result["category_id"],row["expected"][0])
                # A more specific supported subcategory is allowed for a port.
                if row["expected"][1] != "other":
                    self.assertIn(row["expected"][1],result["subcategory_ids"])
        # Unknown, conflicting, and destructive declarations remain unresolved.
        for desc, body, topics in [
            ("Android to PS Vita port of an unknown project", "", ["ps-vita-game"]),
            ("Unknown app for PS Vita", "", ["ps-vita-game"]),
            ("Brick your PS Vita in 1 click", "", ["ps-vita-game"]),
            ("Save editor for an Android game port to PS Vita", "The game runs on Vita.", []),
            ("A maze generator library for embedded systems", "Examples show a game.", ["ps-vita-game"]),
        ]:
            result = classify_source_purpose("",desc,body,"",topics,"homebrew",taxonomy)
            self.assertNotIn(result["category_id"], ("ports","games"))
        # Explicit restriction remains independent of technical classification.
        result = classify_source_purpose("", "Mod engine for the Vita versions of a game",
            "It applies the mods you choose. Not for distribution.", "", [], "homebrew",taxonomy)
        self.assertEqual(result["category_id"],"modding")
        self.assertIn("distribution_note",result)

    def test_v18_original_game_context_from_root_readme(self):
        from discovery_purpose import root_purpose
        from discovery_enrichment import classify_source_purpose
        desc = "Port of Example Title (Xbox 360 version) to PlayStation Vita."
        raw = "# Example\n" + desc + "\n## Download\n> Original game assets are not included; you must own a legal copy of the game."
        body,_ = root_purpose([("README.md",raw)])
        self.assertIn("must own a legal copy of the game",body)
        taxonomy = [{"id":"ports","subcategories":[{"id":"other"}]}]
        result = classify_source_purpose("",desc,body,"",[],"homebrew",taxonomy)
        self.assertEqual(result["category_id"],"ports")
        from discovery_purpose import explicit_original_game_context
        self.assertEqual(explicit_original_game_context("~~~\nYou must own a legal copy of the game.\n~~~"),"")

    def test_sparse_corroborated_purpose_and_negative_evidence(self):
        from discovery_enrichment import classify_source_purpose
        tags = {"networking": ["file-sharing"], "games": ["simulation", "adventure"],
                "ports": ["other"], "utilities": ["installer"], "demos": ["other"]}
        taxonomy = [{"id": cat, "subcategories": [{"id": tag} for tag in ids]}
                    for cat, ids in tags.items()]
        cases = [
            ("Ручная синхронизация ROM'ов между облаком и PS Vita", "Supports WebDAV and SMB.", "",
             "networking", "file-sharing"),
            ("Prototype for PS Vita", "You control a system across a world map, with milestones and prestige.", "",
             "games", "simulation"),
            ("Quiet Room for PlayStation Vita", "You will be trapped. You can decide what to say. Choices lead to endings.", "",
             "games", "adventure"),
            ("A port of the remake of a desktop artwork for mobile and PS Vita.", "", "",
             "ports", "other"),
            ("Quiet Lab Unity Remake for the PlayStation Vita.", "", "Release title: v1.0\nA port of Quiet Lab.",
             "ports", "other"),
        ]
        for desc, body, release, cid, sid in cases:
            with self.subTest(desc=desc):
                found = classify_source_purpose("", desc, body, release, [], "homebrew", taxonomy)
                self.assertEqual((found["category_id"], found["subcategory_ids"]), (cid, [sid]))
        for desc, body, release in (
            ("My Vita app supports saving to the cloud.", "Mentions SMB and downloads.", ""),
            ("Prototype for PS Vita", "You control the volume.", ""),
            ("Quiet Room for PlayStation Vita", "The room has a light.", ""),
            ("Quiet Lab Unity Remake for the PlayStation Vita.", "", "A port of a different project."),
            ("A port of the remake of a desktop artwork for mobile. This site discusses PS Vita.", "", ""),
        ):
            with self.subTest(desc=desc):
                found = classify_source_purpose("", desc, body, release, [], "homebrew", taxonomy)
                self.assertNotEqual(found.get("classification_source"), "v21_corroborated_sparse_purpose")
        for desc, state in (("(April Fools) Brick your PS Vita in one click", "target_review"),
                            ("This app does not brick your PS Vita", "missing")):
            self.assertEqual(classify_source_purpose("", desc, "", "", [], "homebrew", taxonomy)["state"], state)

    def test_integrated_multisystem_overrides_incidental_installer_only(self):
        from discovery_enrichment import classify_source_purpose
        taxonomy = [{"id": "emulators", "subcategories": [{"id": "multi-system"}]},
                    {"id": "utilities", "subcategories": [{"id": "installer"}]}]
        intro = ("A native PS Vita game library with integrated emulation. "
                 "The installer includes no ROMs.")
        notes = "Supports NES, Game Boy and Sega Genesis. Play your games from the same installation."
        def category(desc, opening=intro, release=notes):
            return classify_source_purpose("", desc, opening, release, [], "homebrew", taxonomy)
        product = "Native PS Vita game library with integrated emulation, cover lookup and Wi-Fi imports."
        result = category(product)
        self.assertEqual((result["category_id"], result["subcategory_ids"]), ("emulators", ["multi-system"]))
        self.assertNotEqual(category("A utility that installs emulator plugins for PS Vita.")["subcategory_ids"], ["multi-system"])
        self.assertNotEqual(category("A PS Vita game library with external emulation.",
                                     "PS Vita game library with external emulation.")["subcategory_ids"], ["multi-system"])
        self.assertNotEqual(category(product, release="Supports NES only. Play your games.")["subcategory_ids"],
                            ["multi-system"])

    def test_statically_recompiled_game_listed_among_several_platforms_is_a_port(self):
        from discovery_enrichment import classify_source_purpose
        cases = [
            ("Need for Speed III: Hot Pursuit native port for PS3, PS Vita and Windows (static recompilation)",
             "A native port of Need for Speed III: Hot Pursuit (1998) with the community Modern Patch, "
             "for PlayStation 3, PS Vita and Windows. The game program is translated to C by the "
             "project's own static recompiler. There is no emulator and no Windows compatibility layer."),
            ("Street Circuit",
             "A native port of Street Circuit for Windows, PS3 and PlayStation Vita. "
             "The game executable was statically recompiled. This is not an emulator."),
        ]
        for desc, intro in cases:
            with self.subTest(desc=desc):
                result = classify_source_purpose("", desc, intro,
                    "The race runs on the Vita with analog steering.", [], "homebrew", TAXONOMY)
                self.assertEqual((result["category_id"], result["subcategory_ids"]), ("ports", ["racing"]))
                self.assertEqual(result["classification_source"], "v25_statically_recompiled_vita_game")
                bare = classify_source_purpose("", desc, intro, "", [], "homebrew", TAXONOMY)
                self.assertEqual(bare["category_id"], "ports")
                self.assertNotIn("racing", bare["subcategory_ids"])

    def test_recompilation_rule_respects_emulators_tools_non_vita_targets_and_plans(self):
        from discovery_enrichment import classify_source_purpose
        technique = "The game program uses static recompilation. There is no emulator involved. "
        for desc, intro, kind in [
            ("An emulator for PS Vita that runs any compatible games.",
             "A native port of Street Circuit for PS3, PS Vita and Windows. " + technique, "homebrew"),
            ("Vita game library with integrated emulation", "A native port of Arcade Track for PS Vita. "
             + technique + "This system loads multiple ROMs.", "homebrew"),
            ("Save editor for Street Circuit", "A native port of Street Circuit for PS Vita. " + technique, "homebrew"),
            ("A native port of Street Circuit for Windows.", technique + "The companion app runs on PS Vita.", "homebrew"),
            ("A native port of Street Circuit for PS Vita is planned.", technique, "homebrew"),
            ("A native port of an Atari emulator for PS Vita.", technique, "homebrew"),
            ("Street Circuit native port for PS Vita.", technique, "patch"),
        ]:
            with self.subTest(desc=desc):
                result = classify_source_purpose("", desc, intro, "", [], kind, TAXONOMY)
                self.assertNotEqual(result.get("classification_source"), "v25_statically_recompiled_vita_game")

    def test_cross_platform_recompiled_vita_port_with_separate_target_clause(self):
        from discovery_enrichment import classify_source_purpose
        intro = ("A native, cross-platform recompiled port of SEGA's 2009 Nintendo DS action-RPG "
                 "**Phantasy Star Zero** (NTR-C24E-USA), built from a 99.88% byte-matching "
                 "C/C++ decompilation.\n\nPlay natively on Windows, macOS, Linux, Android, "
                 "PlayStation Vita, and web browsers — no emulator and no DS BIOS required.")
        release = "Clean-room, bring-your-own-ROM native builds. Supply your own legal game dump."
        for opening, is_port in (
            (intro, True),
            (intro.replace("Play natively", "May play natively"), False),
            (intro.replace("Play natively", "A companion tool runs natively"), False),
            (intro.replace("Play natively", "We are building an emulator. Play natively"), False),
            (intro.replace("PlayStation Vita", "Xbox"), False),
        ):
            with self.subTest(opening=opening):
                r = classify_source_purpose("", "", opening, release, [], "homebrew", TAXONOMY)
                if is_port:
                    self.assertEqual((r["category_id"], r["subcategory_ids"]), ("ports", ["rpg"]))
                else:
                    self.assertNotEqual(r.get("classification_source"), "v25_statically_recompiled_vita_game")

    def test_original_racing_and_arcade_game_mechanics_are_not_ports(self):
        from discovery_enrichment import classify_source_purpose
        cases = [
            ("A top-down racing game inspired by the classic Amiga game Rally Cross Challenge.",
             "Every track fits on one screen. Steer with the D-pad and brake before corners.",
             "On the PS Vita the buttons are Cross and Circle.", "racing"),
            ("A physics-driven bat-and-ball skill game",
             "A physics-driven bat-and-ball skill game in the spirit of Breakout and Arkanoid. "
             "It uses hand-coded force-based physics. There are 30 levels.",
             "For Vita users: build requires the shader compiler.", "arcade"),
        ]
        for desc, opening, release, sub in cases:
            with self.subTest(sub=sub):
                r = classify_source_purpose("", desc, opening, release, [], "homebrew", TAXONOMY)
                self.assertEqual((r["category_id"], r["subcategory_ids"]), ("games", [sub]))
                self.assertEqual(r["classification_source"], "v26_original_game_mechanics")
        for desc, opening in (
            ("Vita save editor for racing games", cases[0][1]),
            ("A tool inspired by arcade games", "A map tool for tracks and levels."),
            ("A racing game inspired by Racer", "We may build this for PS Vita one day."),
            ("An emulator for PS Vita", cases[1][1]),
            ("A racing game", "A port of Racer to PS Vita. Steer and race on tracks."),
        ):
            with self.subTest(desc=desc):
                r = classify_source_purpose("", desc, opening, "", [], "homebrew", TAXONOMY)
                self.assertNotEqual(r.get("classification_source"), "v26_original_game_mechanics")

    def test_normalization_keeps_non_latin_scripts(self):
        self.assertEqual(normalize("DÉPENDÊNCIAS"), "dependencias")
        self.assertEqual(normalize("プレーヤー"), "プレーヤー")
        self.assertEqual(normalize("й"), "й")




class NamedVitaPortTests(unittest.TestCase):
    taxonomy = [
        {"id": cid, "subcategories": [{"id": sid} for sid in subs]}
        for cid, subs in {**IDS, "ports": ["other", "adventure", "horror", "puzzle"]}.items()
    ]

    def classify(self, description, opening, kind="homebrew"):
        from discovery_enrichment import classify_source_purpose
        return classify_source_purpose("", description, opening, "", [], kind, self.taxonomy)

    def test_named_ports_get_classified_without_title_overrides(self):
        for description, opening, tags in (
            ("Port of ICO for PSVita",
             "Port of ICO for PSVita based off the decompilation of the PS2 build of the game.", ["other"]),
            ("Port of The Dark Queen Of Mortholme for PSVITA.",
             "A patch for The Dark Queen Of Mortholme to run on the PlayStation Vita.\n"
             "The Dark Queen Of Mortholme** is a game where you play as the Dark Queen.", ["other"]),
            ("port of apotris psvita",
             "Apotris** is a free multiplatform open-source block stacking game!\n"
             "This is a port of **Apotris** for the *PS Vita*.", ["puzzle"]),
            ("Last Train Home psvita port",
             "Last Train Home** is a short horror-adventure game about being stuck on a train.\n"
             "The port uses vitaGL's runtime GLSL compiler for the existing shader code. "
             "Current vitaGL builds require libshacccg.suprx to be installed correctly on the Vita.",
             ["adventure", "horror"]),
            ("Midnight Cargo PlayStation Vita port",
             "Midnight Cargo is a puzzle game. Its build uses a compiler and shadermod.suprx.", ["puzzle"]),
        ):
            with self.subTest(description=description):
                result = self.classify(description, opening)
                self.assertEqual(result["category_id"], "ports")
                self.assertEqual(result["subcategory_ids"], tags)
                self.assertEqual(result["classification_source"], "v24_named_vita_game_port")

    def test_does_not_promote_dependencies_foreign_targets_or_unrelated_games(self):
        for description, opening, kind in (
            ("Port of River Crossing for PS Vita", "Another Title is a puzzle game.", "homebrew"),
            ("Port of River Crossing for PS Vita planned", "River Crossing is a puzzle game.", "homebrew"),
            ("Port of River Crossing for PS Vita", "River Crossing is a puzzle game. "
             "This project is an emulator for playing desktop games.", "homebrew"),
            ("Port of River Crossing for PS Vita", "River Crossing is a puzzle game.", "plugin"),
            ("Port of River Crossing from PS Vita to PC", "River Crossing is a puzzle game.", "homebrew"),
            ("Port of River Crossing editor for PS Vita", "River Crossing editor is a puzzle game.", "homebrew"),
        ):
            with self.subTest(description=description, opening=opening, kind=kind):
                self.assertNotEqual(self.classify(description, opening, kind).get("classification_source"),
                                    "v24_named_vita_game_port")

    def test_preserves_distribution_holds(self):
        result = self.classify("Port of River Crossing for PS Vita",
                               "River Crossing is a puzzle game. Do not redistribute.")
        self.assertEqual(result["category_id"], "ports")
        self.assertIn("distribution_note", result)


if __name__ == "__main__":
    unittest.main()
