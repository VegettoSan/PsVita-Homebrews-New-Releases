"""Port of web/app-generator/author-profile-autofill.js, with automation safeguards.

Public profile drafts only: a repository owner is not proof of original authorship.
"""
import re
import unicodedata
from urllib.parse import urlsplit, quote

DEFAULT_AVATAR = "https://raw.githubusercontent.com/VegettoSan/PSVitaAlive/main/authors/icon/autoricon.png"


def slugify(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def account_key(url, profile_only=False):
    try:
        u = urlsplit(str(url or ""))
        host = (u.hostname or "").removeprefix("www.")
        parts = [p for p in u.path.split("/") if p]
        if (u.scheme != "https" or host not in {"github.com", "gitlab.com"}
                or u.username or u.password or u.port or not parts
                or (profile_only and len(parts) != 1)):
            return ""
        name = parts[0]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", name):
            return ""
        if host == "github.com" and not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", name):
            return ""
        return host + "/" + name.casefold()
    except ValueError:
        return ""


def author_proposal(entry, owner, authors, registry, request):
    """Reuse exact account matches, otherwise fetch public profile like the web."""
    profile = entry.get("author_profile")
    key = account_key(profile, profile_only=True)
    owner_id = owner.get("id")
    if (not key or key != account_key(owner.get("url"), profile_only=True)
            or type(owner_id) is not int or owner_id <= 0):
        return {"state": "review", "reason": "Owner/profile identity unconfirmed"}
    # Existing catalog profiles do not establish authorship of a fork or group project.
    if owner.get("fork") is not False or owner.get("group") is not False:
        return {"state": "review", "reason": "Fork/group ownership is not original author attribution"}
    retired = set(registry.get("authors", {}).get("ids", []))
    # Project and mirror links cannot identify the canonical account.
    matches = [a for a in authors if any(account_key(l.get("url"), True) == key
               for l in a.get("links", []) if isinstance(l, dict))]
    if len(matches) > 1:
        handle = key.split("/", 1)[1]
        preferred = {"applelo": "appleio"}.get(handle, slugify(handle))
        exact = [a for a in matches if a.get("id") == preferred
                 or slugify(a.get("name")) == slugify(handle)]
        if len(exact) == 1:
            matches = exact
    if len(matches) > 1 or any(a.get("id") in retired for a in matches):
        return {"state": "review", "reason": "Conflicting or retired account"}
    if len(matches) == 1:
        return {"state": "existing", "author_ids": [matches[0]["id"]]}
    if request is None:
        return {"state": "review", "reason": "Canonical author requires a direct account profile"}
    host, handle = key.split("/", 1)
    if host == "github.com":
        data = request("https://api.github.com/users/" + quote(handle, safe=""))
        if (not isinstance(data, dict) or data.get("type") != "User"
                or account_key(data.get("html_url"), True) != key
                or str(data.get("login") or "").casefold() != handle
                or type(data.get("id")) is not int or data["id"] != owner_id):
            return {"state": "review", "reason": "GitHub public user identity not confirmed"}
        username, name, bio, avatar = data.get("login"), data.get("name"), data.get("bio"), data.get("avatar_url")
        provider = "GitHub"
    else:
        users = request("https://gitlab.com/api/v4/users", {"username": handle}, gitlab=True)
        matches = [u for u in users if isinstance(u, dict)
                   and account_key(u.get("web_url"), True) == key
                   and str(u.get("username") or "").casefold() == handle
                   and type(u.get("id")) is int and u["id"] == owner_id
                   and u.get("state", "active") == "active"] if isinstance(users, list) else []
        if len(matches) != 1:
            return {"state": "review", "reason": "GitLab public user identity not confirmed"}
        data = matches[0]
        details = request("https://gitlab.com/api/v4/users/" + str(owner_id), gitlab=True)
        if (isinstance(details, dict) and type(details.get("id")) is int and details["id"] == owner_id
                and account_key(details.get("web_url"), True) == key
                and str(details.get("username") or "").casefold() == handle
                and details.get("state", "active") == "active"):
            data = {**data, **details}
        username, name, bio, avatar = data.get("username"), data.get("name"), data.get("bio"), data.get("avatar_url")
        provider = "GitLab"
    aid = slugify(username)
    if not aid or aid in retired or any(a.get("id") == aid or slugify(a.get("name")) == aid for a in authors):
        return {"state": "review", "reason": "Author slug/name collision or retired identifier"}
    try:
        u = urlsplit(str(avatar or ""))
        valid_avatar = u.scheme == "https" and bool(u.hostname) and not u.username and not u.password
    except ValueError:
        valid_avatar = False
    draft = {"id": aid, "name": str(name or username).strip()[:120] or username,
             "bio": str(bio or "").strip() or "Developer",
             "avatar": avatar if valid_avatar else DEFAULT_AVATAR,
             "links": [{"type": "Repository", "name": provider, "url": "https://" + key, "recommended": True}]}
    return {"state": "draft", "author_ids": [aid], "draft": draft, "profile": "https://" + key,
            "note": "Public profile verified; original authorship and publication approval still pending"}
