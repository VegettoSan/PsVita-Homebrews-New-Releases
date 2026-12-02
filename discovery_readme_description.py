"""Conservative description recovery from Orbit's inspected root README prose."""
import re
from discovery_category_languages import normalize
from discovery_enrichment_queue import fingerprint

_ROOT = re.compile(r'readme(?:[._-][a-z0-9]+){0,3}', re.I)
_SHA = re.compile(r'[0-9a-f]{40}')
_VITA = re.compile(r'\b(?:playstation\s+vita|ps[\s-]*vita)\b')
_PRODUCT = re.compile(r'\b(?:game|app(?:lication)?|player|tool|suite|utility|plugin|launcher|emulator|engine|browser|client|manager|editor|port|juego|aplicacion|utilidad|reproductor|gestor|emulador|jogo|aplicativo|ferramenta|jeu|outil)\b')
_DECLARATION = re.compile(r'^(?:a|an|native|unofficial|open source|un|una|um|uma|une)\b|\b(?:is|provides|offers|es|e|est|ofrece)\b')
_INSTRUCTION = re.compile(r'(?:^|[:;]\s*|\band\s+)(?:install|download|click|run|copy|paste|execute|ignore|visit|follow|read|use|open|contact|see|instala|descarga|ejecuta|copia|instale|baixe|copie|cliquez|telechargez)\s', re.I)


def readme_description(source, ref):
    """Use only bounded declarative product prose tied to the inspected ref."""
    if (not isinstance(source, dict) or not isinstance(ref, str) or not _SHA.fullmatch(ref)
            or source.get('ref') != ref or not isinstance(source.get('opening'), str)):
        return ''
    paths = source.get('readme_paths')
    if not isinstance(paths, list) or not any(isinstance(p, str) and _ROOT.fullmatch(p) for p in paths):
        return ''
    for part in source['opening'][:3600].split('\n\n'):
        part = part.strip()
        if not part or part.startswith(('Supported platform:', 'Verified source configuration:')):
            continue
        sentence = re.split(r'(?<=[.!?。！？])\s+', part, maxsplit=1)[0]
        sentence = ' '.join(re.sub(r'[*_]', '', sentence).split())
        plain = normalize(sentence)
        if (20 <= len(sentence) <= 360 and _VITA.search(plain) and _PRODUCT.search(plain)
                and _DECLARATION.search(plain) and not _INSTRUCTION.search(plain)
                and not re.search(r'https?://|[\x60<>\[\]]', sentence)):
            return sentence
        break
    return ''


def supplement_description(draft, source, ref):
    if not isinstance(draft, dict) or str(draft.get('description') or '').strip():
        return draft
    description = readme_description(source, ref)
    return {**draft, 'description': description} if description else draft


def recover_cached_descriptions(state, candidates):
    """Re-key only matching existing inspections; never renew preflight proof."""
    recovered = []
    for key, record in state['records'].items():
        entry = candidates.get(key)
        result = record.get('result') or {}
        if (not entry or record.get('fingerprint') != fingerprint(entry)
                or result.get('key') != key or result.get('project') != entry.get('project')
                or result.get('state') != 'inspected'
                or (result.get('vpk') or {}).get('state') != 'verified'):
            continue
        draft = entry.get('app_draft')
        updated = supplement_description(draft, result.get('category_source'), result.get('ref'))
        if updated is not draft:
            entry['app_draft'] = updated
            record['fingerprint'] = fingerprint(entry)
            recovered.append(key)
    return recovered
