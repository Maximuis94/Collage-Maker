"""Small reusable widgets for the collage wizard."""

from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageOps, ImageTk


def make_thumbnail(path: str | Path, size=(150, 95)) -> ImageTk.PhotoImage:
    """Create a non-cropped, EXIF-correct thumbnail for a photo card."""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail(size, Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(image.copy())


class ScrollableFrame(ttk.Frame):
    """A vertical scrolling container with a ttk frame as ``content``."""

    def __init__(self, parent, height=430):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            self, height=height, highlightthickness=0, takefocus=True
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.content = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window(
            (0, 0), window=self.content, anchor="nw"
        )
        self._wheel_bound = set()
        self.content.bind("<Configure>", self._on_content_configure)
        self.canvas.bind("<Configure>", self._resize)
        self.canvas.bind("<Enter>", self._focus_for_wheel)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", self._wheel)
        self.canvas.bind("<Button-5>", self._wheel)
        self._bind_wheel_tree(self.content)

    def _on_content_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._bind_wheel_tree(self.content)

    def _bind_wheel_tree(self, widget):
        # Wheel events can target a child widget rather than the canvas,
        # especially on Windows where they normally go to the focused widget.
        name = str(widget)
        if name not in self._wheel_bound:
            widget.bind("<Enter>", self._focus_for_wheel, add="+")
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, self._wheel, add="+")
            self._wheel_bound.add(name)
        for child in widget.winfo_children():
            self._bind_wheel_tree(child)

    def _focus_for_wheel(self, _event=None):
        # On Windows the wheel follows keyboard focus. Move that focus with
        # the pointer so hovering a card never zooms a previously focused crop.
        self.canvas.focus_set()

    def _resize(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)

    def _wheel(self, event):
        number = getattr(event, "num", None)
        delta = getattr(event, "delta", 0)
        if number == 4 or (number is None and delta > 0):
            self.canvas.yview_scroll(-1, "units")
        else:
            self.canvas.yview_scroll(1, "units")
        return "break"


class HorizontalScrollableFrame(ttk.Frame):
    """A horizontal scrolling container used by the row-order editor."""

    def __init__(self, parent, height=300):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, height=height, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="ew")
        scrollbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        scrollbar.grid(row=1, column=0, sticky="ew")
        self.canvas.configure(xscrollcommand=scrollbar.set)
        self.content = ttk.Frame(self.canvas, padding=6)
        self.window = self.canvas.create_window(
            (0, 0), window=self.content, anchor="nw"
        )
        self._wheel_bound = set()
        self.content.bind("<Configure>", self._on_content_configure)
        self.canvas.bind("<Enter>", self._focus_for_wheel)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(sequence, self._wheel)
        self._bind_wheel_tree(self.content)

    def _on_content_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._bind_wheel_tree(self.content)

    def _bind_wheel_tree(self, widget):
        name = str(widget)
        if name not in self._wheel_bound:
            widget.bind("<Enter>", self._focus_for_wheel, add="+")
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, self._wheel, add="+")
            self._wheel_bound.add(name)
        for child in widget.winfo_children():
            self._bind_wheel_tree(child)

    def _focus_for_wheel(self, _event=None):
        self.canvas.focus_set()

    def _wheel(self, event):
        number = getattr(event, "num", None)
        delta = getattr(event, "delta", 0)
        if number == 4 or (number is None and delta > 0):
            self.canvas.xview_scroll(-1, "units")
        else:
            self.canvas.xview_scroll(1, "units")
        return "break"
