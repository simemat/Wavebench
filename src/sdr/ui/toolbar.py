from enum import Enum
from collections.abc import Callable

import dearpygui.dearpygui as dpg


class ToolbarItemType(Enum):
    Button = "button"
    InputText = "input_text"


class Toolbar:
    def __init__(self, window):
        self.items: dict[str | int, int] = {}
        self.toolbar_window = dpg.add_child_window(width=-1, height=50, parent=window)
        self.toolbar = dpg.add_group(horizontal=True, parent=self.toolbar_window)

    def add_item(
        self,
        type: ToolbarItemType,
        id: int | str,
        callback,
        label: None | str = None,
        width=80,
        value=None,
    ):
        if type == ToolbarItemType.Button:
            self.items[id] = dpg.add_button(
                label=label, width=width, parent=self.toolbar, callback=callback
            )
        elif type == ToolbarItemType.InputText:
            if label is not None:
                dpg.add_text(label, parent=self.toolbar)
            self.items[id] = dpg.add_input_text(
                width=width, parent=self.toolbar, callback=callback, default_value=value
            )

    def get_item(self, dpg_id: int | str):
        for k, v in self.items.items():
            if dpg_id == v:
                return k

        return None

    def update_item(
        self,
        item: int | str,
        label: str | None = None,
        value: float | str | None = None,
    ):
        i = self.items.get(item)
        if i is None:
            return -1

        if label is not None:
            dpg.configure_item(i, label=label)

        if value is not None:
            dpg.configure_item(i, default_value=value)
