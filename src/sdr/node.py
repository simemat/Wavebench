from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.signal import butter, sosfilt, sosfilt_zi


def const_value(value, t, outputs: list[str]):
    return {outputs[0]: value}


def signal_generator_cos(frequency, amplitude, phase, t, outputs: list[str]):
    ang_v = 2 * np.pi * frequency
    return {outputs[0]: amplitude * np.cos(ang_v * t + phase)}


def signal_generator_sin(frequency, amplitude, phase, t, outputs: list[str]):
    ang_v = 2 * np.pi * frequency
    return {outputs[0]: amplitude * np.sin(ang_v * t + phase)}


def oscillating_value(value, t):
    return {"value": value}


def mixer(signal, lo, t, outputs: list[str]):
    return {outputs[0]: 2 * signal * lo}


def lpf(signal, order, f_cut, t, outputs, state):
    fs = 1 / (t[1] - t[0])
    key = (f_cut, int(order))

    if (
        state.get("key") != key
        or "fs" not in state
        or abs(fs - state["fs"]) > 1e-6 * state["fs"]
    ):
        sos = butter(int(order), f_cut, fs=fs, output="sos")
        start_value = state.get("last_y", signal[0])
        state["key"] = key
        state["fs"] = fs
        state["sos"] = sos
        state["zi"] = sosfilt_zi(sos) * start_value

    sos = state["sos"]
    filtered, state["zi"] = sosfilt(sos, signal, zi=state["zi"])
    state["last_y"] = filtered[-1]
    return {outputs[0]: filtered}


def shift(frequency, amplitude, phase, t, outputs: list[str]):
    ang_v = 2 * np.pi * frequency
    return {outputs[0]: amplitude * np.sin(ang_v * t + phase)}


def OOK_BASK(
    message: str, frequency, amplitude, phase, symbol_rate, t, outputs
) -> dict[str, float | NDArray[np.float64]]:
    T_b = 1 / symbol_rate
    bits = np.unpackbits(np.frombuffer(message.encode(), dtype=np.uint8))
    idx = np.floor(t / T_b).astype(int) % len(bits)
    amp = amplitude * bits[idx].astype(float)

    return {outputs[0]: amp * np.cos(2 * np.pi * frequency * t + phase)}


def demodulate_BASK(
    i_filtered, q_filtered, message_length, symbol_rate, t, outputs, state
) -> dict[str, NDArray[np.float64]]:
    fs = 1 / (t[1] - t[0])
    sps = int(round(fs / symbol_rate))

    mag = np.sqrt(i_filtered**2 + q_filtered**2)
    state["mag"] = np.concatenate([state.get("mag", np.array([])), mag])

    levels = state["mag"][sps // 2 :: sps]

    bits_count = int(message_length) * 8
    if len(levels) >= bits_count and not state.get("decoded"):
        levels = levels[:bits_count]
        threshold = (levels.min() + levels.max()) / 2
        bits = (levels > threshold).astype(np.uint8)
        text = np.packbits(bits).tobytes().decode("ascii", errors="replace")
        print(text)
        state["decoded"] = True
        state["bits"] = bits

    bits = state.get("bits", np.zeros(1))
    bit_signal = np.resize(np.repeat(bits.astype(np.float64), sps), len(t))
    return {outputs[0]: bit_signal}


class ParamType(Enum):
    Float = 0
    String = 1


@dataclass(eq=False)
class Node:
    label: str
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    params: dict[dict[str, Any]] = field(default_factory=dict)
    func: Callable[..., dict[str, Any]] | None = None
    func_id: str | None = None
    values: dict[str, Any] = field(default_factory=dict)
    stateful: bool = False
    state: dict[str, Any] = field(default_factory=dict)
    const_outputs: set[str] = field(default_factory=set)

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
    def OOK_BASK(
        label: str = "OOK BASK Modulator",
        frequency: float = 3.0,
        amplitude: float = 1.0,
        phase: float = 0.0,
        symbol_rate: float = 1,
        out_name: str = "modulated_signal",
        inputs: list[str] | None = None,
        func_id="OOK_BASK_signal",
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
    def demodulate_BASK(
        label: str = "BASK Demodulator",
        symbol_rate: float = 1,
        out_name: str = "demodulated_signal",
        inputs: list[str] | None = None,
        func_id="demodulate_BASK",
    ):
        if inputs is None:
            inputs = ["I_filtered_signal", "Q_filtered_signal", "message_length"]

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
        return {
            "label": self.label,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "params": self.params,
            "func_id": self.func_id,
            "stateful": self.stateful,
        }
