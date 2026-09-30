import groovy.json.JsonOutput
import groovy.json.JsonSlurperClassic
import org.codehaus.groovy.control.CompilerConfiguration
import org.codehaus.groovy.control.customizers.ImportCustomizer
import java.lang.reflect.InvocationTargetException
import java.nio.file.Files
import java.nio.file.Path

/*
 * Execute unchanged production helper sources through local file steps only.
 * Jenkins type/annotation placeholders exist solely to compile that source;
 * accessing a controller or an execution step throws immediately.
 */
if (args.length != 1) {
    throw new IllegalArgumentException('Expected a production-helper-input.json path')
}
Map input = new JsonSlurperClassic().parse(new File(args[0])) as Map
File workspace = new File(input.workspace.toString()).canonicalFile
Map<String, String> imports = input.imports as Map<String, String>
List<Map> calls = []
List<String> trapped = []
List<String> logs = []
Closure reject = { String name ->
    trapped << name
    throw new IllegalStateException("Offline transport forbids ${name}")
}
Closure localPath = { Object raw ->
    String relative = raw.toString().replace('\\', '/')
    if (relative.startsWith('/') || relative ==~ /^[A-Za-z]:.*/ || relative.tokenize('/').contains('..')) {
        throw new IllegalArgumentException('Unsafe local workspace path')
    }
    File path = new File(workspace, relative).canonicalFile
    if (!path.toPath().startsWith(workspace.toPath())) {
        throw new IllegalArgumentException('Local path escapes workspace')
    }
    return path
}
Closure readPath = { Object raw ->
    String relative = raw.toString().replace('\\', '/')
    return imports.containsKey(relative) ? new File(imports[relative]) : localPath(relative)
}
Closure globRegex = { String glob ->
    StringBuilder pattern = new StringBuilder('^')
    int position = 0
    while (position < glob.length()) {
        char token = glob.charAt(position)
        if (token == '*' && position + 1 < glob.length() && glob.charAt(position + 1) == '*') {
            position += 2
            if (position < glob.length() && glob.charAt(position) == '/') {
                pattern.append('(?:.*/)?')
                position++
            } else {
                pattern.append('.*')
            }
        } else if (token == '*') {
            pattern.append('[^/]*')
            position++
        } else if (token == '?') {
            pattern.append('[^/]')
            position++
        } else {
            pattern.append(java.util.regex.Pattern.quote(token.toString()))
            position++
        }
    }
    return java.util.regex.Pattern.compile(pattern.append('$').toString())
}
Closure findFiles = { Map options ->
    def matcher = globRegex(options.glob.toString().replace('\\', '/'))
    Map<String, File> candidates = [:]
    workspace.eachFileRecurse(groovy.io.FileType.FILES) { File file ->
        candidates[workspace.toPath().relativize(file.toPath()).toString().replace('\\', '/')] = file
    }
    imports.each { String relative, String actual -> candidates[relative] = new File(actual) }
    return candidates.findAll { relative, file -> matcher.matcher(relative).matches() }
        .collect { relative, file -> [path: relative, directory: false, length: file.length()] }
}
Map environment = [
    JOB_NAME: 'HorizonPlugin/HorizonUIPluginDemo/Release/Publish', PROJECT_NAME: input.product,
    BUILD_NUMBER: 'offline', GIT_COMMIT: input.revision, BUILD_URL: '', NODE_NAME: 'offline-local-file-binding',
    RELEASE_TEST_REPORT_TAR: input.report_tar,
    RELEASE_DOC_ROOT: 'Intermediate/Release/GitSync/DocsFallback',
    RELEASE_UPSTREAM_BUILD_SELECTOR: input.receipt_selector,
    RELEASE_UGS_BUILD_NUMBER: input.nuget_package ? 'local-producer-receipt' : '',
    RELEASE_RAW_UGS_NUPKG: input.nuget_package ?: '',
    RELEASE_NUPKG_STAGED: input.nuget_package ?: '', RELEASE_NUPKG: input.nuget_package ?: '',
    RELEASE_MARKETPLACE_PACKAGE: input.package_manifest.packagePath,
    RELEASE_MARKETPLACE_PACKAGE_NAME: input.package_manifest.packageFileName,
    RELEASE_MARKETPLACE_PACKAGE_SHA256: input.package_manifest.packageSha256,
    RELEASE_MARKETPLACE_PLUGIN_NAME: 'HorizonUIPlugin',
]
Map parameters = [
    UPSTREAM_JOB_TYPE: 'Development', bUseSpecificUpstreamBuild: false,
    RELEASE_VERSION: input.version, EXPECTED_UNREAL_ENGINE_VERSION: input.version,
    MARKETPLACE_PLUGIN_NAME: 'HorizonUIPlugin', MARKETPLACE_UPLOAD_ACTION: 'DRY_RUN',
    bDeployNuGetPackage: false, bPublishGitHubPages: false, bSyncToGitHub: false,
    bCreateGitHubRelease: false, GITHUB_RELEASE_ACTION: 'SKIP', bGitHubReleaseNotesOnly: true,
    bUploadMarketplacePluginPackage: false, bMarketplacePluginUploadDryRun: true,
    bConfirmMarketplacePluginUpload: false, DISCOVER_AGENT_MODELS: false,
    AI_CONTENT_COMMAND: '', COMMIT_CONTENT_CHANGES: false, PUSH_CONTENT_CHANGES: false,
    DRY_RUN: true, SOURCE_BRANCH: 'main', CODING_AGENT: 'codex', CODING_AGENT_MODEL: 'auto',
]
parameters.putAll(input.preset.publish_parameters as Map)
parameters.UPSTREAM_BUILD_NUMBER = input.receipt_selector
Binding binding = new Binding([
    env: environment, params: parameters, currentBuild: [displayName: '', result: 'SUCCESS'],
    fileExists: { Object path -> readPath(path).exists() },
    readFile: { Object options ->
        Object path = options instanceof Map ? options.file : options
        readPath(path).getText('UTF-8')
    },
    readJSON: { Map options -> new JsonSlurperClassic().parse(readPath(options.file)) },
    writeFile: { Map options ->
        File destination = localPath(options.file)
        destination.parentFile.mkdirs()
        destination.setText(options.text.toString(), 'UTF-8')
    },
    findFiles: findFiles, echo: { Object message -> logs << message.toString() },
    error: { Object message -> throw new IllegalStateException(message.toString()) },
    isUnix: { -> true }, pwd: { -> workspace.path },
    sh: { Object options ->
        String command = options instanceof Map ? options.script.toString() : options.toString()
        if (command != 'mkdir -p Build/Release/Manifests') {
            reject('shell-command')
        }
        localPath('Build/Release/Manifests').mkdirs()
        return null
    },
])
['node', 'checkout', 'pipeline', 'withCredentials', 'credentials', 'withEnv', 'bat',
 'stash', 'unstash', 'deleteDir', 'build', 'archiveArtifacts', 'libraryResource',
 'properties', 'httpRequest', 'load', 'dir'].each { String name ->
    binding.setVariable(name, { Object... ignored -> reject(name) })
}
def artifacts = new Expando()
artifacts.ensureDirectory = { String path -> localPath(path).mkdirs() }
artifacts.archive = { Object ignored -> reject('archiveArtifacts') }
binding.setVariable('kanoPipelineArtifacts', artifacts)

