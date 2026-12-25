from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy import float64
from numpy.typing import ArrayLike, NDArray


class Axis:
    def __init__(self, label: str, block_size: int):
        self.label = label
        self.values: NDArray[float64] = np.zeros(block_size, dtype=float64)
        self.capacity = block_size
        self.length = 0

    def get(self):
        return self.values[: self.length]

    def extend(self, values: NDArray[float64]):
        k = len(values)
        if self.length + k > self.capacity:
            new_cap = max(2 * self.capacity, self.length + k)
            empty = np.empty(new_cap, dtype=float64)
            empty[: self.length] = self.values[: self.length]
            self.values = empty
            self.capacity = new_cap

        self.values[self.length : self.length + k] = values
        self.length += k

    def allocate(self, size: int):
        self.capacity = size
        self.length = 0
        self.values = np.empty(size)

    def append(self, value: float64):
        if self.length + 1 > self.capacity:
            new_cap = self.capacity * 2
            empty = np.zeros(new_cap, dtype=float64)
            empty[: self.length] = self.values
            self.values = empty
        self.values[self.length] = value
        self.length += 1

    def clear(self):
        self.values = np.empty(self.capacity, dtype=float64)
        self.length = 0


class Series:
    def __init__(self, block_size: int, xlabel: str = "x", ylabel: str = "y"):
        self.x: Axis = Axis(xlabel, block_size)
        self.y: Axis = Axis(ylabel, block_size)


@dataclass()
class DataStorage:
    store: dict[int | str, Series] = field(default_factory=dict)
    func_registry: dict[str, Callable[..., dict[str, Any]]] = field(
        default_factory=dict
    )
    pattern_registry: dict[str, Callable[..., Any]] = field(default_factory=dict)
    block_size: int = 3000

    def add_store(self, id: int | str, xlabel="x", ylabel="y"):
        series = self.store.get(id)

        if series is None:
            self.store[id] = Series(self.block_size, xlabel=xlabel, ylabel=ylabel)
            return 1

        series.x.clear()
        series.y.clear()
        return 1

    def add_pattern(self, name: str, pattern: Callable[..., Any]):
        self.pattern_registry[name] = pattern

    def update(
        self,
        id: int | str,
        x: float64 | ArrayLike,
        y: float64 | ArrayLike,
    ) -> int:
        series = self.store.get(id)
        if series is None:
            return -1

        if np.ndim(x) > 0 and np.ndim(y) > 0:
            if len(x) != len(y):
                return -1
            series.x.extend(x)
            series.y.extend(y)
        elif np.ndim(x) == 0 and np.ndim(y) == 0:
            series.x.append(x)
            series.y.append(y)
        else:
            return -1

        return 1

    def prune(self, keep_ids: set[int | str]):
        for id in list(self.store):
            if id not in keep_ids:
                del self.store[id]

    def get_values(self, id: int):
        series = self.store.get(id)
        if series is None:
            return -1

        return (series.x, series.y)

    def serializable(self):
        return {
            id: {
                "x": {"label": series.x.label, "values": series.x.get().tolist()},
                "y": {"label": series.y.label, "values": series.y.get().tolist()},
            }
            for id, series in self.store.items()
        }
