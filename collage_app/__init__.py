"""Modular photo-collage creation, independent of any user interface."""

from .layout import ImagePlacement, build_layout, build_row_layout
from .models import CollageOptions, CollageResult, CropTransform, Margins, RowPlan
from .service import CollageService, available_output_path
from .sources import IMAGE_EXTENSIONS, resolve_image_paths

__all__ = [
    "CollageOptions",
    "CollageResult",
    "CollageService",
    "CropTransform",
    "IMAGE_EXTENSIONS",
    "ImagePlacement",
    "Margins",
    "RowPlan",
    "available_output_path",
    "build_layout",
    "build_row_layout",
    "resolve_image_paths",
]
