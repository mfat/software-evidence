"""Contract for the optional TRUST.md v0.4 integration."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from portal.trust import make_declaration, check_declaration


def index():
    return {"project": "demo", "name": "An app", "tag": "v1", "repo": "owner/demo",
            "commit": "1" * 40, "claims": [
                {"question_id": "login", "question": "Save?", "digest": "a" * 64},
                {"question_id": "report", "question": "Copy?", "digest": "b" * 64}]}


def profile():
    return {
        "base_url": "https://docs.our-domain.org/web/site/",
        "license": "CC-BY-4.0",
        "last_reviewed": "2026-10-31",
        "produced_by": {"humans": [{"name": "Taylor", "role": "publisher"}],
                        "agents": [{"name": "Tool A", "role": "formatting",
                                    "oversight": "automated"}]},
        "governance": {"source_of_truth": "Published JSON records.",
                       "no_fabricated_citations": True,
                       "review_policy": "No review claimed.",
                       "correction_policy": "Publish corrected versions.",
                       "conflict_of_interest": "Maintainer disclosure."},
    }


class TrustTests(unittest.TestCase):
    def render(self, metadata=None):
        return make_declaration("demo", index(), "c" * 64, metadata)

    def test_missing_publisher_is_rejected(self):
        with self.assertRaises(ValueError):
            self.render()
        data = self.render(profile())
        self.assertIn(b'assessments: []', data)
        self.assertIn(b'trust_md_version: "0.4"', data)
        self.assertEqual(data, self.render(profile()))

    def test_nested_paths_and_multiple_subjects(self):
        data = self.render(profile()).decode()
        self.assertNotIn("example.invalid", data)
        self.assertEqual(data, self.render(json.loads(json.dumps(profile(), sort_keys=True))).decode())
        self.assertIn('"/web/site/demo/indexes/' + "c" * 64 + '.json"', data)
        self.assertIn('last_reviewed: "2026-10-31"', data)
        for ch in "ab":
            d = ch * 64
            self.assertIn('id: "s-' + d + '"', data)
            self.assertIn('https://docs.our-domain.org/web/site/demo/records/' + d + '.json', data)
            self.assertIn('https://docs.our-domain.org/web/site/demo/claims/' + d + '/', data)

    def test_incomplete_or_fake_profile_is_rejected(self):
        for key, value in [("base_url", "http://docs.example.org"),
                           ("base_url", "https://example.invalid"),
                           ("base_url", "https://docs.example.com/reports"),
                           ("base_url", "https://user:pass@docs.our-domain.org/"),
                           ("base_url", "https://docs.our-domain.org/%2e%2e/"),
                           ("base_url", "https://your-domain.org/"),
                           ("base_url", "https://docs.our-domain.org/../bad"),
                           ("last_reviewed", "2026-02-29"), ("license", "REPLACE"),
                           ("produced_by", {"humans": [], "agents": []}),
                           ("governance", {}), ("unexpected_key", "hidden")]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.render({**profile(), key: value})
        with self.assertRaises(ValueError):
            self.render({})

    def test_bad_subject_set_and_hash(self):
        obj = index()
        for claims in [[], [obj["claims"][0]] * 2, [{"digest": "a"}]]:
            with self.assertRaises(ValueError):
                make_declaration("demo", {**obj, "claims": claims}, "c" * 64, profile())
        with self.assertRaises(ValueError):
            make_declaration("other", obj, "c" * 64, profile())
        with self.assertRaises(ValueError):
            make_declaration("demo", obj, "malformed", profile())

    def test_producer_and_governance_are_explicit(self):
        for path, value in [(("governance", "no_fabricated_citations"), 1),
                            (("governance", "source_of_truth"), "Read <URL>"),
                            (("governance", "review_policy"), "Details TBD"),
                            (("produced_by", "humans", 0, "name"), "YOUR_NAME"),
                            (("produced_by", "agents", 0, "oversight"), "unknown"),
                            (("produced_by", "humans", 0, "name"), "REPLACE with actual name")]:
            metadata = profile()
            current = metadata
            for key in path[:-1]:
                current = current[key]
            current[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.render(metadata)

    def test_reference_pin_required(self):
        with patch("portal.trust.ROOT", Path("absent-test-folder")):
            with self.assertRaises(ValueError):
                check_declaration(self.render(profile()))

    @unittest.skipUnless(importlib.util.find_spec("yaml") and importlib.util.find_spec("jsonschema"),
                         "optional PyYAML and jsonschema are missing")
    def test_official_validator(self):
        import yaml
        metadata = profile()
        metadata["produced_by"]["humans"][0]["name"] = 'Ünicode: "name" # text'
        for data in [self.render(profile()), self.render(metadata)]:
            check_declaration(data)
            doc = yaml.safe_load(data.decode().split("---\n", 2)[1])
            self.assertEqual(doc["assessments"], [])
            self.assertEqual(len(doc["subjects"]), 2)
            self.assertTrue(all("version" not in s for s in doc["subjects"]))
        self.assertEqual(doc["produced_by"], metadata["produced_by"])
        for bad in [data.replace(b'algorithm: "sha-256"', b'algorithm: "unsupported"'),
                    data.replace(b"assessments: []", b"bad_field: true"),
                    data.replace(b"assessments: []", b"assessments: []\nunexpected_field: true"),
                    data.replace(b"assessments: []", b"assessments: &list [*list]"),
                    data.replace(b'0.4', b'0.3', 1),
                    data.replace(b"assessments: []", b"assessments: []\nassessments: []")]:
            with self.assertRaises(ValueError):
                check_declaration(bad)


if __name__ == "__main__":
    unittest.main()
