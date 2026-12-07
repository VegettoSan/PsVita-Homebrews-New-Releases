import struct
import unittest
from unittest.mock import patch

from discovery_enrichment import (
    classify_category, classify_source_purpose, prioritized_paths, resolve_title, resolve_application_title, sfo_title_id, text_evidence,
)
from catalog_schema_v2_compat import to_v1
import preview_discovery_enrichment as pilot
from discovery_requirements import extract_requirements, resolve_requirements, relevant_document


class IdentityTests(unittest.TestCase):
    def test_nested_sources_priority(self):
        self.assertEqual(prioritized_paths(["src/a.cpp", "deep/vita/CMakeLists.txt",
            "deep/assets/sce_sys/param.sfo", "vendor/param.sfo", "../param.sfo"]),
            ["deep/assets/sce_sys/param.sfo", "deep/vita/CMakeLists.txt", "src/a.cpp"])

    def test_declarations(self):
        for text in ['set(VITA_TITLEID "EXAM00001")', 'TITLE_ID := EXAM00001',
                     '#define TITLE_ID "EXAM00001"', '"title_id": "EXAM00001"',
                     "| Title ID | EXAM00001 |", "<TITLE_ID>EXAM00001</TITLE_ID>",
                     "psp2TitleId: EXAM00001", "-s TITLE_ID=EXAM00001"]:
            with self.subTest(text=text):
                self.assertEqual(resolve_title(text_evidence(text, "source", "build"))["suggestion"], "EXAM00001")

    def test_bare_token_and_comments(self):
        self.assertFalse(text_evidence("EXAM00001\n// TITLE_ID=EXAM00001\nTITLE_ID=EXAM000011", "a.cpp", "code"))

    def test_multiple_ids_not_first_match(self):
        ev = text_evidence('set(VITA_TITLEID "PSVAS1178")\nset(UPDATER_TITLEID "PSVAUPDT1")', "CMakeLists.txt", "build")
        self.assertEqual(resolve_title(ev)["state"], "ambiguous")
        self.assertEqual(resolve_title(ev)["suggestion"], "")

    def test_updater_role_does_not_replace_main_package_identity(self):
        updater_path = text_evidence('VITA_TITLEID := HELP00001', 'vita/updater_v2/Makefile', 'build')
        updater_build = text_evidence(
            '  COMMAND vita-mksfoex -s TITLE_ID=HELP00002 -s APP_VER=01.00\n'
            '    "Example App Updater" ${OUTPUT}', 'CMakeLists.txt', 'build')
        updater_field = text_evidence('set(UPDATER_TITLEID "HELP00003")', 'CMakeLists.txt', 'build')
        helpers = updater_path + updater_build + updater_field + [
            {"title_id": "HELP00004", "source": "vita/package/updater/sce_sys/param.sfo",
             "kind": "repository_sfo", "confidence": "high"}]
        proof = {"title_id": "MAIN00001", "source": "official.vpk",
                 "kind": "downloaded_vpk_sfo", "confidence": "high"}
        pending = resolve_application_title(helpers)
        self.assertEqual(pending["state"], "missing")
        self.assertEqual(len(pending["updater_evidence"]), 4)
        verified = resolve_application_title(helpers + [proof], ["HELP00001"])
        self.assertEqual(verified["suggestion"], "MAIN00001")
        self.assertEqual(verified["evidence"], [proof])
        self.assertEqual(resolve_application_title(helpers + [proof], ["MAIN00001"])["state"], "collision")
        self.assertEqual(resolve_application_title(helpers + [proof], (), ["MAIN00001"])["state"], "retired")
        self.assertEqual(resolve_application_title(helpers + [
            text_evidence("TITLE_ID=MAIN00002", "CMakeLists.txt", "build")[0], proof])["state"], "ambiguous")
        # A standalone updater's official VPK still determines its identity.
        self.assertEqual(resolve_application_title(helpers + [
            {**proof, "title_id": "HELP00001"}])["suggestion"], "HELP00001")

    def test_updater_words_alone_do_not_hide_conflicting_ids(self):
        native = text_evidence('TITLE_ID=MAIN00001', 'CMakeLists.txt', 'build')
        for source, text in [
            ('updater-tools/Makefile', 'TITLE_ID=MAIN00002'),
            ('CMakeLists.txt', 'COMMAND vita-mksfoex -s TITLE_ID=MAIN00002 "Updater Settings Demo" foo'),
            ('CMakeLists.txt', 'COMMAND vita-mksfoex -s TITLE_ID=MAIN00002 "Main Application" foo\n"Fake Updater"'),
        ]:
            with self.subTest(source=source, text=text):
                self.assertEqual(resolve_application_title(native + text_evidence(text, source, 'build'))["state"],
                                 "ambiguous")

    def test_retired_and_existing(self):
        ev = text_evidence("TITLE_ID=EXAM00001", "Makefile", "build")
        self.assertEqual(resolve_title(ev, ["exam00001"])["state"], "collision")
        self.assertEqual(resolve_title(ev, [], ["EXAM00001"])["state"], "retired")

    def test_readme_is_not_package_verification(self):
        ev = text_evidence("Title ID: EXAM00001", "README.md", "documentation")
        self.assertEqual(resolve_title(ev)["state"], "medium")

    def test_sfo(self):
        raw = (struct.pack("<4sIIII", b"\0PSF", 0x101, 36, 48, 1)
               + struct.pack("<HHIII", 0, 0x0204, 10, 12, 0)
               + b"TITLE_ID\0\0\0\0" + b"EXAM00001\0\0\0")
        self.assertEqual(sfo_title_id(raw), "EXAM00001")
        self.assertEqual(sfo_title_id(raw[:-1]), "")
        self.assertEqual(sfo_title_id(b"garbage"), "")


