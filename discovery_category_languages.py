"""Conservative multilingual purpose evidence, using only canonical category IDs.

No network, external model, language detection, name allowlist or publication
authority. Rules are phrases describing the product, not isolated feature words.
"""
import re
import unicodedata


def normalize(value):
    # Remove Latin accents without corrupting Cyrillic, Japanese or Chinese.
    value = unicodedata.normalize("NFKC", str(value)).casefold()
    return "".join(
        "".join(c for c in unicodedata.normalize("NFD", ch)
                if not unicodedata.combining(c))
        if "LATIN" in unicodedata.name(ch, "") else ch
        for ch in value
    ).replace("_", " ").replace("-", " ").replace("’", "'")


# Only heading labels. A dependency/installation/features section is not purpose.
STOP_HEADING = re.compile(
    r"^(?:caracteristicas|funcionalidades|funciones|requisitos|dependencias|"
    r"instalacion|instalacao|instrucciones|instrucoes|compilacion|compilacao|"
    r"uso|utilizacao|creditos|agradecimientos|agradecimentos|licencia|licenca|"
    r"descargas?|downloads?|capturas(?: de pantalla)?|imagens|"
    r"fonctionnalites|caracteristiques|prerequis|dependances|installation|"
    r"utilisation|compilation|telechargement|captures d'ecran|"
    r"funzionalita|caratteristiche|requisiti|dipendenze|installazione|"
    r"utilizzo|istruzioni|compilazione|scaricamento|"
    r"funktionen|merkmale|voraussetzungen|abhangigkeiten|anleitung|"
    r"verwendung|bedienung|installation|"
    r"функции|возможности|требования|зависимости|установка|использование|"
    r"使い方|インストール|必要条件|動作環境|機能|依存関係|安装|使用方法|依赖|功能|运行要求)"
    r"(?:\b|(?=[：:])|$)"
)

DESCRIPTION_HEADING = (
    r"description|descripcion|descricao|descrizione|beschreibung|описание|概要|説明|简介|介绍"
)

# (canonical category, canonical subcategory or None, strong purpose phrase).
# Match Latin/Cyrillic phrases with word boundaries; CJK phrases have no
# whitespace boundaries. Keep the vocabulary separate from the official taxonomy.
RULES = (
    ("games", None, r"juego (?:homebrew|original|independiente)|jogo (?:homebrew|original|independente)|jeu (?:homebrew|original|independant)|gioco (?:homebrew|originale)|(?:eigenes|originales) spiel|(?:домашняя|оригинальная) игра|original homebrew game"),
    ("games", "platformer", r"juego de plataformas|jogo de plataforma[s]?|jeu de plateforme[s]?|gioco di piattaforme|jump and run|платформер"),
    ("games", "puzzle", r"juego de (?:puzles|rompecabezas)|jogo de quebra cabeca[s]?|jeu de puzzle|gioco di rompicapo|puzzlespiel|игра головоломка"),
    ("games", "racing", r"juego de carreras|jogo de corrida[s]?|jeu de course[s]?|gioco di corse|rennspiel|гоночная игра"),
    ("games", "rpg", r"juego de rol|jogo de (?:interpretacao de papeis|rpg)|jeu de role|gioco di ruolo|rollenspiel|ролевая игра"),
    ("games", "horror", r"juego de terror|jogo de terror|jeu d'horreur|gioco horror|horrorspiel"),
    ("games", "strategy", r"juego de estrategia|jogo de estrategia|jeu de strategie|gioco di strategia|strategiespiel"),
    ("games", "fighting", r"juego de lucha|jogo de luta|jeu de combat|gioco di combattimento|kampfspiel"),
    ("games", "board", r"juego de mesa|jogo de tabuleiro|jeu de societe|gioco da tavolo|brettspiel"),
    ("games", "card", r"juego de cartas|jogo de cartas|jeu de cartes|gioco di carte|kartenspiel"),
    ("games", "rhythm", r"juego de ritmo|jogo de ritmo|jeu de rythme|gioco ritmico|rhythmusspiel"),
    ("games", "visual-novel", r"novela visual|romance visual|roman visuel|visual novel"),
    ("games", "racing", r"formula (?:1|one) inspired racer|original racing game"),
    ("development", "development-tools", r"tool to test various things so you can debug|debugging tool for developers|programming test harness"),
    ("utilities", "launcher", r"flash game launcher|lanzador de juegos flash"),
    ("networking", "messaging", r"bluesky(?: \(at protocol\))? (?:homebrew )?client|(?:homebrew )?client for bluesky"),
    ("system", "account", r"re activate vita dev/testkits|reactivate vita dev/testkits"),
    ("emulators", None, r"emulador (?:de|para)|emulateur (?:de|pour)|emulatore (?:di|per)|emulator fur|эмулятор (?:для|консоли)"),
    ("utilities", "file-manager", r"gestor de archivos|administrador de archivos|gerenciador de arquivos|gestor de ficheiros|gestionnaire de fichiers|gestore di file|dateimanager|файловый менеджер"),
    ("utilities", "save-manager", r"gestor de partidas guardadas|editor de partidas guardadas|gerenciador de saves|gestionnaire de sauvegardes de jeu|gestore dei salvataggi|spielstand(?:manager|editor)|save editor"),
    ("utilities", "calculator", r"calculadora|calculatrice|calcolatrice|taschenrechner|калькулятор"),
    ("utilities", "battery", r"estado de la bateria|salud de la bateria|saude da bateria|etat de la batterie|salute della batteria|akkuzustand"),
    ("utilities", "backup", r"herramienta de copia[s]? de seguridad|ferramenta de backup|outil de sauvegarde|strumento di backup|sicherungsprogramm"),
    ("utilities", "text-editor", r"editor de texto[s]?|editeur de texte|editor di testo|texteditor|текстовый редактор"),
    ("utilities", "notes", r"aplicacion de notas|aplicativo de notas|application de notes|app per appunti|notizprogramm|note taking app"),
    ("utilities", "clock", r"aplicacion de reloj|aplicativo de relogio|application d'horloge|app orologio|alarm clock app"),
    ("utilities", "launcher", r"lanzador de aplicaciones|iniciador de aplicativos|lanceur d'applications|avviatore di applicazioni|anwendungsstarter"),
    ("utilities", None, r"tienda de homebrew|loja de homebrew|boutique de homebrew|negozio di homebrew|homebrew shop"),
    ("utilities", "terminal", r"emulador de terminal|emulateur de terminal|emulatore di terminale|terminal emulator"),
    ("system", "firmware-tools", r"herramienta de firmware|ferramenta de firmware|outil de firmware|strumento per firmware|firmware werkzeug"),
    ("system", "diagnostics", r"diagnostico del sistema|diagnostico do sistema|diagnostic du systeme|diagnostica di sistema|systemdiagnose"),
    ("system", "system-manager", r"gestor del sistema|gerenciador do sistema|gestionnaire du systeme|gestore di sistema|systemverwaltung"),
    ("system", "recovery", r"entorno de recuperacion|menu de recuperacion|ambiente de recuperacao|menu de recuperacao|environnement de recuperation|menu de recuperation|ambiente di ripristino|wiederherstellungsmenu"),
    ("system", "storage", r"gestor de almacenamiento|gerenciador de armazenamento|gestionnaire de stockage|gestore della memoria|speicherverwaltung"),
    ("system", "system-information", r"informacion del sistema|informacoes do sistema|informations systeme|informazioni di sistema|systeminformationen"),
    ("media", "music-player", r"reproductor (?:de musica|de audio)|reprodutor (?:de musica|de audio)|leitor de musica|lecteur (?:de musique|audio)|lettore (?:musicale|audio)|musikplayer|аудиоплеер"),
    ("media", "video-player", r"reproductor de video[s]?|reprodutor de video[s]?|leitor de video|lecteur video|lettore video|videoplayer|видеоплеер|cliente (?:de youtube|de twitch)|client (?:youtube|twitch)"),
    ("media", "image-viewer", r"visor de imagenes|visualizador de imagens|visionneuse d'images|visualizzatore di immagini|bildbetrachter"),
    ("media", "image-editor", r"editor de imagenes|editor de imagens|editeur d'images|editor di immagini|bildbearbeitungsprogramm"),
    ("media", "recorder", r"grabadora de audio|gravador de audio|enregistreur audio|registratore audio|audio recorder"),
    ("media", "converter", r"conversor de (?:audio|video)|convertisseur (?:audio|video)|convertitore (?:audio|video)|media converter"),
    ("networking", "ftp", r"(?:cliente|servidor|serveur|client|server) ftp"),
    ("networking", "messaging", r"cliente de mensajeria|cliente de mensagens|client de messagerie instantanee|client di messaggistica|messaging app|клиент мессенджера"),
    ("networking", "web-browser", r"navegador web|navigateur web|browser web|webbrowser|веб браузер"),
    ("networking", "remote-desktop", r"escritorio remoto|area de trabalho remota|bureau a distance|desktop remoto|удаленный рабочий стол"),
    ("networking", "file-sharing", r"compartir archivos por (?:wifi|red)|compartilhamento de arquivos pela rede|partage de fichiers en reseau|condivisione di file in rete"),
    ("networking", "network-tools", r"prueba de velocidad de (?:red|internet)|teste de velocidade de (?:rede|internet)|test de debit|test di velocita di rete|netzwerkdiagnose"),
    ("networking", "client", r"cliente (?:ssh|vpn)|client (?:ssh|vpn)|ssh klient|vpn klient"),
    ("networking", "server", r"servidor (?:ssh|http)|serveur (?:ssh|http)|server (?:ssh|http)"),
    ("plugins", "input", r"plugin (?:de|para) (?:controles|botones|botoes|comandos)|plugin pour les commandes|plugin per i controlli|controller plugin"),
    ("plugins", "performance", r"plugin de (?:rendimiento|desempenho|performance)|plugin de performance|plugin per le prestazioni"),
    ("plugins", None, r"plugin (?:del kernel|de kernel|do kernel|du noyau|del nucleo|taihen)|kernel erweiterung|плагин ядра"),
    ("customization", "themes", r"gestor de temas|gerenciador de temas|gestionnaire de themes|gestore di temi|theme manager"),
    ("customization", "wallpapers", r"gestor de fondos de pantalla|gerenciador de papeis de parede|gestionnaire de fonds d'ecran|gestore di sfondi|wallpaper manager"),
    ("customization", "fonts", r"gestor de fuentes|gerenciador de fontes|gestionnaire de polices|gestore di font|schriftartenmanager|font manager"),
    ("customization", "bubbles", r"gestor de burbujas|gerenciador de bolhas|gestionnaire de bulles|bubble manager"),
    ("customization", "boot-animation", r"animacion de arranque|animacao de inicializacao|animation de demarrage|animazione di avvio|boot animation"),
    ("modding", "translation", r"parche de traduccion|patch de traducao|patch de traduction|patch di traduzione|ubersetzungspatch|патч перевода"),
    ("modding", "textures", r"paquete de texturas|pacote de texturas|pack de textures|pacchetto di texture|texturpaket"),
    ("modding", "game-patches", r"parche para el juego|patch para o jogo|patch pour le jeu|patch per il gioco|game patch"),
    ("modding", "mods", r"modificacion del juego|modificacao do jogo|modification du jeu|modifica del gioco|game modification"),
    ("development", "libraries", r"biblioteca de desarrollo|biblioteca de programacao|bibliotheque de developpement|libreria di sviluppo|entwicklungsbibliothek"),
    ("development", "development-tools", r"herramienta de desarrollo|ferramenta de desenvolvimento|outil de developpement|strumento di sviluppo|entwicklungswerkzeug"),
    ("development", "compiler", r"compilador (?:de|para)|compilateur (?:de|pour)|compilatore (?:di|per)|compiler fur"),
    ("development", "debugging", r"depurador (?:de|para)|depurateur (?:de|pour)|debugger per|debugger fur"),
    ("development", "game-engine", r"motor de juegos|motor de jogos|moteur de jeu[x]?|motore di gioco|spielengine|игровой движок"),
    ("development", "sdk", r"kit de desarrollo de software|kit de desenvolvimento de software|kit de developpement logiciel|kit di sviluppo software"),
    ("demos", "tech-demo", r"demo tecnica|demostracion tecnica|demonstracao tecnica|demonstration technique|demo technologique|technische demo|техническая демонстрация"),
    ("demos", "proof-of-concept", r"prueba de concepto|prova de conceito|preuve de concept|prova di concetto|machbarkeitsnachweis"),
    ("demos", "graphics-demo", r"demo grafica|demostracion grafica|demonstracao grafica|demo graphique|grafikdemo|демонстрация графики"),
    ("demos", "benchmark", r"prueba de rendimiento|teste de desempenho|test de performance|test delle prestazioni|leistungstest|performance benchmark"),
    ("demos", "physics-demo", r"demostracion de fisica|demonstracao de fisica|demonstration de physique|physics demo"),
    ("education", "learning", r"aplicacion educativa|aplicativo educacional|application educative|app educativa|lernprogramm|образовательное приложение|educational application"),
    ("education", "mathematics", r"aprender matematicas|aprender matematica|apprendre les mathematiques|imparare la matematica|mathematik lernen|math practice app"),
    ("education", "language", r"aprender idiomas|aprender linguas|apprendre les langues|imparare le lingue|sprachen lernen|language learning app"),
    ("education", "programming", r"aprender a programar|apprendre a programmer|imparare a programmare|programmieren lernen|learn to code app"),
    ("education", "encyclopedia", r"enciclopedia interactiva|encyclopedie interactive|enciclopedia interattiva|interaktive enzyklopadie|offline encyclopedia"),
    ("accessibility", "visual", r"lector de pantalla|leitor de tela|lecteur d'ecran|lettore di schermo|bildschirmleser|экранный диктор|screen reader"),
    ("accessibility", "assistive-tools", r"herramienta de accesibilidad|ferramenta de acessibilidade|outil d'accessibilite|strumento di accessibilita|barrierefreiheit werkzeug|assistive technology"),
    ("accessibility", "controls", r"control adaptado para discapacidad|controles adaptados para pessoas com deficiencia|commandes adaptees au handicap|adaptive controls for disabled"),
    ("preservation", "preservation-tools", r"herramienta de preservacion|ferramenta de preservacao|outil de preservation|strumento di conservazione|software preservation tool"),
    ("preservation", "archival", r"archivo historico de software|arquivo historico de software|archive historique de logiciels|archivio storico del software|historisches softwarearchiv|historical software archive"),
    ("preservation", "restoration", r"restauracion de software historico|restauracao de software historico|restauration de logiciels historiques|historical software restoration"),
)
CJK = (
    ("emulators", None, r"エミュレータ|游戏模拟器|游戏机模拟器"),
    ("utilities", "file-manager", r"ファイルマネージャー|文件管理器"),
    ("utilities", "calculator", r"電卓アプリ|计算器应用"),
    ("media", "music-player", r"音楽プレーヤー|音乐播放器|网易云播放器|网易云音乐播放器"),
    ("media", "video-player", r"動画プレーヤー|视频播放器"),
    ("networking", "web-browser", r"ウェブブラウザ|网页浏览器"),
    ("system", "diagnostics", r"システム診断ツール|系统诊断工具"),
    ("education", "learning", r"学習用アプリ|教育应用"),
    ("accessibility", "visual", r"スクリーンリーダー|屏幕阅读器"),
    ("development", "development-tools", r"開発ツール|开发工具"),
)
COMPILED = tuple((cid, sid, re.compile(r"\b(?:" + pattern + r")\b"))
                 for cid, sid, pattern in RULES) + tuple(
                     (cid, sid, re.compile(pattern)) for cid, sid, pattern in CJK)

