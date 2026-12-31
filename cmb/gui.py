"""Cross-platform CMB editor and Minecraft Bedrock structure builder."""

import os
import re
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .compiler import compile_both_file, compile_file, compile_source
from .model import CMBError


WORKSPACE = Path(__file__).resolve().parents[1] / "workspace"
FILE_TYPES = [("CMB files", "*.cmb"), ("All files", "*")]
SYNTAX = [
    (r"\b(?:preload|first|last|int2|true|false|if|unless|and|as|at|asat|self|ON|OFF|TOGGLE)\b", "keyword"),
    (r"\b[RAUCI]:(?=\s)", "marker"),
    (r"\b\d+(?:\.\d+)?\b", "number"),
    (r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', "string"),
    (r"//[^\n]*", "comment"),
]


class CMBIDE:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.path: Path | None = None
        self.output_folder: Path | None = None
        self.custom_output = False
        self.dirty = False
        self.highlight_job: str | None = None
        self.tree_paths: dict[str, Path] = {}
        root.geometry("1040x690")
        root.minsize(760, 500)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._menu()
        self._widgets()
        self._shortcuts()
        self.refresh_workspace()
        self._title()
        self._cursor()

    def _menu(self) -> None:
        menu = tk.Menu(self.root)
        files = tk.Menu(menu, tearoff=False)
        for label, action in [("New", self.new_file), ("Open…", self.open_file),
                              ("Save", self.save_file), ("Save As…", self.save_as)]:
            files.add_command(label=label, command=action)
        files.add_separator()
        files.add_command(label="Choose Output Folder…", command=self.choose_output)
        files.add_command(label="Open Output Folder", command=self.open_output)
        files.add_separator()
        files.add_command(label="Quit", command=self.close)
        menu.add_cascade(label="File", menu=files)
        build = tk.Menu(menu, tearoff=False)
        build.add_command(label="Check CMB", command=self.check_source)
        build.add_command(label="Compile Full Structure", command=self.compile_full)
        build.add_command(label="Compile Towers Only", command=self.compile_towers)
        build.add_command(label="Compile Both Structures", command=self.compile)
        menu.add_cascade(label="Build", menu=build)
        self.root.configure(menu=menu)

    def _widgets(self) -> None:
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill="both", expand=True)
        toolbar = ttk.Frame(outer)
        toolbar.pack(fill="x", pady=(0, 8))
        for label, action in [("New", self.new_file), ("Open", self.open_file),
                              ("Save", self.save_file), ("Check", self.check_source),
                              ("Full", self.compile_full), ("Towers", self.compile_towers),
                              ("Compile both", self.compile)]:
            ttk.Button(toolbar, text=label, command=action).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Refresh files", command=self.refresh_workspace).pack(side="right")

        panes = ttk.PanedWindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        sidebar = ttk.Frame(panes)
        panes.add(sidebar, weight=1)
        ttk.Label(sidebar, text="WORKSPACE").pack(anchor="w", pady=(0, 6))
        self.tree = ttk.Treeview(sidebar, show="tree", selectmode="browse")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self._open_tree_item)
        self.tree.bind("<Return>", self._open_tree_item)

        right = ttk.Frame(panes)
        panes.add(right, weight=4)
        self.file_label = ttk.Label(right, text="Untitled.cmb")
        self.file_label.pack(anchor="w", pady=(0, 5))
        editor_frame = ttk.Frame(right)
        editor_frame.pack(fill="both", expand=True)
        editor_frame.rowconfigure(0, weight=1)
        editor_frame.columnconfigure(0, weight=1)
        font = ("Menlo" if sys.platform == "darwin" else "Consolas", 12)
        self.editor = tk.Text(editor_frame, undo=True, maxundo=-1, wrap="none", font=font,
                              bg="#1e2430", fg="#e7edf5", insertbackground="#ffffff",
                              selectbackground="#375b84", padx=12, pady=10)
        self.editor.grid(row=0, column=0, sticky="nsew")
        yscroll = ttk.Scrollbar(editor_frame, orient="vertical", command=self.editor.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll = ttk.Scrollbar(editor_frame, orient="horizontal", command=self.editor.xview)
        xscroll.grid(row=1, column=0, sticky="ew")
        self.editor.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        for tag, color in {"keyword": "#86b9ff", "marker": "#ffd082", "number": "#c4a7ff",
                           "string": "#a6dfab", "comment": "#8493a5"}.items():
            self.editor.tag_configure(tag, foreground=color)
        self.editor.tag_configure("error", background="#653341")
        self.editor.bind("<<Modified>>", self._modified)
        self.editor.bind("<KeyRelease>", self._cursor)
        self.editor.bind("<ButtonRelease-1>", self._cursor)

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(8, 0))
        ttk.Label(bottom, text="PROBLEMS / OUTPUT").pack(anchor="w")
        self.problems = tk.Listbox(bottom, height=3, activestyle="none")
        self.problems.pack(fill="x", pady=(4, 5))
        self.problems.bind("<Double-1>", self._jump_to_error)
        row = ttk.Frame(bottom)
        row.pack(fill="x")
        self.status = tk.StringVar(value="Open a .cmb file or create a new one.")
        ttk.Label(row, textvariable=self.status).pack(side="left")
        self.cursor = tk.StringVar()
        ttk.Label(row, textvariable=self.cursor).pack(side="right")

    def _shortcuts(self) -> None:
        for modifier in ("Command", "Control"):
            for key, action in [("n", self.new_file), ("o", self.open_file),
                                ("s", self.save_file), ("Shift-s", self.save_as),
                                ("k", self.check_source),
                                ("b", self.compile)]:
                self.root.bind_all(f"<{modifier}-{key}>", lambda _event, fn=action: self._shortcut(fn))

    @staticmethod
    def _shortcut(action):
        action()
        return "break"

    def _text(self) -> str:
        return self.editor.get("1.0", "end-1c")

    def _set_text(self, value: str) -> None:
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", value)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.dirty = False
        self._highlight()
        self._clear_problems()
        self._title()

    def _modified(self, _event=None) -> None:
        if self.editor.edit_modified():
            self.dirty = True
            self.editor.edit_modified(False)
            self._title()
            if self.highlight_job is not None:
                self.root.after_cancel(self.highlight_job)
            self.highlight_job = self.root.after(180, self._highlight)

    def _highlight(self) -> None:
        self.highlight_job = None
        source = self._text()
        for _, tag in SYNTAX:
            self.editor.tag_remove(tag, "1.0", "end")
        for expression, tag in SYNTAX:
            for match in re.finditer(expression, source):
                self.editor.tag_add(tag, f"1.0+{match.start()}c", f"1.0+{match.end()}c")

    def _title(self) -> None:
        name = self.path.name if self.path else "Untitled.cmb"
        self.root.title(f"CMB IDE — {name}{' *' if self.dirty else ''}")
        self.file_label.configure(text=str(self.path) if self.path else name)

    def _cursor(self, _event=None) -> None:
        line, column = self.editor.index("insert").split(".")
        self.cursor.set(f"Line {line}, Col {int(column) + 1}")

    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("Unsaved changes", "Save changes before continuing?", parent=self.root)
        return False if answer is None else self.save_file() if answer else True

    def new_file(self) -> None:
        if self._confirm_discard():
            self.path = None
            self.output_folder = None
            self.custom_output = False
            self._set_text("")
            self.status.set("New CMB file. Save it in a workspace project folder.")
            self.editor.focus_set()

    def open_file(self) -> None:
        initial = self.path.parent if self.path else WORKSPACE
        selected = filedialog.askopenfilename(parent=self.root, title="Open CMB file",
                                               filetypes=FILE_TYPES,
                                               initialdir=str(initial if initial.is_dir() else Path.home()))
        if selected:
            self.load_file(Path(selected))

    def load_file(self, path: Path) -> bool:
        if not self._confirm_discard():
            return False
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            messagebox.showerror("Open failed", str(error), parent=self.root)
            return False
        self.path = path
        if not self.custom_output:
            self.output_folder = path.parent / "build"
        self._set_text(source)
        self.status.set(f"Opened {path.name}")
        self.editor.mark_set("insert", "1.0")
        self.editor.focus_set()
        return True

    def save_file(self) -> bool:
        if self.path is None:
            return self.save_as()
        try:
            self.path.write_text(self._text(), encoding="utf-8")
        except OSError as error:
            messagebox.showerror("Save failed", str(error), parent=self.root)
            return False
        self.dirty = False
        self.editor.edit_modified(False)
        self._title()
        self.refresh_workspace()
        self.status.set(f"Saved {self.path.name}")
        return True

    def save_as(self) -> bool:
        selected = filedialog.asksaveasfilename(parent=self.root, title="Save CMB file",
                                                defaultextension=".cmb", filetypes=FILE_TYPES,
                                                initialdir=str(WORKSPACE if WORKSPACE.is_dir() else Path.home()),
                                                initialfile=self.path.name if self.path else "NewProject.cmb")
        if not selected:
            return False
        old_path = self.path
        self.path = Path(selected)
        if not self.save_file():
            self.path = old_path
            self._title()
            return False
        if not self.custom_output:
            self.output_folder = self.path.parent / "build"
        return True

    def _clear_problems(self) -> None:
        self.problems.delete(0, "end")
        self.editor.tag_remove("error", "1.0", "end")

    def _show_error(self, error: Exception) -> None:
        self._clear_problems()
        if isinstance(error, CMBError):
            line, column = error.location.line, error.location.column
            message = f"Line {line}, column {column}: {error.message}"
            self.editor.tag_add("error", f"{line}.0", f"{line}.end")
            self.editor.mark_set("insert", f"{line}.{max(0, column - 1)}")
            self.editor.see("insert")
            self._cursor()
        else:
            message = str(error)
        self.problems.insert("end", message)
        self.status.set("Build failed. Double-click a problem to jump to it.")

    def _jump_to_error(self, _event=None) -> None:
        selection = self.problems.curselection()
        if selection:
            match = re.match(r"Line (\d+), column (\d+):", self.problems.get(selection[0]))
            if match:
                self.editor.mark_set("insert", f"{match.group(1)}.{int(match.group(2)) - 1}")
                self.editor.see("insert")
                self.editor.focus_set()
                self._cursor()

    def check_source(self) -> None:
        self._clear_problems()
        try:
            source = self._text()
            compile_source(source)
            compile_source(source, towers_only=True)
        except (CMBError, ValueError, OSError) as error:
            self._show_error(error)
        else:
            self.status.set("CMB check passed for both layouts. No files written.")

    def compile(self) -> None:
        if not self.save_file():
            return
        self._clear_problems()
        try:
            full, towers = compile_both_file(self.path, self.output_folder)
        except (CMBError, ValueError, OSError) as error:
            self._show_error(error)
        else:
            self.output_folder = full.parent
            self.status.set(f"Built {full.name} and {towers.name}")
            self.problems.insert("end", str(full))
            self.problems.insert("end", str(towers))

    def compile_full(self) -> None:
        self._compile_one(towers_only=False)

    def compile_towers(self) -> None:
        self._compile_one(towers_only=True)

    def _compile_one(self, *, towers_only: bool) -> None:
        if not self.save_file():
            return
        self._clear_problems()
        folder = self.output_folder or self.path.parent / "build"
        name = self.path.stem + ("_towers" if towers_only else "") + ".mcstructure"
        try:
            _, output = compile_file(self.path, folder / name, towers_only=towers_only)
        except (CMBError, ValueError, OSError) as error:
            self._show_error(error)
        else:
            self.output_folder = output.parent
            self.status.set(f"Built {output.name}")
            self.problems.insert("end", str(output))

    def choose_output(self) -> None:
        initial = self.output_folder or WORKSPACE
        selected = filedialog.askdirectory(parent=self.root, title="Choose output folder",
                                           initialdir=str(initial if initial.is_dir() else Path.home()))
        if selected:
            self.output_folder = Path(selected)
            self.custom_output = True
            self.status.set(f"Output folder: {selected}")

    def open_output(self) -> None:
        folder = self.output_folder
        if folder is None or not folder.is_dir():
            self.status.set("Compile a file first to create its output folder.")
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            elif sys.platform == "win32":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except OSError as error:
            self._show_error(error)

    def refresh_workspace(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.tree_paths.clear()
        WORKSPACE.mkdir(exist_ok=True)
        root_item = self.tree.insert("", "end", text="workspace", open=True)
        self.tree_paths[root_item] = WORKSPACE

        def add_folder(parent: str, folder: Path) -> None:
            for path in sorted(folder.iterdir(), key=lambda item: (item.is_file(), item.name.lower())):
                if path.name.startswith(".") or path.name == "build":
                    continue
                if path.is_dir():
                    item = self.tree.insert(parent, "end", text=path.name, open=True)
                    self.tree_paths[item] = path
                    add_folder(item, path)
                elif path.suffix.lower() == ".cmb":
                    item = self.tree.insert(parent, "end", text=path.name)
                    self.tree_paths[item] = path

        add_folder(root_item, WORKSPACE)

    def _open_tree_item(self, _event=None) -> None:
        selection = self.tree.selection()
        if selection:
            path = self.tree_paths.get(selection[0])
            if path and path.is_file():
                self.load_file(path)

    def close(self) -> None:
        if self._confirm_discard():
            self.root.destroy()


def main() -> None:
    root = tk.Tk()
    CMBIDE(root)
    root.mainloop()


if __name__ == "__main__":
    main()
