"""Bounded, deterministic source-purpose extraction and advisory similarity."""
import html
import math
import re
from collections import Counter
from discovery_category_languages import normalize, STOP_HEADING

_NAV_WORDS = re.compile(r"^(?:downloads?|install(?:ation)?|build(?: game data|ing)?|controls?|credits?|"
                        r"features?|readme|english|espanol|portugues|francais|italiano|"
                        r"descargas?|instalacion|requisitos|uso|changelog|documentation|"
                        r"screenshots?|license|issues|github|discord|status|description)$")
_EXTRA_STOP = re.compile(r"^(?:known issues|disclaimer|legal|status|what.s new|release notes|"
                         r"troubleshooting|getting started|aviso legal|estado|capturas|"
                         r"项目截图|截图|更新日志|下载|操作说明|使用说明|已知问题)\b|^(?:项目截图|截图|更新日志|下载|操作说明|使用说明|已知问题)")
_PURPOSE_HEADING = re.compile(r"^(?:description|descripcion|descricao|descrizione|beschreibung|"
                              r"about(?: (?:this|the) (?:project|game|app))?|overview|what is (?:this|it)\??|acerca de|sobre|presentation|описание|概要|説明|简介|介绍|"
                              r"espanol|english|portugues|francais|italiano|deutsch|русский|日本語|中文)$")
_LINK = re.compile(r"\[([^\]]+)\]\([^)\n]+\)")


def clean_line(line):
    line = html.unescape(line)
    line = re.sub(r"!\[[^\]]*\]\([^)\n]+\)", "", line)
    line = _LINK.sub(r"\1", line)
    line = re.sub(r"<[^>]+>", " ", line)
    line = re.sub(r"https?://\S+", "", line)
    return re.sub(r"\s+", " ", line).strip(" \x60*#_·•|")


