"""Small desktop front end for compiling both CMB structure layouts."""

import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .compiler import compile_both_file
from .model import CMBError


class CompilerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("CMB Compiler")
        self.root.geometry("660x420")
        self.root.minsize(540, 380)

        self.source = tk.StringVar()
        self.output_folder = tk.StringVar()
        self.status = tk.StringVar(value="Choose a .cmb file to get started.")
        self._custom_folder = False

        style = ttk.Style(root)
        style.configure("Title.TLabel", font=("TkDefaultFont", 17, "bold"))
        style.configure("Status.TLabel", font=("TkDefaultFont", 11))

        frame = ttk.Frame(root, padding=24)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)

        ttk.Label(frame, text="CMB Compiler", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(frame, text="Create the full structure and the packed tower structure.").grid(
            row=1, column=0, sticky="w", pady=(4, 22))

        ttk.Label(frame, text="CMB file").grid(row=2, column=0, sticky="w")
        file_row = ttk.Frame(frame)
        file_row.grid(row=3, column=0, sticky="ew", pady=(5, 16))
        file_row.columnconfigure(0, weight=1)
        ttk.Entry(file_row, textvariable=self.source).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(file_row, text="Browse…", command=self.choose_source).grid(row=0, column=1)

        ttk.Label(frame, text="Save files in").grid(row=4, column=0, sticky="w")
        folder_row = ttk.Frame(frame)
        folder_row.grid(row=5, column=0, sticky="ew", pady=(5, 18))
        folder_row.columnconfigure(0, weight=1)
        ttk.Entry(folder_row, textvariable=self.output_folder).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(folder_row, text="Choose…", command=self.choose_folder).grid(row=0, column=1)

        actions = ttk.Frame(frame)
        actions.grid(row=6, column=0, sticky="w")
        self.compile_button = ttk.Button(actions, text="Compile both", command=self.compile)
        self.compile_button.pack(side="left", padx=(0, 10))
        self.open_button = ttk.Button(actions, text="Open output folder", command=self.open_folder,
                                      state="disabled")
        self.open_button.pack(side="left")

        ttk.Separator(frame).grid(row=7, column=0, sticky="ew", pady=(22, 14))
        ttk.Label(frame, textvariable=self.status, style="Status.TLabel", wraplength=600,
                  justify="left").grid(row=8, column=0, sticky="nw")
        frame.rowconfigure(8, weight=1)

        root.bind("<Command-o>", lambda _event: self.choose_source())
        root.bind("<Control-o>", lambda _event: self.choose_source())

    def choose_source(self) -> None:
        workspace = Path(__file__).resolve().parents[1] / "workspace"
        selected = filedialog.askopenfilename(
            parent=self.root, title="Choose a CMB file",
            filetypes=[("CMB files", "*.cmb"), ("All files", "*")],
            initialdir=str(workspace if workspace.is_dir() else Path.home()),
        )
        if selected:
            self.source.set(selected)
            if not self._custom_folder:
                self.output_folder.set(str(Path(selected).parent / "build"))
            self.status.set("Ready to compile both structures.")
            self.open_button.configure(state="disabled")

    def choose_folder(self) -> None:
        initial = self.output_folder.get() or str(Path.home())
        selected = filedialog.askdirectory(parent=self.root, title="Choose output folder",
                                           initialdir=initial if Path(initial).is_dir() else str(Path.home()))
        if selected:
            self.output_folder.set(selected)
            self._custom_folder = True

    def compile(self) -> None:
        source = Path(self.source.get().strip()).expanduser()
        if not source.is_file() or source.suffix.lower() != ".cmb":
            self.status.set("Choose an existing .cmb file first.")
            return
        folder = Path(self.output_folder.get().strip()).expanduser() if self.output_folder.get().strip() else source.parent / "build"
        self.compile_button.configure(state="disabled")
        self.root.update_idletasks()
        try:
            full, towers = compile_both_file(source, folder)
        except (CMBError, ValueError, OSError) as error:
            if isinstance(error, CMBError):
                self.status.set(f"Line {error.location.line}, column {error.location.column}: {error.message}")
            else:
                self.status.set(f"Compile failed: {error}")
            self.open_button.configure(state="disabled")
        else:
            self.output_folder.set(str(folder))
            self.status.set(f"Done! Saved {full.name} and {towers.name} in {folder}")
            self.open_button.configure(state="normal")
        finally:
            self.compile_button.configure(state="normal")

    def open_folder(self) -> None:
        folder = Path(self.output_folder.get())
        if not folder.is_dir():
            self.status.set("The output folder no longer exists.")
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            elif sys.platform == "win32":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except OSError as error:
            self.status.set(f"Could not open the folder: {error}")


def main() -> None:
    root = tk.Tk()
    CompilerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
