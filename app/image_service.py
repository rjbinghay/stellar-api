from io import BytesIO

from PIL import Image, UnidentifiedImageError

ALLOWED_AVATAR_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_AVATAR_UPLOAD_BYTES = 512 * 1024


def resize_image_half(image_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    if mime_type not in ALLOWED_AVATAR_MIME_TYPES:
        raise ValueError("Avatar must be a JPG, PNG, or WebP image")

    if len(image_bytes) > MAX_AVATAR_UPLOAD_BYTES:
        raise ValueError("Avatar image must be 512KB or smaller")

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image = image.convert("RGB")
            width, height = image.size
            resized_size = (max(1, width // 2), max(1, height // 2))
            resized = image.resize(resized_size, Image.Resampling.LANCZOS)

            output = BytesIO()
            resized.save(output, format="JPEG", quality=85, optimize=True)
            return output.getvalue(), "image/jpeg"
    except UnidentifiedImageError as exc:
        raise ValueError("Avatar must be a valid image file") from exc
