import pytest

from rle import rle_decode, rle_encode


def test_round_trip_and_empty():
    assert rle_encode(b"") == b""
    assert rle_decode(b"") == b""
    payload = b"\x01\x01\x02\x02\x02\x03"
    assert rle_decode(rle_encode(payload)) == payload


def test_splits_runs_longer_than_255():
    encoded = rle_encode(b"\x07" * 256)
    assert encoded == bytes([255, 0x07, 1, 0x07])
    assert rle_decode(encoded) == b"\x07" * 256


def test_decode_rejects_a_truncated_or_empty_run():
    with pytest.raises(ValueError):
        rle_decode(b"\x01")
    with pytest.raises(ValueError):
        rle_decode(b"\x00\x01")
