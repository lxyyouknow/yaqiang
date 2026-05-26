import ctypes
import json
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk


user32 = ctypes.windll.user32

VK_LBUTTON = 0x01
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
        self.root.geometry("470x420")
        self.root.minsize(470, 420)
        self.root.configure(bg="#111827")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.running = False
        self.active_speed = 0
        self.active_preset_name = ""
        self.start_armed_at = 0.0
        self.editing_preset_name = ""
        self.presets = self._load_presets()

        self.speed_var = tk.StringVar(value="10")
        self.preset_name_var = tk.StringVar()
        self.selected_preset_var = tk.StringVar()
        self.status_var = tk.StringVar(value="当前状态：未开启")
        self.current_preset_var = tk.StringVar(value="当前预设：未使用")
        self.hint_var = tk.StringVar(value="开启后，按住鼠标左键会自动向下移动")
        self.editor_var = tk.StringVar(value="预设编辑：新建模式")

        self.stop_event = threading.Event()
        self.worker = threading.Thread(target=self._move_loop, name="MouseAutoDownWorker", daemon=True)

        self.start_button = None
        self.stop_button = None
        self.save_button = None
        self.update_button = None
        self.preset_combo = None

        self._build_ui()
        self._refresh_preset_options()
        self._update_button_states()
        self._update_editor_buttons()

        self.worker.start()

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Preset.TCombobox", fieldbackground="#1F2937", background="#1F2937", foreground="#F9FAFB")

        title = tk.Label(
            self.root,
            text="鼠标自动下移工具",
            bg="#111827",
            fg="#F9FAFB",
            font=("Segoe UI Semibold", 16),
        )
        title.pack(pady=(18, 10))

        description = tk.Label(
            self.root,
            textvariable=self.hint_var,
            bg="#111827",
            fg="#9CA3AF",
            font=("Segoe UI", 10),
        )
        description.pack(pady=(0, 16))

        input_frame = tk.Frame(self.root, bg="#111827")
        input_frame.pack(pady=(0, 10))

        tk.Label(
            input_frame,
            text="速度：",
            bg="#111827",
            fg="#E5E7EB",
            font=("Segoe UI", 11),
        ).grid(row=0, column=0, padx=(0, 8), pady=4, sticky="e")

        tk.Entry(
            input_frame,
            textvariable=self.speed_var,
            width=14,
            justify="center",
            font=("Segoe UI", 11),
        ).grid(row=0, column=1, padx=(0, 8), pady=4)

        tk.Label(
            input_frame,
            text="像素/次",
            bg="#111827",
            fg="#9CA3AF",
            font=("Segoe UI", 10),
        ).grid(row=0, column=2, pady=4, sticky="w")

        tk.Label(
            input_frame,
            text="预设名：",
            bg="#111827",
            fg="#E5E7EB",
            font=("Segoe UI", 11),
        ).grid(row=1, column=0, padx=(0, 8), pady=4, sticky="e")

        tk.Entry(
            input_frame,
            textvariable=self.preset_name_var,
            width=14,
            justify="center",
            font=("Segoe UI", 11),
        ).grid(row=1, column=1, padx=(0, 8), pady=4)

        tk.Label(
            self.root,
            textvariable=self.editor_var,
            bg="#111827",
            fg="#C084FC",
            font=("Segoe UI Semibold", 10),
        ).pack(pady=(0, 10))

        preset_action_frame = tk.Frame(self.root, bg="#111827")
        preset_action_frame.pack(pady=(0, 12))

        self.save_button = tk.Button(
            preset_action_frame,
            text="保存新预设",
            width=12,
            bg="#2563EB",
            fg="white",
            activebackground="#1D4ED8",
            activeforeground="white",
            relief=tk.FLAT,
            command=self.save_preset,
        )
        self.save_button.pack(side=tk.LEFT, padx=6)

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
            width=24,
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
            command=self.start_auto_move,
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
            command=self.stop_auto_move,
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
            text="选中预设后会自动进入编辑模式。开启后等待 0.3 秒生效，鼠标位于本窗口上方时不会下移。",
            bg="#111827",
            fg="#6B7280",
            font=("Segoe UI", 9),
            wraplength=420,
            justify="center",
        ).pack()

    def _default_presets(self):
        return {"默认 10": 10, "默认 20": 20, "默认 50": 50}

    def _load_presets(self):
        if not CONFIG_PATH.exists():
            return self._default_presets()

        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return self._default_presets()

        presets = {}
        for name, speed in data.items():
            if isinstance(name, str) and isinstance(speed, int) and speed > 0:
                presets[name] = speed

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

    def _get_speed(self):
        raw_value = self.speed_var.get().strip()
        try:
            speed = int(raw_value)
        except ValueError:
            raise ValueError("速度必须是数字。")

        if speed <= 0:
            raise ValueError("速度必须大于 0。")

        if speed > 200:
            raise ValueError("速度建议不要超过 200。")

        return speed

    def _validate_preset_name(self):
        preset_name = self.preset_name_var.get().strip()
        if not preset_name:
            raise ValueError("请先输入预设名称。")
        return preset_name

    def save_preset(self):
        try:
            preset_name = self._validate_preset_name()
            speed = self._get_speed()
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))
            return

        if preset_name in self.presets:
            messagebox.showwarning("预设已存在", "这个预设名已经存在。请选中后点击“更新预设”，或者换一个新名字。")
            self.selected_preset_var.set(preset_name)
            self.on_preset_selected()
            return

        self.presets[preset_name] = speed
        self._save_presets_to_disk()
        self._refresh_preset_options()
        self.selected_preset_var.set(preset_name)
        self.current_preset_var.set(f"当前预设：{preset_name}（速度 {speed}）")
        self.status_var.set(f"当前状态：预设 {preset_name} 已保存")
        self.clear_editor(keep_status=True)

    def update_preset(self):
        if not self.editing_preset_name:
            messagebox.showwarning("未选中预设", "请先从下拉框中选中一个预设再修改。")
            return

        try:
            new_name = self._validate_preset_name()
            speed = self._get_speed()
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))
            return

        if new_name != self.editing_preset_name and new_name in self.presets:
            messagebox.showwarning("名称冲突", "新的预设名已经存在，请换一个名字。")
            return

        if new_name != self.editing_preset_name:
            del self.presets[self.editing_preset_name]

        self.presets[new_name] = speed
        self._save_presets_to_disk()
        self.editing_preset_name = new_name
        self._refresh_preset_options()
        self.selected_preset_var.set(new_name)
        self.current_preset_var.set(f"当前预设：{new_name}（速度 {speed}）")
        self.status_var.set(f"当前状态：预设 {new_name} 已更新")
        self._update_editor_buttons()

    def clear_editor(self, keep_status=False):
        self.editing_preset_name = ""
        self.preset_name_var.set("")
        selected_name = self.selected_preset_var.get().strip()
        if selected_name in self.presets:
            self.speed_var.set(str(self.presets[selected_name]))
        else:
            self.speed_var.set("10")
        if not keep_status:
            self.status_var.set("当前状态：未开启")
        self._update_editor_buttons()

    def on_preset_selected(self, _event=None):
        preset_name = self.selected_preset_var.get().strip()
        if preset_name and preset_name in self.presets:
            self.editing_preset_name = preset_name
            self.preset_name_var.set(preset_name)
            self.speed_var.set(str(self.presets[preset_name]))
            if not self.running:
                self.current_preset_var.set(f"当前预设：{preset_name}（速度 {self.presets[preset_name]}）")
            self._update_editor_buttons()

    def start_auto_move(self):
        try:
            speed = self._get_speed()
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))
            return

        preset_name = self.selected_preset_var.get().strip()
        if preset_name and preset_name in self.presets and self.presets[preset_name] == speed:
            self.active_preset_name = preset_name
        else:
            self.active_preset_name = "手动输入"

        self.active_speed = speed
        self.running = True
        self.start_armed_at = time.monotonic() + 0.3
        self.status_var.set(f"当前状态：已开启（速度 {speed}）")
        self.current_preset_var.set(f"当前预设：{self.active_preset_name}（速度 {speed}）")
        self._update_button_states()

    def stop_auto_move(self):
        self.running = False
        self.active_speed = 0
        self.start_armed_at = 0.0
        self.status_var.set("当前状态：已停止")
        self._update_button_states()

    def _on_stop_button_press(self, _event):
        self.stop_auto_move()

    def _left_button_pressed(self):
        return bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)

    def _move_mouse_down(self, distance):
        user32.mouse_event(MOUSEEVENTF_MOVE, 0, distance, 0, 0)

    def _cursor_on_app_window(self):
        point = POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return False

        hovered_hwnd = user32.WindowFromPoint(point)
        if not hovered_hwnd:
            return False

        root_hwnd = user32.GetAncestor(hovered_hwnd, GA_ROOT)
        return root_hwnd == self.root.winfo_id()

    def _move_loop(self):
        while not self.stop_event.is_set():
            if self.running:
                if time.monotonic() < self.start_armed_at:
                    time.sleep(0.01)
                    continue
                if self._left_button_pressed() and not self._cursor_on_app_window():
                    self._move_mouse_down(self.active_speed)
                    time.sleep(0.01)
                    continue
            time.sleep(0.01)

    def on_close(self):
        self.running = False
        self.stop_event.set()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = MouseAutoDownApp()
    app.run()
