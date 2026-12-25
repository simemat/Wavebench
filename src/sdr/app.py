from collections.abc import Callable
from graphlib import CycleError, TopologicalSorter
import threading

from typing import Any

import dearpygui.dearpygui as dpg

from sdr.file import FileManager
from sdr.graph import Edge, Graph
from sdr.node import Node, ParamType
from sdr.simulator import Simulator
from sdr.ui.debug import DebugView
from sdr.ui.panels import PanelManager
from sdr.ui.plot import GraphView
from sdr.ui.theme import apply_scale, node_zoom_theme, zoom_font
from sdr.ui.toolbar import Toolbar, ToolbarItemType


class App:
    NODE_FACTORIES: dict[str, Callable[[], Node]] = {
        "Const": lambda: Node.const(0.0),
        "Oscillating": Node.oscillating,
        "Low Pass Filter": Node.lpf,
        "Mixer": Node.mixer,
        "Shift": Node.shift,
        "BASK": Node.OOK_BASK,
        "Demodulate BASK": Node.demodulate_BASK,
    }

    def _mouse_callback(self, sender, app_data):
        if app_data == 0:
            self.handle_left_click()
        elif app_data == 1:
            self.handle_right_click()

    def get_hovered_node(self) -> list[tuple[Node, int]]:
        return [(n, id) for n, id in self.dpg_node.items() if dpg.is_item_hovered(id)]

    def handle_left_click(self):
        if not dpg.is_item_hovered(self.node_editor):
            return

        nodes = self.get_hovered_node()

        if len(nodes) == 0:
            return

        node, node_id = nodes[0]

        self.simulator.graph.handle_left_click(node, node_id)

    def handle_right_click(self):
        if not dpg.is_item_hovered(self.node_editor):
            return

        nodes = self.get_hovered_node()
        pos = dpg.get_mouse_pos(local=False)
        node, node_id = None, None
        if len(nodes) > 0:
            node, node_id = nodes[0]

        if (
            self.context_menu
            and dpg.does_item_exist(self.context_menu)
            and not dpg.is_item_hovered(self.context_menu)
        ):
            dpg.delete_item(self.context_menu)
            self.context_menu = None
            return

        with dpg.window(popup=True, pos=pos) as self.context_menu:
            with dpg.menu(label="New Node", parent=self.context_menu):
                for name in self.NODE_FACTORIES:
                    dpg.add_menu_item(
                        label=name,
                        user_data=(name, pos),
                        callback=self.on_new_node,
                    )

            if node is not None:
                dpg.add_button(label="Delete Node", parent=self.context_menu)

    def on_new_node(self, sender, app_data, user_data):
        name, pos = user_data
        node = self.NODE_FACTORIES[name]()
        ui = self.add_node(node)
        dpg.set_item_pos(ui, pos)

        if self.context_menu and dpg.does_item_exist(self.context_menu):
            dpg.delete_item(self.context_menu)
            self.context_menu = None

    def _delink_callback(self, sender, app_data):
        dpg.delete_item(app_data)
        e = self.link_edges.pop(app_data, None)
        if e is not None:
            self.simulator.graph.edges.discard(e)

    def _link_callback(self, sender, app_data):
        pin1, pin2 = app_data
        meta1 = self.pin_meta.get(pin1)
        meta2 = self.pin_meta.get(pin2)
        if meta1 is None or meta2 is None:
            return

        if meta1[2] == "out" and meta2[2] == "in":
            src_id, out_name, _ = meta1
            dst_id, inp_name, _ = meta2
        elif meta2[2] == "out" and meta1[2] == "in":
            src_id, out_name, _ = meta2
            dst_id, inp_name, _ = meta1
        else:
            return

        self.connect(src_id, out_name, dst_id, inp_name)

    def connect(self, src: Node | str, out: str, dst: Node | str, inp: str) -> Edge:
        e = self.simulator.graph.connect(src, out, dst, inp)
        src_ui, dst_ui = e.src, e.dst
        link = dpg.add_node_link(
            f"pin_out_{src_ui}_{out}", f"pin_in_{dst_ui}_{inp}", parent=self.node_editor
        )
        self.link_edges[link] = e
        return e

    def save(self):
        self.simulator.serialize()

    def load(self):
        self.simulator.deserialize(self.func_registry)
        old_nodes = dict(self.simulator.graph.nodes)
        old_edges = list(self.simulator.graph.edges)
        self.simulator.graph.nodes.clear()
        self.simulator.graph.edges.clear()

        id_map = {}
        for old_id, node in old_nodes.items():
            id_map[old_id] = self.add_node(node, tag=old_id)

        for e in old_edges:
            self.connect(id_map[e.src], e.out, id_map[e.dst], e.inp)

        self._auto_layout()

    def add_func(self, id: str, factory: Callable[[], Callable]):
        self.func_registry[id] = factory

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

        font = zoom_font(1.0)
        if font is not None:
            dpg.bind_font(font)

        if scale is not None:
            apply_scale(scale)

        self.window = dpg.add_window(label=label)
        self.toolbar = Toolbar(self.window)
        self.node_editor = dpg.add_node_editor(
            minimap=True,
            minimap_location=dpg.mvNodeMiniMap_Location_BottomRight,
            callback=self._link_callback,
            delink_callback=self._delink_callback,
            width=-1,
            height=-1,
            parent=self.window,
        )
        self.menu_bar = dpg.add_menu_bar(parent=self.window)
        self.panels = PanelManager(self.window, self.node_editor)
        self.dpg_node = {}
        self.pin_meta: dict[str, tuple[int | str, str, str]] = {}
        self.link_edges: dict[int | str, Edge] = {}
        self.func_registry: dict[str, Callable[[], Callable]] = {}
        self.simulator = Simulator(start=start, end=end, fs=fs, block_size=10000)
        self.graph_view = GraphView(self.simulator.store, self.window)
        self.debug_view = DebugView(self.simulator.graph)
        self._run_thread = None
        self.context_menu = None
        self.zoom = 1.0
        self._zoom_theme = None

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

        with dpg.handler_registry():
            dpg.add_mouse_click_handler(callback=self._mouse_callback)
            dpg.add_mouse_wheel_handler(callback=self._on_pan_wheel)
            for key, direction in (
                (dpg.mvKey_Left, (1, 0)),
                (dpg.mvKey_Right, (-1, 0)),
                (dpg.mvKey_Up, (0, 1)),
                (dpg.mvKey_Down, (0, -1)),
            ):
                dpg.add_key_down_handler(
                    key=key, callback=self._on_pan_key, user_data=direction
                )

    def _build_zoom_bar(self):
        with dpg.group(horizontal=True, parent=self.toolbar.toolbar):
            dpg.add_button(
                label="-", width=24, callback=self._on_zoom, user_data=1 / 1.15
            )
            dpg.add_text("100%", tag="zoom_label")
            dpg.add_button(label="+", width=24, callback=self._on_zoom, user_data=1.15)

    def _apply_node_theme(self):
        t = node_zoom_theme(self.zoom)
        dpg.bind_item_theme(self.node_editor, t)
        if self._zoom_theme is not None:
            dpg.delete_item(self._zoom_theme)
        self._zoom_theme = t

    PAN_SPEED = 30
    KEY_PAN_SPEED = 8

    def _pan(self, dx, dy):
        for ui in self.dpg_node.values():
            x, y = dpg.get_item_pos(ui)
            dpg.set_item_pos(ui, [x + dx, y + dy])

    def _on_pan_wheel(self, sender, app_data):
        if not dpg.is_item_hovered(self.node_editor):
            return

        if dpg.is_key_down(dpg.mvKey_LShift):
            self._pan(app_data * self.PAN_SPEED, 0)
        else:
            self._pan(0, -app_data * self.PAN_SPEED)

    def _on_pan_key(self, sender, app_data, user_data):
        if not dpg.is_item_hovered(self.node_editor):
            return

        dx, dy = user_data
        self._pan(dx * self.KEY_PAN_SPEED, dy * self.KEY_PAN_SPEED)

    def _param_width(self, attrs) -> int:
        return max(1, int((attrs.get("width") or 150) * self.zoom))

    def _bind_zoom_font(self, *uis):
        font = zoom_font(self.zoom)
        if font is None:
            return
        for ui in uis:
            dpg.bind_item_font(ui, font)

    def _on_zoom(self, sender, app_data, user_data):
        new_zoom = min(max(self.zoom * user_data, 0.4), 2.5)
        step = new_zoom / self.zoom
        if abs(step - 1.0) < 1e-9:
            return
        self.zoom = new_zoom

        positions = {ui: dpg.get_item_pos(ui) for ui in self.dpg_node.values()}
        if positions:
            cx = sum(p[0] for p in positions.values()) / len(positions)
            cy = sum(p[1] for p in positions.values()) / len(positions)
            for ui, (x, y) in positions.items():
                dpg.set_item_pos(ui, [cx + (x - cx) * step, cy + (y - cy) * step])

        for node, ui in self.dpg_node.items():
            for name, attrs in node.params.items():
                dpg.configure_item(f"param_{ui}_{name}", width=self._param_width(attrs))

        self._apply_node_theme()
        self._bind_zoom_font(*self.dpg_node.values())
        dpg.set_value("zoom_label", f"{round(self.zoom * 100)}%")

    def _on_param(self, sender, value, user_data):
        node, name = user_data
        node.params[name]["value"] = value

    def add_node(self, node: Node, tag=None) -> str:
        if tag is not None:
            ui = dpg.add_node(label=node.label, parent=self.node_editor, tag=tag)

        else:
            ui = dpg.add_node(label=node.label, parent=self.node_editor)

        node_id = self.simulator.graph.add_node(node, tag if tag is not None else ui)

        self.dpg_node[node] = ui

        for name in node.inputs:
            pin_tag = f"pin_in_{ui}_{name}"
            pin = dpg.add_node_attribute(
                label=name,
                parent=ui,
                attribute_type=dpg.mvNode_Attr_Input,
                tag=pin_tag,
            )
            self.pin_meta[pin_tag] = (ui, name, "in")
            dpg.add_text(name, parent=pin)

        for name, attrs in node.params.items():
            param_tag = f"param_{ui}_{name}"
            row = dpg.add_node_attribute(
                parent=ui, attribute_type=dpg.mvNode_Attr_Static
            )
            width = self._param_width(attrs)
            if attrs.get("type") == ParamType.String:
                dpg.add_input_text(
                    label=name,
                    parent=row,
                    default_value=attrs["value"],
                    tag=param_tag,
                    width=width,
                    user_data=(node, name),
                    callback=self._on_param,
                )
            else:
                dpg.add_input_float(
                    label=name,
                    parent=row,
                    default_value=attrs["value"],
                    step=0,
                    tag=param_tag,
                    width=width,
                    user_data=(node, name),
                    callback=self._on_param,
                )

        for name in node.outputs:
            pin_tag = f"pin_out_{ui}_{name}"
            pin = dpg.add_node_attribute(
                label=name,
                parent=ui,
                attribute_type=dpg.mvNode_Attr_Output,
                tag=pin_tag,
            )
            self.pin_meta[pin_tag] = (ui, name, "out")
            dpg.add_text(name, parent=pin)

        self._bind_zoom_font(ui)

        return node_id

    def _auto_layout(self, col_width=250, row_height=150, origin=(40, 40)):
        g = self.simulator.graph

        # which nodes feed each node
        deps: dict[Node, set[Node]] = {n: set() for n in g.nodes.values()}
        for e in g.edges:
            deps[g.nodes[e.dst]].add(g.nodes[e.src])

        try:
            order = list(TopologicalSorter(deps).static_order())
        except CycleError:
            order = list(deps)  # feedback loop: fall back to insertion order

        # column = longest path from any source
        depth: dict[Node, int] = {}
        for node in order:
            depth[node] = max((depth.get(s, -1) + 1 for s in deps[node]), default=0)

        # stack nodes vertically within each column
        rows: dict[int, int] = {}
        for node in order:
            col = depth[node]
            row = rows.get(col, 0)
            rows[col] = row + 1
            x = origin[0] + col * col_width
            y = origin[1] + row * row_height
            dpg.set_item_pos(self.dpg_node[node], [x, y])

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

    def start(self, title: str = "App Title"):
        self.toolbar.update_item("start", value=self.simulator.start)
        self.toolbar.update_item("end", value=self.simulator.end)
        self.toolbar.update_item("sample_rate", value=self.simulator.fs)

        self._auto_layout(col_width=500, row_height=250)
        dpg.create_viewport(title=title)
        dpg.set_viewport_resize_callback(lambda: self.panels.resize())
        dpg.setup_dearpygui()
        dpg.show_viewport()
        dpg.set_primary_window(self.window, True)
        dpg.maximize_viewport()
        dpg.start_dearpygui()
        dpg.destroy_context()
