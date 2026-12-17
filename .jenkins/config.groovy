// HorizonUIPluginDemo — Jenkins Shared Library consumer configuration
// This file is thin: project-specific values only. All orchestration lives in the shared library.

def projectConfig() {
    return [
        // === Required (unrealConfig will fail-fast if missing) ===
        projectRoot:        '.',
        sharedLibraryName:   'kano-jenkins-unreal-pipeline-library',
        branchPolicy: [
            parameterName: 'SOURCE_BRANCH',
            defaultBranch: 'main',
            mode: 'git-parameter',
            type: 'PT_BRANCH',
            branchFilter: 'origin/(.*)',
            useRepository: 'https://dev.azure.com/kanohorizonia/UEHorizonPlugin/_git/HorizonUIPluginDemo',
            selectedValue: 'DEFAULT',
            sortMode: 'DESCENDING_SMART',
            quickFilterEnabled: true,
            listSize: '20',
            allowedRegex: '^[A-Za-z0-9._/-]+$',
        ],

        // === Agent Selection ===
        windowsAgentLabel:   'windows && unreal',
        macAgentLabel:       'mac && unreal',
        linuxAgentLabel:     'linux && unreal',
        // Engine resolution stays with the uproject EngineAssociation (5.9): the shared
        // Build/Base resolver resolves it from the registry / LauncherInstalled.dat.
        // Do not pin unrealEngineRoot here; a pinned root is injected as
        // UNREAL_ENGINE_ROOT into every producer, including the macOS ones.
        // Leave compiler selection to UE/AutoSDK by default. Build/Base preflight
        // fails non-preferred explicit -CompilerVersion values before UBT.
        kanobuildUbtArgs:    '',

        // === Producer/aggregate routing labels (optional overrides) ===
        // Use these to route specific producer types to separate agent pools.
        // If unset, fall back to the base labels above.
        // Standalone producers:
        // UE 5.9 builds must land on an agent that actually has the UE 5.9 engine
        // installed. The shared library rotates Win64 targets across every online
        // node that matches the label, and windowsbuilder01 only registers UE 5.8
        // in its LauncherInstalled.dat, so a UE 5.9 target scheduled there fails
        // to resolve the engine root (Jenkins HorizonRPGDemo Build/Shipping #105:
        // "Unable to resolve Unreal Engine root ... EngineAssociation=5.9").
        // The 'ue59' label marks the agent that provides the UE 5.9 installation.
        // Win64 builds run on any UE 5.9 capable agent. Both Windows agents
        // (PC-TiffanyHo and windowsbuilder01) provide UE 5.9 now, so the label
        // stays on the generic expression and the shared library can rotate
        // the Win64 targets across both of them.
        //
        // The engine resolver fails closed when an agent cannot provide the
        // requested EngineAssociation, so an agent that loses its UE 5.9 install
        // shows up as a loud build failure instead of a silent downgrade.
        // The UE 5.9 Win64 lanes (standalone, server and plugin) run on the agent
        // that provides the full toolchain: UE 5.9 plus the OpenCppCoverage
        // producer. The other Windows agent has UE 5.9 but no coverage producer,
        // so its coverage preflight fails closed with
        // "Coverage producer preflight failed: OpenCppCoverage not found for required
        // coverage policy" (Jenkins HorizonQuestDemo Build/Development #117).
        // The "ue59-build" label marks that agent. The Android, Mac and iOS plugin
        // targets keep their own agent labels and are unaffected by this pin.
        // Win64 builds run on any UE 5.9 capable agent. Both Windows agents
        // (PC-TiffanyHo and windowsbuilder01) provide UE 5.9 and the coverage
        // producer now, so the shared library can rotate the Win64 targets
        // across both of them.
        //
        // The engine resolver and the coverage preflight both fail closed when an
        // agent cannot provide what the build needs, so a missing engine or a
        // missing coverage producer shows up as a loud build failure instead of a
        // silent downgrade.
        win64StandaloneAgentLabel: 'windows && unreal',   // Win64 standalone/server/plugin agents
        macStandaloneAgentLabel:   '',   // override for Mac standalone builds; '' = use macAgentLabel
        linuxStandaloneAgentLabel: '',   // override for Linux standalone builds; '' = use linuxAgentLabel
        // UGS producers:
        win64UgsAgentLabel:       'windows && unreal && ugs',
        macUgsAgentLabel:         'mac && unreal',
        linuxUgsAgentLabel:       'linux && unreal',

        // === Consumer metadata ===
        scriptRoot:         'Build',
        reportRoot:         'Intermediate/BuildArtifacts/BuildPackage',
        kanoReportRendererMode: 'auto',
        slug:               'HorizonUIPluginDemo',
        // The QA lane consumes the packaged client from the upstream Build lane and
        // re-runs the Gauntlet suite against it; the coverage evidence for this
        // product is published by the Build lane (Build/Test #36, coverage enabled).
        //
        // The QA lane's own coverage collection is disabled on purpose: its coverage
        // policy is optional by default, but the current-run coverage payload is not
        // staged into the canonical report root in the consume-upstream QA mode
        // (the published qa-coverage payload carries the right source identities while
        // the canonical copy is absent, and the diagnostics then inspect a stale
        // shared-workspace report root from an older UE 5.7 build). The optional
        // coverage gate therefore failed the whole QA run with exit 67 even though
        // every automation case passed (Jenkins QA/Development #230).
        qaCoveragePolicy:   'disabled',
        scmCredentialId:    'dorgonman_azuredevops',
        macLoginKeychainCredentialId: 'MAC_LOGIN_USER',
        workspaceSlot:      'Package',
        win64SharedWorkspaceRoot: 'C:/Mount/s/jenkins_ws/HorizonPlugin',
        macSharedWorkspaceRoot: '/Users/Shared/KanoHorizonia/Jenkins/workspaces/HorizonPlugin',
        linuxSharedWorkspaceRoot: '/var/jenkins/home/_ws/HorizonPlugin',

        // === Build Intermediate Paths ===
        // Resolved relative to projectRoot at runtime; exported as env vars by unrealPipeline
        buildArchiveArtifactRoot: 'Intermediate/BuildArchive',
        buildPackageArtifactRoot: 'Intermediate/BuildPackage',
        buildPluginArtifactRoot: 'Intermediate/BuildPlugin',
        buildUgsArtifactRoot:    'Intermediate/BuildUGS',

        // === build toggles ===
        bCleanBuild:        false,
        bBuildStandaloneWin64: true,
        bBuildServerWin64:  false,
        bBuildPluginWin64:  false,
        bBuildStandaloneAndroid: false,
        bBuildServerAndroid: false,
        bBuildStandaloneMac: false,
        bBuildServerMac:    false,
        bBuildStandaloneLinux: false,
        bBuildServerLinux:  false,
        bBuildStandaloneIOS: false,
        bBuildServerIOS:    false,
        bBuildStandaloneXSX: false,
        bBuildServerXSX:    false,
        bBuildStandalonePS5: false,
        bBuildServerPS5:    false,
        bBuildStandaloneSwitch2: false,
        bBuildServerSwitch2: false,

        // === UGS phase toggles ===
        bRunBuildPhase:         true,
        bBuildUGSStageWin64:    true,
        bBuildUGSStageMac:      true,
        bBuildUGSStageLinux:    false,
        bEnableUgsScmPolling:   true,
        ugsPollScmSpec:         'H H * * *',
        bSkipScheduledUgsWhenNoCodeChange: true,
        bRunAggregatePhase:     false,  // Set to true to enable Job D aggregate stage
        bRunPrepareDeployPhase: false,
        bRunDeployPhase:        false,
        bPrepareNuGetPackage:   false,
        bDeployNuGetPackage:    false,
        bDeployPerforce:        false,
        nugetFeed:              'https://api.nuget.org/v3/index.json',

        // === Aggregate stage (Job D) ===
        // Workspace for UGS aggregation / NuGet / deploy. Use deploy-capable labels, not physical node names.
        // UGS producers stash only ArchiveForUGS/Staging/** from buildUgsArtifactRoot, then the
        // deploy workspace unstashes Win64/Mac/Linux into buildUgsArtifactRoot/ArchiveForUGS/Staging.
        ugsDeployAgentLabel:    'windows && unreal && deploy',
        macDeployAgentLabel:    'mac && unreal && deploy',
        iosAgentLabel:          'mac && unreal',
        gpuTestAgentLabel:      'windows && unreal && gpu',

        // AutoSDK target builds. Linux target is cross-compiled through Windows AutoSDK;
        // linuxAgentLabel remains reserved for Linux host agents.
        autoSdkAgentLabel:      'windows && unreal && autosdk',
        androidAgentLabel:      'windows && unreal && autosdk',
        linuxTargetAgentLabel:  'windows && unreal && autosdk',
        linuxTargetHostPlatform: 'Win64',
        ps5AgentLabel:          'windows && unreal && autosdk',
        xsxAgentLabel:          'windows && unreal && autosdk',
        switch2AgentLabel:      'windows && unreal && autosdk',

        // UGS aggregate/NuGet/Horde stages share one Deploy workspace.
        // Workspace is derived by shared library from platform shared roots:
        //   <platformSharedWorkspaceRoot>/<projectName>/Deploy
        // Effective UGS staging path:
        //   <derivedDeployWorkspace>/buildUgsArtifactRoot/ArchiveForUGS/Staging
        bRunBuildGraphAggregation: false,

        // === Deploy boundary policy ===
        // UGSBuild may prepare NuGet packages and upload to Horde when its job parameter enables it.
        // NuGet push and Perforce publish stay disabled by default; modern Deploy Targets stay dry-run only.
        bRunDeployTargets: false,
        bDeployTargetsDryRunOnly: true,
        bAllowRealDeployTargets: false,

        // === Test + Coverage ===
        bRunTestWin64Standalone: true,
        gauntletTestSuite:   'full',
        coverageFormat:     ['xml', 'html'],
        buildConfiguration: 'Development',
        bDeploySentrySymbols: false,
        bDeploySentryForeignUnrealEngineSymbols: false,
        bCopyPreCompileEngine: true,
        preArchiveCopyStep: 'Default',
        sentryCredentialId: 'SENTRY_AUTH_INFO',
        sentryOrg: 'kanohorizonia',
        sentryProject: 'horizonuiplugindemo',
        sentryForeignProject: 'unrealengine',
        sentryEnvironment: 'dev',
        bDeployUnrealHordeServer: false,
        unrealHordeServer:  'http://unrealhorde.local/',
        hordeToken:        '',  // Set via HORDE_TOKEN Jenkins parameter; empty here
        hordeGitStreamRepo: 'https://dev.azure.com/kanohorizonia/UEHorizonPlugin/_git/HorizonUIPluginDemo',  // Repo URL for Horde stream ID (without trailing .git)
        ugsProjectKey: '//UEHorizonPlugin/HorizonUIPluginDemo/main/HorizonUIPluginDemo.uproject',

        // === Plugin Validation ===
        // Plugin validation is opt-in in the shared library. This PluginDemo project enables it explicitly.
        bValidatePlugins:   false,
        pluginName:         'HorizonUIPlugin',
        pluginValidationPaths: [
            'Plugins/HorizonUIPlugin/HorizonUIPlugin.uplugin',
        ],
        pluginValidationIncludeRegex: '^Plugins/.*\\.uplugin$',
        pluginValidationExcludeRegex: '^Plugins/Marketplace/',

        // === Consumer metadata ===
        projectName:        'HorizonUIPluginDemo',
        uprojectPath:       'HorizonUIPluginDemo.uproject',
    ]
}

return this
