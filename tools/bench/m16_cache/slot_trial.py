"""Assemble the fixed Trial 4 fallback from local benchmark inputs, in memory."""
from hashlib import sha256
import struct

from compare import require

BASE = "ae238f2299684dc06510432fbaa7277759d9ac89dd9f25223b0d9f71e0193bdc"
STUB = "2bb1f0d31471629249feb53d6b2dc1441401f8dda8b848e4d06d23e60f9b290a"
HELPER = "acabe2f59ff57cfec84d2cb6b1752ad8c8b7962780e18c8a107e5fd0b04ae97b"
RESULT = "95d4b3eadb57b48c127dd13c9590827cffb078dc4c0d3c83ddbd50d0fc4fcf58"


def experiment(cart, stub, sections, symbols):
    """Use only the helper from the auxiliary link. Keep the original lookup path."""
    require(sha256(cart).hexdigest() == BASE, "Expected unmodified Trial 4 cartridge")
    require(sha256(stub).hexdigest() == STUB, "Unexpected slot_copy.s text")
    address, code = sections[".shadow"]
    require(address == symbols["_shadow"] == 0x0245DDC0 and len(code) == 536,
            "Unexpected fallback helper")
    origin, tele = sections[".tele"]
    tables = bytearray()
    for name in ("_sh_size", "_sh_base"):
        pointer = symbols[name]
        offset = pointer - origin
        require(0 <= offset <= len(tele) - 16, "Slot table outside auxiliary section")
        source = struct.pack(">I", pointer)
        require(code.count(source) == 1, "Missing or ambiguous slot table reference")
        code = code.replace(source, struct.pack(">I", address + len(code) + len(tables)))
        tables.extend(tele[offset:offset + 16])
    payload = code + tables
    require(sha256(payload).hexdigest() == HELPER, "Unexpected helper or slot layout")
    result = bytearray(cart)
    for start, old, new in (
        (0x5DDC0, bytes(568), payload),
        (0xD4150, bytes(112), stub[:112]),
        (0xD4676, bytes.fromhex("a0330009"), stub[0x526:0x52A]),
    ):
        end = start + len(old)
        require(result[start:end] == old and len(new) == len(old), "Bad insertion range")
        result[start:end] = new
    require(sha256(result).hexdigest() == RESULT, "Unexpected cartridge output")
    return bytes(result)
