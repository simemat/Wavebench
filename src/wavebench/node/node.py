from dataclasses import dataclass, field
from enum import Enum
from typing import Any, TYPE_CHECKING
from collections.abc import Callable

import numpy as np

from wavebench.node.funcs import *

if TYPE_CHECKING:
    from wavebench.node.graph import Graph


class ParamType(Enum):
    Float = 0
    String = 1
    Vector = 2


@dataclass(eq=False)
class Node:
    label: str
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    params: dict[str, dict[str, Any]] = field(default_factory=dict)
    func: Callable[..., dict[str, Any]] | None = None
    func_id: str | None = None
    values: dict[str, Any] = field(default_factory=dict)
    stateful: bool = False
    state: dict[str, Any] = field(default_factory=dict)
    const_outputs: set[str] = field(default_factory=set)
    graph: "Graph | None" = field(default=None)

    def set_stateful(self, val: bool):
        self.stateful = True

    def update_func(self, func_id: str, func_registry):
        self.func_id = func_id
        self.func = func_registry[func_id]

    def empty(label: str = "Empty Node"):
        node = Node(
            label=label,
        )
        return node

    @staticmethod
    def const(
        value: Any,
        label: str = "Const Value",
        func_id="const",
        inputs: list[str] | None = None,
    ):
        if inputs is None:
            inputs = []

        value_type = ParamType.Float
        if isinstance(value, str):
            value_type = ParamType.String
        elif isinstance(value, Vector):
            value_type = ParamType.Vector

        node = Node(
            label=label,
            inputs=inputs,
            params={"value": {"value": value, "width": 200, "type": value_type}},
            outputs=["value"],
            func=const_value,
            func_id=func_id,
            const_outputs={"value"},
        )
        return node

    @staticmethod
    def oscillating(
        label: str = "Oscillating Value",
        frequency: float = 3.0,
        amplitude: float = 1.0,
        phase: float = 0.0,
        out_name: str = "value",
        cos_sin: str = "cos",
        inputs: list[str] | None = None,
        func_id: str = "oscillating",
    ):
        if inputs is None:
            inputs = []

        params = {
            "frequency": {"value": frequency, "width": 200},
            "amplitude": {"value": amplitude, "width": 200},
            "phase": {"value": phase, "width": 200},
        }

        node = Node(
            label=label,
            inputs=inputs,
            params=params,
            outputs=[out_name],
            func=signal_generator_cos if cos_sin == "cos" else signal_generator_sin,
            func_id=func_id,
        )
        return node

    @staticmethod
    def lpf(
        label: str = "Low Pass Filter",
        order: float = 4,
        f_cut: float = 0.1,
        inputs: list[str] | None = None,
        out_name: str = "lpf_signal",
        func_id="lpf",
    ):
        if inputs is None:
            inputs = ["signal"]

        params = {
            "order": {"value": order, "width": 100},
            "f_cut": {"value": f_cut, "width": 100},
        }

        node = Node(
            label,
            params=params,
            inputs=inputs,
            outputs=[out_name],
            func=lpf,
            func_id=func_id,
            stateful=True,
        )
        return node

    @staticmethod
    def mixer(
        label: str = "Signal Mixer",
        out_name: str = "mixed_signal",
        inputs: list[str] | None = None,
        func_id: str = "mixer",
    ):
        if inputs is None:
            inputs = ["signal", "lo"]

        node = Node(
            label=label,
            inputs=inputs,
            outputs=[out_name],
            func=mixer,
            func_id=func_id,
        )
        return node

    @staticmethod
    def shift(
        label: str = "Signal Shifter",
        frequency: float = 3.0,
        amplitude: float = 1.0,
        phase: float = 0.0,
        out_name: str = "shifted_signal",
        inputs: list[str] | None = None,
        func_id: str = "shift",
    ):
        if inputs is None:
            inputs = []

        params = {
            "frequency": {"value": frequency, "width": 200},
            "amplitude": {"value": amplitude, "width": 200},
            "phase": {"value": phase, "width": 200},
        }

        node = Node(
            label=label,
            inputs=inputs,
            params=params,
            outputs=[out_name],
            func=shift,
            func_id=func_id,
        )
        return node

    @staticmethod
    def modulator(
        label: str = "Modulator",
        frequency: float = 3.0,
        amplitude: float = 1.0,
        phase: float = 0.0,
        symbol_rate: float = 1,
        out_name: str = "modulated_signal",
        inputs: list[str] | None = None,
        func_id="modulator",
    ):
        if inputs is None:
            inputs = ["message"]

        params = {
            "frequency": {"value": frequency, "width": 200},
            "amplitude": {"value": amplitude, "width": 200},
            "phase": {"value": phase, "width": 200},
            "symbol_rate": {"value": symbol_rate, "width": 200},
        }

        node = Node(
            label=label,
            inputs=inputs,
            params=params,
            outputs=[out_name],
            func=OOK_BASK,
            func_id=func_id,
        )
        return node

    @staticmethod
    def demodulator(
        label: str = "Demodulator",
        symbol_rate: float = 1,
        out_name: str = "demodulated_signal",
        inputs: list[str] | None = None,
        func_id="demodulator",
    ):
        if inputs is None:
            inputs = ["i_filtered", "q_filtered", "message_length"]

        params = {"symbol_rate": {"value": symbol_rate, "width": 200}}

        node = Node(
            label=label,
            inputs=inputs,
            params=params,
            outputs=[out_name],
            func=demodulate_BASK,
            func_id=func_id,
            stateful=True,
        )
        return node

    def serializable(self):
        params = {}
        for k, v in self.params.items():
            v = dict(v)
            if isinstance(v.get("value"), Vector):
                v["value"] = v["value"].serializable()
            if isinstance(v.get("type"), ParamType):
                v["type"] = v["type"].name
            params[k] = v

        state = {}
        for k, v in self.state.items():
            if isinstance(v, Vector):
                state[k] = v.serializable()
            elif isinstance(v, np.ndarray):
                state[k] = v.tolist()
            else:
                state[k] = v

        return {
            "label": self.label,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "params": params,
            "func_id": self.func_id,
            "stateful": self.stateful,
            "const_outputs": list(self.const_outputs),
            "state": state,
            "graph": self.graph.serializable() if self.graph is not None else {},
        }

    @staticmethod
    def orbiting(
        position: tuple[float, float, float],
        trajectory: tuple[float, float, float],
        mass: float,
        label: str = "Orbiting Element",
        func_id: str = "orbiting",
    ):
        node = Node(
            label=label,
            params={
                "position": {"value": position, "type": ParamType.Vector},
                "trajectory": {"value": trajectory, "type": ParamType.Vector},
                "mass": {"value": mass},
            },
            outputs=[
                "position",
                "trajectory",
            ],
            func=orbiting,
            func_id=func_id,
            stateful=True,
        )
        return node

    @staticmethod
    def ground_station(
        position: tuple[float, float, float],
        label: str = "Ground Station",
        func_id: str = "ground_station",
    ):

        node = Node(
            label=label,
            inputs=["sat_pos", "sat_angle", "uplink_freq", "downlink_freq"],
            params={
                "position": {"value": position, "type": ParamType.Vector},
            },
            func=ground_station,
            func_id=func_id,
            stateful=True,
        )
        return node
