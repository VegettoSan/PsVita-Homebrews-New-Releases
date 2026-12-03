import io
import struct
import unittest
import zipfile
from discovery_author_profiles import author_proposal, DEFAULT_AVATAR
from discovery_vpk import select_vpk, validate_package, verify_download, latest_publication_asset


class AuthorTests(unittest.TestCase):
    entry = {"author_profile": "https://github.com/TestDev"}
    owner = {"url": "https://github.com/TestDev", "id": 42, "fork": False, "group": False}
    registry = {"authors": {"ids": []}}

    def test_public_profile_draft_matches_web(self):
        def request(url):
            self.assertEqual(url, "https://api.github.com/users/testdev")
            return {"id": 42, "login": "TestDev", "type": "User", "html_url": self.owner["url"]}
        result = author_proposal(self.entry, self.owner, [], self.registry, request)
        self.assertEqual(result["state"], "draft")
        self.assertEqual(result["draft"], {"id": "testdev", "name": "TestDev", "bio": "Developer",
            "avatar": DEFAULT_AVATAR, "links": [{"type": "Repository", "name": "GitHub",
                "url": "https://github.com/testdev", "recommended": True}]})

    def test_existing_account_reuses_id(self):
        author = {"id": "existing", "links": [{"url": "https://github.com/testdev"}]}
        result = author_proposal(self.entry, self.owner, [author], self.registry, None)
        self.assertEqual(result, {"state": "existing", "author_ids": ["existing"]})

    def test_prefer_direct_personal_profile_over_collaborators(self):
        url = self.entry["author_profile"]
        authors = [{"id": "testdev", "name": "TestDev", "links": [{"url": url}]},
                   {"id": "collaborator", "name": "Collaborator", "links": [{"url": url}]},
                   {"id": "mirror", "name": "Mirror", "links": [{"url": url+"/project"}]}]
        self.assertEqual(author_proposal(self.entry, self.owner, authors, self.registry, None),
                         {"state": "existing", "author_ids": ["testdev"]})
        authors[0]["id"] = "other"
        authors[0]["name"] = "Other"
        self.assertEqual(author_proposal(self.entry, self.owner, authors, self.registry, None)["state"], "review")

    def test_applelo_existing_alias_requires_exact_profile_link(self):
        entry = {"author_profile": "https://github.com/Applelo"}
        owner = {**self.owner, "url": entry["author_profile"]}
        authors = [{"id":"appleio","name":"AppleIo","links":[{"url":owner["url"]}]},
                   {"id":"wth","name":"wth","links":[{"url":owner["url"]}]}]
        self.assertEqual(author_proposal(entry, owner, authors, self.registry, None)["author_ids"], ["appleio"])

    def test_fork_or_owner_mismatch(self):
        for owner in [{**self.owner, "fork": True}, {**self.owner, "url": "https://github.com/other"}]:
            self.assertEqual(author_proposal(self.entry, owner, [], self.registry, None)["state"], "review")

    def test_repo_link_alone_cannot_reuse_a_collaborator_profile(self):
        author = {"id": "collaborator", "links": [{"url": "https://github.com/testdev/project"}]}
        self.assertEqual(author_proposal(self.entry, self.owner, [author], self.registry, None)["state"], "review")

    def test_existing_author_does_not_bypass_lineage_or_provider_id(self):
        author = {"id": "existing", "links": [{"url": self.entry["author_profile"]}]}
        for update in ({"fork": True}, {"group": True}, {"fork": None}, {"id": True}, {"id": 0}):
            with self.subTest(update=update):
                result = author_proposal(self.entry, {**self.owner, **update}, [author], self.registry, None)
                self.assertEqual(result["state"], "review")

    def test_github_user_payload_must_match_handle_and_numeric_id(self):
        profile = {"id": 42, "login": "TestDev", "type": "User", "html_url": self.owner["url"]}
        for change in ({"id": 41}, {"login": "different-handle"}, {"type": "Organization"}):
            result = author_proposal(self.entry, self.owner, [], self.registry, lambda url: {**profile, **change})
            self.assertEqual(result["state"], "review")

    def test_gitlab_profile_must_match_repository_owner_id(self):
        url = "https://gitlab.com/TestDev"
        entry = {"author_profile": url}
        owner = {**self.owner, "url": url}
        events = []

        def request(url, params=None, gitlab=False):
            self.assertTrue(gitlab)
            events.append(url)
            profile = {"id": 42, "username": "testdev", "web_url": entry["author_profile"]}
            return [{**profile, "id": account_id}] if params else {**profile, "name": "Test Developer"}

        account_id = 41
        self.assertEqual(author_proposal(entry, owner, [], self.registry, request)["state"], "review")
        self.assertEqual(events, ["https://gitlab.com/api/v4/users"])
        account_id = 42
        result = author_proposal(entry, owner, [], self.registry, request)
        self.assertEqual(result["state"], "draft")
        self.assertEqual(result["draft"]["name"], "Test Developer")
        self.assertEqual(events[-1], "https://gitlab.com/api/v4/users/42")

    def test_retired_slug(self):
        profile = {"id": 42, "login": "TestDev", "type": "User", "html_url": self.owner["url"]}
        self.assertEqual(author_proposal(self.entry, self.owner, [], {"authors": {"ids": ["testdev"]}},
                         lambda url: profile)["state"], "review")


