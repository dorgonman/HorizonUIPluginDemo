#!/usr/bin/env python3
"""Negative input contract tests; these fixtures are not release replay evidence."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import sys
import xml.etree.ElementTree as ET


SCRIPT = Path(__file__).with_name("horizon_release_replay.py")
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("horizon_release_replay", SCRIPT)
assert SPEC and SPEC.loader
replay = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(replay)


class ReplayInputContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.ledger = {
            "product": replay.PRODUCT, **{key: "a" * 40 for key in replay.REVISION_KEYS},
            "branch": "main", "revision_token": "776", "receipt_selector": "contract-main-776",
            "library_pins": {key: value[0] for key, value in replay.LIBRARY_EXPORTS.items()},
        }
        self.receipt = {**self.ledger, "kind": "build", "status": "passed", "game_version": "5.8.0.736",
                        "producer": {"BuildConfig": "Development", "Revision": 776, "BranchName": "main",
                                     "Platform": "Win64", "ArtifactKind": "Standalone", "RevisionHash": "aaaaaaa",
                                     "GameVersion": "5.8.0.736"}}
        producer_path = self.root / "Win64_Standalone.producer.json"
        producer_path.write_text(json.dumps(self.receipt["producer"]), encoding="utf-8")
        self.receipt["artifacts"] = [replay.buildqa.artifact(producer_path, "standalone-producer-metadata")]
        now = datetime.now(timezone.utc).replace(microsecond=0)
        self.log = self.root / "qa.log"
        self.log.write_text(
            "AutomationTool exiting with ExitCode=0 (Success)\n"
            "Required suite reported 45 executed test case(s) (45 discovered), including 45 selected-filter match(es).\n",
            encoding="utf-8")
        self.names = sorted(replay.buildqa.NATIVE_TESTS) + [f"Project.Functional Tests.Fixture.Case{n}" for n in range(29)]
        self.index = {
            "reportCreatedOn": now.strftime("%Y.%m.%d-%H.%M.%S"),
            "succeeded": 45, "succeededWithWarnings": 0, "failed": 0, "notRun": 0, "inProcess": 0,
            "tests": [{"fullTestPath": name, "state": "Success", "errors": 0, "entries": []}
                      for name in self.names],
        }
        self.required = {
            "authoritativeSource": "index.json", "contractId": "kano-required-test-evidence-v1",
            "discoveredTestCount": 45, "executedTestCount": 45, "matchedExecutedTestCount": 45,
            "suiteKey": "full", "status": "passed",
            "automationFilter": "StartsWith:Plugin+StartsWith:_Game+StartsWith:Project.Functional Tests",
        }
        suite = ET.Element("testsuite", tests="45", failures="0", errors="0", skipped="0")
        for name in self.names:
            ET.SubElement(suite, "testcase", name=name)
        self.junit = self.root / "junit-report.xml"
        ET.ElementTree(suite).write(self.junit, encoding="utf-8")
        self.process = {
            "command": "pixi run run-win64-standalone-gauntlet-test-with-opencppcoverage",
            "started_at": (now - timedelta(seconds=5)).isoformat(),
            "completed_at": (now + timedelta(seconds=5)).isoformat(),
            "wrapper_exit_code": 0, "uat_exit_code": 0, "raw_uat_exit_codes": [0],
            "policy_result": "passed", "log": replay.buildqa.artifact(self.log, "execution-log"),
        }
        self.qa = {
            **self.receipt, "kind": "qa", "process": self.process,
            "uat_exit_code": 0, "wrapper_exit_code": 0, "policy_result": "passed",
            "tests": replay.buildqa.validate_native_results(
                self.index, self.junit, {**self.process, "log": str(self.log)}, self.required),
        }
        self.refresh_native_artifacts()

    def refresh_native_artifacts(self) -> None:
        paths = {"native-automation-index": self.root / "index.json", "native-junit": self.junit,
                 "required-test-evidence": self.root / "required-test-evidence.json"}
        paths["native-automation-index"].write_text(json.dumps(self.index), encoding="utf-8")
        paths["required-test-evidence"].write_text(json.dumps(self.required), encoding="utf-8")
        archive = self.root / "StandaloneTestReport.tar"
        with tarfile.open(archive, "w:") as handle:
            for path in paths.values():
                handle.add(path, arcname=f"Result/{path.name}")
        self.qa["artifacts"] = [replay.buildqa.artifact(path, kind) for kind, path in paths.items()]
        self.qa["artifacts"].append(replay.buildqa.artifact(archive, "native-test-report"))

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
        observed = replay.validate_tests(self.qa)
        self.assertEqual((observed["tests"]["native_total"], observed["tests"]["functional"]), (16, 29))
        self.assertEqual(observed["raw_uat_exit_codes"], [0])
        self.assertEqual(observed["policy_result"], "passed")

    def test_zero_tests_failures_errors_and_discovery_drift_are_rejected(self) -> None:
        for key, value in (("passed", 0), ("failed", 1), ("errors", 1), ("executed", 44),
                           ("matched", 44), ("total", 46), ("discovered", True), ("skipped", 1)):
            changed = copy.deepcopy(self.qa)
            changed["tests"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                replay.validate_tests(changed)

    def test_nonzero_uat_exit_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "UAT"):
            replay.validate_tests({**self.qa, "uat_exit_code": 1})

    def test_receipt_selection_metadata_mismatch_is_rejected(self) -> None:
        for key, value in (("branch", "other"), ("revision_token", "777"),
                           ("receipt_selector", "old-run"), ("library_pins", {"unreal": "b" * 40})):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f"{key} mismatch"):
                replay.validate_identity(self.ledger, {**self.receipt, key: value}, "Build")

    def test_matching_game_version_is_distinct_from_revision_token(self) -> None:
        self.assertEqual(replay.validate_buildqa_identity(self.ledger, self.receipt, self.qa), "5.8.0.736")
        self.assertNotEqual(self.receipt["game_version"].split(".")[-1], self.ledger["revision_token"])

    def test_wrong_game_version_receipt_is_rejected(self) -> None:
        for name in ("build", "qa"):
            build, qa = copy.deepcopy(self.receipt), copy.deepcopy(self.qa)
            (build if name == "build" else qa)["game_version"] = "5.8.0.735"
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "game_version"):
                replay.validate_buildqa_identity(self.ledger, build, qa)

    def test_inline_version_changes_cannot_override_the_producer_snapshot(self) -> None:
        self.receipt["producer"]["GameVersion"] = "5.8.0.735"
        self.receipt["game_version"] = self.qa["game_version"] = "5.8.0.735"
        with self.assertRaisesRegex(ValueError, "hash-verified metadata snapshot"):
            replay.validate_buildqa_identity(self.ledger, self.receipt, self.qa)

    def test_producer_snapshot_must_be_unique_and_hash_verified(self) -> None:
        for records in ([], self.receipt["artifacts"] * 2):
            with self.subTest(count=len(records)), self.assertRaisesRegex(ValueError, "exactly one"):
                replay.validate_buildqa_identity(self.ledger, {**self.receipt, "artifacts": records}, self.qa)
        Path(self.receipt["artifacts"][0]["path"]).write_text('{"GameVersion":"5.8.0.735"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            replay.validate_buildqa_identity(self.ledger, self.receipt, self.qa)

    def test_release_metadata_must_archive_the_verified_producer(self) -> None:
        descriptor = b'{"FileVersion":3}\n'
        ledger = {**self.ledger, "release": {"build_package": {"path": "fixture-Standalone.tar"},
                                            "test_report": {"path": "fixture-StandaloneTestReport.tar"}}}
        manifest = {"artifactLayout": "development-build-metadata-v1", "projectName": replay.PRODUCT,
                    "sourceRevision": ledger["demo_revision"], "requiresSourceCheckout": False,
                    "targets": {"Win64-Standalone": {"standaloneArtifact": "fixture-Standalone.tar",
                                                      "testReportArtifact": "fixture-StandaloneTestReport.tar",
                                                      "projectDescriptorPath": f"metadata/project/{replay.PRODUCT}.uproject"}}}
        payloads = {"metadata/build-artifact-manifest.json": json.dumps(manifest).encode(),
                    f"metadata/project/{replay.PRODUCT}.uproject": descriptor,
                    "metadata/targets/Win64-Standalone/Build/Metadata/Win64_Standalone.json":
                        json.dumps(self.receipt["producer"]).encode()}
        archive = self.root / "BuildMetadata.tar"
        with tarfile.open(archive, "w:") as handle:
            for name, payload in payloads.items():
                member = tarfile.TarInfo(name)
                member.size = len(payload)
                handle.addfile(member, io.BytesIO(payload))
        record = replay.buildqa.artifact(archive, "development-build-metadata")
        with patch.object(replay, "git", return_value=descriptor):
            replay.validate_build_metadata(record, ledger, self.root, self.receipt["producer"])
            changed = {**self.receipt["producer"], "GameVersion": "5.8.0.735"}
            with self.assertRaisesRegex(ValueError, "archived producer differs"):
                replay.validate_build_metadata(record, ledger, self.root, changed)

    def test_masked_raw_uat_152_is_rejected(self) -> None:
        self.log.write_text("AutomationTool exiting with ExitCode=152 (Error_TestFailure)\n", encoding="utf-8")
        self.qa["process"]["log"] = replay.buildqa.artifact(self.log, "execution-log")
        with self.assertRaisesRegex(ValueError, "raw UAT"):
            replay.validate_tests(self.qa)

    def test_native_wrapper_and_policy_results_are_checked_separately(self) -> None:
        for field, value in (("wrapper_exit_code", 152), ("uat_exit_code", 152),
                             ("raw_uat_exit_codes", [152]), ("policy_result", "failed")):
            altered = copy.deepcopy(self.qa)
            altered["process"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                replay.validate_tests(altered)

    def test_missing_or_changed_native_evidence_is_rejected(self) -> None:
        for kind in ("native-automation-index", "native-junit", "required-test-evidence", "native-test-report"):
            altered = copy.deepcopy(self.qa)
            altered["artifacts"] = [record for record in altered["artifacts"] if record["kind"] != kind]
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, kind):
                replay.validate_tests(altered)
        self.junit.write_text('<testsuite tests="0"/>', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            replay.validate_tests(self.qa)

    def test_aggregate_only_pass_is_rejected(self) -> None:
        self.junit.write_text('<testsuite tests="1" failures="0" errors="0" skipped="0">'
                              '<testcase name="AutomationTestResult"/></testsuite>', encoding="utf-8")
        self.refresh_native_artifacts()
        with self.assertRaisesRegex(ValueError, "exact native suite"):
            replay.validate_tests(self.qa)

    def test_aggregate_only_receipt_cannot_replace_native_summary(self) -> None:
        self.qa["tests"] = {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "errors": 0,
                            "discovered": 1, "executed": 1, "matched": 1}
        with self.assertRaisesRegex(ValueError, "summary differs"):
            replay.validate_tests(self.qa)

    def test_later_raw_success_does_not_hide_earlier_uat_failure(self) -> None:
        self.log.write_text("AutomationTool exiting with ExitCode=152 (Error_TestFailure)\n"
                            "AutomationTool exiting with ExitCode=0 (Success)\n", encoding="utf-8")
        self.qa["process"]["log"] = replay.buildqa.artifact(self.log, "execution-log")
        with self.assertRaisesRegex(ValueError, "raw UAT"):
            replay.validate_tests(self.qa)

    def test_required_suite_not_executed_or_unmatched_is_rejected(self) -> None:
        for key, value in (("suiteKey", "smoke"), ("executedTestCount", 0),
                           ("executedTestCount", 44), ("matchedExecutedTestCount", 44)):
            original = copy.deepcopy(self.required)
            self.required[key] = value
            self.refresh_native_artifacts()
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, "discovered/executed/matched"):
                replay.validate_tests(self.qa)
            self.required = original

    def test_skipped_required_identity_is_rejected(self) -> None:
        self.index["tests"][0]["state"] = "Skipped"
        self.index["succeeded"], self.index["notRun"] = 44, 1
        self.qa["tests"].update(passed=44, skipped=1)
        self.refresh_native_artifacts()
        with self.assertRaisesRegex(ValueError, "did not pass"):
            replay.validate_tests(self.qa)

    def test_zero_native_tests_are_rejected(self) -> None:
        self.index["tests"] = []
        self.index["succeeded"] = 0
        self.refresh_native_artifacts()
        with self.assertRaisesRegex(ValueError, "executed native"):
            replay.validate_tests(self.qa)

    def test_stale_native_index_is_rejected(self) -> None:
        self.index["reportCreatedOn"] = "2026.06.17-21.06.18"
        self.refresh_native_artifacts()
        with self.assertRaisesRegex(ValueError, "timestamp"):
            replay.validate_tests(self.qa)

    def test_matching_raw_required_execution_marker_is_mandatory(self) -> None:
        self.log.write_text("AutomationTool exiting with ExitCode=0 (Success)\n", encoding="utf-8")
        self.qa["process"]["log"] = replay.buildqa.artifact(self.log, "execution-log")
        with self.assertRaisesRegex(ValueError, "discovered/executed/matched"):
            replay.validate_tests(self.qa)

    def test_report_archive_must_contain_the_same_native_evidence(self) -> None:
        report = self.root / "aggregate.tar"
        with tarfile.open(report, "w:") as handle:
            handle.add(self.junit, arcname="AutomationTestResult.xml")
        self.qa["artifacts"] = [record for record in self.qa["artifacts"] if record["kind"] != "native-test-report"]
        self.qa["artifacts"].append(replay.buildqa.artifact(report, "native-test-report"))
        with self.assertRaisesRegex(ValueError, "archive is missing matching native evidence"):
            replay.validate_tests(self.qa)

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
