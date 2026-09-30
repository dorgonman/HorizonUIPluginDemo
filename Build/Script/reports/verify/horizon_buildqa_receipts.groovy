import groovy.json.JsonOutput
import groovy.json.JsonSlurperClassic
import org.codehaus.groovy.control.CompilerConfiguration
import org.codehaus.groovy.control.customizers.ImportCustomizer
import java.lang.reflect.InvocationTargetException
import java.security.MessageDigest

/* Bounded local Jenkins step binding for unchanged production finalizers. */
if (args.length != 1) {
    throw new IllegalArgumentException('Expected a production-helper-input.json path')
}
Map input = new JsonSlurperClassic().parse(new File(args[0])) as Map
File workspace = new File(input.workspace.toString()).canonicalFile
File archiveRoot = new File(input.archive_root.toString()).canonicalFile
if (workspace.parentFile != archiveRoot || workspace.name != '.local-finalizer' ||
    input.product != 'HorizonUIPluginDemo' || !(input.revision ==~ /^[0-9a-f]{40}$/) ||
    !(input.revision_token ==~ /^[1-9][0-9]*$/) ||
    !(input.receipt_selector ==~ /^[A-Za-z0-9._-]+$/)) {
    throw new IllegalArgumentException('Invalid isolated local finalizer identity')
}
List<Map> calls = []
List<String> trapped = []
File currentDirectory = workspace
Closure reject = { String name ->
    trapped << name
    throw new IllegalStateException("Local finalizer forbids ${name}")
}
Closure localPath = { Object raw ->
    File candidate = new File(raw.toString())
    File path = (candidate.absolute ? candidate : new File(currentDirectory, raw.toString())).canonicalFile
    File metadataStage = new File(archiveRoot, '.jenkins-build-metadata-stage')
    if (!path.toPath().startsWith(workspace.toPath()) && !path.toPath().startsWith(metadataStage.toPath())) {
        reject('file-write-or-read-outside-isolated-workspace')
    }
    path
}
Closure checksum = { File file ->
    MessageDigest.getInstance('SHA-256').digest(file.bytes).encodeHex().toString()
}
File unrealSource = new File(input.unreal_library.toString(), 'vars/unrealBuild.groovy')
File commonSource = new File(input.common_library.toString(), 'vars/kanoPipelineArchiveManifest.groovy')
if (checksum(unrealSource) != '5ed58ea93b58ff26b1f1cd2d3bd22c4217eb3cb256893fe89db17d70d4fcffa7' ||
    checksum(commonSource) != '340e6cfab2a5463ae51890444b6d4253c6f9a829215c6140380f4efbee25fed2') {
    reject('unpinned-production-source')
}
Map environment = [
    PROJECT_NAME: input.product, PROJECT_BRANCH: 'main', PROJECT_BRANCH_NAME: 'main',
    PROJECT_REVISION_NAME: input.revision_token, GIT_COMMIT: input.revision,
    BUILD_ARCHIVE_ROOT: archiveRoot.path.replace('\\', '/'),
    BUILD_PACKAGE_ROOT: input.package_root.toString().replace('\\', '/'),
    KANO_BUILD_CONFIGURATION: 'Development', KANO_FORCE_PLATFORM: 'Win64',
    TARGET_CONFIGURATION: 'Development', TARGET_PLATFORM: 'Win64',
    BUILD_TIMESTAMP: input.build_timestamp, BUILD_URL: '', BUILD_NUMBER: '', JOB_NAME: '',
    NODE_NAME: 'local-file-finalizer', UNREAL_BUILD_MACHINE: '1',
    HORIZON_REPORT_ROOT: input.report_root.toString().replace('\\', '/'),
]
Closure execute = { List<String> command, File directory, byte[] stdin = null ->
    if (!directory.toPath().startsWith(archiveRoot.toPath())) {
        reject('process-working-directory-outside-isolated-root')
    }
    ProcessBuilder builder = new ProcessBuilder(command).directory(directory).redirectErrorStream(true)
    Map<String, String> processEnv = builder.environment()
    String systemRoot = System.getenv('SystemRoot') ?: 'C:/Windows'
    processEnv.clear()
    processEnv.SystemRoot = systemRoot
    processEnv.WINDIR = systemRoot
    processEnv.PATH = [new File(workspace, 'tools').path,
                       new File(input.bash.toString()).parent,
                       new File(input.python.toString()).parent,
                       systemRoot + '/System32'].join(File.pathSeparator)
    processEnv.TEMP = workspace.path
    processEnv.TMP = workspace.path
    environment.each { key, value -> processEnv[key.toString()] = value.toString() }
    Process process = builder.start()
    if (stdin != null) { process.outputStream.write(stdin) }
    process.outputStream.close()
    String output = process.inputStream.getText('UTF-8')
    int status = process.waitFor()
    print output
    if (status != 0) {
        throw new IllegalStateException("Scoped production process failed: exit=${status}")
    }
    return output
}
Set<String> allowedShellCallers = [
    'writeDevelopmentStandaloneMetadataFragment', 'finalizeDevelopmentStandaloneArtifacts',
    'pruneStalePackagedBuildArtifactsForCurrentContext', 'logArchiveTarCandidates',
] as Set
Binding binding = new Binding([
    env: environment, params: [:], currentBuild: [displayName: '', result: 'SUCCESS'],
    pwd: { -> currentDirectory.path.replace('\\', '/') }, isUnix: { -> true },
    fileExists: { Object path -> localPath(path).exists() },
    readFile: { Object options -> localPath(options instanceof Map ? options.file : options).getText('UTF-8') },
    writeFile: { Map options ->
        File path = localPath(options.file)
        path.parentFile.mkdirs()
        path.setText(options.text.toString(), 'UTF-8')
    },
    echo: { Object message -> println message.toString() },
    error: { Object message -> throw new IllegalStateException(message.toString()) },
    dir: { Object raw, Closure body ->
        File target = new File(raw.toString()).canonicalFile
        if (target != archiveRoot) { reject('directory-outside-isolated-archive-root') }
        File previous = currentDirectory
        currentDirectory = target
        try { body() } finally { currentDirectory = previous }
    },
    sh: { Object options ->
        String caller = Thread.currentThread().stackTrace.find { allowedShellCallers.contains(it.methodName) }?.methodName
        if (!caller) { reject('unapproved-shell-call') }
        String script = options instanceof Map ? options.script.toString() : options.toString()
        calls << [source: 'unrealBuild.groovy', method: caller, step: 'scoped-local-bash', status: 'passed']
        execute([input.bash.toString(), '--noprofile', '--norc', '-s'], currentDirectory, script.getBytes('UTF-8'))
        return null
    },
])
['node', 'checkout', 'pipeline', 'withCredentials', 'credentials', 'withEnv', 'bat',
 'stash', 'unstash', 'deleteDir', 'build', 'archiveArtifacts', 'libraryResource',
 'properties', 'httpRequest', 'load', 'ws', 'lock', 'timeout'].each { String name ->
    binding.setVariable(name, { Object... ignored -> reject(name) })
}
def artifacts = new Expando()
artifacts.archive = { Map options ->
    if (currentDirectory != archiveRoot || options.includes != '*.tar') { reject('nonlocal-archive-operation') }
    calls << [source: 'kanoPipelineArtifacts', method: 'archive', status: 'local-files-recorded',
              publication: false, includes: options.includes]
}
binding.setVariable('kanoPipelineArtifacts', artifacts)

