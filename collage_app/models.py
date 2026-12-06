"""Configuration and result objects for collage generation."""

from dataclasses import dataclass, field
from pathlib import Path
import re


@dataclass(frozen=True)
class Margins:
    """Page margins in inches."""

    top: float = 0.5
    bottom: float = 0.5
    left: float = 0.5
    right: float = 0.5


@dataclass(frozen=True)
class CropTransform:
    """Non-destructive crop framing for one photo.

    Center coordinates are normalized to the oriented source image. Zoom 1.0
    is the automatic cover crop; higher values select a smaller region.
    """

    center_x: float = 0.5
    center_y: float = 0.5
    zoom: float = 1.0

    def __post_init__(self):
        if not 0 <= self.center_x <= 1 or not 0 <= self.center_y <= 1:
            raise ValueError("Crop center coordinates must be between 0 and 1.")
        if not 1 <= self.zoom <= 10:
            raise ValueError("Crop zoom must be between 1 and 10.")


@dataclass(frozen=True)
class RowPlan:
    """An ordered row of photos and their relative horizontal widths."""

    images: tuple[Path, ...]
    widths: tuple[float, ...]

    def __post_init__(self):
        object.__setattr__(self, "images", tuple(Path(path) for path in self.images))
        object.__setattr__(self, "widths", tuple(self.widths))
        if not self.images:
            raise ValueError("A row must contain at least one image.")
        if len(self.images) != len(self.widths):
            raise ValueError("Every image in a row must have a width value.")
        if any(width <= 0 for width in self.widths):
            raise ValueError("Image widths must be positive.")
        if sum(self.widths) <= 0:
            raise ValueError("A row must have a positive total width.")

    @property
    def normalized_widths(self) -> tuple[float, ...]:
        total = sum(self.widths)
        return tuple(width / total for width in self.widths)


@dataclass(frozen=True)
class CollageOptions:
    """All non-GUI settings needed to build a collage."""

    output_file: Path
    row_count: int = 4
    split_ratios: tuple[float, ...] = (0.5, 0.5, 0.5, 0.5)
    page_width: float = 10.0
    page_height: float = 7.5
    margins: Margins = field(default_factory=Margins)
    row_gap: float = 0.1
    column_gap: float = 0.1
    background_color: str = "#FFFFFF"
    shuffle: bool = False

    def __post_init__(self):
        object.__setattr__(self, "output_file", Path(self.output_file))
        object.__setattr__(self, "split_ratios", tuple(self.split_ratios))
        self.validate()

    @property
    def image_limit(self) -> int:
        return self.row_count * 2

    def ratio_for(self, row_index: int) -> float:
        if row_index < len(self.split_ratios):
            return self.split_ratios[row_index]
        return 0.5

    def validate(self) -> None:
        if self.row_count < 1:
            raise ValueError("The collage must contain at least one row.")
        if self.page_width <= 0 or self.page_height <= 0:
            raise ValueError("Page dimensions must be positive.")
        if self.output_file.suffix.lower() != ".pptx":
            raise ValueError("The collage output file must have a .pptx extension.")
        if any(not 0 < ratio < 1 for ratio in self.split_ratios):
            raise ValueError("Row split ratios must be between 0 and 1.")
        margins = self.margins
        if min(margins.top, margins.bottom, margins.left, margins.right) < 0:
            raise ValueError("Margins cannot be negative.")
        if margins.left + margins.right >= self.page_width:
            raise ValueError("Horizontal margins leave no room for photos.")
        if margins.top + margins.bottom >= self.page_height:
            raise ValueError("Vertical margins leave no room for photos.")
        if self.row_gap < 0 or self.column_gap < 0:
            raise ValueError("Spacing between photos cannot be negative.")
        if self.column_gap >= self.page_width - margins.left - margins.right:
            raise ValueError("Column spacing leaves no room for photos.")
        available_height = (
            self.page_height
            - margins.top
            - margins.bottom
            - (self.row_count - 1) * self.row_gap
        )
        if available_height <= 0:
            raise ValueError("The rows and vertical spacing do not fit on the page.")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", self.background_color):
            raise ValueError("Background color must use #RRGGBB notation.")


@dataclass(frozen=True)
class CollageResult:
    """Paths and counts produced by a successful collage operation."""

    pptx_path: Path
    image_path: Path | None
    image_count: int
