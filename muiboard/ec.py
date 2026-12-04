"""Embedded controller (power MCU) on UART3. Read-only helpers on purpose.

Requests: [0x81][len][cmd][payload][sum ^ 0xFF]. Commands 0x80 (power off) and
0x81 (reset) exist but are deliberately not exposed here.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import serial

FORBIDDEN_CMDS = {0x80, 0x81}  # power off, reset


@dataclass
class EcStatus:
    int_switch_pressed: bool
    power_switch_pressed: bool
    power_good: bool
    version: int


# --- pure protocol helpers (unit-tested) -------------------------------------------
def request(payload: list[int] | bytes) -> bytes:
    payload = bytes(payload)
    if payload and payload[0] in FORBIDDEN_CMDS:
        raise ValueError(f"EC command 0x{payload[0]:02x} is not allowed from this module")
    body = bytearray([0x81, len(payload)]) + payload
    body.append((sum(body) & 0xFF) ^ 0xFF)
    return bytes(body)


def reply_ok(data: bytes) -> bool:
    return len(data) >= 4 and data[0] in (0x82, 0x83) and ((sum(data[:-1]) & 0xFF) ^ 0xFF) == data[-1]


def parse_status(data: bytes) -> EcStatus:
    if not reply_ok(data) or data[2] != 0x01:
        raise ValueError(f"not a status reply: {data.hex()}")
    flags = data[3]
    return EcStatus(
        int_switch_pressed=not flags & 0x01,
        power_switch_pressed=not flags & 0x02,
        power_good=bool(flags & 0x04),
        version=data[4],
    )


def parse_power_setting(data: bytes) -> dict:
    if not reply_ok(data) or data[2:4] != b"\xf1\x00":
        raise ValueError(f"not a power-setting reply: {data.hex()}")
    v = data[4]
    return {"raw": v, "autorun": bool(v & 0x02), "power_recovery": bool(v & 0x04)}


class EC:
    def __init__(self, port: str = "/dev/ttyAMA3"):
        self._ser = serial.Serial(port, 9600, timeout=1)

    def _request(self, payload: list[int]) -> bytes:
        self._ser.reset_input_buffer()
        self._ser.write(request(payload))
        self._ser.flush()
        time.sleep(0.3)
        data = self._ser.read(self._ser.in_waiting or 1)
        if not reply_ok(data):
            raise IOError(f"bad EC reply {data.hex()}")
        return data

    def status(self) -> EcStatus:
        return parse_status(self._request([0x00]))

    def power_setting(self) -> dict:
        return parse_power_setting(self._request([0xF0, 0x00]))

    def close(self) -> None:
        self._ser.close()


if __name__ == "__main__":
    ec = EC()
    print(ec.status())
    print(ec.power_setting())
