import json
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Any


class FileManager:
    @staticmethod
    def serialize(data: dict[str, Any]):
        try:
            graph_json = json.dumps(data)
        except TypeError as e:
            messagebox.showerror("Save failed", f"Could not serialize data: {e}")
            return None

        root = tk.Tk()
        root.withdraw()
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
        )
        root.destroy()

        if not path:
            return None

        try:
            with open(path, "w") as f:
                f.write(graph_json)
        except OSError as e:
            messagebox.showerror("Save failed", f"Could not write file: {e}")
            return None

        return path

    @staticmethod
    def deserialize():
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if not path:
            return None

        try:
            with open(path) as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            messagebox.showerror("Load failed", f"Could not read file: {e}")
            return None

    @staticmethod
    def get_file(path: str):
        try:
            with open(path) as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            messagebox.showerror("Load failed", f"Could not read file: {e}")
            return None