CompilerConfiguration configuration = new CompilerConfiguration()
configuration.addCompilationCustomizers(new ImportCustomizer().addImports('com.cloudbees.groovy.cps.NonCPS'))
GroovyClassLoader loader = new GroovyClassLoader(this.class.classLoader, configuration)
loader.parseClass('package com.cloudbees.groovy.cps; @interface NonCPS {}', 'LocalNonCPS.groovy')
['KanoUnrealPathUtils', 'KanoWorkspaceLockIdentity'].each { String name ->
    loader.parseClass(new File(input.unreal_library.toString(), "src/com/kano/jenkins/unreal/${name}.groovy"))
}
Closure loadProduction = { File source ->
    Script script = loader.parseClass(source).getDeclaredConstructor().newInstance() as Script
    script.binding = binding
    return script
}
Script unreal = loadProduction(unrealSource)
Script common = loadProduction(commonSource)
Closure invoke = { Script script, String methodName, List arguments ->
    def method = script.class.declaredMethods.find { it.name == methodName && it.parameterCount == arguments.size() }
    if (method == null) { throw new IllegalArgumentException("Production method missing: ${methodName}") }
    method.accessible = true
    try {
        def value = method.invoke(script, arguments as Object[])
        calls << [source: script.class.name, method: methodName, status: 'passed']
        return value
    } catch (InvocationTargetException failure) {
        throw failure.cause
    }
}
Map config = [projectRoot: workspace.path.replace('\\', '/'), projectName: input.product,
              uprojectPath: "${input.product}.uproject", buildConfiguration: 'Development',
              forceBuildTarget: 'win64-standalone', forcePlatform: 'Win64']
invoke(unreal, 'writeDevelopmentStandaloneMetadataFragment', [config, config.projectRoot, 'Win64', 'Development'])
invoke(unreal, 'finalizeDevelopmentBuildMetadata', [config])
File reportScript = localPath(input.report_script)
execute([input.bash.toString(), '--noprofile', '--norc', reportScript.path], workspace)
calls << [source: 'Build/Base/Script/common.sh', method: 'build_publish_test_report_archive', status: 'passed']
String metadataName = "${input.product}-main-${input.revision_token}-Development-BuildMetadata.tar"
List<String> archives = [
    new File(archiveRoot, "${input.product}-Win64-main-${input.revision_token}-Development-Standalone.tar").path,
    new File(archiveRoot, "${input.product}-Win64-main-${input.revision_token}-Development-StandaloneTestReport.tar").path,
    new File(archiveRoot, metadataName).path,
]
String generator = invoke(common, 'generatorScript', []).toString()
File generatorPath = localPath('generate-tar-manifests.py')
generatorPath.setText(generator, 'UTF-8')
File generatorInput = localPath('tar-manifest-input.json')
generatorInput.setText(JsonOutput.prettyPrint(JsonOutput.toJson([
    archives: archives, includeEntrySha256: false, writeSummaryJson: true,
])) + '\n', 'UTF-8')
execute([input.python.toString(), generatorPath.path, generatorInput.path], workspace)
calls << [source: 'kanoPipelineArchiveManifest.groovy', method: 'generatorScript', step: 'scoped-local-python', status: 'passed']
localPath('production-helper-output.json').setText(JsonOutput.prettyPrint(JsonOutput.toJson([
    metadata_artifact: metadataName, archives: archives, calls: calls, transport_attempts: trapped,
])) + '\n', 'UTF-8')
