# Collage Maker

A standalone desktop application for creating carefully cropped photo collages and exporting them as PowerPoint presentations. A guided wizard keeps photo selection, row assignment, layout, and crop confirmation in sync.

## Features

- Add images from folders or individual files, across multiple selections.
- Review filenames and thumbnails, and remove individual photos.
- Choose landscape or portrait page orientation.
- Create 1–8 rows, limited by the number of supplied photos.
- Assign photos with per-photo row radio buttons or distribute them automatically.
- Use any number of photos per row, provided every row contains at least one.
- Reorder photos and allocate relative horizontal widths.
- Crop every photo non-destructively for its exact slot aspect ratio.
- Drag to reposition a crop; use the mouse wheel or slider to zoom.
- Export a one-slide `.pptx` presentation.
- Optionally export a `.png` through Microsoft PowerPoint on Windows.
- Customize page dimensions, margins, gaps, and background color.

Original photos are never modified.

## Requirements

- Python 3.10 or newer.
- Windows is recommended for building and distributing the executable.
- PowerPoint creation requires no Microsoft Office installation.
- Optional PNG export requires Windows and an installed copy of Microsoft PowerPoint.

## Set up on Windows

Open PowerShell in this repository's folder and run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the application:

```powershell
.\.venv\Scripts\python.exe collage_gui.py
```

## Run on macOS or Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python collage_gui.py
```

The optional PowerPoint PNG export is unavailable on these platforms; PPTX generation works normally.

## Using the wizard

1. **Photos:** select a landscape or portrait page, then add folders or individual image files. Combine as many selections as needed and remove unwanted photos with the ✕ button.
2. **Rows:** choose the number of rows and assign every photo using its radio buttons. **Automatisch verdelen** distributes the photos automatically. Every row must contain at least one photo.
3. **Layout:** for each row, arrange the photo order and adjust relative widths. Percentages are normalized to 100%. Select each photo, position and zoom its crop, and click **Uitsnede akkoord**. Changing the order, widths, orientation, or a confirmed crop requires renewed confirmation.
4. **Create:** choose the output filename and optional export settings, then create the collage.

By default, output is written to an `output` folder beside the application launch directory. An absolute output path can also be selected.

## Build a Windows executable

Install PyInstaller into the same virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
```

Run this command as a single line from the repository folder:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name "CollageMaker" --hidden-import=pythoncom --hidden-import=win32com.client collage_gui.py
```

The executable is created at `dist\CollageMaker.exe`.

### Add an application icon

Place a valid Windows icon named `collage.ico` beside `collage_gui.py`. The launcher uses it for the Tkinter window when the file is present.

Build with both the executable icon and the bundled runtime icon:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name "CollageMaker" --icon="collage.ico" --add-data "collage.ico;." --hidden-import=pythoncom --hidden-import=win32com.client collage_gui.py
```

`--icon` sets the icon of the `.exe` file. `--add-data` includes the same file so the running application can use it for its window and taskbar icon.

To convert a square PNG with Pillow:

```powershell
.\.venv\Scripts\python.exe -c "from PIL import Image; Image.open('icon.png').convert('RGBA').save('collage.ico', format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
```

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The suite covers source discovery, layout calculations, arbitrary row plans, crop geometry, portrait orientation, radio-button assignment, reordering, wheel zoom, PowerPoint generation, and the complete wizard workflow. GUI tests require an available Tk display; they are skipped when no display is available.

## Project structure

```text
collage_gui.py              Standalone application launcher
collage_app/
    gui.py                 Four-step Tkinter wizard
    crop_editor.py         Interactive crop editor
    wizard_widgets.py      Thumbnails and scrolling widgets
    models.py              Options, crop transforms, and row plans
    layout.py              Shared page and slot geometry
    imaging.py             EXIF handling and non-destructive cropping
    powerpoint.py          PowerPoint generation
    exporters.py           Optional PowerPoint PNG export
    service.py             GUI-independent application service
    sources.py             File and folder image discovery
tests/
    test_collage_app.py     Core and export regression tests
    test_wizard_gui.py      Guided-workflow GUI tests
requirements.txt           Minimal runtime dependencies
LICENSE                    MIT license
```

## License

MIT. See [LICENSE](LICENSE).