CompilerConfiguration configuration = new CompilerConfiguration()
configuration.addCompilationCustomizers(new ImportCustomizer().addImports('com.cloudbees.groovy.cps.NonCPS'))
GroovyClassLoader loader = new GroovyClassLoader(this.class.classLoader, configuration)
loader.parseClass('package com.cloudbees.groovy.cps; @interface NonCPS {}', 'OfflineNonCPS.groovy')
loader.parseClass('package hudson.model; class Result { static final Result SUCCESS = new Result() }', 'OfflineResult.groovy')
loader.parseClass('package hudson.model; class Run {}', 'OfflineRun.groovy')
loader.parseClass('''package jenkins.model
class Jenkins {
    static Jenkins getInstanceOrNull() { throw new IllegalStateException('Offline transport forbids Jenkins controller access') }
}''', 'OfflineJenkins.groovy')
Class resolver = loader.parseClass(new File(input.unreal_library.toString(), 'src/org/kanohorizon/jenkins/ReleaseProfileResolver.groovy'))
Closure loadProduction = { File source ->
    Script script = loader.parseClass(source).getDeclaredConstructor().newInstance() as Script
    script.binding = binding
    return script
}
Script unreal = loadProduction(new File(input.unreal_library.toString(), 'vars/unrealReleaseDeployPipeline.groovy'))
Script manifest = loadProduction(new File(input.common_library.toString(), 'vars/kanoPipelineManifest.groovy'))
Script release = loadProduction(new File(input.common_library.toString(), 'vars/kanoPipelineRelease.groovy'))
Script content = loadProduction(new File(input.unreal_library.toString(), 'vars/unrealReleaseContentPrep.groovy'))
binding.setVariable('kanoPipelineManifest', manifest)
Closure invoke = { Script script, String name, List arguments = [] ->
    def method = script.class.declaredMethods.find { it.name == name && it.parameterCount == arguments.size() }
    if (method == null) { throw new IllegalArgumentException("Production method missing: ${name}") }
    method.accessible = true
    try {
        Object result = method.invoke(script, arguments as Object[])
        calls << [source: script.class.name, method: name, status: 'passed']
        return result
    } catch (InvocationTargetException failure) {
        calls << [source: script.class.name, method: name, status: 'failed', message: failure.cause.message]
        throw failure.cause
    }
}
Map compatibilityProfile = new JsonSlurperClassic().parse(new File(input.unreal_library.toString(), 'resources/release-profiles/horizon-ui.json')) as Map
Map profile = resolver.resolve([releaseProfile: [name: 'horizon-ui'], projectName: input.product], environment, parameters, compatibilityProfile)
unreal.class.getDeclaredField('activeReleaseProfile').with { field ->
    field.accessible = true
    field.set(unreal, profile)
}
calls << [source: 'org.kanohorizon.jenkins.ReleaseProfileResolver', method: 'resolve', status: 'passed']
invoke(unreal, 'writeReleaseInputManifest')
Map versionGate
String blockedReason = ''
try {
    versionGate = invoke(unreal, 'validateReleaseVersionMetadata', [[projectName: input.product]]) as Map
} catch (Throwable failure) {
    File gatePath = localPath('Intermediate/Release/Manifests/version-metadata-gate.json')
    versionGate = gatePath.isFile() ? new JsonSlurperClassic().parse(gatePath) as Map : [
        status: 'failed', manifest_written: false, exception_type: failure.class.name,
        exception_message: failure.message,
    ]
    blockedReason = failure.message
}
invoke(unreal, 'updateReleaseSummary', [[versionMetadataGate: versionGate]])
Map upload = invoke(unreal, 'uploadMarketplacePluginPackage', [[projectName: input.product]]) as Map
assert upload.status == 'dry-run' && upload.confirmed == false && upload.dryRun == true
invoke(unreal, 'updateReleaseSummary', [[marketplacePluginPackage: input.package_manifest, marketplacePluginUpload: upload]])
parameters.MARKETPLACE_UPLOAD_ACTION = 'SKIP'
Map skippedUpload = invoke(unreal, 'uploadMarketplacePluginPackage', [[projectName: input.product]]) as Map
assert skippedUpload.status == 'skipped' && skippedUpload.confirmed == false
parameters.MARKETPLACE_UPLOAD_ACTION = 'DRY_RUN'
// Restore the final production upload manifest to the requested DRY_RUN action.
upload = invoke(unreal, 'uploadMarketplacePluginPackage', [[projectName: input.product]]) as Map
Map controls = invoke(unreal, 'resolveGitHubReleaseControls') as Map
assert controls.enabled == false && controls.notesOnly == true
String committedNotes = invoke(unreal, 'resolveRequiredCommittedReleaseNotesFile', [
    'Intermediate/Release/GitSync/DocsFallback',
    [releaseNotesFile: input.notes_git_path, releaseVersion: input.version],
])
Map commonConfig = [projectName: input.product, releaseTag: "v${input.version}",
    releaseRoot: 'Intermediate/Release', releaseReportRoot: 'Intermediate/Release/UpstreamInput/qa',
    releaseAssetIncludes: 'Intermediate/Release/NoGitHubAssets/**',
    releaseManifestExtraIncludes: 'Intermediate/Release/Marketplace/**, Intermediate/Release/Manifests/**',
    bStagePublicGitHubReleaseAssets: false,
]
manifest.writeReleaseManifest(commonConfig)
calls << [source: 'kanoPipelineManifest', method: 'writeReleaseManifest', status: 'passed']
List<String> githubAssets = manifest.collectGitHubReleaseAssets(commonConfig)
assert githubAssets.isEmpty()
List<String> candidates = (imports.keySet() + [input.package_manifest.packagePath.toString()]).unique().sort()
List<String> filteredCandidates = release.preparePublicGitHubReleaseAssets([bStagePublicGitHubReleaseAssets: false], candidates)
calls << [source: 'kanoPipelineRelease', method: 'preparePublicGitHubReleaseAssets', status: 'passed']
invoke(unreal, 'assertNoPaidMarketplaceGitHubReleaseAssets', [githubAssets])
boolean paidNegativeRejected = false
try {
    invoke(unreal, 'assertNoPaidMarketplaceGitHubReleaseAssets', [[input.package_manifest.packagePath.toString()]])
} catch (IllegalStateException expected) {
    paidNegativeRejected = expected.message.contains('paid Marketplace plugin packages')
}
assert paidNegativeRejected
Map contentConfig = [projectName: input.product, revision: input.revision_count,
    releaseNotesSourceFile: input.notes_git_path, unrealReleaseContentOutputRoot: 'Release/ai-content-prep']
