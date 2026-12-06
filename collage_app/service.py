"""High-level, GUI-independent collage workflow."""

from collections.abc import Mapping, Sequence
from pathlib import Path
import random

from .exporters import export_slide_as_png
from .layout import build_layout, build_row_layout
from .models import CollageOptions, CollageResult, CropTransform, RowPlan
from .powerpoint import write_collage_presentation
from .sources import ImageSource, resolve_image_paths


def available_output_path(path: str | Path) -> Path:
    """Return ``path`` or the first available ``name-1.ext`` variant."""
    path = Path(path)
    if not path.exists():
        return path
    counter = 1
    while True:
        candidate = path.with_name(f"{path.stem}-{counter}{path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


class CollageService:
    """Application service suitable for a CLI, GUI, or toolbox tool."""

    def create(
        self,
        source: ImageSource,
        options: CollageOptions,
        export_image: bool = True,
        crops: Mapping[str, CropTransform] | None = None,
    ) -> CollageResult:
        images = resolve_image_paths(source, limit=options.image_limit)
        if not images:
            raise ValueError("No supported images were found in the selected source.")
        if options.shuffle:
            random.shuffle(images)

        placements = build_layout(len(images), options)
        pptx_path = write_collage_presentation(images, placements, options, crops)
        image_path = None
        if export_image:
            image_path = export_slide_as_png(
                pptx_path, pptx_path.with_suffix(".png"), width_px=3000
            )
        return CollageResult(pptx_path, image_path, len(images))

    def create_from_rows(
        self,
        rows: Sequence[RowPlan],
        options: CollageOptions,
        export_image: bool = True,
        crops: Mapping[str, CropTransform] | None = None,
    ) -> CollageResult:
        """Generate exactly the order and horizontal allocation in ``rows``."""
        rows = tuple(rows)
        images = [path for row in rows for path in row.images]
        placements = build_row_layout(rows, options)
        pptx_path = write_collage_presentation(images, placements, options, crops)
        image_path = None
        if export_image:
            image_path = export_slide_as_png(
                pptx_path, pptx_path.with_suffix(".png"), width_px=3000
            )
        return CollageResult(pptx_path, image_path, len(images))
