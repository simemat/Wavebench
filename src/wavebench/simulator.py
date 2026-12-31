import inspect

from collections.abc import Callable
from dataclasses import dataclass, field
import datetime
from graphlib import CycleError, TopologicalSorter
from typing import Any

import numpy as np
from numpy import float64
from numpy.typing import NDArray

from wavebench.file import FileManager
from wavebench.node import Graph
from wavebench.node import Node
from wavebench.node import ParamType
from wavebench.storage import DataStorage
from wavebench.storage import Vector


@dataclass()
class Simulator:
    start: float = 0
    end: float = 0
    fs: float = 1
    graph: Graph = field(default_factory=Graph)
    block_size: int = 5000
    running: bool = field(default=False)
    func_registry: dict[str, Callable[[], Callable]] = field(default_factory=dict)

    def __post_init__(self):
        self.store: DataStorage = DataStorage(block_size=self.block_size)
        self.prepare()

    def prepare(self):
        self.graph.get_flat_order()
        self.t = self.start
        for node in self.graph.all_nodes():
            if node.stateful:
                node.state.clear()
        ids = {
            f"{n_id}_{v}"
            for n_id, n in self.graph.all_nodes_with_ids()
            for v in n.outputs
        }
        ids -= {
            f"{n_id}_{v}"
            for n_id, n in self.graph.all_nodes_with_ids()
            for v in n.const_outputs
        }
        self.store.prune(ids)  # delete all data from non-existent nodes
        for id in ids:
            self.store.add_store(id)  # clear/add ids

    def _store_outputs(self, id: int | str, node: Node, t: float | NDArray[float64]):
        for v in node.outputs:
            if v in node.const_outputs:
                continue
            value = np.asarray(node.values[v])
            if value.ndim == 0:
                value = np.broadcast_to(value, t.shape)
            elif value.shape != t.shape:
                if value.ndim == t.ndim + 1 and value.shape[0] == t.shape[0]:
                    vid = f"{id}_{v}"
                    if vid not in self.store.vector_store:
                        self.store.add_vector(vid, value.shape[1])
                    self.store.update_vector(vid, value)
                continue  # not a per-sample scalar time series

            series = self.store.store[f"{id}_{v}"]
            series.x.extend(t)
            series.y.extend(value)

        if node.graph is not None:
            for child_id, child in node.graph.nodes.items():
                self._store_outputs(child_id, child, t)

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

            self.graph.run_flat(t)
            for id, node in self.graph.nodes.items():
                self._store_outputs(id, node, t)

            n += size
        end = datetime.datetime.now()
        print("end: ", end)
        print("run time: ", end - start)
        self.running = False

    def serialize(self):
        path = FileManager.serialize(self.serializable())

    @staticmethod
    def _build_node(n: dict, func_registry: dict[str, Callable[[], Callable]]) -> Node:
        func_id = n["func_id"]
        func = func_registry[func_id] if func_id is not None else None

        params = {}
        for name, p in n["params"].items():
            p = dict(p)
            if isinstance(p.get("type"), str):
                p["type"] = ParamType[p["type"]]
            value = p.get("value")
            if isinstance(value, dict) and set(value) == {"values", "dim"}:
                p["value"] = Vector(np.asarray(value["values"]))
            elif p.get("type") == ParamType.Vector and isinstance(value, list):
                p["value"] = list(value)
            params[name] = p

        state = {}
        for k, v in n.get("state", {}).items():
            if isinstance(v, dict) and set(v) == {"values", "dim"}:
                state[k] = Vector(np.asarray(v["values"]))
            elif isinstance(v, list):
                state[k] = np.asarray(v)
            else:
                state[k] = v

        g = n.get("graph")
        graph = Simulator._build_graph(g, func_registry) if g else None

        return Node(
            label=n["label"],
            inputs=n["inputs"],
            outputs=n["outputs"],
            params=params,
            func=func,
            func_id=func_id,
            stateful=n.get("stateful", False),
            const_outputs=set(n.get("const_outputs", [])),
            state=state,
            graph=graph,
        )

    @staticmethod
    def _build_graph(
        data: dict, func_registry: dict[str, Callable[[], Callable]]
    ) -> Graph:
        graph = Graph()
        for entry in data["nodes"]:
            node = Simulator._build_node(entry["node"], func_registry)
            graph.add_node(node, entry["id"])

        for e in data["edges"]:
            graph.connect(e["src"], e["out"], e["dst"], e["inp"])

        graph.inputs = {k: tuple(v) for k, v in data.get("inputs", {}).items()}
        graph.outputs = {k: tuple(v) for k, v in data.get("outputs", {}).items()}

        return graph

    def deserialize(
        self,
        data,
        func_registry: dict[str, Callable[[], Callable]],
        pattern_registry: dict[str, Callable[..., Any]],
    ):
        if data is None:
            return

        self.start = data["start"]
        self.end = data["end"]
        self.fs = data["fs"]
        self.graph = self._build_graph(data, func_registry)

        # prepare() clears node.state for every stateful node (it's meant
        # to reset state before a fresh run()), which would immediately
        # wipe the state _build_node just restored. Stash it and put it
        # back once prepare() is done.
        states = {n_id: dict(n.state) for n_id, n in self.graph.all_nodes_with_ids()}
        self.prepare()
        for n_id, n in self.graph.all_nodes_with_ids():
            n.state.update(states[n_id])

        store_data = data["store"]
        for id, d in store_data["store"].items():
            self.store.update(id, d["x"]["values"], d["y"]["values"])

        for id, d in store_data["vector_store"].items():
            self.store.add_vector(id, d["dim"])
            self.store.update_vector(id, d["values"])

    def serializable(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "fs": self.fs,
            "store": self.store.serializable(),
            **self.graph.serializable(),
        }

    def add_func(self, id: str, func: Callable[..., Any]):
        self.func_registry[id] = func

    def add_funcs(self, module):
        callables = {
            name: obj for name, obj in inspect.getmembers(module) if callable(obj)
        }
        for name, obj in callables.items():
            self.add_func(name, obj)
