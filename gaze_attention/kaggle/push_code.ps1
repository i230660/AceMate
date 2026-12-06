# Bundle the module, the landmark model and the offline MediaPipe wheels into the
# private Kaggle dataset <user>/acemate-code. Run from gaze_attention/; uses the venv one level up (..\.venv).
#   .\kaggle\push_code.ps1 -User <kaggle username> [-Create]
param([Parameter(Mandatory)][string]$User, [switch]$Create)
$ErrorActionPreference = "Stop"
$s = "runs\code_ds"
Remove-Item -Recurse -Force $s -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$s\stage\wheels" | Out-Null
if (-not (Test-Path runs\wheels\mediapipe-*.whl)) {
    ..\.venv\Scripts\python.exe -m pip download mediapipe==1.2.3 flatbuffers sounddevice --no-deps `
        --platform manylinux_2_28_x86_64 --platform any --python-version 313 --only-binary=:all: -d runs\wheels
}
Copy-Item -Recurse acemate_gaze, models, config.yaml "$s\stage"
Copy-Item runs\wheels\*.whl "$s\stage\wheels"
Get-ChildItem "$s\stage" -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
Compress-Archive -Path "$s\stage\*" -DestinationPath "$s\code.zip"   # Kaggle unpacks it on upload
Remove-Item -Recurse -Force "$s\stage"
"{`"title`": `"AceMate code`", `"id`": `"$User/acemate-code`", `"licenses`": [{`"name`": `"other`"}]}" |
    Set-Content "$s\dataset-metadata.json"
if ($Create) { ..\.venv\Scripts\kaggle.exe datasets create -p $s }     # private by default
else { ..\.venv\Scripts\kaggle.exe datasets version -p $s -m "code update" }
