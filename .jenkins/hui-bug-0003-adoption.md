# HUI-BUG-0003 shared-fix adoption audit

Observed: 2026-10-24. Scope: HUI consumer validation, Base adoption and one rejected live canary.
The original cross-product Build/QA/Release acceptance remains open.

## Source ledger

| Owner | Verified revision / file identity |
|---|---|
| HUI before the initial consumer fix | `fc06dd731f600178c46b3bf1c1a264b4ce3f5757`; `.jenkins/config.groovy` Git blob `aeab241cd0a9daf973702c5427579324555b525e` |
| HUI Build 680 source | `f06a86fe9b6f4a06cb2e89110431512f131e61dc`; Base gitlink `3792de7422b285f36ffe890636e468dfd3613125` |
| Adopted Base owner fix | `819a7a59fd58b81dff82796278e49fd8924b86ae`, published on Base main for HUP-BUG-0033; parent `0bb3792b019a39819845d662aaf6473c6414ad06` |
| Published Unreal library main | `af9facfc87dd6ee79a4448b5adfc06cf002182e5`; `vars/unrealTest.groovy` SHA-256 `5999c788179f9a5bb35c3b53c09cf301ddd0adb23942efa8c06eacf9de3eab85` |
| HUP-BUG-0027 fix ancestry | `afdd040733da552a6d14b95715a1188f78c2fd0d` is reachable from the verified Unreal library main |
| Loaded common library in HUI Build 679 | `eb876a9f2ac5237dd2d649b7e9b814dd07f233c8` |
| Previous release verifier | `Build/Script/reports/verify/horizon_release_replay.py` Git blob `4dfa291f3e35061a353d51c34453afe15c4e4b6a` |

HUP-BUG-0027 remains InProgress; its frozen controller/startup scope was not
expanded. The distinct HUP-BUG-0033 Base repair was published through its own
owner Work Order and is adopted here through the gitlink.

## Adoption matrix

| Contract | Before this change | HUI delivery |
|---|---|---|
| Explicit required suite | Shared `unrealTest.groovy` propagates `config.gauntletTestSuite`; HUI omitted it. The first opt-in exposed a separate Base loader-selection defect. | Select `full` and adopt the pinned Base semantic loader fix. Preserve the existing full filter, required reason and 300-second budget. |
| Raw UAT / wrapper status | Pinned Base can accept 152 and remap it to zero. Latest shared standalone reporting still derives its status from the wrapper. Reproduced in Build 679. | Validate the hash-bound raw UAT log; retain raw exit history, wrapper exit and policy result separately. |
| Required native evidence | HUI receipt finalizer already checks 16 native and 29 functional tests. Shared standalone aggregate fallback remains possible. | Reuse the finalizer's validator at the release boundary; require native index, JUnit and full-suite evidence, with matching report TAR members. |
| Aggregate/skipped evidence | Previous replay accepted aggregate-only totals and a consistently counted skipped test. Reproduced offline. | Reject missing/zero/unmatched/skipped execution and missing/aggregate native evidence. |
| Version/source binding | Previous replay checked four Git SHAs but omitted receipt branch, revision token, selector and library bindings. | Check all bindings and producer metadata. Keep game version distinct from the producer revision token. |

The regression fixtures include a complete passing native suite and explicit
negative controls. They are verifier tests, not evidence of a new engine or Jenkins run.
Historical 2026-09-30 receipts and their producer revision remain unchanged.

## Current live gate readback

The single governed canary **680**, queue 8618, is terminal `FAILURE`. Actual SCM
selects Demo `f06a86fe`, Base `3792de74`, Unreal `af9facfc` and common `eb876a9f`.
Its 37 typed parameters match the reviewed envelope. Tests/TAR/Allure are enabled;
other targets, Sentry deployment and queue supersession are disabled.

The `full` selector reached Base, which rejected an unresolved filter/reason/timeout
contract before Gauntlet UAT. Wrapper exit was 78; there is no raw test UAT exit.
Policy labelled the wrapper-derived field `uatExitCode=78` and `SOFT_FAIL`.
Packaging's earlier raw UAT zeroes cannot substitute for a missing test process.
JUnit contains one failed `AutomationTestFailure`, duration zero, no required
native identities. The report TAR has no native index or required-test evidence;
required coverage was not generated. Build 680 cannot qualify QA or release.

