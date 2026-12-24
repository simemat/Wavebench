from functools import partial

import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import NDArray
from scipy.signal import butter, hilbert, lfilter, lfilter_zi

from sdr.app import App
from sdr.graph import Graph
from sdr.node import Node

a = 0
b = 100
t = np.linspace(a, b, 1000)
y = dict()
f_c = 0.435
A = 5e-6
p = np.pi
n = 0.1

sig_gen_params = lambda phase: {
    "A": {"value": A, "width": 200},
    "phase": {"value": phase, "width": 200},
}


def signal_generator(f, A, phase, t) -> dict[str, float | NDArray[np.float64]]:
    ang_v = 2 * np.pi * f
    return {"signal": A * np.cos(ang_v * t + phase)}


def signal_generator_realistic(
    f, A, phase, t
) -> dict[str, float | NDArray[np.float64]]:
    msg = np.cos(2 * np.pi * 0.01 * t)  # known message: slow tone at 0.01
    amp = A * (1 + 0.5 * msg)  # AM, 50% depth

    ang_v = 2 * np.pi * f
    return {
        "signal": amp * np.cos(ang_v * t + phase),
    }


def mixer(signal, lo, t) -> dict[str, float | NDArray[np.float64]]:
    m = 2 * signal * lo
    return {"mixed_signal": m}


def lpf(signal, order, f_cut, t, _state):
    fs = 1 / (t[1] - t[0])
    key = (f_cut, int(order), fs)

    # design the filter once, and redo it only if a parameter changes
    if _state.get("key") != key:
        b, a = butter(int(order), f_cut, fs=fs)
        _state["key"] = key
        _state["ba"] = (b, a)
        _state["zi"] = lfilter_zi(b, a) * signal[0]  # start in steady state

    b, a = _state["ba"]
    filtered, _state["zi"] = lfilter(b, a, signal, zi=_state["zi"])
    return {"filtered_signal": filtered}


graph = Graph()

const_freq = Node(
    "Frequency (Hz)",
    outputs=["value"],
    params={"frequency": {"value": 0.435, "width": 100}},
    func=lambda frequency, t: {"value": frequency},
    func_id="const_value",
)

freq_node = Node(
    "Signal Gen. Node",
    inputs=["f"],
    outputs=["signal"],
    params=sig_gen_params(p),
    func=signal_generator_realistic,
    func_id="signal_generator_realistic",
)


LO_node = Node(
    "LO Node",
    inputs=["f"],
    params=sig_gen_params(0),
    outputs=["signal"],
    func=signal_generator,
    func_id="signal_generator",
)

shift_node = Node(
    "Shift Node",
    inputs=["signal"],
    outputs=["signal"],
    func=lambda signal, t: {"signal": np.imag(hilbert(signal))},
    func_id="shift",
)

I_mixer_node = Node(
    "I Mixer Node",
    inputs=["signal", "lo"],
    outputs=["mixed_signal"],
    func=mixer,
    func_id="mixer",
)

Q_mixer_node = Node(
    "Q Mixer Node",
    inputs=["signal", "lo"],
    outputs=["mixed_signal"],
    func=mixer,
    func_id="mixer",
)

Q_LPF_node = Node(
    "Q LPF Node",
    params={
        "order": {"value": 4, "width": 100},
        "f_cut": {"value": 0.1, "width": 100},
    },
    inputs=["signal"],
    outputs=["filtered_signal"],
    func=partial(lpf, _state={}),
    func_id="lpf",
)

I_LPF_node = Node(
    "I LPF Node",
    params={
        "order": {"value": 4, "width": 100},
        "f_cut": {"value": 0.1, "width": 100},
    },
    inputs=["signal"],
    outputs=["filtered_signal"],
    func=partial(lpf, _state={}),
    func_id="lpf",
)


app = App(a, b, n, scale=1.6)
app.add_func("const_value", lambda: lambda frequency, t: {"value": frequency})
app.add_func("signal_generator_realistic", lambda: signal_generator_realistic)
app.add_func("signal_generator", lambda: signal_generator)
app.add_func("shift", lambda: lambda signal, t: {"signal": np.imag(hilbert(signal))})
app.add_func("mixer", lambda: mixer)
app.add_func("lpf", lambda: partial(lpf, _state={}))
const_f = app.add_node(const_freq)
f_node = app.add_node(freq_node)
im_node = app.add_node(I_mixer_node)
qm_node = app.add_node(Q_mixer_node)
lo_node = app.add_node(LO_node)
s_node = app.add_node(shift_node)
ilpf_node = app.add_node(Q_LPF_node)
qlpf_node = app.add_node(I_LPF_node)

app.connect(const_freq, "value", freq_node, "f")
app.connect(const_freq, "value", LO_node, "f")
app.connect(LO_node, "signal", shift_node, "signal")
app.connect(freq_node, "signal", I_mixer_node, "signal")
app.connect(freq_node, "signal", Q_mixer_node, "signal")
app.connect(shift_node, "signal", I_mixer_node, "lo")
app.connect(LO_node, "signal", Q_mixer_node, "lo")
app.connect(Q_mixer_node, "mixed_signal", Q_LPF_node, "signal")
app.connect(I_mixer_node, "mixed_signal", I_LPF_node, "signal")

app.start("RF Physics Sim")