class TaxonomyTests(unittest.TestCase):
    taxonomy = to_v1([
        {"id": "ports", "subs": [{"id": "fps"}]},
        {"id": "games", "subs": [{"id": "puzzle"}]},
        {"id": "emulators", "subs": [{"id": "game-boy-advance"}]},
        {"id": "plugins", "subs": [{"id": "overclock"}, {"id": "performance"}]},
        {"id": "utilities", "subs": [{"id": "file-manager"}]},
        {"id": "networking", "subs": [{"id": "client"}]},
        {"id": "modding", "subs": [{"id": "translation"}]},
        {"id": "media", "subs": [{"id": "audio"}, {"id": "music-player"}]},
        {"id": "customization", "subs": [{"id": "themes"}]},
        {"id": "demos", "subs": [{"id": "proof-of-concept"}, {"id": "tech-demo"}]},
        {"id": "system", "subs": [{"id": "firmware"}]},
        {"id": "development", "subs": [{"id": "interpreter"}, {"id": "lua"}]},
    ])

    def classify(self, desc, kind="homebrew"):
        return classify_category("", desc, "", kind, self.taxonomy)

    def test_revision_22_native_game_and_component_purpose(self):
        taxonomy = [{**row, "subcategories": row["subcategories"] + [{"id": "network-tools"}]}
                    if row["id"] == "networking" else row for row in self.taxonomy]
        black_metadata = "BLACK for PS Vita: releases (bring your own copy of the game)"
        black_intro = ("BLACK (2006) running natively on the PS Vita. No emulator.\n\n"
                       "To install CapUnlocker, copy CapUnlocker.skprx to ur0:tai/.")
        release = "BLACK for PS Vita v0.3.1: test version. PS Vita port by HenryKun55."
        black = classify_source_purpose("", black_metadata, black_intro, release, [], "homebrew", taxonomy)
        self.assertEqual((black["category_id"], black["subcategory_ids"]), ("ports", ["fps"]))
        self.assertEqual(black["classification_source"], "v22_native_game_product")
        self.assertEqual(black["evidence"]["ports"][-1]["source"], "original_publisher_release")
        new_game = classify_source_purpose("", "Indie title for PS Vita, bring your own copy of the game",
                    "Indie title running natively on the PS Vita. No emulator.",
                    "Matched release: PS Vita port.", [], "homebrew", taxonomy)
        self.assertEqual(new_game["category_id"], "ports")
        self.assertNotIn("fps", new_game["subcategory_ids"])
        for opening in ("BLACK (2006) is not running natively on the PS Vita. No emulator.",
                        "An emulator for Xbox. The game runs natively on the PS Vita.",
                        "An Xbox emulator running natively on the PS Vita."):
            row = classify_source_purpose("", black_metadata, opening, release, [], "homebrew", taxonomy)
            self.assertNotEqual(row.get("classification_source"), "v22_native_game_product")
        distribution = classify_source_purpose("", black_metadata, black_intro,
                        release + " Do not redistribute.", [], "homebrew", taxonomy)
        self.assertEqual(distribution["category_id"], "ports")
        self.assertIn("distribution_note", distribution)
        network = classify_source_purpose("", "Wireless tablet bridge with PC or PS Vita senders.",
                      "A Raspberry Pi is the USB HID receiver and the PlayStation Vita is the network input device.",
                      "Stable wireless tablet bridge.", [], "homebrew", taxonomy)
        self.assertEqual((network["category_id"], network["subcategory_ids"]), ("networking", ["network-tools"]))
        for opening in ("The PlayStation Vita will be a network input device.",
                        "The PlayStation Vita connects over UDP for matches.",
                        "A Windows PC is the network input device."):
            row = classify_source_purpose("", "Wireless tablet bridge", opening, "", [], "homebrew", taxonomy)
            self.assertNotEqual(row.get("classification_source"), "v22_network_input_product")

    def test_game_port(self):
        res = self.classify("Game port of a first-person shooter")
        self.assertEqual(res["category_id"], "ports")
        self.assertEqual(res["subcategory_ids"], ["fps"])

    def test_emulator_port(self):
        self.assertEqual(self.classify("Port of a Game Boy Advance emulator")["category_id"], "emulators")

    def test_utility_port(self):
        self.assertEqual(self.classify("Port of a file manager")["category_id"], "utilities")

    def test_plugin(self):
        self.assertEqual(self.classify("Overclock tool", "plugin")["subcategory_ids"], ["overclock", "performance"])

    def test_original_game(self):
        self.assertEqual(self.classify("Original puzzle game")["category_id"], "games")

    def test_unknown_and_ambiguous(self):
        self.assertEqual(self.classify("PS Vita project")["state"], "missing")
        self.assertEqual(self.classify("File manager and SSH client")["state"], "ambiguous")

    def test_irc_primary_purpose_over_image_viewer(self):
        taxonomy = self.taxonomy + [{"id": "networking", "subcategories": [{"id": "client"}, {"id": "messaging"}]},
                                    {"id": "media", "subcategories": [{"id": "image-viewer"}]}]
        result = classify_category("VitaIRC", "Native IRC client for the PS Vita: chat history and an image viewer",
                                   "A native IRC client with an image viewer.", "homebrew", taxonomy)
        self.assertEqual(result["category_id"], "networking")
        self.assertEqual(set(result["subcategory_ids"]), {"client", "messaging"})

    def test_remake_port_is_not_console_emulator(self):
        result = classify_category("LSD Revamped", "PS Vita port of LSD Revamped (LSD: Dream Emulator)",
                                   "A native PS Vita port of LSD Revamped, Figglewatts' remake of LSD: Dream Emulator.",
                                   "homebrew", self.taxonomy)
        self.assertEqual(result["category_id"], "ports")

    def test_umd_player_and_spotify(self):
        self.assertEqual(self.classify("A PS Vita UMD Player")["category_id"], "media")
        result = self.classify("Native Spotify Connect (Premium) client for PS Vita homebrew")
        self.assertEqual(result["category_id"], "media")

    def test_native_game_ports_with_plugin_dependencies(self):
        cases = [
            ("Android to PS Vita port of Gameloft's Eternal Legacy",
             "# Eternal Legacy\n---\n## 📖 Description\nEternal Legacy is a turn-based 3D JRPG originally released for Android.\nThis port uses an Android runtime emulation layer and a kernel plugin."),
            ("Android to PS Vita port of Gameloft's Dungeon Hunter 3",
             "# Dungeon Hunter 3\n---\n## 📖 Description\nA native port to PlayStation Vita.\nThe Android runtime the game calls into uses a kernel plugin."),
            ("Project I.G.I. native PS Vita port - releases (no game files)",
             "# Project I.G.I.\nThis is not an emulator: the original Windows executable was statically recompiled to C."),
        ]
        for description, readme in cases:
            with self.subTest(description=description):
                self.assertEqual(classify_category("", description, readme, "homebrew", self.taxonomy)["category_id"], "ports")

    def test_native_emulator_with_game_files_is_not_game_port(self):
        result = classify_category("", "Native PS Vita port of a Game Boy Advance emulator",
                                   "Uses game files from the user.", "homebrew", self.taxonomy)
        self.assertEqual(result["category_id"], "emulators")

    def test_wrapped_readme_game_port_over_texture_features(self):
        taxonomy = self.taxonomy + [
            {"id": "ports", "subcategories": [{"id": "action"}, {"id": "adventure"}]},
            {"id": "modding", "subcategories": [{"id": "textures"}]}]
        readme = "# The Two Towers — PS Vita port\n\nA PS Vita port of *The Lord of the Rings: The Two Towers* (Xbox, USA, 2002), built on\nThe Two Towers Recompiled (static recompilation of the\nXbox game). The Xbox code runs natively on the Vita. Texture pack support."
        self.assertEqual(classify_category("lotr-two-towers-vita", "lotr-two-towers-vita", readme, "homebrew", taxonomy)["category_id"], "ports")
        self.assertEqual(classify_category("Texture pack", "Texture pack for the PS Vita port", readme, "patch", taxonomy)["category_id"], "modding")

    def test_network_sync_and_recovery_primary_purpose(self):
        taxonomy = self.taxonomy + [
            {"id": "networking", "subcategories": [{"id": "file-sharing"}, {"id": "client"}]},
            {"id": "system", "subcategories": [{"id": "recovery"}, {"id": "diagnostics"}, {"id": "storage"}]}]
        readme = "# Syncthing for PS Vita\n\nKeep your PlayStation Vita in sync with the rest of your devices. Save files travel over Wi-Fi or the Internet.\nThis is a native PS Vita client for Syncthing."
        result = classify_category("Syncthing", "Vita port of the syncthing utility", readme, "homebrew", taxonomy)
        self.assertEqual(result["category_id"], "networking")
        self.assertEqual(set(result["subcategory_ids"]), {"file-sharing", "client"})
        result = classify_category("PS Vita Recovery", "A diagnostic and recovery environment for the PlayStation Vita with plugin repair tools, storage diagnostics, and boot-time recovery", "", "homebrew", taxonomy)
        self.assertEqual(result["category_id"], "system")
        self.assertTrue({"recovery", "diagnostics"} <= set(result["subcategory_ids"]))
        self.assertNotEqual(classify_category("Backup", "Local file synchronization utility", "", "homebrew", taxonomy)["category_id"], "networking")

    def test_commodore_emulator_and_portuguese_input_plugin(self):
        taxonomy = self.taxonomy + [
            {"id": "emulators", "subcategories": [{"id": "commodore"}]},
            {"id": "plugins", "subcategories": [{"id": "input"}]}]
        self.assertEqual(classify_category("UAE4All2 HD", "Amiga emulator for PS Vita", "", "homebrew", taxonomy)["subcategory_ids"], ["commodore"])
        result = classify_category("ComboPeel", "Plugin para PS Vita: desbloqueia a tela de bloqueio com analógico", "Plugin de kernel (taiHEN) com combo de botões", "homebrew", taxonomy)
        self.assertEqual(result["category_id"], "plugins")
        self.assertEqual(result["subcategory_ids"], ["input"])

    def test_homebrew_store_uses_official_utility_other(self):
        taxonomy = self.taxonomy + [{"id": "utilities", "subcategories": [{"id": "other"}]},
                                    {"id": "networking", "subcategories": [{"id": "client"}]}]
        cases = [
            ("Modern PS5-inspired Homebrew & Store Client for PlayStation Vita",
             "# PS Vita Hub\n\nCliente homebrew moderno para PlayStation Vita basado en los catálogos de PSVitaAlive.\n\n## Features\n- kernel plugin"),
            ("Homebrew Store for PSVITA linked with VitaDB.", ""),
            ("", "Cliente homebrew moderno para PlayStation Vita basado en los catálogos públicos."),
        ]
        for desc, readme in cases:
            with self.subTest(desc=desc):
                result = classify_category("Demo", desc, readme, "homebrew", taxonomy)
                self.assertEqual((result["category_id"], result["subcategory_ids"]), ("utilities", ["other"]))
        self.assertEqual(classify_category("Demo", "PS Vita project", "## Features\n- homebrew store", "homebrew", taxonomy)["state"], "missing")

    def test_explicit_product_purposes_from_discovery(self):
        taxonomy = [
            {"id": cid, "subcategories": [{"id": sid} for sid in subs]}
            for cid, subs in {"games": ["card", "simulation", "rhythm", "other"],
                "networking": ["messaging", "network-tools", "client"],
                "media": ["video-player", "audio"], "utilities": ["other"],
                "development": ["development-tools"], "system": ["system-manager"],
                "demos": ["graphics-demo"], "ports": ["other"], "plugins": ["other"]}.items()]
        cases = [
            ("Telegram Client for PS Vita", "", "networking", "messaging"),
            ("PS Vita speedtest app: HTTP download test", "", "networking", "network-tools"),
            ("PS Vita Solitaire Game based on Balatro", "", "games", "card"),
            ("A flat-shaded flight simulator for the PS Vita", "", "games", "simulation"),
            ("Unofficial YouTube client for the PlayStation Vita", "", "media", "video-player"),
            ("Audiobook Shelf Client for Vita", "", "media", "audio"),
            ("Activity Log for the psvita", "", "utilities", None),
            ("A native PS Vita homebrew app for reading", "A native PS Vita app for reading Unicode text and EPUBs.", "utilities", None),
            ("A PS Vita homebrew editor for prototyping LiveArea cards", "", "development", "development-tools"),
            ("A live system dashboard and taiHEN config.txt manager for PS Vita", "", "system", "system-manager"),
            ("Path-traced Cornell box for the PS Vita", "", "demos", "graphics-demo"),
            ("C2-Vita runs the original Windows version of the game on a PS Vita", "", "ports", None),
            ("A PS Vita homebrew open-world superhero game", "", "games", None),
        ]
        for desc, readme, cid, sid in cases:
            with self.subTest(desc=desc):
                result = classify_category("", desc, readme, "homebrew", taxonomy)
                self.assertEqual(result["category_id"], cid)
                if sid:
                    self.assertIn(sid, result["subcategory_ids"])
        self.assertEqual(classify_category("Unknown", "PS Vita project",
            "## Features\n- YouTube client\n- speedtest app", "homebrew", taxonomy)["state"], "missing")
        self.assertEqual(classify_category("Unknown", "PS Vita project", "", "homebrew", taxonomy)["state"], "missing")

    def test_additional_purpose_patterns(self):
        taxonomy = [{"id": cid, "subcategories": [{"id": "other"}]} for cid in
                    ("games", "networking", "media", "utilities", "system", "development", "demos", "emulators", "ports")]
        cases = [
            ("Battery health homebrew for the PS Vita", "", "utilities"),
            ("Manga reader for the PS Vita", "", "utilities"),
            ("A native IPTV player for PS Vita", "", "media"),
            ("Unofficial YouTube homebrew client for PS Vita", "", "media"),
            ("Cliente nativo no oficial de Twitch para PS Vita", "", "media"),
            ("Sigue estos pasos para instalar el cliente de Kick en tu PS Vita", "", "media"),
            ("A native Plex client for PlayStation Vita", "", "media"),
            ("LocalSend client for retro handhelds", "", "networking"),
            ("Vibe-coded modern email client for PS Vita", "", "networking"),
            ("Boot rescue & diagnostics for hacked PS Vita", "", "system"),
            ("8x8 block-placement puzzle for PS Vita", "", "games"),
            ("Play your old Java ME (J2ME) phone games on PS Vita", "", "emulators"),
            ("Cross-platform raymarching demo for PS Vita", "", "demos"),
            ("A native JavaScript interpreter for PS Vita", "", "development"),
            ("Native PS Vita port of an Android game", "", "ports"),
        ]
        for desc, readme, expected in cases:
            with self.subTest(desc=desc):
                self.assertEqual(classify_category("", desc, readme, "homebrew", taxonomy)["category_id"], expected)
        self.assertEqual(classify_category("Unknown", "PS Vita project", "## Features\n- Twitch client",
                                          "homebrew", taxonomy)["state"], "missing")

    def test_mobile_game_ports_from_latest_discovery(self):
        taxonomy = self.taxonomy + [
            {"id": "ports", "subcategories": [{"id": "other"}, {"id": "racing"}, {"id": "rpg"}]},
            {"id": "networking", "subcategories": [{"id": "client"}, {"id": "messaging"}]}]
        cases = [
            ("Dragon Quest IV (Android) native Unity-free port for PS Vita",
             "A port of Dragon Quest IV: Chapters of the Chosen (Android) for the PlayStation Vita."),
            ("Android to PS Vita port of Badland 2", ""),
            ("iOS to PS Vita port of Blades of Fury of Gameloft", ""),
            ("iOS to PS Vita port of Block Breaker 3 Unlimited", ""),
            ("Asphalt 4: Elite Racing · PS Vita Port", ""),
            ("Brothers In Arms: Hour of Heroes (iOS) port for PS Vita — native Mach-O loader", ""),
            ("Native PS Vita wrapper/port of Illusia, originally published by Gamevil for Android", ""),
            ("Native PS Vita port of ILLUSIA 2, originally published by Gamevil for Android", ""),
            ("Heavily AI-assisted PS Vita port of Regular Show: Best Park in the Universe (Android 1.2.1).", ""),
            ("A port for PSVita of the Android Version of the Game Reckless Racing 2", ""),
            ("A port for PSVita of the Android version of the game Example", ""),
            ("Native PS Vita port of Unknown Title", "This port uses the game's original files."),
        ]
        for desc, readme in cases:
            with self.subTest(desc=desc):
                result = classify_category("", desc, readme, "homebrew", taxonomy)
                self.assertEqual(result["category_id"], "ports")
        result = classify_category("", "Custom Fluxer client for the PlayStation Vita", "", "homebrew", taxonomy)
        self.assertEqual(result["category_id"], "networking")
        self.assertIn("messaging", result["subcategory_ids"])

    def test_mobile_port_requires_game_subject_not_platform_or_name(self):
        cases = [
            ("Android to PS Vita port of an unknown project", "", "homebrew"),
            ("Android to PS Vita port of Badland 2 save editor", "", "homebrew"),
            ("Android to PS Vita port of a file manager", "It can manage game files.", "homebrew"),
            ("Native PS Vita port of a Game Boy Advance emulator", "The original game files are required.", "homebrew"),
            ("Texture pack for the PS Vita port of Badland 2", "", "patch"),
            ("Unknown project", "## Features\n- Android to PS Vita port of Badland 2", "homebrew"),
            ("Unknown project", "", "homebrew"),
        ]
        for desc, readme, kind in cases:
            with self.subTest(desc=desc):
                result = classify_category("Badland 2", desc, readme, kind, self.taxonomy)
                self.assertNotEqual(result["category_id"], "ports")

    def test_taxonomy_only(self):
        result = classify_category("", "Game port of a first-person shooter", "", "homebrew",
                                   [{"id": "ports", "subcategories": []}])
        self.assertEqual(result["subcategory_ids"], [])


    def test_tracplayer_purpose_over_secondary_features(self):
        readme = "# TRAC Player\n\n## The Retro Audio Collection Player\n\nBrowse a music archive.\n\n------\n- Custom theme support\n- Download tracks\n## Theme Support\nCreate custom themes."
        result = classify_category("TRACPlayer", "", readme, "homebrew", self.taxonomy)
        self.assertEqual(result["category_id"], "media")
        self.assertIn("audio", result["subcategory_ids"])
        self.assertNotIn("customization", result["scores"])

    def test_desktop_port_is_review_not_vita_game(self):
        readme = "# Lua Player Plus for Desktop\n\nA cross-platform port of the PS Vita homebrew interpreter to desktop platforms using SDL2.\n## Features\n- launcher"
        result = classify_category("lpp-sdl", "", readme, "homebrew", self.taxonomy)
        self.assertEqual(result["state"], "target_review")
        self.assertEqual(result["category_id"], "")

    def test_qr_demo_and_firmware(self):
        result = classify_category("qrdemo", "", "# QR Demo for Vita\nDecode QR codes from the camera.\nThis is a PoC.", "homebrew", self.taxonomy)
        self.assertEqual(result["category_id"], "demos")
        self.assertEqual(self.classify("Custom Firmware for PSP and PS Vita ePSP")["category_id"], "system")

    def test_feature_list_alone_does_not_classify(self):
        result = classify_category("Unknown app", "", "# Unknown app\n## Features\n- custom theme support\n- file manager", "homebrew", self.taxonomy)
        self.assertEqual(result["state"], "missing")

    def test_root_readme_not_starved_by_nested_config_files(self):
        paths = [f"lib/{i}/CMakeLists.txt" for i in range(30)] + ["README.md", "sce_sys/param.sfo"]
        self.assertIn("README.md", prioritized_paths(paths)[:3])