# A port direction AND explicit game subject are needed. No name-based approval.
PORT_CLAIM = re.compile(
    r"\b(?:port|portage|porting|adaptacion|adaptacao|adaptation|conversion|portierung)\s+"
    r"(?:nativ[oa]?\s+)?(?:de|del|do|du|di|des|von|of)\s+"
    r"(?:un |una |um |une |einem |the |el |o |le |il )?"
    r"(?:juego|videojuego|jogo|jeu|gioco|spiel|game)\b"
    r"[^.\n]{0,160}\b(?:para|pour|per|fur|for|to)\s+(?:la |a |the )?(?:ps\s*vita|playstation vita)\b"
    r"|\b(?:port|portage|porting|adaptacion|adaptacao|portierung)\s+"
    r"(?:para|pour|per|fur|for)\s+(?:ps\s*vita|playstation vita)\s+"
    r"(?:de|del|do|du|di|von|of)\s+(?:un |um |une |einem |the )?"
    r"(?:juego|videojuego|jogo|jeu|gioco|spiel|game)\b"
)
PORT_GENRES = {
    "rpg": r"\b(?:rpg|jrpg|juego de rol|jogo de rpg|jeu de role|gioco di ruolo|rollenspiel)\b",
    "racing": r"\b(?:racing game|juego de carreras|jogo de corrida[s]?|jeu de course[s]?|gioco di corse|rennspiel)\b",
    "platformer": r"\b(?:platformer|juego de plataformas|jogo de plataforma[s]?|jeu de plateforme[s]?|jump and run)\b",
    "puzzle": r"\b(?:puzzle game|juego de rompecabezas|jogo de quebra cabeca[s]?|jeu de puzzle)\b",
    "strategy": r"\b(?:strategy game|juego de estrategia|jogo de estrategia|jeu de strategie|gioco di strategia)\b",
    "fps": r"\b(?:first person shooter|disparos en primera persona|tiro em primeira pessoa|tir a la premiere personne)\b",
    "action": r"\b(?:action game|juego de accion|jogo de acao|jeu d'action|gioco d'azione)\b",
    "adventure": r"\b(?:adventure game|juego de aventuras|jogo de aventura|jeu d'aventure)\b",
}
NEGATIVE = re.compile(r"\b(?:no es|no soy|no incluye|no requiere|nao e|nao inclui|nao requer|n'est pas|ne contient pas|non e|nicht|kein(?:e|en)?|не является|not an?|does not)\b")
DEPENDENCY = re.compile(r"\b(?:requiere|requieren|necesita|requer|precisa|necessita|necessario|necessite|requiert|richiede|benotigt|erfordert|requires?|depends on|install|instala|installe|installare)\b")
SECONDARY = re.compile(r"\s+(?:con soporte para|com suporte para|avec prise en charge|avec support|mit unterstutzung|with support for|including|includes|incluye|inclui|features?|funcionalidades)\b")
OTHER_SUBJECT = re.compile(r"\b(?:editor|gestor|gerenciador|gestionnaire|gestore|emulador|emulateur|emulatore|emulator|launcher|plugin|parche|patch|biblioteca|bibliotheque|libreria|file manager|save manager|utility|herramienta|ferramenta|outil|strumento)\b")


def purpose_segments(description, opening):
    """Bounded purpose clauses; reject negative/dependency claims and features."""
    for source, raw in (("localized_metadata", description), ("localized_readme", opening)):
        for part in re.split(r"[\n.!?。！？;]+", normalize(raw)[:1800]):
            part = SECONDARY.split(part, maxsplit=1)[0].strip()
            if (not part or NEGATIVE.search(part) or DEPENDENCY.search(part)
                    or re.search(r"不是|不包含|需要安装|依赖于|ではない|ではありません|必要です|が必要", part)):
                continue
            yield source, part


def corroborated_named_vita_game_port(description, opening, project_type, taxonomy, primary):
    """Prefer a named Vita game's stated purpose over build dependencies."""
    if project_type != "homebrew" or primary["state"] not in {"missing", "ambiguous", "suggested"}:
        return None
    if primary["state"] == "suggested" and primary["category_id"] not in {"ports", "games"}:
        return None
    allowed = next(({sub["id"] for sub in item["subcategories"]}
                    for item in taxonomy if item["id"] == "ports"), None)
    if allowed is None:
        return None

    auxiliary = r"(?:emulators?|plugins?|loaders?|launchers?|drivers?|compilers?|editors?|tools?|utils?|utility|utilities|libraries|library|frameworks?|sdks?|engines?|patchers?|mod managers?)"
    vita = r"(?:ps\s*vita|playstation vita)"
    # Ignore tentative claims and links/features; the assertion must describe
    # the release itself, not a separate patch, launcher, or host application.
    tentative = r"\b(?:not|never|planned|planning|future|will|would|could|might|may|unofficial concept|mockup)\b"
    identity = re.compile(rf"^(?:this(?: project| repository)? (?:is|contains) |it is )?(?:an? )?{auxiliary}\b|"
                          rf"\b(?:is|provides) (?:an? )?(?:[a-z]+ ){{0,2}}{auxiliary} (?:for|to|that)\b")
    clauses = [(source, re.sub(r"[\x60*_]", "", clause).strip())
               for source, clause in purpose_segments(description, opening)]
    if any(identity.search(clause) for _, clause in clauses):
        return None
    # Only resolve a conflicting category when its actual evidence is a
    # dependency token rather than an affirmative plugin or tool purpose.
    for cid in set(primary["scores"]) - {"ports", "games"}:
        evidence = primary["evidence"].get(cid, [])
        if cid not in {"plugins", "development"} or not evidence:
            return None
        if any(not re.fullmatch(r"suprx|skprx|compiler|sdk|toolchain",
                               normalize(hit.get("match", "")).strip()) for hit in evidence):
            return None

    declarations = (
        rf"^(?:this (?:is|repo contains) |it is )?(?:an? )?(?:native )?port of (?:the game )?(?P<title>[^.\n]{{2,90}}?)\s+(?:(?:for|to|on) (?:the )?)?{vita}\b",
        rf"^(?P<title>[^.\n]{{2,90}}?)\s+(?:for (?:the )?)?{vita}\s+(?:game )?port(?:$|\s+(?:based|built|with|using)\b)",
    )
    for source, clause in clauses:
        if re.search(tentative, clause):
            continue
        claim = next((m for pattern in declarations if (m := re.search(pattern, clause))), None)
        if not claim:
            continue
        title = claim["title"].strip(" :")
        if not title or re.search(rf"\b{auxiliary}\b|\b(?:for|using|with|other|project)\b", title):
            continue
        game = next(((src, part) for src, part in clauses
                     if re.match(rf"^{re.escape(title)}\s+is (?:an? )?(?:[\w]+ ){{0,12}}game\b", part)
                     and not re.search(tentative, part)), None)
        # Same affirmative port clause may explicitly refer to the original
        # game's decompilation instead of spelling out "<title> is a game".
        if not game and re.search(r"\bdecompil\w*\b.{0,100}\b(?:original |the )?game\b", clause):
            game = (source, clause)
        if not game:
            continue
        genres = {sid for sid, pattern in PORT_GENRES.items() if re.search(pattern, game[1])}
        if re.search(r"\bblock stacking game\b", game[1]):
            genres.add("puzzle")
        if re.search(r"\bhorror(?: adventure)? game\b", game[1]):
            genres.add("horror")
        return {"state": "suggested", "category_id": "ports",
                "subcategory_ids": sorted(genres & allowed),
                "scores": {"ports": 16},
                "evidence": {"ports": [{"match": claim.group(), "source": source},
                                       {"match": game[1][:240], "source": game[0]}]},
                "classification_source": "v24_named_vita_game_port"}
    return None


