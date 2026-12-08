"""Review-only identification and taxonomy proposals for Orbit discoveries.

Never execute upstream code. No catalog or discovery state writes.
"""
from __future__ import annotations

import re
import struct

from discovery_category_languages import DESCRIPTION_HEADING, STOP_HEADING, normalize, propose, foreign_target, strong_game_port, reviewed_subject_port, reviewed_v71_purpose, general_game_product, explicit_executable_game_product, simulation_game_purpose, purpose_segments, PORT_GENRES
from pathlib import PurePosixPath

TITLE = r"[A-Z0-9]{9}"
KEY = r"(?:VITA_?TITLE_?ID|PSP2_?TITLE_?ID|APP_?TITLE_?ID|TITLE_?ID|UPDATER_?TITLE_?ID|TITLE[ \t]+ID)"
VALUE = r"[\x60\"']?(" + TITLE + r")[\x60\"']?(?![A-Za-z0-9_])"
DECLARATIONS = (
    re.compile(r"^\s*set\s*\(\s*(" + KEY + r")\s+" + VALUE, re.I),
    re.compile(r"^\s*(?:#\s*define\s+)?[\x60\"']?(" + KEY + r")[\x60\"']?\s*(?:[:?+]?=|:|\s)\s*" + VALUE, re.I),
    re.compile(r"^\s*\|\s*(?:\*\*)?(" + KEY + r")(?:\*\*)?\s*\|\s*" + VALUE + r"\s*\|", re.I),
    re.compile(r"^\s*<(" + KEY + r")>\s*" + VALUE + r"\s*</\1>", re.I),
    re.compile(r"(?:^|\s)-s\s+(" + KEY + r")=" + VALUE, re.I),
    re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*|__)?(" + KEY + r")(?:\*\*|__)?\s*:\s*(?:\*\*)?\s*" + VALUE, re.I),
)
EXCLUDED_DIRS = {"vendor", "third_party", "thirdparty", "node_modules", ".git", "library", "build", "dist", "obj", "bin", "packages", "tests", "test", "examples", "samples", "deps", "external"}
TEXT_SUFFIXES = {".md", ".txt", ".rst", ".cmake", ".mk", ".json", ".xml", ".ini", ".cfg", ".conf", ".yaml", ".yml", ".toml", ".c", ".cpp", ".h", ".hpp", ".sh", ".py", ".bat", ".ps1", ".asset", ".cs", ".lua", ".properties"}


def file_priority(path):
    """Rank relevant files anywhere in the tree; ignore vendored/generated paths."""
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or any(x.casefold() in EXCLUDED_DIRS for x in p.parts[:-1]):
        return None
    n = p.name.casefold()
    if n == "param.sfo":
        return 0
    if n in {"cmakelists.txt", "makefile", "gnumakefile", "projectsettings.asset"}:
        return 1
    if len(p.parts) == 1 and n.startswith("readme"):
        return 1
    if len(p.parts) == 1 and n in {"core.txt", "rom.txt"}:
        return 2
    if re.search(r"title.?id|param|manifest|version|config|build|package|vita|psp2", n) and p.suffix.casefold() in TEXT_SUFFIXES:
        return 2
    if n.startswith(("readme", "changelog", "release", "install")):
        return 3
    if p.suffix.casefold() in TEXT_SUFFIXES:
        return 4
    return None


def prioritized_paths(paths):
    ranked = [(file_priority(p), p) for p in set(paths) if isinstance(p, str)]
    return [p for rank, p in sorted(((r, p) for r, p in ranked if r is not None), key=lambda x: (x[0], x[1].count("/"), x[1].casefold(), x[1]))]


def sfo_title_id(raw):
    """Parse the PSF key table with bounds checks; never unpack/execute a VPK."""
    if not isinstance(raw, bytes) or not 20 <= len(raw) <= 262144 or raw[:4] != b"\x00PSF":
        return ""
    try:
        _, keys, values, count = struct.unpack_from("<IIII", raw, 4)
        if count > 1024 or not 20 + count * 16 <= keys <= values <= len(raw):
            return ""
        hits = []
        for i in range(count):
            ko, fmt, size, capacity, off = struct.unpack_from("<HHIII", raw, 20 + 16 * i)
            if not keys <= keys + ko < values:
                return ""
            end = raw.find(b"\0", keys + ko, values)
            if end < 0:
                return ""
            if raw[keys + ko:end] != b"TITLE_ID":
                continue
            if fmt != 0x0204 or not 1 <= size <= capacity or values + off + capacity > len(raw):
                return ""
            value = raw[values + off:values + off + size].rstrip(b"\0").decode("ascii")
            if not re.fullmatch(TITLE, value):
                return ""
            hits.append(value)
        return hits[0] if len(hits) == 1 else ""
    except (struct.error, UnicodeError):
        return ""


_CMAKE_UPDATER_SFO = re.compile(
    r'^\s*COMMAND\s+vita-mksfoex(?:\s+-s\s+[A-Za-z0-9_]+=[^\s"()]+)+'
    r'\s+"[^"\r\n]{0,100}\bUpdater"(?=\s|\)|$)', re.I)


def text_evidence(text, source, kind, ref=""):
    """Explicit labelled literals only. Bare nine-character tokens never qualify."""
    out = []
    lines = text[:262144].splitlines()
    for lineno, line in enumerate(lines, 1):
        # Ignore comments in build/code files, except C preprocessor definitions.
        stripped = line.lstrip()
        if kind == "code" and (stripped.startswith(("//", "/*", "*", ";")) or
                               (stripped.startswith("#") and not re.match(r"#\s*define\b", stripped))):
            continue
        for pattern in DECLARATIONS:
            for hit in pattern.finditer(line):
                key, tid = hit.group(1), hit.group(2).upper()
                confidence = "high" if kind == "build" and "updater" not in key.casefold() else "medium"
                item = {"title_id": tid, "source": source, "line": lineno,
                        "ref": ref, "kind": kind, "field": key, "confidence": confidence}
                # A bare TITLE_ID passed to the SFO generator belongs to the
                # named target of that command, not necessarily the main app.
                # Require a literal updater product label in the same command.
                if kind == "build" and _CMAKE_UPDATER_SFO.match(
                        line + (" " + lines[lineno].strip()
                                if lineno < len(lines) and lines[lineno].lstrip().startswith('"') else "")):
                    item["role"] = "updater"
                out.append(item)
    return out


def resolve_title(evidence, official_ids=(), retired_ids=()):
    """Never choose one of several distinct IDs or claim package verification."""
    unique = {(e["title_id"], e["source"], e.get("line"), e.get("ref")): e for e in evidence}
    rows = list(unique.values())
    ids = sorted({e["title_id"] for e in rows})
    if not ids:
        return {"state": "missing", "suggestion": "", "evidence": rows}
    if len(ids) > 1:
        return {"state": "ambiguous", "suggestion": "", "alternatives": ids, "evidence": rows}
    tid = ids[0]
    if tid in {str(x).upper() for x in retired_ids}:
        state = "retired"
    elif tid in {str(x).upper() for x in official_ids}:
        state = "collision"
    elif any(e["confidence"] == "high" for e in rows):
        state = "high"
    else:
        state = "medium"
    return {"state": state, "suggestion": tid if state in {"high", "medium"} else "",
            "alternatives": ids, "evidence": rows}