class PreviewTests(unittest.TestCase):
    def test_invalid_project_paths(self):
        for p in ["../repo", "org/repo?x=1", "https://github.com/org/repo"]:
            with self.assertRaises(ValueError):
                pilot.safe_project(p, "github")

    def test_github_read_file_uses_immutable_raw(self):
        with patch.object(pilot.discovery, "raw_bytes", return_value=b"abc") as raw:
            self.assertEqual(pilot.read_file("https://api.github.com/repos/a/b", "github", "nested/file", "a"*40), b"abc")
            raw.assert_called_once_with("a/b", "a"*40, "nested/file", pilot.MAX_FILE_BYTES)

    def test_read_file_size_and_encoding(self):
        with patch.object(pilot.discovery, "request", return_value={"size": 3, "encoding": "base64", "content": "YWJj"}):
            self.assertEqual(pilot.read_file("https://gitlab.com/api/v4/projects/a%2Fb", "gitlab", "nested/file", "a"*40), b"abc")
        with patch.object(pilot.discovery, "request", return_value={"size": 9999999, "encoding": "base64", "content": "YWJj"}):
            self.assertIsNone(pilot.read_file("https://gitlab.com/api/v4/projects/a%2Fb", "gitlab", "nested/file", "a"*40))

    def test_preview_never_authorizes_publication_and_screens_optional(self):
        entry = {"key": "gh:1", "project": "a/b", "platform": "github", "app_draft": {"icon": "x", "screenshots": []}}
        with patch.object(pilot, "provider_repo", return_value=({}, "https://api.github.com/repos/a/b", "a"*40)), \
             patch.object(pilot.discovery, "files_for", return_value=["CMakeLists.txt"]), \
             patch.object(pilot.discovery, "request", return_value=[]), \
             patch.object(pilot, "read_file", return_value=b'TITLE_ID=EXAM00001'):
            row = pilot.inspect(entry, TaxonomyTests.taxonomy, [], [], 5)
        self.assertEqual(row["title"]["suggestion"], "EXAM00001")
        self.assertTrue(row["icon_present"])
        self.assertEqual(row["screenshots_count"], 0)
        self.assertFalse(row["publication_allowed"])


    def test_individual_failure_does_not_stop_batch(self):
        rows = [(key, {"key": key, "project": key}) for key in ("a", "b", "c")]
        with patch.object(pilot, "inspect", side_effect=[
                ValueError("bad candidate"), {"key": "b"}, {"key": "c"}]) as scan:
            report = pilot.inspect_batch(rows, [], [], [], 5)
        self.assertEqual(scan.call_count, 3)
        self.assertEqual(report["results"][0]["state"], "candidate_error")
        self.assertTrue(report["results"][0]["retry"])
        self.assertEqual(report["results"][2]["key"], "c")
        self.assertFalse(report["budget_stopped"])

    def test_malformed_candidate_and_unexpected_error_are_isolated(self):
        rows = [("a", None), ("b", {"key": "b"}), ("c", {"key": "c"})]
        with patch.object(pilot, "inspect", side_effect=[AttributeError("bug"), {"key": "c"}]):
            report = pilot.inspect_batch(rows, [], [], [], 5)
        self.assertEqual([r.get("state") for r in report["results"][:2]],
                         ["candidate_error", "internal_error"])
        self.assertEqual(report["results"][2]["key"], "c")
        self.assertEqual(report["internal_errors"], 1)
        self.assertFalse(report["budget_stopped"])

    def test_global_budget_defers_remaining_candidates(self):
        rows = [(key, {"key": key}) for key in ("a", "b", "c")]
        with patch.object(pilot, "inspect", side_effect=[
                {"key": "a"}, pilot.discovery.DiscoveryBudgetReached("budget")]) as scan:
            report = pilot.inspect_batch(rows, [], [], [], 5)
        self.assertEqual(scan.call_count, 2)
        self.assertTrue(report["budget_stopped"])
        self.assertEqual(report["results"][1]["state"], "deferred")
        self.assertEqual(report["unattempted_keys"], ["c"])

    def test_file_failure_preserves_later_evidence(self):
        entry = {"key": "gh:1", "project": "a/b", "platform": "github"}
        with patch.object(pilot, "provider_repo", return_value=({}, "https://api.github.com/repos/a/b", "a"*40)), \
             patch.object(pilot.discovery, "files_for", return_value=["a/Makefile", "b/Makefile"]), \
             patch.object(pilot.discovery, "request", side_effect=pilot.requests.Timeout()), \
             patch.object(pilot, "read_file", side_effect=[pilot.requests.Timeout(), b'TITLE_ID=EXAM00001']):
            row = pilot.inspect(entry, TaxonomyTests.taxonomy, [], [], 5)
        self.assertEqual(row["title"]["suggestion"], "EXAM00001")
        self.assertEqual(row["state"], "partial")
        self.assertTrue(row["retry"])
        self.assertEqual(len(row["errors"]), 2)
        self.assertFalse(row["publication_allowed"])



