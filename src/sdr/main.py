import binascii
from functools import partial

import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import NDArray
from scipy.signal import butter, lfilter, lfilter_zi, remez

from sdr.app import App
from sdr.graph import Graph
from sdr.node import Node

a = 0
b = 3000
n = 2
f_c = 0.435
A = 5e-6
p = np.pi

graph = Graph()

freq_node = Node.binary_ask(frequency=0.435, amplitude=A, phase=p)
LO_node = Node.oscillating(
    label="LO Node", frequency=0.435, phase=p, amplitude=A, out_name="LO_signal"
)
shift_node = Node.shift(frequency=0.435, phase=p, amplitude=A)
Q_mixer_node = Node.mixer(label="Q Mixer Node", out_name="Q_mixed_signal")
I_mixer_node = Node.mixer(label="I Mixer Node", out_name="I_mixed_signal")

Q_LPF_node = Node.lpf(
    label="Q Low Pass Filter",
    order=4,
    f_cut=0.1,
    out_name="Q_filtered_signal",
)

I_LPF_node = Node.lpf(
    label="I Low Pass Filter",
    order=4,
    f_cut=0.1,
    out_name="I_filtered_signal",
)

ASK_demodulator = Node.demodulate_binary_ask()

app = App(a, b, n, scale=1.6)
app.add_node(freq_node)
app.add_node(LO_node)
app.add_node(shift_node)
app.add_node(I_mixer_node)
app.add_node(Q_mixer_node)
app.add_node(Q_LPF_node)
app.add_node(I_LPF_node)
app.add_node(ASK_demodulator)

app.connect(LO_node, "LO_signal", I_mixer_node, "lo")
app.connect(freq_node, "modulated_signal", I_mixer_node, "signal")
app.connect(freq_node, "modulated_signal", Q_mixer_node, "signal")
app.connect(shift_node, "shifted_signal", Q_mixer_node, "lo")
app.connect(Q_mixer_node, "Q_mixed_signal", Q_LPF_node, "signal")
app.connect(I_mixer_node, "I_mixed_signal", I_LPF_node, "signal")
app.connect(I_LPF_node, "I_filtered_signal", ASK_demodulator, "I_filtered_signal")
app.connect(Q_LPF_node, "Q_filtered_signal", ASK_demodulator, "Q_filtered_signal")

app.start("RF Physics Sim")
