"""The length of a recording, counted from its audio packets: real recordings of a browser and of
encoders, the containers' variants, headers that state another length, and the files whose audio
cannot be counted."""

import struct

import pytest

from app.transcription.duration import audio_seconds
from app.transcription.service import detect_audio_format
from tests.recordings import FIXTURES, box, mp4, ogg, webm


@pytest.mark.parametrize(
    ("name", "probed_seconds"),
    [
        ("chrome.webm", 2.94),
        ("chrome.mp4", 2.984),
        ("apple.m4a", 3.136),
        ("fragmented.mp4", 3.023),
        ("opus.ogg", 3.006),
    ],
)
def test_real_recordings_count_about_what_ffprobe_says(name: str, probed_seconds: float) -> None:
    data = (FIXTURES / name).read_bytes()
    seconds = audio_seconds(data, detect_audio_format(data) or "")

    # A little more, never less: a packet counts whole, the encoder's delay with it.
    assert seconds is not None
    assert probed_seconds <= seconds < probed_seconds + 0.1


@pytest.mark.parametrize(
    ("data", "audio_format"),
    [
        (webm(70), "webm"),
        (ogg(70), "ogg"),
        (mp4(70), "m4a"),
        (mp4(70, fragments=7), "m4a"),
        # The length that a header states is not what a decoder plays.
        (webm(70, stated_seconds=10), "webm"),
        (mp4(70, stated_seconds=10), "m4a"),
    ],
    ids=["webm", "ogg", "mp4", "fragmented_mp4", "webm_stating_less", "mp4_stating_less"],
)
def test_each_container_counts_the_packets_it_holds(data: bytes, audio_format: str) -> None:
    assert audio_seconds(data, audio_format) == pytest.approx(70, abs=0.01)


@pytest.mark.parametrize(
    ("packet", "packet_seconds"),
    [
        (bytes([3 << 3]) + bytes(20), 0.06),
        (bytes([13 << 3]) + bytes(20), 0.02),
        (bytes([16 << 3]) + bytes(20), 0.0025),
        (bytes([31 << 3 | 1]) + bytes(20), 0.04),
        (bytes([31 << 3 | 3, 6]) + bytes(20), 0.12),
        (b"", 0.02),
    ],
    ids=["silk_60_ms", "hybrid_20_ms", "celt_2_5_ms", "two_frames", "six_frames", "empty"],
)
def test_an_opus_packet_lasts_what_its_first_bytes_say(
    packet: bytes, packet_seconds: float
) -> None:
    data = webm(12, packet=packet, packet_seconds=packet_seconds)

    assert audio_seconds(data, "webm") == 12


def test_a_recording_cut_short_counts_what_it_holds() -> None:
    assert audio_seconds(webm(1)[:-5], "webm") == pytest.approx(0.98)


def nested_moov(depth: int) -> bytes:
    data = b""
    for _ in range(depth):
        data = box(b"moov", data)
    return data


@pytest.mark.parametrize(
    ("data", "audio_format"),
    [
        (webm(codecs=(b"A_VORBIS",)), "webm"),
        (webm(codecs=(b"A_OPUS", b"A_OPUS")), "webm"),
        (webm(codecs=()), "webm"),
        (webm(flags=0x82), "webm"),
        (b"\x1a\x45\xdf\xa3" + bytes(24), "webm"),
        (ogg(head=b"\x01vorbis" + bytes(22)), "ogg"),
        (ogg(serials=(1, 2)), "ogg"),
        (ogg() + b"trailing bytes", "ogg"),
        (mp4(tracks=2), "m4a"),
        (mp4(object_type=0x6B), "m4a"),
        (mp4(entry=box(b"Opus", bytes(28))), "m4a"),
        (mp4(audio_config=bytes([0x16, 0x88])), "m4a"),
        (mp4()[:-10], "m4a"),
        (nested_moov(100), "m4a"),
        (struct.pack(">I4s", 7, b"ftyp"), "m4a"),
    ],
    ids=[
        "vorbis_in_webm",
        "two_tracks_in_webm",
        "no_track_in_webm",
        "laced_blocks",
        "a_webm_header_and_zeros",
        "vorbis_in_ogg",
        "two_streams_in_ogg",
        "bytes_after_the_last_page",
        "two_tracks_in_mp4",
        "mp3_in_mp4",
        "opus_in_mp4",
        "a_reserved_aac_rate",
        "mp4_cut_short",
        "boxes_nested_too_deep",
        "a_box_smaller_than_its_header",
    ],
)
def test_audio_that_cannot_be_counted_has_no_length(data: bytes, audio_format: str) -> None:
    assert audio_seconds(data, audio_format) is None
