# AGENTS.md — HorizonUIPluginDemo

Unreal Engine 5.9 plugin demo project. Build/test via `Build/Script/` local overrides and `Build/Base/Script/` shared scripts.

## Quick Start

From repo root (Git Bash on Windows):
```sh
./git_submodule_update.sh
./git_checkout_main.sh
```

## Build Commands

**⚠️ RULE: ALWAYS use `pixi run <task>` instead of running scripts directly with `bash`.**
**Pixi ensures consistent toolchain versions (python, jq, git, etc.) regardless of local setup.**
**Direct `bash` invocation bypasses pixi-managed environment and causes hard-to-diagnose tool-not-found errors.**

```sh
cd Build/Base
pixi run <task>
# Example: UNREAL_ENGINE_ROOT="D:/_work/UnrealEngine" pixi run build-editor-development
```

**Pixi configuration location:** `Build/Base/pixi.toml`

**Available engines:**
- Installed (Launcher) engine: auto-detected
- Source engine: `D:/_work/UnrealEngine` (set `UNREAL_ENGINE_ROOT` env var)

**Key tasks:**
- `build-editor-development` — Editor development build
- `build-standalone-development` — Standalone game development build
- `build-plugin-shipping` — Plugin shipping build
- `build-server-development` — Server development build (NOTE: not applicable for plugin demo projects - no server target exists)

**Source Engine Location:** `D:/_work/UnrealEngine` (set via `UNREAL_ENGINE_ROOT` env var)

### Installed Engine Upgrade SOP

See `Docs/installed-engine-upgrade-sop.md` before changing the project to a newer installed engine version.

### Pixi Task Discovery

```sh
cd Build/Base
pixi task list          # List all available tasks
pixi info               # Show pixi environment info
```

## Test Commands

**Run full test suite:**
```sh
cd Build/Base && pixi run run-gauntlet-test-with-opencppcoverage
```

**Run single automation test:**
```sh
cd Build/Base && EXTRA_PARAMETERS='-ExecCmds="Automation RunTests Plugin.SmokeTest.HorizonUI.Success; Quit"' pixi run run-gauntlet-test-no-coverage
```

Available tests:
- `Plugin.SmokeTest.HorizonUI.Success` (Plugins/HorizonUIPlugin/Source/HorizonUI/Private/Test/SmokeTests.cpp)
- `Plugin.UnitTests.HorizonUI` (Plugins/HorizonUIPlugin/Source/HorizonUI/Private/Test/ProductTests.cpp)

## Gauntlet Path Invariant (UE 5.8 and 5.9)

For this project on Unreal Engine 5.8 and 5.9, treat the following as a required runtime path topology, not an optional workaround:

- For `-build=local` packaged Gauntlet runs, keep `PROJECT_ROOT`, RunUnreal `-project`, and `-build=<GauntletBuildRoot>` under the same engine-root junction drive (`H:` in current setup).
- Keep packaged executable `Base Directory` aligned with that same junctioned `-build` root.
- Keep `-userdir` and screenshot/report output paths compatible with that topology.

Why this matters on 5.8 and 5.9:

- `AutomationControllerManager::GenerateTestPassHtmlIndex()` loads `Engine/Content/Automation/Report-Template.html` via `FPaths::EngineContentDir()`.
- `FScreenShotManager::CompareScreenshot()` writes/copies report artifacts under `FPaths::AutomationReportsDir()` and path-combines against runtime project/base paths.
- If `D:`/`H:` topology is mixed, this can produce `Failed to load test report html template` and screenshot copy/move failures even when tests are functionally correct.
- UE 5.9 source still calls `FPaths::MakePathRelativeTo` for incoming screenshots against `ProjectDir`, then combines the result with `ProjectDir`. Cross-drive conversion fails and leaves an absolute path that this combine operation concatenates into an invalid source path. Keep Gauntlet temp/userdir and report overrides under the same `H:` project junction. The 5.9 validation run reproduced the failure with `D:` overrides and eliminated it with `H:` overrides.

Rule for future engine versions:

- Do not change this behavior by assumption.
- If upgrading beyond UE 5.9 and you want to simplify/alter this topology, first verify engine source behavior (`AutomationController`, `ScreenShotManager`, and `FPaths` path derivation) and then update this document with evidence.

## Code Style & Conventions

### Naming (Unreal Standard)
- `U` prefix: UObject-derived classes
- `A` prefix: AActor-derived classes
- `S` prefix: Slate widgets
- `F` prefix: structs
- `E` prefix: enums
- `T` prefix: template types
- `b` prefix: bool variables (e.g., `bIsEnabled`)

### Includes & Headers
- Use `#pragma once` in all headers
- Include generated header **last**: `#include "<File>.generated.h"`
- In `.cpp`: include matching header first, then local module headers, then engine headers
- Prefer forward declarations in headers

