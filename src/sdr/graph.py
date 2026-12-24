from dataclasses import dataclass, field

import dearpygui.dearpygui as dpg
from numpy import float64
from numpy.typing import NDArray

from sdr.node import Node


@dataclass(frozen=True)
class Edge:
    src: int | str
    out: int | str
    dst: int | str
    inp: int | str

    def serializable(self):
        return self.__dict__


@dataclass()
class Graph:
    nodes: dict[int | str, Node] = field(default_factory=dict)
    edges: set[Edge] = field(default_factory=set)

    def add_node(self, node: Node, id: int | str) -> int | str:
        self.nodes[id] = node
        return id

    def _resolve(self, n: Node | int | str):
        try:
            return self.nodes[n] if isinstance(n, int) else n
        except KeyError:
            raise ValueError(f"No node with id {id}") from None

    def _resolve_id(self, n: Node | int | str):
        if isinstance(n, Node):
            for id_, node in self.nodes.items():
                if node is n:
                    return id_
            raise ValueError(f"Node {n!r} not in graph") from None
        if n not in self.nodes:
            raise ValueError(f"No node with id {n}")
        return n

    def connect(
        self, src: Node | int | str, out: str, dst: Node | int | str, inp: str
    ) -> Edge:
        src = self._resolve_id(src)
        dst = self._resolve_id(dst)

        e = Edge(src, out, dst, inp)
        self.edges.add(e)
        return e

    def run(self, node: Node | int | str, t: float | NDArray[float64]):
        node = self._resolve(node)
        edge_by_inp = {
            e.inp: self.nodes[e.src].values.get(e.out)
            for e in self.edges
            if self.nodes[e.dst] is node and self.nodes[e.src].values is not None
        }
        inputs = [edge_by_inp[name] for name in node.inputs]
        params = [p["value"] for name, p in node.params.items()]

        id = self._resolve_id(node)
        param_ids = {i: f"param_{id}_{i}" for i in list(node.params.keys())}
        values = {k: dpg.get_value(v) for k, v in list(param_ids.items())}

        for p in node.params.keys():
            node.params[p]["value"] = values[p]

        if node.stateful:
            node.values = node.func(*inputs, *params, t, node.outputs, node.state)
        else:
            node.values = node.func(*inputs, *params, t, node.outputs)
        return node.values

    def handle_right_click(self, node: Node, node_id: int):
        print(node_id)

    def handle_left_click(self, node: Node, node_id: int):
        print(node_id)

    def serializable(self) -> dict:
        return {
            "nodes": [{id: n.serializable()} for id, n in self.nodes.items()],
            "edges": [e.serializable() for e in self.edges],
        }
