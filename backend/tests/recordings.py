"""Recordings built byte by byte, of a given length, in the containers that browsers record: Opus
in WebM and Ogg, and AAC in MP4. Their packets hold no real audio, since only their count and
their first bytes matter. `FIXTURES` holds real ones, made by Chromium's MediaRecorder from a
fake microphone, by Apple's AAC encoder (`afconvert`) and by ffmpeg, of three seconds each."""

import struct
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "recordings"

# An Opus packet of one 20 ms CELT frame: configuration 31, code 0.
OPUS_20_MS = bytes([31 << 3]) + bytes(20)
_OPUS_PACKET_SECONDS = 0.02
_UNKNOWN_SIZE = b"\x01\xff\xff\xff\xff\xff\xff\xff"
# AAC-LC at 48 kHz, mono: the AudioSpecificConfig of an MP4.
AAC_48_KHZ = bytes([0x11, 0x88])
_AAC_FRAME_SECONDS = 1024 / 48000


def _ebml(element: int, body: bytes) -> bytes:
    size = (1 << 56 | len(body)).to_bytes(8, "big")
    return element.to_bytes((element.bit_length() + 7) // 8, "big") + size + body


def _ebml_open(element: int) -> bytes:
    return element.to_bytes(4, "big") + _UNKNOWN_SIZE


def webm(
    seconds: float = 1.0,
    *,
    packet: bytes = OPUS_20_MS,
    packet_seconds: float = _OPUS_PACKET_SECONDS,
    codecs: tuple[bytes, ...] = (b"A_OPUS",),
    flags: int = 0x80,
    stated_seconds: float | None = None,
    size: int | None = None,
) -> bytes:
    """A WebM recording as a browser writes it, with a Segment and a Cluster of unknown size, of
    `packet` repeated for `seconds`. `stated_seconds` puts a Duration in its Info, `size` pads it
    to that many bytes."""
    header = _ebml(0x1A45DFA3, _ebml(0x4282, b"webm"))
    info = b""
    if stated_seconds is not None:
        info = _ebml(0x1549A966, _ebml(0x4489, struct.pack(">d", stated_seconds * 1000)))
    tracks = _ebml(
        0x1654AE6B,
        b"".join(
            _ebml(0xAE, _ebml(0xD7, bytes([number])) + _ebml(0x86, codec))
            for number, codec in enumerate(codecs, start=1)
        ),
    )
    block = _ebml(0xA3, b"\x81" + struct.pack(">h", 0) + bytes([flags]) + packet)
    count = round(seconds / packet_seconds)
    cluster = _ebml_open(0x1F43B675) + _ebml(0xE7, b"\x00") + block * count
    data = header + _ebml_open(0x18538067) + info + tracks + cluster
    if size is None:
        return data
    void = _ebml(0xEC, bytes(size - len(data) - 9))
    return header + _ebml_open(0x18538067) + info + tracks + void + cluster


def _ogg_page(serial: int, sequence: int, packets: list[bytes]) -> bytes:
    lacing = b""
    for packet in packets:
        lacing += b"\xff" * (len(packet) // 255) + bytes([len(packet) % 255])
    header = b"OggS\x00\x00" + struct.pack("<qIII", 0, serial, sequence, 0)
    return header + bytes([len(lacing)]) + lacing + b"".join(packets)


def ogg(
    seconds: float = 1.0,
    *,
    packet: bytes = OPUS_20_MS,
    head: bytes = b"OpusHead\x01\x01\x38\x01\x80\xbb\x00\x00\x00\x00\x00",
    serials: tuple[int, ...] = (1,),
) -> bytes:
    """An Ogg recording: the stream's header and tags, then 50 packets a page. With more than one
    serial, the audio pages take them in turn, from the second."""
    count = round(seconds / _OPUS_PACKET_SECONDS)
    pages = [_ogg_page(serials[0], 0, [head]), _ogg_page(serials[0], 1, [b"OpusTags" + bytes(8)])]
    for sequence, start in enumerate(range(0, count, 50), start=2):
        serial = serials[(sequence - 1) % len(serials)]
        pages.append(_ogg_page(serial, sequence, [packet] * min(50, count - start)))
    return b"".join(pages)


def box(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(body), kind) + body


def _descriptor(tag: int, body: bytes) -> bytes:
    return bytes([tag, len(body)]) + body


def _mp4a(audio_config: bytes, object_type: int) -> bytes:
    decoder = _descriptor(
        0x04, bytes([object_type, 0x15]) + bytes(11) + _descriptor(0x05, audio_config)
    )
    esds = box(b"esds", bytes(4) + _descriptor(0x03, b"\x00\x01\x00" + decoder))
    fields = struct.pack(">HHHHI", 1, 16, 0, 0, 48000 << 16)
    return box(b"mp4a", bytes(6) + struct.pack(">H", 1) + bytes(8) + fields + esds)


def mp4(
    seconds: float = 1.0,
    *,
    fragments: int = 0,
    entry: bytes | None = None,
    audio_config: bytes = AAC_48_KHZ,
    object_type: int = 0x40,
    tracks: int = 1,
    stated_seconds: float | None = None,
) -> bytes:
    """An MP4 recording of AAC at 48 kHz: the sample count in its sample table, or with
    `fragments`, in each fragment, as a recording written as it goes holds them. `entry`
    replaces its sample entry, and `stated_seconds` sets the duration of its header."""
    samples = round(seconds / _AAC_FRAME_SECONDS)
    sample_entry = entry if entry is not None else _mp4a(audio_config, object_type)
    stsd = box(b"stsd", bytes(4) + struct.pack(">I", 1) + sample_entry)
    table_samples = 0 if fragments else samples
    stsz = box(b"stsz", bytes(4) + struct.pack(">II", 0, table_samples) + bytes(4 * table_samples))
    stated = round((seconds if stated_seconds is None else stated_seconds) * 48000)
    mdhd = box(b"mdhd", bytes(4) + struct.pack(">IIII", 0, 0, 48000, stated) + bytes(4))
    minf = box(b"minf", box(b"stbl", stsd + stsz))
    trak = box(b"trak", box(b"mdia", mdhd + minf))
    moov = box(b"moov", box(b"mvhd", bytes(100)) + trak * tracks)
    data = box(b"ftyp", b"M4A \x00\x00\x00\x00isomM4A ") + moov
    for fragment in range(fragments):
        count = samples // fragments + (1 if fragment < samples % fragments else 0)
        trun = box(b"trun", bytes(4) + struct.pack(">I", count))
        traf = box(b"traf", box(b"tfhd", bytes(8)) + trun)
        data += box(b"moof", box(b"mfhd", bytes(8)) + traf) + box(b"mdat", bytes(8 * count))
    return data
