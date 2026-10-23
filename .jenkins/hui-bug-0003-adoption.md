# HUI-BUG-0003 shared-fix adoption audit

Observed: 2026-10-24. Scope: HUI consumer configuration and offline receipt validation.
The original cross-product Build/QA/Release acceptance remains open.

## Source ledger

| Owner | Verified revision / file identity |
|---|---|
| HUI baseline main | `fc06dd731f600178c46b3bf1c1a264b4ce3f5757`; `.jenkins/config.groovy` Git blob `aeab241cd0a9daf973702c5427579324555b525e` |
| HUI Build/Base gitlink | `3792de7422b285f36ffe890636e468dfd3613125`; `Script/common.sh` SHA-256 `27ae88171f67296dcd8a1e247f2d0b0295d6395b87d303143da4bc36fe8e816e` |
| Published Unreal library main | `af9facfc87dd6ee79a4448b5adfc06cf002182e5`; `vars/unrealTest.groovy` SHA-256 `5999c788179f9a5bb35c3b53c09cf301ddd0adb23942efa8c06eacf9de3eab85` |
| HUP-BUG-0027 fix ancestry | `afdd040733da552a6d14b95715a1188f78c2fd0d` is reachable from the verified Unreal library main |
| Loaded common library in HUI Build 679 | `eb876a9f2ac5237dd2d649b7e9b814dd07f233c8` |
| Previous release verifier | `Build/Script/reports/verify/horizon_release_replay.py` Git blob `4dfa291f3e35061a353d51c34453afe15c4e4b6a` |

HUP-BUG-0027 remains InProgress. Its shared implementation and actual HUI adoption
are separate evidence. No shared owner source is modified by this consumer change.

## Adoption matrix

| Contract | Before this change | HUI delivery |
|---|---|---|
| Explicit required suite | Shared `unrealTest.groovy` propagates `config.gauntletTestSuite`; HUI omitted it. Fixed shared capability, missing consumer opt-in. | Select `full` in HUI config. Preserve the existing filter and 300-second budget. |
| Raw UAT / wrapper status | Pinned Base can accept 152 and remap it to zero. Latest shared standalone reporting still derives its status from the wrapper. Reproduced in Build 679. | Validate the hash-bound raw UAT log; retain raw exit history, wrapper exit and policy result separately. |
| Required native evidence | HUI receipt finalizer already checks 16 native and 29 functional tests. Shared standalone aggregate fallback remains possible. | Reuse the finalizer's validator at the release boundary; require native index, JUnit and full-suite evidence, with matching report TAR members. |
| Aggregate/skipped evidence | Previous replay accepted aggregate-only totals and a consistently counted skipped test. Reproduced offline. | Reject missing/zero/unmatched/skipped execution and missing/aggregate native evidence. |
| Version/source binding | Previous replay checked four Git SHAs but omitted receipt branch, revision token, selector and library bindings. | Check all bindings and producer metadata. Keep game version distinct from the producer revision token. |

The regression fixtures include a complete passing native suite and explicit
negative controls. They are verifier tests, not evidence of a new engine or Jenkins run.
Historical 2026-09-30 receipts and their producer revision remain unchanged.

## Current live gate readback

`HorizonUIPluginDemo/Build/Development` latest retained build **679** is terminal
`SUCCESS` but fails acceptance. Its SCM data selects Demo `fc06dd7`, Unreal
`af9facfc` and common `eb876a9f`. Tests and TAR archiving are enabled; Sentry
deployment is disabled. Gauntlet timed out, raw UAT exited 152, the wrapper accepted
152 as zero, and policy reported `PASS/uat-exit-0`. Jenkins and the archived JUnit
contain only one `AutomationTestResult` with duration zero. No native `index.json`
was present in the inspected report TAR. Do not select this build for QA or release.

The artifact service now returns readable content; historical Build 677 HTTP 500
errors are not a current availability blocker. Build 679 has 14 archived artifacts.
All three TAR manifest/CSV pairs are readable and their CSV hashes match.

| Artifact | Verification |
|---|---|
| BuildMetadata TAR | 307,200 bytes; full SHA-256 `372011273b63afe879428f615bb032039bcced7182d779e40b6d7a32dfc6ef92` verified |
| StandaloneTestReport TAR | 11,356,160 bytes; full SHA-256 `d4684e6a29646f5cde01035a57697af83b9d086ae6fa0e576b72d2c826148a46` verified |
| Standalone TAR | 1,196,503,040 bytes; first 512 bytes readable with HTTP 206; full hash unverified because test acceptance already failed |

BuildMetadata declares `sourceRevision="761"`, a producer token rather than a
40-character Git SHA. SCM provenance must remain independently bound.
Latest retained QA **226** is an older June run with old libraries and one
`BootTest`; it does not establish a current exact-upstream Build-to-QA chain.

Lane C remains held until a genuine passing native suite, matching Build-to-QA
provenance and complete archive hashes are available. The live Release folder
contains only `Publish`; a source ContentPrep Jenkinsfile does not establish a
provisioned ContentPrep route. No Build, QA, Publish, ContentPrep, infrastructure,
publication or AI action was started during this audit.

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
