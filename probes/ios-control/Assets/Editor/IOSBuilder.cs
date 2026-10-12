using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

public static class IOSBuilder
{
    public static void BuildIOS()
    {
        string outDir = "build/ios";
        // find/create scene
        var scenePaths = new string[] { };
        foreach (var g in GameObject.FindObjectsOfType<GameObject>())
            Object.DestroyImmediate(g);
        var go = new GameObject("Probe");
        go.AddComponent<ControlProbe>();
        var cam = new GameObject("Cam").AddComponent<Camera>();
        cam.backgroundColor = new Color(0.05f, 0.05f, 0.1f);
        cam.orthographic = true;

        string scenePath = "Assets/Probe.unity";
        var scene = UnityEditor.SceneManagement.EditorSceneManager.NewScene(
            UnityEditor.SceneManagement.NewSceneSetup.EmptyScene, UnityEditor.SceneManagement.NewSceneMode.Single);
        // re-add into new scene
        go = new GameObject("Probe");
        go.AddComponent<ControlProbe>();
        cam = new GameObject("Cam").AddComponent<Camera>();
        cam.backgroundColor = new Color(0.05f, 0.05f, 0.1f);
        cam.orthographic = true;
        UnityEditor.SceneManagement.EditorSceneManager.SaveScene(scene, scenePath);

        // Player settings
        PlayerSettings.productName = "TrackBControl";
        PlayerSettings.applicationIdentifier = "com.example.rimworldios.control";
        PlayerSettings.bundleVersion = "1.0";
        PlayerSettings.companyName = "Example";
        PlayerSettings.SetScriptingBackend(BuildTargetGroup.iOS, ScriptingImplementation.IL2CPP);
        PlayerSettings.SetArchitecture(BuildTargetGroup.iOS, 1); // ARM64
        PlayerSettings.iOS.targetOSVersionString = "15.0";
        PlayerSettings.iOS.sdkVersion = iOSSdkVersion.DeviceSDK;
        PlayerSettings.iOS.appleDeveloperTeamID = "<TEAM_ID>";
        PlayerSettings.iOS.appleEnableAutomaticSigning = true;
        PlayerSettings.stripEngineCode = false;
        PlayerSettings.SetManagedStrippingLevel(BuildTargetGroup.iOS, ManagedStrippingLevel.Minimal);
        PlayerSettings.gcIncremental = true;
        PlayerSettings.SetApiCompatibilityLevel(BuildTargetGroup.iOS, ApiCompatibilityLevel.NET_Standard_2_0);
        PlayerSettings.iOS.scriptCallOptimization = ScriptCallOptimizationLevel.SlowAndSafe;
        PlayerSettings.graphicsJobs = false;
        // splash: use default, allow Unity splash (Personal compliant)
        PlayerSettings.SplashScreen.show = true;
        PlayerSettings.SplashScreen.showUnityLogo = true;

        var opts = new BuildPlayerOptions
        {
            scenes = new[] { scenePath },
            locationPathName = outDir,
            target = BuildTarget.iOS,
            options = BuildOptions.None
        };
        BuildReport rep = BuildPipeline.BuildPlayer(opts);
        Debug.Log("BUILD RESULT: " + rep.summary.result + " errors=" + rep.summary.totalErrors);
        if (rep.summary.result != BuildResult.Succeeded)
            throw new System.Exception("Build failed: " + rep.summary.result);
    }
}