# An updater can be a standalone VPK; if so its own verified root SFO
# supplies primary evidence. Never infer a primary ID from a sibling helper.
_UPDATER_COMPONENT = re.compile(r"updater(?:[_-]v?[0-9]+)?", re.I)


def is_updater_title_evidence(item):
    if item.get("kind") == "downloaded_vpk_sfo":
        return False
    parts = PurePosixPath(str(item.get("source", ""))).parts
    return (item.get("role") == "updater"
            or re.fullmatch(r"updater_?title_?id", str(item.get("field", "")), re.I) is not None
            or (item.get("kind") in {"repository_sfo", "build", "code"}
                and any(_UPDATER_COMPONENT.fullmatch(part) for part in parts[:-1])))


def resolve_application_title(evidence, official_ids=(), retired_ids=()):
    """Use primary evidence for the app, retaining updater evidence for audit."""
    primary, helpers = [], []
    for item in evidence:
        (helpers if is_updater_title_evidence(item) else primary).append(item)
    result = resolve_title(primary, official_ids, retired_ids)
    if helpers:
        result["updater_evidence"] = helpers
    return result


# These are evidence rules, not a second taxonomy. All resulting IDs are checked
# against the live official taxonomy. "port" alone does not mean a game port.
RULES = {
    "ports": [(8, r"\b(?:game port|port of (?:the (?:game|original) |an? (?:game|video game) )|source port of|ported (?:game|engine)|game (?:ported|port) to)\b"),
              (5, r"\b(?:port of|ported from|source port|engine port)\b")],
    "games": [(6, r"\b(?:homebrew game|original game|puzzle game|platformer game|video game|game developed for|game for (?:the )?ps vita)\b"),
              (3, r"\b(?:platformer|shooter|racing game|rpg|arcade game|visual novel)\b")],
    "emulators": [(10, r"\b(?:emulator|emulation frontend|emulation core)\b")],
    "plugins": [(10, r"\b(?:taihen plugin|kernel plugin|user plugin|vita plugin|skprx|suprx)\b"), (5, r"\bplugin\b")],
    "utilities": [(8, r"\b(?:file manager|save manager|calculator|backup tool|installer|terminal emulator|text editor|launcher|updater|utility)\b")],
    "system": [(8, r"\b(?:custom firmware|firmware tool|downgrade|system manager|mount tool|system diagnostics|system information|storage manager)\b")],
    "media": [(8, r"\b(?:music player|video player|image viewer|image editor|audio (?:[a-z]+ ){0,2}player|multimedia player|media player|umd (?:video )?player|spotify connect (?:\(premium\) )?(?:audio )?client)\b")],
    "networking": [(8, r"\b(?:ftp server|ssh client|ssh server|web browser|remote desktop|game streaming|network tool|http server|messaging client|irc client|chat client|instant messaging client|vpn client|vpn server)\b")],
    "customization": [(8, r"\b(?:theme manager|custom theme|wallpaper|boot animation|bubble manager|font manager)\b")],
    "modding": [(9, r"\b(?:translation patch|game patch|rom hack|texture pack|fan translation|localization patch|game mod)\b")],
    "development": [(8, r"\b(?:development library|software development kit|development tool|programming framework|compiler|debugger|game engine library|homebrew interpreter|lua interpreter)\b")],
    "demos": [(8, r"\b(?:tech demo|technical demo|proof of concept|poc|qr demo|benchmark|graphics demo|gameplay demo)\b")],
    "education": [(8, r"\b(?:educational app|learning tool|language learning|encyclopedia|math learning)\b")],
    "accessibility": [(8, r"\b(?:accessibility tool|assistive tool|screen reader|assistive technology)\b")],
    "preservation": [(8, r"\b(?:preservation tool|software preservation|archival tool|historical archive)\b")],
}
# Explicit functional descriptions, not repository names or incidental features.
# These use only the existing official taxonomy.
PURPOSE_RULES = {
    "games": [(8, r"\b(?:solitaire game|card game|flight simulator|homebrew (?:[\w]+\s+){0,4}game(?=\s*(?:[.,;!]|$)|\s+for\b)|(?:osu[!. ]*)?mania[ -]style rhythm game|(?:block[ -]placement|tile[ -]matching) puzzle|chess (?:app|game)|(?:multiplayer|fan|original|space trading|open[ -]world) game|fangame|(?:kart|racing) style game)\b")],
    "networking": [(8, r"\b(?:(?:telegram|whatsapp|bluesky|fluxer|email|localsend)(?:\s+(?:compatible|homebrew)){0,2}\s+client|client\s+(?:whatsapp|telegram)|speed[ -]?test (?:app|tool)|network (?:speed|throughput) test|iperf3 client|remote browser|cloud gaming client|client for (?:playstation plus cloud gaming|web sdr receivers)|wireless webcam|voice panel for [\w ]{1,40}agent)\b")],
    "media": [(8, r"\b(?:(?:youtube(?: music)?|twitch|kick|jellyfin|plex)(?:\s+homebrew)?\s+client|cliente(?:\s+(?:nativo|no oficial|homebrew)){0,4}\s+de\s+(?:youtube|twitch|kick)|iptv player|(?:anime|tv|movie) player|audiobook(?:shelf| shelf)? client|audiobook player|gif player|(?:make|plays?) gif play)\b")],
    "utilities": [(8, r"\b(?:activity log (?:for|app)|(?:ebook|e book|epub|novel|manga)(?:\s*(?:/|and)\s*(?:novel|manga|pdf|epub))?\s+reader|(?:app|application) for reading (?:unicode text|(?:e[ -]?books)|epubs|novels)|leitor [^.\n]{0,50}de livros e mang[aá]s|battery health homebrew|save editor|app launcher|game hub|launch (?:self|installed) files|flash game launcher)\b")],
    "development": [(8, r"\b(?:editor for prototyping livearea|livearea (?:layout|card) (?:editor|designer|prototyping tool)|(?:c\+\+|programming) framework(?:/boilerplate)?|(?:javascript|python) interpreter|game engine for (?:the )?(?:ps vita|psvita|playstation vita)|game engine (?:4|3)\b)\b")],
    "system": [(8, r"\b(?:live system dashboard|taihen config(?:\.txt)? manager|boot rescue(?:\s*&\s*|\s+and\s+)diagnostics|(?:memory card|storage) (?:health|inspection)|free up space safely|wireless hardware monitor|reorder the livearea)\b")],
    "demos": [(8, r"\b(?:real[ -]time path tracer|path[ -]traced cornell box|path tracing demo|raymarching demo|graphics benchmark)\b")],
    "emulators": [(9, r"\b(?:play your old java me|java me \(j2me\) phone games|emulador de nintendo 3ds|multi[ -]system (?:ios )?emulator)\b")],
    "ports": [(9, r"\b(?:runs? the original (?:windows|android|pc|ios) version of the game|reimplementation of [^.\n]{0,100}\bengine\b[^.\n]{0,100}\b(?:own copy of the game|game data)|native (?:ps vita|playstation vita) loader for [^.\n]{1,100}\b(?:runs?|run) the game['’]s own|(?:port of|port del?)\s+(?:the\s+)?(?:rhythm|puzzle|arcade|racing|original pc|android version of the)\s+game|(?:native )?port of [^.\n]{1,120}\b(?:game['’]s own|original game data)|(?:so[ -]loader|wrapper) port of [^.\n]{1,100}\b(?:android build|android game|ios game))\b")],
}