def package(tid="DEMO00001", eboot=True, extra=None):
    raw = (struct.pack("<4sIIII", b"\0PSF", 0x101, 36, 48, 1)
           + struct.pack("<HHIII", 0, 0x0204, 10, 12, 0)
           + b"TITLE_ID\0\0\0\0" + tid.encode() + b"\0\0\0")
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as z:
        z.writestr("sce_sys/param.sfo", raw)
        if eboot:
            z.writestr("eboot.bin", b"synthetic executable fixture")
        if extra:
            z.writestr(extra, b"x")
    file.seek(0)
    return file


class VpkTests(unittest.TestCase):
    url = "https://github.com/dev/demo/releases/download/v1/demo.vpk"
    entry = {"platform": "github", "project": "dev/demo", "app_draft":
        {"links": [{"type": "Download", "url": url}]}}
    asset = {"name": "demo.vpk", "browser_download_url": url, "size": 1234, "state": "uploaded"}

    def test_unique_release_asset(self):
        release = {"tag_name": "v1", "assets": [self.asset]}
        self.assertEqual(select_vpk(self.entry, [release])["state"], "selected")
        release["assets"].append({**self.asset, "name": "other.vpk"})
        self.assertEqual(select_vpk(self.entry, [release])["state"], "review")

    def test_wrong_repository_or_tag(self):
        self.assertEqual(select_vpk(self.entry, [{"tag_name": "v2", "assets": [self.asset]}])["state"], "review")
        self.assertEqual(select_vpk({**self.entry, "project": "other/demo"},
                         [{"tag_name": "v1", "assets": [self.asset]}])["state"], "review")

    def test_nonnumeric_release_labels_are_not_corrupted(self):
        from discovery_vpk import release_version_label
        for tag, expected in (("VPK", "VPK"), ("v1.0", "1.0"), ("V2", "2"),
                              ("Vita", "Vita"), ("Final", "Final")):
            self.assertEqual(release_version_label(tag), expected)

    def test_latest_stable_release_refresh_and_attribution(self):
        from datetime import datetime, timezone
        now = datetime(2026, 11, 27, tzinfo=timezone.utc)
        entry = {**self.entry, "key": "gh:123", "author_profile": "https://github.com/dev"}
        repo = {"id": 123, "full_name": "dev/demo", "fork": False, "owner": {"login": "dev", "type": "User"}}
        asset = {**self.asset, "id": 123, "browser_download_url": self.url.replace("/v1/", "/v2/")}
        latest = {"draft": False, "prerelease": False, "tag_name": "v2", "published_at": "2026-11-26T00:00:00Z", "assets": [asset]}
        proof = latest_publication_asset(entry, repo, latest, now)
        self.assertEqual(proof["state"], "verified")
        self.assertEqual(proof["draft_update"]["version"], "2")
        self.assertEqual(proof["asset"]["tag"], "v2")
        self.assertEqual(latest_publication_asset(entry, repo, {**latest, "prerelease": True}, now)["state"], "WAITING_RELEASE")
        self.assertEqual(latest_publication_asset(entry, {**repo, "owner": {"login": "dev", "type": "Organization"}}, latest, now)["state"], "NEEDS_REVIEW")
        self.assertEqual(latest_publication_asset(entry, repo, {**latest, "assets": [asset, asset]}, now)["state"], "WAITING_RELEASE")

    def test_valid_package_identity(self):
        self.assertEqual(validate_package(package(), "DEMO00001"),
                         {"state": "verified", "title_id": "DEMO00001", "crc_checked": True,
                          "display_name": "", "display_name_field": ""})

    def test_invalid_package_or_identity(self):
        for data, expected in [(package(), "OTHER0001"), (package(eboot=False), ""),
                               (package(extra="../evil"), ""), (io.BytesIO(b"<html>404</html>"), "")]:
            self.assertEqual(validate_package(data, expected)["state"], "invalid")

    def test_large_package_requires_dedicated_lane_and_still_checks_identity_and_limits(self):
        from unittest.mock import patch
        import discovery_vpk as vpk
        with patch.object(vpk, "MAX_UNPACKED", 50), patch.object(vpk, "MAX_LARGE_UNPACKED", 200):
            self.assertEqual(validate_package(package())["reason"], vpk.EXPANSION_BUDGET)
            full = validate_package(package(), large=True)
            self.assertTrue(full["crc_checked"])
            self.assertGreater(full["expanded_bytes"], 50)
            self.assertEqual(validate_package(package(), "OTHER0001", large=True)["state"], "invalid")
            with patch.object(vpk, "MAX_LARGE_UNPACKED", 60):
                self.assertEqual(validate_package(package(), large=True)["state"], "review")

    def test_budget_defers_without_download(self):
        self.assertEqual(verify_download({"state": "selected", "size": 100}, byte_budget=10)["state"], "deferred")


if __name__ == "__main__":
    unittest.main()
