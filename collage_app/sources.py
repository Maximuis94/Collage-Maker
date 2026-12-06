"""Image-source parsing and deterministic photo discovery."""

from collections.abc import Sequence
from pathlib import Path
import os

IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".gif", ".bmp"})
ImageSource = str | os.PathLike | Sequence[str | os.PathLike]


def is_supported_image(path: str | os.PathLike) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXTENSIONS


def resolve_image_paths(source: ImageSource, limit: int | None = None) -> list[Path]:
    """Resolve a folder, semicolon-delimited string, or sequence to image paths.

    Folders are searched recursively. Results are deterministic, and discovery
    stops as soon as ``limit`` is reached so large photo libraries stay cheap.
    """
    if isinstance(source, (str, os.PathLike)):
        source_text = os.fspath(source)
        if isinstance(source, str) and ";" in source_text:
            candidates: Sequence[str | os.PathLike] = source_text.split(";")
        elif Path(source_text).is_dir():
            return _images_in_folder(Path(source_text), limit)
        else:
            candidates = [source_text]
    else:
        candidates = source

    images = []
    for candidate in candidates:
        path = Path(os.fspath(candidate).strip().strip('"'))
        if path.is_file() and is_supported_image(path):
            images.append(path)
            if limit is not None and len(images) >= limit:
                break
    return images


def _images_in_folder(folder: Path, limit: int | None) -> list[Path]:
    images = []
    for root, directories, filenames in os.walk(folder):
        directories.sort(key=str.casefold)
        for filename in sorted(filenames, key=str.casefold):
            path = Path(root) / filename
            if is_supported_image(path):
                images.append(path)
                if limit is not None and len(images) >= limit:
                    return images
    return images