SUB_RULES = {
    "ports": {"fps": r"\b(?:first.person shooter|fps (?:game|genre|shooter|port)|(?:game|genre)\s*:\s*fps)\b", "racing": r"\b(?:racing|kart racing)\b", "platformer": r"\bplatformer\b", "puzzle": r"\bpuzzle\b", "rpg": r"\b(?:jrpg|arpg|rpg|role.playing)\b", "strategy": r"\bstrategy\b", "source-port": r"\bsource port\b", "engine-port": r"\bengine port\b", "shooter": r"\bshooter\b", "action": r"\b(?:action game|hack and slash|action adventure)\b", "adventure": r"\b(?:adventure game|action adventure)\b", "arcade": r"\barcade\b"},
    "games": {"platformer": r"\bplatformer\b", "puzzle": r"\bpuzzle\b", "rpg": r"\b(?:rpg|role.playing)\b", "racing": r"\bracing\b", "shooter": r"\bshooter\b", "fighting": r"\bfighting game\b", "horror": r"\bhorror\b", "visual-novel": r"\bvisual novel\b", "strategy": r"\bstrategy\b", "arcade": r"\barcade\b", "rhythm": r"\brhythm game\b", "action": r"\baction game\b"},
    "emulators": {"commodore": r"\b(?:amiga|commodore(?: 64| 128)?|c64)\b", "game-boy-advance": r"\b(?:gba|game boy advance)\b", "game-boy-color": r"\b(?:gbc|game boy color)\b", "snes": r"\b(?:snes|super nintendo)\b", "nes": r"\b(?:nes|famicom)\b", "nintendo-64": r"\b(?:n64|nintendo 64)\b", "multi-system": r"\b(?:multi.system|multiple systems)\b", "playstation": r"\b(?:ps1|psx)\b", "genesis": r"\b(?:genesis|mega drive)\b"},
    "plugins": {"overclock": r"\boverclock\w*\b", "performance": r"\b(?:performance|overclock\w*)\b", "audio": r"\baudio\b", "graphics": r"\bgraphics\b", "storage": r"\bstorage\b", "input": r"\b(?:input|controller|button combo|combo de bot[oõ]es|anal[oó]gico)\b", "display": r"\bdisplay\b"},
    "utilities": {"file-manager": r"\bfile manager\b", "ftp": r"\bftp\b", "save-manager": r"\bsave manager\b", "calculator": r"\bcalculator\b", "installer": r"\binstaller\b", "launcher": r"\blauncher\b", "terminal": r"\bterminal\b", "text-editor": r"\btext editor\b", "backup": r"\bbackup\b", "updater": r"\bupdater\b"},
    "networking": {"file-sharing": r"\b(?:file|folder|directory) (?:sync(?:hronization|hronisation)?|sharing)\b|\bin sync with\b[^.\n]{0,70}\bdevices\b|\b(?:sync|synchronize|synchronise)\b[^.\n]{0,100}\b(?:files|folders|devices)\b", "messaging": r"\b(?:irc|chat|instant messaging|messaging) client\b", "network-tools": r"\b(?:vpn|network diagnostic)\b", "ftp": r"\bftp\b", "web-browser": r"\bweb browser\b", "game-streaming": r"\bgame streaming\b", "remote-desktop": r"\bremote desktop\b", "client": r"\bclient\b", "server": r"\bserver\b"},
    "media": {"audio": r"\baudio\b", "music-player": r"\b(?:music player|audio (?:[a-z]+ ){0,2}player|spotify connect (?:\(premium\) )?(?:audio )?client)\b", "video-player": r"\b(?:video player|umd (?:video )?player)\b", "image-viewer": r"\bimage viewer\b", "image-editor": r"\bimage editor\b"},
    "modding": {"translation": r"\b(?:translation|fan translation)\b", "game-patches": r"\bgame patch\b", "rom-hacks": r"\brom hack\b", "textures": r"\btexture pack\b"},
    "system": {"recovery": r"\brecovery\b", "diagnostics": r"\bdiagnostic(?:s)?\b", "storage": r"\bstorage (?:manager|diagnostics|repair)\b", "firmware": r"\bcustom firmware\b", "firmware-tools": r"\bfirmware tool\b", "downgrade": r"\bdowngrade\b"},
    "demos": {"proof-of-concept": r"\b(?:proof of concept|poc)\b", "tech-demo": r"\b(?:tech demo|qr demo)\b"},
    "development": {"interpreter": r"\binterpreter\b", "lua": r"\blua\b"},
    "customization": {"themes": r"\btheme\b", "wallpapers": r"\bwallpaper\b", "boot-animation": r"\bboot animation\b"},
}


def readme_purpose(readme):
    """Only opening project prose/headings, not feature lists or instructions."""
    out = []
    started = False
    fenced = False
    for line in str(readme)[:12000].splitlines():
        line = line.strip()
        if line.startswith(("\x60\x60\x60", "~~~")):
            fenced = not fenced
            continue
        if fenced or not line or line.startswith(("![", "<", "[!", ">", "|")):
            continue
        if re.fullmatch(r"[-=_*]{3,}", line):
            if started:
                break
            continue
        if re.match(r"^#{1,6}\s*(?:features?|installation|install|building|build|usage|requirements|dependencies|credits|changelog|notes|supported platforms|screenshots|theme support|controls|download|license)\b", line, re.I):
            break
        heading = re.match(r"^#{1,6}\s*(.+)$", line)
        if heading and STOP_HEADING.match(normalize(heading.group(1))):
            break
        if re.match(r"^(?:[-*+]|\d+\.)\s+", line):
            continue
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"https?://\S+", "", line)
        line = re.sub(r"[\x60*#]", "", line).strip()
        if line:
            out.append(line)
            started = True
        if len(out) >= 8 or sum(map(len, out)) >= 1800:
            break
    return "\n".join(out)[:1800]


def target_review(name, description, readme):
    """Explicit direction of a port can contradict a Vita discovery."""
    text = "\n".join((str(name), str(description), readme_purpose(readme)))
    if re.search(r"\b(?:port (?:of|from)\b[^.\n]{0,200}\bto desktop platforms|(?:lua player plus|ps vita homebrew|vita interpreter) for desktop)\b", text, re.I):
        return {"state": "review", "reason": "Explicit desktop target; Vita is the source, not necessarily the destination"}
    return {"state": "not_excluded", "reason": ""}


