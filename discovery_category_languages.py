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
    ("media", "music-player", r"音楽プレーヤー|音乐播放器"),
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
