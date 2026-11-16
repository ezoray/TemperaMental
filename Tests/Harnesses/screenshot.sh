#!/bin/zsh
# Saves what the Game view shows, UI included, as a PNG (play mode only). Since 2.0 the UI is UI Toolkit, which
# `game_view` captures leave out (they render the camera), so this uses ScreenCapture, written at the end of a frame.
# Set the size first if needed: UnityEditor.PlayModeWindow.SetCustomRenderingResolution(1440, 900, "TM").
#   ./Tests/Harnesses/screenshot.sh <out.png>
set -e
project="$(cd "$(dirname "$0")/../.." && pwd)"
out="$1"
case "$out" in /*) ;; *) out="$PWD/$out" ;; esac
rm -f "$out"
cd "$project"
unity command eval "UnityEngine.ScreenCapture.CaptureScreenshot(\"$out\"); return \"ok\";" --project-path="$project" --result-only >/dev/null 2>&1
for i in $(seq 1 20); do
  [ -f "$out" ] && { echo "saved $out"; exit 0; }
  sleep 0.5
done
echo "not saved (is the Editor in play mode?)"
exit 1
