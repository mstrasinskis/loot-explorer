"""The length of a recording, counted from its audio packets rather than read from its headers:
a header can say anything, and the provider transcribes, and bills, every packet that a decoder
finds. Opus in WebM and Ogg, and AAC in MP4, are the codecs that browsers record speech in."""

import struct
from collections.abc import Iterator

# The length of an Opus frame by the configuration in a packet's first byte (RFC 6716, 3.1), in
# ticks of 2.5 ms, the shortest frame, so that the packets of a minute add up exactly.
_OPUS_TICKS_PER_SECOND = 400
_SILK_TICKS = (4, 8, 16, 24)
_HYBRID_TICKS = (4, 8)
_CELT_TICKS = (1, 2, 4, 8)
# What a decoder plays for an empty packet: the usual frame of 20 ms, filled in.
_EMPTY_PACKET_TICKS = 8

_EBML_SEGMENT = 0x18538067
_EBML_CLUSTER = 0x1F43B675
_EBML_BLOCK_GROUP = 0xA0
_EBML_TRACKS = 0x1654AE6B
_EBML_TRACK_ENTRY = 0xAE
_EBML_CODEC_ID = 0x86
_EBML_SIMPLE_BLOCK = 0xA3
_EBML_BLOCK = 0xA1
# The elements whose children follow in the stream, read whatever their size, which a recording
# that the browser writes as it goes leaves unknown.
_EBML_OPEN = {_EBML_SEGMENT, _EBML_CLUSTER, _EBML_BLOCK_GROUP}

_OGG_HEAD_BYTES = len(b"OpusHead")

_MP4_CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"moof", b"traf", b"wave"}
# Real files nest five boxes deep; a deeper one is built to exhaust the parser.
_MP4_MAX_DEPTH = 8
# The bytes that QuickTime's versions of an audio sample entry add before its children
_MP4A_EXTENSIONS = {0: 0, 1: 16, 2: 36}
# The object types of AAC in an MP4 decoder configuration: MPEG-4 audio and MPEG-2 AAC.
_AAC_OBJECT_TYPES = {0x40, 0x66, 0x67, 0x68}
# The samples of an AAC frame. Low-delay variants have fewer, so the count errs on the long side.
_AAC_FRAME_SAMPLES = 1024
_AAC_RATES = (
    96000,
    88200,
    64000,
    48000,
    44100,
    32000,
    24000,
    22050,
    16000,
    12000,
    11025,
    8000,
    7350,
)


class _Unreadable(Exception):
    """The recording is not one whose audio can be counted."""


def audio_seconds(data: bytes, audio_format: str) -> float | None:
    """The seconds of audio in the recording, or None when they cannot be counted: a codec other
    than Opus in WebM and Ogg or AAC in MP4, more than one track, packets laced together, or a
    damaged file."""
    counters = {"webm": _webm_seconds, "ogg": _ogg_seconds, "m4a": _mp4_seconds}
    try:
        return counters[audio_format](data)
    except (_Unreadable, IndexError, struct.error):
        return None


def _opus_packet_ticks(packet: bytes) -> int:
    if not packet:
        return _EMPTY_PACKET_TICKS
    config = packet[0] >> 3
    if config < 12:
        frame = _SILK_TICKS[config & 3]
    elif config < 16:
        frame = _HYBRID_TICKS[config & 1]
    else:
        frame = _CELT_TICKS[config & 3]
    code = packet[0] & 3
    frames = 1 if code == 0 else 2 if code < 3 else packet[1] & 0x3F
    return frames * frame


def _ebml_id(data: bytes, pos: int) -> tuple[int, int]:
    length = 9 - data[pos].bit_length()
    if length > 4:
        raise _Unreadable
    end = pos + length
    if end > len(data):
        raise _Unreadable
    return int.from_bytes(data[pos:end], "big"), end


def _ebml_size(data: bytes, pos: int) -> tuple[int | None, int]:
    """A size-coded integer, None for the size that means unknown."""
    length = 9 - data[pos].bit_length()
    if length > 8:
        raise _Unreadable
    end = pos + length
    if end > len(data):
        raise _Unreadable
    value = data[pos] & (0xFF >> length)
    for byte in data[pos + 1 : end]:
        value = (value << 8) | byte
    return (None if value == (1 << (7 * length)) - 1 else value), end


def _ebml_children(data: bytes) -> Iterator[tuple[int, bytes]]:
    pos = 0
    while pos < len(data):
        element, pos = _ebml_id(data, pos)
        size, pos = _ebml_size(data, pos)
        if size is None or pos + size > len(data):
            raise _Unreadable
        yield element, data[pos : pos + size]
        pos += size


def _webm_seconds(data: bytes) -> float:
    codecs: list[bytes] = []
    ticks = 0
    pos = 0
    while pos < len(data):
        element, pos = _ebml_id(data, pos)
        size, pos = _ebml_size(data, pos)
        if element in _EBML_OPEN:
            continue
        if size is None:
            raise _Unreadable
        # A last element cut short holds nothing that a decoder plays.
        if pos + size > len(data):
            break
        body = data[pos : pos + size]
        pos += size
        if element == _EBML_TRACKS:
            codecs += [
                dict(_ebml_children(entry)).get(_EBML_CODEC_ID, b"")
                for kind, entry in _ebml_children(body)
                if kind == _EBML_TRACK_ENTRY
            ]
        elif element in (_EBML_SIMPLE_BLOCK, _EBML_BLOCK):
            _track, start = _ebml_size(body, 0)
            # Laced blocks hold several packets, which no browser writes.
            if body[start + 2] & 0x06:
                raise _Unreadable
            ticks += _opus_packet_ticks(body[start + 3 :])
    if codecs != [b"A_OPUS"]:
        raise _Unreadable
    return ticks / _OPUS_TICKS_PER_SECOND


