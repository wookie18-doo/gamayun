import io

from PIL import Image, ImageOps

MAX_SIDE = 2000
QUALITY = 85


def compress_photo(data: bytes, max_side: int = MAX_SIDE) -> bytes:
    """
    Shrink a photo and turn it upright, as JPEG.

    :param data: image bytes in any format Pillow reads.
    :param max_side: longest side after shrinking.
    :return: JPEG bytes.
    """
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    image.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=QUALITY, optimize=True)
    return buffer.getvalue()