The artifact service is readable. Fourteen current `main-762` artifacts are
listed. Twelve small diagnostics/sidecars/metadata/report artifacts were acquired.
The two small TARs passed complete byte hashes, summary/CSV-hash links and safe
member checks. Full CSV row-content validation and Standalone's full-byte hash
were not completed because required-test admission failed.

| Artifact | Verification |
|---|---|
| BuildMetadata TAR | 307,200 bytes; full SHA-256 `4dd1dc5993858f8c9fd6ae2a8812acc019c8d2b113869b2caff77cc1bd7caf39` verified |
| StandaloneTestReport TAR | 71,680 bytes; full SHA-256 `4979f19112754d78bfbc14aa56ee4db8339e78e507bce2d2f30df6c52cdc5c97` verified |
| Standalone TAR | Listed with sidecars; full bytes/hash unverified because required-test admission failed |

BuildMetadata declares `sourceRevision="762"`, a producer token rather than a
40-character Git SHA. SCM provenance must remain independently bound.
Latest retained QA **226** is an older June run with old libraries and one
`BootTest`; it does not establish a current exact-upstream Build-to-QA chain.

Lane C remains held until a genuine passing native suite, matching Build-to-QA
provenance and complete archive hashes are available. The live Release folder
contains only `Publish`; a source ContentPrep Jenkinsfile does not establish a
provisioned ContentPrep route. No QA, Publish, ContentPrep or AI action was started.
The single Build 680 is rejected; no second manual Build is part of this delivery.

## Base semantic-loader repair and adoption

The actual Build 680 workspace retained the complete tracked HUI full policy
(777 bytes, SHA-256 `dad5c1c332f569c2819740e8debc9f4d4aa7d14a1247aa9d6c80e5998e81aa93`).
The defect is not missing consumer fields. Base selected its semantic config loader
through the optional report-renderer asset resolver. An available older external
loader lacks the semantic-suite exports. Its exact process-selected path was not
preserved, so that path remains an inference rather than a live provenance claim.

HUP-BUG-0033 fixes the shared owner boundary: Base resolves its own pinned policy
loader while report rendering remains delegated as configured. The regression
uses real hash-bound consumer policy and older-loader inputs; the immutable old
resolver rejects semantic exports, and the fix passes all three renderer modes.
Positive/negative controls remain effective under Python optimization. No filter,
reason, timeout, required identity or coverage gate was relaxed.

The adopted Base main also includes 16 previously published commits after 3792;
focused prerequisite, startup/current-run coverage, AutoSDK, provider-diagnostic
and C++ report-fallback contracts passed. These are local fixture results. They
do not qualify a fresh Unreal Build/QA chain or relabel Build 680 as passing.
Both existing full offline finalizers still pin the historical c8d76ef6 library
export and must not be relabelled as validation of this af9facfc Jenkins run.

## ContentPrep provisioning handoff

The existing `.jenkins/Release/ContentPrep.Jenkinsfile` is independently pinned to
Unreal library `c8d76ef66589910c489f5f0a821bf9b24f322fe9`. It loads HUI config and
curated `Docs/releases/{version}.md` notes. No HUI ContentPrep seed entry was found
in the inspected consumer/shared provisioning sources.

The Jenkins provisioning owner must register SCM WorkflowJob
`HorizonPlugin/HorizonUIPluginDemo/Release/ContentPrep`, repository
`HorizonUIPluginDemo`, branch `main`, script path
`.jenkins/Release/ContentPrep.Jenkinsfile`. This is an unexecuted handoff.
Before any governed submission, require `DRY_RUN=true`,
`DISCOVER_AGENT_MODELS=false`, an empty effective AI command, and content commit
and push disabled. Model discovery defaults to true in the shared helper, and
an empty command parameter can fall back to consumer config; verify effective
values rather than inferring prompt-only behavior from the job name.
