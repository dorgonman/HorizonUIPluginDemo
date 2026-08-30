// Created by dorgon, all right reserved.

using UnrealBuildTool;
using System.Collections.Generic;

public class HorizonUIPluginDemoTarget : TargetRules
{
	public HorizonUIPluginDemoTarget(TargetInfo Target) : base(Target)
    {
		Type = TargetType.Game;
        ExtraModuleNames.AddRange(new string[] { "HorizonUIPluginDemo" });
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        // ShadowVariableWarningLevel = WarningLevel.Error;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;

        // Native coverage needs /PROFILE; installed engines also require an explicit target environment override.
        if (bCodeCoverage && Platform == UnrealTargetPlatform.Win64)
        {
            bOverrideBuildEnvironment = true;
            AdditionalLinkerArguments = (AdditionalLinkerArguments ?? string.Empty) + " /PROFILE";
        }
    }

}
