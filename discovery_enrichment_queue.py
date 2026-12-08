"""Persistent review-only discovery queue. No canonical catalogue writes.

Candidate keys, not offsets, are the durable identity. Store reports only,
never VPK binaries or credentials. UTC timestamps allow retries across runs.
"""
import hashlib
import json
import os
import tempfile
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from discovery_package_limits import MAX_VPK_BYTES

SCHEMA_VERSION = 1
CATEGORY_REVISION = 26
IDENTITY_REVISION = 1
MAX_RECORDS = 5000
MAX_STATE_BYTES = 32 * 1024 * 1024


def now_utc():
    return datetime.now(timezone.utc)


def fingerprint(entry):
    fields = {k: entry.get(k) for k in ("key", "project", "platform", "author_profile",
              "project_type", "app_draft")} if isinstance(entry, dict) else entry
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode()).hexdigest()


def empty_state():
    return {"schema_version": SCHEMA_VERSION, "records": {}}


def load_state(path):
    path = Path(path)
    if not path.exists():
        return empty_state()
    if path.stat().st_size > MAX_STATE_BYTES:
        raise ValueError("Enrichment checkpoint exceeds size limit")
    state = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or state.get("schema_version") != SCHEMA_VERSION
            or not isinstance(state.get("records"), dict) or len(state["records"]) > MAX_RECORDS
            or any(not isinstance(v, dict) for v in state["records"].values())):
        raise ValueError("Invalid enrichment checkpoint; do not silently reset")
    return state


def save_state(path, state):
    path = Path(path)
    raw = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode()
    if len(raw) > MAX_STATE_BYTES:
        raise ValueError("Enrichment checkpoint exceeds size limit")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".enrichment-", delete=False) as handle:
            temp = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def reconcile(state, candidates):
    if len(candidates) > MAX_RECORDS:
        raise ValueError("Candidate inventory exceeds queue capacity")
    records = state["records"]
    # Remove candidates no longer present in the official discovery inventory.
    for key in list(records):
        if key not in candidates:
            del records[key]
    for key, entry in candidates.items():
        mark = fingerprint(entry)
        previous = records.get(key, {})
        if previous.get("fingerprint") != mark:
            records[key] = {"fingerprint": mark, "attempts": 0, "state": "new",
                            "next_at": "", "last_at": ""}
    return state


def due(record, now):
    value = record.get("next_at")
    if not value:
        return True
    return datetime.fromisoformat(value) <= now


def publication_priority(entry, now):
    """Cheap whole-inventory filter; includes historical and recent releases."""
    if (entry.get("platform") != "github" or entry.get("project_type") != "homebrew"
            or entry.get("lineage_is_fork") is True):
        return False
    draft = entry.get("app_draft") or {}
    try:
        project = entry.get("project", "")
        prefix = "https://github.com/" + project.casefold() + "/releases/download/"
        return (bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", project))
                and date.fromisoformat(draft["version_date"]) <= now.date()
                and type(draft.get("size")) is int and 0 < draft["size"] <= MAX_VPK_BYTES
                and isinstance(draft.get("description"), str) and bool(draft["description"].strip())
                and any(l.get("type") == "Download" and str(l.get("url", "")).casefold().startswith(prefix)
                        and str(l.get("url", "")).casefold().endswith(".vpk")
                        for l in draft.get("links", []) if isinstance(l, dict)))
    except (ValueError, TypeError, KeyError):
        return False


def evidence_key(entry, result):
    vpk = result.get("vpk") or {}
    fields = {"fingerprint": fingerprint(entry),
              "package": {k: vpk.get(k) for k in ("tag", "url", "sha256", "title_id", "bytes_read")},
              "category": result.get("category"), "author": result.get("author"),
              "requirements": result.get("requirements")}
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode()).hexdigest()


def source_proof_matches(result, now):
    proof = result.get("publication_preflight") or {}
    asset = proof.get("asset") or {}
    vpk = result.get("vpk") or {}
    try:
        age = now - datetime.fromisoformat(proof["checked_at"])
    except (TypeError, ValueError, KeyError):
        return False
    return (proof.get("state") == "verified" and proof.get("channel", "stable") in ("stable", "prerelease_only")
            and timedelta(0) <= age <= timedelta(hours=24)
            and asset.get("state") == "selected"
            and isinstance(asset.get("tag"), str) and bool(asset["tag"])
            and isinstance(asset.get("url"), str) and bool(asset["url"])
            and type(asset.get("asset_id")) is int and asset["asset_id"] > 0
            and asset.get("tag") == vpk.get("tag") and asset.get("url") == vpk.get("url")
            and asset.get("size") == vpk.get("bytes_read")
            and asset.get("asset_id") == vpk.get("asset_id")
            and (not asset.get("digest") or asset["digest"] == "sha256:" + str(vpk.get("sha256", ""))))


