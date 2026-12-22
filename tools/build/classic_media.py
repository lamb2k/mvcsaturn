"""Reproduce the private Classic title text and sound-disc references."""
import hashlib
import os
from pathlib import Path

PROGRAM = "cde5d760300640935e51bd4cc1e458b6301a3075215b38f40e4066c482ac8d2f"
FREE_PLAY_EE = "2402f9517281d5b4616f7e4b9970bca39a79e2747e0f1fe85cf0a7a3e0bb1723"
# Frozen candidate, tracks 02..67 in order, one "<bytes> <sha256>\n" per track.
AUDIO = "8e73353c51c0c454dc2a8c0c653894d10930758b8748a3001f294f2b11062465"


def prompt(program, eeprom):
    """Change the data view before pagination. Leave the opcode view alone."""
    if hashlib.sha256(program).hexdigest() != PROGRAM:
        raise ValueError("Classic prompt requires the checked mvscur1 program")
    if hashlib.sha256(eeprom).hexdigest() != FREE_PLAY_EE:
        raise ValueError("Classic prompt requires the free-play EEPROM")
    pos = 0x5521
    if program[pos:pos + 12] != b" FREE PLAY@ ":
        raise ValueError("unexpected Classic prompt")
    return program[:pos] + b"PRESS START@" + program[pos + 12:]


def audio_paths(music, work):
    """Use a same-drive track set. Ymir joins each name to the CUE directory."""
    music = music.resolve(strict=True)
    work = work.resolve(strict=True)
    tracks = [music / f"t{i:02d}.raw" for i in range(2, 68)]
    if {p.name for p in music.glob("t*.raw")} != {p.name for p in tracks}:
        raise ValueError("expected exactly Classic t02.raw through t67.raw")
    names = []
    fingerprint = hashlib.sha256()
    for track in tracks:
        try:
            name = Path(os.path.relpath(track, work))
        except ValueError as exc:
            raise ValueError("set SNDMUSIC on the same drive as Classic scratch") from exc
        if (name.is_absolute() or any(c in str(name) for c in '"\r\n')
                or not track.is_file() or not (work / name).samefile(track)):
            raise ValueError(f"unusable Classic CUE track {track.name}")
        with track.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        fingerprint.update(f"{track.stat().st_size} {digest}\n".encode("ascii"))
        names.append(name)
    if fingerprint.hexdigest() != AUDIO:
        raise ValueError("Classic audio differs from the frozen tracks")
    return names
