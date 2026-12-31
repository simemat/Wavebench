from collections.abc import Callable
from graphlib import CycleError, TopologicalSorter

import dearpygui.dearpygui as dpg

from wavebench.node import Edge, Graph
from wavebench.node import Node, ParamType
from wavebench.ui.edit_node import EditNodePopup
from wavebench.ui.theme import get_font, node_zoom_theme, zoom_font


class NodeEditor:
    PAN_SPEED = 30
    KEY_PAN_SPEED = 8

    def __init__(
        self,
        graph: Graph,
        parent: int | str,
        node_factories: dict[str, Callable[[], Node]],
        func_registry: dict | None = None,
        on_expand: Callable[[Node], None] | None = None,
        with_zoom_bar: bool = True,
    ):
        self.graph = graph
        self.node_factories = node_factories
        self.on_expand = on_expand
        self.func_registry = func_registry

        self.dpg_node: dict[Node, int | str] = {}
        self.pin_meta: dict[str, tuple[int | str, str, str]] = {}
        self.link_edges: dict[int | str, Edge] = {}
        self.id_to_ui: dict[int | str, int | str] = {}
        self.context_menu = None
        self.edit_node_popup = EditNodePopup(self)
        self.zoom = 1.0
        self.zoom_label = None
        self._zoom_theme = None

        with dpg.group(parent=parent):
            if with_zoom_bar:
                with dpg.group(horizontal=True):
                    dpg.add_button(
                        label="-", width=24, callback=self._on_zoom, user_data=1 / 1.15
                    )
                    self.zoom_label = dpg.add_text("100%")
                    dpg.add_button(
                        label="+", width=24, callback=self._on_zoom, user_data=1.15
                    )

            self.node_editor = dpg.add_node_editor(
                minimap=True,
                minimap_location=dpg.mvNodeMiniMap_Location_BottomRight,
                callback=self._link_callback,
                delink_callback=self._delink_callback,
                width=-1,
                height=-1,
            )

        with dpg.handler_registry() as self.handler_registry:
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

        self._populate_from_graph()

    def _populate_from_graph(self):
        for node_id, node in list(self.graph.nodes.items()):
            self.add_node(node, tag=node_id)
        for e in list(self.graph.edges):
            self.connect(e.src, e.out, e.dst, e.inp)
        self._auto_layout(col_width=500, row_height=250)

    def add_node(self, node: Node, tag: int | str | None = None) -> int | str:
        # dpg always assigns its own widget tag - node ids are a graph/
        # serialization concern only, never fed into dpg's tag= kwarg, so
        # Graph never has to dodge dearpygui's global tag namespace.
        ui = dpg.add_node(label=node.label, parent=self.node_editor)
        if tag is not None:
            node_id = tag
            if self.graph.nodes.get(node_id) is not node:
                self.graph.add_node(node, node_id)
        else:
            node_id = self.graph.add_node(node)

        self.dpg_node[node] = ui
        self.id_to_ui[node_id] = ui

        for name in node.inputs:
            self._add_pin(node, ui, name, "in")

        row = dpg.add_node_attribute(
            parent=ui, attribute_type=dpg.mvNode_Attr_Static, tag=f"param_row_{ui}"
        )

        for name, attrs in node.params.items():
            self._add_param_row(name, attrs, row, ui, node)
        for name in node.outputs:
            self._add_pin(node, ui, name, "out")

        self._bind_zoom_font(ui)
        return ui

    def _add_pin(self, node, ui, name, direction):
        prefix = "in" if direction == "in" else "out"
        pin_tag = f"pin_{prefix}_{ui}_{name}"
        pin = dpg.add_node_attribute(
            label=name,
            parent=ui,
            attribute_type=dpg.mvNode_Attr_Input
            if direction == "in"
            else dpg.mvNode_Attr_Output,
            tag=pin_tag,
        )
        self.pin_meta[pin_tag] = (node, name, direction)
        dpg.add_text(name, parent=pin)
        return pin

    def _add_param_row(self, name, attrs, row, ui, node):
        width = self._param_width(attrs)

        input_float = lambda n, v, t, ud: dpg.add_input_float(
            label=n,
            parent=row,
            default_value=v,
            tag=t,
            width=width,
            user_data=ud,
            callback=self._on_param,
        )
        param_tag = f"param_{ui}_{name}"
        if attrs.get("type") == ParamType.String:
            dpg.add_input_text(
                label=name,
                parent=row,
                default_value=attrs["value"],
                tag=param_tag,
                width=width,
                callback=self._on_param,
            )
        elif attrs.get("type") == ParamType.Vector:
            dim = len(attrs.get("value"))
            dpg.add_text(name, parent=row)
            for i in range(dim):
                n = str(i)
                input_float(i, attrs["value"][i], param_tag + n, (node, name, i))
        else:
            input_float(name, attrs["value"], param_tag, (node, name))

    def connect(
        self, src: Node | int | str, out: str, dst: Node | int | str, inp: str
    ) -> Edge:
        e = self.graph.connect(src, out, dst, inp)
        src_ui = self.id_to_ui.get(e.src, e.src)
        dst_ui = self.id_to_ui.get(e.dst, e.dst)
        link = dpg.add_node_link(
            f"pin_out_{src_ui}_{out}", f"pin_in_{dst_ui}_{inp}", parent=self.node_editor
        )
        self.link_edges[link] = e
        return e

    def on_new_node(self, sender, app_data, user_data):
        name, pos = user_data
        node = self.node_factories[name]()
        ui = self.add_node(node)
        dpg.set_item_pos(ui, pos)

        if self.context_menu and dpg.does_item_exist(self.context_menu):
            dpg.delete_item(self.context_menu)
            self.context_menu = None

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

    def _delink_callback(self, sender, app_data):
        dpg.delete_item(app_data)
        e = self.link_edges.pop(app_data, None)
        if e is not None:
            self.graph.edges.discard(e)

    def get_hovered_node(self) -> list[tuple[Node, int | str]]:
        return [(n, id) for n, id in self.dpg_node.items() if dpg.is_item_hovered(id)]

    def _mouse_callback(self, sender, app_data):
        if app_data == 0:
            self.handle_left_click()
        elif app_data == 1:
            self.handle_right_click()

    def handle_left_click(self):
        if not dpg.is_item_hovered(self.node_editor):
            return

        nodes = self.get_hovered_node()
        if len(nodes) == 0:
            return

        node, node_id = nodes[0]
        self.graph.handle_left_click(node, node_id)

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
                for name in self.node_factories:
                    dpg.add_menu_item(
                        label=name,
                        user_data=(name, pos),
                        callback=self.on_new_node,
                    )

            if node is not None:
                dpg.add_button(label="Delete Node", parent=self.context_menu)
                if node.graph is not None and self.on_expand is not None:
                    dpg.add_button(
                        label="Expand Node",
                        parent=self.context_menu,
                        callback=lambda sender, app_data, user_data: self.on_expand(
                            user_data
                        ),
                        user_data=node,
                    )
                dpg.add_button(
                    label="Edit Node",
                    parent=self.context_menu,
                    user_data=(node, node_id),
                    callback=self.edit_node_popup.from_callback,
                )

    def _param_width(self, attrs) -> int:
        return max(1, int((attrs.get("width") or 150) * self.zoom))

    def _bind_zoom_font(self, *uis):
        font = zoom_font(self.zoom)
        if font is None:
            return
        for ui in uis:
            dpg.bind_item_font(ui, font)

    def _apply_node_theme(self):
        t = node_zoom_theme(self.zoom)
        dpg.bind_item_theme(self.node_editor, t)
        if self._zoom_theme is not None:
            dpg.delete_item(self._zoom_theme)
        self._zoom_theme = t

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
        if self.zoom_label is not None:
            dpg.set_value(self.zoom_label, f"{round(self.zoom * 100)}%")

    def _on_param(self, sender, value, user_data):
        if len(user_data) == 3:
            node, name, index = user_data
            current = node.params[name]["value"]
            if isinstance(current, tuple):
                current = list(current)
                node.params[name]["value"] = current
            current[index] = value
        else:
            node, name = user_data
            node.params[name]["value"] = value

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

    def _auto_layout(self, col_width=250, row_height=150, origin=(40, 40)):
        g = self.graph

        deps: dict[Node, set[Node]] = {n: set() for n in g.nodes.values()}
        for e in g.edges:
            deps[g.nodes[e.dst]].add(g.nodes[e.src])

        try:
            order = list(TopologicalSorter(deps).static_order())
        except CycleError:
            order = list(deps)  # feedback loop: fall back to insertion order

        depth: dict[Node, int] = {}
        for node in order:
            depth[node] = max((depth.get(s, -1) + 1 for s in deps[node]), default=0)

        rows: dict[int, int] = {}
        for node in order:
            col = depth[node]
            row = rows.get(col, 0)
            rows[col] = row + 1
            x = origin[0] + col * col_width
            y = origin[1] + row * row_height
            dpg.set_item_pos(self.dpg_node[node], [x, y])
