"""Pillow image preparation and non-destructive crop calculations."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from .models import CropTransform


def oriented_image_size(image_path: str | Path) -> tuple[int, int]:
    """Return image dimensions after applying EXIF orientation."""
    with Image.open(image_path) as source:
        return ImageOps.exif_transpose(source).size


def constrain_crop(
    crop: CropTransform,
    image_size: tuple[int, int],
    target_aspect: float,
) -> CropTransform:
    """Clamp a crop center so its selected region remains inside the image."""
    image_width, image_height = image_size
    if min(image_width, image_height, target_aspect) <= 0:
        raise ValueError("Image dimensions and target aspect must be positive.")

    if image_width / image_height > target_aspect:
        base_width = image_height * target_aspect
        base_height = float(image_height)
    else:
        base_width = float(image_width)
        base_height = image_width / target_aspect
    crop_width = base_width / crop.zoom
    crop_height = base_height / crop.zoom

    margin_x = crop_width / (2 * image_width)
    margin_y = crop_height / (2 * image_height)
    return CropTransform(
        center_x=min(max(crop.center_x, margin_x), 1 - margin_x),
        center_y=min(max(crop.center_y, margin_y), 1 - margin_y),
        zoom=crop.zoom,
    )


def cover_crop_box(
    image_size: tuple[int, int],
    target_aspect: float,
    crop: CropTransform | None = None,
) -> tuple[int, int, int, int]:
    """Calculate the integer source box for a target aspect and crop transform."""
    crop = constrain_crop(crop or CropTransform(), image_size, target_aspect)
    image_width, image_height = image_size
    if image_width / image_height > target_aspect:
        base_width = image_height * target_aspect
        base_height = float(image_height)
    else:
        base_width = float(image_width)
        base_height = image_width / target_aspect

    crop_width = base_width / crop.zoom
    crop_height = base_height / crop.zoom
    center_x = crop.center_x * image_width
    center_y = crop.center_y * image_height
    left = round(center_x - crop_width / 2)
    top = round(center_y - crop_height / 2)
    right = round(center_x + crop_width / 2)
    bottom = round(center_y + crop_height / 2)
    return (
        max(0, left),
        max(0, top),
        min(image_width, right),
        min(image_height, bottom),
    )


def fit_image(
    image_path: str | Path,
    size: tuple[int, int],
    crop: CropTransform | None = None,
) -> Image.Image:
    """EXIF-correct and crop an image to exactly ``size`` pixels."""
    width, height = size
    if width < 1 or height < 1:
        raise ValueError("Image dimensions must be positive.")
    with Image.open(image_path) as source:
        oriented = ImageOps.exif_transpose(source)
        if crop is None:
            return ImageOps.fit(
                oriented,
                (width, height),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
        box = cover_crop_box(oriented.size, width / height, crop)
        return oriented.crop(box).resize(size, Image.Resampling.LANCZOS)


def image_stream_for_slot(
    image_path: str | Path,
    width_inches: float,
    height_inches: float,
    pixels_per_inch: int = 180,
    crop: CropTransform | None = None,
) -> BytesIO:
    """Return a PNG stream cropped for a physical collage slot."""
    size = (
        max(1, round(width_inches * pixels_per_inch)),
        max(1, round(height_inches * pixels_per_inch)),
    )
    image = fit_image(image_path, size, crop)
    stream = BytesIO()
    image.save(stream, format="PNG")
    stream.seek(0)
    return stream
