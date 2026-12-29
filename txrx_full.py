import numpy as np

from sdr.app import App
from sdr.node import Graph
from sdr.node import Node
from sdr.storage import Vector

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
    return {"field": np.real(E(currents, angle, distance, t))}


def V_oc(E, angle):
    return E * (wavelength / np.pi) * F(angle)


def rx_antenna(E, angle, t, _):
    v_oc = V_oc(E, angle)
    return {"voltage": Z0 * through_antenna(v_oc, t)}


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


def msg_len(msg, *args):
    return {"message_length": len(msg)}


message = Node.const(msg, label="Message")
message_length = Node(
    label="Message Length",
    inputs=["message"],
    outputs=["message_length"],
    func=msg_len,
    func_id="message_length",
    const_outputs={"message_length"},
)
signal = Node.modulator(frequency=0.435, phase=p, symbol_rate=symbol_rate)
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

ASK_demodulator = Node.demodulator(symbol_rate=symbol_rate)


def calc_angle_dist(gs_pos, sat_pos, t, _):
    bv = sat_pos.values
    av = np.broadcast_to(gs_pos.values, bv.shape)
    a = np.linalg.norm(av, axis=1)
    b = np.linalg.norm(bv, axis=1)
    dist = np.linalg.norm(av - bv, axis=1)

    rel = bv - av
    sin_el = np.sum(rel * av, axis=1) / (dist * a)
    angle = np.arcsin(np.clip(sin_el, -1.0, 1.0))

    return {
        "distance": dist,
        "angle": angle,
    }


R_earth = 6_371_000
# Ground segment: message -> modulator -> tx antenna.
# Exposes the ground station position (gs_pos) so the app-level
# dist_angle node can compute distance/angle, and takes distance/angle
# back in as inputs for the tx antenna. Also exposes the radiated
# field and the message length (the receiver needs it to know where
# to stop decoding).
ground_segment = Graph()

ground_station = Node.const(
    Vector(np.asarray([2_813_554.0, 516_133.0, 5_681_602.0])),
    label="Ground Station (Trondheim)",
)
ground_dist_angle = Node(
    label="Distance",
    inputs=["gs_pos", "sat_pos"],
    outputs=["distance", "angle"],
    func=calc_angle_dist,
)

ground_station_id = ground_segment.add_node(ground_station)
ground_segment.add_node(message)
message_length_id = ground_segment.add_node(message_length)
ground_segment.add_node(signal)
tx_antenna_id = ground_segment.add_node(tx_antenna_node)

ground_segment.connect(message, "value", signal, "message")
ground_segment.connect(message, "value", message_length, "message")
ground_segment.connect(signal, "modulated_signal", tx_antenna_node, "signal")

ground_segment.outputs = {
    "field": (tx_antenna_id, "field"),
    "message_length": (message_length_id, "message_length"),
    "gs_pos": (ground_station_id, "value"),
}
ground_segment.inputs = {
    "angle": (tx_antenna_id, "angle"),
    "distance": (tx_antenna_id, "distance"),
}

# Space segment: rx antenna -> I/Q mixers -> LPFs -> BASK demodulator.
# Takes the field radiated by the ground segment (as "E") and the
# message length from the ground segment; everything else (local
# oscillator, angle) is generated locally.
space_segment = Graph()

satellite = Node.orbiting((R_earth + 500_000, 0, 0), (0.000, 4766, 6013), 10)

E_in = Node(label="E (ext)", outputs=["value"])
message_length_in = Node(label="Message Length (ext)", outputs=["value"])
# space_angle = Node.const(angle, label="Angle")

E_in_id = space_segment.add_node(E_in)
message_length_in_id = space_segment.add_node(message_length_in)
satellite_id = space_segment.add_node(satellite)
# space_segment.add_node(space_angle)
rx_antenna_id = space_segment.add_node(rx_antenna_node)
space_segment.add_node(LO_node)
space_segment.add_node(shift_node)
space_segment.add_node(I_mixer_node)
space_segment.add_node(Q_mixer_node)
space_segment.add_node(Q_LPF_node)
space_segment.add_node(I_LPF_node)
ASK_demodulator_id = space_segment.add_node(ASK_demodulator)

space_segment.connect(E_in, "value", rx_antenna_node, "E")
# space_segment.connect(space_angle, "value", rx_antenna_node, "angle")
space_segment.connect(LO_node, "LO_signal", I_mixer_node, "lo")
space_segment.connect(rx_antenna_node, "voltage", I_mixer_node, "signal")
space_segment.connect(rx_antenna_node, "voltage", Q_mixer_node, "signal")
space_segment.connect(shift_node, "shifted_signal", Q_mixer_node, "lo")
space_segment.connect(Q_mixer_node, "Q_mixed_signal", Q_LPF_node, "signal")
space_segment.connect(I_mixer_node, "I_mixed_signal", I_LPF_node, "signal")
space_segment.connect(message_length_in, "value", ASK_demodulator, "message_length")
space_segment.connect(
    I_LPF_node, "I_filtered_signal", ASK_demodulator, "I_filtered_signal"
)
space_segment.connect(
    Q_LPF_node, "Q_filtered_signal", ASK_demodulator, "Q_filtered_signal"
)

space_segment.inputs = {
    "E": (E_in_id, "value"),
    "message_length": (message_length_in_id, "value"),
    "angle": (rx_antenna_id, "angle"),
}
space_segment.outputs = {
    "demodulated_signal": (ASK_demodulator_id, "demodulated_signal"),
    "sat_pos": (satellite_id, "position"),
}

ground_segment_node = Node(
    label="Ground Segment",
    inputs=["distance", "angle"],
    outputs=["field", "message_length", "gs_pos"],
    graph=ground_segment,
)
space_segment_node = Node(
    label="Space Segment",
    inputs=["E", "message_length", "angle"],
    outputs=["demodulated_signal", "sat_pos"],
    graph=space_segment,
)

app = App(a, b, n, scale=1.6)

app.add_pattern("F", F)

app.add_node(ground_segment_node)
app.add_node(space_segment_node)
# dist_angle lives outside both segments: it needs gs_pos from the
# ground segment and sat_pos from the space segment, and feeds
# distance/angle back into both.
g_dist_angle_id = app.add_node(ground_dist_angle)

app.connect(ground_segment_node, "gs_pos", ground_dist_angle, "gs_pos")
app.connect(space_segment_node, "sat_pos", ground_dist_angle, "sat_pos")

app.connect(ground_dist_angle, "distance", ground_segment_node, "distance")
app.connect(ground_dist_angle, "angle", ground_segment_node, "angle")
app.connect(ground_dist_angle, "angle", space_segment_node, "angle")

app.connect(ground_segment_node, "field", space_segment_node, "E")
app.connect(ground_segment_node, "message_length", space_segment_node, "message_length")


app.start("RF Physics Sim")
