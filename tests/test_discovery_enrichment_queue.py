import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import requests
import discover_homebrew as discovery

import discovery_enrichment_queue as q


class QueueTests(unittest.TestCase):
    now = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)

    def setUp(self):
        self.candidates = {key: {"key": key, "project": "dev/" + key, "app_draft": {"name": key}}
                           for key in ("a", "b", "c")}
        self.state = q.reconcile(q.empty_state(), self.candidates)

    def test_vpk_capacity_agrees_in_preflight_queue_and_readiness(self):
        from discovery_vpk import latest_publication_asset, MAX_BYTES, MAX_UNPACKED
        limit = 96 * 1024 * 1024
        self.assertEqual(MAX_BYTES, limit)
        self.assertEqual(MAX_UNPACKED, 256 * 1024 * 1024)
        url = "https://github.com/dev/demo/releases/download/v1/demo.vpk"
        repo = {"id": 123, "full_name": "dev/demo", "fork": False,
                "owner": {"login": "dev", "type": "User"}}
        entry = {"key": "gh:123", "platform": "github", "project": "dev/demo",
                 "project_type": "homebrew", "author_profile": "https://github.com/dev",
                 "app_draft": {"id": "demo", "description": "A Vita demo."}}
        for size in (64 * 1024 * 1024 + 1, limit, limit + 1):
            with self.subTest(size=size):
                release = {"tag_name": "v1", "draft": False, "prerelease": False,
                           "published_at": "2026-11-26T00:00:00Z",
                           "assets": [{"id": 1, "state": "uploaded", "size": size,
                                       "name": "demo.vpk", "browser_download_url": url}]}
                proof = latest_publication_asset(entry, repo, release, now=self.now)
                self.assertEqual(proof["state"] == "verified", size <= limit)
                draft = {**entry["app_draft"], "size": size, "version_date": "2026-11-26",
                         "links": [{"type": "Download", "url": url}]}
                raw = {**entry, "app_draft": draft}
                self.assertEqual(q.publication_priority(raw, self.now), size <= limit)
                r = {"state": "inspected", "vpk": {"state": "verified", "crc_checked": True,
                     "sha256": "a"*64, "bytes_read": size, "url": url}}
                blockers = q.publication_blockers(raw, r, {}, self.now)
                self.assertEqual("VPK_PENDING" in blockers, size > limit)

    def test_official_snapshot_uses_one_immutable_commit(self):
        from preview_discovery_enrichment import official_snapshot
        ref = "a" * 40
        taxonomy = [{"id":"games","subs":[{"id":"game-collection"}]}]
        responses = [{"sha":ref}, taxonomy, [{"id":"game"}], {"apps":{}}, [{"id":"dev"}]]
        with patch.object(discovery, "request", side_effect=responses) as request:
            snapshot, base, cats, _, _, _ = official_snapshot()
        self.assertEqual(snapshot["commit"], ref)
        self.assertEqual(snapshot["taxonomy_sha256"], q.taxonomy_fingerprint(cats))
        self.assertEqual(cats[0]["subcategories"][0]["id"], "game-collection")
        self.assertEqual(len(request.call_args_list), 5)
        for call in request.call_args_list[1:]:
            self.assertTrue(call.args[0].startswith(base))
            self.assertIn("/" + ref + "/", call.args[0])
        self.assertEqual(q.taxonomy_fingerprint(cats), q.taxonomy_fingerprint(list(reversed(cats))))
        with self.assertRaises(ValueError):
            q.taxonomy_fingerprint(cats + cats)

    def test_recheck_old_identity_failures_once_within_existing_budget(self):
        future = (self.now + timedelta(days=1)).isoformat()
        for key, entry in self.candidates.items():
            entry.update(platform="github", project_type="homebrew")
            entry["app_draft"].update(size=123, version_date="2026-11-26", description="Vita homebrew",
                links=[{"type": "Download", "url": f"https://github.com/dev/{key}/releases/download/v1/demo.vpk"}])
            self.state["records"][key].update(state="pending", attempts=1, next_at=future,
                result={"state": "inspected", "publication_preflight": {"state": "verified"},
                        "vpk": {"state": "invalid", "reason": "ValueError: Invalid or mismatched internal Title ID"}})
        self.state["publication_queue"] = {"records": {key: {"state": "PROMISING"} for key in self.candidates}}
        with patch.object(q, "operator_priority", return_value=set()):
            self.assertEqual([k for k, _ in q.choose(self.state, self.candidates, 2, self.now, True)], ["a"])
            self.state["records"]["a"]["result"]["identity_revision"] = q.IDENTITY_REVISION
            self.state["records"]["b"]["result"]["vpk"]["reason"] = "Bad ZIP"
            self.assertEqual([k for k, _ in q.choose(self.state, self.candidates, 2, self.now, True)], ["c"])

    def test_resume_after_persisted_checkpoint(self):
        self.assertEqual([k for k, _ in q.choose(self.state, self.candidates, 1, self.now)], ["a"])
        q.checkpoint(self.state, "a", {"state": "inspected", "readiness": {"required_present": 14}}, self.now)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            q.save_state(path, self.state)
            loaded = q.load_state(path)
        self.assertEqual([k for k, _ in q.choose(loaded, self.candidates, 2, self.now)], ["b", "c"])
        self.assertEqual(loaded["records"]["a"]["result"]["readiness"]["required_present"], 14)

    def test_publication_lane_reserves_capacity_for_historical_candidates(self):
        historical = {"platform":"github","project_type":"homebrew","project":"dev/demo","app_draft":{
            "version_date":"2020-01-01","size":100,"description":"Demo","links":[{"type":"Download","url":"https://github.com/dev/demo/releases/download/v1/demo.vpk"}]}}
        self.candidates["c"].update(historical)
        q.reconcile(self.state,self.candidates)
        self.assertEqual([k for k,_ in q.choose(self.state,self.candidates,2,self.now,prioritize_publication=True)],["c","a"])
        q.checkpoint(self.state,"c",{"state":"inspected"},self.now)
        self.assertEqual([k for k,_ in q.choose(self.state,self.candidates,2,self.now,prioritize_publication=True)],["a","b"])

    def test_operator_priority_respects_first_attempt_and_duplicate_filter(self):
        candidates = {}
        for key in ("gh:1", "gh:2", "gh:3"):
            project = "dev/demo" + key.split(":")[1]
            candidates[key] = {"key": key, "platform": "github", "project_type": "homebrew",
                "project": project, "app_draft": {"version_date": "2020-01-01", "size": 100,
                "description": "Demo", "links": [{"type": "Download",
                "url": "https://github.com/" + project + "/releases/download/v1/demo.vpk"}]}}
        state = q.reconcile(q.empty_state(), candidates)
        def chosen():
            return [key for key, _ in q.choose(state, candidates, 2, self.now, prioritize_publication=True)]
        with patch.object(q, "operator_priority", return_value={"gh:3"}):
            self.assertEqual(chosen(), ["gh:3", "gh:1"])
            state["publication_queue"] = {"records": {"gh:3": {"state": "DUPLICATE"}}}
            self.assertEqual(chosen(), ["gh:1", "gh:2"])
            state.pop("publication_queue")
            state["records"]["gh:3"]["next_at"] = (self.now + timedelta(hours=1)).isoformat()
            self.assertEqual(chosen(), ["gh:1", "gh:2"])
            state["records"]["gh:3"]["next_at"] = ""
            state["records"]["gh:3"]["attempts"] = 1
            self.assertEqual(chosen(), ["gh:1", "gh:2"])

    def test_one_oldest_due_vpk_budget_retry_goes_first(self):
        from discovery_vpk import DOWNLOAD_BUDGET, EXPANSION_BUDGET
        for key, hours, reason in (("b", 4, DOWNLOAD_BUDGET), ("c", 5, EXPANSION_BUDGET)):
            q.checkpoint(self.state, key, {"state": "inspected",
                "vpk": {"state": "deferred", "reason": reason},
                "vpk_asset": {"state": "selected", "size": 68_218_032}}, self.now - timedelta(hours=hours))
        def chosen():
            return [key for key, _ in q.choose(self.state, self.candidates, 2, self.now, prioritize_publication=True)]
        self.assertEqual(chosen(), ["c", "a"])
        self.state["publication_queue"] = {"records": {"c": {"state": "DUPLICATE"}}}
        self.assertEqual(chosen(), ["b", "a"])
        self.state["records"]["b"]["next_at"] = (self.now + timedelta(hours=1)).isoformat()
        self.assertEqual(chosen(), ["a"])

    def test_operator_priority_rechecks_stale_missing_category_once(self):
        key = "gh:3"
        entry = {"key": key, "platform": "github", "project_type": "homebrew",
                 "project": "dev/demo", "app_draft": {"version_date": "2020-01-01", "size": 100,
                 "description": "Demo", "links": [{"type": "Download",
                 "url": "https://github.com/dev/demo/releases/download/v1/demo.vpk"}]}}
        candidates = {key: entry}
        state = q.reconcile(q.empty_state(), candidates)
        url = entry["app_draft"]["links"][0]["url"]
        result = {"state": "inspected",
                  "vpk": {"state": "verified", "tag": "v1", "url": url,
                          "asset_id": 123, "bytes_read": 100, "sha256": "a"*64},
                  "publication_preflight": {"state": "verified", "checked_at": self.now.isoformat(),
                      "asset": {"state": "selected", "tag": "v1", "url": url,
                                "asset_id": 123, "size": 100, "digest": "sha256:" + "a"*64}},
                  "category": {"state": "missing"}}
        # A current source proof isolates taxonomy rechecks from the independent
        # migration path for outdated release evidence.
        self.assertTrue(q.source_proof_matches(result, self.now))
        q.checkpoint(state, key, result, self.now)
        state["publication_queue"] = {"records": {key: {"state": "PROMISING"}}}
        def chosen():
            return [k for k, _ in q.choose(state, candidates, 1, self.now, prioritize_publication=True)]
        with patch.object(q, "operator_priority", return_value={key}):
            self.assertEqual(chosen(), [key])
            result["category"]["classifier_revision"] = q.CATEGORY_REVISION
            self.assertEqual(chosen(), [])
            result["category"].pop("classifier_revision")
            state["publication_queue"]["records"][key]["state"] = "DUPLICATE"
            self.assertEqual(chosen(), [])

    def test_automatic_revision_lane_is_bounded_and_preserves_fresh_candidates(self):
        candidates = {}
        for i in range(8):
            key = f"gh:{i}"
            project = f"dev/demo{i}"
            candidates[key] = {"key": key, "platform": "github", "project_type": "homebrew",
                "project": project, "discovered_at": self.now.isoformat(),
                "app_draft": {"version_date": "2026-11-26", "size": 100, "description": "Demo",
                "links": [{"type": "Download", "url": f"https://github.com/{project}/releases/download/v1/demo.vpk"}]}}
        state = q.reconcile(q.empty_state(), candidates)
        for key in list(candidates)[:6]:
            url = candidates[key]["app_draft"]["links"][0]["url"]
            result = {"state": "inspected", "title": {"state": "high"},
                "vpk": {"state": "verified", "tag": "v1", "url": url, "asset_id": 123,
                        "bytes_read": 100, "sha256": "a"*64, "artwork": {"icon": True}},
                "publication_preflight": {"state": "verified", "checked_at": self.now.isoformat(),
                    "asset": {"state": "selected", "tag": "v1", "url": url, "asset_id": 123, "size": 100}},
                "category": {"state": "missing", "classifier_revision": q.CATEGORY_REVISION-1},
                "author": {"state": "draft"}}
            q.checkpoint(state, key, result, self.now)
        state["publication_queue"] = {"records": {k: {"state": "PROMISING"} for k in candidates}}
        state["publication_queue"]["records"]["gh:5"]["blockers"] = ["CATEGORY_MISSING"]
        with patch.object(q, "operator_priority", return_value=set()):
            chosen = [k for k, _ in q.choose(state, candidates, 5, self.now, prioritize_publication=True)]
            self.assertEqual(len(set(chosen) & {"gh:6", "gh:7"}), 2)
            self.assertEqual(len(set(chosen) & set(list(candidates)[:6])), 2)
            self.assertIn("gh:5", chosen)
            revised = next(k for k in chosen if k not in {"gh:6", "gh:7"})
            q.checkpoint(state, revised, {"state": "deferred"}, self.now)
            self.assertNotIn(revised, [k for k, _ in q.choose(state, candidates, 5, self.now, prioritize_publication=True)])
            state["records"][revised]["budget_deferred"] = False
            state["records"][revised]["result"]["category"]["classifier_revision"] = q.CATEGORY_REVISION
            self.assertNotIn(revised, [k for k, _ in q.choose(state, candidates, 5, self.now, prioritize_publication=True)])
            state["publication_queue"]["records"]["gh:0"]["state"] = "DUPLICATE"
            self.assertNotIn("gh:0", [k for k, _ in q.choose(state, candidates, 5, self.now, prioritize_publication=True)])

    def test_operator_priority_expires(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "priority.json"
            path.write_text('{"schema_version":1,"keys":["gh:3"],"expires_at":"2026-11-28T00:00:00Z"}')
            self.assertEqual(q.operator_priority(self.now, path), {"gh:3"})
            self.assertEqual(q.operator_priority(self.now + timedelta(days=1), path), set())

    def test_recent_promising_and_ready_snapshot(self):
        entry = {"key": "gh:123", "platform": "github", "project_type": "homebrew",
                 "project": "dev/demo", "app_draft": {"id": "demo", "description": "Demo",
                 "version_date": self.now.date().isoformat(), "size": 100,
                 "links": [{"type": "Download", "url": "https://github.com/dev/demo/releases/download/v1/demo.vpk"}]}}
        candidates = {"gh:123": entry}
        state = q.reconcile(q.empty_state(), candidates)
        self.assertTrue(q.publication_priority(entry, self.now))
        result = {"state": "inspected", "title": {"state": "high", "suggestion": "DEMO00001"},
                  "vpk": {"state": "verified", "title_id": "DEMO00001", "crc_checked": True,
                          "bytes_read": 100, "sha256": "a"*64, "artwork": {"icon": True},
                          "url": entry["app_draft"]["links"][0]["url"]},
                  "category": {"state": "suggested", "category_id": "demos", "subcategory_ids": ["other"], "classifier_revision": q.CATEGORY_REVISION},
                  "author": {"state": "draft"}, "requirements": {"state": "no_data"}}
        result["vpk"].update(tag="v1", asset_id=123)
        result["publication_preflight"] = {"state": "verified", "checked_at": self.now.isoformat(),
            "asset": {"state": "selected", "size": 100, "url": result["vpk"]["url"], "tag": "v1", "asset_id": 123}}
        taxonomy = [{"id": "demos", "subcategories": [{"id": "other"}]}]
        self.assertTrue(q.source_proof_matches(result, self.now))
        self.assertFalse(q.source_proof_matches(result, self.now + timedelta(hours=25)))
        self.assertFalse(q.source_proof_matches({**result, "publication_preflight": None}, self.now))
        q.checkpoint(state, "gh:123", result, self.now)
        snap = q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(snap["counts"], {"READY_TO_PUBLISH": 1})
        self.assertEqual(snap["category_only"], 0)
        # Match the receiving importer's strict integer minimum revision.
        for revision in (None, q.CATEGORY_REVISION - 1, "10", True):
            with self.subTest(revision=revision):
                result["category"]["classifier_revision"] = revision
                snap = q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
                self.assertEqual(snap["counts"], {"PROMISING": 1})
                self.assertEqual(snap["records"]["gh:123"]["blockers"], ["CATEGORY_REVISION_STALE"])
                self.assertEqual(snap["category_only"], 1)
                # Missing cached source must not be stamped current; select
                # this verified candidate in the bounded revision retry lane.
                self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [])
                with patch.object(q, "operator_priority", return_value=set()):
                    self.assertEqual([k for k, _ in q.choose(state, candidates, 1, self.now, True)], ["gh:123"])
        result["category"]["classifier_revision"] = q.CATEGORY_REVISION + 1
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)["counts"], {"READY_TO_PUBLISH": 1})
        # Matching source evidence permits offline reclassification without
        # touching package proof, author or retry count.
        result["category"]["classifier_revision"] = q.CATEGORY_REVISION - 1
        result["ref"] = "abc"
        result["category_source"] = {"ref": "abc", "description": "Technical demo for PS Vita", "opening": ""}
        q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), ["gh:123"])
        self.assertEqual(result["category"]["classifier_revision"], q.CATEGORY_REVISION)
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)["counts"], {"READY_TO_PUBLISH": 1})
        self.assertEqual(state["records"]["gh:123"]["attempts"], 1)
        result["category"] = {"state": "missing"}
        snap = q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(snap["category_only"], 1)
        self.assertEqual(snap["blocker_counts"], {"CATEGORY_MISSING": 1})
        self.assertEqual(snap["records"]["gh:123"]["blockers"], ["CATEGORY_MISSING"])
        result["category"] = {"state": "suggested", "category_id": "demos", "subcategory_ids": ["other"], "classifier_revision": q.CATEGORY_REVISION}
        feedback = {"gh:123": {"evidence": q.evidence_key(entry, result), "reason": "upstream_missing",
                              "retry_at": (self.now + timedelta(days=7)).isoformat()}}
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, taxonomy, feedback, self.now)["counts"], {"RETRY_LATER": 1})
        self.assertEqual(q.publication_snapshot(state, candidates, [{"id": "demo"}], {}, taxonomy, now=self.now)["counts"], {"DUPLICATE": 1})
        entry["app_draft"]["version_date"] = "2026-11-26"
        q.reconcile(state, candidates)
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, taxonomy, feedback, self.now)["counts"], {"PROMISING": 1})

    def test_recover_cached_author_without_native_icon(self):
        key = "gh:123"
        entry = {"key":key, "platform":"github", "project_type":"homebrew", "project":"dev/demo",
                 "author_profile":"https://github.com/dev"}
        state = q.reconcile(q.empty_state(), {key: entry})
        result = {"state":"inspected", "vpk":{"state":"verified", "artwork":{"icon":None}},
                  "owner_profile":{"url":entry["author_profile"],"id":123,"fork":False,"group":False},
                  "author":{"state":"review","reason":"Conflicting or retired account"}}
        q.checkpoint(state, key, result, self.now)
        authors = [{"id":"dev","name":"Dev","links":[{"url":entry["author_profile"]}]},
                   {"id":"collab","name":"Collab","links":[{"url":entry["author_profile"]}]}]
        self.assertEqual(q.recover_cached_authors(state,{key:entry},authors,{"authors":{"ids":[]}}), [key])
        self.assertEqual(result["author"]["author_ids"], ["dev"])
        self.assertEqual(q.recover_cached_authors(state,{key:entry},authors,{}), [])
        self.assertNotIn("ICON_PENDING", q.publication_blockers(entry,result,{},self.now))

    def test_cached_category_recovery_preserves_all_publication_gates(self):
        key = "gh:123"
        entry = {"key": key, "platform": "github", "project_type": "homebrew",
            "project": "dev/demo", "app_draft": {"id": "demo", "description": "Native IPTV player for PS Vita",
            "version_date": self.now.date().isoformat(), "size": 100,
            "links": [{"type": "Download", "url": "https://github.com/dev/demo/releases/download/v1/demo.vpk"}]}}
        candidates = {key: entry}
        taxonomy = [{"id": "media", "subcategories": [{"id": "other"}, {"id": "video-player"}]}]
        url = entry["app_draft"]["links"][0]["url"]
        def fixture():
            state = q.reconcile(q.empty_state(), candidates)
            result = {"state": "inspected", "title": {"state": "high", "suggestion": "DEMO00001"},
                "vpk": {"state": "verified", "title_id": "DEMO00001", "crc_checked": True,
                        "bytes_read": 100, "sha256": "a"*64, "artwork": {"icon": True},
                        "url": url, "tag": "v1", "asset_id": 123},
                "category": {"state": "missing", "scores": {}}, "author": {"state": "draft"},
                "requirements": {"state": "no_data"}, "publication_allowed": False,
                "publication_preflight": {"state": "verified", "checked_at": self.now.isoformat(),
                    "asset": {"state": "selected", "size": 100, "url": url, "tag": "v1", "asset_id": 123}}}
            q.checkpoint(state, key, result, self.now)
            return state, result
        state, result = fixture()
        q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [key])
        self.assertEqual(result["category"]["category_id"], "media")
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)["counts"], {"READY_TO_PUBLISH": 1})
        self.assertFalse(result["publication_allowed"])
        self.assertEqual(state["records"][key]["attempts"], 1)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [])
        # Previously attempted under revision 4; a newly recognized port
        # can use its still-current package evidence without another download.
        entry["app_draft"]["description"] = "Android to PS Vita port of Badland 2"
        port_taxonomy = [{"id": "ports", "subcategories": [{"id": "other"}]}]
        state, result = fixture()
        state["records"][key]["category_recovery_revision"] = 4
        q.publication_snapshot(state, candidates, [], {}, port_taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, port_taxonomy, self.now), [key])
        self.assertEqual(result["category"]["classifier_revision"], q.CATEGORY_REVISION)
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, port_taxonomy, now=self.now)["counts"], {"READY_TO_PUBLISH": 1})
        self.assertEqual(state["records"][key]["attempts"], 1)
        entry["app_draft"]["description"] = "Reproductor de vídeo para PS Vita"
        state, result = fixture()
        q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [key])
        self.assertEqual(result["category"]["category_id"], "media")
        self.assertEqual(result["category"]["subcategory_ids"], ["video-player"])
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)["counts"], {"READY_TO_PUBLISH": 1})
        entry["app_draft"]["description"] = "Unknown project for PS Vita"
        state, result = fixture()
        result["ref"] = "abc"
        result["category_source"] = {"ref": "abc", "description": "Reproductor de vídeo para PS Vita", "opening": "", "topics": []}
        q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [key])
        self.assertEqual(result["category"]["classification_source"], "cached_inspected_source")
        entry["app_draft"]["description"] = "Native IPTV player for PS Vita"
        entry["app_draft"]["long_description"] = "An IPTV player for PS Vita. Not for distribution."
        state, result = fixture()
        q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [key])
        self.assertEqual(result["category"]["state"], "suggested")
        self.assertEqual(result["category"]["category_id"], "media")
        self.assertIn("distribution_note", result["category"])
        snap = q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(snap["counts"], {"NEEDS_REVIEW": 1})
        self.assertEqual(snap["records"][key]["reason"], "explicit_distribution_note")
        # Cached safety holds are review, not a fake category or a ready package.
        state, result = fixture()
        result["ref"] = "abc"
        result["category_source"] = {"ref": "abc", "description": "Brick your PS Vita in one click"}
        q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [key])
        self.assertEqual(result["category"]["state"], "target_review")
        snap = q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(snap["records"][key]["reason"], "explicit_device_destruction_claim")
        self.assertEqual(snap["counts"], {"NEEDS_REVIEW": 1})
        # Historical review records gain a category, not publication approval.
        state, result = fixture()
        result["category"] = {"state": "distribution_review", "evidence": {
            "distribution": [{"match": "not for distribution", "source": "developer_source"}]}}
        state["records"][key]["state"] = "review"
        q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)
        self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, self.now), [])
        self.assertEqual(result["category"]["category_id"], "media")
        self.assertEqual(result["category"]["state"], "suggested")
        self.assertIn("distribution_note", result["category"])
        self.assertEqual(q.publication_snapshot(state, candidates, [], {}, taxonomy, now=self.now)["counts"], {"NEEDS_REVIEW": 1})
        entry["app_draft"].pop("long_description")
        for change in ("expired", "ambiguous", "duplicate", "conflicting", "invalid_crc", "review"):
            with self.subTest(change=change):
                state, result = fixture()
                now = self.now + timedelta(hours=25) if change == "expired" else self.now
                if change == "ambiguous":
                    result["category"]["state"] = "ambiguous"
                if change == "conflicting":
                    result["category"]["scores"] = {"networking": 5}
                if change == "invalid_crc":
                    result["vpk"]["crc_checked"] = False
                if change == "review":
                    result["requirements"]["state"] = "review"
                apps = [{"id": "demo"}] if change == "duplicate" else []
                q.publication_snapshot(state, candidates, apps, {}, taxonomy, now=now)
                self.assertEqual(q.recover_cached_categories(state, candidates, taxonomy, now), [])

    def test_v8_rechecks_existing_suggestion_from_same_source(self):
        key = "gh:123"
        entry = {"key": key, "platform": "github", "project_type": "homebrew",
                 "project": "dev/demo", "app_draft": {"id": "demo"}}
        state = q.reconcile(q.empty_state(), {key: entry})
        result = {"state": "inspected", "ref": "abc",
                  "category": {"state": "suggested", "category_id": "ports",
                               "subcategory_ids": ["fps"], "classifier_revision": q.CATEGORY_REVISION - 1},
                  "category_source": {"ref": "abc", "description": "A port for PS Vita of the Android version of the game Example",
                                      "opening": "Runs at 60 FPS."}}
        state["records"][key]["result"] = result
        state["publication_queue"] = {"records": {key: {"state": "READY_TO_PUBLISH"}}}
        taxonomy = [{"id": "ports", "subcategories": [{"id": "fps"}, {"id": "other"}]}]
        self.assertEqual(q.recover_cached_categories(state, {key: entry}, taxonomy, self.now), [key])
        self.assertEqual(result["category"]["subcategory_ids"], ["other"])
        self.assertEqual(result["category"]["classifier_revision"], q.CATEGORY_REVISION)
        self.assertEqual(q.recover_cached_categories(state, {key: entry}, taxonomy, self.now), [])

    def test_retry_backoff_and_fairness(self):
        q.checkpoint(self.state, "a", {"state": "candidate_error"}, self.now)
        self.assertEqual(self.state["records"]["a"]["state"], "retry")
        self.assertEqual([k for k, _ in q.choose(self.state, self.candidates, 3, self.now)], ["b", "c"])
        later = self.now + timedelta(hours=3)
        self.assertEqual([k for k, _ in q.choose(self.state, self.candidates, 3, later)], ["b", "c", "a"])

    def test_budget_deferred_does_not_count_attempt(self):
        q.checkpoint(self.state, "a", {"state": "deferred"}, self.now)
        self.assertEqual(self.state["records"]["a"]["attempts"], 0)
        self.assertEqual([k for k, _ in q.choose(self.state, self.candidates, 3, self.now)], ["b", "c"])

    def test_changed_candidate_resets_and_removed_candidate_pruned(self):
        q.checkpoint(self.state, "a", {"state": "inspected"}, self.now)
        self.candidates["a"]["app_draft"]["name"] = "new"
        del self.candidates["b"]
        q.reconcile(self.state, self.candidates)
        self.assertEqual(self.state["records"]["a"]["state"], "new")
        self.assertNotIn("b", self.state["records"])

    def test_corrupt_checkpoint_is_not_silently_reset(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            path.write_text('{"schema_version":99,"records":{}}')
            with self.assertRaises(ValueError):
                q.load_state(path)

    def test_metadata_complete_is_not_publication_permission(self):
        result = {"state": "inspected", "readiness": {"metadata_complete": True},
                  "vpk": {"state": "verified"}, "publication_allowed": False}
        q.checkpoint(self.state, "a", result, self.now)
        self.assertEqual(self.state["records"]["a"]["state"], "metadata_complete")
        self.assertFalse(self.state["records"]["a"]["result"]["publication_allowed"])

    def test_cache_requires_current_digest_and_identity(self):
        prior = {"state": "verified", "crc_checked": True, "title_id": "DEMO00001",
                 "asset_id": 123, "tag": "v1", "url": "https://github.com/dev/demo/releases/download/v1/demo.vpk",
                 "bytes_read": 42, "sha256": "a"*64}
        asset = {"state": "selected", "asset_id": 123, "tag": "v1", "url": prior["url"],
                 "size": 42, "digest": "sha256:" + "a"*64}
        record = {"result": {"vpk": prior}}
        self.assertTrue(q.cached_vpk(record, asset, "DEMO00001")["cache_hit"])
        for change in ({"digest": None}, {"digest": "sha256:" + "b"*64}, {"asset_id": 124}, {"size": 43}, {"tag": "v2"}):
            self.assertIsNone(q.cached_vpk(record, {**asset, **change}))
        self.assertIsNone(q.cached_vpk(record, asset, "OTHER0001"))



class QuotaTests(unittest.TestCase):
    def setUp(self):
        for key, value in (("REQUEST_COUNT", 0), ("LOW_RATE_LIMIT", False),
                           ("RATE_RESERVE", 30), ("RATE_REMAINING", None),
                           ("RATE_RESET", None), ("RATE_STOP_REASON", "")):
            p = patch.object(discovery, key, value)
            p.start()
            self.addCleanup(p.stop)

    def response(self, status, remaining, text="{}", extra=None):
        r = requests.Response()
        r.status_code = status
        r.url = "https://api.github.com/repos/dev/demo"
        r._content = text.encode()
        r.headers.update({"X-RateLimit-Remaining": str(remaining),
                          "X-RateLimit-Reset": "1795806000", **(extra or {})})
        return r

    def test_forbidden_repository_is_not_global_rate_limit(self):
        with patch.object(discovery.HTTP, "get", return_value=self.response(403, 500, '{"message":"Forbidden"}')):
            with self.assertRaises(requests.HTTPError):
                discovery.request("https://api.github.com/repos/dev/demo")
        self.assertFalse(discovery.LOW_RATE_LIMIT)
        self.assertEqual(discovery.REQUEST_COUNT, 1)

    def test_real_rate_limit_stops_and_reports_reset(self):
        with patch.object(discovery.HTTP, "get", return_value=self.response(403, 0, '{"message":"API rate limit exceeded"}')):
            with self.assertRaises(discovery.DiscoveryBudgetReached):
                discovery.request("https://api.github.com/repos/dev/demo")
        self.assertTrue(discovery.quota_status()["rate_limited"])
        self.assertEqual(discovery.quota_status()["remaining"], 0)
        self.assertTrue(discovery.quota_status()["reset_at"])

    def test_reserve_blocks_next_call_without_network(self):
        with patch.object(discovery.HTTP, "get", return_value=self.response(200, 30)) as get:
            discovery.request("https://api.github.com/repos/dev/demo")
            with self.assertRaises(discovery.DiscoveryBudgetReached):
                discovery.request("https://api.github.com/repos/dev/other")
            self.assertEqual(get.call_count, 1)

    def test_secondary_throttle_with_remaining_quota(self):
        with patch.object(discovery.HTTP, "get", return_value=self.response(429, 500, extra={"Retry-After": "60"})):
            with self.assertRaises(discovery.DiscoveryBudgetReached):
                discovery.request("https://api.github.com/repos/dev/demo")
        self.assertTrue(discovery.LOW_RATE_LIMIT)

    def test_network_failure_counts_attempt(self):
        with patch.object(discovery.HTTP, "get", side_effect=requests.Timeout):
            with self.assertRaises(requests.Timeout):
                discovery.request("https://api.github.com/repos/dev/demo")
        self.assertEqual(discovery.REQUEST_COUNT, 1)

    def test_public_raw_request_never_sends_provider_token(self):
        with patch.dict(discovery.HEADERS, {"Authorization": "Bearer synthetic-fixture"}):
            with patch.object(discovery.HTTP, "get", return_value=self.response(200, 500)) as get:
                discovery.request("https://raw.githubusercontent.com/dev/demo/main/file.json")
                self.assertNotIn("Authorization", get.call_args.kwargs["headers"])



class OptimizationTests(unittest.TestCase):
    now = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)

    def test_quota_pause_survives_checkpoint_and_expires(self):
        state = q.empty_state()
        reset = self.now + timedelta(minutes=12)
        q.apply_quota_pause(state, {"rate_limited": True, "reset_at": reset.isoformat()}, self.now)
        self.assertTrue(q.paused(state, self.now))
        self.assertTrue(q.paused(state, reset))
        self.assertFalse(q.paused(state, reset + timedelta(seconds=61)))
        q.apply_quota_pause(state, {"rate_limited": False}, reset)
        self.assertNotIn("resume_at", state)

    def test_public_profile_cache_matches_numeric_identity_and_expires(self):
        state = q.empty_state()
        calls = []
        url = "https://api.github.com/users/demo"
        def request(url):
            calls.append(url)
            return {"id": 12, "type": "User", "login": "demo", "html_url": "https://github.com/demo",
                    "name": "Demo", "private_field": "must not persist"}
        lookup = q.profile_request(state, {"id": 12}, request, self.now)
        lookup(url)
        cached = q.profile_request(state, {"id": 12}, request, self.now)(url)
        self.assertEqual(cached["id"], 12)
        self.assertNotIn("private_field", cached)
        self.assertEqual(len(calls), 1)
        q.profile_request(state, {"id": 99}, request, self.now)(url)
        self.assertEqual(len(calls), 2)
        q.profile_request(state, {"id": 12}, request, self.now + timedelta(days=8))(url)
        self.assertEqual(len(calls), 3)

    def test_raw_is_bounded_and_does_not_use_core_quota_or_token(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value = response
        response.status_code = 200
        response.headers = {}
        response.iter_content.return_value = iter([b"hello", b" world"])
        with patch.object(discovery.HTTP, "get", return_value=response) as get, patch.object(discovery, "REQUEST_COUNT", 0), patch.object(discovery, "RAW_REQUEST_COUNT", 0), patch.object(discovery, "CORE_REQUEST_COUNT", 0), patch.object(discovery, "LOW_RATE_LIMIT", True):
            self.assertEqual(discovery.raw_bytes("dev/demo", "a"*40, "docs/README.md"), b"hello world")
            self.assertEqual(discovery.RAW_REQUEST_COUNT, 1)
            self.assertEqual(discovery.CORE_REQUEST_COUNT, 0)
            self.assertNotIn("Authorization", get.call_args.kwargs["headers"])
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            response.iter_content.return_value = iter([b"123456"])
            self.assertIsNone(discovery.raw_bytes("dev/demo", "a"*40, "README.md", 5))
            with self.assertRaises(ValueError):
                discovery.raw_bytes("dev/demo", "a"*40, "../secret")
            self.assertEqual(get.call_count, 2)



from datetime import datetime, timezone
import unittest
from unittest.mock import patch

import requests
import preview_discovery_enrichment as preview
from discovery_vpk import latest_publication_asset
from initial_release_channel import initial_prerelease, prerelease_label, PRERELEASE_QUERY


def release(tag, day, pre=True, assets=1):
    return {"draft": False, "prerelease": pre, "tag_name": tag,
            "published_at": f"2026-12-{day:02}T00:00:00Z",
            "assets": [{"id": i+1, "size": 500, "state": "uploaded", "name": f"demo{i}.vpk",
                        "browser_download_url": f"https://github.com/dev/demo/releases/download/{tag}/demo{i}.vpk"}
                       for i in range(assets)]}


class ReleaseChannel(unittest.TestCase):
    def test_select_latest_by_publication_with_safe_evidence(self):
        now = datetime(2026, 12, 3, tzinfo=timezone.utc)
        old, new = release("0.1-beta", 1), release("v0.2", 2)
        self.assertEqual(initial_prerelease([old, new], now), new)
        for bad in ([old, release("v1", 2, False)], [new, {**old, "published_at": ""}],
                    [release("v3", 4)], [new, {**old, "published_at": new["published_at"]}], {},
                    [{**new, "draft": True}]):
            self.assertIsNone(initial_prerelease(bad, now))
        self.assertEqual(prerelease_label("0.2"), "0.2-preview")
        self.assertEqual(prerelease_label("0.2.0-beta.2"), "0.2.0-beta.2")

    def test_stable_wins_prerelease_uses_same_identity_and_package_gates(self):
        now = datetime(2026, 12, 3, tzinfo=timezone.utc)
        entry = {"key": "gh:1", "author_profile": "https://github.com/dev", "project": "dev/demo",
                 "platform": "github", "project_type": "homebrew", "app_draft": {}}
        repo = {"id": 1, "full_name": "dev/demo", "fork": False, "owner": {"type": "User", "login": "dev"}}
        beta = release("v0.2", 2)
        stable = release("v0.1", 1, False)
        self.assertEqual(latest_publication_asset(entry, repo, stable, now, prereleases=[beta])["channel"], "stable")
        result = latest_publication_asset(entry, repo, None, now, prereleases=[beta])
        self.assertEqual(result["channel"], "prerelease_only")
        self.assertEqual(result["draft_update"]["version"], "0.2-preview")
        self.assertEqual(latest_publication_asset(entry, repo, None, now, prereleases=[release("v0.2", 2, assets=2)])["reason"],
                         "no_unique_vpk")
        self.assertEqual(latest_publication_asset(entry, {**repo, "fork": True}, None, now, prereleases=[beta])["state"],
                         "NEEDS_REVIEW")

    def test_only_real_404_queries_prereleases(self):
        entry = {"key": "gh:1", "author_profile": "https://github.com/dev", "project": "dev/demo",
                 "platform": "github", "project_type": "homebrew", "app_draft": {}}
        repo = {"id": 1, "full_name": "dev/demo", "fork": False, "owner": {"type": "User", "login": "dev"}}
        for scenario in ("404", "malformed", "forbidden"):
            calls = []
            def get(url, **kwargs):
                calls.append(url)
                if not url.endswith("/latest"):
                    return []
                if scenario == "404":
                    return kwargs["not_found"]
                if scenario == "malformed":
                    return None
                err = requests.Response()
                err.status_code = 403
                raise requests.HTTPError(response=err)
            with patch.object(preview, "provider_repo", return_value=(repo, "https://api.github.com/repos/dev/demo", "a"*40)), \
                 patch.object(preview.discovery, "request", side_effect=get):
                result = preview.inspect(entry, [], [], [], 1)
            self.assertEqual(result["state"], "source_wait")
            self.assertEqual(any(c.endswith(PRERELEASE_QUERY) for c in calls), scenario == "404")


import unittest
from discovery_enrichment_queue import fingerprint
from discovery_readme_description import readme_description, recover_cached_descriptions, supplement_description


class ReadmeDescription(unittest.TestCase):
    def setUp(self):
        self.ref = 'a'*40
        self.product = 'A lightweight music player for the PlayStation Vita.'
        self.source = {'ref': self.ref, 'opening': self.product, 'readme_paths': ['README.md']}

    def test_description_is_bounded_and_source_bound(self):
        self.assertEqual(readme_description(self.source, self.ref), self.product)
        self.assertEqual(readme_description({**self.source, 'opening': 'Supported platform: PS Vita.\n\n'+self.product}, self.ref), self.product)
        for source, ref in ((self.source, 'b'*40), ({**self.source, 'readme_paths': ['docs/README.md']}, self.ref),
                            ({**self.source, 'opening': 'Download this music player for PlayStation Vita.\n\n'+self.product}, self.ref),
                            ({**self.source, 'opening': 'A player for the PS Vita; run this command.'}, self.ref),
                            ({**self.source, 'opening': 'A tool for PS Vita. https://example.org'}, 'b'*40)):
            self.assertFalse(readme_description(source, ref))
        draft = {'description': 'Original'}
        self.assertIs(supplement_description(draft, self.source, self.ref), draft)

    def test_recovers_only_matching_cache_and_never_refreshes_proof(self):
        key = 'gh:1'
        entry = {'key': key, 'project': 'dev/demo', 'app_draft': {'description': '', 'version': '0.1'}}
        pack = {'state': 'verified'}
        proof = {'checked_at': '2026-01-01T00:00:00Z'}
        result = {'state': 'inspected', 'key': key, 'project': entry['project'], 'ref': self.ref,
                  'category_source': self.source, 'publication_preflight': proof, 'vpk': pack}
        cache = {'fingerprint': 'mismatch', 'result': result}
        state, candidates = {'records': {key: cache}}, {key: entry}
        self.assertEqual(recover_cached_descriptions(state, candidates), [])
        cache['fingerprint'] = fingerprint(entry)
        self.assertEqual(recover_cached_descriptions(state, candidates), [key])
        self.assertEqual(cache['fingerprint'], fingerprint(entry))
        self.assertEqual(entry['app_draft']['description'], self.product)
        self.assertIs(result['vpk'], pack)
        self.assertIs(result['publication_preflight'], proof)
        self.assertEqual(recover_cached_descriptions(state, candidates), [])

if __name__ == "__main__":
    unittest.main()
