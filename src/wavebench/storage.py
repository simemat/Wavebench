from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy import float64
from numpy.typing import ArrayLike, NDArray


class Vector:
    def __init__(self, vec: NDArray[float64]):
        self.values = vec
        self.dim = len(vec)

    def serializable(self):
        return {"values": self.values.tolist(), "dim": self.dim}

    @staticmethod
    def _unwrap(other):
        return other.values if isinstance(other, Vector) else other

    def __array__(self, dtype=None):
        return self.values.astype(dtype) if dtype is not None else self.values

    def __len__(self):
        return len(self.values)

    def __getitem__(self, idx):
        return self.values[idx]

    def __setitem__(self, idx, value):
        self.values[idx] = self._unwrap(value)

    def __iter__(self):
        return iter(self.values)

    def __repr__(self):
        return f"Vector({self.values!r})"

    def copy(self):
        return Vector(self.values.copy())

    def __add__(self, other):
        return Vector(self.values + self._unwrap(other))

    def __radd__(self, other):
        return Vector(self._unwrap(other) + self.values)

    def __iadd__(self, other):
        self.values = self.values + self._unwrap(other)
        return self

    def __sub__(self, other):
        return Vector(self.values - self._unwrap(other))

    def __rsub__(self, other):
        return Vector(self._unwrap(other) - self.values)

    def __isub__(self, other):
        self.values = self.values - self._unwrap(other)
        return self

    def __mul__(self, other):
        return Vector(self.values * self._unwrap(other))

    def __rmul__(self, other):
        return Vector(self._unwrap(other) * self.values)

    def __imul__(self, other):
        self.values = self.values * self._unwrap(other)
        return self

    def __truediv__(self, other):
        return Vector(self.values / self._unwrap(other))

    def __rtruediv__(self, other):
        return Vector(self._unwrap(other) / self.values)

    def __itruediv__(self, other):
        self.values = self.values / self._unwrap(other)
        return self

    def __neg__(self):
        return Vector(-self.values)

    def __pos__(self):
        return Vector(+self.values)

    def __abs__(self):
        return Vector(abs(self.values))

    def __eq__(self, other):
        return self.values == self._unwrap(other)


class Axis:
    def __init__(self, label: str, block_size: int, dim: int = 0):
        self.label = label
        self.dim = dim
        self.vector: Vector = Vector(np.zeros(self._shape(block_size), dtype=float64))
        self.capacity = block_size
        self.length = 0

    def _shape(self, size: int):
        return (size, self.dim) if self.dim else (size,)

    def get(self):
        return self.vector[: self.length]

    def extend(self, values: NDArray[float64]):
        k = len(values)
        if self.length + k > self.capacity:
            new_cap = max(2 * self.capacity, self.length + k)
            empty = np.empty(self._shape(new_cap), dtype=float64)
            empty[: self.length] = self.vector[: self.length]
            self.vector.values = empty
            self.capacity = new_cap

        self.vector[self.length : self.length + k] = values
        self.length += k

    def allocate(self, size: int):
        self.capacity = size
        self.length = 0
        self.vector = Vector(np.empty(self._shape(size), dtype=float64))

    def append(self, value):
        if self.length + 1 > self.capacity:
            new_cap = self.capacity * 2
            empty = np.zeros(self._shape(new_cap), dtype=float64)
            empty[: self.length] = self.vector.values
            self.vector.values = empty
            self.capacity = new_cap
        self.vector[self.length] = value
        self.length += 1

    def clear(self):
        self.vector.values = np.empty(self._shape(self.capacity), dtype=float64)
        self.length = 0


class Series:
    def __init__(self, block_size: int, xlabel: str = "x", ylabel: str = "y"):
        self.x: Axis = Axis(xlabel, block_size)
        self.y: Axis = Axis(ylabel, block_size)


@dataclass()
class DataStorage:
    store: dict[int | str, Series] = field(default_factory=dict)
    vector_store: dict[int | str, Axis] = field(default_factory=dict)
    block_size: int = 3000
    pattern_registry: dict[str, Callable[..., Any]] = field(default_factory=dict)

    def add_store(self, id: int | str, xlabel="x", ylabel="y"):
        series = self.store.get(id)

        if series is None:
            self.store[id] = Series(self.block_size, xlabel=xlabel, ylabel=ylabel)
            return 1

        series.x.clear()
        series.y.clear()
        return 1

    def add_vector(self, id: int | str, dim: int):
        axis = self.vector_store.get(id)

        if axis is None:
            self.vector_store[id] = Axis(str(id), self.block_size, dim=dim)
            return 1

        axis.clear()
        return 1

    def update_vector(self, id: int | str, vector: list | NDArray[float64]):
        axis = self.vector_store.get(id)
        if axis is None:
            return -1

        if np.ndim(vector) > 1:
            axis.extend(vector)
        else:
            axis.append(vector)
        return 1

    def get_vector(self, id: int | str):
        axis = self.vector_store.get(id)
        if axis is None:
            return -1

        return axis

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

    def add_pattern(self, name: str, pattern: Callable[..., Any]):
        self.pattern_registry[name] = pattern

    def serializable(self):
        return {
            "store": {
                id: {
                    "x": {"label": series.x.label, "values": series.x.get().tolist()},
                    "y": {"label": series.y.label, "values": series.y.get().tolist()},
                }
                for id, series in self.store.items()
            },
            "vector_store": {
                id: {
                    "label": series.label,
                    "values": series.get().tolist(),
                    "dim": series.dim,
                }
                for id, series in self.vector_store.items()
            },
        }
