from collections.abc import Callable
from dataclasses import dataclass, field
import datetime
from graphlib import CycleError, TopologicalSorter
from typing import Any

import numpy as np
from numpy import float64
from numpy.typing import NDArray

from sdr.file import FileManager
from sdr.graph import Graph
from sdr.node import Node
from sdr.storage import DataStorage


@dataclass()
class Simulator:
    start: float = 0
    end: float = 0
    fs: float = 1
    graph: Graph = field(default_factory=Graph)
    block_size: int = 5000
    order: list[tuple[int | str, Node]] = field(default_factory=list)
    running: bool = field(default=False)

    def _get_order(self) -> list[tuple[int | str, Node]]:
        ids = {node: n_id for n_id, node in self.graph.nodes.items()}

        for e in self.graph.edges:
            self.deps[self.graph.nodes[e.dst]].add(self.graph.nodes[e.src])
        try:
            nodes = list(TopologicalSorter(self.deps).static_order())
        except CycleError:
            nodes = list(self.deps)

        return [(ids[n], n) for n in nodes]

    def __post_init__(self):
        self.store: DataStorage = DataStorage(block_size=self.block_size)
        self.prepare()

    def prepare(self):
        self.t = self.start
        self.deps: dict[Node, set[Node]] = {n: set() for n in self.graph.nodes.values()}
        self.order = self._get_order()
        for node in self.graph.nodes.values():
            if node.stateful:
                node.state.clear()
        ids = {f"{n_id}_{v}" for n_id, n in self.graph.nodes.items() for v in n.outputs}
        ids -= {
            f"{n_id}_{v}" for n_id, n in self.graph.nodes.items() for v in n.const_outputs
        }
        self.store.prune(ids)  # delete all data from non-existent nodes
        for id in ids:
            self.store.add_store(id)  # clear/add ids

    def _run_node(self, n: Node, id: int | str, t: float | NDArray[float64]):
        self.graph.run(n, t)
        for v in n.outputs:
            value = np.asarray(n.values[v])
            if value.ndim == 0:
                value = np.broadcast_to(value, t.shape)
            self.store.update(f"{id}_{v}", t, value)

    def run(self):
        self.running = True
        start = datetime.datetime.now()
        print(
            f"{self.start}-{self.end} with {self.fs} samples per second. start: ", start
        )
        self.prepare()
        n = round(self.start * self.fs)
        n_end = round(self.end * self.fs)
        total = n_end - n

        for s in self.store.store.values():
            s.x.allocate(total)
            s.y.allocate(total)

        while n < n_end:
            size = min(self.block_size, n_end - n)
            t = (n + np.arange(size)) / self.fs

            for id, node in self.order:
                self.graph.run(node, t)
                for v in node.outputs:
                    if v in node.const_outputs:
                        continue
                    value = np.broadcast_to(np.asarray(node.values[v]), t.shape)
                    series = self.store.store[f"{id}_{v}"]
                    series.x.extend(t)
                    series.y.extend(value)

            n += size
        end = datetime.datetime.now()
        print("end: ", end)
        print("run time: ", end - start)
        self.running = False

    def serialize(self):
        path = FileManager.serialize(self.serializable())

    def deserialize(self, func_registry: dict[str, Callable[[], Callable]]):
        data = FileManager.deserialize()
        if data is None:
            return

        self.start = data["start"]
        self.end = data["end"]
        self.fs = data["fs"]

        self.graph.nodes.clear()
        self.graph.edges.clear()

        for entry in data["nodes"]:
            for id, n in entry.items():
                func_id = n["func_id"]
                func = func_registry[func_id]() if func_id is not None else None
                node = Node(
                    label=n["label"],
                    inputs=n["inputs"],
                    outputs=n["outputs"],
                    params=n["params"],
                    func=func,
                    func_id=func_id,
                    stateful=n.get("stateful", False),
                )
                self.graph.add_node(node, id)

        for e in data["edges"]:
            self.graph.connect(str(e["src"]), e["out"], str(e["dst"]), e["inp"])

        self.prepare()
        for id in data["store"]:
            d = data["store"][id]

            self.store.update(
                id,
                d["x"]["values"],
                d["y"]["values"],
            )

    def serializable(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "fs": self.fs,
            "store": self.store.serializable(),
            **self.graph.serializable(),
        }
