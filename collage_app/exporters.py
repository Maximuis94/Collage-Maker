"""Optional platform-specific export of a PowerPoint slide to PNG."""

from pathlib import Path
import sys


def export_slide_as_png(
    pptx_path: str | Path,
    output_path: str | Path,
    slide_number: int = 1,
    width_px: int = 3000,
) -> Path:
    """Export through installed Microsoft PowerPoint on Windows.

    Imports are deliberately local so collage creation and non-Windows GUI use
    do not require pywin32. COM cleanup is guaranteed on failures.
    """
    if sys.platform != "win32":
        raise RuntimeError("PNG export through PowerPoint is available on Windows only.")

    import pythoncom
    import win32com.client

    pptx_path = Path(pptx_path).resolve()
    output_path = Path(output_path).resolve()
    if not pptx_path.is_file():
        raise FileNotFoundError(f"Presentation not found: {pptx_path}")
    if width_px < 1:
        raise ValueError("Export width must be positive.")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    pythoncom.CoInitialize()
    powerpoint = None
    presentation = None
    try:
        powerpoint = win32com.client.Dispatch("PowerPoint.Application")
        powerpoint.Visible = 1
        presentation = powerpoint.Presentations.Open(str(pptx_path), ReadOnly=True)
        slide_count = presentation.Slides.Count
        if not 1 <= slide_number <= slide_count:
            raise ValueError(
                f"Slide {slide_number} does not exist; the presentation has "
                f"{slide_count} slide(s)."
            )
        presentation.Slides.Item(slide_number).Export(
            str(output_path), "PNG", ScaleWidth=width_px
        )
    finally:
        if presentation is not None:
            presentation.Close()
        if powerpoint is not None:
            powerpoint.Quit()
        pythoncom.CoUninitialize()

    return output_path
