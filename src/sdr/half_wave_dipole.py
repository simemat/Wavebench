import numpy as np

from sdr.app import App
from sdr.node import Node

a = 0
b = 2.08e-6
n = 10_000_000_000
f_c = 435e6
symbol_rate = 50e6
c = 3e8
p = np.pi

message = "Hello, World!"

wavelength = 3e8 / f_c
L = wavelength * 0.47
d = 5e5
A = 1
angle = np.pi / 2
Z0 = 50  # transmitter impedance
Q = 8


def Z(f):  # antenna impedance
    return 73 * (1 + Q * (f / f_c - f_c / f) * 1j)


def V(t):
    return A * np.cos(2 * np.pi * f_c * t)


def F(theta):
    return np.cos((np.pi / 2) * np.cos(theta)) / np.sin(theta)


def I(f, t):
    return V(t) / (Z0 + Z(f))


def E(currents, theta, distance, t):
    return ((60 * currents) / distance) * F(theta)


def signal(frequency, t):
    return {"signal": A * np.cos(2 * np.pi * frequency * t)}


def through_antenna(signal, t):
    f = np.fft.rfftfreq(len(signal), t[1] - t[0])
    S = np.fft.rfft(signal)
    out = np.zeros_like(S)
    out[1:] = S[1:] / (Z0 + Z(f[1:]))
    return np.fft.irfft(out, len(signal))


def tx_antenna(signal, distance, angle, t, _):
    currents = through_antenna(signal, t)
    return {"field": np.real(E(currents, angle, distance, t))}


def V_oc(E, angle):
    return E * (wavelength / np.pi) * F(angle)


def V_rx(V_oc, f):
    return V_oc * Z0 / (Z0 + Z(f))


def rx_antenna(E, angle, t, _):
    v_oc = V_oc(E, angle)
    return {"voltage": Z0 * through_antenna(v_oc, t)}


app = App(a, b, n, scale=1.6)

tx_antenna_node = Node(
    "Half-Wave Dipole Antenna",
    inputs=["signal", "distance", "angle"],
    outputs=["field"],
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

dist_node = app.add_node(Node.const(d, label="Distance"))
angle_node = app.add_node(Node.const(angle, label="Angle"))
message_node = app.add_node(Node.const(message, label="Message"))
app.add_node(tx_antenna_node)
app.add_node(rx_antenna_node)
signal_generator = app.add_node(
    Node.OOK_BASK(frequency=f_c, amplitude=A, phase=p, symbol_rate=symbol_rate)
)

app.connect(message_node, "value", signal_generator, "message")
app.connect(signal_generator, "modulated_signal", tx_antenna_node, "signal")
app.connect(dist_node, "value", tx_antenna_node, "distance")
app.connect(angle_node, "value", tx_antenna_node, "angle")
app.connect(tx_antenna_node, "field", rx_antenna_node, "E")
app.connect(angle_node, "value", rx_antenna_node, "angle")

app.start("Half-Wave Dipole Antenna")