class RequirementsTests(unittest.TestCase):
    def result(self, text):
        return resolve_requirements(extract_requirements(text, "README.md", "a"*40))

    def test_missing_uses_exact_placeholder(self):
        self.assertEqual(self.result("# Demo\nThis is a demo.")["value"], "- no data")
        self.assertEqual(self.result("## Building\n- Install VitaSDK\n- Requires CMake and SDL2")["value"], "- no data")

    def test_runtime_requirements_and_installation(self):
        result = self.result("## Requirements\n- kuBridge plugin\n- Original game files\n## Installation\n1. Copy data files to ux0:data/demo/")
        self.assertEqual(result["state"], "detected")
        self.assertEqual(result["value"], "- kuBridge plugin\n- Original game files\n- Copy data files to ux0:data/demo/")
        self.assertEqual(result["evidence"][0]["line"], 2)

    def test_explicit_none_is_not_unknown(self):
        result = self.result("## Requirements\nNone")
        self.assertEqual(result["state"], "explicit_none")
        self.assertEqual(result["value"], "- None")

    def test_optional_and_build_dependencies_are_not_required(self):
        result = self.result("## Requirements\n- Optional plugin\n## Building\n- Install SDL2\n- Copy game data for build testing")
        self.assertEqual(result["value"], "- no data")

    def test_duplicate_and_conflicting_requirements(self):
        result = self.result("## Requirements\nNone\n- kuBridge plugin\n- kuBridge plugin")
        self.assertEqual(result["state"], "review")
        self.assertEqual(result["value"], "- kuBridge plugin")

    def test_release_features_are_not_runtime_requirements(self):
        reboot = "After installing or updating, you MUST reboot your PS Vita once so SceShell loads the daemon ur0:tai/demo.suprx."
        detector = "Automatic Port Plugin Dependency Detector: Detects required plugins (kubridge, fd_fix), offers an Install required plugin button."
        text = "# Changelog\n## v1.0\n> **EN:** " + reboot + "\n### What's New (English)\n- " + detector + "\n- Checks free storage in ux0: before downloading.\n"
        self.assertEqual(self.result(text)["value"], "- " + reboot)
        self.assertEqual(self.result(detector)["value"], "- no data")
        self.assertEqual(self.result("## Características principales\n- Install required plugin button\n## Requirements\n- kuBridge plugin")["value"], "- kuBridge plugin")

    def test_document_scope(self):
        self.assertTrue(relevant_document("docs/INSTALL.md"))
        self.assertFalse(relevant_document("requirements.txt"))
        self.assertFalse(relevant_document("vendor/library/README.md"))


if __name__ == "__main__":
    unittest.main()
