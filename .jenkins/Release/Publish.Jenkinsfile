// .jenkins/Release/Publish.Jenkinsfile — release publish entrypoint.
// Consumes upstream artifacts, syncs public GitHub mirror, publishes NuGet,
// and builds/publishes the public GitHub Pages site.
@Library('kano-jenkins-unreal-pipeline-library@c8d76ef66589910c489f5f0a821bf9b24f322fe9') _

unrealReleaseDeployPipeline(
  releaseProfile: [name: 'horizon-ui'],
  projectName: 'HorizonUIPluginDemo',
  expectedUnrealEngineVersion: '5.8.0',
  releaseNotesFile: 'Docs/releases/5.8.0.md',
  marketplacePluginName: 'HorizonUIPlugin',
  githubPagesCname: 'ue-horizonuiplugin.kanohorizonia.com'
)
