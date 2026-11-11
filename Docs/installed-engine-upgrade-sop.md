# Installed Engine Upgrade SOP

Use this checklist when moving HorizonUIPluginDemo to a newer installed Unreal Engine.

## Scope

This project currently targets Unreal Engine 5.9 via the installed engine path `H:/EpicGames/Installed/UE_5.9`.

## Steps

1. Create or switch to the target branch, for example `dev/5.9`.
2. Verify the installed engine exists and can launch command-line tools:
   - `H:/EpicGames/Installed/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe`
   - `H:/EpicGames/Installed/UE_5.9/Engine/Build/BatchFiles/RunUAT.bat`
3. Update project metadata:
   - `HorizonUIPluginDemo.uproject` `EngineAssociation`
   - `Plugins/HorizonUIPlugin/HorizonUIPlugin.uplugin` `EngineVersion` and `VersionName`
   - `Config/DefaultGame.ini` `ProjectVersion`
   - `sonar-project.properties` `sonar.projectVersion`
4. Update Jenkins metadata for installed-engine jobs:
   - `.jenkins/config.groovy` `unrealEngineRoot`
   - `.jenkins/config.groovy` `kanobuildUbtArgs` only when the requested compiler is within the engine `PreferredVisualCppVersions`
   - SOURCE_BRANCH selection policy, keeping `main` as the default when no branch is selected
5. Update user-facing docs that name the old engine version.
6. Run local validation before Jenkins:
   - syntax/static checks for changed scripts/config
   - one local installed-engine build for HorizonUIPluginDemo
   - do not set `KANOBUILD_UBT_ARGS` or `PROJECT_UBT_ARGS` for normal validation; leave compiler selection to UE/AutoSDK unless a ticket explicitly pins a preferred compiler
   - no-test report endpoints should remain absent when test parameters are disabled
7. Commit and push the project and submodule branches.
8. Trigger Jenkins with `SOURCE_BRANCH=dev/5.9` and verify:
   - checkout branch evidence in console
   - current-run root artifacts and `.manifest.*` sidecars
   - JenkinsReports diagnostics only
   - JUnit, coverage, and HTML reports only when the corresponding test parameter is enabled

## Do Not Skip

- Do not rely on a green Jenkins result without checking the final artifact list.
- Do not reuse stale root artifacts from an older run.
- Do not trigger Jenkins before the local installed-engine validation has passed.

## Visual Studio Project Generation

The Automation C# project resolves the active engine from UBT's `EngineDir` before
falling back to `UNREAL_ENGINE_ROOT`. Its generated `.csproj.props` supplies the
same engine location when MSBuild runs from the IDE. Installed engines use the
prebuilt AutomationTool DLLs automatically.

Keep this precedence when changing the Automation project. An ambient
`UNREAL_ENGINE_ROOT` can point at a different source checkout; following its C#
project references during installed-engine generation creates duplicate
`EpicGames.Core` or `EpicGames.Build` projects in the Automation solution.

After changing engines, run **Generate Visual Studio project files** again.
UE 5.9 generates both `.sln` and `.slnx` files. Both formats are local build
outputs and are ignored by Git. A skipped Wasm SDK does not prevent Win64
solution generation.

## UE 5.9 Local Validation

Run the following from `Build/Base` with process-local environment settings.
Keep `KANOBUILD_UBT_ARGS` and `PROJECT_UBT_ARGS` unset so UE selects the compiler.

```powershell
$env:UNREAL_ENGINE_ROOT = 'H:/EpicGames/Installed/UE_5.9'
$env:PROJECT_BRANCH = 'dev/5.9'
$env:KANOBUILD_SKIP_SUBST = '1'
$env:BUILD_GRAPH_TARGET = 'CompileEditorOnly'
pixi run build-win64-editor-development
Remove-Item Env:BUILD_GRAPH_TARGET

$qaProjectRoot = "$env:UNREAL_ENGINE_ROOT/HorizonUIPluginDemo"
$env:KANOBUILD_QA_WORKSPACE = $qaProjectRoot
$env:KANOBUILD_TEST_REPORT_ROOT_DIRECTORY = "$qaProjectRoot/Intermediate/q59/r2"
$env:KANOBUILD_TEST_RESULT_REPORT_DIRECTORY = "$env:KANOBUILD_TEST_REPORT_ROOT_DIRECTORY/Result"
$env:KANO_RENDER_REPORT_ROOT = $env:KANOBUILD_TEST_REPORT_ROOT_DIRECTORY
$env:KANOBUILD_GAUNTLET_TEMP_DIR = "$qaProjectRoot/Intermediate/q59/t2"
$env:KANOBUILD_GAUNTLET_TEST_SUITE = 'full'
$env:KANOBUILD_GAUNTLET_EXTRA_ARGS = '-MaxDuration=900'
$env:KANOBUILD_GAUNTLET_ADDITIONAL_COMMAND_LINE = '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False'
$env:KANOBUILD_SKIP_TAR = '1'
pixi run run-win64-editor-gauntlet-test-no-coverage

$env:KANOBUILD_SKIP_ARCHIVE_PLATFORM_CLEAN = '1'
$env:KANOBUILD_EXTRA_BUILDCOOKRUN_ARGUMENTS = '-stagingdirectory=D:/_work/_Horizon/HorizonUIPluginDemo/Saved/StagedBuilds/UE59Validation-20261111'
pixi run build-win64-standalone-development
```

The wrapper creates and certifies the project junction automatically. Keep
runtime report and temp paths on that junction and use distinct, short roots.
Use fresh report/temp names when preserving an earlier run. The test node
defaults to 300 seconds and accepts `MaxDuration` for bounded cold-start runs.

UE 5.9's enabled-by-default AI Assistant requires MCP, so disabling the MCP
plugin alone does not reliably prevent its auto-start. The per-run settings
override above leaves engine and user configuration files unchanged.

The full suite passed all 49 tests on 2026-11-11 after fixing kerning against
line breaks. Existing screenshot baselines were retained. Raw evidence is in
`Intermediate/q59/r2/Result/index.json` and `required-test-evidence.json`.

Win64 Development build, cook, stage, pak, and archive also passed. The initial
full cook processed 676 packages with no errors; the final incremental cook
after the kerning fix had no errors and two settings warnings:

- `bUseZenStore` defaults to true while this project explicitly disables IoStore;
  UE treats ZenStore as disabled for the existing Pak workflow.
- Legacy iterative cooking with unversioned content does not reliably detect
  C++ serialization changes. Use a full cook after such changes until these
  packaging settings are reconciled.

The initial full cook also warned about three existing assets saved with empty
engine versions. Assets and screenshot baselines were not resaved. Packaged-app
launch, Shipping configuration, and other target platforms remain unverified.

The repository-wide KOG hygiene check reports seven pre-existing shell-script
executable-mode issues and missing LF attributes. It reports no LF content
issues. These unrelated repository policies were left unchanged.