def propose(description, opening, project_type, taxonomy):
    if project_type not in {"homebrew", "plugin", "patch"}:
        return {}
    allowed = {c["id"]: {s["id"] for s in c.get("subcategories", [])}
               for c in taxonomy if isinstance(c, dict) and "id" in c}
    matches, subs = {}, {}
    for source, part in purpose_segments(description, opening):
        port = PORT_CLAIM.search(part) if project_type == "homebrew" and not OTHER_SUBJECT.search(part) else None
        if port and "ports" in allowed:
            matches.setdefault("ports", []).append({"match": port.group(), "source": source})
            subs.setdefault("ports", set()).update(sid for sid, pattern in PORT_GENRES.items()
                                                  if re.search(pattern, part))
        for cid, sid, pattern in COMPILED:
            if cid not in allowed or (port and cid == "games"):
                continue
            if project_type == "plugin" and cid != "plugins":
                continue
            if project_type == "patch" and cid != "modding":
                continue
            # A terminal emulator is a utility, not a console emulator.
            if cid == "emulators" and re.search(r"\b(?:emulador de terminal|emulateur de terminal|emulatore di terminale)\b", part):
                continue
            hit = pattern.search(part)
            if (hit and cid == "games" and
                    re.search(r"\b(?:juego|jogo|jeu|gioco) original\b", hit.group()) and
                    not re.match(r"^" + _PREFIX + r"(?:juego|jogo|jeu|gioco) original\b", part)):
                continue
            if hit:
                matches.setdefault(cid, []).append({"match": hit.group(), "source": source})
                if sid:
                    subs.setdefault(cid, set()).add(sid)
    return {cid: {"evidence": evidence, "subcategory_ids": sorted(subs.get(cid, set()) & allowed[cid])[:5]}
            for cid, evidence in matches.items()}


def foreign_target(description, opening):
    """Explicit Vita-to-desktop direction in localized prose, not platform lists."""
    pattern = (
        r"\b(?:port|portage|adaptacion|adaptacao|adaptation|portierung|conversion)\s+"
        r"(?:de|del|do|du|di|von)\s+(?:un |um |une |el |le |la |il )?"
        r"(?:[^.\n]{0,60}\s+)?(?:ps\s*vita|playstation vita)\s+"
        r"(?:a|para|vers|pour|per|nach|fur)\s+"
        r"(?:el |o |le |il )?(?:pc|windows|linux|macos|desktop|ordenador|computador)\b"
    )
    return any(re.search(pattern, part) for _, part in purpose_segments(description, opening))


# Strong product identity is distinct from mentions of original game assets.
# Only a leading directional declaration can trigger this override. The game
# subject must have its own corroboration; a platform/name alone is insufficient.
_VITA = r"(?:ps\s*vita|playstation vita)"
_PORT = r"(?:port|portage|porting|adaptacion|adaptacao|adaptation|portierung|conversion)"
_NATIVE = r"(?:native|nativ[oa]|natif|native|nativa|inofficial|unofficial|no oficial)"
_PREFIX = r"(?:(?:this is|it is|es|este es|se trata de|c'est|e um|e uma|si tratta di)\s+)?(?:(?:an?|the|un|una|um|uma|une|le|il|ein|eine)\s+)?(?:" + _NATIVE + r"\s+){0,2}"
_DECLARATION = re.compile(
    r"^" + _PREFIX + r"(?:(?:" + _VITA + r"|vita)\s+" + _PORT + r"\s+(?:of|de|del|do|du|di|von)\s+"
    r"|"+ _PORT + r"(?:\s+" + _NATIVE + r")?\s+(?:de|del|do|du|di|von|of)\s+)"
    r"(?P<subject>[^,;.!?\n]{2,150})"
)
_DIRECTION = re.compile(r"\b(?:para|pour|per|fur|for|to|sur)\s+(?:la |a |the )?" + _VITA + r"\b")
_VITA_PREFIX = re.compile(r"\b(?:vita|ps\s*vita|playstation vita)\s+" + _PORT + r"\b")
_AUXILIARY = re.compile(
    r"\b(?:save editor|level editor|asset builder|asset extractor|data extractor|"
    r"file manager|music player|video player|web browser|emulator|emulador|emulateur|"
    r"emulatore|editor|gestor|gerenciador|gestionnaire|gestore|launcher|"
    r"plugin|patch|parche|texture pack|paquete de texturas|biblioteca|library|"
    r"sdk|compiler|debugger|utility|herramienta|ferramenta|outil|strumento|"
    r"mod manager|companion|tool|extractor|instalador|installer|servidor|server|client|cliente)\b"
)
_GAME_CONTEXT = re.compile(
    r"\b(?:rogue\s*like|rogue\s*lite|jrpg|arpg|rpg|videojuego|video game|"
    r"gameplay|jugabilidad|jogabilidade|jouabilite|giocabilita|"
    r"(?:original|commercial|pc|android|ios|windows|steam) game (?:data|assets|files)|"
    r"(?:data|assets|files) (?:of|from) (?:the |your )?original game|"
    r"(?:datos|archivos|recursos) (?:de interfaz )?(?:del|de tu|do|du|di) (?:juego|jogo|jeu|gioco) original|"
    r"(?:datos|archivos) (?:del|de tu) (?:juego|copia de steam)|"
    r"(?:original game|juego original|jogo original|jeu original|gioco originale) (?:data|files|assets)|"
    r"(?:game's|game s) (?:original |ui )?(?:data|assets|files)|"
    r"in game (?:guide|menus|combat)|"
    r"(?:juego|jogo|jeu|gioco|game) (?:de rol|de estrategia|de plataformas|de carreras|de accion|de rpg|de role|di ruolo))\b"
)
# Reviewed title/engine evidence corroborates only an explicit port declaration
# in source prose. This is not a repo allowlist or publication approval.
_REVIEWED_ENGINE = re.compile(r"\bopenyamm\b")
_REVIEWED_GAME = re.compile(r"\bmight and magic (?:vi|vii|viii)\b")
_ORIGINAL_REFERENCE = re.compile(
    r"\b(?:(?:del|do|du|di|of the|from the) (?:juego|jogo|jeu|gioco|game) original|"
    r"(?:the )?original game(?:'s)? (?:data|assets|files)|"
    r"(?:datos|archivos|recursos) (?:de interfaz )?del juego original)\b"
)


def _clean_prose(raw):
    # Keep text of Markdown links, not target URLs or code. Remove parenthetical
    # implementation disclaimers without losing the affirmative port clause.
    raw = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(raw)[:3600])
    raw = re.sub(r"\([^()\n]{0,220}\)", " ", raw)
    return normalize(re.sub(r"[\x60*#]", "", raw))


# Require concrete playable-race evidence. A title or a single reference
# to a track, patch or menu is not enough to identify the product's genre.
_RACE_ACTIVITY = re.compile(
    r"\b(?:races? (?:run|start|play)|race (?:against|on)|compete (?:against|in races)|"
    r"drive (?:against|on)|(?:solo|multiplayer|championship|time trial) races)\b"
)
_RACE_FEATURE = re.compile(
    r"\b(?:in[ -]race (?:menus?|hud)|lap (?:times?|counter)|race (?:modes?|opponents)|"
    r"(?:race|racing) (?:tracks?|circuits?)|starting grid|championship mode)\b"
)
_SPECULATIVE_PORT = re.compile(
    r"\b(?:not|never|may|might|could|would|planned|planning|proposed|future|will)\b"
)



def statically_recompiled_vita_game(description, opening, release_intro, project_type, taxonomy, primary):
    """Recognize a native single-game Vita port, even in a platform list.

    A negated emulator is an implementation detail, never a product claim
    on its own. Require the named port, game context, and recompilation.
    """
    if (project_type != "homebrew"
            or primary["state"] not in {"missing", "ambiguous", "suggested"}
            or primary.get("category_id") not in {"", "emulators", "games", "ports"}):
        return None
    allowed = next(({sub["id"] for sub in row.get("subcategories", [])}
                    for row in taxonomy if row.get("id") == "ports"), None)
    if allowed is None:
        return None

    sources = [("primary_metadata", _clean_prose(description)),
               ("primary_readme", _clean_prose(opening))]
    clauses = [(source, part.strip())
               for source, raw in sources
               for part in re.split(r"[\n!?;]+|(?<!\d)\.|\.(?!\d)", raw)
               if part.strip()]
    # Treat a true emulator/frontend, a tool, or a multi-game runtime as a
    # conflicting product. Neither a README heading nor a sample game can
    # disguise an affirmative emulator claim.
    actual_emulator = re.compile(
        r"\b(?:is|provides|includes) (?:an? )?(?:[\w]+ ){0,2}(?:emulator|emulation core)\b|"
        r"\b(?:emulator|emulation core) (?:for|that|supporting)\b|"
        r"\b(?:multi system|multi console|general purpose) (?:emulator|runtime|recompiler)\b|"
        r"\b(?:run|runs|play|plays|load|loads) (?:any|multiple|a library of) (?:compatible |supported )?(?:games|roms|titles)\b")
    negated_emulator = re.compile(r"\b(?:no|not|without) (?:an? )?(?:emulator|emulation)\b")
    if any(re.match(r"^" + _PREFIX + _AUXILIARY.pattern, part)
           or actual_emulator.search(negated_emulator.sub("", part))
           for _, part in clauses):
        return None
    combined = normalize(description + "\n" + opening)[:5400]
    technique = re.search(r"\b(?:static recompilation|static recompiler|statically recompiled|"
                          r"recompiled (?:game )?port)\b", combined)
    game = re.search(r"\b(?:the game (?:program|executable)|original game (?:files|data)|"
                     r"own (?:copy of the )?game|bring your own game|video game)\b", combined)
    release = _clean_prose(release_intro)
    rom_ownership = re.search(r"\b(?:bring your own rom|supply your own (?:legal |legally obtained )?"
                              r"[^.!?\n]{1,120}\bdump)\b", release)
    if not game and rom_ownership and _GAME_CONTEXT.search(combined):
        game = rom_ownership
    no_emulator = negated_emulator.search(combined)
    if not (technique and game and no_emulator):
        return None

    vita = r"(?:ps\s*vita|playstation vita)"
    other = r"(?:playstation [1-5]|ps[1-5]|windows|linux|macos|android|ios|pc|switch|dreamcast)"
    # Match a Vita destination in the port claim itself, not in a
    # different clause about a companion app or an upstream version.
    direction = re.compile(rf"\b(?:for|to|on)\s+(?:the\s+)?"
                           rf"(?:(?:{other})[\s,/&]+(?:and\s+)?){{0,4}}{vita}\b")
    native_target = re.compile(r"^(?:play|plays|run|runs) natively " + direction.pattern)
    after_port = re.compile(
        r"^(?:(?:this(?: project)?|it) is )?(?:an? )?native[ ,]+"
        r"(?:(?:cross platform[ ,]+)?recompiled )?(?:game )?port of "
        r"(?P<title>[^\n]{2,128}?)(?=\s+(?:with|for|to|on)|,|$)")
    before_port = re.compile(
        r"^(?P<title>[^\n]{2,128}?)\s+native (?:game )?port\s+(?=(?:for|to|on)\s)")
    for index, (source, part) in enumerate(clauses):
        declaration = after_port.match(part) or before_port.match(part)
        destination = direction.search(part)
        # Some native recompilations declare the single game, then state the
        # supported platform list in the next sentence of the same source.
        # A separate companion app, example or release-only Vita mention
        # must never be enough to join those two claims.
        if declaration and not destination and after_port.match(part) and re.search(r"\brecompiled (?:game )?port of\b", part):
            for next_source, next_part in clauses[index + 1:index + 2]:
                if next_source == source and not _SPECULATIVE_PORT.search(next_part):
                    destination = native_target.match(next_part)
        if (not declaration or not destination or _SPECULATIVE_PORT.search(part)
                or _AUXILIARY.search(declaration["title"])):
            continue
        genres = {sid for sid, pattern in PORT_GENRES.items()
                  if any(re.search(pattern, words) for _, words in purpose_segments(description, opening))}
        # Supplement the direct game claim only with concrete gameplay in
        # the matching release or developer README. A title alone never
        # determines the genre.
        race_text = "\n".join(text for text in re.split(r"[\n.!?;]+",
                                   _clean_prose(opening) + "\n" + _clean_prose(release_intro))
                              if not _SPECULATIVE_PORT.search(text))
        race = _RACE_ACTIVITY.search(race_text)
        racing_feature = _RACE_FEATURE.search(race_text)
        # "The race runs ..."; capture another mechanic, not just a menu.
        race = race or re.search(r"\b(?:the race runs|(?:lan|online|local) races)\b", race_text)
        racing_feature = racing_feature or re.search(r"\b(?:analog steering|d pad steering|steering wheels|lap records)\b", race_text)
        if race and racing_feature:
            genres.add("racing")
        return {"state": "suggested", "category_id": "ports",
                "subcategory_ids": sorted(genres & allowed)[:5],
                "scores": {"ports": 17},
                "evidence": {"ports": [{"match": (declaration.group() + " … " + destination.group()).strip(), "source": source},
                                       {"match": technique.group(), "source": "native_game_implementation"},
                                       {"match": game.group(), "source": "independent_game_context"}]},
                "classification_source": "v25_statically_recompiled_vita_game"}
    return None



