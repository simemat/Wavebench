import json
import tkinter as tk
from tkinter import filedialog
from typing import Any


class FileManager:
    @staticmethod
    def serialize(data: dict[str, Any]):
        graph_json = json.dumps(data)
        root = tk.Tk()
        root.withdraw()
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
        )
        root.destroy()

        if not path:
            return

        with open(path, "w") as f:
            f.write(graph_json)

        return path

    @staticmethod
    def deserialize():
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if not path:
            return None

        with open(path) as f:
            return json.load(f)
