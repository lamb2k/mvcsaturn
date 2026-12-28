#!/usr/bin/env bash
# Starts MvC Saturn in Ymir, with the 4 MB cartridge set. Extra options go to Ymir (-f = full screen).
cd "$(dirname "$(readlink -f "$0")")"
[ -x ymir/ymir-sdl3 ] && [ -f profile/roms/ipl/saturn-bios.bin ] || { echo "Run ./setup.sh first."; exit 1; }
cues=(game/*.cue)
[ -f "${cues[0]}" ] || { echo "There is no disc in $PWD/game."; exit 1; }
exec ./ymir/ymir-sdl3 -p "$PWD/profile" -d "$PWD/${cues[0]}" "$@"