def original_vita_arcade_game(description, opening, release_intro, project_type, taxonomy, primary):
    """Recognize racing and brick-breaker games from their own mechanics."""
    if (project_type != "homebrew" or primary["state"] not in {"missing", "suggested"}
            or primary.get("category_id") not in {"", "games"}
            or any(cid != "games" and score >= 5 for cid, score in primary["scores"].items())):
        return None
    allowed = next(({s["id"] for s in row.get("subcategories", [])}
                    for row in taxonomy if row["id"] == "games"), set())
    if not allowed:
        return None
    prose = "\n".join(_clean_prose(v) for v in (description, opening, release_intro))
    vita = re.search(r"\b(?:ps\s*vita|playstation vita|vita users)\b|\bbuild[ -]vita/[^\s]+\.vpk\b", prose)
    if not vita:
        return None
    segments = []
    port_or_auxiliary = re.compile(r"^" + _PREFIX + _AUXILIARY.pattern
                                   + r"|\b(?:port(?:ed)?|remake|reimplementation) of\b")
    for source, part in purpose_segments(description, opening):
        # From "inspired by" onward names and comparisons do not describe
        # the game being classified.
        part = re.split(r",?\s+(?:inspired by|in the spirit of|similar to|based on|with support for)\b", part, 1)[0]
        if port_or_auxiliary.search(part):
            return None
        if not _SPECULATIVE_PORT.search(part):
            segments.append((source, part))

    patterns = [
        ("racing", r"\bracing game\b",
         (r"\b(?:steer(?:ing)?|accelerat\w*|brak\w*)\b", r"\b(?:tracks?|laps?|starting grid)\b")),
        ("arcade", r"\b(?:brick break(?:er|ing)|bat and ball|paddle and ball) (?:skill |arcade )?game\b",
         (r"\b(?:bat|paddle|ball)\b[^.!?\n]{0,80}\b(?:move\w*|hits?|bounces?|inertia|friction|physics)\b|"
          r"\b(?:force based physics|brick broken)\b", r"\b(?:[0-9]+ levels?|level sets?|bricks?|high score)\b")),
    ]
    hits = []
    for sub, product, mechanics in patterns:
        for src, clause in segments:
            claim = re.match(r"^" + _PREFIX + r"(?:[a-z]+ ){0,5}?" + product, clause)
            if not claim or sub not in allowed:
                continue
            gameplay = []
            for pattern in mechanics:
                found = re.search(pattern, prose)
                if found:
                    gameplay.append({"match": found.group(), "source": "gameplay_mechanic"})
            if len(gameplay) == len(mechanics):
                hits.append((sub, [{"match": claim.group(), "source": src}, *gameplay]))
                break
    if len(hits) != 1:
        return None
    sub, ev = hits[0]
    return {"state": "suggested", "category_id": "games",
            "subcategory_ids": [sub] + [x for x in primary.get("subcategory_ids", []) if x in allowed and x not in {sub, "other"}],
            "scores": {"games": 16}, "evidence": {"games": ev},
            "classification_source": "v26_original_game_mechanics"}

def strong_game_port(description, opening, project_type, taxonomy):
    if project_type != "homebrew":
        return None
    allowed = next(({s["id"] for s in row.get("subcategories", [])}
                    for row in taxonomy if row.get("id") == "ports"), None)
    if allowed is None:
        return None
    sources = [("primary_metadata", _clean_prose(description)),
               ("primary_readme", _clean_prose(opening))]
    combined = "\n".join(raw for _, raw in sources)
    # Do not infer a port from a companion product's description plus an
    # upstream game's README. A leading auxiliary purpose vetoes the override.
    for _, raw in sources:
        first = next((p.strip() for p in re.split(r"[\n.!?;]+", raw)
                      if p.strip()), "")
        if re.match(r"^" + _PREFIX + _AUXILIARY.pattern, first):
            return None
    claims = []
    affirmative_racing_claim = False
    for source, raw in sources:
        for clause in re.split(r"[\n.!?;]+", raw):
            clause = clause.strip()
            # Also accept a short product-name prefix, but never "editor for
            # a port": the post-colon text must itself be a declaration.
            options = [clause]
            named = re.match(r"^([^:,.!?]{1,70}?)\s+(?:is|es|e|est)\s+(.+)$", clause)
            if named and not _AUXILIARY.search(named.group(1)):
                options.append(named.group(2))
            if ":" in clause:
                label, rest = clause.split(":", 1)
                if len(label) <= 80 and not _AUXILIARY.search(label):
                    options.append(rest.strip())
            for part in options:
                if NEGATIVE.search(part) or DEPENDENCY.search(part):
                    continue
                hit = _DECLARATION.search(part)
                if not hit or _AUXILIARY.search(hit.group("subject")):
                    continue
                if _DIRECTION.search(hit.group()) or _VITA_PREFIX.search(hit.group()):
                    claims.append((source, hit.group(), hit.group("subject")))
                    affirmative_racing_claim |= not bool(_SPECULATIVE_PORT.search(clause))
    if not claims:
        return None
    affirmative = "\n".join(part for part in re.split(r"[\n.!?;]+", combined)
                            if not NEGATIVE.search(part))
    context = _GAME_CONTEXT.search(affirmative)
    reviewed = _REVIEWED_ENGINE.search(combined) and _REVIEWED_GAME.search(combined)
    race_lines = "\n".join(part for part in re.split(r"[\n.!?;]+", combined)
                           if not _SPECULATIVE_PORT.search(part))
    race_activity = _RACE_ACTIVITY.search(race_lines)
    race_feature = _RACE_FEATURE.search(race_lines)
    racing = bool(affirmative_racing_claim and "racing" in allowed and race_activity and race_feature)
    if not context and not reviewed and not racing:
        return None
    # An explicit separate tool/emulator declaration remains a conflict, not
    # a reason to reinterpret that product as a game.
    for _, raw in sources:
        for clause in re.split(r"[\n.!?;]+", raw):
            if re.match(r"^" + _PREFIX + _AUXILIARY.pattern, clause.strip()):
                return None
    genres = {sid for sid, pattern in PORT_GENRES.items()
              if any(re.search(pattern, part) for _, part in purpose_segments(description, opening))}
    if reviewed:
        genres.add("rpg")
    evidence = [{"match": match, "source": source} for source, match, _ in claims[:4]]
    if context or reviewed:
        evidence.append({"match": context.group() if context else "OpenYAMM + Might and Magic VI/VII/VIII",
                         "source": "independent_game_context"})
    result = {"state": "suggested", "category_id": "ports",
              "subcategory_ids": sorted(genres & allowed)[:5],
              "scores": {"ports": 15}, "evidence": {"ports": evidence}}
    if racing:
        result["subcategory_ids"] = ["racing"] + [sid for sid in result["subcategory_ids"] if sid != "racing"][:4]
        result["classification_source"] = "v23_directional_racing_port"
        evidence.extend({"match": hit.group(), "source": "playable_race_evidence"}
                        for hit in (race_activity, race_feature))
    return result


# Reviewed subjects from developer introductions, not repository names.
# Genres are always checked against the current canonical taxonomy.
_REVIEWED_SUBJECTS = (
    (r"temple run", "platformer"),
    (r"the sims 3", "simulation"),
    (r"the sims medieval", "simulation"),
    (r"rayman fiesta run", "platformer"),
    (r"real racing hd", "racing"),
    (r"(?:pro evolution soccer 2011|pes 2011)", "sports"),
    (r"nba jam(?: hd)?", "sports"),
    (r"stepmania(?: 5)?", "rhythm"),
    (r"marvel vs\.? capcom 2", "fighting"),
    (r"resident evil(?: 1| 4| code veronica)?", "horror"),
    (r"wonderful everyday(?: down the rabbit hole)?", "visual-novel"),
    (r"costume quest", "rpg"),
    (r"(?:openrct2|rollercoaster tycoon 2)", "simulation"),
    (r"gt racing\s*:?\s*(?:motor academy hd|hyundai edition)", "racing"),
    (r"real soccer (?:2009|2010)", "sports"),
    (r"shrek kart", "racing"),
    (r"hero of sparta ii", "action"),
    (r"(?:tom clancy[\x27s ]+)?hawx", "simulation"),
    (r"(?:the )?chronicles of inotia\s*:?\s*legend of feanor", "rpg"),
    (r"(?:mushihimesama|bug princess)", "shooter"),
    (r"raptor\s*:?\s*call of the shadows", "shooter"),
)
_REVIEWED_PREFIX = re.compile(
    r"^" + _PREFIX + r"(?:(?:android|ios|windows|pc|linux|psp)\s+to\s+"
    + _VITA + r"\s+(?:wrapper\s+)?port\s+of\s+|"
    + r"(?:unofficial\s+)?(?:vita|ps\s*vita|playstation vita)\s+(?:wrapper\s+)?port\s+of\s+|"
    + r"(?:native\s+)?port\s+of\s+)"
    + r"(?:(?:the\s+)?(?:android|ios)\s+version\s+of\s+|(?:android|ios)\s+)?(?:ubisoft\s+|gameloft(?:\x27s)?\s+)?"
)

