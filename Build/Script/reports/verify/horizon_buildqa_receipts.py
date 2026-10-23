#!/usr/bin/env python3
"""Finalize real local HorizonUI Build/QA outputs through pinned CI helpers."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET


PRODUCT = "HorizonUIPluginDemo"
REVISION_KEYS = ("demo_revision", "base_revision", "plugin_revision", "source_revision")
LIBRARY_EXPORTS = {
    "unreal": ("c8d76ef66589910c489f5f0a821bf9b24f322fe9",
               "4e3f303c2752694ba8f1fcafff82a4a70fbc3751050d253f49a07b8fc4b98f22"),
    "common": ("eb876a9f2ac5237dd2d649b7e9b814dd07f233c8",
               "a4f30e012e7dbb64c227fa939d4436f55d2d5da323477a3051e3f65656559f1d"),
}
NATIVE_TESTS = frozenset({
    "Plugin.SmokeTest.HorizonUI.EnumValidation",
    "Plugin.SmokeTest.HorizonUI.ModuleLoad",
    "Plugin.SmokeTest.HorizonUI.StructInstantiation",
    "Plugin.SmokeTest.HorizonUI.Success",
    "Plugin.UnitTests.HorizonUI.BlinkingCursor",
    "Plugin.UnitTests.HorizonUI.DialogueSegment",
    "Plugin.UnitTests.HorizonUI.DialogueBlock",
    "Plugin.UnitTests.HorizonUI.DialogueLine",
    "Plugin.UnitTests.HorizonUI.DialoguePage",
    "Plugin.UnitTests.HorizonUI.TextOverflow",
    "Plugin.UnitTests.HorizonUI.Runtime.BlueprintClassPath",
    "Plugin.UnitTests.HorizonUI.Runtime.DialogueSpaceDecorator",
    "Plugin.UnitTests.HorizonUI.Runtime.DialogueTagQuery",
    "Plugin.UnitTests.HorizonUI.Runtime.MultiToggleState",
    "Plugin.UnitTests.HorizonUI.Runtime.StringSearch",
    "Plugin.UnitTests.HorizonUI.Runtime.WrapClassification",
})
PRODUCT_SOURCE = "Plugins/HorizonUIPlugin/Source/HorizonUI"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path.name}")
    return value


def write_object(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run(command: list[str], *, cwd: Path | None = None) -> bytes:
    result = subprocess.run(command, cwd=cwd, capture_output=True, check=False)
    if result.returncode:
        raise ValueError(f"Local command failed ({result.returncode}): {Path(command[0]).name}")
    return result.stdout


def artifact(path: Path, kind: str) -> dict:
    resolved = path.resolve(strict=True)
    if not resolved.is_file() or resolved.stat().st_size <= 0:
        raise ValueError(f"Artifact is missing or empty: {path.name}")
    return {"path": str(resolved), "kind": kind, "sha256": sha256(resolved),
            "bytes": resolved.stat().st_size}


def utc(value: str) -> datetime:
    instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if instant.tzinfo is None:
        raise ValueError("Process timestamps require an explicit timezone")
    return instant.astimezone(timezone.utc)


def validate_identity(ledger: dict, repository: Path) -> None:
    if ledger.get("schema_version") != 1 or ledger.get("product") != PRODUCT:
        raise ValueError("Ledger product identity mismatch")
    if Path(ledger.get("repository_root", "")).resolve() != repository.resolve():
        raise ValueError("Ledger repository_root mismatch")
    if ledger.get("branch") != "main" or not re.fullmatch(r"[1-9][0-9]*", str(ledger.get("revision_token", ""))):
        raise ValueError("Ledger requires main and a positive producer revision token")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", str(ledger.get("receipt_selector", ""))):
        raise ValueError("Ledger requires an explicit local receipt_selector")
    for key, relative in zip(REVISION_KEYS, (".", "Build/Base", "Plugins/HorizonUIPlugin",
                                           "Plugins/HorizonUIPlugin/Source/HorizonUI")):
        revision = ledger.get(key)
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError(f"Ledger has invalid {key}")
        actual = run(["git", "-C", str(repository / relative), "rev-parse", "HEAD"]).decode().strip()
        if actual != revision:
            raise ValueError(f"Checkout differs from ledger {key}")
    for checkout, revision, relative, child in (
        (repository, ledger["demo_revision"], "Build/Base", ledger["base_revision"]),
        (repository, ledger["demo_revision"], "Plugins/HorizonUIPlugin", ledger["plugin_revision"]),
        (repository / "Plugins/HorizonUIPlugin", ledger["plugin_revision"], "Source/HorizonUI", ledger["source_revision"]),
    ):
        fields = run(["git", "-C", str(checkout), "ls-tree", revision, "--", relative]).decode().split()
        if len(fields) < 4 or fields[0] != "160000" or fields[2] != child:
            raise ValueError(f"Ledger Gitlink mismatch: {relative}")


def validate_raw_uat_log(log: Path, label: str) -> list[int]:
    text = log.read_text(encoding="utf-8-sig", errors="replace")
    exits = [int(value) for value in re.findall(r"AutomationTool exiting with ExitCode=(-?\d+)", text)]
    if not exits or any(exits):
        raise ValueError(f"{label}: missing or nonzero raw UAT exit code")
    return exits


def validate_process(process: dict, ledger: dict, task: str) -> dict:
    if process.get("demo_revision") != ledger["demo_revision"] or str(process.get("revision_token")) != ledger["revision_token"]:
        raise ValueError(f"{task}: stale process identity")
    if type(process.get("exit_code")) is not int or process["exit_code"] != 0:
        raise ValueError(f"{task}: wrapper exit code is not zero")
    if process.get("command") != f"pixi run {task}":
        raise ValueError(f"{task}: unexpected execution command")
    started, completed = utc(process["started_at"]), utc(process["completed_at"])
    if completed < started:
        raise ValueError(f"{task}: invalid process interval")
    log = Path(process["log"]).resolve(strict=True)
    exits = validate_raw_uat_log(log, task)
    return {"command": process["command"], "started_at": process["started_at"],
            "completed_at": process["completed_at"], "wrapper_exit_code": 0,
            "uat_exit_code": exits[-1], "raw_uat_exit_codes": exits,
            "policy_result": "passed", "log": artifact(log, "execution-log")}


def validate_producer(producer: dict, ledger: dict) -> str:
    expected = {"BuildConfig": "Development", "Revision": int(ledger["revision_token"]),
                "BranchName": "main", "Platform": "Win64", "ArtifactKind": "Standalone"}
    if any(producer.get(key) != value for key, value in expected.items()):
        raise ValueError("Standalone producer identity mismatch")
    short_revision = producer.get("RevisionHash")
    if not isinstance(short_revision, str) or not re.fullmatch(r"[0-9a-f]{7,40}", short_revision) or not ledger["demo_revision"].startswith(short_revision):
        raise ValueError("Standalone producer source revision mismatch")
    version = producer.get("GameVersion")
    if not isinstance(version, str) or not re.fullmatch(r"5\.8\.0\.[1-9][0-9]*", version):
        raise ValueError("Standalone producer GameVersion mismatch")
    return version


def validate_native_results(index: dict, junit: Path, process: dict, required: dict) -> dict:
    records = index.get("tests")
    if not isinstance(records, list) or not records:
        raise ValueError("QA requires executed native and functional tests")
    names = [record.get("fullTestPath") for record in records]
    native = {name for name in names if isinstance(name, str) and name.startswith("Plugin.")}
    functional = {name for name in names if isinstance(name, str) and name.startswith("Project.Functional Tests.")}
    if len(set(names)) != len(names) or native != NATIVE_TESTS or len(functional) != 29 or set(names) != native | functional:
        raise ValueError("QA native test identities differ from the required suite")
    for record in records:
        if record.get("state") != "Success" or int(record.get("errors", 0)):
            raise ValueError(f"QA native test did not pass: {record.get('fullTestPath')}")
        if any(str(entry.get("event", {}).get("type", "")).lower() == "error"
               for entry in record.get("entries", [])):
            raise ValueError("QA native result contains a runtime error")
    count = len(records)
    if index.get("succeeded", 0) + index.get("succeededWithWarnings", 0) != count or any(
            index.get(key, 0) for key in ("failed", "notRun", "inProcess")):
        raise ValueError("QA index counters differ from native results")
    expected_required = {
        "authoritativeSource": "index.json", "contractId": "kano-required-test-evidence-v1",
        "discoveredTestCount": count, "executedTestCount": count, "matchedExecutedTestCount": count,
        "suiteKey": "full", "status": "passed",
        "automationFilter": "StartsWith:Plugin+StartsWith:_Game+StartsWith:Project.Functional Tests",
    }
    if any(required.get(key) != value for key, value in expected_required.items()):
        raise ValueError("QA production discovered/executed/matched evidence differs from results")
    expected_marker = f"Required suite reported {count} executed test case(s) ({count} discovered), including {count} selected-filter match(es)."
    if expected_marker not in Path(process["log"]).read_text(encoding="utf-8-sig", errors="replace"):
        raise ValueError("QA raw log has no matching discovered/executed/matched evidence")
    created = datetime.strptime(index["reportCreatedOn"], "%Y.%m.%d-%H.%M.%S").replace(tzinfo=timezone.utc)
    # Unreal writes UTC, with second precision.
    if created.timestamp() < utc(process["started_at"]).timestamp() - 1 or created.timestamp() > utc(process["completed_at"]).timestamp() + 1:
        raise ValueError("QA index timestamp is outside the actual process interval")
    root = ET.parse(junit).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("./testsuite")
    cases = [case for suite in suites for case in suite.findall("./testcase")]
    if len(cases) != count or {case.get("name") for case in cases} != set(names):
        raise ValueError("QA JUnit does not match the exact native suite")
    if any(case.find(tag) is not None for case in cases for tag in ("failure", "error", "skipped")):
        raise ValueError("QA JUnit records failures, errors, or skipped tests")
    totals = {key: sum(int(suite.get(key, "0")) for suite in suites)
              for key in ("tests", "failures", "errors", "skipped")}
    if totals != {"tests": count, "failures": 0, "errors": 0, "skipped": 0}:
        raise ValueError("QA JUnit counters differ from its native cases")
    return {"total": count, "passed": count, "failed": 0, "skipped": 0, "errors": 0,
            "discovered": required["discoveredTestCount"], "executed": required["executedTestCount"],
            "matched": required["matchedExecutedTestCount"], "names": sorted(names),
            "native_names": sorted(native), "native_total": 16, "smoke": 4, "product": 6,
            "runtime": 6, "functional": len(functional)}


def validate_coverage(path: Path, repository: Path) -> dict:
    validator = repository / "Build/Base/Script/reports/verify/cobertura_usability.py"
    spec = importlib.util.spec_from_file_location("horizon_production_cobertura_usability", validator)
    if spec is None or spec.loader is None:
        raise ValueError("Production coverage validator cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    status, stats = module.inspect_cobertura(path, expected_sources=[PRODUCT_SOURCE])
    if status != "usable":
        raise ValueError(f"HorizonUI product coverage is unusable: {stats.get('reason')}")
    tree = ET.parse(path).getroot()
    classes = [node for node in tree.findall(".//class")
               if PRODUCT_SOURCE.lower() in node.get("filename", "").replace("\\", "/").lower()]
    lines = [line for node in classes for line in node.findall("./lines/line")]
    covered = sum(int(line.get("hits", "0")) > 0 for line in lines)
    if not lines or not covered:
        raise ValueError("HorizonUI product coverage has no executed source lines")
    return {**artifact(path, "coverage-cobertura"), "product_source": PRODUCT_SOURCE,
            "product_classes": len(classes), "product_lines": len(lines),
            "product_lines_covered": covered, "production_usability": stats,
            "validator": artifact(validator, "production-coverage-validator")}


def safe_members(archive: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    files = {}
    for member in archive.getmembers():
        name = PurePosixPath(member.name)
        if name.is_absolute() or ".." in name.parts or "\\" in member.name or re.match(r"^[A-Za-z]:", member.name) or member.issym() or member.islnk() or member.isdev():
            raise ValueError("Producer archive contains an unsafe member")
        normalized = name.as_posix()
        if normalized in files:
            raise ValueError("Producer archive contains duplicate paths")
        files[normalized] = member
    return files


def payload_files(payload_root: Path) -> dict[str, Path]:
    if payload_root.is_symlink() or (hasattr(payload_root, "is_junction") and payload_root.is_junction()):
        raise ValueError("Current Standalone payload root cannot be a link")
    source_files = {}
    for directory, directories, filenames in os.walk(payload_root, followlinks=False):
        for name in directories + filenames:
            path = Path(directory) / name
            if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
                raise ValueError("Current Standalone payload contains a link")
        for name in filenames:
            path = Path(directory) / name
            if not path.is_file():
                raise ValueError("Current Standalone payload contains a nonregular file")
            source_files[path.relative_to(payload_root).as_posix()] = path
    return source_files


def compare_archive_payload(package_tar: Path, source_files: dict[str, Path]) -> list[dict]:
    proof_entries = []
    with tarfile.open(package_tar, "r:*") as archive:
        members = safe_members(archive)
        regular = {name: member for name, member in members.items() if member.isfile()}
        if set(regular) != set(source_files):
            raise ValueError("Standalone producer tar regular payload membership differs from the current package")
        for name in sorted(source_files):
            source = source_files[name]
            member = regular[name]
            before = source.stat()
            if member.size != before.st_size:
                raise ValueError(f"Standalone tar payload size differs from the current package: {name}")
            source_digest = sha256(source)
            digest = hashlib.sha256()
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"Standalone tar payload cannot be read: {name}")
            with stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            after = source.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError(f"Standalone producer changed during payload validation: {name}")
            if digest.hexdigest() != source_digest:
                raise ValueError(f"Standalone tar payload differs from the current package: {name}")
            proof_entries.append({"path": name, "bytes": before.st_size, "sha256": source_digest})
    return proof_entries


def validate_payload(package_tar: Path, package_root: Path) -> tuple[str, str, dict]:
    relative = f"{PRODUCT}/Binaries/Win64/{PRODUCT}.exe"
    payload_root = package_root / "Standalone"
    executable = payload_root / relative
    if not executable.is_file() or executable.stat().st_size == 0:
        raise ValueError("Current package is missing its native executable")
    proof_entries = compare_archive_payload(package_tar, payload_files(payload_root))
    proof = {"source_root": str(payload_root.resolve()), "regular_files": len(proof_entries),
             "bytes": sum(entry["bytes"] for entry in proof_entries),
             "manifest_sha256": hashlib.sha256(json.dumps(proof_entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
             "validation": "Exact regular member set, size, and SHA256 match the current Standalone producer tree"}
    return ".", relative, proof


def validate_preparation(preparation: dict, ledger: dict, package_tar: Path, package_root: Path,
                         payload_proof: dict) -> None:
    expected = {"schema_version": 1, "kind": "standalone-qa-preparation", "product": PRODUCT,
                "status": "passed", "producer": "local-producer", "branch": ledger["branch"],
                "revision_token": ledger["revision_token"], **{key: ledger[key] for key in REVISION_KEYS}}
    if any(preparation.get(key) != value for key, value in expected.items()):
        raise ValueError("Package preparation receipt source identity mismatch")
    original = preparation.get("source_original_archive", {})
    prepared = preparation.get("prepared_archive", {})
    if original.get("kind") != "standalone-pre-qa-package" or prepared.get("kind") != "standalone-package":
        raise ValueError("Package preparation archive kinds mismatch")
    for record in (original, prepared):
        path = Path(record["path"]).resolve(strict=True)
        if record.get("sha256") != sha256(path) or record.get("bytes") != path.stat().st_size:
            raise ValueError("Package preparation archive digest mismatch")
    if Path(prepared["path"]).resolve() != package_tar.resolve() or Path(original["path"]).resolve() == package_tar.resolve():
        raise ValueError("Package preparation receipt does not select a distinct prepared archive")
    transformation = preparation.get("transformation", {})
    added = transformation.get("added_files", [])
    relative = "Engine/Content/Automation/Report-Template.html"
    if transformation.get("kind") != "qa-report-template-copy" or transformation.get("removed_files") != [] or transformation.get("changed_files") != [] or len(added) != 1 or added[0].get("relative_path") != relative:
        raise ValueError("Package preparation transformation is not the production QA template copy")
    record = added[0]
    source, target = Path(record["source_path"]).resolve(strict=True), Path(record["path"]).resolve(strict=True)
    expected_target = (package_root / "Standalone" / relative).resolve(strict=True)
    if target != expected_target or record.get("sha256") != sha256(source) or record.get("sha256") != sha256(target) or record.get("bytes") != target.stat().st_size:
        raise ValueError("Package preparation template does not match the installed-engine source")
    source_files = payload_files(package_root / "Standalone")
    if relative not in source_files:
        raise ValueError("Package preparation template is missing from the tested producer tree")
    original_files = {name: path for name, path in source_files.items() if name != relative}
    original_proof = compare_archive_payload(Path(original["path"]), original_files)
    proof = preparation.get("payload_proof", {})
    expected_proof = {"original_regular_files": len(original_proof),
                      "prepared_regular_files": payload_proof["regular_files"],
                      "source_regular_files": len(source_files),
                      "original_subset_matches_source": True, "prepared_matches_source": True}
    if any(proof.get(key) != value for key, value in expected_proof.items()):
        raise ValueError("Package preparation full member evidence differs from observed payloads")
    process = preparation.get("process", {})
    if process.get("exit_code") != 0 or process.get("native_producer") != "Build/Base/Script/common.sh:build_publish_standalone_archive":
        raise ValueError("Package preparation was not produced by the production archive function")


def validate_libraries(ledger: dict, unreal: Path, common: Path) -> list[dict]:
    evidence = []
    for key, directory in (("unreal", unreal), ("common", common)):
        revision, digest = LIBRARY_EXPORTS[key]
        if ledger.get("library_pins", {}).get(key) != revision:
            raise ValueError(f"Unexpected {key} production library pin")
        archive_path = directory.parent / f"{'unreal' if key == 'unreal' else '_common'}-{revision}.tar"
        if sha256(archive_path) != digest:
            raise ValueError(f"{key} clean library export digest mismatch")
        with tarfile.open(archive_path, "r:") as archive:
            members = safe_members(archive)
            expected = {name: hashlib.sha256(archive.extractfile(member).read()).hexdigest()
                        for name, member in members.items() if member.isfile()}
        observed = {path.relative_to(directory).as_posix(): sha256(path)
                    for path in directory.rglob("*") if path.is_file()}
        if observed != expected:
            raise ValueError(f"{key} production library differs from its pinned clean export")
        evidence.append({"library": key, "revision": revision, "export_tar": str(archive_path),
                         "sha256": digest, "verified_files": len(expected)})
    return evidence


def production_report_functions(repository: Path, revision: str) -> str:
    """Read exact committed function bodies, without common.sh initialization."""
    source = run(["git", "-C", str(repository / "Build/Base"), "show", f"{revision}:Script/common.sh"]).decode()
    functions = []
    for name in ("build_python", "build_archive_filename_branch", "build_validate_gauntlet_path_segment",
                 "build_publish_test_report_archive"):
        match = re.search(rf"(?m)^{name}\(\) \{{\n.*?^\}}\n", source, re.DOTALL)
        if match is None:
            raise ValueError(f"Production report archive function is missing: {name}")
        functions.append(match.group(0))
    return "\n".join(functions)


def finalize(args: argparse.Namespace) -> dict:
    repository = args.repository_root.resolve(strict=True)
    ledger = read_object(args.ledger)
    validate_identity(ledger, repository)
    libraries = validate_libraries(ledger, args.unreal_library, args.common_library)
    tar_version = run([str(args.tar), "--version"]).decode(errors="replace").splitlines()[0]
    if not tar_version.startswith("tar (GNU tar)"):
        raise ValueError("Production finalization requires an explicitly selected existing GNU tar")
    build_raw, qa_raw = read_object(args.build_process), read_object(args.qa_process)
    build = validate_process(build_raw, ledger, "build-win64-standalone-development")
    qa = validate_process(qa_raw, ledger, "run-win64-standalone-gauntlet-test-with-opencppcoverage")
    if utc(qa_raw["started_at"]) < utc(build_raw["completed_at"]):
        raise ValueError("QA started before the matching build completed")
    producer_bytes = args.producer_metadata.read_bytes()
    producer = json.loads(producer_bytes.decode("utf-8-sig"))
    version = validate_producer(producer, ledger)
    package_root = args.package_root.resolve(strict=True)
    expected_root = repository / "Intermediate/BuildArtifacts/BuildPackage/Win64/main" / f"{version}.{ledger['revision_token']}" / "Development"
    if package_root != expected_root.resolve(strict=True):
        raise ValueError("Package root does not match the producer identity")
    report_root = package_root / "StandaloneTestReport"
    index_path, junit_path = report_root / "Result/index.json", report_root / "Result/junit-report.xml"
    required_path = report_root / "Result/required-test-evidence.json"
    tests = validate_native_results(read_object(index_path), junit_path, qa_raw, read_object(required_path))
    coverage_paths = [args.coverage_product.resolve(strict=True)] if args.coverage_product else list((report_root / "Coverage").rglob("cobertura.xml"))
    if len(coverage_paths) != 1:
        raise ValueError("QA requires exactly one current canonical coverage product")
    coverage = validate_coverage(coverage_paths[0], repository)
    expected_executable = str(package_root / "Standalone" / PRODUCT / "Binaries/Win64" / f"{PRODUCT}.exe").replace("\\", "/").lower()
    packages = ET.parse(coverage_paths[0]).getroot().findall(".//package")
    if len(packages) != 1 or packages[0].get("name", "").replace("\\", "/").lower() != expected_executable:
        raise ValueError("Coverage product does not match the current Standalone executable")
    for path in (index_path, junit_path, required_path, coverage_paths[0]):
        if path.stat().st_mtime < utc(qa_raw["started_at"]).timestamp() - 1 or path.stat().st_mtime > utc(qa_raw["completed_at"]).timestamp() + 1:
            raise ValueError(f"QA evidence timestamp is outside the actual process interval: {path.name}")
    package_name = f"{PRODUCT}-Win64-main-{ledger['revision_token']}-Development-Standalone.tar"
    report_name = f"{PRODUCT}-Win64-main-{ledger['revision_token']}-Development-StandaloneTestReport.tar"
    producer_package = args.package_tar.resolve(strict=True)
    if producer_package.name != package_name:
        raise ValueError("Explicit Standalone archive name differs from the producer identity")
    staged_path, executable_path, payload_proof = validate_payload(producer_package, package_root)
    preparation_bytes = args.package_preparation_receipt.read_bytes() if args.package_preparation_receipt else None
    preparation = json.loads(preparation_bytes.decode("utf-8-sig")) if preparation_bytes else None
    if preparation is not None:
        validate_preparation(preparation, ledger, producer_package, package_root, payload_proof)

    destination = args.archive_root.resolve()
    validation_root = repository.parent / "_validation"
    if not destination.is_relative_to(validation_root.resolve()) or destination.exists():
        raise ValueError("Archive root must be a fresh directory under the workspace _validation root")
    if any(token in str(destination) for token in ("'", '"', "`", "$", "\n", "\r")):
        raise ValueError("Archive root cannot contain shell expansion characters")
    destination.mkdir(parents=True)
    workspace = destination / ".local-finalizer"
    tools = workspace / "tools"
    tools.mkdir(parents=True)
    tar_executable = str(args.tar.resolve(strict=True)).replace("\\", "/")
    if any(token in tar_executable for token in ("'", "\n", "\r", "$", "`")):
        raise ValueError("GNU tar executable path cannot contain shell expansion characters")
    (tools / "tar").write_text(f"#!/bin/sh\nexec '{tar_executable}' \"$@\"\n", encoding="utf-8")
    context = workspace / "BuildPackage/Win64/main" / ledger["revision_token"] / "Development"
    fragment = context / "MetadataFragments/Win64-Standalone"
    fragment.mkdir(parents=True)
    (fragment / "payload-layout.properties").write_text(
        f"stagedBuildPath={staged_path}\nexecutablePath={executable_path}\n", encoding="utf-8")
    descriptor = run(["git", "-C", str(repository), "show", f"{ledger['demo_revision']}:{PRODUCT}.uproject"])
    (workspace / f"{PRODUCT}.uproject").write_bytes(descriptor)
    metadata_copy = workspace / "Build/Metadata/Win64_Standalone.json"
    metadata_copy.parent.mkdir(parents=True)
    metadata_copy.write_bytes(producer_bytes)
    producer_snapshot = destination / "Win64_Standalone.producer.json"
    producer_snapshot.write_bytes(producer_bytes)
    preparation_snapshot = destination / "package-preparation-receipt.json" if preparation else None
    if preparation_snapshot:
        preparation_snapshot.write_bytes(preparation_bytes)
    # Copy exact producer metadata files; never search older versions for a fallback.
    for name in ("Manifest_UFSFiles_Win64.txt", "Manifest_NonUFSFiles_Win64.txt", "Manifest_DebugFiles_Win64.txt"):
        source = package_root / "Standalone" / name
        if source.is_file():
            shutil.copyfile(source, context / name)
    package_tar = destination / package_name
    shutil.copyfile(producer_package, package_tar)
    report_tar = destination / report_name
    finalized_report_root = report_root
    coverage_relative = coverage_paths[0].relative_to(report_root).as_posix() if coverage_paths[0].is_relative_to(report_root) else "Coverage/local-native/cobertura.xml"
    if not coverage_paths[0].is_relative_to(report_root):
        finalized_report_root = workspace / "QAReport"
        shutil.copytree(report_root, finalized_report_root)
        coverage_copy = finalized_report_root / coverage_relative
        coverage_copy.parent.mkdir(parents=True)
        shutil.copyfile(coverage_paths[0], coverage_copy)
        coverage["staged_report_path"] = coverage_relative
        coverage["staging_reason"] = "Current coverage producer used an explicit shorter output path"
    report_script = workspace / "production-report-archive.sh"
    report_script.write_text("#!/usr/bin/env bash\nset -euo pipefail\n" +
                             production_report_functions(repository, ledger["base_revision"]) +
                             '\nbuild_publish_test_report_archive "$HORIZON_REPORT_ROOT" "$BUILD_ARCHIVE_ROOT" Standalone\n',
                             encoding="utf-8")
    # Base publishes before its local JUnit override. Refresh with that unchanged
    # production function after validating the current Result/JUnit/coverage files.
    inputs = {
        "workspace": str(workspace), "archive_root": str(destination), "repository_root": str(repository),
        "unreal_library": str(args.unreal_library.resolve()), "common_library": str(args.common_library.resolve()),
        "bash": str(args.bash.resolve()), "python": sys.executable, "product": PRODUCT,
        "tar": tar_executable,
        "revision": ledger["demo_revision"], "revision_token": ledger["revision_token"],
        "receipt_selector": ledger["receipt_selector"], "report_root": str(finalized_report_root),
        "report_script": str(report_script),
        "package_root": str(workspace / "BuildPackage"), "build_timestamp": build_raw["completed_at"],
    }
    input_path = workspace / "production-helper-input.json"
    write_object(input_path, inputs)
    groovy = Path(__file__).with_name("horizon_buildqa_receipts.groovy")
    result = subprocess.run([str(args.java), "-cp", args.groovy_classpath,
                             "groovy.ui.GroovyMain", str(groovy), str(input_path)],
                            capture_output=True, check=False)
    (destination / "production-helper.log").write_bytes(result.stdout + result.stderr)
    if result.returncode:
        raise ValueError("Production finalization failed; inspect isolated production-helper.log")
    outputs = read_object(workspace / "production-helper-output.json")
    metadata_tar = destination / outputs["metadata_artifact"]
    with tarfile.open(metadata_tar, "r:") as archive:
        members = safe_members(archive)
        member = members.get("metadata/build-artifact-manifest.json")
        if member is None:
            raise ValueError("Production BuildMetadata manifest is missing")
        manifest = json.load(archive.extractfile(member))
        expected = {"artifactLayout": "development-build-metadata-v1", "projectName": PRODUCT,
                    "branch": "main", "revision": ledger["revision_token"], "configuration": "Development",
                    "sourceRevision": ledger["demo_revision"], "requiresSourceCheckout": False}
        if any(manifest.get(key) != value for key, value in expected.items()):
            raise ValueError("Production BuildMetadata source identity mismatch")
        target = manifest.get("targets", {}).get("Win64-Standalone", {})
        if target.get("standaloneArtifact") != package_name or target.get("testReportArtifact") != report_name:
            raise ValueError("Production BuildMetadata artifact references mismatch")
    with tarfile.open(report_tar, "r:") as archive:
        members = safe_members(archive)
        for relative, path in (("Result/index.json", index_path), ("Result/junit-report.xml", junit_path),
                               ("Result/required-test-evidence.json", required_path),
                               (coverage_relative, coverage_paths[0])):
            if relative not in members or hashlib.sha256(archive.extractfile(members[relative]).read()).hexdigest() != sha256(path):
                raise ValueError("Final report tar does not contain the exact current QA evidence")
    archive_records = [artifact(package_tar, "standalone-package"), artifact(report_tar, "native-test-report"),
                       artifact(metadata_tar, "development-build-metadata")]
    sidecars = []
    for record in archive_records:
        path = Path(record["path"])
        summary_path, csv_path = Path(str(path) + ".manifest.summary.json"), Path(str(path) + ".manifest.csv")
        summary = read_object(summary_path)
        if summary.get("sidecarKind") != "kano-tar-manifest-summary" or summary.get("archiveSha256") != record["sha256"] or summary.get("manifestCsvSha256") != sha256(csv_path):
            raise ValueError("Canonical production TAR sidecar digest mismatch")
        sidecars.extend((artifact(csv_path, "tar-manifest-csv"), artifact(summary_path, "tar-manifest-summary")))
    common = {"schema_version": 1, "product": PRODUCT, "status": "passed",
              **{key: ledger[key] for key in REVISION_KEYS}, "branch": "main",
              "revision_token": ledger["revision_token"], "game_version": version,
              "receipt_selector": ledger["receipt_selector"], "execution_environment": "local",
              "library_pins": ledger["library_pins"], "library_exports": libraries,
              "production_helper_calls": outputs["calls"], "transport_attempts": outputs["transport_attempts"],
              "local_transport": {"bash": artifact(args.bash, "local-bash-runtime"),
                                  "tar": {**artifact(args.tar, "local-gnu-tar-runtime"), "version": tar_version},
                                  "tar_binding": "Isolated PATH shim forwards unchanged production arguments"},
              "created_at": datetime.now(timezone.utc).isoformat()}
    build_receipt = {**common, "kind": "build", "process": build, "uat_exit_code": build["uat_exit_code"],
                     "wrapper_exit_code": build["wrapper_exit_code"], "policy_result": build["policy_result"],
                     "producer": producer, "payload_proof": payload_proof,
                     "artifacts": [archive_records[0], archive_records[2], *sidecars, artifact(producer_snapshot, "standalone-producer-metadata")]}
    if preparation_snapshot:
        build_receipt["package_preparation"] = preparation
        build_receipt["artifacts"].append(artifact(preparation_snapshot, "standalone-qa-preparation-receipt"))
    qa_receipt = {**common, "kind": "qa", "process": qa, "uat_exit_code": qa["uat_exit_code"],
                  "wrapper_exit_code": qa["wrapper_exit_code"], "policy_result": qa["policy_result"],
                  "tests": tests, "coverage": coverage,
                  "artifacts": [archive_records[1], *sidecars, artifact(index_path, "native-automation-index"),
                                artifact(junit_path, "native-junit"), artifact(required_path, "required-test-evidence"), coverage]}
    write_object(destination / "build-receipt.json", build_receipt)
    write_object(destination / "qa-receipt.json", qa_receipt)
    summary = {"status": "passed", "build_receipt": str(destination / "build-receipt.json"),
               "qa_receipt": str(destination / "qa-receipt.json"), "archives": archive_records,
               "sidecars": sidecars, "tests": tests, "coverage": coverage}
    write_object(destination / "buildqa-result.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repository-root", "ledger", "build-process", "qa-process", "package-root", "package-tar", "producer-metadata",
                 "archive-root", "unreal-library", "common-library", "java", "bash", "tar"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--groovy-classpath", required=True)
    parser.add_argument("--coverage-product", type=Path,
                        help="Explicit current coverage XML when the producer used a shorter path")
    parser.add_argument("--package-preparation-receipt", type=Path,
                        help="Production QA template preparation provenance for an explicitly repacked producer tar")
    args = parser.parse_args()
    try:
        result = finalize(args)
        print(json.dumps({"status": result["status"], "build_receipt": result["build_receipt"],
                          "qa_receipt": result["qa_receipt"], "native_tests": result["tests"]["native_total"],
                          "total_tests": result["tests"]["total"]}, indent=2))
        return 0
    except (OSError, ValueError, KeyError, ET.ParseError, tarfile.TarError) as failure:
        print(f"Build/QA receipt finalization rejected: {failure}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