def _ogg_seconds(data: bytes) -> float:
    serial: int | None = None
    packets = 0
    # The first bytes of the packet being read, all that its count needs: a packet can run over
    # many segments, and joining them whole would take time quadratic in its length.
    head = b""
    ticks = 0
    pos = 0
    while pos < len(data):
        if data[pos : pos + 4] != b"OggS":
            raise _Unreadable
        (page_serial,) = struct.unpack_from("<I", data, pos + 14)
        if serial is None:
            serial = page_serial
        elif page_serial != serial:
            raise _Unreadable
        count = data[pos + 26]
        lacing = data[pos + 27 : pos + 27 + count]
        if len(lacing) < count:
            raise _Unreadable
        pos += 27 + count
        for value in lacing:
            if len(head) < _OGG_HEAD_BYTES:
                head += data[pos : pos + min(value, _OGG_HEAD_BYTES - len(head))]
            pos += value
            # A packet goes on in the next segment after a full one.
            if value == 255:
                continue
            if packets == 0 and not head.startswith(b"OpusHead"):
                raise _Unreadable
            # The first two packets are the stream's header and tags.
            if packets >= 2:
                ticks += _opus_packet_ticks(head)
            packets += 1
            head = b""
    return ticks / _OPUS_TICKS_PER_SECOND


def _mp4_boxes(data: bytes, start: int, end: int) -> Iterator[tuple[bytes, int, int]]:
    """Each box between `start` and `end`: its type, and where its body starts and ends."""
    pos = start
    while pos < end:
        size, kind = struct.unpack_from(">I4s", data, pos)
        header = 8
        if size == 1:
            (size,) = struct.unpack_from(">Q", data, pos + 8)
            header = 16
        elif size == 0:
            size = end - pos
        if size < header or pos + size > end:
            raise _Unreadable
        yield kind, pos + header, pos + size
        pos += size


def _descriptor(data: bytes, pos: int, tag: int) -> tuple[int, int]:
    """Where the body of the MPEG-4 descriptor at `pos` starts and ends."""
    if data[pos] != tag:
        raise _Unreadable
    size = 0
    pos += 1
    for _ in range(4):
        byte = data[pos]
        pos += 1
        size = (size << 7) | (byte & 0x7F)
        if not byte & 0x80:
            break
    return pos, pos + size


def _aac_rate(data: bytes, start: int, end: int) -> int:
    """The sampling rate in an `esds` box, the one that the decoder plays the frames at."""
    pos, _ = _descriptor(data, start + 4, 0x03)
    flags = data[pos + 2]
    pos += 3
    if flags & 0x80:
        pos += 2
    if flags & 0x40:
        pos += 1 + data[pos]
    if flags & 0x20:
        pos += 2
    pos, _ = _descriptor(data, pos, 0x04)
    if data[pos] not in _AAC_OBJECT_TYPES:
        raise _Unreadable
    pos, config_end = _descriptor(data, pos + 13, 0x05)
    if config_end > end:
        raise _Unreadable
    width = 40
    bits = int.from_bytes(data[pos:config_end][:5].ljust(width // 8, b"\0"), "big")
    # The audio object type takes 5 bits, or 11 when its first 5 are all ones.
    shift = 11 if bits >> (width - 5) == 31 else 5
    index = (bits >> (width - shift - 4)) & 0xF
    if index == 0xF:
        return (bits >> (width - shift - 28)) & 0xFFFFFF
    if index >= len(_AAC_RATES):
        raise _Unreadable
    return _AAC_RATES[index]


def _mp4_rates(data: bytes, start: int, end: int) -> list[int]:
    """The rate of each sample entry in an `stsd` box, which must all be AAC."""
    rates = []
    for kind, body, stop in _mp4_boxes(data, start + 8, end):
        if kind != b"mp4a":
            raise _Unreadable
        # The children follow the entry's fields, which QuickTime's versions 1 and 2 extend.
        (version,) = struct.unpack_from(">H", data, body + 8)
        if version not in _MP4A_EXTENSIONS:
            raise _Unreadable
        children = body + 28 + _MP4A_EXTENSIONS[version]
        rates += _esds_rates(data, children, stop, 0)
    return rates


def _esds_rates(data: bytes, start: int, end: int, depth: int) -> list[int]:
    if depth > 1:
        raise _Unreadable
    rates = []
    for kind, body, stop in _mp4_boxes(data, start, end):
        if kind == b"esds":
            rates.append(_aac_rate(data, body, stop))
        elif kind == b"wave":
            rates += _esds_rates(data, body, stop, depth + 1)
    return rates


def _mp4_seconds(data: bytes) -> float:
    rates: list[int] = []
    tracks = 0
    samples = 0

    def walk(start: int, end: int, depth: int) -> None:
        nonlocal tracks, samples
        if depth > _MP4_MAX_DEPTH:
            raise _Unreadable
        for kind, body, stop in _mp4_boxes(data, start, end):
            if kind == b"trak":
                tracks += 1
            if kind in _MP4_CONTAINERS:
                walk(body, stop, depth + 1)
            elif kind == b"stsd":
                rates.extend(_mp4_rates(data, body, stop))
            # The sample counts of a whole file, and of each fragment of a fragmented one
            elif kind in (b"stsz", b"stz2"):
                samples += struct.unpack_from(">I", data, body + 8)[0]
            elif kind == b"trun":
                samples += struct.unpack_from(">I", data, body + 4)[0]

    walk(0, len(data), 0)
    if tracks != 1 or len(rates) != 1 or rates[0] == 0:
        raise _Unreadable
    return samples * _AAC_FRAME_SAMPLES / rates[0]