def reviewed_subject_port(description, opening, kind, taxonomy):
    if kind != "homebrew":
        return None
    allowed = next(({s["id"] for s in row.get("subcategories", [])}
                    for row in taxonomy if row.get("id") == "ports"), None)
    if allowed is None:
        return None
    for source, raw in (("primary_metadata", description), ("primary_readme", opening)):
        clean = _clean_prose(raw)
        clean = re.sub(r"\bh\s*\.\s*a\s*\.\s*w\s*\.\s*x\b", "hawx", clean)
        clean = re.sub(r"\b(unofficial|native)\s*,\s*(?=native|unofficial)", r"\1 ", clean)
        for part in re.split(r"[\n.!?;]+", clean):
            part = part.strip()
            if NEGATIVE.search(part) or DEPENDENCY.search(part) or _AUXILIARY.search(part):
                continue
            named = re.match(r"^([^:,.!?]{1,70}?)\s+(?:is|es|e|est)\s+(.+)$", part)
            if named and not _AUXILIARY.search(named.group(1)):
                part = named.group(2)
            prefix = _REVIEWED_PREFIX.match(part)
            if not prefix or not re.search(r"\b(?:vita|ps\s*vita|playstation vita)\b", part):
                continue
            subject = part[prefix.end():]
            for pattern, genre in _REVIEWED_SUBJECTS:
                hit = re.match(pattern + r"\b", subject)
                if hit:
                    return {"state": "suggested", "category_id": "ports",
                            "subcategory_ids": [genre] if genre in allowed else [],
                            "scores": {"ports": 15},
                            "evidence": {"ports": [{"match": prefix.group()+hit.group(), "source": source},
                                                   {"match": hit.group(), "source": "reviewed_game_subject"}]}}
    return None


def reviewed_v71_purpose(description, opening, kind, taxonomy):
    """Identify corroborated main product, not dependencies or installer UI.

    Source declarations only; names/topics alone are not evidence.
    A known game subject must appear inside an explicit Vita port claim.
    Quick Menu toggles require persistent plugin evidence, not merely an
    installer mentioning QuickMenuReborn. No automatic classification on
    vague standalone titles.
    """
    allowed = {row["id"]: {s["id"] for s in row.get("subcategories", [])}
               for row in taxonomy if isinstance(row, dict) and "id" in row}
    desc, body = _clean_prose(description), _clean_prose(opening)
    if NEGATIVE.search(desc) or DEPENDENCY.search(desc):
        return None
    # Affirmative directional declarations, both common English word orders.
    subject = r"(?P<game>asphalt\s*7(?:\s*:\s*heat)?|reckless racing 3)\b"
    port = (r"^" + _PREFIX + r"(?:"
            r"port\s+for\s+(?:the\s+)?" + _VITA + r"\s+of\s+(?:the\s+)?android\s+version\s+of\s+(?:the\s+)?(?:game\s+)?"
            + subject + r"|"
            r"(?:port\s+of\s+(?:the\s+)?android\s+version\s+of\s+(?:the\s+)?(?:game\s+)?"
            + subject.replace("(?P<game>", "(?P<game2>") + r")\s+(?:to|for)\s+(?:the\s+)?" + _VITA + r")")
    matches = []
    for raw in (desc, body):
        for clause in re.split(r"[\n.!?;]+", raw):
            hit = re.search(port, clause.strip())
            if hit and not _AUXILIARY.search(clause):
                matches.append(hit.group())
    if kind == "homebrew" and matches and "ports" in allowed and not _AUXILIARY.search(desc):
        return {"state": "suggested", "category_id": "ports",
                "subcategory_ids": ["racing"] if "racing" in allowed["ports"] else [],
                "scores": {"ports": 16},
                "evidence": {"ports": [{"match": matches[0], "source": "v71_reviewed_port_purpose"}]},
                "classification_source": "v71_reviewed_port_purpose"}
    # A persistent Quick Menu plugin may be shipped inside a VPK installer.
    # Classify by the function remaining after deletion of the installer.
    if kind in {"homebrew", "plugin"} and "plugins" in allowed and "quick menu" in desc and (
            "quickmenureborn" in body and re.search(r"\b(?:remain(?:s| installed)?|stay installed|plugin)\b", body)):
        sub = None
        if re.search(r"\b(?:sleep prevention|prevent(?:s|ion)? automatic suspend|keeps? the display awake)\b", desc + "\n" + body):
            sub = "system"
        if re.search(r"\bftp server\b", desc) and re.search(r"\bftp server\b", body):
            if sub:
                return None
            sub = "networking"
        if sub:
            return {"state": "suggested", "category_id": "plugins",
                    "subcategory_ids": [sub] if sub in allowed["plugins"] else [],
                    "scores": {"plugins": 16},
                    "evidence": {"plugins": [{"match": desc[:180], "source": "v71_persistent_plugin_purpose"}]},
                    "classification_source": "v71_persistent_plugin_purpose"}
    return None


def explicit_executable_game_product(description, opening, kind, taxonomy):
    """Executable game identity outranks incidental implementation keywords.

    Require affirmative source prose, never a repository name or topic alone.
    A generic installer, editor or actual plugin must not be promoted.
    """
    if kind != "homebrew":
        return None
    allowed = next(({s["id"] for s in row.get("subcategories", [])}
                    for row in taxonomy if row.get("id") == "ports"), None)
    if allowed is None:
        return None
    desc, body = _clean_prose(description), _clean_prose(opening)
    lead = re.split(r"[\n.!?;]|\s+(?:with|using)\s+", desc, maxsplit=1)[0]
    if not lead or _AUXILIARY.search(lead) or NEGATIVE.search(lead) or DEPENDENCY.search(lead):
        return None
    segments = list(purpose_segments(description, opening))
    if any(re.match(r"^" + _PREFIX + _AUXILIARY.pattern, part) for _, part in segments):
        return None
    vita = r"\b(?:ps\s*vita|playstation vita|vita)\b"
    if not re.search(vita, desc):
        return None
    loader = re.search(r"\b(?:ipa|apk|binary|mach[ -]o|native|game)\s+loader\b|\bloader\s+for\b", desc)
    execution = re.search(
        r"\b(?:runs?|executes?|loads and executes)\s+(?:the\s+)?(?:original\s+)?"
        r"(?:(?:ios|android|armv[67]|game)\s+)?(?:binary|executable)\s+(?:of\s+[^.\n]{2,100}|directly)\b",
        body)
    if not execution:
        execution = re.search(r"\b(?:runs?|executes?)\s+(?:the\s+)?game(?:'s| s)\s+(?:own|original)\s+[^.\n]{0,60}\bbinary\b", body)
    native_port = re.search(r"\bnative\s+ports?\b|\bports?\s+[^.\n]{0,90}\bnative\b", desc)
    recompilation = re.search(r"\bstatic[ -]recompilation\b", desc + "\n" + body)
    game_context = re.search(r"\b(?:own rom|original game (?:program|code|data|files|assets)|bring your own rom)\b", desc + "\n" + body)
    if loader and execution and re.search(vita, body):
        match = execution.group()
    elif native_port and recompilation and game_context:
        match = native_port.group()
    else:
        return None
    genres = {sid for sid, pattern in PORT_GENRES.items() if re.search(pattern, desc)}
    return {"state": "suggested", "category_id": "ports",
            "subcategory_ids": sorted(genres & allowed)[:5],
            "scores": {"ports": 18},
            "evidence": {"ports": [{"match": match, "source": "explicit_executable_game_product"}]},
            "classification_source": "v11_executable_game_product"}


def simulation_game_purpose(description, opening, kind, taxonomy):
    """Distinguish a playable simulation from a general engine or a tool.

    Only used for missing baseline classifications; no ambiguous result is
    overridden. Require source prose establishing the playable product.
    """
    if kind != "homebrew":
        return None
    allowed = {row["id"]: {s["id"] for s in row.get("subcategories", [])}
               for row in taxonomy if "id" in row}
    desc, body = _clean_prose(description), _clean_prose(opening)
    vita = r"\b(?:ps\s*vita|playstation vita)\b"
    if not re.search(vita, desc) or _AUXILIARY.search(desc):
        return None
    if NEGATIVE.search(desc) or DEPENDENCY.search(desc):
        return None
    if any(re.match(r"^" + _PREFIX + _AUXILIARY.pattern, p)
           for _, p in purpose_segments(description, opening)):
        return None
    engine = re.search(r"\blife simulation engine for\s+" + vita, body)
    plays = re.search(r"\b(?:plays?|runs?)\s+[^.\n]{1,100}\bfrom (?:the )?files of your own copy\b", body)
    original = re.search(r"\b(?:original pc game|original game|originally released)\b", body)
    simulator = re.search(r"\bopen world(?:,\s*|\s+)(?:low poly\s+)?(?:police|farming|flight|train|driving|life)\s+simulator for (?:the\s+)?" + vita, desc)
    game_world = re.search(r"\b(?:inside the game world|in the game world|in game world)\b", body)
    if engine and plays and original and "ports" in allowed:
        cid, subs, hit = "ports", {"simulation", "engine-port"}, engine
    elif simulator and game_world and "games" in allowed:
        cid, subs, hit = "games", {"simulation"}, simulator
    else:
        return None
    return {"state": "suggested", "category_id": cid,
            "subcategory_ids": sorted(subs & allowed[cid]),
            "scores": {cid: 15},
            "evidence": {cid: [{"match": hit.group(), "source": "playable_simulation_purpose"}]},
            "classification_source": "v12_playable_simulation"}


def general_game_product(description, opening, kind, taxonomy):
    """Explicit executable game/engine identity, independent of the game name.

    Match a product declaration and corroborating game context, not a bare
    platform, a tool mentioning game data, or a dependency.
    """
    if kind != "homebrew":
        return None
    allowed = next(({s["id"] for s in row.get("subcategories", [])}
                    for row in taxonomy if row.get("id") == "ports"), None)
    if allowed is None:
        return None
    desc, body = _clean_prose(description), _clean_prose(opening)
    vita = r"\b(?:ps\s*vita|playstation vita|vita)\b"
    lead = re.split(r"[\n.!?;]|(?:\s+with\s+)|(?:\s+using\s+)", desc, maxsplit=1)[0]
    if _AUXILIARY.search(lead) or NEGATIVE.search(lead):
        return None
    segments = list(purpose_segments(description, opening))
    # A separate, explicit auxiliary product must never be promoted.
    for _, part in segments:
        if re.match(r"^" + _PREFIX + _AUXILIARY.pattern, part):
            return None
    joined = "\n".join(part for _, part in segments)
    target = re.search(vita, desc + "\n" + body)
    if not target:
        return None
    loader = re.search(r"\b(?:native\s+)?(?:ps\s*vita|playstation vita|vita)\s+loader\s+for\b", joined)
    executes = re.search(r"\b(?:runs?|executes?|plays?)\s+(?:the\s+)?game(?:'s| s)\s+(?:own|original)\b", joined)
    recreate = re.search(r"\b(?:reimplement(?:ation|ed|ing)?|reimplementacion|recreat(?:ion|ing|ed)|recreacion|reverse engineering)\b", joined)
    engine = re.search(r"\b(?:game engine|engine|motor del juego|motor de juego)\b", joined)
    original = re.search(r"\b(?:own (?:legally obtained )?copy of the games?|original game (?:data|files|assets)|game data|juego original|el juego esta completo|originalmente|originally)\b", joined)
    # Accept explicit ports of existing games, including the reversed
    # "port for Vita of the Android version of the game" construction.
    explicit = re.search(r"\bport\s+for\s+(?:the\s+)?(?:ps\s*vita|playstation vita|vita)\s+of\s+(?:the\s+)?(?:android|ios|pc|windows)\s+version\s+of\s+(?:the\s+)?game\b", joined)
    directional = re.search(r"\b(?:port|portage|adaptacion)\s+(?:of|de|del)\s+[^.\n]{1,140}\s+(?:to|for|para)\s+(?:the\s+|la\s+)?(?:ps\s*vita|playstation vita|vita)\b", joined)
    game_context = re.search(r"\b(?:gameplay|game assets|game data|game engine|quake engine|campaign|campana|video game|videojuego|originally made for the psp)\b", joined)
    if loader and executes:
        match, sub = loader, None
    elif recreate and original and (engine or re.search(r"\b(?:port|juego|game)\b", desc + "\n" + body)):
        match, sub = recreate, "engine-port" if engine else None
    elif explicit or (directional and game_context):
        match, sub = explicit or directional, None
    else:
        return None
    genres = {sid for sid, pattern in PORT_GENRES.items()
              if any(re.search(pattern, part) for _, part in segments)}
    if sub:
        genres.add(sub)
    return {"state": "suggested", "category_id": "ports",
            "subcategory_ids": sorted(genres & allowed)[:5],
            "scores": {"ports": 16},
            "evidence": {"ports": [{"match": match.group(), "source": "explicit_game_product"}]},
            "classification_source": "v8_explicit_game_product"}