# Reviewed game titles are corroborating subject evidence, never a repository
# allowlist or a publication authorization. A directional port claim in source
# prose is required even for these titles. Unknown subjects still need game
# context; a mobile utility or emulator must not become a game port.
REVIEWED_GAME_SUBJECT = (
    r"(?:dragon quest iv(?:\s*:\s*chapters of the chosen)?|badland 2|"
    r"blades of fury|block breaker 3 unlimited|asphalt 4(?:\s*:\s*elite racing)?|"
    r"brothers in arms\s*:?\s*hour of heroes|illusia(?: 2)?|"
    r"regular show\s*:\s*best park in the universe|reckless racing 2)"
)
VITA_TARGET = r"(?:ps\s*vita|playstation vita)"
PORT_WORD = r"(?:port|wrapper\s*/\s*port)"
OTHER_PRODUCT = (
    r"\b(?:emulator|file manager|music player|video player|web browser|"
    r"save editor|level editor|texture pack|translation patch|game patch|"
    r"launcher|mod manager|development library|software development kit|"
    r"debugger|compiler|utility|calculator|messaging client|plugin)\b"
)


def reviewed_game_port(description, opening):
    """Recognize an explicit upstream port claim about a reviewed game title.

    Work on the description/opening prose, not the repository name. Keep
    colons in game titles; do not confuse a port's companion tool with the game.
    """
    claim = (
        rf"\b{VITA_TARGET}\s+{PORT_WORD}\s+of\s+(?:(?:the\s+)?(?:android|ios)\s+version\s+of\s+)?"
        rf"(?:the\s+game\s+)?{REVIEWED_GAME_SUBJECT}\b|"
        rf"\b{REVIEWED_GAME_SUBJECT}\b(?:\s*\((?:android|ios|pc|windows)\))?"
        rf"\s*(?:[·:—–-]\s*)?(?:native\s+)?{VITA_TARGET}\s+{PORT_WORD}\b|"
        rf"\b{REVIEWED_GAME_SUBJECT}\b\s*\((?:android|ios|pc|windows)\)\s+"
        rf"(?:native\s+)?(?:unity\s+free\s+)?{PORT_WORD}\s+for\s+{VITA_TARGET}\b|"
        rf"\b(?:android|ios|pc|windows|linux)\s+to\s+(?:the\s+)?{VITA_TARGET}\s+"
        rf"{PORT_WORD}\s+of\s+{REVIEWED_GAME_SUBJECT}\b|"
        rf"\b{PORT_WORD}\s+for\s+{VITA_TARGET}\s+of\s+(?:the\s+)?(?:android|ios)\s+"
        rf"version\s+of\s+(?:the\s+game\s+)?{REVIEWED_GAME_SUBJECT}\b|"
        rf"\b{REVIEWED_GAME_SUBJECT}\b\s*\((?:android|ios|pc|windows)\)\s+"
        rf"{PORT_WORD}\s+for\s+{VITA_TARGET}\b"
    )
    # Primary prose describing a different product takes precedence. Only
    # check the lead clause, not incidental runtime/plugin dependencies.
    lead = re.split(r"\bwith\b|\busing\b|\b(?:requires|built on)\b|[.;—]", description,
                    maxsplit=1, flags=re.I)[0]
    if re.search(OTHER_PRODUCT, lead, re.I):
        return None
    for source in (description, opening):
        clean = re.sub(r"[\x60*#]", "", source)
        clean = re.sub(r"\s+", " ", clean).strip()
        hit = re.search(claim, clean, re.I)
        if hit:
            # Reject e.g. "port of Badland 2 save editor".
            tail = clean[hit.end():hit.end()+90]
            if re.match(r"\s+(?:[a-z]+\s+){0,2}(?:save editor|level editor|launcher|"
                        r"emulator|utility|plugin|texture pack|translation patch|game patch)\b", tail, re.I):
                continue
            return hit
    return None


