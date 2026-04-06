"""
XC430 双舵机图形界面：点击预设/滑块目标，平滑移动到位置（插值 + 可选 Profile 限速）。
运行: python xc430_gui.py
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from xc430_sync_control import (
    DEFAULT_BAUD,
    DEFAULT_PORT,
    POSITION_MAX,
    POSITION_MIN,
    Xc430Bus,
)


def _clamp_pos(v: float) -> int:
    return int(max(POSITION_MIN, min(POSITION_MAX, round(v))))


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


class App:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("XC430 双舵机控制")
        self.root.minsize(420, 520)

        self.bus: Xc430Bus | None = None
        self._moving = False
        self._ramp_cancel = False
        self._ramp_after_id: str | None = None

        self.var_port = tk.StringVar(value=DEFAULT_PORT)
        self.var_baud = tk.StringVar(value=str(DEFAULT_BAUD))
        self.var_duration = tk.DoubleVar(value=3.0)
        self.var_hz = tk.IntVar(value=40)
        self.var_prof_vel = tk.IntVar(value=120)
        self.var_prof_acc = tk.IntVar(value=80)

        self.var_g1 = tk.IntVar(value=2048)
        self.var_g2 = tk.IntVar(value=2048)
        self.var_status = tk.StringVar(value="未连接")

        self._build()

    def _build(self) -> None:
        pad = {"padx": 8, "pady": 4}
        f_conn = ttk.LabelFrame(self.root, text="连接")
        f_conn.pack(fill=tk.X, **pad)
        self.fr_conn = f_conn
        row0 = ttk.Frame(f_conn)
        row0.pack(fill=tk.X, padx=6, pady=4)
        ttk.Label(row0, text="串口").pack(side=tk.LEFT)
        ttk.Entry(row0, textvariable=self.var_port, width=10).pack(side=tk.LEFT, padx=4)
        ttk.Label(row0, text="波特率").pack(side=tk.LEFT, padx=(12, 0))
        ttk.Entry(row0, textvariable=self.var_baud, width=8).pack(side=tk.LEFT, padx=4)
        ttk.Button(row0, text="连接", command=self.on_connect).pack(side=tk.LEFT, padx=8)
        ttk.Button(row0, text="断开", command=self.on_disconnect).pack(side=tk.LEFT)

        f_motion = ttk.LabelFrame(self.root, text="平滑参数（越慢越不“抽”）")
        f_motion.pack(fill=tk.X, **pad)
        self.fr_smooth = f_motion
        r1 = ttk.Frame(f_motion)
        r1.pack(fill=tk.X, padx=6, pady=4)
        ttk.Label(r1, text="到位时间 (秒)").pack(side=tk.LEFT)
        sc_dur = ttk.Scale(
            r1,
            from_=0.8,
            to=12.0,
            variable=self.var_duration,
            orient=tk.HORIZONTAL,
            length=220,
        )
        sc_dur.pack(side=tk.LEFT, padx=6, fill=tk.X, expand=True)
        self.lbl_dur = ttk.Label(r1, width=6)
        self.lbl_dur.pack(side=tk.LEFT)
        self.var_duration.trace_add("write", lambda *_: self._lbl_duration_update())

        r2 = ttk.Frame(f_motion)
        r2.pack(fill=tk.X, padx=6, pady=4)
        ttk.Label(r2, text="插值频率 (Hz)").pack(side=tk.LEFT)
        sp_hz = ttk.Spinbox(r2, from_=10, to=80, textvariable=self.var_hz, width=6)
        sp_hz.pack(side=tk.LEFT, padx=6)
        ttk.Label(
            r2,
            text="（越高越顺滑，通讯更忙）",
            foreground="gray",
        ).pack(side=tk.LEFT)

        r3 = ttk.Frame(f_motion)
        r3.pack(fill=tk.X, padx=6, pady=4)
        ttk.Label(r3, text="Profile 速度").pack(side=tk.LEFT)
        sp_pv = ttk.Spinbox(r3, from_=0, to=500, textvariable=self.var_prof_vel, width=6)
        sp_pv.pack(side=tk.LEFT, padx=4)
        ttk.Label(r3, text="加速度").pack(side=tk.LEFT, padx=(8, 0))
        sp_pa = ttk.Spinbox(r3, from_=0, to=500, textvariable=self.var_prof_acc, width=6)
        sp_pa.pack(side=tk.LEFT, padx=4)
        ttk.Label(r3, text="(0=舵机默认上限)", foreground="gray").pack(side=tk.LEFT, padx=6)

        f_pre = ttk.LabelFrame(self.root, text="预设动作（点击后平滑移动）")
        f_pre.pack(fill=tk.X, **pad)
        self.fr_presets = f_pre
        grid = ttk.Frame(f_pre)
        grid.pack(padx=6, pady=6)
        presets = [
            ("中位", 2048, 2048),
            ("姿态 A", 1024, 3072),
            ("姿态 B", 3072, 1024),
            ("收拢", 1536, 1536),
            ("张开", 2560, 2560),
            ("低 / 低", 512, 512),
            ("高 / 高", 3584, 3584),
        ]
        for i, (name, a, b) in enumerate(presets):
            r, c = divmod(i, 3)
            ttk.Button(grid, text=name, width=12, command=lambda g1=a, g2=b: self.move_preset(g1, g2)).grid(
                row=r, column=c, padx=4, pady=4, sticky=tk.EW
            )
        for c in range(3):
            grid.columnconfigure(c, weight=1)

        f_sl = ttk.LabelFrame(self.root, text="自定义目标")
        f_sl.pack(fill=tk.BOTH, expand=True, **pad)
        self.fr_custom = f_sl
        ttk.Label(f_sl, text=f"ID 1 目标 ({POSITION_MIN}-{POSITION_MAX})").pack(anchor=tk.W, padx=8)
        s1 = ttk.Scale(
            f_sl,
            from_=POSITION_MIN,
            to=POSITION_MAX,
            variable=self.var_g1,
            orient=tk.HORIZONTAL,
        )
        s1.pack(fill=tk.X, padx=8, pady=2)
        ttk.Label(f_sl, text=f"ID 2 目标 ({POSITION_MIN}-{POSITION_MAX})").pack(anchor=tk.W, padx=8)
        s2 = ttk.Scale(
            f_sl,
            from_=POSITION_MIN,
            to=POSITION_MAX,
            variable=self.var_g2,
            orient=tk.HORIZONTAL,
        )
        s2.pack(fill=tk.X, padx=8, pady=2)
        ttk.Button(f_sl, text="移动到滑块位置", command=self.move_from_sliders).pack(pady=8)

        f_act = ttk.Frame(self.root)
        f_act.pack(fill=tk.X, **pad)
        ttk.Button(f_act, text="停止当前移动", command=self.on_stop_ramp).pack(side=tk.LEFT, padx=8, pady=6)
        ttk.Button(f_act, text="扭矩开启", command=self.on_torque_on).pack(side=tk.LEFT, padx=4, pady=6)
        ttk.Button(f_act, text="扭矩关闭", command=self.on_torque_off).pack(side=tk.LEFT, padx=4, pady=6)
        ttk.Button(f_act, text="刷新当前位置", command=self.refresh_positions).pack(side=tk.LEFT, padx=4, pady=6)

        ttk.Label(self.root, textvariable=self.var_status, wraplength=400).pack(fill=tk.X, padx=10, pady=6)

        self.root.protocol("WM_DELETE_WINDOW", self.on_quit)
        self._lbl_duration_update()

    def _lbl_duration_update(self) -> None:
        try:
            self.lbl_dur.configure(text=f"{self.var_duration.get():.1f}s")
        except tk.TclError:
            pass

    def _walk_set_state(self, w: tk.Widget, state: str) -> None:
        if isinstance(w, (ttk.Button, ttk.Scale, ttk.Spinbox, ttk.Entry)):
            try:
                w.configure(state=state)
            except tk.TclError:
                pass
        for c in w.winfo_children():
            self._walk_set_state(c, state)

    def _require_bus(self) -> Xc430Bus | None:
        if self.bus is None:
            messagebox.showwarning("提示", "请先点击「连接」。")
            return None
        return self.bus

    def on_connect(self) -> None:
        if self.bus is not None:
            return
        try:
            baud = int(self.var_baud.get().strip())
        except ValueError:
            messagebox.showerror("错误", "波特率必须是整数。")
            return
        port = self.var_port.get().strip()
        b = Xc430Bus(port=port, baudrate=baud)
        try:
            b.open()
            try:
                b.set_profile_motion_all(self.var_prof_vel.get(), self.var_prof_acc.get())
            except Exception as pe:
                messagebox.showwarning(
                    "Profile 未写入",
                    f"已连接，但写入 Profile 速度/加速度失败，将仅用界面插值平滑：\n{pe}",
                )
            b.set_torque_all(True)
            pos = b.read_present_positions_sync()
        except Exception as e:
            try:
                b.close()
            except Exception:
                pass
            messagebox.showerror("连接失败", str(e))
            return
        self.bus = b
        self.var_status.set(
            "已连接 | "
            + " ".join(f"ID{k}→{pos[k]}" for k in sorted(pos))
        )

    def on_disconnect(self) -> None:
        self._ramp_cancel = True
        if self._ramp_after_id is not None:
            try:
                self.root.after_cancel(self._ramp_after_id)
            except Exception:
                pass
            self._ramp_after_id = None
        self._moving = False
        if self.bus is not None:
            try:
                self.bus.set_torque_all(False)
            except Exception:
                pass
            try:
                self.bus.close()
            except Exception:
                pass
            self.bus = None
        self.var_status.set("已断开")

    def on_torque_off(self) -> None:
        b = self._require_bus()
        if not b:
            return
        try:
            b.set_torque_all(False)
            self.var_status.set("扭矩已关闭（可手掰）。需要时再点「扭矩开启」。")
        except Exception as e:
            messagebox.showerror("错误", str(e))

    def on_torque_on(self) -> None:
        b = self._require_bus()
        if not b:
            return
        try:
            b.set_torque_all(True)
            self.var_status.set("扭矩已开启")
        except Exception as e:
            messagebox.showerror("错误", str(e))

    def refresh_positions(self) -> None:
        b = self._require_bus()
        if not b:
            return
        try:
            pos = b.read_present_positions_sync()
            self.var_status.set(" | ".join(f"ID{k}→{pos[k]}" for k in sorted(pos)))
        except Exception as e:
            messagebox.showerror("读取失败", str(e))

    def move_preset(self, g1: int, g2: int) -> None:
        self.var_g1.set(g1)
        self.var_g2.set(g2)
        self._start_smooth_move({1: g1, 2: g2})

    def move_from_sliders(self) -> None:
        g1 = _clamp_pos(float(self.var_g1.get()))
        g2 = _clamp_pos(float(self.var_g2.get()))
        self._start_smooth_move({1: g1, 2: g2})

    def _start_smooth_move(self, goals: dict[int, int]) -> None:
        b = self._require_bus()
        if not b or self._moving:
            return
        try:
            start = b.read_present_positions_sync()
        except Exception as e:
            messagebox.showerror("读取位置失败", str(e))
            return

        dur = float(self.var_duration.get())
        hz = int(self.var_hz.get())
        dur = max(0.2, dur)
        hz = max(5, min(80, hz))
        steps = max(1, int(round(dur * hz)))
        delay_ms = max(1, int(round(1000.0 * dur / steps)))

        start_c = {k: _clamp_pos(float(start[k])) for k in b.servo_ids}
        goal_c = {k: _clamp_pos(float(goals[k])) for k in b.servo_ids}

        self._moving = True
        self._ramp_cancel = False
        self._ramp_step = 0
        self._ramp_steps = steps
        self._ramp_delay_ms = delay_ms
        self._ramp_start = start_c
        self._ramp_goal = goal_c
        self._set_motion_widgets_disabled(True)
        self.var_status.set(f"移动中… {dur:.1f}s / {steps} 步")
        self._tick_ramp()

    def _set_motion_widgets_disabled(self, motion_busy: bool) -> None:
        """移动中禁用易冲突控件；连接区保持可用以便断开。"""
        state = tk.DISABLED if motion_busy else tk.NORMAL
        for fr in (self.fr_smooth, self.fr_presets, self.fr_custom):
            self._walk_set_state(fr, state)

    def _tick_ramp(self) -> None:
        if self._ramp_cancel or self.bus is None:
            self._finish_ramp()
            return
        i = self._ramp_step
        n = self._ramp_steps
        t_lin = (i + 1) / float(n)
        t = smoothstep(t_lin)
        pos: dict[int, int] = {}
        for sid in self.bus.servo_ids:
            s = self._ramp_start[sid]
            g = self._ramp_goal[sid]
            pos[sid] = _clamp_pos(s + (g - s) * t)
        try:
            self.bus.set_goal_positions_sync(pos)
        except Exception as e:
            messagebox.showerror("移动失败", str(e))
            self._finish_ramp()
            return

        self._ramp_step += 1
        if self._ramp_step >= n:
            self._finish_ramp()
            return

        self._ramp_after_id = self.root.after(self._ramp_delay_ms, self._tick_ramp)

    def _finish_ramp(self) -> None:
        self._ramp_after_id = None
        self._moving = False
        self._ramp_cancel = False
        self._set_motion_widgets_disabled(False)
        if self.bus:
            try:
                p = self.bus.read_present_positions_sync()
                self.var_status.set(
                    "就绪 | " + " ".join(f"ID{k}→{p[k]}" for k in sorted(p))
                )
            except Exception:
                self.var_status.set("就绪")

    def on_stop_ramp(self) -> None:
        self._ramp_cancel = True
        if self._ramp_after_id is not None:
            try:
                self.root.after_cancel(self._ramp_after_id)
            except Exception:
                pass
            self._ramp_after_id = None
        if self._moving:
            self._finish_ramp()
            self.var_status.set("已停止插值（舵机保持当前位置）")

    def on_quit(self) -> None:
        self.on_disconnect()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    App().run()


if __name__ == "__main__":
    main()