def navigation(line):
    if not line.strip():
        return True
    # Markdown/HTML link-only menus, including bilingual anchors.
    raw = re.sub(r"<a\b[^>]*>.*?</a>", "", line, flags=re.I)
    raw = re.sub(r"!\[[^\]]*\]\([^)\n]+\)", "", raw)
    raw = _LINK.sub("", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    if not raw.strip(" \t·•|,;–—-[]()*"):
        return True
    pieces = [normalize(x).strip() for x in re.split(r"[·•|]", clean_line(line))]
    return bool(pieces) and all(_NAV_WORDS.fullmatch(x) for x in pieces if x) and any(pieces)


def documented_vita_target(raw):
    """Scan a larger bounded root README only for explicit working Vita targets.

    No new general-purpose prose enters the classifier from late sections.
    Ignore code blocks, comments, plans, dependencies, and platform names alone.
    """
    raw = re.sub(r"<!--.*?-->", "", str(raw)[:131072], flags=re.S)
    active, fence = False, ""
    for line in raw.splitlines()[:3000]:
        line = line.strip()
        if line.startswith(("\x60\x60\x60", "~~~")):
            token = line[:3]
            if not fence:
                fence = token
            elif fence == token:
                fence = ""
            continue
        if fence:
            continue
        heading = re.match(r"^#{1,6}\s+(.+)$", line)
        if heading:
            label = normalize(clean_line(heading.group(1))).strip(" :")
            active = bool(re.fullmatch(r"(?:ps\s*vita|playstation vita)(?:\s*\((?:early|alpha|beta|experimental|preview|wip)\))?", label))
            continue
        if not active or line.startswith((">", "!", "|")):
            continue
        value = normalize(clean_line(line))
        if (re.search(r"\b(?:builds?|runs?|plays?|works?|tested|playable)\b", value)
                and re.search(r"\b(?:ps\s*vita|playstation vita|vita3k|real vita)\b", value)
                and not re.search(r"\b(?:not|planned|planning|future|will|may|could|unsupported|requires?|install|dependencies|example)\b", value)):
            return True
    return False


def configured_game_launcher(core, rom):
    """Static evidence from a fixed root core/ROM configuration pair.

    Never open the referenced files or treat their paths as download links.
    """
    core, rom = str(core).strip(), str(rom).strip()
    return bool(re.fullmatch(r"(?:app0|ux0|uma0):/?[a-zA-Z0-9_./ -]{1,150}_libretro\.self", core, re.I)
                and re.fullmatch(r"(?:ux0|uma0|app0):/?[a-zA-Z0-9_./ -]{1,180}\.(?:gba|gbc|gb|nes|sfc|smc|n64|z64|nds|md|gen|sms|gg|pce|ngp|ws|wsc|chd|cue|iso|bin|zip)", rom, re.I)
                and ".." not in core and ".." not in rom)


def paragraphs(raw, max_chars=3200):
    """Read introduction and explicit description/language sections only."""
    text = re.sub(r"<!--.*?-->", "", str(raw)[:24000], flags=re.S)
    out, current = [], []
    vita_target = documented_vita_target(raw)
    target_section = False
    fenced = False
    enabled = True
    introductory = True
    platform_list = False
    fence_token = ""
    def flush():
        if current:
            value = " ".join(current).strip()
            current.clear()
            if (20 <= len(value) <= 1800 or (10 <= len(value) < 20 and re.search(r'[\u3400-\u9fff\u3040-\u30ff]', value))) and not navigation(value):
                out.append(value)
    for line in text.splitlines()[:260]:
        line = line.strip()
        if line.startswith(("\x60\x60\x60", "~~~")):
            token = line[:3]
            if not fenced or token == fence_token:
                flush()
                fenced = not fenced
                fence_token = token
            continue
        if fenced:
            continue
        heading = re.match(r"^#{1,6}\s+(.+)$", line)
        if heading:
            flush()
            label = normalize(clean_line(heading.group(1))).strip(" :—–-")
            label = re.sub(r"^[^\w]+", "", label)
            target_section = bool(re.fullmatch(r"(?:ps\s*vita|playstation vita)(?:\s*\((?:early|alpha|beta|experimental|preview|wip)\))?", label))
            platform_list = bool(re.fullmatch(r"(?:supported |target )?platforms|plataformas(?: compatibles)?|plateformes", label))
            if _PURPOSE_HEADING.fullmatch(label):
                enabled = True
                introductory = True
            elif heading.group(0).startswith("##") or STOP_HEADING.match(label) or _EXTRA_STOP.match(label):
                # Only the document title and explicit introduction sections
                # allow purpose bullets. Unknown subsections are not authority.
                if STOP_HEADING.match(label) or _EXTRA_STOP.match(label) or platform_list:
                    enabled = False
                introductory = False
            continue
        if target_section:
            # A dedicated platform section may follow long desktop install
            # instructions. Only an actual build/working app is target proof;
            # future plans, dependencies and heading alone are insufficient.
            value = normalize(clean_line(line))
            if (re.search(r"\b(?:builds?|runs?|plays?|works?|tested|playable)\b", value)
                    and re.search(r"\b(?:ps\s*vita|playstation vita|vita3k|real vita)\b", value)
                    and not re.search(r"\b(?:not|planned|planning|future|will|may|could|not yet|unsupported)\b", value)):
                vita_target = True
            continue
        if platform_list:
            # Preserve only explicit Vita target rows, not other platform
            # names, dependencies or feature lists. This is corroboration,
            # never a product declaration.
            bullet = re.match(r"^[-*+]\s+(.+)$", line)
            if bullet:
                value = clean_line(bullet.group(1))
                if re.fullmatch(r"(?:PS\s*Vita|PlayStation Vita)(?:\s*\([^()\n]{1,100}\))?\.?", value, re.I):
                    out.insert(0 if not out else 1, "Supported platform: " + value)
            continue
        if not enabled:
            continue
        if not line or re.fullmatch(r"[-=_*]{3,}", line) or navigation(line):
            flush()
            continue
        bullet = re.match(r"^[-+*]\s+(.+)$", line)
        if bullet:
            flush()
            value = clean_line(bullet.group(1))
            norm = normalize(value)
            # An affirmative introductory product statement, not a bare
            # feature, dependency, technology, command or supported game.
            if (introductory and len(out) < 3 and 20 <= len(value) <= 320
                    and re.match(r"^(?:(?:this (?:is|app is)|it is|a|an|the|un|una|um|uma|une|es|este es|c'est)\s+|(?:native|unofficial|open source)\s+)", norm)
                    and re.search(r"\b(?:app(?:lication)?|game|launcher|engine|emulator|client|editor|visualizer|utility|tool|player|port|juego|aplicacion|emulador|gestor|reproductor|jeu|jogo)\b", norm)
                    and not re.search(r"\b(?:requires?|depends on|install|download|supports?|features?|not an?|does not|example|dependency)\b", norm)):
                out.append(value)
            continue
        if re.match(r"^(?:\d+[.)]\s+|>|[|]|!\[|<img\b|<h[1-6]\b|</h[1-6]>)", line, re.I):
            flush()
            continue
        value = clean_line(line)
        if not value:
            flush()
            continue
        # Navigation/status labels and install directions are not introductions.
        if re.match(r"^(?:see (?:the )?(?:installation|changelog)|current (?:playtest )?build|"
                    r"status:|version:|download (?:the file|and install)|install (?:the|this)|"
                    r"copy (?:the|this)|run the following|descarga |instala |copia |"
                    r"version |versao |read the (?:guide|instructions))", normalize(value)):
            flush()
            continue
        current.append(value)
    flush()
    if vita_target:
        out.insert(0, "Supported platform: PlayStation Vita (working build documented)")
    selected, used = [], 0
    for value in out:
        if value in selected or used + len(value) > max_chars:
            continue
        selected.append(value)
        used += len(value)
    return selected[:8]


def purpose_text(raw):
    return "\n\n".join(paragraphs(raw))


def explicit_original_game_context(raw):
    """Bounded corroboration from a root README, not arbitrary feature prose.

    Some game ports place their required original-copy statement below the
    introduction. Preserve the actual sentence, excluding code and examples.
    """
    raw = re.sub(r"<!--.*?-->", "", str(raw)[:131072], flags=re.S)
    fence = ""
    for line in raw.splitlines()[:3000]:
        line = line.strip()
        if line.startswith(("\x60\x60\x60", "~~~")):
            token = line[:3]
            if not fence:
                fence = token
            elif fence == token:
                fence = ""
            continue
        if fence:
            continue
        value = clean_line(line.lstrip("> "))
        norm = normalize(value)
        if (len(value) <= 240 and re.search(r"\b(?:must own (?:a |your )?legal copy of the game|must (?:supply|provide) your own (?:original )?game (?:data|assets|files))\b", norm)
                and not re.search(r"\b(?:example|hypothetical|planned|if this|may|might)\b", norm)):
            return value
    return ""


def root_purpose(readmes):
    """Combine only root READMEs (including translated variants)."""
    root = [(path, text) for path, text in readmes if "/" not in path.strip("/")]
    if not root:
        return "", []
    ordered = sorted(root, key=lambda pair: (pair[0].casefold() not in ("readme.md", "readme"),
                                            pair[0].casefold()))[:4]
    parts, sources = [], []
    for path, raw in ordered:
        value = purpose_text(raw)
        game_context = explicit_original_game_context(raw)
        # Do not introduce a new primary purpose from a late section.
        if game_context and value and game_context not in value:
            value = value[:3250] + "\n\n" + game_context
        if value:
            parts.append(value)
            sources.append(path)
    return "\n\n".join(parts)[:3600], sources


_STOP = set("the and for with from this that your into on vita psvita playstation homebrew app application project port native unofficial version de del la el los las para por con una un en que y do da um uma com pour avec sur les des une et".split())
def tokens(text):
    return [w for w in re.findall(r"[^\W\d_]{3,}", normalize(str(text)[:3000]))
            if w not in _STOP]


def similarity_advice(description, opening, apps, taxonomy):
    """TF-IDF cosine over canonical descriptions; diagnostic only, never a vote."""
    valid = {c["id"] for c in taxonomy}
    query = Counter(tokens(description + "\n" + opening))
    if len(query) < 4:
        return []
    documents = []
    df = Counter()
    for app in apps:
        if app.get("category_id") not in valid:
            continue
        words = Counter(tokens(str(app.get("description") or "") + " " + str(app.get("long_description") or "")))
        if not words:
            continue
        documents.append((app, words))
        df.update(words.keys())
    total = len(documents)
    if not total:
        return []
    def weight(counter):
        return {w: (1 + math.log(n)) * (1 + math.log((total+1)/(df[w]+1)))
                for w, n in counter.items() if df[w]}
    qw = weight(query)
    norm = math.sqrt(sum(v*v for v in qw.values()))
    if not norm:
        return []
    hits = []
    for app, words in documents:
        overlap = qw.keys() & words.keys()
        if len(overlap) < 3:
            continue
        dw = weight(words)
        denominator = norm * math.sqrt(sum(v*v for v in dw.values()))
        score = sum(qw[w]*dw[w] for w in overlap)/denominator
        if score >= .20:
            hits.append({"app_id": app.get("id"), "category_id": app["category_id"],
                         "similarity": round(score, 4), "shared_terms": sorted(overlap)[:8]})
    return sorted(hits, key=lambda hit: (-hit["similarity"], str(hit["app_id"])))[:3]