def _classify_category_v5(name, description, readme, project_type, categories):
    taxonomy = {c["id"]: {s["id"] for s in c.get("subcategories", [])}
                for c in categories if isinstance(c, dict) and "id" in c}
    primary = (str(name) + "\n" + str(description)).replace("_", " ").replace("-", " ")
    body = readme_purpose(readme)
    # Some READMEs begin with HTML banners/navigation and a horizontal rule.
    # Use their explicitly labelled description as additional purpose evidence.
    section = re.search(rf"(?im)^#{{1,6}}[^\w\n]*(?:{DESCRIPTION_HEADING}|descripción|descrição|descrição|описание)\s*$\n(.*?)(?=^#{{1,6}}\s|\Z)",
                        str(readme)[:12000], re.S | re.M)
    if section:
        body += "\n" + readme_purpose(section.group(1))
    body = body.replace("_", " ").replace("-", " ")
    # Join wrapped README paragraphs before matching semantic phrases.
    opening = re.sub(r"\s+", " ", body).strip()
    if target_review(name, description, readme)["state"] == "review":
        return {"state": "target_review", "category_id": "", "subcategory_ids": [], "scores": {}, "evidence": {}}
    # Homebrew distribution is a utility, not a networking client or a plugin.
    # Match an explicit store/browser/catalog purpose, never a feature list.
    store = re.search(
        r"\b(?:homebrew\s*(?:&|and)?\s*(?:app\s+)?(?:store|shop|browser|catalog(?:ue)?|downloader)(?:\s+client)?|"
        r"(?:store|shop|browser|catalog(?:ue)?)\s+(?:for|of)\s+homebrew|"
        r"tienda\s+(?:de\s+)?homebrew|cliente\s+homebrew\b[^.\n]{0,100}\bcat[aá]logos?)\b",
        primary + "\n" + opening, re.I)
    if store and project_type == "homebrew" and "utilities" in taxonomy:
        return {"state": "suggested", "category_id": "utilities",
                "subcategory_ids": ["other"] if "other" in taxonomy["utilities"] else [],
                "scores": {"utilities": 12},
                "evidence": {"utilities": [{"match": store.group(0), "source": "product_purpose"}]}}
    # Explicit product purpose outranks secondary features in a description.
    # Keep ambiguous multi-purpose descriptions on the normal scoring path.
    purpose = re.split(r"[:;]|\bwith\b|\bfeatures?\b", str(description), maxsplit=1, flags=re.I)[0]
    purpose = purpose.replace("_", " ").replace("-", " ")
    direct = {
        "networking": r"\b(?:irc|chat|instant messaging|messaging|vpn) (?:client|server)\b",
        "media": r"\b(?:umd (?:video )?player|spotify connect (?:\(premium\) )?(?:audio )?client)\b",
        "ports": r"\b(?:port of|ported from)\b[^.\n]{0,100}\b(?:game remake|remake of (?:a |the )?game)\b",
    }
    purpose_matches = {cid: re.search(pattern, purpose, re.I)
                       for cid, pattern in direct.items() if cid in taxonomy}
    purpose_matches = {cid: hit for cid, hit in purpose_matches.items() if hit}
    scores, evidence = {}, {}
    for cid, rules in RULES.items():
        if cid not in taxonomy:
            continue
        for weight, pattern in rules:
            m = re.search(pattern, primary, re.I)
            origin = "metadata"
            if not m:
                m = re.search(pattern, body, re.I)
                origin = "readme_purpose"
            if m:
                scores[cid] = scores.get(cid, 0) + weight + (2 if origin == "metadata" else 0)
                evidence.setdefault(cid, []).append({"match": m.group(0), "source": origin})
    # Only leading metadata and opening README prose count as purpose evidence.
    # Do not treat a feature list or a required plugin as the application itself.
    if project_type == "homebrew":
        for cid, rules in PURPOSE_RULES.items():
            if cid not in taxonomy:
                continue
            for weight, pattern in rules:
                match = re.search(pattern, purpose, re.I)
                origin = "primary_purpose"
                if not match:
                    match = re.search(pattern, opening, re.I)
                    origin = "readme_purpose"
                if match:
                    scores[cid] = scores.get(cid, 0) + weight + (2 if origin == "primary_purpose" else 0)
                    evidence.setdefault(cid, []).append({"match": match.group(0), "source": origin})
    for kind, cid in (("plugin", "plugins"), ("patch", "modding")):
        if project_type == kind and cid in taxonomy:
            scores[cid] = scores.get(cid, 0) + 12
            evidence.setdefault(cid, []).append({"match": kind, "source": "existing target classifier"})
    # A generic port claim is insufficient without evidence of a game/engine.
    if scores.get("ports", 0) and not (scores.get("games", 0) or any(
            re.search(r"\b(?:game port|game ported|ported game|engine port|source port of|original (?:windows|android|pc|ios) version of the game|own copy of the game|game data|game['’]s own|rhythm game|puzzle game|arcade game|racing game|original pc game|android build|android game|ios game)\b", e["match"], re.I)
            for e in evidence.get("ports", []))):
        scores.pop("ports", None)
    # A game port may contain genre terms used by the original-games rules.
    if "ports" in scores and "games" in scores:
        scores["ports"] += scores.pop("games")
    # A branded game named "Dream Emulator" is not necessarily an emulator.
    # Require explicit remake context in the opening documentation, not the name alone.
    remake_port = re.search(r"\bport of\b[^.\n]{0,150}\bremake of\b", body, re.I)
    if remake_port and "ports" in taxonomy and re.search(r"\bport of\b", primary, re.I):
        purpose_matches["ports"] = remake_port
    if len(purpose_matches) == 1 and project_type not in {"plugin", "patch"} and not re.search(r"\b(?:and|or)\b", purpose, re.I):
        cid, hit = next(iter(purpose_matches.items()))
        scores[cid] = max(10, scores.get(cid, 0), max(scores.values(), default=0) + 3)
        evidence.setdefault(cid, []).append({"match": hit.group(0), "source": "primary_purpose"})
    # Direction and subject matter more than dependencies or implementation.
    # A native game port can use plugins or Android runtime emulation without
    # being either a plugin or an emulator itself.
    directional_port = re.search(
        r"\b(?:android|windows|pc|linux|ios|psp)\s+to\s+(?:the )?(?:ps vita|playstation vita)\s+port\b|"
        r"\b(?:native\s+)?(?:ps vita|playstation vita)\s+port\b|"
        r"\bport\s+of\b[^.\n]{0,160}\b(?:to|for)\s+(?:the )?(?:ps vita|playstation vita)\b",
        purpose, re.I) or re.search(
        r"\b(?:native\s+)?(?:ps vita|playstation vita)\s+port\s+of\b", opening, re.I)
    game_context = re.search(
        r"\b(?:game (?:files|data|assets|engine)|(?:original|android|pc|commercial|xbox|windows|console) game|"
        r"gameplay|video game|game port|jrpg|arpg|rpg|first person shooter|role playing game|the game calls|game['’]s own|original game|own copy of the game|android build of)\b",
        primary + "\n" + opening, re.I)
    non_game_subject = re.search(
        r"\b(?:port of (?:an? )?(?:[^.\n]{0,50} )?(?:emulator|file manager|music player|web browser)|"
        r"(?:emulator|file manager|music player|web browser)\s+port)\b", purpose + "\n" + opening, re.I)
    # Explicit mobile-to-Vita direction, including "PSVita" and port claims
    # after a title containing a colon. Require independent game context.
    full_description = re.sub(r"[\x60*#]", "", str(description)).replace("_", " ").replace("-", " ")
    expanded_direction = re.search(
        rf"\b(?:android|ios|windows|pc|linux|psp)\s+to\s+(?:the\s+)?{VITA_TARGET}\s+{PORT_WORD}\b|"
        rf"\b{VITA_TARGET}\s+{PORT_WORD}\b|"
        rf"\b{PORT_WORD}\s+for\s+(?:the\s+)?{VITA_TARGET}\b|"
        rf"\b{PORT_WORD}\s+of\b[^.\n]{{0,160}}\b(?:to|for)\s+(?:the\s+)?{VITA_TARGET}\b",
        full_description + "\n" + opening, re.I)
    expanded_context = re.search(
        r"\b(?:android|ios|pc|windows)\s+version\s+of\s+(?:the\s+)?game\b|"
        r"\b(?:game logic|gameplay|game files|game data|game assets|game['’]s|"
        r"original game|video game|racing game|fighting game|role playing game)\b",
        full_description + "\n" + opening, re.I)
    reviewed = reviewed_game_port(full_description, opening)
    if not directional_port or not game_context:
        if expanded_direction and expanded_context and not re.search(OTHER_PRODUCT, purpose, re.I):
            directional_port, game_context = expanded_direction, expanded_context
    if reviewed and not non_game_subject:
        directional_port = game_context = reviewed
    if (directional_port and game_context and not non_game_subject
            and "ports" in taxonomy and project_type == "homebrew"):
        scores["ports"] = max(12, max(scores.values(), default=0) + 3)
        evidence.setdefault("ports", []).extend([
            {"match": directional_port.group(0), "source": "primary_purpose"},
            {"match": game_context.group(0), "source": "game_context"}])
        purpose_matches["ports"] = directional_port
    # An explicitly described emulator/utility port is not a game port.
    # "Original game files" in its README describes the inputs, not its
    # purpose; it must not inflate the original-game/port scores.
    explicit_tool_port = re.search(
        r"\bport of an?\s+(?:[^.\n]{0,55}\s+)?(?:emulator|file manager|music player|web browser)\b",
        full_description, re.I)
    if explicit_tool_port and not remake_port and not reviewed:
        scores.pop("ports", None)
        scores.pop("games", None)
        purpose_matches.pop("ports", None)
    # Match what the product *is*, not what it configures or depends on.
    # README purpose can disambiguate terse repository metadata.
    subject = purpose + "\n" + opening
    sync = re.search(r"\b(?:file|folder|directory)\s+(?:sync(?:hronization|hronisation)?|sharing)\b|\b(?:sync|synchronize|synchronise)\b[^.\n]{0,100}\b(?:files|folders|devices)\b|\bin sync with\b[^.\n]{0,70}\bdevices\b", subject, re.I)
    network = re.search(r"\b(?:wi\s*fi|internet|lan|network|peer to peer|protocol|remote devices)\b", opening + " " + purpose, re.I)
    recovery = re.search(r"\b(?:diagnostic and recovery environment|system recovery (?:tool|environment|menu)|recovery (?:menu|environment)|system diagnostics tool)\b", subject, re.I)
    strong = {}
    if sync and network and "networking" in taxonomy:
        strong["networking"] = sync
    if recovery and "system" in taxonomy:
        strong["system"] = recovery
    # An explicitly declared standalone patch is not a game port just
    # because it mentions the game or a compatible port in its README.
    patch_subject = re.search(r"\b(?:texture pack|translation patch|game patch|rom hack|fan translation|localization patch)\b", purpose, re.I)
    if patch_subject and project_type == "patch" and "modding" in taxonomy:
        strong["modding"] = patch_subject
    if len(strong) == 1 and project_type not in {"plugin", "patch"} and not ("ports" in purpose_matches):
        cid, hit = next(iter(strong.items()))
        scores[cid] = max(12, max(scores.values(), default=0) + 3)
        evidence.setdefault(cid, []).append({"match": hit.group(0), "source": "product_purpose"})
        purpose_matches[cid] = hit
    elif len(strong) > 1:
        return {"state": "ambiguous", "category_id": "", "subcategory_ids": [], "scores": scores, "evidence": evidence}
    ranked = sorted(scores, key=lambda k: (-scores[k], k))
    if not ranked or scores[ranked[0]] < 6:
        return {"state": "missing", "category_id": "", "subcategory_ids": [], "scores": scores, "evidence": evidence}
    cid = ranked[0]
    if len(ranked) > 1 and scores[cid] - scores[ranked[1]] < 3:
        return {"state": "ambiguous", "category_id": "", "subcategory_ids": [], "scores": scores, "evidence": evidence}
    # For a clear purpose, use that evidence first; secondary features must
    # not supply unrelated subcategories.
    # For game ports, use positive purpose clauses, never repo names or dependency text.
    sub_text = "\n".join(part for _, part in purpose_segments(description, body)) if cid == "ports" else (purpose if cid in purpose_matches else primary + "\n" + body)
    if cid in strong:
        sub_text = subject
    # Extra subcategories are still checked against the live official IDs.
    extra_subs = {
        "games": {"card": r"\b(?:solitaire|card game)\b", "simulation": r"\bflight simulator\b", "rhythm": r"\brhythm game\b", "board": r"\bchess (?:app|game)\b", "puzzle": r"\b(?:block[ -]placement|tile[ -]matching) puzzle\b"},
        "networking": {"network-tools": r"\b(?:speed[ -]?test|iperf3|network (?:speed|throughput) test)\b", "messaging": r"\b(?:telegram|whatsapp|fluxer) client\b", "file-sharing": r"\blocalsend(?: compatible)? client\b"},
        "media": {"video-player": r"\b(?:youtube(?: homebrew)? client|(?:twitch|kick|jellyfin|plex) client|iptv player|cliente[^.\n]{0,40}de (?:youtube|twitch|kick))\b", "audio": r"\baudiobook(?:shelf| shelf)?\b", "music-player": r"\byoutube music client\b"},
        "development": {"development-tools": r"\b(?:editor for prototyping livearea|livearea (?:layout|card) (?:editor|designer|prototyping tool))\b"},
        "system": {"system-manager": r"\b(?:system dashboard|taihen config(?:\.txt)? manager)\b", "diagnostics": r"\bboot rescue\b", "storage": r"\b(?:memory card|free up space safely)\b"},
        "utilities": {"battery": r"\bbattery health\b", "save-manager": r"\bsave editor\b", "launcher": r"\b(?:game hub|app launcher|flash game launcher)\b"},
        "demos": {"graphics-demo": r"\b(?:path tracer|path[ -]traced cornell box|path tracing demo)\b"},
    }
    patterns = dict(SUB_RULES.get(cid, {}))
    for sid, pattern in extra_subs.get(cid, {}).items():
        patterns[sid] = (patterns[sid] + "|" + pattern) if sid in patterns else pattern
    subs = [sid for sid, pattern in patterns.items()
            if sid in taxonomy[cid] and re.search(pattern, sub_text, re.I)]
    return {"state": "suggested", "category_id": cid, "subcategory_ids": subs[:5],
            "scores": scores, "evidence": evidence}


