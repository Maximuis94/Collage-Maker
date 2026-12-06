"""Standalone launcher for the modular collage application."""

from pathlib import Path
import sys
import tkinter as tk

from collage_app.gui import CollageCreatorFrame


def resource_path(filename):
    """Locate a resource both from source and a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / filename


def main():
    root = tk.Tk()
    icon = resource_path("collage.ico")
    if icon.exists():
        root.iconbitmap(default=str(icon))
    root.title("Collage Maker")
    root.geometry("1100x850")
    root.minsize(900, 700)
    CollageCreatorFrame(root).pack(fill="both", expand=True)
    root.mainloop()


if __name__ == "__main__":
    main()