def structured_product_purpose(description, opening, kind, taxonomy, release_intro=""):
    """General source-purpose relations, independent of project names.

    Match an affirmative product declaration plus corroboration. A client of
    a single playable game is different from a generic browser or launcher;
    a rebuilt game engine is different from an SDK. Never use a release
    changelog alone to establish primary identity.
    """
    if kind != "homebrew":
        return None
    allowed = {c["id"]: {s["id"] for s in c.get("subcategories", [])}
               for c in taxonomy}
    desc, body, release = map(_clean_prose, (description, opening, release_intro))
    segments = list(purpose_segments(description, opening))
    primary = "\n".join(part for _, part in segments)
    vita = r"\b(?:ps\s*vita|playstation vita|vita)\b"
    if not re.search(vita, desc + "\n" + body):
        return None
    # Keep conflicting explicit declarations on the review path. Do not
    # confuse implementation dependencies with the primary product.
    auxiliary = r"\b(?:save editor|level editor|asset (?:editor|extractor|builder)|file manager|generic (?:web )?browser|general purpose (?:browser|client|engine)|development library|sdk|compiler|debugger|translation patch|texture pack|plugin manager|rom downloader)\b"
    if re.search(auxiliary, desc):
        return None
    purpose = re.split(r"[.!?;\n]|\b(?:inspired by|similar to|with support for)\b", desc, maxsplit=1)[0]
    if NEGATIVE.search(purpose) or DEPENDENCY.search(purpose):
        return None
    # Native game client: explicit execution of the existing game itself,
    # not a chat client, statistics viewer, store or companion app.
    client = re.search(r"\b(?:homebrew |native |unofficial )*client for\b[^.!?\n]{1,130}", primary)
    play = re.search(r"\b(?:plays?|runs?)\s+(?:the\s+)?(?:live\s+|real\s+|original\s+)?[^.!?\n]{0,80}\bgame\b", primary)
    runtime = re.search(r"\b(?:embedded|native|purpose built)\b[^.!?\n]{0,90}\b(?:runtime|rendering|browser|engine)\b|\boffline (?:build|version) of the game\b", primary)
    companion = re.search(r"\b(?:companion|stats viewer|save editor|game guide|game launcher|remote desktop|streaming client)\b", purpose)
    # Recreated engine: source explicitly states reverse engineering /
    # reconstruction and execution of owned original game data.
    reconstruction = re.search(r"\b(?:reimplementation|reimplementing|recreation|recreating|reverse engineering|reconstructed|reconstruction)\b", primary)
    engine = re.search(r"\bengine\b", primary)
    owned = re.search(r"\b(?:own (?:legally obtained )?copy of (?:the )?games?|original game (?:data|files)|(?:reads?|runs?)[^.!?\n]{0,90}files of your own copy)\b", primary)
    # The negated "no game data shipped ... supply your own copy" is valid
    # dependency corroboration, never by itself a product purpose.
    if not owned:
        owned = re.search(r"\b(?:supply|provide|bring|use|need)\s+your own (?:legally obtained )?copy of (?:the )?games?\b", body)
    generic_engine = re.search(r"\b(?:framework|library|sdk|engine for (?:creating|developing|building) games|game development (?:engine|tool))\b", purpose)
    # Multiple playable games, not a collection of ROMs, assets, demos or
    # screenshots. Existing games explicitly ported -> ports; original
    # recreation/tribute with own code or art -> games.
    collection = re.search(r"\b(?:collection|compilation|anthology)\s+of\s+(?:\w+\s+){0,4}(?:games|minigames)\b|\b(?:\d+|two|three|four|five|six|seven|eight|nine|ten|fifty|dozens of)\s+(?:\w+\s+){0,4}(?:games|minigames)\b", primary)
    original_collection = re.search(r"\b(?:built|made|written|drawn|created)\s+from scratch\b|\b(?:our|my|its) own (?:art|code|music|levels)\b", primary)
    fictional = re.search(r"\b(?:pretend|fictional|imaginary)\s+[^.!?\n]{0,45}\bconsole\b", primary)
    cartridges = re.search(r"\bcartridges?\s+(?:play|contain|hold)\b|\b(?:with|of)\s+(?:\d+|[a-z]+)\s+cartridges\b", primary)
    # Introductory launcher: its own declared purpose, never an emulator
    # dependency or instructions for launching the main product.
    launcher = re.search(r"(?m)^" + _PREFIX + r"(?:(?:ps\s*vita|playstation vita|vita)\s+)?(?:application |app |homebrew )?launcher\b", primary)
    educational = re.search(r"\b(?:trainer|visualizer|visualiser|visualizador|simulator)\b", primary)
    # Explicit correction of a label is different from a bare negated purpose.
    if not educational:
        educational = re.search(r"\bnot (?:an? )?tester\b[^.!?\n]{0,100}\b(?:more like|rather|instead)\s+(?:an? )?(?:trainer|visualizer|visualiser)\b", body)
    learning = re.search(r"\b(?:school|students?|learn(?:ing)?|teach(?:ing)?|train myself|practice)\b", primary)
    algorithm = re.search(r"\b(?:algorithms?|sorting|sort(?:s|ed)?|stacks?|programming|coding|data structures)\b", primary)
    # Ports with actual engine/game data and corroborated game execution
    # in the matched release. A port of an Android app is not necessarily a game.
    directional = re.search(r"\b(?:vita|ps\s*vita|playstation vita)\s+port\b|\bport\b[^.!?\n]{0,120}\b(?:to|for)\s+(?:the\s+)?(?:ps\s*vita|playstation vita|vita)\b", primary)
    engine_data = re.search(r"\b(?:android|ios|pc|windows|original)\s+(?:game |engine )?(?:data|assets|files)\b", primary)
    release_play = re.search(r"\b(?:the game starts|the game runs|play the game|gameplay|in game combat)\b", release)
    if client and play and runtime and not companion:
        cid, tags, hit = "ports", [], client
    elif reconstruction and engine and owned and not generic_engine:
        cid, tags, hit = "ports", ["engine-port"], reconstruction
    elif (collection or (fictional and cartridges)) and original_collection:
        cid, tags, hit = "games", ["game-collection"], collection or fictional
    elif collection and directional and re.search(r"\b(?:playable|plays?|runs?|collection|compilation|anthology)\b", primary):
        cid, tags, hit = "ports", ["game-collection"], collection
    elif launcher:
        cid, tags, hit = "utilities", ["launcher"], launcher
    elif educational and learning and algorithm:
        cid, tags, hit = "education", ["programming"], educational
    elif directional and engine_data and release_play:
        cid, tags, hit = "ports", [], directional
    else:
        return None
    if cid not in allowed:
        return None
    # A second independently declared primary purpose should stay ambiguous.
    # Allow browser/runtime terminology in a game-specific client only when
    # the evidence above proves that the client plays that one game.
    for _, part in segments:
        if re.match(r"^" + _PREFIX + auxiliary, part):
            return None
    genres = [sid for sid, pattern in PORT_GENRES.items()
              if any(re.search(pattern, part) for _, part in segments)] if cid in {"ports", "games"} else []
    tags = list(dict.fromkeys(genres + tags))
    return {"state": "suggested", "category_id": cid,
            "subcategory_ids": [tag for tag in tags if tag in allowed[cid]][:5],
            "scores": {cid: 16},
            "evidence": {cid: [{"match": hit.group(), "source": "structured_product_purpose"}]},
            "classification_source": "v17_structured_product_purpose"}



def corroborated_sparse_product(description, opening, release_intro, kind, taxonomy):
    """Resolve sparse but affirmative project identity, never names alone.

    Release evidence is already bound to the selected VPK by the caller.
    Reject companion tools and conflicts; do not infer genres from titles.
    """
    if kind != "homebrew":
        return None
    allowed = {c["id"]: {s["id"] for s in c.get("subcategories", [])} for c in taxonomy}
    desc, body = map(_clean_prose, (description, opening))
    # Release headings often qualify identity in parentheses, e.g. "(first
    # game)". Keep those words, while removing links and Markdown decoration.
    release = normalize(re.sub(r"[\x60*#]", "", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(release_intro)[:1500])))
    vita = r"(?:ps\s*vita|playstation vita|vita)"
    if not re.search(r"\b" + vita + r"\b", desc + "\n" + body):
        return None
    # A direct game shortcut has both an explicit play-through-emulation
    # purpose and a fixed ROM/core configuration pair in the same source.
    config = "verified source configuration: one libretro core and one rom path." in body
    play = re.search(r"\bplay\s+[^.!?\n]{3,160}\b(?:on|for)\s+(?:your |the )?" + vita + r"\b[^.!?\n]{0,100}\b(?:retroarch|libretro|emulator|emulation core)\b", body)
    if config and play and not re.search(r"\b(?:multi system emulator|emulation frontend|rom downloader|rom manager)\b", desc):
        cid, tags, hit = "utilities", ["launcher"], play
    else:
        if NEGATIVE.search(desc) or DEPENDENCY.search(desc) or _AUXILIARY.search(desc):
            return None
        # A reverse-engineered source port whose same named subject is
        # explicitly declared a game by the asset-matched release title.
        subject = re.search(r"\breverse engineered source code of\s+([a-z0-9][a-z0-9 :']{1,100}?)\s+with\s+" + vita + r"\s+port\b", desc)
        label = re.search(r"(?m)^release title:\s*([^\n]{1,180})", release)
        same_game = None
        if subject and label:
            name = subject.group(1).strip()
            pattern = r"\b" + re.escape(name) + r"\b"
            if (re.search(pattern, label.group(1)) and re.search(r"\bgame version\b", label.group(1))
                    and re.search(pattern + r"(?:\s+v(?:ersion\s+)?\d+(?:\.\d+){0,5}[a-z0-9]{0,4})?"
                                  + r"[^.!?\n]{0,50}\bported\s+to\s+" + vita + r"\b", body)
                    and not _AUXILIARY.search(label.group(1))):
                same_game = subject
        # A developer's affirmative "first game" label in the selected
        # release is sufficient for Games/Other only when the same product
        # title appears in the Vita-targeted primary description. No genre guess.
        first_game = re.search(r"\b(?:my |our )?first game\b", release)
        title = re.search(r"^([a-z0-9][a-z0-9 &' :]{2,100}?)\s+(?:v\d|for\s+(?:the\s+)?" + vita + r"\b)", desc)
        if same_game:
            cid, tags, hit = "ports", [], same_game
        elif (first_game and title and not re.search(r"\b(?:port|remake|collection|compilation|demo|engine)\b", desc)
                and re.search(r"\b" + re.escape(title.group(1).strip()) + r"\b", release)
                and not re.search(r"\b(?:first game (?:to|that|supported|tested|in)|support for|editor|launcher|emulator|tool)\b", release)):
            cid, tags, hit = "games", [], first_game
        else:
            return None
    if cid not in allowed:
        return None
    return {"state":"suggested", "category_id":cid,
            "subcategory_ids":[s for s in tags if s in allowed[cid]],
            "scores":{cid:16}, "evidence":{cid:[{"match":hit.group(), "source":"asset_matched_source_product"}]},
            "classification_source":"v17_corroborated_sparse_product"}


