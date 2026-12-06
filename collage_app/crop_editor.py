"""Interactive, non-destructive per-photo crop editor."""

from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from .imaging import (
    constrain_crop,
    cover_crop_box,
    fit_image,
    oriented_image_size,
)
from .models import CropTransform


class CropEditorFrame(ttk.Frame):
    """Edit crop transforms without owning the source or layout state.

    ``get_images`` and ``get_placements`` are supplied by the parent editor so
    this component always works with the current collage configuration.
    """

    def __init__(
        self, parent, get_images, get_placements, crops, on_change=None, on_confirm=None
    ):
        super().__init__(parent, padding=10)
        self.get_images = get_images
        self.get_placements = get_placements
        self.crops = crops
        self.on_change = on_change
        self.on_confirm = on_confirm
        self.images: list[Path] = []
        self._selected_index: int | None = None
        self._image_sizes: dict[str, tuple[int, int]] = {}
        self._tk_image = None
        self._drag_last = None
        self._render_job = None
        self._loading_crop = False
        self._viewport_size = (400, 300)

        self.status_var = tk.StringVar(value="Selecteer eerst afbeeldingen.")
        self.zoom_var = tk.DoubleVar(value=1.0)
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)

        ttk.Label(
            self,
            text=(
                "Selecteer een foto. Sleep om de uitsnede te verplaatsen; "
                "gebruik het muiswiel of de schuifregelaar om te zoomen."
            ),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        list_frame = ttk.Frame(self)
        list_frame.grid(row=1, column=0, sticky="nsw", padx=(0, 10))
        list_frame.rowconfigure(1, weight=1)
        self.photo_list = tk.Listbox(list_frame, width=32, exportselection=False)
        self.photo_list.grid(row=1, column=0, sticky="ns")
        self.photo_list.bind("<<ListboxSelect>>", self._on_select)
        self.photo_list.bind("<Enter>", lambda _event: self.photo_list.focus_set())
        list_scroll = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.photo_list.yview
        )
        list_scroll.grid(row=1, column=1, sticky="ns")
        self.photo_list.configure(yscrollcommand=list_scroll.set)

        editor_frame = ttk.Frame(self)
        editor_frame.grid(row=1, column=1, sticky="nsew")
        editor_frame.columnconfigure(0, weight=1)
        editor_frame.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            editor_frame,
            bg="#252526",
            highlightthickness=1,
            highlightbackground="#505050",
            highlightcolor="#F0F0F0",
            cursor="fleur",
            takefocus=True,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda _event: self._schedule_render())
        self.canvas.bind("<Enter>", self._canvas_enter)
        self.canvas.bind("<ButtonPress-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._drag_end)
        self.canvas.bind("<MouseWheel>", self._mousewheel)
        self.canvas.bind("<Button-4>", self._mousewheel)
        self.canvas.bind("<Button-5>", self._mousewheel)

        controls = ttk.Frame(editor_frame)
        controls.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        controls.columnconfigure(1, weight=1)
        ttk.Label(controls, text="Zoom:").grid(row=0, column=0, sticky="w")
        ttk.Scale(
            controls,
            from_=1.0,
            to=4.0,
            variable=self.zoom_var,
            command=self._zoom_changed,
        ).grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Button(
            controls, text="Deze foto resetten", command=self.reset_selected
        ).grid(row=0, column=2, sticky="e")
        if self.on_confirm is not None:
            ttk.Button(
                controls, text="Uitsnede akkoord", command=self._confirm_crop
            ).grid(row=0, column=3, sticky="e", padx=(8, 0))

        ttk.Label(self, textvariable=self.status_var).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )

    def refresh(self):
        """Reload the current source order while retaining the selected photo."""
        previous_key = self._selected_key()
        self.images = list(self.get_images())
        valid_keys = {str(path) for path in self.images}
        self.photo_list.delete(0, "end")
        for index, path in enumerate(self.images):
            marker = "● " if str(path) in self.crops else "   "
            self.photo_list.insert("end", f"{marker}{index + 1}. {path.name}")

        if not self.images:
            self._selected_index = None
            self.status_var.set("Selecteer eerst afbeeldingen op het eerste tabblad.")
            self._render()
            return

        if previous_key in valid_keys:
            selected = next(
                index for index, path in enumerate(self.images)
                if str(path) == previous_key
            )
        else:
            selected = min(self._selected_index or 0, len(self.images) - 1)
        self.photo_list.selection_clear(0, "end")
        self.photo_list.selection_set(selected)
        self.photo_list.see(selected)
        self._select(selected)

    def _select(self, index):
        self._selected_index = index
        crop = self._current_crop()
        self._loading_crop = True
        self.zoom_var.set(crop.zoom)
        self._loading_crop = False
        self._schedule_render()

    def _on_select(self, _event=None):
        selection = self.photo_list.curselection()
        if selection:
            self._select(selection[0])

    def select_photo(self, index):
        if not 0 <= index < len(self.images):
            return
        self.photo_list.selection_clear(0, "end")
        self.photo_list.selection_set(index)
        self.photo_list.see(index)
        self._select(index)

    def _selected_key(self):
        if self._selected_index is None or not self.images:
            return None
        if self._selected_index >= len(self.images):
            return None
        return str(self.images[self._selected_index])

    def _current_crop(self):
        key = self._selected_key()
        return self.crops.get(key, CropTransform()) if key else CropTransform()

    def _target_aspect(self):
        placements = self.get_placements()
        for placement in placements:
            if placement.image_index == self._selected_index:
                return placement.width / placement.height
        raise ValueError("Deze foto heeft geen vak in de huidige indeling.")

    def _image_size(self):
        key = self._selected_key()
        if key not in self._image_sizes:
            self._image_sizes[key] = oriented_image_size(key)
        return self._image_sizes[key]

    def _viewport_for(self, aspect):
        width = max(200, self.canvas.winfo_width() - 40)
        height = max(160, self.canvas.winfo_height() - 40)
        if width / height > aspect:
            height = min(height, 560)
            width = height * aspect
        else:
            width = min(width, 800)
            height = width / aspect
        return max(1, round(width)), max(1, round(height))

    def layout_changed(self):
        """Update the editor when a row split or page setting changes."""
        self._schedule_render()

    def _schedule_render(self):
        if self._render_job is not None:
            self.after_cancel(self._render_job)
        self._render_job = self.after(15, self._render)

    def _render(self):
        self._render_job = None
        self.canvas.delete("all")
        key = self._selected_key()
        if not key:
            self.canvas.create_text(
                max(1, self.canvas.winfo_width()) / 2,
                max(1, self.canvas.winfo_height()) / 2,
                text="Geen foto geselecteerd",
                fill="#D4D4D4",
            )
            return

        try:
            aspect = self._target_aspect()
            image_size = self._image_size()
            crop = constrain_crop(self._current_crop(), image_size, aspect)
            viewport = self._viewport_for(aspect)
            image = fit_image(key, viewport, crop)
            self._tk_image = ImageTk.PhotoImage(image)
            self._viewport_size = viewport
            canvas_width = max(1, self.canvas.winfo_width())
            canvas_height = max(1, self.canvas.winfo_height())
            center_x = canvas_width / 2
            center_y = canvas_height / 2
            self.canvas.create_image(
                center_x, center_y, image=self._tk_image, anchor="center"
            )
            self.canvas.create_rectangle(
                center_x - viewport[0] / 2,
                center_y - viewport[1] / 2,
                center_x + viewport[0] / 2,
                center_y + viewport[1] / 2,
                outline="#F0F0F0",
            )
            state = "Aangepaste uitsnede" if key in self.crops else "Automatische uitsnede"
            self.status_var.set(
                f"{Path(key).name} — {state} — vakverhouding {aspect:.2f}:1"
            )
        except Exception as exc:
            self.status_var.set(f"Uitsnede kan niet worden weergegeven: {exc}")
            self.canvas.create_text(
                max(1, self.canvas.winfo_width()) / 2,
                max(1, self.canvas.winfo_height()) / 2,
                text=str(exc),
                fill="#F48771",
                width=max(200, self.canvas.winfo_width() - 40),
            )

    def _store_crop(self, crop):
        key = self._selected_key()
        if not key:
            return
        crop = constrain_crop(crop, self._image_size(), self._target_aspect())
        self.crops[key] = crop
        index = self._selected_index
        self.photo_list.delete(index)
        self.photo_list.insert(index, f"● {index + 1}. {Path(key).name}")
        self.photo_list.selection_set(index)
        self._loading_crop = True
        self.zoom_var.set(crop.zoom)
        self._loading_crop = False
        if self.on_change is not None:
            self.on_change(key, crop)
        self._schedule_render()

    def _canvas_enter(self, _event=None):
        # Windows sends mouse-wheel events to the focused widget, not
        # necessarily the widget underneath the pointer.
        self.canvas.focus_set()

    def _drag_start(self, event):
        self._canvas_enter()
        if self._selected_key():
            self._drag_last = (event.x, event.y)

    def _drag_move(self, event):
        if self._drag_last is None or not self._selected_key():
            return
        previous_x, previous_y = self._drag_last
        self._drag_last = (event.x, event.y)
        crop = self._current_crop()
        image_size = self._image_size()
        aspect = self._target_aspect()
        box = cover_crop_box(image_size, aspect, crop)
        fraction_x = (box[2] - box[0]) / image_size[0]
        fraction_y = (box[3] - box[1]) / image_size[1]
        viewport_width, viewport_height = self._viewport_size
        center_x = crop.center_x - (
            (event.x - previous_x) / viewport_width * fraction_x
        )
        center_y = crop.center_y - (
            (event.y - previous_y) / viewport_height * fraction_y
        )
        self._store_crop(
            CropTransform(
                center_x=min(1.0, max(0.0, center_x)),
                center_y=min(1.0, max(0.0, center_y)),
                zoom=crop.zoom,
            )
        )

    def _drag_end(self, _event):
        self._drag_last = None

    def _mousewheel(self, event):
        if not self._selected_key():
            return "break"
        number = getattr(event, "num", None)
        delta = getattr(event, "delta", 0)
        zoom_in = number == 4 or (number is None and delta > 0)
        factor = 1.1 if zoom_in else 1 / 1.1
        crop = self._current_crop()
        zoom = min(4.0, max(1.0, crop.zoom * factor))
        self._loading_crop = True
        self.zoom_var.set(zoom)
        self._loading_crop = False
        self._store_crop(CropTransform(crop.center_x, crop.center_y, zoom))
        return "break"

    def _zoom_changed(self, _value=None):
        if self._loading_crop or not self._selected_key():
            return
        crop = self._current_crop()
        self._store_crop(
            CropTransform(crop.center_x, crop.center_y, self.zoom_var.get())
        )

    def reset_selected(self):
        key = self._selected_key()
        if not key:
            return
        self.crops.pop(key, None)
        index = self._selected_index
        self.photo_list.delete(index)
        self.photo_list.insert(index, f"   {index + 1}. {Path(key).name}")
        self.photo_list.selection_set(index)
        self._loading_crop = True
        self.zoom_var.set(1.0)
        self._loading_crop = False
        if self.on_change is not None:
            self.on_change(key, None)
        self._schedule_render()

    def _confirm_crop(self):
        key = self._selected_key()
        if key and self.on_confirm is not None:
            self.on_confirm(key)
