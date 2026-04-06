"""
同步控制两个 XC430-W240（Protocol 2.0，57600，COM6）。
依赖: pip install -r requirements.txt
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Iterable, Sequence

from dynamixel_sdk import (
    COMM_SUCCESS,
    DXL_HIBYTE,
    DXL_HIWORD,
    DXL_LOBYTE,
    DXL_LOWORD,
    GroupSyncRead,
    GroupSyncWrite,
    PacketHandler,
    PortHandler,
)

# XC430-W240 (Protocol 2.0)；OPERATING_MODE=11 默认已为位置模式，此处不修改。
ADDR_TORQUE_ENABLE = 64
ADDR_PROFILE_ACCELERATION = 108
ADDR_PROFILE_VELOCITY = 112
ADDR_GOAL_POSITION = 116
ADDR_PRESENT_POSITION = 132

LEN_TORQUE = 1
LEN_GOAL_POSITION = 4
LEN_PRESENT_POSITION = 4

TORQUE_ON = 1
TORQUE_OFF = 0

POSITION_MIN = 0
POSITION_MAX = 4095

DEFAULT_PORT = "COM6"
DEFAULT_BAUD = 57600
DEFAULT_IDS: tuple[int, ...] = (1, 2)


def _pack_u32_position(pos: int) -> Sequence[int]:
    if not POSITION_MIN <= pos <= POSITION_MAX:
        raise ValueError(f"目标位置须在 {POSITION_MIN}-{POSITION_MAX} 之间，收到: {pos}")
    return (
        DXL_LOBYTE(DXL_LOWORD(pos)),
        DXL_HIBYTE(DXL_LOWORD(pos)),
        DXL_LOBYTE(DXL_HIWORD(pos)),
        DXL_HIBYTE(DXL_HIWORD(pos)),
    )


def _unpack_signed_32(raw: int) -> int:
    """Present Position 等寄存器按有符号 32 位解释（与官方示例一致）。"""
    if raw > 0x7FFFFFFF:
        return raw - 0x100000000
    return raw


class Xc430Bus:
    def __init__(
        self,
        port: str = DEFAULT_PORT,
        baudrate: int = DEFAULT_BAUD,
        servo_ids: Iterable[int] = DEFAULT_IDS,
    ) -> None:
        self._port = port
        self._baudrate = baudrate
        self.servo_ids = tuple(servo_ids)
        self._port_handler = PortHandler(port)
        self._packet_handler = PacketHandler(2.0)
        self._open = False

    def open(self) -> None:
        if self._open:
            return
        if not self._port_handler.openPort():
            raise OSError(f"无法打开串口: {self._port}")
        if not self._port_handler.setBaudRate(self._baudrate):
            self._port_handler.closePort()
            raise OSError(f"无法设置波特率: {self._baudrate}")
        self._open = True

    def close(self) -> None:
        if self._open:
            self._port_handler.closePort()
            self._open = False

    def _check_result(self, dxl_comm_result: int, dxl_error: int, what: str) -> None:
        if dxl_comm_result != COMM_SUCCESS:
            raise RuntimeError(f"{what} 通讯失败: {self._packet_handler.getTxRxResult(dxl_comm_result)}")
        if dxl_error != 0:
            raise RuntimeError(f"{what} 舵机报错: {self._packet_handler.getRxPacketError(dxl_error)}")

    def set_torque(self, servo_id: int, enabled: bool) -> None:
        v = TORQUE_ON if enabled else TORQUE_OFF
        rc, err = self._packet_handler.write1ByteTxRx(
            self._port_handler, servo_id, ADDR_TORQUE_ENABLE, v
        )
        self._check_result(rc, err, f"ID {servo_id} Torque")

    def set_torque_all(self, enabled: bool) -> None:
        for sid in self.servo_ids:
            self.set_torque(sid, enabled)

    def set_profile_motion_all(self, profile_velocity: int, profile_acceleration: int) -> None:
        """降低 Profile Velocity / Acceleration 可减轻单次目标点之间的冲击（配合分段插值更顺）。"""
        for sid in self.servo_ids:
            rc, err = self._packet_handler.write4ByteTxRx(
                self._port_handler, sid, ADDR_PROFILE_ACCELERATION, profile_acceleration
            )
            self._check_result(rc, err, f"ID {sid} Profile Acceleration")
            rc, err = self._packet_handler.write4ByteTxRx(
                self._port_handler, sid, ADDR_PROFILE_VELOCITY, profile_velocity
            )
            self._check_result(rc, err, f"ID {sid} Profile Velocity")

    def set_goal_positions_sync(self, positions: dict[int, int]) -> None:
        """positions: id -> 0..4095"""
        gsw = GroupSyncWrite(
            self._port_handler,
            self._packet_handler,
            ADDR_GOAL_POSITION,
            LEN_GOAL_POSITION,
        )
        for sid in self.servo_ids:
            if sid not in positions:
                raise KeyError(f"缺少舵机 ID {sid} 的目标位置")
            param = list(_pack_u32_position(positions[sid]))
            if not gsw.addParam(sid, param):
                raise RuntimeError(f"GroupSyncWrite addParam 失败: ID {sid}")
        rc = gsw.txPacket()
        if rc != COMM_SUCCESS:
            raise RuntimeError(f"同步写 Goal Position 失败: {self._packet_handler.getTxRxResult(rc)}")

    def read_present_positions_sync(self) -> dict[int, int]:
        gsr = GroupSyncRead(
            self._port_handler,
            self._packet_handler,
            ADDR_PRESENT_POSITION,
            LEN_PRESENT_POSITION,
        )
        for sid in self.servo_ids:
            if not gsr.addParam(sid):
                raise RuntimeError(f"GroupSyncRead addParam 失败: ID {sid}")
        rc = gsr.txRxPacket()
        self._check_result(rc, 0, "同步读 Present Position")
        out: dict[int, int] = {}
        for sid in self.servo_ids:
            raw = gsr.getData(sid, ADDR_PRESENT_POSITION, LEN_PRESENT_POSITION)
            out[sid] = _unpack_signed_32(raw)
        return out


def main() -> None:
    p = argparse.ArgumentParser(description="XC430 双舵机同步位置控制（Dynamixel SDK）")
    p.add_argument("--port", default=DEFAULT_PORT, help="串口，默认 COM6")
    p.add_argument("--baud", type=int, default=DEFAULT_BAUD, help="波特率，默认 57600")
    p.add_argument("--id1-goal", type=int, default=2048, metavar="N", help="ID 1 目标位置 0-4095")
    p.add_argument("--id2-goal", type=int, default=2048, metavar="N", help="ID 2 目标位置 0-4095")
    p.add_argument("--dwell", type=float, default=0.5, help="到位后等待秒数再读位置")
    args = p.parse_args()

    bus_kw = dict(port=args.port, baudrate=args.baud, servo_ids=DEFAULT_IDS)
    bus = Xc430Bus(**bus_kw)
    try:
        bus.open()
        bus.set_torque_all(True)
        bus.set_goal_positions_sync({1: args.id1_goal, 2: args.id2_goal})
        time.sleep(args.dwell)
        pos = bus.read_present_positions_sync()
        for sid in sorted(pos):
            print(f"ID {sid} Present Position: {pos[sid]}")
    finally:
        try:
            bus.set_torque_all(False)
        except Exception as e:
            print(f"关闭扭矩时出错: {e}", file=sys.stderr)
        bus.close()


if __name__ == "__main__":
    main()
