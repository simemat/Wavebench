from dataclasses import dataclass, field
from graphlib import TopologicalSorter

import numpy as np

from sdr.node import Node

# Node ids double as dpg item tags, which live in one process-wide namespace
# shared by every Graph (main graph and every composite node's subgraph).
# Track used ids globally so two graphs never hand out the same id.
_used_ids: set[int | str] = set()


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
    inputs: dict[str, tuple[int | str, str]] = field(default_factory=dict)
    outputs: dict[str, tuple[int | str, str]] = field(default_factory=dict)

    # Populated by get_flat_order(): every composite boundary resolved
    # into direct leaf-to-leaf edges, so execution order follows the
    # real (acyclic) data dependencies instead of whichever composite
    # node a leaf happens to sit in. Two composite nodes can look
    # mutually dependent (each needs an output the other produces)
    # even when none of their actual leaf nodes form a cycle, because
    # a composite's inputs gate ALL of its outputs at once, including
    # ones that don't really depend on that input.
    flat_nodes: dict[int | str, Node] = field(default_factory=dict)
    flat_order: list[tuple[int | str, Node]] = field(default_factory=list)
    incoming_edges: dict[int | str, list["Edge"]] = field(default_factory=dict)
    composite_nodes: dict[int | str, Node] = field(default_factory=dict)
    composite_sources: dict[int | str, dict[str, tuple[int | str, str]]] = field(
        default_factory=dict
    )

    def get_flat_order(self):
        self.flat_nodes = {}
        self.composite_nodes = {}
        self.composite_sources = {}
        edges: set[Edge] = set()

        def resolve_src(g: "Graph", n_id, out):
            node = g.nodes[n_id]
            if node.graph is None:
                return n_id, out
            inner_id, inner_out = node.graph.outputs[out]
            return resolve_src(node.graph, inner_id, inner_out)

        def resolve_dst(g: "Graph", n_id, inp):
            node = g.nodes[n_id]
            if node.graph is None:
                return n_id, inp
            inner_id, inner_inp = node.graph.inputs[inp]
            return resolve_dst(node.graph, inner_id, inner_inp)

        def walk(g: "Graph"):
            for n_id, node in g.nodes.items():
                if node.graph is None:
                    self.flat_nodes[n_id] = node
                else:
                    self.composite_nodes[n_id] = node
                    self.composite_sources[n_id] = {
                        name: resolve_src(node.graph, child_id, child_out)
                        for name, (child_id, child_out) in node.graph.outputs.items()
                    }
                    walk(node.graph)
            for e in g.edges:
                src_id, src_out = resolve_src(g, e.src, e.out)
                dst_id, dst_inp = resolve_dst(g, e.dst, e.inp)
                edges.add(Edge(src_id, src_out, dst_id, dst_inp))

        walk(self)

        deps = {n: set() for n in self.flat_nodes.values()}
        ids = {node: n_id for n_id, node in self.flat_nodes.items()}
        self.incoming_edges = {n_id: [] for n_id in self.flat_nodes}
        for e in edges:
            deps[self.flat_nodes[e.dst]].add(self.flat_nodes[e.src])
            self.incoming_edges[e.dst].append(e)

        order = list(TopologicalSorter(deps).static_order())
        self.flat_order = [(ids[n], n) for n in order]

    def add_node(self, node: Node, id: int | str | None = None) -> int | str:
        if id is None:
            id = np.random.randint(0, 1_000_000)
            while id in _used_ids:
                id = np.random.randint(0, 1_000_000)
        self.nodes[id] = node
        _used_ids.add(id)
        return id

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

    def run_flat(self, t):
        """Run every leaf node once, in the order get_flat_order()
        computed, then refresh each composite node's own .values from
        its (already resolved) leaf sources for UI/storage purposes."""
        for n_id, node in self.flat_order:
            edge_by_inp = {
                e.inp: self.flat_nodes[e.src].values.get(e.out)
                for e in self.incoming_edges[n_id]
                if self.flat_nodes[e.src].values is not None
            }

            if node.func is None:
                # Placeholder node (a composite's declared input): just
                # holds whatever value flowed in, nothing to compute.
                node.values = edge_by_inp
                continue

            inputs = [edge_by_inp[name] for name in node.inputs]
            params = [p["value"] for name, p in node.params.items()]

            if node.stateful:
                node.values = node.func(*inputs, *params, t, node.outputs, node.state)
            else:
                node.values = node.func(*inputs, *params, t, node.outputs)

        for comp_id, sources in self.composite_sources.items():
            self.composite_nodes[comp_id].values = {
                name: self.flat_nodes[leaf_id].values.get(leaf_out)
                for name, (leaf_id, leaf_out) in sources.items()
            }

    def handle_right_click(self, node: Node, node_id: int):
        pass

    def handle_left_click(self, node: Node, node_id: int):
        pass

    def serializable(self) -> dict:
        return {
            "nodes": [
                {"id": id, "node": n.serializable()} for id, n in self.nodes.items()
            ],
            "edges": [e.serializable() for e in self.edges],
            "inputs": self.inputs,
            "outputs": self.outputs,
        }

    def all_nodes(self):
        for n in self.nodes.values():
            yield n
            if n.graph is not None:
                yield from n.graph.all_nodes()

    def all_nodes_with_ids(self):
        for n_id, n in self.nodes.items():
            yield n_id, n
            if n.graph is not None:
                yield from n.graph.all_nodes_with_ids()