def category_revision_current(category):
    """Match PSVitaAlive MIN_CLASSIFIER_REVISION; absent/malformed is stale."""
    revision = category.get("classifier_revision")
    return type(revision) is int and revision >= CATEGORY_REVISION


def taxonomy_fingerprint(taxonomy):
    """Validate the canonical ID graph and fingerprint it independent of order."""
    if not isinstance(taxonomy, list) or not taxonomy:
        raise ValueError("Official taxonomy unavailable")
    graph = {}
    for category in taxonomy:
        if not isinstance(category, dict):
            raise ValueError("Invalid canonical category")
        cid = category.get("id")
        subs = category.get("subcategories")
        if not isinstance(cid, str) or not cid or cid in graph or not isinstance(subs, list):
            raise ValueError("Invalid or duplicate canonical category")
        ids = [s.get("id") if isinstance(s, dict) else None for s in subs]
        if any(not isinstance(s, str) or not s for s in ids) or len(ids) != len(set(ids)):
            raise ValueError("Invalid or duplicate canonical subcategory")
        graph[cid] = sorted(ids)
    return hashlib.sha256(json.dumps(graph, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def publication_blockers(entry, result, allowed, now):
    """Diagnostic mirror of READY gates, never publication authorization."""
    draft = entry.get("app_draft") or {}
    vpk, title, cat = (result.get(k) or {} for k in ("vpk", "title", "category"))
    author, req = (result.get(k) or {} for k in ("author", "requirements"))
    tid, app_id = vpk.get("title_id"), draft.get("id")
    blockers = []
    if not source_proof_matches(result, now):
        blockers.append("SOURCE_PROOF_PENDING_OR_EXPIRED")
    if result.get("state") != "inspected":
        blockers.append("INSPECTION_PENDING")
    if (title.get("state") != "high" or not isinstance(tid, str)
            or not re.fullmatch(r"[A-Z0-9]{9}", tid) or title.get("suggestion") != tid):
        blockers.append("TITLE_ID_PENDING")
    if (vpk.get("state") != "verified" or vpk.get("crc_checked") is not True
            or not re.fullmatch(r"[a-f0-9]{64}", str(vpk.get("sha256", "")))
            or type(vpk.get("bytes_read")) is not int or not 0 < vpk["bytes_read"] <= MAX_VPK_BYTES):
        blockers.append("VPK_PENDING")
    if cat.get("state") != "suggested":
        blockers.append({"ambiguous": "CATEGORY_AMBIGUOUS", "target_review": "TARGET_REVIEW"}
                        .get(cat.get("state"), "CATEGORY_MISSING"))
    elif cat.get("category_id") not in allowed:
        blockers.append("CATEGORY_INVALID")
    elif not category_revision_current(cat):
        blockers.append("CATEGORY_REVISION_STALE")
    elif (not (cat.get("subcategory_ids") or "other" in allowed.get(cat.get("category_id"), set()))
          or not set(cat.get("subcategory_ids") or []) <= allowed.get(cat.get("category_id"), set())):
        blockers.append("SUBCATEGORY_INVALID_OR_MISSING")
    if author.get("state") not in ("existing", "draft"):
        blockers.append("AUTHOR_PENDING")
    if req.get("state") == "review":
        blockers.append("REQUIREMENTS_REVIEW")
    if not publication_priority(entry, now):
        blockers.append("PRIORITY_OR_RELEASE_AGE")
    if not isinstance(app_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,70}", app_id):
        blockers.append("APP_ID_INVALID")
    if not any(l.get("type") == "Download" and l.get("url") == vpk.get("url")
               for l in draft.get("links", []) if isinstance(l, dict)):
        blockers.append("DOWNLOAD_LINK_PENDING")
    return blockers


def publication_snapshot(state, candidates, apps, registry, taxonomy, feedback=None, now=None):
    """Materialize readiness for every discovery without additional upstream calls.

    This is a scheduling index, not publication authorization. The canonical
    importer independently checks all metadata, live release and package bytes.
    """
    now = now or now_utc()
    feedback = feedback or {}
    ids = {a.get("id") for a in apps} | set(registry.get("apps", {}).get("ids", []))
    tids = {str(a.get("title_id", "")).upper() for a in apps} | {str(t).upper() for t in registry.get("apps", {}).get("title_ids", [])}
    source_ids = {a.get("source_id") for a in apps if a.get("source_name") == "Orbit"}
    sources = {str(a.get("source_url", "")).rstrip("/").casefold() for a in apps}
    allowed = {c.get("id"): {s.get("id") for s in c.get("subcategories", [])} for c in taxonomy}
    records = {}
    for key, entry in candidates.items():
        record = state["records"].get(key, {})
        draft = entry.get("app_draft") or {}
        mark = fingerprint(entry)
        result = record.get("result", {}) if record.get("fingerprint") == mark else {}
        vpk = result.get("vpk") or {}
        title = result.get("title") or {}
        cat = result.get("category") or {}
        author = result.get("author") or {}
        req = result.get("requirements") or {}
        project = str(entry.get("project", ""))
        tid = vpk.get("title_id")
        app_id = draft.get("id")
        item = {"fingerprint": mark, "sha256": vpk.get("sha256", ""), "state": "DISCOVERED"}
        if (key in source_ids or app_id in ids or
                (project and ("https://github.com/" + project).casefold() in sources) or
                (tid and tid in tids)):
            item["state"] = "DUPLICATE"
        elif (result.get("publication_preflight") or {}).get("state") in ("WAITING_RELEASE", "NEEDS_REVIEW", "RETRY_LATER"):
            proof = result["publication_preflight"]
            item.update(state=proof["state"], reason=proof.get("reason", "source_review"))
        elif cat.get("distribution_note") or cat.get("state") == "distribution_review":
            # Separate explicit public redistribution review from classification.
            item.update(state="NEEDS_REVIEW", reason="explicit_distribution_note")
        elif cat.get("reason") == "explicit_device_destruction_claim":
            item.update(state="NEEDS_REVIEW", reason=cat["reason"])
        elif record.get("state") == "review":
            item["state"] = "NEEDS_REVIEW"
        elif not publication_blockers(entry, result, allowed, now):
            item["state"] = "READY_TO_PUBLISH"
            item["title_id"] = tid
            item["app_id"] = app_id
        elif publication_priority(entry, now):
            item["state"] = "PROMISING"
        elif record.get("state") == "retry":
            item["state"] = "RETRY_LATER"
        elif result:
            item["state"] = "PREPARING"
        prior = feedback.get(key, {})
        if item["state"] not in ("DUPLICATE", "NEEDS_REVIEW") and isinstance(prior, dict) and prior.get("evidence") == evidence_key(entry, result):
            try:
                if datetime.fromisoformat(prior["retry_at"]) > now:
                    item.update(state="RETRY_LATER", reason=prior.get("reason", "retry"), retry_at=prior["retry_at"])
            except (ValueError, TypeError, KeyError):
                pass
        if item["state"] == "PROMISING":
            item["blockers"] = publication_blockers(entry, result, allowed, now)
        records[key] = item
    from collections import Counter
    ready = [item for item in records.values() if item["state"] == "READY_TO_PUBLISH"]
    counts_id = Counter(item["app_id"] for item in ready)
    counts_tid = Counter(item["title_id"] for item in ready)
    for item in ready:
        if counts_id[item["app_id"]] > 1 or counts_tid[item["title_id"]] > 1:
            item["state"] = "NEEDS_REVIEW"
    counts = Counter(item["state"] for item in records.values())
    blocker_counts = Counter(b for item in records.values() for b in item.get("blockers", []))
    category_only = sum(bool(item.get("blockers")) and all(b.startswith(("CATEGORY_", "SUBCATEGORY_")) for b in item["blockers"]) for item in records.values())
    state["publication_queue"] = {"schema_version": 2, "records": records, "counts": dict(counts),
                                  "blocker_counts": dict(blocker_counts), "category_only": category_only}
    return state["publication_queue"]


def recover_cached_authors(state, candidates, authors, registry):
    """Resolve old profile-link conflicts from the current official snapshot.
    No network, no package changes, and no authorization to publish.
    """
    from discovery_author_profiles import author_proposal
    recovered = []
    for key, record in state["records"].items():
        entry = candidates.get(key)
        result = record.get("result") or {}
        owner = result.get("owner_profile") or {}
        previous = result.get("author") or {}
        if (not entry or record.get("fingerprint") != fingerprint(entry)
                or result.get("state") != "inspected"
                or (result.get("vpk") or {}).get("state") != "verified"
                or previous.get("state") != "review"
                or previous.get("reason") != "Conflicting or retired account"
                or owner.get("fork") is not False or owner.get("group") is not False
                or type(owner.get("id")) is not int or owner["id"] <= 0):
            continue
        # Existing matches require no profile fetch; never create one here.
        proposed = author_proposal(entry, owner, authors, registry, lambda url: None)
        if proposed.get("state") == "existing":
            result["author"] = proposed
            recovered.append(key)
    return recovered


def recover_cached_categories(state, candidates, taxonomy, now=None, apps=()):
    """Resolve missing categories from already collected source prose, without I/O.

    Never promote stale/ambiguous evidence or change a package, author, identity
    or source proof. The normal publication snapshot and canonical importer
    still enforce every gate. One pass per classifier revision and fingerprint.
    """
    from discovery_enrichment import classify_source_purpose
    from discovery_purpose import purpose_text, similarity_advice
    now = now or now_utc()
    index = (state.get("publication_queue") or {}).get("records", {})
    recovered = []
    digest = taxonomy_fingerprint(taxonomy)
    for key, record in state["records"].items():
        entry = candidates.get(key)
        result = record.get("result") or {}
        category = result.get("category") or {}
        vpk = result.get("vpk") or {}
        title = result.get("title") or {}
        stored = result.get("category_source") or {}
        if (entry and record.get("fingerprint") == fingerprint(entry)
                and index.get(key, {}).get("state") in {"PROMISING", "READY_TO_PUBLISH"}
                and category.get("state") in {"missing", "suggested", "ambiguous"}
                and (not category_revision_current(category)
                     or (category.get("taxonomy_sha256") != digest
                         and "SUBCATEGORY_INVALID_OR_MISSING" in index.get(key, {}).get("blockers", [])))
                and result.get("state") == "inspected"
                and stored.get("ref") and stored.get("ref") == result.get("ref")
                and not category.get("distribution_note")
                and not record.get("budget_deferred")):
            proposed = classify_source_purpose("", stored.get("description", ""),
                stored.get("opening", ""), stored.get("release_intro", ""),
                stored.get("topics", []), entry.get("project_type"), taxonomy)
            # Re-evaluate previous suggestions against the same immutable source.
            # A weaker result may revoke a stale suggestion, never retain it as ready.
            # Missing/ambiguous records still follow the guarded recovery below.
            if (category.get("state") == "suggested"
                    and category.get("taxonomy_sha256") != digest
                    and "SUBCATEGORY_INVALID_OR_MISSING" in index.get(key, {}).get("blockers", [])
                    and proposed.get("subcategory_ids") in ([], ["other"])):
                continue
            if (category.get("state") == "suggested"
                    or proposed.get("reason") == "explicit_device_destruction_claim" or
                    (proposed.get("classification_source", "").startswith(
                        ("v71_", "v8_", "v11_", "v12_", "v15_", "v16_", "v17_", "v18_", "v20_", "v21_", "v22_", "v23_", "v24_", "v25_", "v26_"))
                     and proposed.get("state") == "suggested" and not proposed.get("distribution_note"))):
                proposed["classifier_revision"] = CATEGORY_REVISION
                proposed["taxonomy_sha256"] = digest
                result["category"] = proposed
                recovered.append(key)
                continue
        # Migrate only the old special category state. Preserve the source
        # note and review hold, but recover the technical category separately.
        if (entry and record.get("fingerprint") == fingerprint(entry)
                and category.get("state") == "distribution_review"):
            draft = entry.get("app_draft") or {}
            stored = result.get("category_source") or {}
            same_ref = bool(stored.get("ref") and stored.get("ref") == result.get("ref"))
            description = (stored.get("description") if same_ref else None) or draft.get("description") or ""
            opening = (stored.get("opening") if same_ref else None) or purpose_text(draft.get("long_description") or "")
            migrated = classify_source_purpose("", description[:1800], opening[:3600],
                stored.get("release_intro", "") if same_ref else "",
                stored.get("topics", []) if same_ref else [], entry.get("project_type"), taxonomy)
            notes = (category.get("evidence") or {}).get("distribution") or []
            migrated["distribution_note"] = (migrated.get("distribution_note")
                or (notes[0] if notes else {"source": "previous_explicit_distribution_review"}))
            migrated["classifier_revision"] = CATEGORY_REVISION
            migrated["classification_source"] = "migrated_preservation_note"
            result["category"] = migrated
            # Never remove an existing review or grant a publication state.
            continue
        if (not entry or record.get("fingerprint") != fingerprint(entry)
                or index.get(key, {}).get("state") != "PROMISING"
                or record.get("state") != "pending" or record.get("budget_deferred")
                or result.get("state") != "inspected" or category.get("state") != "missing"
                or (record.get("category_recovery_revision") == CATEGORY_REVISION
                    and record.get("category_recovery_taxonomy") == digest)
                or not publication_priority(entry, now) or not source_proof_matches(result, now)
                or vpk.get("state") != "verified" or vpk.get("crc_checked") is not True
                or not re.fullmatch(r"[a-f0-9]{64}", str(vpk.get("sha256", "")))
                or not re.fullmatch(r"[A-Z0-9]{9}", str(vpk.get("title_id", "")))
                or title.get("state") != "high" or title.get("suggestion") != vpk.get("title_id")
                or (result.get("author") or {}).get("state") not in ("existing", "draft")
                or (result.get("requirements") or {}).get("state") == "review"):
            continue
        # Only use recorded source prose, not the project name, which may
        # contain misleading keywords. Keep the previous live classifier's
        # evidence if it indicates another substantive purpose.
        draft = entry.get("app_draft") or {}
        description = draft.get("description") or ""
        long_description = draft.get("long_description") or ""
        if not isinstance(description, str) or not isinstance(long_description, str):
            continue
        record["category_recovery_revision"] = CATEGORY_REVISION
        record["category_recovery_taxonomy"] = digest
        stored = result.get("category_source") or {}
        use_stored = bool(stored.get("ref") and stored.get("ref") == result.get("ref"))
        if use_stored:
            description = stored.get("description") or description
            long_description = stored.get("opening") or purpose_text(long_description)
        else:
            long_description = purpose_text(long_description)
        proposed = classify_source_purpose("", description[:1800], long_description[:3600],
            stored.get("release_intro", "") if use_stored else "",
            stored.get("topics", []) if use_stored else [], entry.get("project_type"), taxonomy)
        if proposed.get("state") != "suggested" and apps and index.get(key, {}).get("blockers") == ["CATEGORY_MISSING"]:
            result["category_similarity_advice"] = similarity_advice(description, long_description, apps, taxonomy)
        if proposed.get("distribution_note"):
            category["distribution_note"] = proposed["distribution_note"]
        cid = proposed.get("category_id")
        if proposed.get("state") != "suggested" or any(
                k != cid and score >= 5 for k, score in (category.get("scores") or {}).items()):
            continue
        proposed["classifier_revision"] = CATEGORY_REVISION
        proposed["taxonomy_sha256"] = digest
        proposed["classification_source"] = "cached_inspected_source" if use_stored else "cached_source_prose"
        result["category"] = proposed
        recovered.append(key)
    return recovered


def operator_priority(now, path=None):
    """Optional, expiring maintainer request; scheduling only, never approval."""
    path = Path(path or "data/discovery/operator_priority.json")
    if not path.exists():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    keys = data["keys"]
    expiry = datetime.fromisoformat(data["expires_at"])
    if (data.get("schema_version") != 1 or not isinstance(keys, list)
            or len(keys) > 5 or any(not isinstance(k, str) or not re.fullmatch(r"gh:[0-9]+", k) for k in keys)
            or expiry.tzinfo is None):
        raise ValueError("Invalid operator priority request")
    return set(keys) if now < expiry else set()


def needs_large_vpk_turn(record):
    from discovery_vpk import DOWNLOAD_BUDGET, EXPANSION_BUDGET
    result = record.get("result") or {}
    vpk, asset = result.get("vpk") or {}, result.get("vpk_asset") or {}
    size = asset.get("size")
    return (vpk.get("state") == "deferred"
            and vpk.get("reason") in (DOWNLOAD_BUDGET, EXPANSION_BUDGET)
            and asset.get("state") == "selected"
            and type(size) is int and 0 < size <= MAX_VPK_BYTES)


def choose(state, candidates, limit, now=None, prioritize_publication=False):
    """Rotate by last attempt; prefer nearly complete candidates among equal age."""
    now = now or now_utc()
    rows = []
    requested = operator_priority(now) if prioritize_publication else set()
    category_rechecks = set()
    automatic_rechecks = set()
    identity_rechecks = set()
    prerelease_rechecks = set()
    fresh = set()
    index = (state.get("publication_queue") or {}).get("records", {})
    for key, record in state["records"].items():
        hint = index.get(key, {})
        result = record.get("result") or {}
        if record.get("budget_deferred") and not due(record, now):
            continue
        category = result.get("category") or {}
        proof = result.get("publication_preflight") or {}
        # Refresh expired evidence early only when it can help publish, or when
        # migrating records with no previous source proof. Missing categories
        # use the revision lane or their ordinary retry schedule.
        migration = (prioritize_publication and hint.get("state") in ("PROMISING", "RETRY_LATER")
                     and (hint.get("state") != "RETRY_LATER" or hint.get("reason") == "release_changed")
                     and (result.get("vpk") or {}).get("state") == "verified"
                     and not source_proof_matches(result, now)
                     and (not proof.get("checked_at") or category.get("state") == "suggested"
                          or hint.get("reason") == "release_changed"))
        if prioritize_publication and (hint.get("state") == "DUPLICATE" or
                (hint.get("state") == "RETRY_LATER" and hint.get("retry_at") and not migration)):
            continue
        # One revision-aware retry, not a reset of the queue. Automatic retries
        # require a verified package, high-confidence identity and author.
        revision_due = (prioritize_publication and record.get("state") in ("pending", "metadata_complete")
            and hint.get("state") in ("PROMISING", "READY_TO_PUBLISH")
            and result.get("state") == "inspected" and (result.get("vpk") or {}).get("state") == "verified"
            and category.get("state") in ("missing", "ambiguous", "suggested")
            and not category_revision_current(category)
            and publication_priority(candidates[key], now))
        automatic = (revision_due
            and (result.get("title") or {}).get("state") == "high"
            and (result.get("author") or {}).get("state") in ("existing", "draft")
            and (result.get("requirements") or {}).get("state") != "review")
        category_recheck = revision_due and (key in requested or automatic)
        # Retry older identity failures once through the existing bounded
        # revision lane. A real mismatch is still rejected on reinspection.
        vpk = result.get("vpk") or {}
        identity_recheck = (prioritize_publication and record.get("state") == "pending"
            and hint.get("state") == "PROMISING" and result.get("state") == "inspected"
            and result.get("identity_revision") != IDENTITY_REVISION
            and proof.get("state") == "verified" and publication_priority(candidates[key], now)
            and vpk.get("state") == "invalid"
            and vpk.get("reason") == "ValueError: Invalid or mismatched internal Title ID")
        if identity_recheck:
            identity_rechecks.add(key)
        if automatic or identity_recheck:
            automatic_rechecks.add(key)
        if prioritize_publication and not record.get("attempts") and publication_priority(candidates[key], now):
            try:
                age = now - datetime.fromisoformat(candidates[key]["discovered_at"])
                if timedelta(0) <= age <= timedelta(days=7):
                    fresh.add(key)
            except (ValueError, TypeError, KeyError):
                pass
        prerelease_recheck = (prioritize_publication and hint.get("state") == "WAITING_RELEASE"
                              and proof.get("reason") == "no_stable_release"
                              and proof.get("channel_policy") != 2
                              and publication_priority(candidates[key], now))
        if not due(record, now) and not migration and not category_recheck and not prerelease_recheck and not identity_recheck:
            continue
        if prerelease_recheck and not due(record, now):
            prerelease_rechecks.add(key)
        if category_recheck:
            category_rechecks.add(key)
        readiness = record.get("result", {}).get("readiness", {})
        present = readiness.get("required_present", 0)
        # Never-attempted first, then oldest attempted: no candidate monopolizes retries.
        rows.append(("" if migration else record.get("last_at", ""), -present - (100 if migration else 0), key))
    rows.sort()
    if prioritize_publication:
        # Reserve 80% for promising candidates; keep a fair exploration lane.
        # Ready candidates already have evidence and need not monopolize it.
        index = (state.get("publication_queue") or {}).get("records", {})
        capacity = max(1, limit*4//5)
        eligible = [row for row in rows if publication_priority(candidates[row[2]], now)
                    and (index.get(row[2], {}).get("state", "PROMISING") == "PROMISING" or row[2] in automatic_rechecks or row[1] < -100)]
        # Reserve at most 40% for revision recovery and 20% for new discoveries,
        # then fill the original publication lane by age. Keep the exploration lane.
        recent = [row for row in eligible if row[2] in fresh][:max(1, limit//5)]
        def category_only(row):
            blockers = index.get(row[2], {}).get("blockers") or []
            return bool(blockers) and all(b.startswith(("CATEGORY_", "SUBCATEGORY_")) for b in blockers)
        revision_candidates = [row for row in eligible if row[2] in automatic_rechecks]
        revision_candidates.sort(key=lambda row: (not category_only(row), row))
        revision_capacity = min(max(1, limit*2//5), max(0, capacity-len(recent)))
        # Set aside at most three of the already-reserved revision slots so
        # older package identity errors are not starved by category retries.
        identity_first = [row for row in revision_candidates if row[2] in identity_rechecks][:min(3, revision_capacity)]
        revision = (identity_first + [row for row in revision_candidates
                    if row not in identity_first])[:revision_capacity]
        early = {row[2] for row in revision}
        # Do not let early retries spill over their reserved capacity.
        rows = [row for row in rows if row[2] not in automatic_rechecks
                or row[2] in early or row[2] in requested or due(state["records"][row[2]], now)]
        eligible = [row for row in eligible if row in rows]
        priority = recent + revision
        used = {row[2] for row in priority}
        remaining = [row for row in eligible if row[2] not in used]
        remaining.sort(key=lambda row: (not category_only(row), row))
        priority += remaining[:max(0, capacity-len(priority))]
        keys = {row[2] for row in priority}
        # Spend at most one exploration slot retrying old stable-only
        # waits early, not the entire batch on migration.
        waiting = next((row for row in rows if row[2] in prerelease_rechecks and row[2] not in keys), None)
        if waiting is not None and len(priority) < limit:
            priority.append(waiting)
            keys.add(waiting[2])
        rows = priority + [row for row in rows if row[2] not in keys and row[2] not in prerelease_rechecks]
        # Reserve at most one slot for a requested, unattempted promising candidate.
        # The ordinary due/duplicate/feedback filters above still apply.
        selected = next((row for row in rows if row[2] in requested
                         and (state["records"][row[2]].get("attempts", 0) == 0 or row[2] in category_rechecks)
                         and publication_priority(candidates[row[2]], now)
                         and index.get(row[2], {}).get("state", "PROMISING") == "PROMISING"), None)
        if selected is not None:
            rows = [selected] + [row for row in rows if row[2] != selected[2]]
        # Reserve one slot for the oldest eligible size-deferred verification.
        # Keep the same total round budget and the normal slots behind it.
        large = next((row for row in sorted(rows) if due(state["records"][row[2]], now)
                      and needs_large_vpk_turn(state["records"][row[2]])), None)
        if large is not None:
            rows = [large] + [row for row in rows if row[2] != large[2]]
    return [(key, candidates[key]) for _, _, key in rows[:limit]]


def checkpoint(state, key, result, now=None, quota=None):
    now = now or now_utc()
    record = state["records"][key]
    attempts = record.get("attempts", 0)
    status = result.get("state")
    if status == "deferred":
        # Global budget is not a failed candidate attempt; rotate this round.
        record["last_at"] = now.isoformat()
        record["next_at"] = (quota_resume(quota, now) or now + timedelta(minutes=30)).isoformat()
        record["budget_deferred"] = True
        return
    record.pop("budget_deferred", None)
    attempts += 1
    title = result.get("title", {})
    vpk = result.get("vpk", {})
    category = result.get("category", {})
    readiness = result.get("readiness", {})
    if status == "source_wait":
        proof = result.get("publication_preflight") or {}
        stage = "review" if proof.get("state") == "NEEDS_REVIEW" else "retry"
        delay = timedelta(days=7) if proof.get("reason") == "upstream_missing" else timedelta(days=3) if stage == "review" else timedelta(hours=12)
    elif status in {"candidate_error", "internal_error", "partial"} or vpk.get("state") in {"retry", "deferred", "internal_error"}:
        stage = "retry"
        delay = timedelta(hours=min(72, 2 ** min(attempts, 6)))
    elif title.get("state") in {"collision", "retired", "ambiguous"} or category.get("state") in {"target_review", "distribution_review"} or category.get("distribution_note"):
        stage = "review"
        delay = timedelta(days=7)
    elif readiness.get("metadata_complete") and vpk.get("state") == "verified":
        stage = "metadata_complete"
        delay = timedelta(days=3)
    else:
        stage = "pending"
        delay = timedelta(days=1)
    record.update(attempts=attempts, state=stage, last_at=now.isoformat(),
                  next_at=(now + delay).isoformat(), result=result)
    # Even metadata_complete is not approval to publish.


def cached_vpk(record, asset, expected=""):
    """Reuse only if current official API still reports the exact verified digest.

    Without an upstream digest, re-download. Recheck Title ID and catalogue
    collisions on every run. Cache is not final publication authorization.
    """
    if asset.get("state") != "selected" or not asset.get("digest") or type(asset.get("asset_id")) is not int:
        return None
    previous = record.get("result", {}).get("vpk", {})
    tid = previous.get("title_id")
    if (previous.get("state") != "verified" or previous.get("crc_checked") is not True
            or not tid or (expected and tid != expected)
            or previous.get("asset_id") != asset["asset_id"]
            or previous.get("tag") != asset.get("tag")
            or previous.get("url") != asset.get("url")
            or previous.get("bytes_read") != asset.get("size")
            or asset["digest"] != "sha256:" + str(previous.get("sha256", ""))):
        return None
    return {**previous, "cache_hit": True}

def quota_resume(quota, now):
    if not quota or not quota.get("rate_limited"):
        return None
    try:
        reset = datetime.fromisoformat(quota.get("reset_at") or "")
        if reset.tzinfo is not None and now < reset <= now + timedelta(hours=2):
            return reset + timedelta(seconds=60)
    except (TypeError, ValueError):
        pass
    return now + timedelta(minutes=30)


def paused(state, now=None):
    now = now or now_utc()
    value = state.get("resume_at")
    return bool(value and datetime.fromisoformat(value) > now)


def apply_quota_pause(state, quota, now=None):
    resume = quota_resume(quota, now or now_utc())
    if resume is None:
        state.pop("resume_at", None)
    else:
        state["resume_at"] = resume.isoformat()


def summary(state, selected, results=()):
    counts = {}
    for record in state["records"].values():
        stage = record.get("state", "new")
        counts[stage] = counts.get(stage, 0) + 1
    return {"inventory": len(state["records"]), "states": counts,
            "selected_keys": selected,
            "processed_keys": [r["key"] for r in results if r.get("state") != "deferred"],
            "resume_at": state.get("resume_at"), "cached_profiles": len(state.get("profiles", {})),
            "publication_states": (state.get("publication_queue") or {}).get("counts", {})}


def profile_request(state, owner, request, now=None):
    """Cache only verified public GitHub user fields; revalidate official author
    matches and retired IDs through author_proposal on every use.
    """
    now = now or now_utc()
    profiles = state.setdefault("profiles", {})
    if not isinstance(profiles, dict):
        raise ValueError("Invalid profile cache")
    for key, value in list(profiles.items()):
        try:
            if datetime.fromisoformat(value["expires_at"]) <= now:
                del profiles[key]
        except (KeyError, TypeError, ValueError, AttributeError):
            del profiles[key]

    def lookup(url, *args, **kwargs):
        match = re.fullmatch(r"https://api.github.com/users/([a-zA-Z0-9-]{1,39})", url)
        if not match or type(owner.get("id")) is not int:
            return request(url, *args, **kwargs)
        handle = match.group(1).casefold()
        key = str(owner["id"]) + ":" + handle
        cached = profiles.get(key)
        if cached is not None:
            return dict(cached["data"])
        data = request(url, *args, **kwargs)
        if (isinstance(data, dict) and data.get("type") == "User"
                and data.get("id") == owner["id"]
                and str(data.get("login", "")).casefold() == handle
                and len(profiles) < MAX_RECORDS):
            fields = {k: data.get(k) for k in ("id", "type", "login", "html_url", "name", "bio", "avatar_url")}
            profiles[key] = {"expires_at": (now + timedelta(days=7)).isoformat(), "data": fields}
        return data
    return lookup
