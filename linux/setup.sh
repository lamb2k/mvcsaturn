#!/usr/bin/env bash
# MvC Saturn: sets this folder up for testing on CachyOS or Arch Linux.
#   ./setup.sh [path/to/saturn-bios.bin]
# Everything stays inside this folder, except a menu entry in ~/.local/share/applications.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
HERE=$PWD
YMIR_VERSION=v0.4.3
SUM_AVX2=088573455b07a39b0526e1860e04d3488077798978ca8005d0f04eb7c78e9ef5
SUM_SSE2=c97c110bee4dca3cd74447b3cb436eac00637418d97909dc91fd6c652628d00f
BIOS_US_101A=96e106f740ab448cf89f0dd49dfbac7fe5391cb6bd6e14ad5e3061c13330266f
BIOS_US_100A=87293093fad802fcff31fcab427a16caff1acbc5184899b8383b360fd58efb73
say(){ printf '\n== %s\n' "$*"; }
die(){ printf '\nSTOP: %s\n' "$*" >&2; exit 1; }

[ "$(uname -m)" = x86_64 ] || die "this package is for 64-bit PCs (x86_64)."

say "1/5 Tools"
need=()
for c in curl tar xz sha256sum ldd; do command -v "$c" >/dev/null || need+=("$c"); done
if [ ${#need[@]} -gt 0 ]; then
  command -v pacman >/dev/null || die "missing: ${need[*]}. Install them and start again."
  echo "Missing: ${need[*]}. pacman will ask before it installs anything."
  sudo pacman -S --needed curl tar xz coreutils glibc
fi
echo "ok"

say "2/5 Game files"
shopt -s nullglob; cues=(game/*.cue); shopt -u nullglob
[ ${#cues[@]} -gt 0 ] || die "there is no disc. Copy the .cue file and everything that belongs to it into '$HERE/game'."
[ ${#cues[@]} -eq 1 ] || die "there is more than one .cue file in '$HERE/game'. Keep one disc there."
while IFS= read -r f; do
  [ -f "game/$f" ] || die "game/$f is missing. Copy the disc again, with all its files and folders."
done < <(tr -d '\r' < "${cues[0]}" | sed -n 's/^FILE "\(.*\)".*/\1/p')
if [ -f game/SHA256SUMS ]; then
  (cd game && sha256sum --quiet -c SHA256SUMS) || die "a game file is damaged. Copy the folder again."
  echo "ok, all $(wc -l < game/SHA256SUMS) files match"
elif [ "${cues[0]}" = game/art.cue ] && [ -f ../maker/disc/sums.txt ]; then
  # a disc made with the tool in maker/: compare it with that tool's list
  tr -d '\r' < ../maker/disc/sums.txt | awk '$1=="art.iso" || $1=="art.cue" || $1 ~ /^tracks\// {print $2 "  " $1}' > game/.sums
  [ -s game/.sums ] || die "the list ../maker/disc/sums.txt is not as expected. Download the repository again."
  (cd game && sha256sum --quiet -c .sums) || die "a file differs from the disc that maker/ makes. Copy it again."
  echo "ok, all $(wc -l < game/.sums) files match"
else
  echo "ok, all files are there (no checksums to compare them with)"
fi

say "3/5 Ymir $YMIR_VERSION (Saturn emulator)"
if grep -qw avx2 /proc/cpuinfo; then kind=AVX2 sum=$SUM_AVX2; else kind=SSE2 sum=$SUM_SSE2; fi
if [ ! -x ymir/ymir-sdl3 ] || [ "$(cat ymir/.version 2>/dev/null)" != "$YMIR_VERSION-$kind" ]; then
  file=ymir-linux-x86_64-$kind-$YMIR_VERSION.tar.xz
  mkdir -p download
  echo "$sum  download/$file" | sha256sum --status -c - 2>/dev/null ||
    curl -fL --retry 3 -o "download/$file" "https://github.com/StrikerX3/Ymir/releases/download/$YMIR_VERSION/$file"
  echo "$sum  download/$file" | sha256sum --status -c - || die "the Ymir download has the wrong checksum. Delete 'download' and try again."
  mkdir -p ymir && tar -xf "download/$file" -C ymir
  echo "$YMIR_VERSION-$kind" > ymir/.version
fi
missing=$(ldd ymir/ymir-sdl3 | awk '/not found/{print $1}')
[ -z "$missing" ] || die "Ymir needs these libraries: $missing
Find the package with: pacman -F <library>"
echo "ok ($kind build)"

say "4/5 Saturn BIOS"
mkdir -p profile/roms/ipl
bios=${1:-}
if [ -z "$bios" ]; then
  # Take a known US BIOS from the bios folder first, then any file of the right size.
  for f in bios/*; do
    [ -f "$f" ] && [ "$(stat -c %s "$f")" = 524288 ] || continue
    s=$(sha256sum "$f" | cut -c1-64)
    if [ "$s" = $BIOS_US_101A ] || [ "$s" = $BIOS_US_100A ]; then bios=$f; break; fi
    bios=${bios:-$f}
  done
fi
if [ -n "$bios" ]; then
  [ -f "$bios" ] || die "no such BIOS file: $bios"
  [ "$(stat -c %s "$bios")" = 524288 ] || die "$bios is not a Saturn BIOS (it must be 524,288 bytes)."
  s=$(sha256sum "$bios" | cut -c1-64)
  case $s in
    "$BIOS_US_101A") echo "US BIOS 1.01a, the one the tests used";;
    "$BIOS_US_100A") echo "US BIOS 1.00a";;
    *) echo "Note: not a US BIOS this script knows. The game was tested with US 1.01a only.";;
  esac
  cp -- "$bios" profile/roms/ipl/saturn-bios.bin
elif [ ! -f profile/roms/ipl/saturn-bios.bin ]; then
  die "no BIOS yet. Put your own Saturn BIOS (US 1.01a if you can) in '$HERE/bios' and start again,
or run: ./setup.sh /path/to/bios.bin"
fi
echo "ok"

say "5/5 Settings"
if [ ! -f profile/Ymir.toml ]; then
  cat > profile/Ymir.toml <<'T'
ConfigVersion = 6

[General]
CheckForUpdates = false

[System]
AutoDetectRegion = true

[System.IPL]
Override = true
Path = "saturn-bios.bin"

[Cartridge]
Type = "DRAM"
AutoLoadGameCarts = false

[Cartridge.DRAM]
Capacity = "32Mbit"
T
fi
# Skip two one-time screens: Ymir's update question, and the Saturn's own language and clock setup (English).
mkdir -p profile/state/updates
[ -e profile/state/updates/.onboarded ] || : > profile/state/updates/.onboarded
[ -e profile/state/smpc-us_eu.bin ] ||
  printf '\001\000\000\000\000\000\000\000\001\000\000\000\000\000\000\000\000\000\120\003\045\055\000\000\000' > profile/state/smpc-us_eu.bin
chmod +x play.sh
apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
mkdir -p "$apps"
cat > "$apps/mvc-saturn.desktop" <<D
[Desktop Entry]
Type=Application
Name=MvC Saturn (test disc)
Exec="$HERE/play.sh"
Path=$HERE
Icon=applications-games
Categories=Game;Emulator;
D
echo "ok"
printf '\nReady. Start it with ./play.sh, or "MvC Saturn" in your application menu.\n'
