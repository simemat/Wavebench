from collections.abc import Callable
import threading

from typing import Any

import dearpygui.dearpygui as dpg

from wavebench.file import FileManager
from wavebench.node import Node
from wavebench.simulator import Simulator
from wavebench.ui.debug import DebugView
from wavebench.ui.editor import NodeEditor
from wavebench.ui.panels import PanelManager
from wavebench.ui.plot import GraphView
from wavebench.ui.theme import apply_scale, get_font
from wavebench.ui.toolbar import Toolbar, ToolbarItemType


class App:
    NODE_FACTORIES: dict[str, Callable[[], Node]] = {
        "Empty": Node.empty,
        "Const": lambda: Node.const(0.0),
        "Oscillating": Node.oscillating,
        "Low Pass Filter": Node.lpf,
        "Mixer": Node.mixer,
        "Shift": Node.shift,
        "Modulator": Node.modulator,
        "Demodulator": Node.demodulator,
        "Orbiting": Node.orbiting,
    }

    def open_sub_editor(self, node: Node):
        key = id(node.graph)
        existing = self.sub_editors.get(key)
        if existing is not None and dpg.does_item_exist(existing.window):
            dpg.focus_item(existing.window)
            return

        win = dpg.add_window(label=node.label, width=900, height=600, pos=(60, 60))
        editor = NodeEditor(
            node.graph,
            parent=win,
            node_factories=self.NODE_FACTORIES,
            on_expand=self.open_sub_editor,
            func_registry=self.simulator.func_registry,
        )
        editor.window = win

        def _on_close(sender, app_data, user_data):
            self.sub_editors.pop(key, None)
            dpg.delete_item(editor.handler_registry)
            dpg.delete_item(win)

        dpg.configure_item(win, on_close=_on_close)
        self.sub_editors[key] = editor

    def add_node(self, node: Node, tag=None):
        return self.editor.add_node(node, tag=tag)

    def add_func(self, id: str, func: Callable[..., Any]):
        self.simulator.add_func(id, func)

    def add_funcs(self, module):
        self.simulator.add_funcs(module)

    def connect(self, src, out, dst, inp):
        return self.editor.connect(src, out, dst, inp)

    def save(self):
        self.simulator.serialize()

    def load(self, data=None):
        if data is None:
            data = FileManager.deserialize()

        self.simulator.deserialize(
            data, self.simulator.func_registry, self.simulator.store.pattern_registry
        )

        # deserialize() rebuilds self.simulator.graph as a new object;
        # graph_view held a reference to the old one.
        self.graph_view.graph = self.simulator.graph

        for link in list(self.editor.link_edges.keys()):
            dpg.delete_item(link)
        self.editor.link_edges.clear()

        for ui in list(self.editor.dpg_node.values()):
            dpg.delete_item(ui)
        self.editor.dpg_node.clear()
        self.editor.pin_meta.clear()
        self.editor.id_to_ui.clear()

        self.editor.graph = self.simulator.graph
        self.editor._populate_from_graph()

    def add_pattern(self, name: str, pattern: Callable[..., Any]):
        self.simulator.store.add_pattern(name, pattern)

    def data_view(self):
        pass

    def toggle_graph_view(self, sender=None, app_data=None, user_data=None):
        if self.graph_view is None:
            return

        self.panels.toggle(self.graph_view)

    def toggle_debug_view(self, sender=None, app_data=None, user_data=None):
        if self.debug_view is None:
            return

        self.panels.toggle(self.debug_view)

    def toolbar_value_change(self, sender, app_data):
        item = self.toolbar.get_item(sender)
        if item == "start":
            self.simulator.start = float(app_data)
        elif item == "end":
            self.simulator.end = float(app_data)
        elif item == "sample_rate":
            self.simulator.fs = float(app_data)

    def __init__(
        self,
        start: float,
        end: float,
        fs: float = 10,
        label="App",
        scale: None | float = None,
    ):
        dpg.create_context()

        font = get_font(1.0)
        if font is not None:
            dpg.bind_font(font)

        if scale is not None:
            apply_scale(scale)

        self.window = dpg.add_window(label=label)
        self.toolbar = Toolbar(self.window)
        self.menu_bar = dpg.add_menu_bar(parent=self.window)

        self.simulator = Simulator(start=start, end=end, fs=fs, block_size=10000)

        self.editor = NodeEditor(
            self.simulator.graph,
            parent=self.window,
            node_factories=self.NODE_FACTORIES,
            on_expand=self.open_sub_editor,
            with_zoom_bar=False,
            func_registry=self.simulator.func_registry,
        )
        self.sub_editors: dict[int, NodeEditor] = {}

        self.panels = PanelManager(self.window, self.editor.node_editor)
        self.graph_view = GraphView(self.simulator.graph, self.simulator.store, self.window)
        self.debug_view = DebugView(self.simulator.graph)
        self._run_thread = None

        self.toolbar.add_item(
            ToolbarItemType.InputText,
            "start",
            self.toolbar_value_change,
            label="Start",
            value=self.simulator.start,
        )
        self.toolbar.add_item(
            ToolbarItemType.InputText,
            "end",
            self.toolbar_value_change,
            label="End",
            value=self.simulator.end,
        )
        self.toolbar.add_item(
            ToolbarItemType.InputText,
            "sample_rate",
            self.toolbar_value_change,
            label="Sample Rate",
            value=self.simulator.fs,
        )
        self.toolbar.add_item(ToolbarItemType.Button, "run", self.run, label="Run")
        self._build_zoom_bar()

        with dpg.menu(label="File", parent=self.menu_bar):
            dpg.add_menu_item(label="Save", callback=self.save)
            dpg.add_menu_item(label="Load", callback=self.load)
            dpg.add_menu_item(label="Import Project as Node")
            dpg.add_menu_item(label="Import Project as Nodes")

        with dpg.menu(label="View", parent=self.menu_bar):
            dpg.add_menu_item(
                label="Graph View", callback=self.toggle_graph_view, check=True
            )
            dpg.add_menu_item(
                label="Debug View", callback=self.toggle_debug_view, check=True
            )

    def _build_zoom_bar(self):
        with dpg.group(horizontal=True, parent=self.toolbar.toolbar):
            dpg.add_button(
                label="-", width=24, callback=self.editor._on_zoom, user_data=1 / 1.15
            )
            self.editor.zoom_label = dpg.add_text("100%")
            dpg.add_button(
                label="+", width=24, callback=self.editor._on_zoom, user_data=1.15
            )

    def run(self, sender=None, app_data=None, user_data=None):
        if self.simulator.running:
            return

        def _run():
            self.toolbar.update_item("run", label="Running..")
            try:
                self.simulator.run()
            finally:
                self.toolbar.update_item("run", label="Run")
            self.graph_view.update_data()
            self.debug_view.update_data()

        self._run_thread = threading.Thread(target=_run, daemon=True)
        self._run_thread.start()

        self.graph_view.update_data()
        self.debug_view.update_data()

    def start(self, title: str = "App Title", json_file: str | None = None):
        self.toolbar.update_item("start", value=self.simulator.start)
        self.toolbar.update_item("end", value=self.simulator.end)
        self.toolbar.update_item("sample_rate", value=self.simulator.fs)

        if json_file is not None:
            data = FileManager.get_file(json_file)
            self.load(data)

        self.editor._auto_layout(col_width=500, row_height=250)
        dpg.create_viewport(title=title)
        dpg.set_viewport_resize_callback(lambda: self.panels.resize())
        dpg.setup_dearpygui()
        dpg.show_viewport()
        dpg.set_primary_window(self.window, True)
        dpg.maximize_viewport()
        dpg.start_dearpygui()
        dpg.destroy_context()
