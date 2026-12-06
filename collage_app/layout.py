"""Shared collage geometry used by both PowerPoint export and GUI preview."""

from collections.abc import Sequence
from dataclasses import dataclass

from .models import CollageOptions, RowPlan


@dataclass(frozen=True)
class ImagePlacement:
    """An image slot, measured in inches from the page's top-left corner."""

    image_index: int
    x: float
    y: float
    width: float
    height: float


def build_layout(image_count: int, options: CollageOptions) -> list[ImagePlacement]:
    """Place up to two images per row, with a final lone image full-width."""
    if image_count < 0:
        raise ValueError("Image count cannot be negative.")

    margins = options.margins
    content_width = options.page_width - margins.left - margins.right
    content_height = (
        options.page_height
        - margins.top
        - margins.bottom
        - (options.row_count - 1) * options.row_gap
    )
    row_height = content_height / options.row_count
    placements = []

    for row_index in range(options.row_count):
        left_index = row_index * 2
        if left_index >= image_count:
            break
        right_index = left_index + 1
        y = margins.top + row_index * (row_height + options.row_gap)

        if right_index < image_count:
            pair_width = content_width - options.column_gap
            left_width = pair_width * options.ratio_for(row_index)
            placements.append(
                ImagePlacement(
                    left_index, margins.left, y, left_width, row_height
                )
            )
            placements.append(
                ImagePlacement(
                    right_index,
                    margins.left + left_width + options.column_gap,
                    y,
                    pair_width - left_width,
                    row_height,
                )
            )
        else:
            placements.append(
                ImagePlacement(
                    left_index, margins.left, y, content_width, row_height
                )
            )

    return placements


def build_row_layout(
    rows: Sequence[RowPlan], options: CollageOptions
) -> list[ImagePlacement]:
    """Build geometry for an explicit ordered plan with variable-width cells."""
    if not rows:
        raise ValueError("The collage plan must contain at least one row.")
    if options.row_count != len(rows):
        raise ValueError("The configured row count does not match the collage plan.")

    margins = options.margins
    content_width = options.page_width - margins.left - margins.right
    content_height = (
        options.page_height
        - margins.top
        - margins.bottom
        - (len(rows) - 1) * options.row_gap
    )
    row_height = content_height / len(rows)
    placements = []
    image_index = 0

    for row_index, row in enumerate(rows):
        widths = row.normalized_widths
        gaps_width = (len(row.images) - 1) * options.column_gap
        available_width = content_width - gaps_width
        if available_width <= 0:
            raise ValueError(f"Row {row_index + 1} has no room for its images.")
        y = margins.top + row_index * (row_height + options.row_gap)
        x = margins.left
        for width_fraction in widths:
            width = available_width * width_fraction
            placements.append(
                ImagePlacement(image_index, x, y, width, row_height)
            )
            image_index += 1
            x += width + options.column_gap

    return placements