parameters.putAll(input.preset.content_prep_parameters as Map)
Map runtime = invoke(content, 'collectRuntime', [contentConfig]) as Map
Map identity = invoke(content, 'resolveContentIdentity', [contentConfig, runtime]) as Map
runtime.version = runtime.releaseVersion
runtime.baseVersion = identity.baseVersion
runtime.releaseTag = "v${input.version}"
runtime.outputRoot = contentConfig.unrealReleaseContentOutputRoot
invoke(content, 'writePrepInputs', [contentConfig, runtime, identity])
invoke(content, 'discoverModelsIfRequested', [contentConfig, runtime])
invoke(content, 'runAiContentCommandIfConfigured', [contentConfig, runtime])
invoke(content, 'writeDraftPlaceholder', [contentConfig, runtime])
invoke(content, 'commitContentIfRequested', [contentConfig, runtime])
assert runtime.aiContentCommand == '' && runtime.discoverModels == false && runtime.commitChanges == false && runtime.pushChanges == false
Map summary = [
    offlineReplay: [transport: 'bounded-local-file-binding', pipelineExecuted: false,
        sourceRevision: input.revision, curatedNotes: committedNotes],
    githubReleaseEnabled: false, githubReleaseAction: 'SKIP', githubReleaseAssets: githubAssets,
    githubReleaseAssetPolicy: 'notes-only-paid-marketplace-plugin',
    nugetDeployment: [status: 'skipped', reason: input.nuget_package ? 'disabled' : 'disabled-missing-ugs-package',
        package: input.nuget_package ?: ''],
    pages: [status: 'skipped'], githubMirror: [status: 'skipped'],
]
invoke(unreal, 'updateReleaseSummary', [summary])
assert trapped.isEmpty()
Map result = [schema_version: 1, status: versionGate.status == 'passed' ? 'passed' : 'blocked',
    transport: 'bounded-local-file-binding', pipeline_executed: false,
    profile: [name: profile.name, projectName: profile.projectName, upstreamJob: profile.upstreamJob],
    version_metadata_gate: versionGate, blocked_reason: blockedReason,
    marketplace_upload: upload, marketplace_skip_control: skippedUpload,
    github: [action: controls.action, enabled: controls.enabled, notes_only: controls.notesOnly,
        public_assets: githubAssets, policy: 'notes-only-paid-marketplace-plugin',
        default_common_filter_candidates: filteredCandidates,
        paid_marketplace_negative_rejected: paidNegativeRejected],
    content_prep: [status: 'prompt-only', ai_executed: false, model_discovery: false, committed: false, pushed: false],
    executed_methods: calls, unexpected_steps: trapped,
    compilation_placeholders: ['hudson.model.Result', 'hudson.model.Run', 'jenkins.model.Jenkins', 'com.cloudbees.groovy.cps.NonCPS'],
]
localPath('production-helper-result.json').setText(JsonOutput.prettyPrint(JsonOutput.toJson(result)) + '\n', 'UTF-8')
localPath('production-helper-events.json').setText(JsonOutput.prettyPrint(JsonOutput.toJson([calls: calls, logs: logs])) + '\n', 'UTF-8')
println JsonOutput.toJson([status: result.status, executedMethods: calls.size(), publicAssets: githubAssets])
if (result.status != 'passed') { System.exit(3) }
