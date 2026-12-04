"""Larger array slices come back zstd-compressed and are handed to the browser plain."""

import zstandard

from tegel.xfm.library.server import _plain_array


def test_a_zstd_array_body_is_returned_as_raw_bytes() -> None:
    raw = bytes(range(32))
    packed = zstandard.ZstdCompressor().compress(raw)
    assert packed.startswith(b"\x28\xb5\x2f\xfd")
    assert _plain_array(packed) == raw
    assert _plain_array(raw) == raw
