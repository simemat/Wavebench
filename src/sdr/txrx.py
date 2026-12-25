import numpy as np

from sdr.app import App
from sdr.graph import Graph
from sdr.node import Node

a = 0
b = 3000
n = 10
f_c = 0.435
symbol_rate = 1 / 20
p = np.pi
msg = "Hello, World!"

wavelength = 0.3 / f_c
L = wavelength * 0.47
d = 5e5
A = 1
angle = np.pi / 2
Z0 = 50
Q = 8


def Z(f):  # antenna impedance
    return 73 * (1 + Q * (f / f_c - f_c / f) * 1j)


def F(theta):
    s = np.sin(theta)
    on_axis = np.abs(s) < 1e-9
    return np.where(
        on_axis, 0, np.cos(np.pi / 2 * np.cos(theta)) / np.where(on_axis, 1, s)
    )


def E(currents, theta, distance, t):
    return ((60 * currents) / distance) * F(theta)


def through_antenna(signal, t):
    f = np.fft.rfftfreq(len(signal), t[1] - t[0])
    S = np.fft.rfft(signal)
    out = np.zeros_like(S)
    out[1:] = S[1:] / (Z0 + Z(f[1:]))
    return np.fft.irfft(out, len(signal))


def tx_antenna(signal, distance, angle, t, _):
    currents = through_antenna(signal, t)
    return {"field": np.real(E(currents, angle, distance, t)), "polarisation": F(angle)}


def V_oc(E, angle):
    return E * (wavelength / np.pi) * F(angle)


def rx_antenna(E, angle, t, _):
    v_oc = V_oc(E, angle)
    return {"voltage": Z0 * through_antenna(v_oc, t)}


tx_antenna_node = Node(
    "Half-Wave Dipole Antenna",
    inputs=["signal", "distance", "angle"],
    outputs=["field", "polarisation"],
    func=tx_antenna,
    func_id="transmitter",
)

rx_antenna_node = Node(
    "Receiver Dipole Antenna",
    inputs=["E", "angle"],
    outputs=["voltage"],
    func=rx_antenna,
    func_id="receiver",
)


def msg_len(msg, *args):
    return {"message_length": len(msg)}


graph = Graph()

message = Node.const(msg, label="Message")
message_length = Node(
    label="Message Length",
    inputs=["message"],
    outputs=["message_length"],
    func=msg_len,
    func_id="message_length",
    const_outputs={"message_length"},
)
signal = Node.OOK_BASK(frequency=0.435, phase=p, symbol_rate=symbol_rate)
LO_node = Node.oscillating(
    label="LO Node", frequency=0.435, phase=p, out_name="LO_signal"
)
shift_node = Node.shift(frequency=0.435, phase=p)
Q_mixer_node = Node.mixer(label="Q Mixer Node", out_name="Q_mixed_signal")
I_mixer_node = Node.mixer(label="I Mixer Node", out_name="I_mixed_signal")

Q_LPF_node = Node.lpf(
    label="Q Low Pass Filter",
    order=4,
    f_cut=0.2,
    out_name="Q_filtered_signal",
)

I_LPF_node = Node.lpf(
    label="I Low Pass Filter",
    order=4,
    f_cut=0.2,
    out_name="I_filtered_signal",
)

ASK_demodulator = Node.demodulate_BASK(symbol_rate=symbol_rate)

app = App(a, b, n, scale=1.6)

app.add_pattern("F", F)

# TX/RX
dist_node = app.add_node(Node.const(d, label="Distance"))
angle_node = app.add_node(Node.const(angle, label="Angle"))
app.add_node(tx_antenna_node)
app.add_node(rx_antenna_node)

# SDR
app.add_node(message)
app.add_node(message_length)
app.add_node(signal)
app.add_node(LO_node)
app.add_node(shift_node)
app.add_node(I_mixer_node)
app.add_node(Q_mixer_node)
app.add_node(Q_LPF_node)
app.add_node(I_LPF_node)
app.add_node(ASK_demodulator)

# TX/RX
app.connect(signal, "modulated_signal", tx_antenna_node, "signal")
app.connect(dist_node, "value", tx_antenna_node, "distance")
app.connect(angle_node, "value", tx_antenna_node, "angle")
app.connect(tx_antenna_node, "field", rx_antenna_node, "E")

# SDR
app.connect(angle_node, "value", rx_antenna_node, "angle")
app.connect(message, "value", signal, "message")
app.connect(message, "value", message_length, "message")
app.connect(LO_node, "LO_signal", I_mixer_node, "lo")
app.connect(rx_antenna_node, "voltage", I_mixer_node, "signal")
app.connect(rx_antenna_node, "voltage", Q_mixer_node, "signal")
app.connect(shift_node, "shifted_signal", Q_mixer_node, "lo")
app.connect(Q_mixer_node, "Q_mixed_signal", Q_LPF_node, "signal")
app.connect(I_mixer_node, "I_mixed_signal", I_LPF_node, "signal")
app.connect(message_length, "message_length", ASK_demodulator, "message_length")
app.connect(I_LPF_node, "I_filtered_signal", ASK_demodulator, "I_filtered_signal")
app.connect(Q_LPF_node, "Q_filtered_signal", ASK_demodulator, "Q_filtered_signal")

app.start("RF Physics Sim")
