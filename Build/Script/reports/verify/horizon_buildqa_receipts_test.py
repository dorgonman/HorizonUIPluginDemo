#!/usr/bin/env python3
"""Negative checks for receipt identity and payload gates; no build execution."""

from datetime import datetime, timedelta, timezone
import copy
import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
import xml.etree.ElementTree as ET


MODULE_PATH = Path(__file__).with_name("horizon_buildqa_receipts.py")
SPEC = importlib.util.spec_from_file_location("horizon_buildqa_receipts", MODULE_PATH)
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)
REPOSITORY = MODULE_PATH.parents[4]
EXPECTED_NATIVE_NAMES = (
    "Plugin.SmokeTest.HorizonUI.EnumValidation",
    "Plugin.SmokeTest.HorizonUI.ModuleLoad",
    "Plugin.SmokeTest.HorizonUI.StructInstantiation",
    "Plugin.SmokeTest.HorizonUI.Success",
    "Plugin.UnitTests.HorizonUI.BlinkingCursor",
    "Plugin.UnitTests.HorizonUI.DialogueBlock",
    "Plugin.UnitTests.HorizonUI.DialogueLine",
    "Plugin.UnitTests.HorizonUI.DialoguePage",
    "Plugin.UnitTests.HorizonUI.DialogueSegment",
    "Plugin.UnitTests.HorizonUI.TextOverflow",
    "Plugin.UnitTests.HorizonUI.Runtime.BlueprintClassPath",
    "Plugin.UnitTests.HorizonUI.Runtime.DialogueSpaceDecorator",
    "Plugin.UnitTests.HorizonUI.Runtime.DialogueTagQuery",
    "Plugin.UnitTests.HorizonUI.Runtime.MultiToggleState",
    "Plugin.UnitTests.HorizonUI.Runtime.StringSearch",
    "Plugin.UnitTests.HorizonUI.Runtime.WrapClassification",
)


class BuildQaReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        self.process = {
            "demo_revision": "a" * 40, "revision_token": "776", "exit_code": 0,
            "command": "pixi run run-win64-standalone-gauntlet-test-with-opencppcoverage",
            "started_at": (self.now - timedelta(seconds=5)).isoformat(),
            "completed_at": (self.now + timedelta(seconds=5)).isoformat(),
            "log": str(self.root / "qa.log"),
        }
        self.names = list(EXPECTED_NATIVE_NAMES) + [f"Project.Functional Tests.Fixture.Case{n}" for n in range(29)]
        self.index = {
            "reportCreatedOn": self.now.strftime("%Y.%m.%d-%H.%M.%S"),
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
        Path(self.process["log"]).write_text(
            "AutomationTool exiting with ExitCode=0 (Success)\n"
            "Required suite reported 45 executed test case(s) (45 discovered), including 45 selected-filter match(es).\n",
            encoding="utf-8")
        suite = ET.Element("testsuite", tests="45", failures="0", errors="0", skipped="0")
        for name in self.names:
            ET.SubElement(suite, "testcase", name=name)
        self.junit = self.root / "junit.xml"
        ET.ElementTree(suite).write(self.junit, encoding="utf-8")

    def test_full_result_requires_exact_native_subset_and_matching_production_counts(self):
        result = helper.validate_native_results(self.index, self.junit, self.process, self.required)
        self.assertEqual((result["native_total"], result["functional"], result["total"]), (16, 29, 45))
        self.assertEqual((result["discovered"], result["executed"], result["matched"]), (45, 45, 45))
        self.assertEqual(set(result["native_names"]), set(EXPECTED_NATIVE_NAMES))

    def test_missing_native_case_is_rejected(self):
        altered = copy.deepcopy(self.index)
        altered["tests"][0]["fullTestPath"] = "Project.Functional Tests.Fixture.Unrelated"
        with self.assertRaisesRegex(ValueError, "native test identities"):
            helper.validate_native_results(altered, self.junit, self.process, self.required)

    def test_zero_tests_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "executed native"):
            helper.validate_native_results({"tests": []}, self.junit, self.process, self.required)

    def test_unmatched_count_is_rejected(self):
        altered = {**self.required, "matchedExecutedTestCount": 44}
        with self.assertRaisesRegex(ValueError, "discovered/executed/matched"):
            helper.validate_native_results(self.index, self.junit, self.process, altered)

    def test_required_suite_not_executed_or_not_full_is_rejected(self):
        for key, value in (("executedTestCount", 0), ("executedTestCount", 44),
                           ("suiteKey", "smoke"), ("status", "not-executed")):
            altered = {**self.required, key: value}
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, "discovered/executed/matched"):
                helper.validate_native_results(self.index, self.junit, self.process, altered)

    def test_missing_raw_required_execution_marker_is_rejected(self):
        Path(self.process["log"]).write_text("AutomationTool exiting with ExitCode=0 (Success)\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "raw log has no matching"):
            helper.validate_native_results(self.index, self.junit, self.process, self.required)

    def test_skipped_native_identity_is_rejected(self):
        altered = copy.deepcopy(self.index)
        altered["tests"][0]["state"] = "NotRun"
        altered["succeeded"], altered["notRun"] = 44, 1
        with self.assertRaisesRegex(ValueError, "native test did not pass"):
            helper.validate_native_results(altered, self.junit, self.process, self.required)

    def test_stale_index_is_rejected(self):
        altered = {**self.index, "reportCreatedOn": "2026.06.17-21.06.18"}
        with self.assertRaisesRegex(ValueError, "timestamp"):
            helper.validate_native_results(altered, self.junit, self.process, self.required)

    def test_junit_failure_is_rejected(self):
        root = ET.parse(self.junit).getroot()
        ET.SubElement(root.find("testcase"), "failure")
        ET.ElementTree(root).write(self.junit, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "failures"):
            helper.validate_native_results(self.index, self.junit, self.process, self.required)

    def test_missing_native_junit_is_rejected(self):
        with self.assertRaises(FileNotFoundError):
            helper.validate_native_results(self.index, self.root / "missing-junit.xml", self.process, self.required)

    def test_aggregate_only_junit_pass_is_rejected(self):
        suite = ET.Element("testsuite", tests="1", failures="0", errors="0", skipped="0")
        ET.SubElement(suite, "testcase", name="AutomationTestResult", time="0.0")
        ET.ElementTree(suite).write(self.junit, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "JUnit does not match the exact native suite"):
            helper.validate_native_results(self.index, self.junit, self.process, self.required)

    def test_skipped_junit_identity_is_rejected(self):
        root = ET.parse(self.junit).getroot()
        ET.SubElement(root.find("testcase"), "skipped")
        root.set("skipped", "1")
        ET.ElementTree(root).write(self.junit, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "skipped tests"):
            helper.validate_native_results(self.index, self.junit, self.process, self.required)

    def test_old_process_revision_is_rejected(self):
        ledger = {"demo_revision": "b" * 40, "revision_token": "776"}
        with self.assertRaisesRegex(ValueError, "stale process"):
            helper.validate_process(self.process, ledger, "run-win64-standalone-gauntlet-test-with-opencppcoverage")

    def test_wrapper_success_does_not_override_raw_uat_failure(self):
        ledger = {"demo_revision": "a" * 40, "revision_token": "776"}
        for raw_exit in (1, 152):
            Path(self.process["log"]).write_text(f"AutomationTool exiting with ExitCode={raw_exit}\n", encoding="utf-8")
            with self.subTest(raw_exit=raw_exit), self.assertRaisesRegex(ValueError, "raw UAT"):
                helper.validate_process(self.process, ledger, "run-win64-standalone-gauntlet-test-with-opencppcoverage")

    def test_process_preserves_raw_wrapper_and_policy_results(self):
        ledger = {"demo_revision": "a" * 40, "revision_token": "776"}
        result = helper.validate_process(self.process, ledger, "run-win64-standalone-gauntlet-test-with-opencppcoverage")
        self.assertEqual(result["wrapper_exit_code"], 0)
        self.assertEqual(result["uat_exit_code"], 0)
        self.assertEqual(result["raw_uat_exit_codes"], [0])
        self.assertEqual(result["policy_result"], "passed")

    def test_missing_raw_uat_exit_is_rejected(self):
        Path(self.process["log"]).write_text("Wrapper exited with code 0\n", encoding="utf-8")
        ledger = {"demo_revision": "a" * 40, "revision_token": "776"}
        with self.assertRaisesRegex(ValueError, "raw UAT"):
            helper.validate_process(self.process, ledger, "run-win64-standalone-gauntlet-test-with-opencppcoverage")

    def test_wrong_producer_product_is_rejected(self):
        producer = {"BuildConfig": "Development", "Revision": 776, "BranchName": "main",
                    "Platform": "Win64", "ArtifactKind": "Server", "RevisionHash": "aaaaaaa",
                    "GameVersion": "5.8.0.736"}
        with self.assertRaisesRegex(ValueError, "producer identity"):
            helper.validate_producer(producer, {"demo_revision": "a" * 40, "revision_token": "776"})

    def test_wrong_coverage_source_is_rejected(self):
        coverage = self.root / "wrong-product.xml"
        coverage.write_text('<coverage lines-valid="1" lines-covered="1"><packages><package name="Other">'
                            '<classes><class filename="Other/Source.cpp"><lines><line number="1" hits="1"/>'
                            '</lines></class></classes></package></packages></coverage>', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "expected-source-missing"):
            helper.validate_coverage(coverage, REPOSITORY)

    def test_empty_product_payload_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing its native executable"):
            helper.validate_payload(self.root / "missing.tar", self.root)

    def test_archive_link_is_rejected(self):
        path = self.root / "unsafe.tar"
        with tarfile.open(path, "w:") as archive:
            member = tarfile.TarInfo("HorizonUIPluginDemo.exe")
            member.type = tarfile.SYMTYPE
            member.linkname = "../other.exe"
            archive.addfile(member)
        with tarfile.open(path, "r:") as archive:
            with self.assertRaisesRegex(ValueError, "unsafe member"):
                helper.safe_members(archive)

    def test_archive_executable_mismatch_is_rejected(self):
        executable = self.root / "Standalone/HorizonUIPluginDemo/Binaries/Win64/HorizonUIPluginDemo.exe"
        executable.parent.mkdir(parents=True)
        executable.write_bytes(b"native-one")
        path = self.root / "package.tar"
        with tarfile.open(path, "w:") as archive:
            member = tarfile.TarInfo("./HorizonUIPluginDemo/Binaries/Win64/HorizonUIPluginDemo.exe")
            member.size = 10
            archive.addfile(member, io.BytesIO(b"native-two"))
        with self.assertRaisesRegex(ValueError, "differs from the current package"):
            helper.validate_payload(path, self.root)

    def make_payload_archive(self, *, cooked_content: bytes = b"cooked-one", omit_cooked=False, extra_member=False):
        executable = self.root / "Standalone/HorizonUIPluginDemo/Binaries/Win64/HorizonUIPluginDemo.exe"
        executable.parent.mkdir(parents=True)
        executable.write_bytes(b"native-one")
        cooked = self.root / "Standalone/HorizonUIPluginDemo/Content/Paks/pakchunk0-Windows.pak"
        cooked.parent.mkdir(parents=True)
        cooked.write_bytes(b"cooked-one")
        path = self.root / "package.tar"
        with tarfile.open(path, "w:") as archive:
            archive.add(executable, arcname="./HorizonUIPluginDemo/Binaries/Win64/HorizonUIPluginDemo.exe")
            if not omit_cooked:
                member = tarfile.TarInfo("./HorizonUIPluginDemo/Content/Paks/pakchunk0-Windows.pak")
                member.size = len(cooked_content)
                archive.addfile(member, io.BytesIO(cooked_content))
            if extra_member:
                member = tarfile.TarInfo("./unrelated.bin")
                member.size = 4
                archive.addfile(member, io.BytesIO(b"data"))
        return path

    def test_entire_regular_payload_matches_source(self):
        path = self.make_payload_archive()
        staged, executable, proof = helper.validate_payload(path, self.root)
        self.assertEqual(staged, ".")
        self.assertEqual(executable, "HorizonUIPluginDemo/Binaries/Win64/HorizonUIPluginDemo.exe")
        self.assertEqual((proof["regular_files"], proof["bytes"]), (2, 20))

    def test_non_executable_cooked_content_drift_is_rejected(self):
        path = self.make_payload_archive(cooked_content=b"cooked-two")
        with self.assertRaisesRegex(ValueError, "payload differs.*pakchunk0-Windows.pak"):
            helper.validate_payload(path, self.root)

    def test_missing_cooked_member_is_rejected(self):
        path = self.make_payload_archive(omit_cooked=True)
        with self.assertRaisesRegex(ValueError, "membership differs"):
            helper.validate_payload(path, self.root)

    def test_extra_archive_member_is_rejected(self):
        path = self.make_payload_archive(extra_member=True)
        with self.assertRaisesRegex(ValueError, "membership differs"):
            helper.validate_payload(path, self.root)

    def make_preparation(self):
        original = self.make_payload_archive()
        installed_template = self.root / "InstalledEngine/Engine/Content/Automation/Report-Template.html"
        installed_template.parent.mkdir(parents=True)
        installed_template.write_bytes(b"native report template")
        template = self.root / "Standalone/Engine/Content/Automation/Report-Template.html"
        template.parent.mkdir(parents=True)
        template.write_bytes(installed_template.read_bytes())
        prepared = self.root / "prepared.tar"
        with tarfile.open(prepared, "w:") as archive:
            archive.add(self.root / "Standalone", arcname=".")
        ledger = {"branch": "main", "revision_token": "776", **{key: "a" * 40 for key in helper.REVISION_KEYS}}
        preparation = {
            "schema_version": 1, "kind": "standalone-qa-preparation", "product": "HorizonUIPluginDemo",
            "status": "passed", "producer": "local-producer", **ledger,
            "source_original_archive": helper.artifact(original, "standalone-pre-qa-package"),
            "prepared_archive": helper.artifact(prepared, "standalone-package"),
            "transformation": {"kind": "qa-report-template-copy", "removed_files": [], "changed_files": [],
                               "added_files": [{"relative_path": "Engine/Content/Automation/Report-Template.html",
                                                "path": str(template), "source_path": str(installed_template),
                                                "sha256": helper.sha256(template), "bytes": template.stat().st_size}]},
            "payload_proof": {"original_regular_files": 2, "prepared_regular_files": 3,
                              "source_regular_files": 3, "original_subset_matches_source": True,
                              "prepared_matches_source": True},
            "process": {"exit_code": 0,
                        "native_producer": "Build/Base/Script/common.sh:build_publish_standalone_archive"},
        }
        return ledger, preparation, prepared

    def test_preparation_requires_exact_original_subset_and_template_origin(self):
        ledger, preparation, prepared = self.make_preparation()
        proof = helper.validate_payload(prepared, self.root)[2]
        helper.validate_preparation(preparation, ledger, prepared, self.root, proof)

    def test_preparation_changed_template_origin_is_rejected(self):
        ledger, preparation, prepared = self.make_preparation()
        origin = Path(preparation["transformation"]["added_files"][0]["source_path"])
        origin.write_bytes(b"different template")
        proof = helper.validate_payload(prepared, self.root)[2]
        with self.assertRaisesRegex(ValueError, "installed-engine source"):
            helper.validate_preparation(preparation, ledger, prepared, self.root, proof)


if __name__ == "__main__":
    unittest.main()
