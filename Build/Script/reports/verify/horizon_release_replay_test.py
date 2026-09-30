#!/usr/bin/env python3
"""Negative input contract tests; these fixtures are not release replay evidence."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import sys


SCRIPT = Path(__file__).with_name("horizon_release_replay.py")
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("horizon_release_replay", SCRIPT)
assert SPEC and SPEC.loader
replay = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(replay)


class ReplayInputContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ledger = {"product": replay.PRODUCT, **{key: "a" * 40 for key in replay.REVISION_KEYS}}
        self.receipt = {**self.ledger, "status": "passed"}
        self.qa = {
            "uat_exit_code": 0,
            "tests": {"total": 3, "passed": 3, "failed": 0, "skipped": 0, "errors": 0,
                      "discovered": 3, "executed": 3, "matched": 3},
        }

    def test_matching_source_identity(self) -> None:
        replay.validate_identity(self.ledger, self.receipt, "Build")

    def test_revision_mismatch_is_rejected(self) -> None:
        for key in replay.REVISION_KEYS:
            changed = {**self.receipt, key: "b" * 40}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "mismatch"):
                replay.validate_identity(self.ledger, changed, "Build")

    def test_failed_receipt_and_wrong_product_are_rejected(self) -> None:
        for changed in ({**self.receipt, "status": "failed"}, {**self.receipt, "product": "Other"}):
            with self.assertRaises(ValueError):
                replay.validate_identity(self.ledger, changed, "Build")

    def test_exact_successful_test_counts(self) -> None:
        replay.validate_tests(self.qa)

    def test_zero_tests_failures_errors_and_discovery_drift_are_rejected(self) -> None:
        for key, value in (("passed", 0), ("failed", 1), ("errors", 1), ("executed", 2),
                           ("matched", 2), ("total", 4), ("discovered", True)):
            changed = copy.deepcopy(self.qa)
            changed["tests"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                replay.validate_tests(changed)

    def test_nonzero_uat_exit_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "UAT"):
            replay.validate_tests({**self.qa, "uat_exit_code": 1})

    def test_artifact_digest_is_verified_and_rejects_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "contract-input.txt"
            artifact.write_text("contract fixture only\n", encoding="utf-8")
            record = {"path": str(artifact), "sha256": replay.sha256(artifact)}
            verified = replay.validate_artifact(record)
            self.assertEqual(verified["bytes"], artifact.stat().st_size)
            artifact.write_text("modified contract fixture\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                replay.validate_artifact(record)

    def test_invalid_digest_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "contract-input.txt"
            artifact.write_text("contract fixture only\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid SHA256"):
                replay.validate_artifact({"path": str(artifact), "sha256": "not-a-digest"})

    def test_selected_artifact_requires_the_correct_producer_receipt(self) -> None:
        artifact = {"path": "contract-fixture-only", "sha256": "a" * 64}
        for label in ("build", "qa", "ugs"):
            replay.require_receipt_artifact(artifact, [{**artifact, "receipt": label}], label)
            wrong_label = "qa" if label != "qa" else "build"
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "required"):
                replay.require_receipt_artifact(artifact, [{**artifact, "receipt": wrong_label}], label)

    def test_pinned_producer_accepts_git_crlf_checkout_and_rejects_content_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            def command(*arguments: str) -> bytes:
                return replay.run(["git", "-C", str(repository), *arguments])
            command("init", "--quiet")
            command("config", "user.name", "Replay Contract Test")
            command("config", "user.email", "replay-contract-test@example.invalid")
            command("config", "core.autocrlf", "true")
            (repository / ".gitattributes").write_bytes(b"*.py text eol=crlf\n")
            producer = repository / "producer.py"
            producer.write_bytes(b"print('pinned contract fixture')\n")
            command("add", "--", ".gitattributes", "producer.py")
            command("commit", "--quiet", "-m", "test: pinned line ending contract fixture")
            revision = command("rev-parse", "HEAD").decode().strip()
            producer.write_bytes(b"print('pinned contract fixture')\r\n")
            evidence = replay.verify_pinned_file(repository, revision, "producer.py")
            self.assertEqual(evidence["git_blob_oid"], evidence["executed_clean_blob_oid"])
            self.assertNotEqual(evidence["committed_blob_sha256"], evidence["executed_file_sha256"])
            producer.write_bytes(b"print('changed contract fixture')\r\n")
            with self.assertRaisesRegex(ValueError, "differs from pinned"):
                replay.verify_pinned_file(repository, revision, "producer.py")

    def test_committed_offline_preset_and_publication_drift(self) -> None:
        repository = SCRIPT.parents[4]
        preset = replay.read_object(repository / ".jenkins/Release/replay.json")
        ledger = {
            **self.ledger, "library_pins": preset["library_pins"], "receipt_selector": "contract-test-only",
            "release": {"curated_notes": {"git_path": "Docs/releases/5.8.0.md"}},
        }
        replay.validate_preset(ledger, preset)
        for section, key, value in (
            ("publish_parameters", "MARKETPLACE_UPLOAD_ACTION", "UPLOAD"),
            ("publish_parameters", "bDeployNuGetPackage", True),
            ("publish_parameters", "bPublishGitHubPages", True),
            ("publish_parameters", "bSyncToGitHub", True),
            ("publish_parameters", "bCreateGitHubRelease", True),
            ("publish_parameters", "bGitHubReleaseNotesOnly", False),
            ("content_prep_parameters", "AI_CONTENT_COMMAND", "external-agent"),
            ("content_prep_parameters", "DISCOVER_AGENT_MODELS", True),
            ("content_prep_parameters", "COMMIT_CONTENT_CHANGES", True),
            ("content_prep_parameters", "PUSH_CONTENT_CHANGES", True),
        ):
            altered = copy.deepcopy(preset)
            altered[section][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                replay.validate_preset(ledger, altered)

    def test_canonical_sidecar_links_reject_changed_archive_and_csv(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "contract-fixture.tar"
            archive.write_bytes(b"contract validation only; not a tar replay input")
            csv = root / "contract-fixture.tar.manifest.csv"
            csv.write_text("path\ncontract-fixture\n", encoding="utf-8")
            archive_record = replay.validate_artifact({"path": str(archive), "sha256": replay.sha256(archive)})
            csv_record = replay.validate_artifact({"path": str(csv), "sha256": replay.sha256(csv)})
            summary_path = root / "contract-fixture.tar.manifest.summary.json"
            summary = {"schemaVersion": 1, "sidecarKind": "kano-tar-manifest-summary", "entryCount": 1,
                       "archiveFileName": archive.name, "archiveSha256": archive_record["sha256"],
                       "archiveSizeBytes": archive_record["bytes"], "manifestCsv": csv.name,
                       "manifestCsvSha256": csv_record["sha256"]}
            summary_path.write_text(json.dumps(summary), encoding="utf-8")
            summary_record = replay.validate_artifact({"path": str(summary_path), "sha256": replay.sha256(summary_path)})
            self.assertEqual(len(replay.validate_sidecars([csv_record, summary_record], [archive_record])), 1)
            for field in ("archiveSha256", "manifestCsvSha256"):
                modified = {**summary, field: "0" * 64}
                summary_path.write_text(json.dumps(modified), encoding="utf-8")
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "digest"):
                    replay.validate_sidecars([csv_record, summary_record], [archive_record])


if __name__ == "__main__":
    unittest.main()
