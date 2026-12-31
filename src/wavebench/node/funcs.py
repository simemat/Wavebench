import numpy as np
from numpy.typing import NDArray
from scipy.signal import butter, sosfilt, sosfilt_zi
from scipy.ndimage import minimum_filter1d, maximum_filter1d

from wavebench.storage import Vector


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
    window = 17

    bits_count = int(message_length) * 8
    if len(levels) >= bits_count and not state.get("decoded"):
        levels = levels[:bits_count]
        low = minimum_filter1d(levels, window)
        high = maximum_filter1d(levels, window)
        threshold = (low + high) / 2
        bits = (levels > threshold).astype(np.uint8)
        text = np.packbits(bits).tobytes().decode("ascii", errors="replace")
        print(text)
        state["decoded"] = True
        state["bits"] = bits

    bits = state.get("bits", np.zeros(1))
    bit_signal = np.resize(np.repeat(bits.astype(np.float64), sps), len(t))
    return {outputs[0]: bit_signal}


def orbiting(position, trajectory, mass, t, outputs, state):
    dt = t[1] - t[0]
    position: tuple[float, float, float] = state.get("position", position)
    trajectory: tuple[float, float, float] = state.get("trajectory", trajectory)

    if type(position) is tuple:
        position = Vector(np.asarray(position, dtype=np.float64))

    if type(trajectory) is tuple:
        trajectory = Vector(np.asarray(trajectory, dtype=np.float64))

    n = len(t)
    pos_out = Vector(np.empty((n, 3)))
    traj_out = Vector(np.empty((n, 3)))

    for i in range(n):
        r = np.linalg.norm(position)
        a = -6.674e-11 * 5.9722e24 / r**2 * (position / r)

        trajectory += a * dt
        position += trajectory * dt
        pos_out[i] = position
        traj_out[i] = trajectory

    state["position"] = position.copy()
    state["trajectory"] = trajectory.copy()

    return {
        outputs[0]: pos_out,
        outputs[1]: traj_out,
    }


def ground_station(position, t, outputs, state):
    position = state.get("position", position)
    if type(position) is tuple:
        position = Vector(np.asarray(position, dtype=np.float64))

    EARTH_ROT_Z = 0.4651

    position[::2] += EARTH_ROT_Z * t

    return {outputs[0]: position}
