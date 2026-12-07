import io

import pytest
from PIL import Image

from app.services.content.media_upload import MAX_FILES, prepare_uploads
from app.services.errors import ValidationError

_LIMIT = 1024 * 1024


def _image(fmt: str, size: int = 8) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (size, size), "white").save(buffer, format=fmt)
    return buffer.getvalue()


def test_png_jpeg_and_webp_are_accepted_in_order() -> None:
    """The type comes from the bytes and the order of the files is kept."""
    files = [_image("WEBP"), _image("PNG"), _image("JPEG")]

    result = prepare_uploads(files, _LIMIT)

    assert [(u.mime, u.suffix) for u in result] == [
        ("image/webp", ".webp"),
        ("image/png", ".png"),
        ("image/jpeg", ".jpg"),
    ]
    assert [u.data for u in result] == files


@pytest.mark.parametrize(
    "files",
    [
        [],
        [b"not an image"],
        [_image("GIF")],
        [_image("PNG"), b"%PDF-1.4 fake"],
    ],
)
def test_empty_non_image_and_other_formats_are_refused(files: list[bytes]) -> None:
    """Anything but PNG, JPEG and WEBP is a validation error."""
    with pytest.raises(ValidationError):
        prepare_uploads(files, _LIMIT)


def test_more_than_the_maximum_number_of_files_is_refused() -> None:
    """Five files pass, the sixth does not."""
    one = _image("PNG")

    assert len(prepare_uploads([one] * MAX_FILES, _LIMIT)) == MAX_FILES
    with pytest.raises(ValidationError):
        prepare_uploads([one] * (MAX_FILES + 1), _LIMIT)


def test_a_file_over_the_size_limit_is_refused() -> None:
    """Size is checked per file against the limit."""
    big = _image("PNG", size=200)

    with pytest.raises(ValidationError):
        prepare_uploads([big], len(big) - 1)
    assert prepare_uploads([big], len(big))[0].data == big


def test_a_multi_frame_phone_jpeg_is_accepted_as_jpeg() -> None:
    """Pillow reports camera JPEGs with several frames as MPO."""
    buffer = io.BytesIO()
    first = Image.new("RGB", (8, 8), "white")
    first.save(
        buffer, format="MPO", save_all=True, append_images=[Image.new("RGB", (8, 8))]
    )

    result = prepare_uploads([buffer.getvalue()], _LIMIT)

    assert (result[0].mime, result[0].suffix) == ("image/jpeg", ".jpg")