def classify_category(name, description, readme, project_type, categories):
    """V6.1: explicit directional product identity before keyword fallback.

    Only corroborated game-port declarations can override game/emulator
    ambiguity; other conflicting product purposes remain review-only.
    """
    opening = readme_purpose(readme)
    baseline = _classify_category_v5(name, description, readme, project_type, categories)
    if baseline["state"] == "target_review":
        return baseline
    # Explicit description headings in other languages can follow banners.
    lines = str(readme)[:12000].splitlines()
    for i, line in enumerate(lines):
        header = re.match(r"^#{1,6}\s*(.+?)\s*#*$", line.strip())
        if not header or not re.fullmatch(DESCRIPTION_HEADING + r"|espanol|english|portugues|francais|italiano|deutsch|русский|日本語|中文", normalize(header.group(1))):
            continue
        section = []
        for row in lines[i + 1:]:
            if re.match(r"^\s*#{1,6}\s", row):
                break
            section.append(row)
        opening += "\n" + readme_purpose("\n".join(section))
        if len(opening) >= 3600:
            break
    if foreign_target(description, opening):
        return {"state": "target_review", "category_id": "", "subcategory_ids": [],
                "scores": {}, "evidence": {"target": [{"match": "Vita-to-desktop direction", "source": "localized_purpose"}]}}
    executable = explicit_executable_game_product(description, opening, project_type, categories)
    if executable:
        return executable
    precise = reviewed_v71_purpose(description, opening, project_type, categories)
    if precise:
        return precise
    if baseline["state"] == "missing":
        simulation = simulation_game_purpose(description, opening, project_type, categories)
        if simulation:
            return simulation
    general = general_game_product(description, opening, project_type, categories)
    if general and baseline["state"] == "missing":
        return general
    strong_port = (strong_game_port(description, opening, project_type, categories)
                   or reviewed_subject_port(description, opening, project_type, categories))
    if (strong_port and baseline.get("category_id") in {"", "games", "ports", "emulators"}
            and not any(cid not in {"games", "ports", "emulators"} and score >= 6
                        for cid, score in baseline["scores"].items())):
        # The affirmative product claim outweighs a referenced original game
        # or an explicitly negated emulator in the implementation description.
        # A corroborated product declaration outranks a broad keyword match.
        # Never union weak legacy subcategories into the stronger proposal.
        if not strong_port["subcategory_ids"] and baseline.get("category_id") == "ports":
            allowed = next(({s["id"] for s in c.get("subcategories", [])} for c in categories if c["id"] == "ports"), set())
            clauses = "\n".join(part for _, part in purpose_segments(description, opening))
            strong_port["subcategory_ids"] = [sid for sid in baseline["subcategory_ids"]
                if sid in allowed and sid in SUB_RULES["ports"] and re.search(SUB_RULES["ports"][sid], clauses, re.I)][:5]
        return strong_port
    if baseline["state"] not in {"missing", "suggested"}:
        return baseline
    proposals = propose(description, opening, project_type, categories)
    if not proposals:
        return baseline
    if baseline["state"] == "suggested":
        cid = baseline["category_id"]
        # Do not disturb established V5 classifications; only enrich an empty
        # genre/subcategory when the localized purpose agrees and is unique.
        if set(proposals) == {cid} and not baseline["subcategory_ids"]:
            baseline["subcategory_ids"] = proposals[cid]["subcategory_ids"]
            if baseline["subcategory_ids"]:
                baseline["evidence"].setdefault(cid, []).extend(proposals[cid]["evidence"])
        return baseline
    scores = {cid: 10 for cid in proposals}
    evidence = {cid: data["evidence"] for cid, data in proposals.items()}
    if len(proposals) != 1:
        return {"state": "ambiguous", "category_id": "", "subcategory_ids": [],
                "scores": scores, "evidence": evidence}
    cid, data = next(iter(proposals.items()))
    if any(other != cid and score >= 5 for other, score in baseline["scores"].items()):
        return {"state": "ambiguous", "category_id": "", "subcategory_ids": [],
                "scores": {**baseline["scores"], **scores},
                "evidence": {**baseline["evidence"], **evidence}}
    return {"state": "suggested", "category_id": cid,
            "subcategory_ids": data["subcategory_ids"], "scores": scores,
            "evidence": evidence}