def affirmative_product_v18(description, opening, release_intro, topics, kind, taxonomy):
    """Recognize affirmative product identities missed by short keyword rules.

    Use primary prose, corroborated topics and asset-matched release notes.
    Topics alone, repository names, dependencies and implementation engines
    cannot establish a category. Do not change publication/identity gates.
    """
    if kind != "homebrew":
        return None
    allowed = {c["id"]: {s["id"] for s in c.get("subcategories", [])} for c in taxonomy}
    def clean(raw, limit):
        # Preserve parenthetical platform/version qualifiers and word order.
        raw = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(raw)[:limit])
        return normalize(re.sub(r"[\x60*#]", "", raw))
    desc, body, release = clean(description, 1800), clean(opening, 3600), clean(release_intro, 1800)
    primary = desc + "\n" + body
    vita = r"(?:ps\s*vita|playstation vita|vita)"
    topicset = {normalize(t).strip() for t in topics[:20] if isinstance(t, str)}
    target = (re.search(r"\b" + vita + r"\b", primary) or "ps vita game" in topicset
              or re.search(r"\b(?:vitaftpi|vitashell|vitasdk)\b", desc))
    if not target:
        return None
    # Negative/dependency-only statements cannot introduce a product.
    if re.match(r"^(?:requires?|depends on|not an?|this is not|planned|future)\b", desc):
        return None
    # A device-destruction claim is not a game/demo classification signal.
    if re.search(r"\bbrick (?:your |the )?(?:ps\s*)?vita\b", primary):
        return None

    hits = []
    def add(cid, tags, hit, corroboration=None):
        if hit and cid in allowed:
            evidence = [{"match": hit.group()[:240], "source": "affirmative_product_prose"}]
            if corroboration:
                evidence.append({"match": corroboration.group()[:240], "source": "corroborating_source"})
            hits.append((cid, tags, evidence))

    # The actual product is an installer/loader, not the plugin(s) it manages.
    loader = re.search(r"\b(?:app(?:lication)?|utility|tool) (?:that |to |for )?(?:will )?(?:load|loads|loading|install|installs|installing)\b[^.!?\n]{0,100}\bplugins?\b", desc)
    add("utilities", ["installer"], loader)
    # Hardware input plugin: require both controller purpose and plugin claim.
    controller = re.search(r"\b(?:connect|pair|use|support)\b[^.!?\n]{0,80}\bcontrollers?\b", desc)
    plugin = re.search(r"\b(?:this|the|a|an) plugin\b", body)
    if controller and plugin and "plugin" in topicset:
        add("plugins", ["input"], controller, plugin)
    # Audio routing is not a player or emulator.
    routing = re.search(r"\bconnect\b[^.!?\n]{0,55}\baudio out\b[^.!?\n]{0,65}\baudio in\b", primary)
    if routing and re.search(r"\b(?:launch|open|run) (?:the )?app\b", primary):
        add("media", ["audio"], routing)
    # Explicit download functionality, including "does not contain X but
    # does allow you to download X": the negative clause is not the purpose.
    download = re.search(r"\b(?:allow(?:s)? (?:you )?to|lets? (?:you )?|app(?:lication)? (?:to|for))\s*download\b[^.!?\n]{1,70}\b(?:directly on|to|on|for)\s+(?:the |your )?" + vita + r"\b", desc)
    add("utilities", ["downloader"], download)
    store = re.search(r"\b(?:browse|explore)\s+homebrew\b", body)
    native_catalog = re.search(r"\b(?:native (?:ps\s*vita )?(?:homebrew )?(?:application|app)|(?:ps\s*vita|playstation vita) app)\b[^.!?\n]{0,150}\b(?:catalog|catalogue)\b|\b(?:catalog|catalogue)\b[^.!?\n]{0,100}\b(?:playstation vita|ps\s*vita)\b", body)
    if store and native_catalog:
        add("utilities", ["homebrew-store"], store, native_catalog)
    mod = re.search(r"\bmod (?:engine|manager|installer|tool) for\b", desc)
    applies = re.search(r"\bapplies (?:the )?mods\b|\binstall(?:s|ed|ing)? (?:the )?mods\b", body)
    if mod and applies:
        add("modding", ["mods"], mod, applies)
    # Language runtimes and game runtimes are different products.
    language = re.search(r"\bport of (?:the )?[a-z][a-z0-9 +#]{0,25}(?:\s+\d+(?:\.\d+)*)?\s+to\s+" + vita + r"\b", desc)
    interpreted = re.search(r"\b(?:interpreted scripting language|interpreted programming language|programming language interpreter)\b", body)
    if language and interpreted:
        add("development", ["interpreter", "scripting"], language, interpreted)
    runtime = re.search(r"\b(?:flash player|flash game player|swf player)\s+for\s+" + vita + r"\b", desc + "\n" + body)
    flashplay = re.search(r"\bplay flash games\b|\b(?:pick|select) a game from your library\b", primary)
    if runtime and flashplay:
        add("emulators", ["game-runtimes"], runtime, flashplay)

    # A source declaration of a port must be supported by independent game
    # evidence; a port of an unknown app is still not a game port.
    port = re.search(r"\b(?:" + vita + r"\s+(?:wrapper\s+)?port of|(?:ios|android|pc|windows|psp)\s+to\s+" + vita + r"\s+(?:wrapper\s+)?port of|port of\b[^.!?\n]{1,170}\b(?:to|for)\s+(?:the )?" + vita + r"|ported to\s+" + vita + r")\b", desc + "\n" + body)
    game = re.search(r"\b(?:original (?:ios|android|pc|windows) game code|the game (?:boots|runs|plays|starts)|original game assets|own a legal copy of the game|plays? (?:multiple )?minigames|games?[^.!?\n]{0,45}playable|playable[^.!?\n]{0,45}games?|(?:little|addictive|small) (?:\w+\s+){0,2}game|in game, you)\b", primary + "\n" + release)
    # Explicit cross-platform game declaration in developer prose, not a
    # platform badge. Reject primary auxiliary/tool declarations.
    auxiliary = re.search(r"\b(?:save editor|level editor|mod manager|emulator|music player|video player|web browser|sdk|library|compiler|debugger|installer|launcher|tool for|plugin for|client for|server for)\b", desc)
    if port and game and not auxiliary:
        tags = ["game-collection"] if re.search(r"\b\d+\s+google doodle\b[^.!?\n]{0,100}\bgames\b", body) else []
        add("ports", tags, port, game)
    # Multi-platform remakes and playable game engines: explicit Vita game
    # topic corroborates, but cannot substitute for actual gameplay prose.
    multi = re.search(r"\b(?:embedded systems|consoles and handhelds|handhelds and consoles)\b", primary)
    game_product = re.search(r"\b(?:remake of (?:the |a )?[^.!?\n]{0,90}\bgame\b|game & watch|maze generator (?:/|and) game|maze generator and player|arcade game|puzzle game)\b", primary)
    gameplay = re.search(r"\b(?:the aim of the game|you as the player|you need to|you will need to|you can play|every room gives you|you are the little box|high score keeping)\b", body)
    if "ps vita game" in topicset and multi and game_product and gameplay and not auxiliary:
        tags = []
        if re.search(r"\b(?:puzzle|sokoban|maze|push boxes|move the pieces|picking up blocks)\b", desc + "\n" + body[:1500]):
            tags.append("puzzle")
        if re.search(r"\b(?:formula 1|racing)\b", desc) and re.search(r"\b(?:traffic|car)\b", body):
            tags.append("racing")
        add("games", tags, game_product, gameplay)

    # Competing affirmative product declarations remain unresolved.
    if len({cid for cid, _, _ in hits}) != 1:
        return None
    cid = hits[0][0]
    tags = list(dict.fromkeys(t for _, ts, _ in hits for t in ts if t in allowed[cid]))
    return {"state": "suggested", "category_id": cid, "subcategory_ids": tags[:5],
            "scores": {cid: 18}, "evidence": {cid: [e for _, _, ev in hits for e in ev][:6]},
            "classification_source": "v18_affirmative_product"}


# Subcategory-only evidence: never changes the selected main category or
# promotes a missing/ambiguous classification. Every tag is checked against
# the live canonical taxonomy. Match affirmative primary product clauses.
def sparse_corroborated_purpose(description, opening, release_intro, kind, taxonomy):
    """Combine positive product intent with a second signal; names alone never count."""
    if kind != "homebrew":
        return None
    allowed = {c["id"]: {s["id"] for s in c.get("subcategories", [])} for c in taxonomy}

    def clean(value, limit):
        return normalize(re.sub(r"[#*`]", "", str(value)[:limit]))

    desc, readme, release = clean(description, 1800), clean(opening, 3600), clean(release_intro, 1400)
    vita = r"(?:ps\s*vita|playstation vita)"
    primary = desc + "\n" + readme
    if not re.search(r"\b" + vita + r"\b", primary):
        return None

    def proposal(cid, sid, evidence):
        if sid not in allowed.get(cid, ()):
            return None
        return {"state": "suggested", "category_id": cid, "subcategory_ids": [sid],
                "scores": {cid: 16}, "evidence": {cid: [
                    {"match": source.group()[:180], "source": label} for source, label in evidence]},
                "classification_source": "v21_corroborated_sparse_purpose"}

    # File sync is a networking purpose only if both endpoints or protocols
    # confirm transfer. Cloud saves mentioned as a feature are not enough.
    sync = re.search(
        r"\b(?:sync(?:hroni[sz]\w+)?|sincroniz\w+|synchronis\w+|синхронизац\w*)\b"
        r"[^.!?\n]{0,120}\b(?:rom[\w']*|files?|archivos?|fichiers?|файл\w*)\b"
        r"[^.!?\n]{0,120}\b(?:cloud|nube|nuage|облак\w*)\b", desc)
    protocols = re.search(r"\b(?:webdav|smb|sftp)\b", readme)
    paired = re.search(r"\b(?:between|entre|между)\b[^.!?\n]{0,110}\b" + vita + r"\b", desc)
    if sync and (paired or protocols) and not re.search(r"\b(?:adds?|adds support|plugin|not|without)\b", desc):
        return proposal("networking", "file-sharing", [(sync, "primary_purpose"),
                                                        (paired or protocols, "transfer_evidence")])

    # Original releases can describe mechanics without naming their genre.
    # Require first/second-person gameplay corroborated by mechanics, not
    # a franchise name or an "inspired by" comparison alone.
    comparison = re.search(r"\b\w+ (?:like|style)\b|\b(?:prototype|simulation)\b", desc)
    player = re.search(r"\byou (?:are|play|control|manage|lead)\b", readme)
    mechanic = re.search(r"\b(?:generators?|prestige|milestones?|upgrade trees?|resource cycles?)\b", readme)
    world = re.search(r"\b(?:spreads? across|world map|global response|runs?|turns?)\b", readme)
    if comparison and player and mechanic and world:
        return proposal("games", "simulation", [(player, "player_role"), (mechanic, "game_mechanic")])

    choices = re.search(r"\byou (?:can|will be able to|must) (?:decide|choose) what to (?:do|say)\b", readme)
    setting = re.search(r"\byou (?:are|will be|wake up) (?:trapped|alone|locked)\b", readme)
    progression = re.search(r"\b(?:levels?|endings?|story branches?|situations)\b", readme)
    if choices and setting and progression:
        return proposal("games", "adventure", [(choices, "player_choice"), (setting, "narrative_setting")])

    # Ports also admits non-game projects. For sparse remakes, require an
    # explicit product lineage and Vita target; assign no unsupported genre.
    native_port = re.search(r"\bport of (?:a |the )?(?:remake|recreation|reimplementation) of\b"
                            r"[^.!?\n]{0,180}\b" + vita + r"\b", desc)
    remake = re.search(r"^(?P<subject>[a-z0-9][a-z0-9 ]{4,76}?)\s+(?:unity|godot|unreal(?: engine)?) "
                       r"remake for (?:the )?" + vita + r"\b", desc.strip())
    release_port = (re.search(r"\bport of (?:the )?" + re.escape(remake.group("subject").strip()) + r"\b", release)
                    if remake else None)
    if (native_port or (remake and release_port)) and not re.search(
            r"\b(?:wip|planned|not yet|installer for|editor for|documentation for|tool for)\b", desc):
        return proposal("ports", "other", [(native_port or remake, "port_declaration"),
                                            (release_port or native_port, "matched_target_or_release")])
    return None


