"""Just enough of the protobuf wire format for Steam's Web API (ADR-0048).

Steam's service methods take and return protobuf (``input_protobuf_encoded``).
A message is kept as an ordered list of ``Field(number, wire_type, value)``,
so a field we don't know is carried back byte-for-byte when a message is
re-encoded -- essential for SetParentalSettings, which writes a child's whole
settings back. The same idea as ha-steam-parental's ``protobuf_mini.py``
(MIT), written from the wire-format spec rather than copied.

Wire types: 0 varint, 1 fixed64, 2 length-delimited (bytes, strings, nested
messages), 5 fixed32. Values are ints for 0/1/5 and bytes for 2.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

VARINT, FIXED64, LEN, FIXED32 = 0, 1, 2, 5


@dataclass
class Field:
    number: int
    wire_type: int
    value: int | bytes


def _varint(n: int) -> bytes:
    if n < 0:
        n += 1 << 64  # negative int32/int64: ten-byte two's complement
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated varint")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7


def decode(data: bytes) -> list[Field]:
    fields: list[Field] = []
    pos = 0
    while pos < len(data):
        key, pos = _read_varint(data, pos)
        number, wire_type = key >> 3, key & 7
        if wire_type == VARINT:
            value, pos = _read_varint(data, pos)
        elif wire_type == FIXED64:
            value = struct.unpack_from("<Q", data, pos)[0]
            pos += 8
        elif wire_type == FIXED32:
            value = struct.unpack_from("<I", data, pos)[0]
            pos += 4
        elif wire_type == LEN:
            length, pos = _read_varint(data, pos)
            value = bytes(data[pos:pos + length])
            if len(value) != length:
                raise ValueError("truncated field")
            pos += length
        else:
            raise ValueError(f"unsupported wire type {wire_type}")
        fields.append(Field(number, wire_type, value))
    return fields


def encode(fields: list[Field]) -> bytes:
    out = bytearray()
    for f in fields:
        out += _varint((f.number << 3) | f.wire_type)
        if f.wire_type == VARINT:
            out += _varint(int(f.value))
        elif f.wire_type == FIXED64:
            out += struct.pack("<Q", int(f.value))
        elif f.wire_type == FIXED32:
            out += struct.pack("<I", int(f.value))
        elif f.wire_type == LEN:
            value = f.value.encode("utf-8") if isinstance(f.value, str) else bytes(f.value)
            out += _varint(len(value)) + value
        else:
            raise ValueError(f"unsupported wire type {f.wire_type}")
    return bytes(out)


# ── small helpers ──


def first(fields: list[Field], number: int) -> Field | None:
    return next((f for f in fields if f.number == number), None)


def get_int(fields: list[Field], number: int, default: int | None = None) -> int | None:
    f = first(fields, number)
    return default if f is None else int(f.value)


def get_bytes(fields: list[Field], number: int) -> bytes | None:
    f = first(fields, number)
    return None if f is None else bytes(f.value)


def get_str(fields: list[Field], number: int) -> str | None:
    raw = get_bytes(fields, number)
    return None if raw is None else raw.decode("utf-8", errors="replace")


def get_message(fields: list[Field], number: int) -> list[Field] | None:
    raw = get_bytes(fields, number)
    return None if raw is None else decode(raw)


def get_repeated_messages(fields: list[Field], number: int) -> list[list[Field]]:
    return [decode(bytes(f.value)) for f in fields if f.number == number]


def replace(fields: list[Field], number: int, new: list[Field]) -> list[Field]:
    """Every occurrence of `number` replaced by `new`, at the first one's position
    (appended if absent); every other field untouched, in order."""
    out: list[Field] = []
    placed = False
    for f in fields:
        if f.number == number:
            if not placed:
                out.extend(new)
                placed = True
        else:
            out.append(f)
    if not placed:
        out.extend(new)
    return out


def varint(number: int, value: int) -> Field:
    return Field(number, VARINT, value)


def fixed64(number: int, value: int) -> Field:
    return Field(number, FIXED64, value)


def string(number: int, value: str | bytes) -> Field:
    return Field(number, LEN, value.encode("utf-8") if isinstance(value, str) else value)


def message(number: int, fields: list[Field]) -> Field:
    return Field(number, LEN, encode(fields))