def integrated_multisystem_product(description, opening, release_intro, project_type, categories):
    """Distinguish a playable library from tools that only install/manage emulators."""
    if project_type != "homebrew":
        return None
    allowed = next(({tag["id"] for tag in c.get("subcategories", [])}
                    for c in categories if c["id"] == "emulators"), set())
    if "multi-system" not in allowed:
        return None
    for clause in (normalize(str(description)[:1800]), normalize(str(opening)[:2400])):
        intro = re.split(r"[.!?\n]", clause.strip(), maxsplit=1)[0]
        if not re.search(r"\b(?:ps ?vita|playstation vita|vita)\b", intro):
            continue
        if re.search(r"\b(?:not|without|planned|future|requires?|external|only)\b", intro):
            continue
        product = re.search(r"\b(?:game|rom) (?:library|frontend|front end) with "
                            r"(?:built in|integrated) emulation\b", intro)
        explicit = re.search(r"\b(?:multi system|multi console|multiple systems) emulator\b", intro)
        if not (product or explicit):
            continue
        context = normalize(str(opening)[:2400] + "\n" + str(release_intro)[:1500])
        families = (r"\b(?:nes|snes)\b", r"\b(?:game boy|gb|gbc|gba)\b",
                    r"\b(?:nintendo ds|nds)\b", r"\b(?:sega|game gear|genesis|mega drive)\b",
                    r"\b(?:playstation|ps1) games\b", r"\batari\b",
                    r"\b(?:commodore|amiga)\b")
        plays = re.search(r"\b(?:play|plays|launch|run) (?:the |your |these )?games\b", context)
        if explicit or (plays and sum(bool(re.search(pattern, context)) for pattern in families) >= 2):
            hit = product or explicit
            return {"state": "suggested", "category_id": "emulators",
                    "subcategory_ids": ["multi-system"], "scores": {"emulators": 16},
                    "evidence": {"emulators": [{"match": hit.group(), "source": "primary_multisystem_product"}]},
                    "classification_source": "v20_integrated_multisystem"}
    return None


def native_game_or_network_input(description, opening, release_intro, kind, categories, primary):
    """Recover an explicit product declaration, not incidental dependencies."""
    negated_emulator = re.search(r"\b(?:no emulator|not an? emulator|without an? emulator)\b", normalize(opening)[:1800])
    false_emulator = (primary["state"] == "suggested" and primary["category_id"] == "emulators"
                      and bool(negated_emulator))
    if kind != "homebrew" or (primary["state"] not in {"missing", "ambiguous"} and not false_emulator):
        return None
    allowed = {c["id"]: {s["id"] for s in c.get("subcategories", [])} for c in categories}
    metadata = normalize(description)[:1800]
    release = normalize(release_intro)[:1800]
    segments = list(purpose_segments(description, opening))
    vita = r"(?:ps\s*vita|playstation vita)"
    prose = normalize(description + "\n" + opening)[:5400]
    hypothetical = re.compile(r"\b(?:not|never|planned|planning|future|will|would|could|might|may)\b")

    # For mixed hardware repositories, focus on the Vita component's own job.
    # Mentioning Wi-Fi/UDP or a wireless controller alone does not qualify.
    if primary["state"] == "missing" and "network-tools" in allowed.get("networking", set()):
        bridge = re.search(r"\b(?:network|wireless|wi fi|udp)\b[^.\n]{0,70}\bbridge\b|"
                           r"\bbridge\b[^.\n]{0,70}\b(?:network|wireless|wi fi|udp)\b", metadata + "\n" + release)
        if bridge:
            for source, part in segments:
                sender = re.search(rf"\b{vita}\b[^.\n]{{0,90}}\b(?:network input device|network input sender|"
                                   r"wireless input sender|udp input sender)\b", part)
                if sender and not hypothetical.search(part):
                    return {"state": "suggested", "category_id": "networking",
                            "subcategory_ids": ["network-tools"], "scores": {"networking": 16},
                            "evidence": {"networking": [{"match": sender.group(), "source": source},
                                                       {"match": bridge.group(), "source": "bridge_product"}]},
                            "classification_source": "v22_network_input_product"}

    # A native game declaration plus a confirmed Vita port and original-copy
    # requirement can resolve an emulator/plugin tie. Other ties stay reviewed.
    if "ports" not in allowed or not set(primary["scores"]) <= {"emulators", "plugins"}:
        return None
    if not re.search(r"\b(?:bring|provide|supply|obtain|need|use)\s+(?:your )?own copy of (?:the (?:original )?)?game\b", prose):
        return None
    if not re.search(rf"\b{vita}\s+port\b|\bport(?:ed)?\b[^.\n]{{0,75}}\b(?:for|to|on)\s+(?:the )?{vita}\b",
                     release):
        return None
    auxiliary = r"\b(?:emulators?|plugins?|loaders?|firmware|drivers?|save editors?|launchers?|utilities)\b"
    if re.search(r"\b(?:is|as) an? (?:[a-z]+ ){0,2}(?:emulator|plugin)\b|\b(?:emulator|plugin) for\b",
                 metadata):
        return None
    for source, part in segments:
        native = re.search(rf"\b(?:running|runs|plays|playable) natively on (?:the )?{vita}\b", part)
        if not native or hypothetical.search(part) or re.search(auxiliary, part):
            continue
        # Do not count genuine emulator/plugin identity merely because a
        # separate statement claims a game runs natively.
        if any(re.search(r"\b(?:is|as) an? (?:[a-z]+ ){0,2}(?:emulator|plugin)\b|"
                         r"\b(?:emulator|plugin) for\b", other)
               and not re.search(r"\b(?:no|not|without) (?:an? )?(?:emulator|plugin)\b", other)
               for _, other in segments if other != part):
            return None
        genres = {sid for sid, pattern in PORT_GENRES.items()
                  if re.search(pattern, part + "\n" + metadata + "\n" + release)}
        evidence = [{"match": native.group(), "source": source}]
        # Independently verified original-game genre for this precise subject.
        # Never use a repository name or apply it to another game named Black.
        if re.search(r"\bblack\s*\(2006\)", part) and re.match(r"^black for (?:ps\s*vita|playstation vita)\b", metadata):
            genres.add("fps")
            evidence.append({"match": "BLACK (2006): first-person shooter",
                             "source": "original_publisher_release",
                             "url": "https://s204.q4cdn.com/701424631/files/doc_news/2006/02/1/314710.pdf"})
        return {"state": "suggested", "category_id": "ports",
                "subcategory_ids": sorted(genres & allowed["ports"]),
                "scores": {"ports": 16}, "evidence": {"ports": evidence},
                "classification_source": "v22_native_game_product"}
    return None


