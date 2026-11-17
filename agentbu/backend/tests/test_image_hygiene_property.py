"""Construction Property K6: image hygiene (no database, no network).

For generated JPEG, PNG and WebP images carrying EXIF with GPS, truncated files, random bytes and oversized
dimensions, ``sanitize_photo`` either raises ``InvalidPhotoError`` or returns a JPEG with no EXIF segment, no
GPS tag, no comment and at most 2,048 pixels on the long edge.
"""
from __future__ import annotations

from io import BytesIO

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from agentbu.testing.images import make_image
from PIL import Image

from agentbu.media.images import MAX_LONG_EDGE, InvalidPhotoError, sanitize_photo

MAX_PIXELS = 4_000_000


def _segments(jpeg: bytes) -> list[int]:
    """The marker bytes of the JPEG segments before the image data starts."""
    assert jpeg[:2] == b"\xff\xd8"
    markers, i = [], 2
    while i + 4 <= len(jpeg):
        assert jpeg[i] == 0xFF
        marker = jpeg[i + 1]
        markers.append(marker)
        if marker == 0xDA:  # start of scan: the rest is image data
            break
        i += 2 + int.from_bytes(jpeg[i + 2 : i + 4], "big")
    return markers


def assert_clean(jpeg: bytes) -> None:
    assert jpeg[:3] == b"\xff\xd8\xff"
    markers = _segments(jpeg)
    assert 0xE1 not in markers  # APP1: EXIF and XMP
    assert 0xFE not in markers  # COM: comment
    assert not any(0xE2 <= m <= 0xEF for m in markers)  # APP2 (ICC) and the other application segments
    assert b"Exif" not in jpeg and b"GPS" not in jpeg and b"FakeCameraMaker" not in jpeg
    with Image.open(BytesIO(jpeg)) as image:
        assert image.format == "JPEG"
        assert len(image.getexif()) == 0
        assert max(image.size) <= MAX_LONG_EDGE


@st.composite
def _image_bytes(draw):
    fmt = draw(st.sampled_from(["JPEG", "PNG", "WEBP"]))
    size = (draw(st.integers(1, 300)), draw(st.integers(1, 300)))
    return make_image(fmt, size=size, exif=draw(st.booleans()), color=draw(st.tuples(*[st.integers(0, 255)] * 3)))


# Feature: construction, Property K6
@settings(max_examples=60, deadline=None)
@given(raw=_image_bytes())
def test_k6_valid_images_come_out_clean(raw):
    result = sanitize_photo(raw, max_pixels=MAX_PIXELS)
    assert_clean(result.jpeg)
    assert (result.width, result.height) == Image.open(BytesIO(result.jpeg)).size


# Feature: construction, Property K6
@settings(max_examples=60, deadline=None)
@given(raw=_image_bytes(), cut=st.floats(0.0, 0.99))
def test_k6_truncated_files_are_refused_or_clean(raw, cut):
    try:
        result = sanitize_photo(raw[: int(len(raw) * cut)], max_pixels=MAX_PIXELS)
    except InvalidPhotoError:
        return
    assert_clean(result.jpeg)


# Feature: construction, Property K6
@settings(max_examples=100, deadline=None)
@given(raw=st.binary(max_size=2000))
def test_k6_random_bytes_are_refused(raw):
    with pytest.raises(InvalidPhotoError):
        sanitize_photo(raw, max_pixels=MAX_PIXELS)


# Feature: construction, Property K6
@settings(max_examples=30, deadline=None)
@given(
    fmt=st.sampled_from(["JPEG", "PNG", "WEBP"]),
    width=st.integers(2049, 6000),
    height=st.integers(1, 40),
    flip=st.booleans(),
)
def test_k6_long_images_are_downscaled_to_the_cap(fmt, width, height, flip):
    size = (height, width) if flip else (width, height)
    result = sanitize_photo(make_image(fmt, size=size), max_pixels=MAX_PIXELS)
    assert_clean(result.jpeg)
    assert max(result.width, result.height) == MAX_LONG_EDGE


# Feature: construction, Property K6
@settings(max_examples=20, deadline=None)
@given(fmt=st.sampled_from(["JPEG", "PNG", "WEBP"]), side=st.integers(40, 120))
def test_k6_more_pixels_than_the_cap_are_refused(fmt, side):
    raw = make_image(fmt, size=(side, side))
    with pytest.raises(InvalidPhotoError):
        sanitize_photo(raw, max_pixels=side * side - 1)
    assert_clean(sanitize_photo(raw, max_pixels=side * side).jpeg)


def test_orientation_is_applied_then_dropped():
    # make_image sets Orientation=6 (rotate): a 64x48 source comes out upright at 48x64.
    result = sanitize_photo(make_image("JPEG", size=(64, 48)))
    assert (result.width, result.height) == (48, 64)
    assert_clean(result.jpeg)


def test_transparency_is_flattened_onto_white():
    image = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    out = BytesIO()
    image.save(out, format="PNG")
    result = sanitize_photo(out.getvalue())
    pixel = Image.open(BytesIO(result.jpeg)).convert("RGB").getpixel((5, 5))
    assert min(pixel) >= 250


def test_a_text_file_with_an_image_name_is_refused_whatever_it_claims():
    with pytest.raises(InvalidPhotoError):
        sanitize_photo(b"<html>photo.jpg</html>")
    with pytest.raises(InvalidPhotoError):
        sanitize_photo(b"")


def test_a_format_outside_the_list_is_refused():
    out = BytesIO()
    Image.new("RGB", (8, 8)).save(out, format="GIF")
    with pytest.raises(InvalidPhotoError):
        sanitize_photo(out.getvalue())
