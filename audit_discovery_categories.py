#!/usr/bin/env python3
"""Read-only audit of category-only blockers against a committed checkpoint.

No upstream candidate requests, no state writes, no publishing. The taxonomy
must be supplied separately, using the official PSVitaAlive categories JSON.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from catalog_schema_v2_compat import to_v1
from discovery_enrichment import classify_source_purpose
from discovery_enrichment_queue import recover_cached_categories, now_utc, CATEGORY_REVISION
from discovery_purpose import purpose_text


def audit(state, candidates, taxonomy):
    index = state.get("publication_queue", {}).get("records", {})
    rows = []
    for key, hint in sorted(index.items()):
        blockers = hint.get("blockers") or []
        if hint.get("state") != "PROMISING" or not blockers or not all(
                b.startswith(("CATEGORY_", "SUBCATEGORY_")) for b in blockers):
            continue
        entry = candidates.get(key)
        if not entry:
            continue
        result = state.get("records", {}).get(key, {}).get("result") or {}
        draft = entry.get("app_draft") or {}
        stored = result.get("category_source") or {}
        same_ref = bool(stored.get("ref") and stored.get("ref") == result.get("ref"))
        description = (stored.get("description") if same_ref else None) or draft.get("description") or ""
        opening = (stored.get("opening") if same_ref else None) or purpose_text(draft.get("long_description") or "")
        proposed = classify_source_purpose("", description, opening,
                       stored.get("release_intro", "") if same_ref else "",
                       stored.get("topics", []) if same_ref else [], entry.get("project_type"), taxonomy)
        rows.append({"key": key, "project": entry.get("project"),
                     "previous_state": (result.get("category") or {}).get("state"),
                     "previous_revision": (result.get("category") or {}).get("classifier_revision"),
                     "proposal": proposed, "blockers": blockers})
    # Simulate the exact production recovery gates in RAM. The caller never
    # saves the modified checkpoint. Source freshness and conflicts still count.
    recovered = set(recover_cached_categories(state, candidates, taxonomy, now_utc()))
    for row in rows:
        row["cache_recovery_eligible"] = row["key"] in recovered
    return {"classifier_revision": CATEGORY_REVISION, "category_only": len(rows),
            "proposal_counts": dict(Counter(row["proposal"]["state"] for row in rows)),
            "cache_recovery_eligible": sum(row["cache_recovery_eligible"] for row in rows),
            "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--taxonomy", required=True)
    parser.add_argument("--state", default="data/discovery/enrichment_state.json")
    parser.add_argument("--candidates", default="data/discovery/candidates.json")
    parser.add_argument("--output", default="category-audit.json")
    args = parser.parse_args()
    load = lambda path: json.loads(Path(path).read_text(encoding="utf-8"))
    taxonomy = to_v1(load(args.taxonomy))
    if not isinstance(taxonomy, list) or not taxonomy:
        raise ValueError("Official taxonomy unavailable")
    report = audit(load(args.state), load(args.candidates), taxonomy)
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("CATEGORY AUDIT", json.dumps({k:v for k,v in report.items() if k != "rows"}, sort_keys=True))
    for row in report["rows"]:
        p = row["proposal"]
        print("CATEGORY CANDIDATE", row["project"], p["state"], p.get("category_id", ""),
              ",".join(p.get("subcategory_ids", [])), "cache_eligible=" + str(row["cache_recovery_eligible"]))


if __name__ == "__main__":
    main()
