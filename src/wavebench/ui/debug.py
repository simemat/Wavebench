import dearpygui.dearpygui as dpg

from wavebench.node import Graph


class DebugView:
    def __init__(self, graph: Graph):
        self.graph = graph
        self.group = None
        self.node_list = None

    def build(self, parent):
        self.group = dpg.add_child_window(
            label="Debug View", width=-1, height=-1, parent=parent
        )
        dpg.add_text("Nodes", parent=self.group)
        self.node_list = dpg.add_listbox(
            items=[n.label for n in self.graph.nodes.values()],
            num_items=8,
            parent=self.group,
        )
        dpg.add_text("Edges", parent=self.group)
        self.edge_list = dpg.add_listbox(
            items=[
                f"{e.src}:{e.out} -> {e.dst}:{e.inp}" for e in list(self.graph.edges)
            ],
            num_items=8,
            parent=self.group,
        )
        dpg.add_text("Node Functions", parent=self.group)
        self.func_list = dpg.add_listbox(
            items=[n.func for n in self.graph.nodes.values()],
            num_items=8,
            parent=self.group,
        )

    def update_data(self):
        if self.group is None:
            return
        dpg.configure_item(
            self.node_list, items=[n.label for n in self.graph.nodes.values()]
        )
        dpg.configure_item(
            self.edge_list,
            items=[
                f"{e.src}:{e.out} -> {e.dst}:{e.inp}" for e in list(self.graph.edges)
            ],
        )
        dpg.configure_item(
            self.func_list, items=[n.func for n in self.graph.nodes.values()]
        )

    def teardown(self):
        dpg.delete_item(self.group)
        self.group = None