def classify_source_purpose(name, description, opening, release_intro, topics, project_type, categories):
    """Separate primary source prose from supplemental release/topic evidence."""
    from discovery_purpose import purpose_text
    from discovery_category_languages import (expanded_subcategories, structured_product_purpose,
        corroborated_sparse_product, affirmative_product_v18,
        sparse_corroborated_purpose, destructive_vita_claim, corroborated_named_vita_game_port,
        statically_recompiled_vita_game, original_vita_arcade_game)
    restriction = re.search(
        r"\b(?:not for (?:public )?(?:re)?distribution|do not (?:re)?distribute|"
        r"no (?:redistribution|re distribution) (?:allowed|permitted)|"
        r"no (?:redistribuir|distribuir)|prohibida (?:su |la )?(?:re)?distribucion|"
        r"nao (?:redistribuir|distribuir)|ne pas (?:redistribuer|distribuer))\b",
        normalize(description + "\n" + opening + "\n" + release_intro))
    # Repository names and topics are advisory, never publication evidence.
    primary = classify_category("", description, opening, project_type, categories)
    risk = destructive_vita_claim(description, opening)
    if risk:
        return {"state": "target_review", "category_id": "", "subcategory_ids": [],
                "scores": {}, "evidence": {"review": [{"match": risk.group(), "source": "developer_source"}]},
                "reason": "explicit_device_destruction_claim", "classification_source": "v21_source_review"}
    primary = (statically_recompiled_vita_game(description, opening, release_intro, project_type, categories, primary)
               or corroborated_named_vita_game_port(description, opening, project_type, categories, primary)
               or original_vita_arcade_game(description, opening, release_intro, project_type, categories, primary)
               or primary)
    primary = native_game_or_network_input(description, opening, release_intro, project_type, categories, primary) or primary
    # Only supersede an incidental installer match, never another product or
    # a platform/identity conflict.
    incidental_installer = (primary["state"] == "suggested"
        and primary["category_id"] == "utilities" and primary["subcategory_ids"] == ["installer"]
        and not re.search(r"\b(?:app|utility|tool) (?:that |to |for )?(?:installs?|installing)\b",
                          normalize(description)))
    if primary["state"] == "missing" or incidental_installer:
        primary = integrated_multisystem_product(description, opening, release_intro, project_type, categories) or primary
    # Resolve missing or compatible classifications only; never override a
    # conflicting primary product or a target-review state.
    if primary["state"] in {"missing", "suggested"}:
        structured = (structured_product_purpose(description, opening, project_type, categories, release_intro)
                      or corroborated_sparse_product(description, opening, release_intro, project_type, categories))
        if structured and (primary["state"] == "missing" or primary["category_id"] == structured["category_id"]) and not any(
                cid != structured["category_id"] and score >= 5 for cid, score in primary["scores"].items()):
            if primary["state"] == "suggested":
                structured["subcategory_ids"] = list(dict.fromkeys(structured["subcategory_ids"] + primary["subcategory_ids"]))[:5]
            primary = structured
    # Revision 18 is a conservative recovery lane. Existing different or
    # ambiguous product classifications are not overwritten by this rule.
    if primary["state"] in {"missing", "suggested"}:
        affirmative = affirmative_product_v18(description, opening, release_intro, topics, project_type, categories)
        if affirmative and (primary["state"] == "missing" or primary["category_id"] == affirmative["category_id"]) and not any(
                cid != affirmative["category_id"] and score >= 5 for cid, score in primary["scores"].items()):
            if primary["state"] == "suggested":
                affirmative["subcategory_ids"] = list(dict.fromkeys(affirmative["subcategory_ids"] + primary["subcategory_ids"]))[:5]
            primary = affirmative
    # Sparse inference only fills an otherwise missing category. Do not
    # resolve conflicting purposes by keyword priority.
    if primary["state"] == "missing":
        recovered = sparse_corroborated_purpose(description, opening, release_intro, project_type, categories)
        if recovered and not any(
                cid != recovered["category_id"] and score >= 5 for cid, score in primary["scores"].items()):
            primary = recovered
    # A matched release can provide a missing product introduction, not an
    # override of conflicting or established project identity.
    if primary["state"] == "missing" and release_intro:
        additional = classify_category("", description, opening + "\n\n" + purpose_text(release_intro),
                                       project_type, categories)
        if additional["state"] == "suggested" and not any(
                cid != additional["category_id"] and score >= 5 for cid, score in primary["scores"].items()):
            primary = additional
            primary["classification_source"] = "project_and_matched_release"
    if primary["state"] == "suggested":
        allowed = next(({s["id"] for s in c.get("subcategories", [])} for c in categories if c["id"] == primary["category_id"]), set())
        subs = expanded_subcategories(primary["category_id"], description, opening, primary["subcategory_ids"], allowed)
        primary["subcategory_ids"] = subs or (["other"] if "other" in allowed else [])
    primary["source_topics"] = [str(topic)[:80] for topic in topics[:20] if isinstance(topic, str)]
    # Preservation metadata is not a category. Keep the technical suggestion
    # even when the source explicitly requests review before public mirroring.
    if restriction:
        primary["distribution_note"] = {"match": restriction.group(), "source": "developer_source"}
    return primary
