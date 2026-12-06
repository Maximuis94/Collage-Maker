"""Regression tests for the GUI-independent collage layers."""

from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches

from collage_app import (
    CollageOptions,
    CollageService,
    CropTransform,
    Margins,
    RowPlan,
    available_output_path,
    build_layout,
    build_row_layout,
    resolve_image_paths,
)
from collage_app.imaging import cover_crop_box, fit_image


class CollageAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_image(self, relative_path, size=(800, 600), color="navy"):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, color).save(path)
        return path

    def test_source_discovery_is_recursive_deterministic_and_limited(self):
        first = self.make_image("b/second.jpg")
        second = self.make_image("a/first.png")
        self.make_image("a/ignored.bmp")
        (self.root / "a" / "notes.txt").write_text("not an image")

        self.assertEqual(resolve_image_paths(self.root), [second, self.root / "a" / "ignored.bmp", first])
        self.assertEqual(resolve_image_paths(self.root, limit=1), [second])
        listed = f"{first};{second};{self.root / 'missing.jpg'}"
        self.assertEqual(resolve_image_paths(listed), [first, second])

    def test_layout_is_shared_and_handles_a_lone_last_image(self):
        options = CollageOptions(
            self.root / "layout.pptx",
            row_count=3,
            split_ratios=(0.4, 0.6, 0.5),
            page_width=10,
            page_height=8,
            margins=Margins(0.5, 0.5, 1, 1),
            row_gap=0.2,
            column_gap=0.1,
        )
        placements = build_layout(5, options)
        self.assertEqual(len(placements), 5)
        self.assertAlmostEqual(placements[0].x, 1)
        self.assertAlmostEqual(placements[0].y, 0.5)
        self.assertAlmostEqual(placements[0].width, 3.16)
        self.assertAlmostEqual(placements[1].width, 4.74)
        self.assertEqual(placements[-1].image_index, 4)
        self.assertAlmostEqual(placements[-1].width, 8)

    def test_row_plan_normalizes_widths_and_rejects_invalid_rows(self):
        row = RowPlan((self.root / "a.jpg", self.root / "b.jpg"), (1, 3))
        self.assertEqual(row.normalized_widths, (0.25, 0.75))
        with self.assertRaises(ValueError):
            RowPlan((), ())
        with self.assertRaises(ValueError):
            RowPlan((self.root / "a.jpg",), (1, 2))
        with self.assertRaises(ValueError):
            RowPlan((self.root / "a.jpg",), (0,))

    def test_explicit_rows_have_independent_order_and_widths(self):
        paths = tuple(self.root / f"{index}.jpg" for index in range(6))
        rows = (
            RowPlan(paths[:3], (1, 2, 1)),
            RowPlan(paths[3:4], (1,)),
            RowPlan(paths[4:], (1, 1)),
        )
        options = CollageOptions(
            self.root / "layout.pptx",
            row_count=3,
            page_width=10,
            page_height=8,
            margins=Margins(0.5, 0.5, 1, 1),
            row_gap=0.2,
            column_gap=0.1,
        )
        placements = build_row_layout(rows, options)
        self.assertEqual([item.image_index for item in placements], list(range(6)))
        self.assertAlmostEqual(placements[0].width, 1.95)
        self.assertAlmostEqual(placements[1].width, 3.9)
        self.assertAlmostEqual(placements[2].width, 1.95)
        self.assertAlmostEqual(placements[1].x, 3.05)
        self.assertAlmostEqual(placements[3].width, 8)
        self.assertAlmostEqual(placements[3].y, 2.9)
        self.assertAlmostEqual(placements[4].width, 3.95)
        self.assertTrue(all(abs(item.height - 2.2) < 1e-9 for item in placements))
        with self.assertRaises(ValueError):
            build_row_layout(rows[:2], options)

    def test_service_generates_from_explicit_row_plan(self):
        paths = [self.make_image(f"photos/{index}.jpg") for index in range(4)]
        rows = (
            RowPlan((paths[2], paths[0]), (2, 1)),
            RowPlan((paths[1], paths[3]), (1, 3)),
        )
        options = CollageOptions(self.root / "out" / "planned.pptx", row_count=2)
        result = CollageService().create_from_rows(rows, options, export_image=False)
        self.assertEqual(result.image_count, 4)
        presentation = Presentation(result.pptx_path)
        shapes = presentation.slides[0].shapes
        self.assertEqual(len(shapes), 4)
        placements = build_row_layout(rows, options)
        for shape, placement in zip(shapes, placements):
            self.assertAlmostEqual(shape.left / Inches(1), placement.x, places=5)
            self.assertAlmostEqual(shape.width / Inches(1), placement.width, places=5)

    def test_image_fit_crops_to_exact_dimensions(self):
        path = self.make_image("wide.jpg", size=(1200, 400))
        fitted = fit_image(path, (200, 200))
        self.assertEqual(fitted.size, (200, 200))

    def test_manual_crop_selects_the_requested_photo_region(self):
        path = self.root / "stripes.png"
        image = Image.new("RGB", (300, 100), "green")
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 99, 99), fill="red")
        draw.rectangle((200, 0, 299, 99), fill="blue")
        image.save(path)

        default = fit_image(path, (100, 100))
        left = fit_image(path, (100, 100), CropTransform(center_x=1 / 6))
        right = fit_image(path, (100, 100), CropTransform(center_x=5 / 6))
        self.assertEqual(default.getpixel((50, 50)), (0, 128, 0))
        self.assertEqual(left.getpixel((50, 50)), (255, 0, 0))
        self.assertEqual(right.getpixel((50, 50)), (0, 0, 255))

        box = cover_crop_box((300, 100), 1.0, CropTransform(zoom=2))
        self.assertEqual((box[2] - box[0], box[3] - box[1]), (50, 50))

    def test_wider_slot_reveals_the_full_horizontal_photo(self):
        path = self.root / "wide-stripes.png"
        image = Image.new("RGB", (600, 400), "green")
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 199, 399), fill="red")
        draw.rectangle((400, 0, 599, 399), fill="blue")
        image.save(path)

        narrow = fit_image(path, (100, 200))
        wide = fit_image(path, (672, 100))
        self.assertEqual(narrow.getpixel((50, 100)), (0, 128, 0))
        self.assertEqual(wide.getpixel((10, 50)), (255, 0, 0))
        self.assertEqual(wide.getpixel((336, 50)), (0, 128, 0))
        self.assertEqual(wide.getpixel((660, 50)), (0, 0, 255))

    def test_service_creates_pptx_without_gui_or_powerpoint(self):
        for index in range(5):
            self.make_image(f"photos/{index}.jpg", color=(index * 30, 80, 120))
        options = CollageOptions(
            self.root / "out" / "collage.pptx",
            row_count=3,
            split_ratios=(0.35, 0.65, 0.5),
            background_color="#102030",
        )
        result = CollageService().create(self.root / "photos", options, False)
        self.assertEqual(result.image_count, 5)
        self.assertTrue(result.pptx_path.is_file())
        self.assertIsNone(result.image_path)

        presentation = Presentation(result.pptx_path)
        self.assertEqual(len(presentation.slides), 1)
        self.assertEqual(len(presentation.slides[0].shapes), 5)
        self.assertEqual(presentation.slide_width, Inches(10))
        self.assertEqual(presentation.slide_height, Inches(7.5))
        self.assertEqual(
            str(presentation.slides[0].background.fill.fore_color.rgb), "102030"
        )

    def test_available_output_path_does_not_overwrite(self):
        output = self.root / "collage.pptx"
        self.assertEqual(available_output_path(output), output)
        output.touch()
        (self.root / "collage-1.pptx").touch()
        self.assertEqual(available_output_path(output), self.root / "collage-2.pptx")

    def test_invalid_options_fail_early(self):
        with self.assertRaises(ValueError):
            CollageOptions(self.root / "wrong.jpg")
        with self.assertRaises(ValueError):
            CollageOptions(self.root / "bad.pptx", split_ratios=(1.2,))
        with self.assertRaises(ValueError):
            CollageOptions(self.root / "bad.pptx", background_color="red")


if __name__ == "__main__":
    unittest.main()
