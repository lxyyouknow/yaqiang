import ctypes
import json
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk


user32 = ctypes.windll.user32

VK_XBUTTON1 = 0x05
MOUSEEVENTF_MOVE = 0x0001
GA_ROOT = 2


def get_config_path():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).with_name("speed_presets.json")
    return Path(__file__).with_name("speed_presets.json")


CONFIG_PATH = get_config_path()


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class MouseAutoDownApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Mouse Auto Down")
        self.root.geometry("560x560")
        self.root.minsize(560, 560)
        self.root.configure(bg="#111827")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.running = False
        self.active_profile_name = ""
        self.editing_preset_name = ""
        self.start_armed_at = 0.0
        self.last_trigger_started_at = 0.0
        self.trigger_started_at = 0.0
        self.trigger_was_pressed = False
        self.active_config = {}
        self.presets = self._load_presets()
        self.pending_status_text = "当前状态：未开启"

        self.preset_name_var = tk.StringVar()
        self.selected_preset_var = tk.StringVar()
        self.vertical_step_var = tk.StringVar(value="3")
        self.horizontal_step_var = tk.StringVar(value="0")
        self.interval_ms_var = tk.StringVar(value="60")
        self.max_duration_var = tk.StringVar(value="2.5")
        self.cooldown_ms_var = tk.StringVar(value="1200")

        self.status_var = tk.StringVar(value="当前状态：未开启")
        self.current_preset_var = tk.StringVar(value="当前配置：未使用")
        self.hint_var = tk.StringVar(value="开启后，按住鼠标第一个侧键触发")
        self.editor_var = tk.StringVar(value="预设编辑：新建模式")

        self.stop_event = threading.Event()
        self.worker = threading.Thread(target=self._move_loop, name="MouseAutoDownWorker", daemon=True)

        self.start_button = None
        self.stop_button = None
        self.update_button = None
        self.preset_combo = None

        self._build_ui()
        self._refresh_preset_options()
        self._update_button_states()
        self._update_editor_buttons()
        self._schedule_status_refresh()

        self.worker.start()

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Preset.TCombobox",
            fieldbackground="#1F2937",
            background="#1F2937",
            foreground="#F9FAFB",
        )

        tk.Label(
            self.root,
            text="鼠标侧键下移工具",
            bg="#111827",
            fg="#F9FAFB",
            font=("Segoe UI Semibold", 16),
        ).pack(pady=(18, 10))

        tk.Label(
            self.root,
            textvariable=self.hint_var,
            bg="#111827",
            fg="#9CA3AF",
            font=("Segoe UI", 10),
        ).pack(pady=(0, 14))

        form = tk.Frame(self.root, bg="#111827")
        form.pack(pady=(0, 10))

        self._add_form_row(form, 0, "预设名：", self.preset_name_var)
        self._add_form_row(form, 1, "垂直步长：", self.vertical_step_var, "像素/次")
        self._add_form_row(form, 2, "水平偏移：", self.horizontal_step_var, "像素/次")
        self._add_form_row(form, 3, "执行间隔：", self.interval_ms_var, "毫秒")
        self._add_form_row(form, 4, "最长持续：", self.max_duration_var, "秒")
        self._add_form_row(form, 5, "触发冷却：", self.cooldown_ms_var, "毫秒")

        tk.Label(
            self.root,
            textvariable=self.editor_var,
            bg="#111827",
            fg="#C084FC",
            font=("Segoe UI Semibold", 10),
        ).pack(pady=(0, 10))

        preset_action_frame = tk.Frame(self.root, bg="#111827")
        preset_action_frame.pack(pady=(0, 12))

        tk.Button(
            preset_action_frame,
            text="保存新预设",
            width=12,
            bg="#2563EB",
            fg="white",
            activebackground="#1D4ED8",
            activeforeground="white",
            relief=tk.FLAT,
            command=self.save_preset,
        ).pack(side=tk.LEFT, padx=6)

        self.update_button = tk.Button(
            preset_action_frame,
            text="更新预设",
            width=12,
            bg="#374151",
            fg="#9CA3AF",
            activebackground="#374151",
            activeforeground="#9CA3AF",
            relief=tk.FLAT,
            state=tk.DISABLED,
            command=self.update_preset,
        )
        self.update_button.pack(side=tk.LEFT, padx=6)

        tk.Button(
            preset_action_frame,
            text="清空编辑",
            width=12,
            bg="#4B5563",
            fg="white",
            activebackground="#374151",
            activeforeground="white",
            relief=tk.FLAT,
            command=self.clear_editor,
        ).pack(side=tk.LEFT, padx=6)

        preset_select_frame = tk.Frame(self.root, bg="#111827")
        preset_select_frame.pack(pady=(0, 14))

        tk.Label(
            preset_select_frame,
            text="选择预设：",
            bg="#111827",
            fg="#E5E7EB",
            font=("Segoe UI", 11),
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.preset_combo = ttk.Combobox(
            preset_select_frame,
            textvariable=self.selected_preset_var,
            width=28,
            state="readonly",
            style="Preset.TCombobox",
        )
        self.preset_combo.pack(side=tk.LEFT)
        self.preset_combo.bind("<<ComboboxSelected>>", self.on_preset_selected)

        button_frame = tk.Frame(self.root, bg="#111827")
        button_frame.pack(pady=(0, 14))

        self.start_button = tk.Button(
            button_frame,
            text="开启",
            width=14,
            bg="#10B981",
            fg="white",
            activebackground="#059669",
            activeforeground="white",
            relief=tk.FLAT,
            command=self.start_tool,
        )
        self.start_button.pack(side=tk.LEFT, padx=8)

        self.stop_button = tk.Button(
            button_frame,
            text="停止",
            width=14,
            bg="#374151",
            fg="#9CA3AF",
            activebackground="#374151",
            activeforeground="#9CA3AF",
            relief=tk.FLAT,
            command=self.stop_tool,
            state=tk.DISABLED,
        )
        self.stop_button.pack(side=tk.LEFT, padx=8)
        self.stop_button.bind("<ButtonPress-1>", self._on_stop_button_press, add="+")

        tk.Label(
            self.root,
            textvariable=self.status_var,
            bg="#111827",
            fg="#FBBF24",
            font=("Segoe UI Semibold", 11),
        ).pack(pady=(4, 8))

        tk.Label(
            self.root,
            textvariable=self.current_preset_var,
            bg="#111827",
            fg="#60A5FA",
            font=("Segoe UI Semibold", 11),
        ).pack(pady=(0, 8))

        tk.Label(
            self.root,
            text="触发键固定为鼠标第一个侧键。参数全部为固定值，不做随机抖动。鼠标停在本窗口上方时不会触发。",
            bg="#111827",
            fg="#6B7280",
            font=("Segoe UI", 9),
            wraplength=500,
            justify="center",
        ).pack()

    def _add_form_row(self, parent, row, label_text, variable, unit_text=""):
        tk.Label(
            parent,
            text=label_text,
            bg="#111827",
            fg="#E5E7EB",
            font=("Segoe UI", 11),
        ).grid(row=row, column=0, padx=(0, 8), pady=4, sticky="e")

        tk.Entry(
            parent,
            textvariable=variable,
            width=16,
            justify="center",
            font=("Segoe UI", 11),
        ).grid(row=row, column=1, padx=(0, 8), pady=4)

        tk.Label(
            parent,
            text=unit_text,
            bg="#111827",
            fg="#9CA3AF",
            font=("Segoe UI", 10),
        ).grid(row=row, column=2, pady=4, sticky="w")

    def _default_presets(self):
        return {
            "基础模式": {
                "vertical_step": 3,
                "horizontal_step": 0,
                "interval_ms": 60,
                "max_duration_s": 2.5,
                "cooldown_ms": 1200,
            },
            "轻下移": {
                "vertical_step": 2,
                "horizontal_step": 0,
                "interval_ms": 70,
                "max_duration_s": 2.0,
                "cooldown_ms": 1200,
            },
            "强下移": {
                "vertical_step": 4,
                "horizontal_step": 0,
                "interval_ms": 55,
                "max_duration_s": 2.5,
                "cooldown_ms": 1200,
            },
        }

    def _normalize_preset(self, preset_value):
        if isinstance(preset_value, int):
            return {
                "vertical_step": preset_value,
                "horizontal_step": 0,
                "interval_ms": 60,
                "max_duration_s": 2.5,
                "cooldown_ms": 1200,
            }

        if not isinstance(preset_value, dict):
            return None

        try:
            vertical_step = int(preset_value["vertical_step"])
            horizontal_step = int(preset_value.get("horizontal_step", 0))
            interval_ms = int(preset_value.get("interval_ms", 60))
            max_duration_s = float(preset_value.get("max_duration_s", 2.5))
            cooldown_ms = int(preset_value.get("cooldown_ms", 1200))
        except (KeyError, TypeError, ValueError):
            return None

        if vertical_step <= 0 or interval_ms <= 0 or max_duration_s <= 0 or cooldown_ms < 0:
            return None

        return {
            "vertical_step": vertical_step,
            "horizontal_step": horizontal_step,
            "interval_ms": interval_ms,
            "max_duration_s": max_duration_s,
            "cooldown_ms": cooldown_ms,
        }

    def _load_presets(self):
        if not CONFIG_PATH.exists():
            return self._default_presets()

        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return self._default_presets()

        if not isinstance(data, dict):
            return self._default_presets()

        presets = {}
        for name, value in data.items():
            if not isinstance(name, str):
                continue
            normalized = self._normalize_preset(value)
            if normalized:
                presets[name] = normalized

        return presets or self._default_presets()

    def _save_presets_to_disk(self):
        CONFIG_PATH.write_text(json.dumps(self.presets, ensure_ascii=False, indent=2), encoding="utf-8")

    def _refresh_preset_options(self):
        preset_names = list(self.presets.keys())
        self.preset_combo["values"] = preset_names
        current = self.selected_preset_var.get().strip()
        if current in self.presets:
            self.preset_combo.set(current)
        elif preset_names:
            self.selected_preset_var.set(preset_names[0])
            self.preset_combo.set(preset_names[0])

    def _set_status(self, text):
        self.pending_status_text = text

    def _schedule_status_refresh(self):
        self.status_var.set(self.pending_status_text)
        if not self.stop_event.is_set():
            self.root.after(80, self._schedule_status_refresh)

    def _update_button_states(self):
        if self.running:
            self.start_button.config(
                state=tk.DISABLED,
                bg="#064E3B",
                fg="#A7F3D0",
                activebackground="#064E3B",
                activeforeground="#A7F3D0",
            )
            self.stop_button.config(
                state=tk.NORMAL,
                bg="#EF4444",
                fg="white",
                activebackground="#DC2626",
                activeforeground="white",
            )
        else:
            self.start_button.config(
                state=tk.NORMAL,
                bg="#10B981",
                fg="white",
                activebackground="#059669",
                activeforeground="white",
            )
            self.stop_button.config(
                state=tk.DISABLED,
                bg="#374151",
                fg="#9CA3AF",
                activebackground="#374151",
                activeforeground="#9CA3AF",
            )

    def _update_editor_buttons(self):
        if self.editing_preset_name:
            self.update_button.config(
                state=tk.NORMAL,
                bg="#D97706",
                fg="white",
                activebackground="#B45309",
                activeforeground="white",
            )
            self.editor_var.set(f"预设编辑：正在修改 {self.editing_preset_name}")
        else:
            self.update_button.config(
                state=tk.DISABLED,
                bg="#374151",
                fg="#9CA3AF",
                activebackground="#374151",
                activeforeground="#9CA3AF",
            )
            self.editor_var.set("预设编辑：新建模式")

    def _get_int(self, variable, label, min_value=None, allow_negative=False):
        raw_value = variable.get().strip()
        try:
            value = int(raw_value)
        except ValueError:
            raise ValueError(f"{label}必须是整数。")

        if not allow_negative and value < 0:
            raise ValueError(f"{label}不能小于 0。")

        if min_value is not None and value < min_value:
            raise ValueError(f"{label}不能小于 {min_value}。")

        return value

    def _get_float(self, variable, label, min_value=None):
        raw_value = variable.get().strip()
        try:
            value = float(raw_value)
        except ValueError:
            raise ValueError(f"{label}必须是数字。")

        if min_value is not None and value < min_value:
            raise ValueError(f"{label}不能小于 {min_value}。")

        return value

    def _read_form_config(self):
        vertical_step = self._get_int(self.vertical_step_var, "垂直步长", min_value=1)
        horizontal_step = self._get_int(self.horizontal_step_var, "水平偏移", allow_negative=True)
        interval_ms = self._get_int(self.interval_ms_var, "执行间隔", min_value=1)
        max_duration_s = self._get_float(self.max_duration_var, "最长持续", min_value=0.1)
        cooldown_ms = self._get_int(self.cooldown_ms_var, "触发冷却", min_value=0)

        if vertical_step > 50:
            raise ValueError("垂直步长建议不要超过 50。")
        if abs(horizontal_step) > 20:
            raise ValueError("水平偏移建议控制在 -20 到 20。")
        if interval_ms > 1000:
            raise ValueError("执行间隔建议不要超过 1000 毫秒。")
        if max_duration_s > 30:
            raise ValueError("最长持续建议不要超过 30 秒。")
        if cooldown_ms > 10000:
            raise ValueError("触发冷却建议不要超过 10000 毫秒。")

        return {
            "vertical_step": vertical_step,
            "horizontal_step": horizontal_step,
            "interval_ms": interval_ms,
            "max_duration_s": max_duration_s,
            "cooldown_ms": cooldown_ms,
        }

    def _validate_preset_name(self):
        preset_name = self.preset_name_var.get().strip()
        if not preset_name:
            raise ValueError("请先输入预设名称。")
        return preset_name

    def _apply_config_to_form(self, config):
        self.vertical_step_var.set(str(config["vertical_step"]))
        self.horizontal_step_var.set(str(config["horizontal_step"]))
        self.interval_ms_var.set(str(config["interval_ms"]))
        self.max_duration_var.set(str(config["max_duration_s"]))
        self.cooldown_ms_var.set(str(config["cooldown_ms"]))

    def save_preset(self):
        try:
            preset_name = self._validate_preset_name()
            config = self._read_form_config()
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))
            return

        if preset_name in self.presets:
            messagebox.showwarning("预设已存在", "这个预设名已经存在。请选中后点击“更新预设”，或者换一个新名字。")
            self.selected_preset_var.set(preset_name)
            self.on_preset_selected()
            return

        self.presets[preset_name] = config
        self._save_presets_to_disk()
        self._refresh_preset_options()
        self.selected_preset_var.set(preset_name)
        self.current_preset_var.set(f"当前配置：{preset_name}")
        self._set_status(f"当前状态：预设 {preset_name} 已保存")
        self.clear_editor(keep_status=True)

    def update_preset(self):
        if not self.editing_preset_name:
            messagebox.showwarning("未选中预设", "请先从下拉框中选中一个预设再修改。")
            return

        try:
            new_name = self._validate_preset_name()
            config = self._read_form_config()
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))
            return

        if new_name != self.editing_preset_name and new_name in self.presets:
            messagebox.showwarning("名称冲突", "新的预设名已经存在，请换一个名字。")
            return

        if new_name != self.editing_preset_name:
            del self.presets[self.editing_preset_name]

        self.presets[new_name] = config
        self._save_presets_to_disk()
        self.editing_preset_name = new_name
        self._refresh_preset_options()
        self.selected_preset_var.set(new_name)
        self.current_preset_var.set(f"当前配置：{new_name}")
        self._set_status(f"当前状态：预设 {new_name} 已更新")
        self._update_editor_buttons()

    def clear_editor(self, keep_status=False):
        self.editing_preset_name = ""
        self.preset_name_var.set("")
        selected_name = self.selected_preset_var.get().strip()
        if selected_name in self.presets:
            self._apply_config_to_form(self.presets[selected_name])
        else:
            self._apply_config_to_form(self._default_presets()["基础模式"])
        if not keep_status:
            self._set_status("当前状态：未开启")
        self._update_editor_buttons()

    def on_preset_selected(self, _event=None):
        preset_name = self.selected_preset_var.get().strip()
        if preset_name and preset_name in self.presets:
            self.editing_preset_name = preset_name
            self.preset_name_var.set(preset_name)
            self._apply_config_to_form(self.presets[preset_name])
            if not self.running:
                self.current_preset_var.set(f"当前配置：{preset_name}")
            self._update_editor_buttons()

    def start_tool(self):
        try:
            config = self._read_form_config()
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))
            return

        preset_name = self.selected_preset_var.get().strip()
        if preset_name in self.presets and self.presets[preset_name] == config:
            self.active_profile_name = preset_name
        else:
            self.active_profile_name = "手动输入"

        self.active_config = config
        self.running = True
        self.start_armed_at = time.monotonic() + 0.3
        self.trigger_started_at = 0.0
        self.trigger_was_pressed = False
        self._set_status("当前状态：已开启，等待侧键触发")
        self.current_preset_var.set(f"当前配置：{self.active_profile_name}")
        self._update_button_states()

    def stop_tool(self):
        self.running = False
        self.active_config = {}
        self.start_armed_at = 0.0
        self.trigger_started_at = 0.0
        self.trigger_was_pressed = False
        self._set_status("当前状态：已停止")
        self._update_button_states()

    def _on_stop_button_press(self, _event):
        self.stop_tool()

    def _side_button_pressed(self):
        return bool(user32.GetAsyncKeyState(VK_XBUTTON1) & 0x8000)

    def _move_mouse(self, horizontal_distance, vertical_distance):
        user32.mouse_event(MOUSEEVENTF_MOVE, horizontal_distance, vertical_distance, 0, 0)

    def _cursor_on_app_window(self):
        point = POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return False

        hovered_hwnd = user32.WindowFromPoint(point)
        if not hovered_hwnd:
            return False

        root_hwnd = user32.GetAncestor(hovered_hwnd, GA_ROOT)
        return root_hwnd == self.root.winfo_id()

    def _can_start_trigger(self, now):
        cooldown_s = self.active_config["cooldown_ms"] / 1000.0
        return now - self.last_trigger_started_at >= cooldown_s

    def _move_loop(self):
        while not self.stop_event.is_set():
            if not self.running:
                time.sleep(0.01)
                continue

            now = time.monotonic()
            if now < self.start_armed_at:
                time.sleep(0.01)
                continue

            pressed = self._side_button_pressed()
            if not pressed:
                self.trigger_started_at = 0.0
                self.trigger_was_pressed = False
                time.sleep(0.01)
                continue

            if self._cursor_on_app_window():
                time.sleep(0.01)
                continue

            if not self.trigger_was_pressed:
                if not self._can_start_trigger(now):
                    self._set_status("当前状态：冷却中，等待再次触发")
                    time.sleep(0.01)
                    continue
                self.trigger_started_at = now
                self.last_trigger_started_at = now
                self.trigger_was_pressed = True
                self._set_status("当前状态：侧键触发中")

            if now - self.trigger_started_at > self.active_config["max_duration_s"]:
                self._set_status("当前状态：已到最长持续时间")
                time.sleep(0.01)
                continue

            self._move_mouse(
                self.active_config["horizontal_step"],
                self.active_config["vertical_step"],
            )
            time.sleep(self.active_config["interval_ms"] / 1000.0)

    def on_close(self):
        self.running = False
        self.stop_event.set()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = MouseAutoDownApp()
    app.run()
