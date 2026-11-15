"""``sanitize_photo``: decode, validate, orient, strip and re-encode an uploaded image.

The output is a fresh JPEG encoding of the pixels only. No EXIF, GPS, ICC profile or comment can survive,
because nothing from the input container is copied. The declared content type and file name are never read:
the bytes decide.

Bombs: ``Image.MAX_IMAGE_PIXELS`` is set to the configured cap and Pillow's decompression-bomb warning is
turned into an error, so an oversized image raises before it allocates memory.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = ["JPEG", "PNG", "WEBP"]
MAX_LONG_EDGE = 2048
JPEG_QUALITY = 85
DEFAULT_MAX_PIXELS = 40_000_000
INVALID_PHOTO_MESSAGE = "That file is not a photo we can read. Use a JPEG, PNG or WebP image."


class InvalidPhotoError(ValueError):
    """The bytes are not a decodable JPEG, PNG or WebP within the size limits (maps to 422 ``photo_invalid``)."""

    def __init__(self, message: str = INVALID_PHOTO_MESSAGE) -> None:
        super().__init__(message)


@dataclass(frozen=True)
class SanitizedPhoto:
    jpeg: bytes
    width: int
    height: int


def sanitize_photo(raw: bytes, *, max_pixels: int = DEFAULT_MAX_PIXELS) -> SanitizedPhoto:
    """Return the photo as a metadata-free JPEG of at most ``MAX_LONG_EDGE`` pixels on the long edge."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # a decompression-bomb warning becomes an exception
            previous = Image.MAX_IMAGE_PIXELS
            Image.MAX_IMAGE_PIXELS = max_pixels
            try:
                with Image.open(BytesIO(raw), formats=ALLOWED_FORMATS) as opened:
                    width, height = opened.size
                    if width < 1 or height < 1 or width * height > max_pixels:
                        raise InvalidPhotoError()
                    opened.load()
                    image = ImageOps.exif_transpose(opened)
                    image = _flatten_to_rgb(image)
            finally:
                Image.MAX_IMAGE_PIXELS = previous
        image.thumbnail((MAX_LONG_EDGE, MAX_LONG_EDGE), Image.Resampling.LANCZOS)
        out = BytesIO()
        # No ``exif``, ``icc_profile`` or ``comment`` argument: the output holds pixels only.
        image.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    except InvalidPhotoError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        EOFError,
        MemoryError,
        OverflowError,
        Warning,
    ):
        # Includes Image.DecompressionBombError (an Exception) and the bomb warning turned into an error.
        raise InvalidPhotoError() from None
    except Exception as exc:  # Pillow plugins raise assorted types on corrupt data
        if type(exc).__module__.startswith("PIL"):
            raise InvalidPhotoError() from None
        raise
    return SanitizedPhoto(jpeg=out.getvalue(), width=image.width, height=image.height)


def _flatten_to_rgb(image: Image.Image) -> Image.Image:
    """RGB pixels only; transparency is flattened onto white."""
    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


__all__ = ["InvalidPhotoError", "MAX_LONG_EDGE", "SanitizedPhoto", "sanitize_photo"]
