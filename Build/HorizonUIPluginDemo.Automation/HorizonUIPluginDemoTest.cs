// Copyright 1998-2019 Epic Games, Inc. All Rights Reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using Gauntlet;
using System.IO;
using System.IO.Compression;

namespace UnrealGame
{

	public class HorizonUIPluginDemoTestConfig : UnrealTestConfiguration
	{
		/// <summary>
		/// Additional command line arguments
		/// </summary>
		[AutoParam]
		public string AdditionalCommandLine = " -LogCmds=\"LogAudioMixer Fatal\"";
		[AutoParam]
		public string AdditionalCommandLine2 = "-d3d12";

		/// <summary>
		/// Applies these options to the provided app config
		/// </summary>
		public override void ApplyToConfig(UnrealAppConfig AppConfig, UnrealSessionRole ConfigRole, IEnumerable<UnrealSessionRole> OtherRoles)
		{
			base.ApplyToConfig(AppConfig, ConfigRole, OtherRoles);

			AppConfig.CommandLine += " -FORCELOGFLUSH";
			AppConfig.CommandLine += AdditionalCommandLine;
			AppConfig.CommandLine += " " + AdditionalCommandLine2;
		}
	}

	public class HorizonUIPluginDemoTest : UnrealTestNode<HorizonUIPluginDemoTestConfig>
	{
		public HorizonUIPluginDemoTest(UnrealTestContext InContext) : base(InContext)
		{
		}

		public override HorizonUIPluginDemoTestConfig GetConfiguration()
		{
			HorizonUIPluginDemoTestConfig Config = base.GetConfiguration();
			Config.MaxDuration = Context.TestParams.ParseValue("MaxDuration", 300);
			int ClientCount = Context.TestParams.ParseValue("numclients", 1);
			bool WithServer = Context.TestParams.ParseParam("server");
			int RequiredClientRoles = (ClientCount <= 0 && !WithServer) ? 1 : ClientCount;

			if (RequiredClientRoles > 0)
			{
				// Standalone packaged tests still need one primary app role even when
				// callers suppress additional clients via numclients=0.
				Config.RequireRoles(UnrealTargetRole.Client, RequiredClientRoles);
				Config.RequireRole(UnrealTargetRole.Client);
			}

			if (WithServer)
			{
				Config.RequireRoles(UnrealTargetRole.Server, 1);
			}

			return Config;
		}
	}
}
