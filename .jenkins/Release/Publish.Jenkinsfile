// .jenkins/Release/Publish.Jenkinsfile — release publish entrypoint.
// Consumes upstream artifacts, syncs public GitHub mirror, publishes NuGet,
// and builds/publishes the public GitHub Pages site.
@Library('kano-jenkins-unreal-pipeline-library') _

unrealReleaseDeployPipeline(
  releaseProfile: [name: 'horizon-ui'],
  projectName: 'HorizonUIPluginDemo',
  expectedUnrealEngineVersion: '5.9.0',
  releaseNotesFile: 'Docs/releases/5.9.0.md',
  marketplacePluginName: 'HorizonUIPlugin',
  githubPagesCname: 'ue-horizonuiplugin.kanohorizonia.com'
)