def destructive_vita_claim(description, opening):
    """An affirmative device-destruction claim needs review, even if called a prank."""
    return re.search(
        r"(?:^|[.!?\n])\s*(?:\(april fools'?\)\s*)?"
        r"(?:this (?:app|tool) (?:will )?)?(?:brick|bricks|destroy|destroys) "
        r"(?:your|the) (?:ps\s*vita|playstation vita)\b",
        normalize(str(description)[:1800] + "\n" + str(opening)[:1800]))


_EXPANDED_GAME_GENRES = {
    "game-collection": r"\b(?:collection|compilation|anthology) of (?:\w+\s+){0,4}(?:games|minigames)\b",
    "fighting": r"\b(?:fighting game|versus fighting game|juego de lucha)\b",
    "sports": r"\b(?:sports game|football game|soccer game|basketball game|juego de futbol)\b",
    "horror": r"\b(?:survival horror|horror game|juego de terror)\b",
    "rhythm": r"\b(?:rhythm game|rhythm action game|juego de ritmo)\b",
    "visual-novel": r"\b(?:visual novel|novela visual)\b",
    "card": r"\b(?:card game|deckbuilding game|deck building game)\b",
    "board": r"\b(?:board game|chess game|juego de mesa)\b",
    "tower-defense": r"\b(?:tower defense game|tower defence game)\b",
    "casual": r"\bcasual game\b",
    "music": r"\bmusic game\b",
    "trivia": r"\b(?:trivia game|quiz game)\b",
    "survival": r"\b(?:survival game|survival horror|juego de supervivencia)\b",
    "roguelike": r"\b(?:roguelike|rogue like)\b",
    "roguelite": r"\b(?:roguelite|rogue lite)\b",
    "sandbox": r"\b(?:sandbox game|juego sandbox)\b",
    "open-world": r"\b(?:open world game|open world (?:action|adventure|rpg|simulator)|juego de mundo abierto)\b",
    "metroidvania": r"\bmetroidvania\b",
    "fps": r"\b(?:first person shooter|first person shooting game)\b",
    "shooter": r"\b(?:twin stick shooter|dual stick shooter|top down shooter|third person shooter|bullet hell|shoot em up|shmup|space shooter)\b",
    "platformer": r"\b(?:platformer|platforming game|side scrolling platform game|juego de plataformas)\b",
    "strategy": r"\b(?:real time strategy|turn based strategy|strategy game|juego de estrategia)\b",
    "rpg": r"\b(?:role playing game|action rpg|jrpg|rpg|juego de rol)\b",
    "action": r"\b(?:action game|action adventure game|hack and slash game|juego de accion)\b",
    "puzzle": r"\b(?:puzzle game|logic game|juego de rompecabezas)\b",
}
_EXPANDED_SUBS = {
    "games": _EXPANDED_GAME_GENRES,
    "ports": _EXPANDED_GAME_GENRES,
    "utilities": {
        "document-reader": r"\b(?:pdf reader|document reader|pdf viewer)\b",
        "ebook-reader": r"\b(?:ebook|e book|epub|novel|manga)\s+reader\b|\bapp for reading (?:ebooks|epubs|novels)\b",
        "qr-scanner": r"\b(?:qr (?:code )?scanner|qr decoder)\b",
        "activity-tracker": r"\b(?:activity log|activity tracker|playtime tracker)\b",
        "homebrew-store": r"\bhomebrew (?:app )?(?:store|browser|shop|catalogue|catalog|downloader)\b",
    },
    "media": {
        "audiobooks": r"\b(?:audiobook(?:shelf| shelf)? (?:client|player)|audiobook reader)\b",
        "podcasts": r"\bpodcast (?:client|player)\b",
        "radio": r"\b(?:internet radio|web radio|radio player)\b",
        "iptv": r"\biptv (?:client|player)\b",
        "camera": r"\b(?:camera app|photo camera)\b",
    },
    "networking": {
        "social-networks": r"\b(?:bluesky|mastodon|twitter|reddit) (?:homebrew )?client\b|\bsocial network client\b",
        "email": r"\b(?:email|e mail|imap) client\b",
        "ai-assistants": r"\b(?:ai assistant|llm client|voice panel for [\w ]{1,40}agent)\b",
        "wireless-display": r"\b(?:airplay|wireless display|screen mirroring)\b",
    },
    "emulators": {
        "nintendo-3ds": r"\b(?:nintendo\s+)?3ds\b",
        "atari-lynx": r"\batari\s+lyn[xs]\b",
        "atari-2600": r"\batari\s+2600\b",
        "atari-5200": r"\batari\s+5200\b",
        "atari-7800": r"\batari\s+7800\b",
        "atari-st": r"\batari\s+st\b",
        "atari-jaguar": r"\batari\s+jaguar\b",
        "amiga": r"\b(?:commodore\s+)?amiga\b",
        "commodore-64": r"\b(?:commodore\s+64|c64)\b",
        "commodore-128": r"\b(?:commodore\s+128|c128)\b",
        "macintosh": r"\b(?:68k\s+macintosh|macintosh emulator|emulator (?:for|of) (?:the )?macintosh|emulador de macintosh)\b",
        "ibm-pc": r"\b(?:ibm\s+pc|x86 emulator|emulator (?:of|for) (?:the )?x86|emulador (?:de|x86) x86)\b",
        "zx-spectrum": r"\b(?:sinclair\s+)?zx\s+spectrum\b",
        "msx": r"\bmsx(?:2|\s+2)?\b",
        "chip-8": r"\b(?:super\s*)?chip\s*8\b",
        "pico-8": r"\bpico\s*8\b",
        "tamagotchi": r"\btamagotchi\b",
        "sega-model-1": r"\bsega\s+model\s+1\b",
        "sega-32x": r"\b(?:sega\s+)?32x\b",
        "gamecube": r"\b(?:nintendo\s+)?gamecube\b",
        "playstation-2": r"\b(?:playstation\s*2|ps2)\b",
        "wii": r"\bwii\b(?!\s+u\b)",
        "intellivision": r"\bintellivision\b",
        "3do": r"\b3do\b",
        "pc-fx": r"\bpc\s*fx\b",
        "super-game-boy": r"\bsuper\s+game\s+boy\b",
        "game-runtimes": r"\b(?:mugen interpreter|rpg maker (?:2000|2003|2k|2k3)[^.\n]{0,40}(?:player|interpreter)|nscripter interpreter|scummvm|game maker studio games loader|gamemaker studio games loader)\b",
        "java-me": r"\b(?:java me|j2me)\b",
        "psp": r"\b(?:psp|playstation portable) emulator\b",
        "dreamcast": r"\bdreamcast emulator\b",
        "dos": r"\b(?:dos emulator|dosbox)\b",
        "android": r"\bandroid emulator\b",
    },
    "plugins": {
        "quick-menu": r"\b(?:quick menu toggle|toggle for the ps vita quick menu|quick menu plugin)\b",
        "notifications": r"\bnotification plugin\b",
        "quality-of-life": r"\bquality of life plugin\b",
        "battery": r"\b(?:battery indicator|battery plugin|battery alarm)\b",
    },
    "development": {
        "asset-tools": r"\b(?:asset tool|asset editor|asset converter)\b",
        "editors": r"\b(?:code editor|level editor|livearea editor)\b",
        "build-tools": r"\b(?:build tool|build system)\b",
    },
    "modding": {
        "save-editing": r"\b(?:save editor|save editing)\b",
        "randomizers": r"\b(?:game randomizer|rom randomizer)\b",
        "game-editors": r"\b(?:game editor|level editor)\b",
    },
    "system": {
        "hardware-monitoring": r"\b(?:hardware monitor|hardware diagnostics|hardware test)\b",
        "power-management": r"\b(?:power management tool|power management utility)\b",
    },
}


def expanded_subcategories(cid, description, opening, existing, allowed):
    patterns = _EXPANDED_SUBS.get(cid, {})
    matches = []
    for _, clause in purpose_segments(description, opening):
        # Comparative and implementation-only language cannot supply tags.
        clause = re.split(r"\b(?:inspired by|similar to|based on|such as|with support for)\b", clause, maxsplit=1)[0]
        if cid in {"games", "ports"} and _AUXILIARY.search(clause):
            continue
        # A platform mentioned in a comparison or port's host requirements is
        # not automatically the emulated system. Require target evidence in
        # the same primary clause, including recognized runtime declarations.
        if cid == "emulators" and not re.search(
                r"\b(?:emulat\w*|emulad\w*|interpreter|player|games loader|runs? (?:games|software)|play your old|virtual machine)\b|エミュレータ|模拟器", clause):
            continue
        if cid == "emulators" and re.search(
                r"\b(?:port from|ported from|based on|build for|available for)\b", clause):
            continue
        for tag, pattern in patterns.items():
            if tag in allowed and re.search(pattern, clause) and tag not in matches:
                matches.append(tag)
    previous = [tag for tag in existing if tag in allowed and tag != "other"]
    secondary = {"open-world", "sandbox", "survival", "roguelike", "roguelite", "metroidvania"}
    leading = [tag for tag in matches if tag not in secondary]
    trailing = [tag for tag in matches if tag in secondary]
    if cid == "emulators" and "multi-system" in previous:
        return list(dict.fromkeys(["multi-system"] + leading + previous + trailing))[:5]
    return list(dict.fromkeys(leading + previous + trailing))[:5]
