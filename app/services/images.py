"""Image validation, normalization, private storage, and blurred public copy generation."""

from __future__ import annotations

import io
import logging
import os
import uuid
from pathlib import Path

from PIL import (
    Image,
    ImageDraw,
    ImageFilter,
    ImageFont,
    ImageOps,
    UnidentifiedImageError,
)

from app.config import settings

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_IMAGE_DIMENSION = 1024
JPEG_QUALITY = 80
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
BLUR_RADIUS = 24
WATERMARK_TEXT = "Verify to view"


def _resolve_media_dirs() -> tuple[Path, Path]:
    """Resolve private and public media directories, respecting test overrides."""
    media_root = Path(settings.MEDIA_DIR)
    env_upload = os.environ.get("UPLOAD_DIR", "").strip()
    env_public = os.environ.get("PUBLIC_MEDIA_DIR", "").strip()

    private_dir = Path(env_upload) if env_upload else media_root / "private"
    public_dir = Path(env_public) if env_public else media_root / "public"

    private_dir.mkdir(parents=True, exist_ok=True)
    public_dir.mkdir(parents=True, exist_ok=True)
    return private_dir, public_dir


def _to_white_backed_rgb(image: Image.Image) -> Image.Image:
    """Convert any image mode (including transparent PNG/WEBP) to white-backed RGB."""
    if image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    ):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[3])
        return background
    return image.convert("RGB")


def _load_and_normalize_image(image_bytes: bytes) -> Image.Image:
    """Validate format/size and return an EXIF-oriented RGB image capped at 1024px."""
    if not image_bytes:
        raise ValueError("Uploaded image file is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds maximum allowed size of 8 MB.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValueError(
                    f"Unsupported image format {fmt!r}. Allowed formats: JPEG, PNG, WEBP."
                )
            probe.verify()

        with Image.open(io.BytesIO(image_bytes)) as img:
            transposed = ImageOps.exif_transpose(img)
            rgb_img = _to_white_backed_rgb(transposed)
            rgb_img.thumbnail(
                (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION),
                Image.Resampling.LANCZOS,
            )
            return rgb_img.copy()
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Uploaded file is not a valid JPEG, PNG, or WEBP image.") from exc


def _create_blurred_watermarked_copy(image: Image.Image) -> Image.Image:
    """Apply strong Gaussian blur and center 'Verify to view' watermark banner."""
    blurred = image.filter(ImageFilter.GaussianBlur(radius=BLUR_RADIUS)).convert("RGBA")
    overlay = Image.new("RGBA", blurred.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    width, height = blurred.size
    font_size = max(18, min(width, height) // 10)
    try:
        font = ImageFont.load_default(size=font_size)
    except TypeError:
        font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), WATERMARK_TEXT, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    pad_x = max(16, text_w // 6)
    pad_y = max(10, text_h // 3)

    box_w = min(width - 12, text_w + 2 * pad_x)
    box_h = min(height - 12, text_h + 2 * pad_y)
    left = max(6, (width - box_w) // 2)
    top = max(6, (height - box_h) // 2)

    draw.rounded_rectangle(
        [left, top, left + box_w, top + box_h],
        radius=12,
        fill=(15, 23, 42, 195),
        outline=(255, 255, 255, 220),
        width=2,
    )
    text_x = left + max(0, (box_w - text_w) // 2) - bbox[0]
    text_y = top + max(0, (box_h - text_h) // 2) - bbox[1]
    draw.text((text_x, text_y), WATERMARK_TEXT, fill=(255, 255, 255, 245), font=font)

    combined = Image.alpha_composite(blurred, overlay)
    return combined.convert("RGB")


def save_item_images(image_bytes: bytes, item_type: str) -> tuple[str, str]:
    """Save normalized private JPEG and public (blurred if found) JPEG copy.

    Returns:
        Tuple of `(private_image_path, public_image_path)`.
    """
    normalized = _load_and_normalize_image(image_bytes)
    private_dir, public_dir = _resolve_media_dirs()

    filename = f"{uuid.uuid4().hex}.jpg"
    private_path = private_dir / filename
    public_path = public_dir / filename

    normalized.save(private_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)

    if item_type.strip().lower() == "found":
        public_img = _create_blurred_watermarked_copy(normalized)
    else:
        public_img = normalized

    public_img.save(public_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    logger.debug("Saved item images private=%s public=%s", private_path, public_path)
    return str(private_path), str(public_path)


def save_upload_bytes(
    image_bytes: bytes,
    filename: str | None = None,
    blur_public: bool = False,
) -> tuple[str, str]:
    """Compatibility helper saving raw image bytes with optional public blur."""
    item_type = "found" if blur_public else "lost"
    return save_item_images(image_bytes, item_type=item_type)
