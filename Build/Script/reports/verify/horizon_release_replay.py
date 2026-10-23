#!/usr/bin/env python3
"""Replay pinned release helpers against verified local HorizonUI artifacts.

This executes production Groovy methods with a bounded local file binding. It
does not execute the Jenkins pipeline or publish any artifact. A production
gate failure remains a blocked replay, even when its input belongs to a disabled
stage. Receipts and fixture tests are deliberately separate.

The Demo, Build/Base, Plugin, and HorizonUI source checkouts must each be at the
exact source revision recorded in the ledger and receipts. A later commit does
not qualify: rerunning old receipts requires matching source checkouts. Select a
fresh output directory and existing local Groovy core, JSON, and dateutil jars.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone

import horizon_buildqa_receipts as buildqa


PRODUCT = "HorizonUIPluginDemo"
LIBRARY_EXPORTS = {
    "unreal": (
        "c8d76ef66589910c489f5f0a821bf9b24f322fe9",
        "4e3f303c2752694ba8f1fcafff82a4a70fbc3751050d253f49a07b8fc4b98f22",
    ),
    "common": (
        "eb876a9f2ac5237dd2d649b7e9b814dd07f233c8",
        "a4f30e012e7dbb64c227fa939d4436f55d2d5da323477a3051e3f65656559f1d",
    ),
}
REVISION_KEYS = ("demo_revision", "base_revision", "plugin_revision", "source_revision")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


def write_object(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run(command: list[str], *, cwd: Path | None = None) -> bytes:
    completed = subprocess.run(command, cwd=cwd, capture_output=True, check=False)
    if completed.returncode:
        # Commands are local and never include remote URLs or credentials.
        raise ValueError(f"Local command failed ({completed.returncode}): {command[0]}")
    return completed.stdout


def git(repo: Path, *arguments: str) -> bytes:
    return run(["git", "-C", str(repo), *arguments])


def validate_identity(ledger: dict, receipt: dict, name: str) -> None:
    if receipt.get("product") != PRODUCT or ledger.get("product") != PRODUCT:
        raise ValueError(f"{name}: product identity mismatch")
    for key in REVISION_KEYS:
        expected = ledger.get(key)
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{40}", expected):
            raise ValueError(f"Ledger has invalid {key}")
        if receipt.get(key) != expected:
            raise ValueError(f"{name}: {key} mismatch")
    if ledger.get("branch") != "main" or not re.fullmatch(r"[1-9][0-9]*", str(ledger.get("revision_token", ""))):
        raise ValueError("Ledger requires main and a positive producer revision token")
    if not isinstance(ledger.get("receipt_selector"), str) or not re.fullmatch(r"[A-Za-z0-9._-]+", ledger["receipt_selector"]):
        raise ValueError("Ledger requires an explicit receipt_selector")
    pins = ledger.get("library_pins")
    if (not isinstance(pins, dict) or set(pins) != {"unreal", "common"}
            or any(not isinstance(pin, str) or not re.fullmatch(r"[0-9a-f]{40}", pin) for pin in pins.values())):
        raise ValueError("Ledger requires exact shared-library revisions")
    for key in ("branch", "revision_token", "receipt_selector", "library_pins"):
        if receipt.get(key) != ledger[key]:
            raise ValueError(f"{name}: {key} mismatch")
    if receipt.get("kind") != name.lower():
        raise ValueError(f"{name}: receipt kind mismatch")
    if receipt.get("status") != "passed":
        raise ValueError(f"{name}: receipt is not passed")


def validate_buildqa_identity(ledger: dict, build: dict, qa: dict) -> str:
    validate_identity(ledger, build, "Build")
    validate_identity(ledger, qa, "QA")
    records = build.get("artifacts")
    if not isinstance(records, list):
        raise ValueError("Build: producer metadata artifact is required")
    selected = [record for record in records if record.get("kind") == "standalone-producer-metadata"]
    if len(selected) != 1:
        raise ValueError("Build: requires exactly one standalone-producer-metadata artifact")
    snapshot = read_object(Path(validate_artifact(selected[0])["path"]))
    if build.get("producer") != snapshot:
        raise ValueError("Build: inline producer differs from the hash-verified metadata snapshot")
    version = buildqa.validate_producer(snapshot, ledger)
    if build.get("game_version") != version or qa.get("game_version") != version:
        raise ValueError("Build/QA game_version differs from the matching producer")
    return version


def validate_execution(receipt: dict, name: str, command: str) -> dict:
    process = receipt.get("process")
    if not isinstance(process, dict) or process.get("command") != command:
        raise ValueError(f"{name}: missing or unexpected process command")
    started, completed = buildqa.utc(process["started_at"]), buildqa.utc(process["completed_at"])
    if completed < started:
        raise ValueError(f"{name}: invalid process interval")
    for result in (receipt, process):
        if type(result.get("wrapper_exit_code")) is not int or result["wrapper_exit_code"] != 0:
            raise ValueError(f"{name}: wrapper exit code is not zero")
    log = validate_artifact(process["log"])
    if log.get("kind") != "execution-log":
        raise ValueError(f"{name}: missing raw execution log")
    exits = buildqa.validate_raw_uat_log(Path(log["path"]), name)
    for result in (receipt, process):
        if type(result.get("uat_exit_code")) is not int or result["uat_exit_code"] != exits[-1]:
            raise ValueError(f"{name}: UAT exit code differs from the raw log")
        if result.get("policy_result") != "passed":
            raise ValueError(f"{name}: policy result is not passed")
    history = process.get("raw_uat_exit_codes")
    if not isinstance(history, list) or any(type(value) is not int for value in history) or history != exits:
        raise ValueError(f"{name}: raw UAT exit history differs from the log")
    return {"wrapper_exit_code": process["wrapper_exit_code"], "uat_exit_code": exits[-1],
            "raw_uat_exit_codes": exits, "policy_result": process["policy_result"], "log": log}


def validate_tests(qa: dict) -> dict:
    execution = validate_execution(qa, "QA", "pixi run run-win64-standalone-gauntlet-test-with-opencppcoverage")
    records = qa.get("artifacts")
    if not isinstance(records, list):
        raise ValueError("QA: native evidence artifacts are required")
    evidence = {}
    for kind in ("native-automation-index", "native-junit", "required-test-evidence", "native-test-report"):
        selected = [record for record in records if record.get("kind") == kind]
        if len(selected) != 1:
            raise ValueError(f"QA: requires exactly one {kind} artifact")
        evidence[kind] = validate_artifact(selected[0])
    process = {**qa["process"], "log": execution["log"]["path"]}
    tests = buildqa.validate_native_results(
        read_object(Path(evidence["native-automation-index"]["path"])),
        Path(evidence["native-junit"]["path"]), process,
        read_object(Path(evidence["required-test-evidence"]["path"])))
    summary = qa.get("tests")
    if (not isinstance(summary, dict) or summary != tests
            or any(type(summary.get(key)) is not int for key in tests if type(tests[key]) is int)):
        raise ValueError("QA: receipt test summary differs from the required native evidence")
    with tarfile.open(evidence["native-test-report"]["path"], "r:*") as archive:
        members = buildqa.safe_members(archive)
        for relative, kind in (("Result/index.json", "native-automation-index"),
                               ("Result/junit-report.xml", "native-junit"),
                               ("Result/required-test-evidence.json", "required-test-evidence")):
            record, member = evidence[kind], members.get(relative)
            if member is None or not member.isfile() or member.size != record["bytes"]:
                raise ValueError(f"QA: report archive is missing matching native evidence: {relative}")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"QA: report archive native evidence is unreadable: {relative}")
            with stream:
                observed = hashlib.sha256(stream.read()).hexdigest()
            if observed != record["sha256"]:
                raise ValueError(f"QA: report archive native evidence digest mismatch: {relative}")
    return {"tests": tests, **execution}


def validate_preset(ledger: dict, preset: dict) -> None:
    if preset.get("schema_version") != 1 or preset.get("product") != PRODUCT or preset.get("profile") != "horizon-ui":
        raise ValueError("Replay preset identity mismatch")
    if preset.get("library_pins") != ledger.get("library_pins"):
        raise ValueError("Replay preset library pins differ from ledger")
    publish = preset.get("publish_parameters", {})
    required = {
        "UPSTREAM_JOB_TYPE": "Development", "bUseSpecificUpstreamBuild": True,
        "RELEASE_VERSION": "5.8.0", "EXPECTED_UNREAL_ENGINE_VERSION": "5.8.0",
        "RELEASE_NOTES_FILE": ledger["release"]["curated_notes"]["git_path"],
        "MARKETPLACE_PLUGIN_NAME": "HorizonUIPlugin", "MARKETPLACE_UPLOAD_ACTION": "DRY_RUN",
        "GITHUB_RELEASE_ACTION": "SKIP", "bStageMarketplacePluginPackage": True,
        "bDeployNuGetPackage": False, "bPublishGitHubPages": False, "bSyncToGitHub": False,
        "bCreateGitHubRelease": False, "bGitHubReleaseNotesOnly": True,
        "bForceUpdateReleaseTag": False, "bReplaceExistingGitHubRelease": False,
    }
    if publish != required:
        raise ValueError("Publish preset differs from the bounded offline controls")
    if preset.get("content_prep_parameters") != {
        "SOURCE_BRANCH": "main", "RELEASE_VERSION": "5.8.0", "RELEASE_TAG": "v5.8.0",
        "DRY_RUN": True, "AI_CONTENT_COMMAND": "", "DISCOVER_AGENT_MODELS": False,
        "COMMIT_CONTENT_CHANGES": False, "PUSH_CONTENT_CHANGES": False,
    }:
        raise ValueError("ContentPrep preset differs from prompt-only controls")
    if not isinstance(ledger.get("receipt_selector"), str) or not ledger["receipt_selector"].strip():
        raise ValueError("Ledger requires an explicit local receipt_selector")


def validate_artifact(record: dict) -> dict:
    path = Path(record["path"]).resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"Artifact is not a regular file: {path}")
    expected = record.get("sha256")
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError(f"Artifact has invalid SHA256: {path.name}")
    observed = sha256(path)
    if expected != observed:
        raise ValueError(f"Artifact SHA256 mismatch: {path.name}")
    return {**record, "path": str(path), "sha256": observed, "bytes": path.stat().st_size}


def require_receipt_artifact(record: dict, artifacts: list[dict], label: str) -> None:
    if not any(item.get("receipt") == label and item["path"] == record["path"]
               and item["sha256"] == record["sha256"] for item in artifacts):
        raise ValueError(f"Selected artifact is not traced to its required {label} receipt")


def validate_sidecars(sidecars: list[dict], artifacts: list[dict]) -> list[dict]:
    evidence = []
    for record in sidecars:
        if not record["path"].endswith(".manifest.summary.json"):
            continue
        summary = read_object(Path(record["path"]))
        if summary.get("schemaVersion") != 1 or summary.get("sidecarKind") != "kano-tar-manifest-summary":
            raise ValueError("Unexpected canonical tar summary schema")
        archives = list({item["path"]: item for item in artifacts
                         if Path(item["path"]).name == summary.get("archiveFileName")}.values())
        if len(archives) != 1:
            raise ValueError("Tar summary does not identify exactly one receipted archive")
        archive = archives[0]
        if summary.get("archiveSha256") != archive["sha256"] or summary.get("archiveSizeBytes") != archive["bytes"]:
            raise ValueError("Tar summary digest/size differs from receipted archive")
        csv_name = Path(summary.get("manifestCsv", "")).name
        csv_records = [item for item in sidecars if Path(item["path"]).name == csv_name]
        if len(csv_records) != 1 or csv_records[0]["sha256"] != summary.get("manifestCsvSha256"):
            raise ValueError("Tar summary CSV digest differs from receipted sidecar")
        if type(summary.get("entryCount")) is not int or summary["entryCount"] <= 0:
            raise ValueError("Tar summary has no archive entries")
        evidence.append({"archive": archive["path"], "archive_sha256": archive["sha256"],
                         "summary": record["path"], "csv": csv_records[0]["path"],
                         "entry_count": summary["entryCount"]})
    if not evidence:
        raise ValueError("No canonical tar manifest summaries were supplied")
    return evidence


def validate_build_metadata(record: dict, ledger: dict, repo: Path, producer: dict) -> dict:
    expected_manifest = "metadata/build-artifact-manifest.json"
    expected_project = f"metadata/project/{PRODUCT}.uproject"
    expected_producer = "metadata/targets/Win64-Standalone/Build/Metadata/Win64_Standalone.json"
    with tarfile.open(record["path"], "r:*") as archive:
        members = buildqa.safe_members(archive)
        payloads = {}
        for name in (expected_manifest, expected_project, expected_producer):
            member = members.get(name)
            if member is None or not member.isfile() or member.size > 2 * 1024 * 1024:
                raise ValueError(f"BuildMetadata tar missing bounded regular member: {name}")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"Unreadable BuildMetadata member: {name}")
            payloads[name] = stream.read()
    if json.loads(payloads[expected_producer].decode("utf-8-sig")) != producer:
        raise ValueError("BuildMetadata archived producer differs from the verified metadata snapshot")
    manifest = json.loads(payloads[expected_manifest].decode("utf-8-sig"))
    if (manifest.get("artifactLayout") != "development-build-metadata-v1"
            or manifest.get("projectName") != PRODUCT
            or manifest.get("sourceRevision") != ledger["demo_revision"]
            or manifest.get("requiresSourceCheckout") is not False):
        raise ValueError("BuildMetadata manifest identity/layout mismatch")
    target = manifest.get("targets", {}).get("Win64-Standalone", {})
    release = ledger["release"]
    if (target.get("standaloneArtifact") != Path(release["build_package"]["path"]).name
            or target.get("testReportArtifact") != Path(release["test_report"]["path"]).name
            or target.get("projectDescriptorPath") != expected_project):
        raise ValueError("BuildMetadata target pointers differ from selected release artifacts")
    if payloads[expected_project] != git(repo, "show", f"{ledger['demo_revision']}:{PRODUCT}.uproject"):
        raise ValueError("BuildMetadata project descriptor differs from committed build source")
    return {"archive": record["path"], "sha256": record["sha256"], "manifest": manifest,
            "committed_project_descriptor_sha256": hashlib.sha256(payloads[expected_project]).hexdigest()}


def tracked_blobs(repo: Path, revision: str) -> dict[str, str]:
    result = {}
    for entry in git(repo, "ls-tree", "-rz", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        metadata, path = entry.split(b"\t", 1)
        _mode, kind, oid = metadata.split()
        if kind == b"blob":
            result[path.decode("utf-8")] = oid.decode("ascii")
    return result


def worktree_blob_ids(repo: Path, paths: list[str]) -> dict[str, str]:
    if any("\n" in path or "\r" in path for path in paths):
        raise ValueError("Marketplace source inventory contains a multiline path")
    completed = subprocess.run(["git", "-C", str(repo), "hash-object", "--stdin-paths"],
                               input=("\n".join(paths) + "\n").encode("utf-8"),
                               capture_output=True, check=False)
    hashes = completed.stdout.decode("ascii").splitlines()
    if completed.returncode or len(hashes) != len(paths):
        raise ValueError("Could not verify Marketplace source Git clean-filter identities")
    return dict(zip(paths, hashes))


def verify_pinned_file(repo: Path, revision: str, relative: str) -> dict:
    committed = git(repo, "show", f"{revision}:{relative}")
    committed_oid = git(repo, "rev-parse", f"{revision}:{relative}").decode("ascii").strip()
    executed_oid = worktree_blob_ids(repo, [relative])[relative]
    if executed_oid != committed_oid:
        raise ValueError("Marketplace producer differs from pinned Build/Base source after Git clean filters")
    return {
        "path": relative, "source_revision": revision, "git_blob_oid": committed_oid,
        "executed_clean_blob_oid": executed_oid,
        "committed_blob_sha256": hashlib.sha256(committed).hexdigest(),
        "executed_file_sha256": sha256(repo / relative),
        "identity_policy": "pinned-git-blob-with-checkout-clean-filters",
    }


def validate_source_package(repo: Path, ledger: dict, package: dict, workspace: Path) -> dict:
    plugin_prefix = "Plugins/HorizonUIPlugin/"
    source_prefix = plugin_prefix + "Source/HorizonUI/"
    blobs = {plugin_prefix + path: oid for path, oid in tracked_blobs(
        repo / "Plugins/HorizonUIPlugin", ledger["plugin_revision"]).items()}
    blobs.update({source_prefix + path: oid for path, oid in tracked_blobs(
        repo / "Plugins/HorizonUIPlugin/Source/HorizonUI", ledger["source_revision"]).items()})
    expected_names = package.get("includedFiles", [])
    if len(expected_names) != package.get("includedFileCount") or len(set(expected_names)) != len(expected_names):
        raise ValueError("Marketplace producer file inventory is inconsistent")
    descriptor = plugin_prefix + "HorizonUIPlugin.uplugin"
    plugin_files = [path[len(plugin_prefix):] for path in expected_names if not path.startswith(source_prefix)]
    source_files = [path[len(source_prefix):] for path in expected_names if path.startswith(source_prefix)]
    worktree_ids = {plugin_prefix + path: oid for path, oid in worktree_blob_ids(
        repo / "Plugins/HorizonUIPlugin", plugin_files).items()}
    worktree_ids.update({source_prefix + path: oid for path, oid in worktree_blob_ids(
        repo / "Plugins/HorizonUIPlugin/Source/HorizonUI", source_files).items()})
    with zipfile.ZipFile(workspace / package["packagePath"]) as archive:
        if set(archive.namelist()) != set(expected_names) or len(archive.namelist()) != len(expected_names):
            raise ValueError("Marketplace zip members differ from the producer inventory")
        for name in expected_names:
            relative = PurePosixPath(name)
            if relative.is_absolute() or ".." in relative.parts or not name.startswith(plugin_prefix):
                raise ValueError("Marketplace producer inventory contains an unsafe path")
            source_bytes = (repo / relative).read_bytes()
            if blobs.get(name) != worktree_ids.get(name):
                raise ValueError(f"Marketplace source file differs from pinned tracked source: {name}")
            zipped = archive.read(name)
            if name == descriptor:
                original = json.loads(source_bytes.decode("utf-8-sig"))
                patched = json.loads(zipped.decode("utf-8-sig"))
                if patched != {**original, "Installed": True}:
                    raise ValueError("Marketplace zip descriptor changed fields beyond Installed=true")
            elif zipped != source_bytes:
                raise ValueError(f"Marketplace zip payload differs from pinned source: {name}")
    return {"tracked_source_files_verified": len(expected_names),
            "source_policy": "pinned-git-blobs-with-checkout-clean-filters",
            "zip_payload_policy": "validated-checkout-bytes-except-descriptor-installed-true"}


def validate_libraries(ledger: dict, unreal: Path, common: Path) -> list[dict]:
    evidence = []
    for kind, directory in (("unreal", unreal), ("common", common)):
        revision, expected_digest = LIBRARY_EXPORTS[kind]
        if ledger.get("library_pins", {}).get(kind) != revision:
            raise ValueError(f"Unexpected {kind} library pin")
        stem = "unreal" if kind == "unreal" else "_common"
        archive_path = directory.parent / f"{stem}-{revision}.tar"
        if sha256(archive_path) != expected_digest:
            raise ValueError(f"{kind} clean export TAR hash mismatch")
        with tarfile.open(archive_path, "r:") as archive:
            expected_files = {}
            for member in archive.getmembers():
                name = PurePosixPath(member.name)
                if name.is_absolute() or ".." in name.parts or member.issym() or member.islnk():
                    raise ValueError(f"{kind} export contains an unsafe member")
                if member.isfile():
                    stream = archive.extractfile(member)
                    if stream is None:
                        raise ValueError(f"{kind} export member is unreadable")
                    expected_files[name.as_posix()] = hashlib.sha256(stream.read()).hexdigest()
            observed_files = {
                path.relative_to(directory).as_posix(): sha256(path)
                for path in directory.rglob("*") if path.is_file()
            }
            if observed_files != expected_files:
                raise ValueError(f"{kind} clean export differs from its pinned TAR")
        evidence.append({"library": kind, "revision": revision, "export_tar": str(archive_path),
                         "sha256": expected_digest, "verified_files": len(expected_files)})
    return evidence


def validate_repository(ledger: dict) -> tuple[Path, dict]:
    repo = Path(ledger["repository_root"]).resolve(strict=True)
    repos = {
        "demo_revision": repo,
        "base_revision": repo / "Build/Base",
        "plugin_revision": repo / "Plugins/HorizonUIPlugin",
        "source_revision": repo / "Plugins/HorizonUIPlugin/Source/HorizonUI",
    }
    for key, checkout in repos.items():
        if git(checkout, "rev-parse", "HEAD").decode().strip() != ledger[key]:
            raise ValueError(f"Checkout does not match ledger {key}")
    links = []
    for owner, revision, relative, child in (
        (repo, ledger["demo_revision"], "Build/Base", ledger["base_revision"]),
        (repo, ledger["demo_revision"], "Plugins/HorizonUIPlugin", ledger["plugin_revision"]),
        (repos["plugin_revision"], ledger["plugin_revision"], "Source/HorizonUI", ledger["source_revision"]),
    ):
        line = git(owner, "ls-tree", revision, "--", relative).decode().strip()
        fields = line.split()
        if len(fields) < 4 or fields[0] != "160000" or fields[2] != child:
            raise ValueError(f"Gitlink mismatch: {relative}")
        links.append({"path": relative, "revision": child})
    return repo, {"revisions": {key: ledger[key] for key in REVISION_KEYS}, "gitlinks": links}


def committed_metadata(repo: Path, ledger: dict, workspace: Path) -> dict:
    revision = ledger["demo_revision"]
    files = ((repo, revision, f"{PRODUCT}.uproject", f"{PRODUCT}.uproject"),
             (repo, revision, "Config/DefaultGame.ini", "Config/DefaultGame.ini"),
             (repo, revision, "readme.md", "readme.md"),
             (repo / "Plugins/HorizonUIPlugin", ledger["plugin_revision"],
              "HorizonUIPlugin.uplugin", "Plugins/HorizonUIPlugin/HorizonUIPlugin.uplugin"))
    staged = []
    for checkout, commit, git_path, relative in files:
        content = git(checkout, "show", f"{commit}:{git_path}")
        destination = workspace / "Intermediate/Release/GitSync/DocsFallback" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        staged.append({"path": relative, "revision": commit, "sha256": hashlib.sha256(content).hexdigest()})
    notes = ledger["release"]["curated_notes"]
    if notes.get("revision") != revision:
        raise ValueError("Curated notes revision differs from build source revision")
    notes_path = PurePosixPath(notes["git_path"])
    if notes_path.is_absolute() or ".." in notes_path.parts:
        raise ValueError("Curated notes Git path is unsafe")
    blob = git(repo, "show", f"{revision}:{notes_path.as_posix()}")
    record = validate_artifact(notes)
    if hashlib.sha256(blob).hexdigest() != record["sha256"] or Path(record["path"]).read_bytes() != blob:
        raise ValueError("Curated notes are not the committed source blob")
    destination = workspace / "Intermediate/Release/GitSync/DocsFallback" / notes_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(blob)
    return {"version_metadata": staged, "curated_notes": record}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "build-receipt", "qa-receipt", "replay-config", "unreal-library", "common-library", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--ugs-receipt", type=Path, help="Receipt for a real local UGS/NuGet producer, when supplied.")
    parser.add_argument("--groovy-classpath", default=os.environ.get("HORIZON_GROOVY_CLASSPATH", ""),
                        help="Existing local Groovy core, groovy-json, and groovy-dateutil jars; no download is performed.")
    parser.add_argument("--java", default="java")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise ValueError("Replay output already exists; select a fresh directory")
    ledger = read_object(args.ledger)
    if ledger.get("schema_version") != 1:
        raise ValueError("Unsupported ledger schema_version")
    release = ledger.get("release", {})
    if release.get("profile") != "horizon-ui" or release.get("asset_profile") != "paid_plugin":
        raise ValueError("Replay requires horizon-ui with the paid_plugin asset profile")
    if release.get("version") != "5.8.0":
        raise ValueError("Replay requires the curated HorizonUI 5.8.0 release")
    preset = read_object(args.replay_config)
    validate_preset(ledger, preset)
    build = read_object(args.build_receipt)
    qa = read_object(args.qa_receipt)
    game_version = validate_buildqa_identity(ledger, build, qa)
    build_execution = validate_execution(build, "Build", "pixi run build-win64-standalone-development")
    qa_execution = validate_tests(qa)
    artifacts = []
    for label, receipt in (("build", build), ("qa", qa)):
        if not receipt.get("artifacts"):
            raise ValueError(f"{label} receipt has no artifacts")
        artifacts.extend({**validate_artifact(item), "receipt": label} for item in receipt["artifacts"])
    ugs = None
    if release.get("nuget_package"):
        if args.ugs_receipt is None:
            raise ValueError("A real NuGet input requires its local UGS receipt")
        ugs = read_object(args.ugs_receipt)
        validate_identity(ledger, ugs, "UGS")
        if ugs.get("game_version") != game_version:
            raise ValueError("UGS game_version differs from the matching Build/QA producer")
        if ugs.get("producer") != "local-producer":
            raise ValueError("UGS receipt must identify its actual local producer")
        if not ugs.get("artifacts"):
            raise ValueError("UGS receipt has no artifacts")
        artifacts.extend({**validate_artifact(item), "receipt": "ugs"} for item in ugs["artifacts"])
    selected = [validate_artifact(release["build_package"]), validate_artifact(release["test_report"]),
                validate_artifact(release["build_metadata"])]
    sidecars = [validate_artifact(item) for item in release.get("tar_sidecars", [])]
    selected.extend(sidecars)
    nuget = validate_artifact(release["nuget_package"]) if release.get("nuget_package") else None
    if nuget:
        selected.append(nuget)
    if not release.get("tar_sidecars"):
        raise ValueError("Actual tar sidecars are required")
    receipt_paths = {item["path"]: item["sha256"] for item in artifacts}
    if any(receipt_paths.get(item["path"]) != item["sha256"] for item in selected):
        raise ValueError("Selected release artifact is not traced to a Build/QA receipt")
    require_receipt_artifact(selected[0], artifacts, "build")
    require_receipt_artifact(selected[1], artifacts, "qa")
    require_receipt_artifact(selected[2], artifacts, "build")
    if nuget:
        require_receipt_artifact(nuget, artifacts, "ugs")
    unreal, common = args.unreal_library.resolve(strict=True), args.common_library.resolve(strict=True)
    libraries = validate_libraries(ledger, unreal, common)
    repo, source = validate_repository(ledger)
    sidecar_evidence = validate_sidecars(sidecars, artifacts)
    if any(item["path"] not in {entry["archive"] for entry in sidecar_evidence} for item in selected[:3]):
        raise ValueError("Selected release tar is missing its canonical summary/CSV sidecars")
    metadata_evidence = validate_build_metadata(selected[2], ledger, repo, build["producer"])
    preset_path = args.replay_config.resolve(strict=True)
    try:
        preset_git_path = preset_path.relative_to(repo).as_posix()
    except ValueError as exc:
        raise ValueError("Replay preset must be a committed repository file") from exc
    if git(repo, "show", f"{ledger['demo_revision']}:{preset_git_path}") != preset_path.read_bytes():
        raise ValueError("Replay preset differs from the committed source blob")
    source_plugin = repo / "Plugins/HorizonUIPlugin"
    if Path(release["plugin_source_root"]).resolve(strict=True) != source_plugin:
        raise ValueError("Marketplace plugin source must be the validated pinned Plugin checkout")
    if not args.groovy_classpath:
        raise ValueError("A local Groovy runtime classpath is required")
    for jar in args.groovy_classpath.split(os.pathsep):
        if not Path(jar).is_file():
            raise ValueError("Groovy classpath contains a missing local file")
    workspace = output / "workspace"
    workspace.mkdir(parents=True)
    metadata = committed_metadata(repo, ledger, workspace)
    tool = repo / "Build/Base/Script/tools/package_marketplace_plugin.py"
    tool_evidence = verify_pinned_file(repo / "Build/Base", ledger["base_revision"],
                                       "Script/tools/package_marketplace_plugin.py")
    descriptor = source_plugin / "HorizonUIPlugin.uplugin"
    before = sha256(descriptor)
    manifest_path = workspace / "Intermediate/Release/Manifests/marketplace-plugin-package.json"
    revision_count = git(repo, "rev-list", "--count", ledger["demo_revision"]).decode().strip()
    package_output = run([sys.executable, str(tool), "--project-root", str(repo), "--plugin-name", "HorizonUIPlugin",
                          "--output-root", str(workspace / "Intermediate/Release/Marketplace"),
                          "--manifest", str(manifest_path), "--path-root", str(workspace),
                          "--project-name", PRODUCT, "--branch", "main", "--version", release["version"],
                          "--revision", revision_count])
    (output / "marketplace-producer.log").write_bytes(package_output)
    package = read_object(manifest_path)
    zip_record = validate_artifact({"path": str(workspace / package["packagePath"]), "sha256": package["packageSha256"]})
    package_source_evidence = validate_source_package(repo, ledger, package, workspace)
    if sha256(descriptor) != before:
        raise ValueError("Marketplace packaging modified the source descriptor")
    imports = {}
    alias_receipts = {}
    for item in artifacts:
        # Hash-derived prefix makes aliases unique even when upstream names collide.
        alias = f"Intermediate/Release/UpstreamInput/{item['receipt']}/{item['sha256'][:12]}-{Path(item['path']).name}"
        imports[alias] = item["path"]
        alias_receipts[alias] = item["receipt"]
    report_paths = [alias for alias, path in imports.items()
                    if path == selected[1]["path"] and alias_receipts[alias] == "qa"]
    if not report_paths:
        raise ValueError("QA receipt must identify its actual test report TAR")
    run_input = {
        "product": PRODUCT, "version": release["version"], "revision": ledger["demo_revision"],
        "revision_count": revision_count, "workspace": str(workspace), "imports": imports,
        "unreal_library": str(unreal), "common_library": str(common),
        "report_tar": report_paths[0], "notes_git_path": release["curated_notes"]["git_path"],
        "package_manifest": package,
        "preset": preset, "receipt_selector": ledger["receipt_selector"],
        "nuget_package": next((alias for alias, actual in imports.items()
                               if nuget and actual == nuget["path"] and alias_receipts[alias] == "ugs"), ""),
    }
    input_path = output / "production-helper-input.json"
    write_object(input_path, run_input)
    runner = Path(__file__).with_name("horizon_release_replay.groovy")
    command = [args.java, "-cp", args.groovy_classpath, "groovy.ui.GroovyMain", str(runner), str(input_path)]
    completed = subprocess.run(command, capture_output=True, check=False)
    (output / "production-helper-runtime.log").write_bytes(completed.stdout + completed.stderr)
    helper_result = workspace / "production-helper-result.json"
    if not helper_result.is_file():
        raise ValueError(f"Production helper execution failed ({completed.returncode}); inspect runtime log")
    helpers = read_object(helper_result)
    if completed.returncode not in (0, 3):
        raise ValueError(f"Production helper execution failed ({completed.returncode})")
    result = {
        "schema_version": 1, "kind": "horizon-ui-production-helper-offline-replay",
        "product": PRODUCT, "status": helpers["status"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "transport": "bounded-local-file-binding", "pipeline_executed": False,
        "source": source, "libraries": libraries, "qa_tests": qa["tests"],
        "execution_verification": {"build": build_execution, "qa": qa_execution},
        "receipts": {"build": validate_artifact({"path": str(args.build_receipt), "sha256": sha256(args.build_receipt)}),
                     "qa": validate_artifact({"path": str(args.qa_receipt), "sha256": sha256(args.qa_receipt)}),
                     "ledger": validate_artifact({"path": str(args.ledger), "sha256": sha256(args.ledger)})},
        "inputs": artifacts, "source_metadata": metadata,
        "tar_sidecar_verification": sidecar_evidence, "build_metadata_verification": metadata_evidence,
        "marketplace_package": {**zip_record, "origin": "validated-pinned-source", "compiled_plugin": False,
                                "producer_verification": tool_evidence,
                                "source_descriptor_preserved": True, "manifest": package},
        "production_helpers": helpers,
        "publication": {"confirmed": False, "status": "dry-run",
                        "nuget": "skipped-disabled" if nuget else "skipped-disabled-missing-ugs-package",
                        "pages": "skipped", "github_mirror": "skipped", "github_release": "skipped"},
    }
    result["receipts"]["replay_config"] = validate_artifact({"path": str(preset_path), "sha256": sha256(preset_path)})
    result["marketplace_package"]["source_verification"] = package_source_evidence
    if args.ugs_receipt and ugs:
        result["receipts"]["ugs"] = validate_artifact({"path": str(args.ugs_receipt), "sha256": sha256(args.ugs_receipt)})
    write_object(output / "release-replay-receipt.json", result)
    print(json.dumps({"status": result["status"], "receipt": str(output / "release-replay-receipt.json")}, indent=2))
    return 0 if result["status"] == "passed" else 3


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, json.JSONDecodeError, ET.ParseError, tarfile.TarError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