### Types & Ownership
- Prefer Unreal types: `int32`, `uint8`, `float`, `FString`, `FName`, `FText`, `FVector2D`
- Use UE containers: `TArray`, `TMap`, `TOptional`
- For UObjects:
  - `TObjectPtr<T>` for owning UPROPERTY references (UE5)
  - `TWeakObjectPtr<T>` for weak references
  - `TSoftObjectPtr<T>` for soft asset references

### Error Handling & Logging
- Use UE assertion macros: `check`, `checkf` (fatal), `ensure`, `ensureMsgf` (non-fatal)
- Plugin logging category: `LogHorizonUI`
- Convenience macros in `HorizonUIPrivate.h`:
  - `UE_HORIZONUI_FATAL/ERROR/WARNING/DISPLAY/LOG/VERBOSE/VERY_VERBOSE`
- For editor warnings: `FMessageLog("HorizonUI")`

### Performance Instrumentation
Use scoped profiling from `HorizonUIPrivate.h`:
```cpp
DECLARE_HORIZONUI_QUICK_SCOPE_CYCLE_COUNTER(ClassName, FunctionName)
```

### Threading & Constructor Safety
- Avoid constructor-time asset loading
- UWidget construction can happen off-game-thread in UE5
- Defer asset loads to safe runtime points (e.g., NativeConstruct, NativeOnInitialized)

### Formatting
- **Indentation:** 4 spaces (UTF-8, max line 120 chars)
- **YAML files:** 2 spaces
- See `.editorconfig` for baseline

## Module Structure

**HorizonUI (Runtime)**
- Location: `Plugins/HorizonUIPlugin/Source/HorizonUI/`
- Public headers: `Public/`
- Private implementation: `Private/`
- Logging/macros: `Private/HorizonUIPrivate.h`

**Key Components:**
- `HorizonFlipbookWidget`: PaperFlipbook support in UMG
- `HorizonDialogueMsgTextBlock`: Rich text + dialogue text widget
- `HorizonTileView`: Enhanced tile view widget
- Decorators: Custom text decoration system

## Automation Tests

Tests are guarded by `WITH_DEV_AUTOMATION_TESTS`. When adding tests:
1. Follow existing pattern in `Plugins/HorizonUIPlugin/Source/HorizonUI/Private/Test/*.cpp`
2. Use `FAutomationTestBase` or `FSimpleAutomationTestBase`
3. Register with `IMPLEMENT_SIMPLE_AUTOMATION_TEST` macro
4. Name format: `Plugin.Category.PluginName.TestName`

## Work Item / Backlog System

All work items use the **Kano Agent Backlog Skill** (`kob` CLI). When you say "開工項" (start a work item), you mean using this system.

**Backlog location (shared):** `~/.agents/skills/kano/_kano/backlog/products/HorizonUIPluginDemo/`

**Product config:** `.kano/backlog_config.toml`

### Daily Workflow

```sh
# 1. Sync sequences (after clone/pull)
kob admin sync-sequences --product HorizonUIPluginDemo

# 2. Create item
kob item create --type task --title "Description" --agent sisyphus --product HorizonUIPluginDemo

# 3. Fill Ready gate
kob workitem set-ready <item-id> \
  --context "..." --goal "..." --approach "..." \
  --acceptance-criteria "..." --risks "..." \
  --product HorizonUIPluginDemo

# 4. State transitions
kob workitem update-state <item-id> --state InProgress --product HorizonUIPluginDemo
kob workitem update-state <item-id> --state Done --product HorizonUIPluginDemo

# 5. Refresh dashboards
kob view refresh --agent sisyphus --product HorizonUIPluginDemo
```

### Item Types
- `task` — single focused implementation
- `bug` — defect/regression (link to original item)
- `feature` — new capability
- `epic` — multi-release milestone
- `userstory` — single user-facing outcome

### ID Format
`HR-<TYPE>-<NUMBER>` (e.g., `HR-TSK-0001`)

### Validation
```sh
kob validate uids --product HorizonUIPluginDemo
```

## CI/CD

- Azure Pipelines: `.azure-pipelines/`
- Uses EpicGames templates
- UAT invoked via `RunUAT.*` in `ue_ci_scripts/function/sh/public/ue_build_function.sh`

## Important Notes

- Prefer `Build/Script/` overrides first, then `Build/Base/Script/` shared scripts
- Shared scripts contain MSYS/Git-Bash conditionals (`OSTYPE == msys`)
- On Windows, run scripts from **Git Bash**
- No dedicated lint command; use IDE tooling for formatting
- No Cursor/Copilot rules found (`.cursorrules`, `.github/copilot-instructions.md`)

## Useful Paths

- Plugin descriptor: `Plugins/HorizonUIPlugin/HorizonUIPlugin.uplugin`
- Private headers: `Plugins/HorizonUIPlugin/Source/HorizonUI/Private/HorizonUIPrivate.h`
- Tests: `Plugins/HorizonUIPlugin/Source/HorizonUI/Private/`
- Build scripts: `horizon_ci_scripts/job/sh/win64/`
- CI config: `.azure-pipelines/`
