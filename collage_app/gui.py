"""Guided, embeddable Tkinter workflow for building photo collages."""

from dataclasses import dataclass, field, replace
from datetime import datetime
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from .crop_editor import CropEditorFrame
from .layout import ImagePlacement, build_row_layout
from .models import CollageOptions, Margins, RowPlan
from .service import CollageService, available_output_path
from .sources import resolve_image_paths
from .wizard_widgets import (
    HorizontalScrollableFrame,
    ScrollableFrame,
    make_thumbnail,
)

MAX_ROWS = 8
IMAGE_FILETYPES = [
    ("Afbeeldingsbestanden", "*.jpg *.jpeg *.png *.gif *.bmp"),
    ("Alle bestanden", "*.*"),
]
STEP_NAMES = ("Foto's", "Rijen", "Indeling", "Maken")


@dataclass
class RowEditorState:
    images: list[Path]
    weights: list[float] = field(default_factory=list)
    reviewed: set[str] = field(default_factory=set)

    def __post_init__(self):
        if not self.weights:
            self.weights = [1.0] * len(self.images)


class CollageCreatorFrame(ttk.Frame):
    """A four-step collage wizard suitable for a window or another container."""

    def __init__(self, parent, working_directory=None, on_log=None):
        super().__init__(parent, padding=10)
        self.working_directory = Path(working_directory or Path.cwd())
        self.output_directory = self.working_directory / "output"
        self.on_log = on_log
        self.service = CollageService()
        self._events = queue.Queue()
        self._busy = False
        self._thumbnails = []

        self.images: list[Path] = []
        self.crops = {}
        self.assignments: dict[str, int] = {}
        self.row_count = 0
        self.row_states: list[RowEditorState] = []
        self.current_row = 0
        self.current_step = 0

        self.source_var = tk.StringVar()
        self.output_file = tk.StringVar()
        self.open_folder_upon_completion = tk.BooleanVar(value=True)
        self.do_not_overwrite = tk.BooleanVar(value=False)
        self.export_image = tk.BooleanVar(value=True)
        self.orientation_var = tk.StringVar(value="landscape")
        self.page_width = tk.DoubleVar(value=10.0)
        self.page_height = tk.DoubleVar(value=7.5)
        self.margin_top = tk.DoubleVar(value=0.5)
        self.margin_bottom = tk.DoubleVar(value=0.5)
        self.margin_left = tk.DoubleVar(value=0.5)
        self.margin_right = tk.DoubleVar(value=0.5)
        self.row_gap = tk.DoubleVar(value=0.1)
        self.column_gap = tk.DoubleVar(value=0.1)
        self.bg_color = "#FFFFFF"

        self._build_shell()
        self._reset_output()
        self._show_step(0)
        self.after(50, self._poll_events)

    def _build_shell(self):
        self.stepper = ttk.Frame(self)
        self.stepper.pack(fill="x", padx=4, pady=(0, 10))
        self.step_labels = []
        for index, name in enumerate(STEP_NAMES):
            label = ttk.Label(self.stepper, text=f"{index + 1}. {name}")
            label.pack(side="left", padx=(0, 24))
            self.step_labels.append(label)

        self.content = ttk.Frame(self)
        self.content.pack(fill="both", expand=True)

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", pady=(10, 0))
        self.progress = ttk.Progressbar(bottom, mode="indeterminate")
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.back_button = ttk.Button(bottom, text="Vorige stap", command=self._go_back)
        self.back_button.pack(side="left", padx=(0, 6))
        self.next_button = ttk.Button(bottom, text="Volgende stap", command=self._go_next)
        self.next_button.pack(side="right")

    def _clear_content(self):
        for child in self.content.winfo_children():
            child.destroy()
        self._thumbnails = []

    def _show_step(self, index):
        self.current_step = index
        self._clear_content()
        for step_index, label in enumerate(self.step_labels):
            prefix = "●" if step_index == index else "○"
            label.configure(
                text=f"{prefix} {step_index + 1}. {STEP_NAMES[step_index]}",
                foreground="#0E639C" if step_index == index else "#666666",
            )
        self.back_button.configure(state="normal" if index else "disabled")
        self.next_button.configure(state="normal")

        if index == 0:
            self._build_photo_step()
        elif index == 1:
            self._build_row_assignment_step()
        elif index == 2:
            self._build_row_editor_step()
        else:
            self._build_generate_step()

    @staticmethod
    def _title(parent, text, subtitle=None):
        ttk.Label(parent, text=text, font=("TkDefaultFont", 13, "bold")).pack(
            anchor="w", pady=(2, 2)
        )
        if subtitle:
            ttk.Label(parent, text=subtitle, foreground="#666666").pack(
                anchor="w", pady=(0, 10)
            )

    def _thumbnail(self, parent, path, size=(150, 95)):
        try:
            image = make_thumbnail(path, size)
        except Exception:
            ttk.Label(parent, text="Geen voorbeeld").pack(pady=20)
            return
        self._thumbnails.append(image)
        ttk.Label(parent, image=image).pack()

    def _build_photo_step(self):
        self._title(
            self.content,
            "Stap 1 — Foto's selecteren",
            "Voeg een map of afzonderlijke foto's toe. Je kunt meerdere selecties combineren.",
        )
        picker = ttk.Frame(self.content)
        picker.pack(fill="x", pady=(0, 8))
        picker.columnconfigure(0, weight=1)
        ttk.Entry(picker, textvariable=self.source_var).grid(
            row=0, column=0, sticky="ew", padx=(0, 6)
        )
        ttk.Button(
            picker, text="Map toevoegen", command=self._browse_folder
        ).grid(row=0, column=1, padx=3)
        ttk.Button(
            picker, text="Bestanden toevoegen", command=self._browse_files
        ).grid(row=0, column=2, padx=3)
        ttk.Button(
            picker, text="Pad toevoegen", command=self._add_typed_path
        ).grid(row=0, column=3, padx=3)

        orientation = ttk.LabelFrame(
            self.content, text="Paginaoriëntatie", padding=6
        )
        orientation.pack(fill="x", pady=(0, 8))
        ttk.Radiobutton(
            orientation,
            text="Liggend",
            value="landscape",
            variable=self.orientation_var,
            command=self._orientation_changed,
        ).pack(side="left", padx=(0, 15))
        ttk.Radiobutton(
            orientation,
            text="Staand",
            value="portrait",
            variable=self.orientation_var,
            command=self._orientation_changed,
        ).pack(side="left")

        self.photo_scroll = ScrollableFrame(self.content)
        self.photo_scroll.pack(fill="both", expand=True)
        self._refresh_photo_cards()
        self.next_button.configure(
            text="Volgende stap", state="normal" if self.images else "disabled"
        )

    def _orientation_changed(self):
        width = self.page_width.get()
        height = self.page_height.get()
        portrait = self.orientation_var.get() == "portrait"
        if (portrait and width > height) or (not portrait and height > width):
            self.page_width.set(height)
            self.page_height.set(width)
            for state in self.row_states:
                state.reviewed.clear()

    def _refresh_photo_cards(self):
        container = self.photo_scroll.content
        for child in container.winfo_children():
            child.destroy()
        self._thumbnails = []
        if not self.images:
            ttk.Label(
                container, text="Nog geen foto's toegevoegd.", foreground="#666666"
            ).grid(row=0, column=0, sticky="w", padx=6, pady=6)
            return
        for index, path in enumerate(self.images):
            card = ttk.LabelFrame(container, padding=6)
            card.grid(
                row=index // 4, column=index % 4, padx=6, pady=6, sticky="n"
            )
            header = ttk.Frame(card)
            header.pack(fill="x", pady=(0, 4))
            ttk.Label(header, text=path.name, wraplength=110).pack(
                side="left", fill="x", expand=True
            )
            ttk.Button(
                header,
                text="✕",
                width=3,
                command=lambda idx=index: self._remove_image(idx),
            ).pack(side="right")
            self._thumbnail(card, path)

    def _browse_folder(self):
        folder = filedialog.askdirectory(
            title="Selecteer afbeeldingenmap",
            initialdir=str(self.working_directory),
            parent=self,
        )
        if folder:
            self._add_source(folder)

    def _browse_files(self):
        files = filedialog.askopenfilenames(
            title="Selecteer afbeeldingen",
            filetypes=IMAGE_FILETYPES,
            initialdir=str(self.working_directory),
            parent=self,
        )
        if files:
            self._add_source(list(files))

    def _add_typed_path(self):
        if self.source_var.get().strip():
            self._add_source(self.source_var.get())

    def _add_source(self, source):
        try:
            found = resolve_image_paths(source)
        except ValueError as error:
            messagebox.showerror("Ongeldig pad", str(error), parent=self)
            return
        existing = {str(path) for path in self.images}
        new_images = []
        for path in found:
            resolved = path.resolve()
            if str(resolved) not in existing:
                new_images.append(resolved)
                existing.add(str(resolved))
        self.images.extend(new_images)
        self.source_var.set("")
        self.row_states = []
        self._refresh_photo_cards()
        self.next_button.configure(state="normal" if self.images else "disabled")
        self._log(f"{len(new_images)} foto('s) toegevoegd; {len(self.images)} totaal.")
        if not found:
            messagebox.showinfo(
                "Foto's", "Geen ondersteunde afbeeldingen gevonden.", parent=self
            )

    def _remove_image(self, index):
        path = self.images.pop(index)
        key = str(path)
        self.assignments.pop(key, None)
        self.crops.pop(key, None)
        self.row_states = []
        self._refresh_photo_cards()
        self.next_button.configure(state="normal" if self.images else "disabled")

    def _build_row_assignment_step(self):
        if not self.row_count:
            self.row_count = min(2, len(self.images))
        self.row_count = min(self.row_count, len(self.images))
        self.assignments = {
            key: row for key, row in self.assignments.items() if row <= self.row_count
        }
        self._title(
            self.content,
            "Stap 2 — Foto's aan rijen toewijzen",
            "Kies 1–8 rijen en geef elke foto een rijnummer. Elke rij moet minstens één foto bevatten.",
        )
        controls = ttk.Frame(self.content)
        controls.pack(fill="x", pady=(0, 8))
        ttk.Label(controls, text="Aantal rijen:").pack(side="left", padx=(0, 8))
        self.row_buttons = []
        for number in range(1, MAX_ROWS + 1):
            button = ttk.Button(
                controls,
                text=f"✓ {number}" if number == self.row_count else str(number),
                command=lambda n=number: self._set_row_count(n),
                state="normal" if number <= len(self.images) else "disabled",
                width=5,
            )
            button.pack(side="left", padx=2)
            self.row_buttons.append(button)
        ttk.Button(
            controls, text="Automatisch verdelen", command=self._auto_assign_rows
        ).pack(side="right")

        self.assignment_scroll = ScrollableFrame(self.content)
        self.assignment_scroll.pack(fill="both", expand=True)
        self._refresh_assignment_cards()
        self._update_row_assignment_next()

    def _set_row_count(self, count):
        self.row_count = count
        self.assignments = {
            key: row for key, row in self.assignments.items() if row <= count
        }
        self.row_states = []
        for number, button in enumerate(self.row_buttons, start=1):
            button.configure(text=f"✓ {number}" if number == count else str(number))
        self._refresh_assignment_cards()
        self._update_row_assignment_next()

    def _refresh_assignment_cards(self):
        container = self.assignment_scroll.content
        for child in container.winfo_children():
            child.destroy()
        self._thumbnails = []
        self.assignment_vars = {}
        for index, path in enumerate(self.images):
            key = str(path)
            card = ttk.LabelFrame(container, padding=6)
            card.grid(row=index // 4, column=index % 4, padx=6, pady=6, sticky="n")
            self._thumbnail(card, path, size=(150, 90))
            ttk.Label(card, text=path.name, wraplength=150).pack(pady=(4, 3))
            ttk.Label(card, text="Rijnummer:").pack(anchor="w")
            radio_grid = ttk.Frame(card)
            radio_grid.pack(anchor="w")
            row_variable = tk.IntVar(value=self.assignments.get(key, 0))
            self.assignment_vars[key] = row_variable
            for row in range(1, self.row_count + 1):
                ttk.Radiobutton(
                    radio_grid,
                    text=str(row),
                    value=row,
                    variable=row_variable,
                    command=lambda p=path, variable=row_variable: self._assign_row(
                        p, variable
                    ),
                ).grid(
                    row=(row - 1) // 4,
                    column=(row - 1) % 4,
                    sticky="w",
                    padx=(0, 3),
                )

    def _assign_row(self, path, variable):
        self.assignments[str(path)] = variable.get()
        self.row_states = []
        self._update_row_assignment_next()

    def _auto_assign_rows(self):
        self.assignments = {
            str(path): index % self.row_count + 1
            for index, path in enumerate(self.images)
        }
        self.row_states = []
        self._refresh_assignment_cards()
        self._update_row_assignment_next()

    def _row_assignment_complete(self):
        if not self.row_count or len(self.assignments) != len(self.images):
            return False
        assigned_rows = [self.assignments.get(str(path)) for path in self.images]
        return all(row and 1 <= row <= self.row_count for row in assigned_rows) and set(
            assigned_rows
        ) == set(range(1, self.row_count + 1))

    def _update_row_assignment_next(self):
        self.next_button.configure(
            text="Volgende stap",
            state="normal" if self._row_assignment_complete() else "disabled",
        )

    def _prepare_row_states(self):
        old_states = self.row_states
        self.row_states = []
        for row_number in range(1, self.row_count + 1):
            images = [
                path
                for path in self.images
                if self.assignments.get(str(path)) == row_number
            ]
            previous = old_states[row_number - 1] if row_number <= len(old_states) else None
            if previous and previous.images == images:
                self.row_states.append(previous)
            else:
                self.row_states.append(RowEditorState(images))
        self.current_row = 0

    def _build_row_editor_step(self):
        state = self.row_states[self.current_row]
        self._title(
            self.content,
            f"Stap 3 — Rij {self.current_row + 1} van {self.row_count}",
            "Wijzig de volgorde en stel de breedteverhouding in; de percentages tellen samen altijd 100%. Controleer daarna elke uitsnede.",
        )
        self.row_progress_var = tk.StringVar()
        row_header = ttk.Frame(self.content)
        row_header.pack(fill="x", pady=(0, 4))
        ttk.Label(row_header, textvariable=self.row_progress_var).pack(side="left")
        ttk.Button(
            row_header, text="Gelijke breedtes", command=self._equalize_row
        ).pack(side="right")

        order_scroll = HorizontalScrollableFrame(self.content, height=220)
        order_scroll.pack(fill="x", pady=(0, 8))
        self.row_cards_container = order_scroll.content
        self._rebuild_row_cards()

        self.crop_editor = CropEditorFrame(
            self.content,
            get_images=lambda: state.images,
            get_placements=self._current_row_placements,
            crops=self.crops,
            on_change=self._crop_changed,
            on_confirm=self._confirm_crop,
        )
        self.crop_editor.pack(fill="both", expand=True)
        self._update_row_progress()

    def _rebuild_row_cards(self):
        for child in self.row_cards_container.winfo_children():
            child.destroy()
        self._thumbnails = []
        self.row_width_labels = []
        state = self.row_states[self.current_row]
        normalized = RowPlan(tuple(state.images), tuple(state.weights)).normalized_widths
        for index, path in enumerate(state.images):
            card = ttk.LabelFrame(self.row_cards_container, padding=5)
            card.grid(row=0, column=index, padx=5, pady=4, sticky="n")
            self._thumbnail(card, path, size=(130, 75))
            ttk.Label(card, text=path.name, wraplength=135).pack()
            navigation = ttk.Frame(card)
            navigation.pack(pady=2)
            ttk.Button(
                navigation,
                text="←",
                width=3,
                state="normal" if index else "disabled",
                command=lambda i=index: self._move_image(i, -1),
            ).pack(side="left", padx=2)
            ttk.Button(
                navigation,
                text="→",
                width=3,
                state="normal" if index < len(state.images) - 1 else "disabled",
                command=lambda i=index: self._move_image(i, 1),
            ).pack(side="left", padx=2)
            slider = ttk.Scale(
                card,
                from_=0.25,
                to=3.0,
                value=state.weights[index],
                command=lambda value, i=index: self._set_weight(i, value),
            )
            slider.pack(fill="x", padx=3)
            width_label = ttk.Label(card, text=f"Breedte: {normalized[index]:.0%}")
            width_label.pack()
            self.row_width_labels.append(width_label)

    def _set_weight(self, index, value):
        state = self.row_states[self.current_row]
        weight = float(value)
        if abs(state.weights[index] - weight) < 0.001:
            return
        state.weights[index] = weight
        self._row_geometry_changed()

    def _move_image(self, index, direction):
        state = self.row_states[self.current_row]
        other = index + direction
        state.images[index], state.images[other] = state.images[other], state.images[index]
        state.weights[index], state.weights[other] = state.weights[other], state.weights[index]
        self._row_geometry_changed(rebuild=True)

    def _equalize_row(self):
        state = self.row_states[self.current_row]
        state.weights = [1.0] * len(state.images)
        self._row_geometry_changed(rebuild=True)

    def _row_geometry_changed(self, rebuild=False):
        state = self.row_states[self.current_row]
        state.reviewed.clear()
        if rebuild:
            self._rebuild_row_cards()
        else:
            normalized = RowPlan(
                tuple(state.images), tuple(state.weights)
            ).normalized_widths
            for label, share in zip(self.row_width_labels, normalized):
                label.configure(text=f"Breedte: {share:.0%}")
        editor = getattr(self, "crop_editor", None)
        if editor is not None and editor.winfo_exists():
            if rebuild:
                # Reordering changes index-to-slot mapping. Refresh the image
                # list too, retaining the selected photo by its path.
                editor.refresh()
            else:
                editor.layout_changed()
        self._update_row_progress()

    def _current_row_placements(self):
        rows = [
            RowPlan(tuple(row.images), tuple(row.weights)) for row in self.row_states
        ]
        placements = build_row_layout(rows, self._read_options())
        offset = sum(len(row.images) for row in self.row_states[: self.current_row])
        count = len(self.row_states[self.current_row].images)
        return [
            ImagePlacement(
                placement.image_index - offset,
                placement.x,
                placement.y,
                placement.width,
                placement.height,
            )
            for placement in placements[offset : offset + count]
        ]

    def _crop_changed(self, key, _crop=None):
        state = self.row_states[self.current_row]
        state.reviewed.discard(key)
        self._update_row_progress()

    def _confirm_crop(self, key):
        state = self.row_states[self.current_row]
        state.reviewed.add(key)
        self._update_row_progress()
        for index, path in enumerate(state.images):
            if str(path) not in state.reviewed:
                self.crop_editor.select_photo(index)
                break

    def _update_row_progress(self):
        state = self.row_states[self.current_row]
        complete = len(state.reviewed) == len(state.images)
        self.row_progress_var.set(
            f"{len(state.reviewed)} van {len(state.images)} uitsneden akkoord"
        )
        self.next_button.configure(
            text=(
                "Naar collage maken"
                if self.current_row == self.row_count - 1
                else "Volgende rij"
            ),
            state="normal" if complete else "disabled",
        )

    def _build_generate_step(self):
        self._title(
            self.content,
            "Stap 4 — Collage maken",
            "Alle rijen en uitsneden zijn akkoord. Controleer de bestandsnaam en maak de collage.",
        )
        summary = ttk.LabelFrame(self.content, text="Samenvatting", padding=10)
        summary.pack(fill="x", pady=(0, 10))
        ttk.Label(
            summary,
            text=f"{len(self.images)} foto's · {self.row_count} rij(en) · alle uitsneden gecontroleerd",
            font=("TkDefaultFont", 11, "bold"),
        ).pack(anchor="w")
        for index, state in enumerate(self.row_states, start=1):
            ttk.Label(
                summary,
                text=f"Rij {index}: " + ", ".join(path.name for path in state.images),
                wraplength=900,
            ).pack(anchor="w", pady=(3, 0))

        output = ttk.LabelFrame(self.content, text="Uitvoer", padding=8)
        output.pack(fill="x", pady=(0, 10))
        output.columnconfigure(1, weight=1)
        ttk.Label(output, text="Bestandsnaam").grid(row=0, column=0, sticky="w")
        ttk.Entry(output, textvariable=self.output_file).grid(
            row=0, column=1, sticky="ew", padx=5
        )
        ttk.Button(output, text="Bladeren", command=self._browse_output).grid(
            row=0, column=2
        )
        ttk.Label(
            output, text=f"Map: {self.output_directory}", foreground="#666666"
        ).grid(row=1, column=1, columnspan=2, sticky="w", padx=5, pady=(5, 0))

        options = ttk.Frame(self.content)
        options.pack(fill="x", pady=(0, 10))
        ttk.Checkbutton(
            options,
            text="Uitvoermap openen na afloop",
            variable=self.open_folder_upon_completion,
        ).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(
            options,
            text="Bestaande bestanden niet overschrijven",
            variable=self.do_not_overwrite,
        ).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(
            options,
            text="Ook PNG exporteren (Windows + PowerPoint)",
            variable=self.export_image,
        ).pack(side="left")

        advanced = ttk.LabelFrame(self.content, text="Geavanceerde instellingen", padding=10)
        advanced.pack(fill="both", expand=True)
        fields = (
            ("Paginabreedte (inch)", self.page_width),
            ("Paginahoogte (inch)", self.page_height),
            ("Marge boven (inch)", self.margin_top),
            ("Marge onder (inch)", self.margin_bottom),
            ("Marge links (inch)", self.margin_left),
            ("Marge rechts (inch)", self.margin_right),
            ("Rijafstand (inch)", self.row_gap),
            ("Kolomafstand (inch)", self.column_gap),
        )
        for index, (label, variable) in enumerate(fields):
            row, column = divmod(index, 4)
            base = column * 2
            ttk.Label(advanced, text=label).grid(
                row=row, column=base, sticky="w", padx=(0, 4), pady=4
            )
            ttk.Entry(advanced, textvariable=variable, width=8).grid(
                row=row, column=base + 1, sticky="w", padx=(0, 15), pady=4
            )
        self.bg_label = ttk.Label(advanced, text=self.bg_color)
        self.bg_label.grid(row=2, column=0, sticky="w", pady=8)
        ttk.Button(advanced, text="Achtergrondkleur kiezen", command=self._choose_bg).grid(
            row=2, column=1, columnspan=2, sticky="w", pady=8
        )
        self.next_button.configure(text="Collage maken", state="normal")

    def _go_next(self):
        if self._busy:
            return
        if self.current_step == 0:
            if not self.images:
                return
            self.row_count = min(self.row_count or min(2, len(self.images)), len(self.images))
            self._show_step(1)
            return
        if self.current_step == 1:
            if not self._row_assignment_complete():
                messagebox.showwarning(
                    "Rijen",
                    "Geef elke foto een rij en zorg dat elke rij minstens één foto bevat.",
                    parent=self,
                )
                return
            self._prepare_row_states()
            self._show_step(2)
            return
        if self.current_step == 2:
            state = self.row_states[self.current_row]
            if len(state.reviewed) != len(state.images):
                messagebox.showwarning(
                    "Uitsneden", "Geef eerst akkoord voor elke uitsnede.", parent=self
                )
                return
            if self.current_row < self.row_count - 1:
                self.current_row += 1
                self._show_step(2)
            else:
                self._show_step(3)
            return
        self._create_collage()

    def _go_back(self):
        if self._busy:
            return
        if self.current_step == 3:
            self.current_row = self.row_count - 1
            self._show_step(2)
        elif self.current_step == 2:
            if self.current_row > 0:
                self.current_row -= 1
                self._show_step(2)
            else:
                self._show_step(1)
        elif self.current_step == 1:
            self._show_step(0)

    def _reset_output(self):
        self.output_file.set(f"collage_{datetime.now():%Y%m%d_%H%M%S}.pptx")

    def _browse_output(self):
        filename = filedialog.asksaveasfilename(
            parent=self,
            initialdir=str(self.output_directory),
            initialfile=Path(self.output_file.get()).name,
            defaultextension=".pptx",
            filetypes=[("PowerPoint-presentatie", "*.pptx")],
        )
        if filename:
            self.output_file.set(filename)

    def _read_options(self):
        margins = Margins(
            top=self.margin_top.get(),
            bottom=self.margin_bottom.get(),
            left=self.margin_left.get(),
            right=self.margin_right.get(),
        )
        return CollageOptions(
            output_file=self.output_directory / "placeholder.pptx",
            row_count=self.row_count,
            page_width=self.page_width.get(),
            page_height=self.page_height.get(),
            margins=margins,
            row_gap=self.row_gap.get(),
            column_gap=self.column_gap.get(),
            background_color=self.bg_color,
        )

    def _create_collage(self):
        if self._busy:
            return
        output = Path(self.output_file.get().strip())
        if not output.is_absolute():
            output = self.output_directory / output
        if self.do_not_overwrite.get():
            output = available_output_path(output)
        self.output_file.set(str(output))
        try:
            options = replace(self._read_options(), output_file=output)
        except (ValueError, tk.TclError) as error:
            messagebox.showerror("Ongeldige instellingen", str(error), parent=self)
            return
        rows = [
            RowPlan(tuple(state.images), tuple(state.weights))
            for state in self.row_states
        ]
        if any(len(state.reviewed) != len(state.images) for state in self.row_states):
            messagebox.showerror(
                "Uitsneden", "Niet alle uitsneden zijn gecontroleerd.", parent=self
            )
            return
        self._set_busy(True)
        crops = dict(self.crops)
        export_image = self.export_image.get()

        def work():
            try:
                result = self.service.create_from_rows(
                    rows, options, export_image=export_image, crops=crops
                )
                self._events.put(("success", result))
            except Exception as error:
                self._events.put(("error", error))

        threading.Thread(target=work, daemon=True).start()

    def _set_busy(self, busy):
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.next_button.configure(state=state)
        self.back_button.configure(state=state)
        if busy:
            self.progress.start(10)
        else:
            self.progress.stop()

    def _choose_bg(self):
        color = colorchooser.askcolor(color=self.bg_color, parent=self)[1]
        if color:
            self.bg_color = color
            self.bg_label.configure(text=color)

    def _on_success(self, result):
        self._set_busy(False)
        self.next_button.configure(text="Collage maken")
        self._log(f"Collage opgeslagen als {result.pptx_path}")
        if self.open_folder_upon_completion.get():
            self._open_folder(result.pptx_path.parent)
        messagebox.showinfo(
            "Collage gereed",
            f"De collage is opgeslagen als:\n{result.pptx_path}",
            parent=self,
        )

    def _poll_events(self):
        try:
            while True:
                kind, payload = self._events.get_nowait()
                if kind == "success":
                    self._on_success(payload)
                else:
                    self._set_busy(False)
                    self._log(f"Fout: {payload}")
                    messagebox.showerror("Fout", str(payload), parent=self)
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _open_folder(self, path):
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(path))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except OSError:
            pass

    def _log(self, message):
        if self.on_log:
            self.on_log(message)
