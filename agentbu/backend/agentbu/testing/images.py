"""Generated test images (with EXIF/GPS) for the photo tests."""
from __future__ import annotations

from io import BytesIO

from PIL import Image


def make_image(fmt: str = "JPEG", size: tuple[int, int] = (64, 48), exif: bool = True, color=(200, 80, 40)) -> bytes:
    """A small image; JPEG and WebP carry EXIF with a GPS block when ``exif`` is true."""
    image = Image.new("RGB", size, color)
    out = BytesIO()
    kwargs = {}
    if exif and fmt in ("JPEG", "WEBP", "PNG"):
        tags = Image.Exif()
        tags[0x010F] = "FakeCameraMaker"  # Make
        tags[0x0112] = 6  # Orientation: rotate 90
        gps = tags.get_ifd(0x8825)
        gps[1] = "N"
        gps[2] = (37.0, 46.0, 30.0)
        gps[3] = "W"
        gps[4] = (122.0, 25.0, 10.0)
        tags[0x8825] = gps
        kwargs["exif"] = tags
    image.save(out, format=fmt, **kwargs)
    return out.getvalue()
