"""PowerPoint rendering for the collage service."""

from collections.abc import Mapping
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches

from .imaging import image_stream_for_slot
from .layout import ImagePlacement
from .models import CollageOptions, CropTransform


def write_collage_presentation(
    image_paths: list[Path],
    placements: list[ImagePlacement],
    options: CollageOptions,
    crops: Mapping[str, CropTransform] | None = None,
) -> Path:
    """Write a one-slide PPTX and return its path.

    Errors intentionally propagate to the caller; the GUI or toolbox adapter
    decides how to present them.
    """
    presentation = Presentation()
    presentation.slide_width = Inches(options.page_width)
    presentation.slide_height = Inches(options.page_height)
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])

    background = slide.background.fill
    background.solid()
    background.fore_color.rgb = RGBColor.from_string(
        options.background_color.lstrip("#")
    )

    for placement in placements:
        image_path = image_paths[placement.image_index]
        crop = crops.get(str(image_path)) if crops else None
        stream = image_stream_for_slot(
            image_path, placement.width, placement.height, crop=crop
        )
        slide.shapes.add_picture(
            stream,
            Inches(placement.x),
            Inches(placement.y),
            width=Inches(placement.width),
            height=Inches(placement.height),
        )

    options.output_file.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(options.output_file)
    return options.output_file
