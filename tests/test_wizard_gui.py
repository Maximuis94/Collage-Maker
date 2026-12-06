"""Headless-X smoke test for the complete guided GUI workflow."""

import gc
from pathlib import Path
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from collage_app.gui import CollageCreatorFrame


class WizardGuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No Tk display available: {error}")
        self.root.withdraw()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp_dir.name)
        self.paths = []
        for index in range(4):
            path = self.directory / f"photo-{index}.jpg"
            Image.new("RGB", (500 + index * 10, 400), (index * 50, 80, 120)).save(path)
            self.paths.append(path)
        self.frame = CollageCreatorFrame(self.root, working_directory=self.directory)
        self.frame.pack(fill="both", expand=True)
        self.root.update_idletasks()

    def tearDown(self):
        self.root.update()
        self.frame.destroy()
        self.frame = None
        gc.collect()
        self.root.destroy()
        self.temp_dir.cleanup()

    def test_portrait_orientation_and_row_radio_grids(self):
        self.assertEqual(self.frame.page_width.get(), 10.0)
        self.assertEqual(self.frame.page_height.get(), 7.5)
        self.frame.orientation_var.set("portrait")
        self.frame._orientation_changed()
        self.assertEqual(self.frame.page_width.get(), 7.5)
        self.assertEqual(self.frame.page_height.get(), 10.0)

        self.frame._add_source(self.paths)
        self.frame._go_next()
        self.frame._set_row_count(3)
        self.frame._auto_assign_rows()
        self.root.update()

        cards = self.frame.assignment_scroll.content.winfo_children()
        self.assertEqual(len(cards), 4)
        for card in cards:
            radio_grid = next(
                child
                for child in card.winfo_children()
                if any(
                    grandchild.winfo_class() == "TRadiobutton"
                    for grandchild in child.winfo_children()
                )
            )
            self.assertEqual(
                len(
                    [
                        child
                        for child in radio_grid.winfo_children()
                        if child.winfo_class() == "TRadiobutton"
                    ]
                ),
                3,
            )

        first_card_radios = [
            widget
            for card in cards[:1]
            for child in card.winfo_children()
            for widget in child.winfo_children()
            if widget.winfo_class() == "TRadiobutton"
        ]
        first_card_radios[1].invoke()
        self.assertEqual(self.frame.assignments[str(self.paths[0].resolve())], 2)
        self.assertEqual(str(self.frame.next_button["state"]), "normal")

        self.frame._go_next()
        options = self.frame._read_options()
        self.assertEqual((options.page_width, options.page_height), (7.5, 10.0))

        state = self.frame.row_states[0]
        state.reviewed = {str(path) for path in state.images}
        self.frame._go_back()
        self.frame._go_back()
        self.frame.orientation_var.set("landscape")
        self.frame._orientation_changed()
        self.assertEqual((self.frame.page_width.get(), self.frame.page_height.get()), (10.0, 7.5))
        self.assertTrue(all(not row.reviewed for row in self.frame.row_states))

    def test_reorder_width_change_and_wheel_keep_the_same_photo_and_slot(self):
        self.frame._add_source(self.paths[:2])
        self.frame._go_next()
        self.frame._set_row_count(1)
        self.frame._auto_assign_rows()
        self.frame._go_next()
        self.root.update()

        first_card = self.frame.row_cards_container.winfo_children()[0]
        self.assertTrue(first_card.bind("<MouseWheel>"))
        editor = self.frame.crop_editor
        selected_path = self.paths[0]
        self.assertEqual(editor._selected_key(), str(selected_path))
        old_aspect = editor._target_aspect()

        self.frame._move_image(0, 1)
        state = self.frame.row_states[0]
        self.assertEqual(editor.images, state.images)
        self.assertEqual(editor._selected_key(), str(selected_path))
        self.assertEqual(editor._selected_index, 1)

        self.frame._set_weight(1, "3.0")
        new_aspect = editor._target_aspect()
        self.assertGreater(new_aspect, old_aspect)
        placement = self.frame._current_row_placements()[1]
        self.assertAlmostEqual(new_aspect, placement.width / placement.height)
        for _ in range(3):
            time.sleep(0.03)
            self.root.update()
        rendered_aspect = editor._viewport_size[0] / editor._viewport_size[1]
        self.assertAlmostEqual(rendered_aspect, new_aspect, delta=0.03)
        self.assertFalse(editor.status_var.get().startswith("Uitsnede kan niet"))

        editor._mousewheel(SimpleNamespace(num=None, delta=120))
        self.assertIn(str(selected_path), self.frame.crops)
        self.assertGreater(self.frame.crops[str(selected_path)].zoom, 1.0)
        self.assertNotIn(str(self.paths[1]), self.frame.crops)

    def test_full_wizard_honors_assignments_and_crop_confirmation(self):
        self.frame._add_source(self.paths)
        self.assertEqual(len(self.frame.images), 4)
        self.assertEqual(str(self.frame.next_button["state"]), "normal")
        self.assertEqual(len(self.frame.photo_scroll.content.winfo_children()), 4)

        self.frame._go_next()
        self.assertEqual(self.frame.current_step, 1)
        self.frame._set_row_count(3)
        self.frame._auto_assign_rows()
        self.assertTrue(self.frame._row_assignment_complete())
        self.frame._go_next()
        self.assertEqual(self.frame.current_step, 2)
        self.assertEqual([len(row.images) for row in self.frame.row_states], [2, 1, 1])

        for row_index in range(3):
            self.assertEqual(self.frame.current_row, row_index)
            for _ in range(3):
                time.sleep(0.03)
                self.root.update()
            self.assertFalse(
                self.frame.crop_editor.status_var.get().startswith(
                    "Uitsnede kan niet worden weergegeven"
                ),
                self.frame.crop_editor.status_var.get(),
            )
            state = self.frame.row_states[row_index]
            for path in state.images:
                self.assertEqual(str(self.frame.next_button["state"]), "disabled")
                self.frame._confirm_crop(str(path))
            self.assertEqual(str(self.frame.next_button["state"]), "normal")
            if row_index == 0:
                self.frame._set_weight(0, "2.0")
                self.assertFalse(state.reviewed)
                self.assertEqual(str(self.frame.next_button["state"]), "disabled")
                for path in state.images:
                    self.frame._confirm_crop(str(path))
                self.frame._crop_changed(str(state.images[0]))
                self.assertNotIn(str(state.images[0]), state.reviewed)
                self.frame._confirm_crop(str(state.images[0]))
            self.frame._go_next()

        self.assertEqual(self.frame.current_step, 3)
        output = self.directory / "wizard-output.pptx"
        self.frame.output_file.set(str(output))
        self.frame.export_image.set(False)
        self.frame.open_folder_upon_completion.set(False)
        with patch("collage_app.gui.messagebox.showinfo"), patch(
            "collage_app.gui.messagebox.showerror"
        ) as show_error:
            self.frame._create_collage()
            deadline = time.monotonic() + 10
            while self.frame._busy and time.monotonic() < deadline:
                self.root.update()
                time.sleep(0.02)
            self.root.update()
            show_error.assert_not_called()
        self.assertFalse(self.frame._busy)
        self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
