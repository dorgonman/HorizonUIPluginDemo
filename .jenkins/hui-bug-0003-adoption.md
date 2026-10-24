# HUI-BUG-0003 shared-fix adoption audit

Observed: 2026-10-24. Scope: HUI consumer validation, Base adoption and two live canaries.
The original cross-product Build/QA/Release acceptance remains open.

## Source ledger

| Owner | Verified revision / file identity |
|---|---|
| HUI before the initial consumer fix | `fc06dd731f600178c46b3bf1c1a264b4ce3f5757`; `.jenkins/config.groovy` Git blob `aeab241cd0a9daf973702c5427579324555b525e` |
| HUI Build 680 source | `f06a86fe9b6f4a06cb2e89110431512f131e61dc`; Base gitlink `3792de7422b285f36ffe890636e468dfd3613125` |
| Base semantic-loader fix used by Build 681 | `819a7a59fd58b81dff82796278e49fd8924b86ae`, published on Base main for HUP-BUG-0033; parent `0bb3792b019a39819845d662aaf6473c6414ad06` |
| Adopted Base producer-writer fix | `a086e788954bc7d0881e755bd4da817973060228`, published and read back on Base main for HUP-BUG-0034; parent `819a7a59fd58b81dff82796278e49fd8924b86ae` |
| Unreal library used by Build 681 | `af9facfc87dd6ee79a4448b5adfc06cf002182e5`; `vars/unrealTest.groovy` SHA-256 `5999c788179f9a5bb35c3b53c09cf301ddd0adb23942efa8c06eacf9de3eab85` |
| Published Unreal producer repair | `97eb8d69ac6ac8edfe51c6fc03fbfe70b0cd7e89`, main readback for HUP-BUG-0034; `vars/unrealBuild.groovy` SHA-256 `0503c812bf9fb9eebb16e0dc0740c84088f80dbf91d750da97683c9780ff1913`; readback resource SHA-256 `2083574dba56246da8d2f25c8d95aae1e159d98cc9e74caa2ea595b283fc9cc1` |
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

## Build 680 gate readback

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

## Build 681 and producer repair

The separately authorized canary **681**, queue **8622**, is terminal `SUCCESS`.
It used HUI `cae90f93`, Base `819a7a59`, Unreal `af9facfc` and common `eb876a9f`.
Actual test evidence contains 16 native and 29 exact functional successes, with
no failure, error or skip. Raw test UAT exited zero; wrapper and report-policy
results were checked separately. The required full selector, filter, reason and
300-second budget remained intact. Strict product coverage was 1422/2217 lines
across 29 classes. These are Build681 results, not results of the later repair.

All three archives passed complete byte, safe-member and CSV/summary hash gates:

| Build681 archive | Bytes | SHA-256 |
|---|---|---|
| BuildMetadata | 307,200 | `3eb8444f20b9a8a9ed4748757350af900fc8c3f8ab7c1c42fd26d240dce24326` |
| StandaloneTestReport | 57,436,160 | `4cea80b25ef5a4beaa20bdb0acae8fb4b2a79517ff0458625a5cd8cc3558c14b` |
| Standalone | 1,196,503,040 | `7a0179c0e2811bf4cccee7f52b14fcf25a776144b3f219c3ef75b8315214912c` |

QA admission still fails: BuildMetadata omits the native producer JSON and uses
numeric `sourceRevision="763"` instead of the full project Git SHA. Native test
success and complete archive hashes cannot establish the missing producer
binding. No acceptance receipt, QA, Publish or ContentPrep run was created.
Build681 bytes and its spent attempt guard remain unchanged.

HUP-BUG-0034's adopted Base repair writes a fresh same-directory temporary file,
validates its exact seven native fields and types, and replaces the canonical
file only on success. Directory, writer, missing-output and invalid-output
failures preserve prior bytes, emit no false success and stop all four callers,
including conditional-shell invocation. Native RevisionHash remains a prefix;
GameVersion remains separate from the numeric producer revision.

The Unreal repair captures the mandatory native record from the actual project
root's `Intermediate/BuildArchive/Build/Metadata`, binds the full project HEAD,
and freezes validated raw bytes. Aggregation validates the frozen fragment and
descriptor, then requires exactly one regular archived producer member with the
same SHA-256 and byte count. Later native-file or HEAD changes cannot regenerate
the snapshot. Raw source branch and normalized archive filename remain distinct.

Its independently reviewed five-file candidate passed 22 producer cases, six
package cases and the full owner validation from a clean 272-file export, with no
file drift. The installed Jenkins CPS transformer and in-memory class generation
passed on the exact reviewed sources. This compile check does not execute the
target or prove checkpoint/runtime behavior. Existing optional artifact/fragment
token checks and method-resolution diagnostics still fail identically on immutable
af9; their results are retained separately from the passing full validation.

Both owner repairs are published on main and read back. HUI adopts Base through
the gitlink; Jenkins consumes the Unreal global library from its published main.
No dirty parent skill-repository pointer was changed. These local source gates
do not establish a new producer run or repair historical681 evidence. This source
delivery authorizes no additional Build or QA. HUI-BUG-0007 remains Review; the
original cross-product/live acceptance and release chain remain open.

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
