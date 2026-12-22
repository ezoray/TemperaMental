using UnityEditor;
using UnityEditor.Build.Reporting;

// The Mac build the test driver works (Builds/Drive/TemperaMental.app, git-ignored): a release build plus the TM_DRIVE
// define, which compiles in Assets/Runtime/Scripts/Testing (TestDriver) and the file dialogs' stand-in. Out of play mode:
//   unity command --project-path="$PWD" script run --file "$PWD/Tests/Drive/DriveBuild.cs" --entry DriveBuild.Mac --timeout 580
// then … --entry DriveBuild.Back (the active target back to StandaloneWindows64). Tests/Drive/build.sh does both and gives
// the build an identity of its own (com.ezoray.TemperaMental.drive), so its settings are never the user's.
public static class DriveBuild
{
    public const string Path = "Builds/Drive/TemperaMental.app";

    public static string Mac()
    {
        if (EditorApplication.isPlaying) return "stop play mode first";
        UnityEditor.OSXStandalone.UserBuildSettings.architecture = UnityEditor.Build.OSArchitecture.x64ARM64;
        // no splash screen, only here: every check starts the build afresh, so it would be waited for 1,700 times
        bool isSplashShown = PlayerSettings.SplashScreen.show;
        PlayerSettings.SplashScreen.show = false;
        BuildReport report;
        try
        {
            report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { "Assets/Runtime/Scenes/MainScene.unity" },
                locationPathName = Path,
                target = BuildTarget.StandaloneOSX,
                targetGroup = BuildTargetGroup.Standalone,
                options = BuildOptions.None,
                extraScriptingDefines = new[] { "TM_DRIVE" },
            });
        }
        finally
        {
            PlayerSettings.SplashScreen.show = isSplashShown;
            AssetDatabase.SaveAssets();   // the build saved the project settings with it off
        }
        var errors = new System.Text.StringBuilder();
        foreach (BuildStep step in report.steps)
        {
            foreach (BuildStepMessage message in step.messages)
            {
                if (message.type == UnityEngine.LogType.Error || message.type == UnityEngine.LogType.Exception)
                    errors.Append("\n  ").Append(message.content);
            }
        }
        return $"{Path}: {report.summary.result}, {report.summary.totalErrors} errors, {report.summary.totalTime.TotalSeconds:F0} s{errors}";
    }

    public static string Back() => EditorUserBuildSettings.SwitchActiveBuildTarget(BuildTargetGroup.Standalone, BuildTarget.StandaloneWindows64) +
                                   ", target " + EditorUserBuildSettings.activeBuildTarget;
}
