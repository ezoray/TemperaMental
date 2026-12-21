#!/bin/zsh
# Builds the MIDI helper (Builds/Drive/tmmidi, git-ignored) from tmmidi.c.
cd "$(dirname "$0")/../../.."
mkdir -p Builds/Drive
clang -O2 -Wall -o Builds/Drive/tmmidi Tests/Drive/midi/tmmidi.c -framework CoreMIDI -framework CoreFoundation && echo "Builds/Drive/tmmidi made"
