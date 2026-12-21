#!/bin/zsh
# Makes the driven Mac build (Builds/Drive/TemperaMental.app) from the working tree, then the MIDI helper. Stops if the
# Editor is playing. About a minute: the Mac build switches the active target, and switching back reimports.
cd "$(dirname "$0")/../.."
export PATH="$HOME/.unity/bin:$PATH"
P=(--project-path="$PWD")
playing=$(unity command "${P[@]}" eval 'return UnityEditor.EditorApplication.isPlaying.ToString();' --result-only 2>/dev/null | grep '"result"')
[[ "${playing:l}" == *false* ]] || { echo "the Editor is playing or not answering ($playing): stop play mode first"; exit 1; }
unity command "${P[@]}" script run --file "$PWD/Tests/Drive/DriveBuild.cs" --entry DriveBuild.Mac --timeout 580 --result-only 2>/dev/null | head -20
unity command "${P[@]}" script run --file "$PWD/Tests/Drive/DriveBuild.cs" --entry DriveBuild.Back --timeout 580 --result-only 2>/dev/null | head -3
B=Builds/Drive/TemperaMental.app
[ -d $B ] || { echo "no build"; exit 1; }
# An identity of its own: macOS keeps PlayerPrefs by bundle identifier, whatever HOME says. Changing Info.plist breaks
# the signature, so it is signed again, ad hoc.
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.ezoray.TemperaMental.drive" $B/Contents/Info.plist
codesign --force --deep -s - $B >/dev/null 2>&1 && echo "identity com.ezoray.TemperaMental.drive, signed ad hoc"
zsh Tests/Drive/midi/make.sh
