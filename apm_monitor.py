import ctypes
import threading
import time
import tkinter as tk
from collections import deque
from ctypes import wintypes
from tkinter import messagebox


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14

WM_QUIT = 0x0012
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_LBUTTONDOWN = 0x0201
WM_RBUTTONDOWN = 0x0204
WM_MBUTTONDOWN = 0x0207
WM_XBUTTONDOWN = 0x020B

LRESULT = getattr(wintypes, "LRESULT", wintypes.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.GetMessageW.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


class APMTracker:
    def __init__(self):
        self.lock = threading.Lock()
        self.timestamps = deque()
        self.started_at = time.monotonic()
        self.total_actions = 0
        self.keyboard_actions = 0
        self.mouse_actions = 0
        self.peak_apm = 0
        self.paused = False

    def _trim(self, now):
        cutoff = now - 60
        while self.timestamps and self.timestamps[0] < cutoff:
            self.timestamps.popleft()

    def record_action(self, source):
        now = time.monotonic()
        with self.lock:
            if self.paused:
                return
            self.timestamps.append(now)
            self.total_actions += 1
            if source == "keyboard":
                self.keyboard_actions += 1
            else:
                self.mouse_actions += 1
            self._trim(now)
            current_apm = len(self.timestamps)
            if current_apm > self.peak_apm:
                self.peak_apm = current_apm

    def snapshot(self):
        now = time.monotonic()
        with self.lock:
            self._trim(now)
            current_apm = len(self.timestamps)
            elapsed_seconds = max(now - self.started_at, 0.001)
            average_apm = round((self.total_actions * 60) / elapsed_seconds)
            return {
                "current_apm": current_apm,
                "average_apm": average_apm,
                "peak_apm": self.peak_apm,
                "total_actions": self.total_actions,
                "keyboard_actions": self.keyboard_actions,
                "mouse_actions": self.mouse_actions,
                "uptime_seconds": int(now - self.started_at),
                "paused": self.paused,
            }

    def reset(self):
        now = time.monotonic()
        with self.lock:
            self.timestamps.clear()
            self.started_at = now
            self.total_actions = 0
            self.keyboard_actions = 0
            self.mouse_actions = 0
            self.peak_apm = 0

    def toggle_paused(self):
        with self.lock:
            self.paused = not self.paused
            return self.paused


class InputHookManager:
    def __init__(self, tracker):
        self.tracker = tracker
        self.thread = None
        self.thread_id = None
        self.ready_event = threading.Event()
        self.start_error = None
        self.keyboard_hook = None
        self.mouse_hook = None
        self.keyboard_proc = None
        self.mouse_proc = None

    def start(self):
        self.thread = threading.Thread(target=self._run_message_loop, name="APMHookThread", daemon=True)
        self.thread.start()
        self.ready_event.wait(timeout=3)
        if self.start_error:
            raise self.start_error
        if not self.thread_id:
            raise RuntimeError("Input hook thread did not start in time.")

    def stop(self):
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
        if self.thread:
            self.thread.join(timeout=2)

    def _run_message_loop(self):
        self.thread_id = kernel32.GetCurrentThreadId()
        module_handle = kernel32.GetModuleHandleW(None)

        @HOOKPROC
        def keyboard_proc(n_code, w_param, l_param):
            if n_code >= 0 and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                self.tracker.record_action("keyboard")
            return user32.CallNextHookEx(self.keyboard_hook, n_code, w_param, l_param)

        @HOOKPROC
        def mouse_proc(n_code, w_param, l_param):
            if n_code >= 0 and w_param in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN, WM_XBUTTONDOWN):
                self.tracker.record_action("mouse")
            return user32.CallNextHookEx(self.mouse_hook, n_code, w_param, l_param)

        self.keyboard_proc = keyboard_proc
        self.mouse_proc = mouse_proc

        self.keyboard_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self.keyboard_proc, module_handle, 0)
        self.mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self.mouse_proc, module_handle, 0)

        if not self.keyboard_hook or not self.mouse_hook:
            error_code = ctypes.get_last_error()
            self.start_error = ctypes.WinError(error_code)
            self.ready_event.set()
            if self.keyboard_hook:
                user32.UnhookWindowsHookEx(self.keyboard_hook)
            if self.mouse_hook:
                user32.UnhookWindowsHookEx(self.mouse_hook)
            return

        self.ready_event.set()

        msg = MSG()
        while True:
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result in (0, -1):
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        user32.UnhookWindowsHookEx(self.keyboard_hook)
        user32.UnhookWindowsHookEx(self.mouse_hook)


class APMMonitorApp:
    def __init__(self):
        self.tracker = APMTracker()
        self.hooks = InputHookManager(self.tracker)
        self.root = tk.Tk()
        self.root.title("APM 监视器")
        self.root.geometry("360x260")
        self.root.minsize(390, 290)
        self.root.configure(bg="#111827")
        self.root.attributes("-topmost", True)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.current_apm_var = tk.StringVar(value="0")
        self.average_apm_var = tk.StringVar(value="0")
        self.peak_apm_var = tk.StringVar(value="0")
        self.total_var = tk.StringVar(value="0")
        self.breakdown_var = tk.StringVar(value="键盘 0 | 鼠标 0")
        self.status_var = tk.StringVar(value="正在启动全局监听...")
        self.uptime_var = tk.StringVar(value="运行时间 00:00")
        self.topmost_var = tk.BooleanVar(value=True)

        self._build_ui()

    def _build_ui(self):
        title = tk.Label(
            self.root,
            text="实时 APM 监视器",
            bg="#111827",
            fg="#F9FAFB",
            font=("Segoe UI Semibold", 16),
        )
        title.pack(pady=(16, 6))

        subtitle = tk.Label(
            self.root,
            text="大号数字表示最近 60 秒的当前 APM",
            bg="#111827",
            fg="#9CA3AF",
            font=("Segoe UI", 9),
        )
        subtitle.pack()

        apm_value = tk.Label(
            self.root,
            textvariable=self.current_apm_var,
            bg="#111827",
            fg="#34D399",
            font=("Segoe UI Semibold", 42),
        )
        apm_value.pack(pady=(14, 0))

        apm_caption = tk.Label(
            self.root,
            text="当前 APM（最近 60 秒）",
            bg="#111827",
            fg="#D1D5DB",
            font=("Segoe UI", 10),
        )
        apm_caption.pack()

        stats_frame = tk.Frame(self.root, bg="#111827")
        stats_frame.pack(pady=(14, 10))

        self._stat_block(stats_frame, "平均 APM", self.average_apm_var, 0)
        self._stat_block(stats_frame, "峰值 APM", self.peak_apm_var, 1)
        self._stat_block(stats_frame, "总操作数", self.total_var, 2)

        info_frame = tk.Frame(self.root, bg="#111827")
        info_frame.pack(fill="x", padx=20)

        breakdown = tk.Label(
            info_frame,
            textvariable=self.breakdown_var,
            anchor="w",
            bg="#111827",
            fg="#E5E7EB",
            font=("Segoe UI", 9),
        )
        breakdown.pack(fill="x")

        uptime = tk.Label(
            info_frame,
            textvariable=self.uptime_var,
            anchor="w",
            bg="#111827",
            fg="#9CA3AF",
            font=("Segoe UI", 9),
        )
        uptime.pack(fill="x", pady=(4, 0))

        status = tk.Label(
            info_frame,
            textvariable=self.status_var,
            anchor="w",
            bg="#111827",
            fg="#93C5FD",
            font=("Segoe UI", 9),
        )
        status.pack(fill="x", pady=(4, 0))

        legend = tk.Label(
            info_frame,
            text="下方三项依次为：平均 APM | 峰值 APM | 总操作数",
            anchor="w",
            bg="#111827",
            fg="#9CA3AF",
            font=("Segoe UI", 8),
        )
        legend.pack(fill="x", pady=(4, 0))

        buttons = tk.Frame(self.root, bg="#111827")
        buttons.pack(pady=(16, 0))

        self.pause_button = tk.Button(
            buttons,
            text="暂停",
            command=self.toggle_pause,
            width=9,
            bg="#1F2937",
            fg="#F9FAFB",
            activebackground="#374151",
            activeforeground="#F9FAFB",
            relief="flat",
        )
        self.pause_button.grid(row=0, column=0, padx=4)

        reset_button = tk.Button(
            buttons,
            text="重置",
            command=self.reset_stats,
            width=9,
            bg="#1F2937",
            fg="#F9FAFB",
            activebackground="#374151",
            activeforeground="#F9FAFB",
            relief="flat",
        )
        reset_button.grid(row=0, column=1, padx=4)

        topmost_button = tk.Checkbutton(
            buttons,
            text="窗口置顶",
            variable=self.topmost_var,
            command=self.apply_topmost,
            bg="#111827",
            fg="#F9FAFB",
            activebackground="#111827",
            activeforeground="#F9FAFB",
            selectcolor="#111827",
        )
        topmost_button.grid(row=0, column=2, padx=4)

    def _stat_block(self, parent, title, variable, column):
        block = tk.Frame(parent, bg="#1F2937", padx=10, pady=8)
        block.grid(row=0, column=column, padx=4)

        value = tk.Label(
            block,
            textvariable=variable,
            bg="#1F2937",
            fg="#F9FAFB",
            font=("Segoe UI Semibold", 14),
            width=8,
        )
        value.pack()

        label = tk.Label(
            block,
            text=title,
            bg="#1F2937",
            fg="#9CA3AF",
            font=("Segoe UI", 8),
        )
        label.pack()

    def run(self):
        try:
            self.hooks.start()
            self.status_var.set("正在监测全局输入")
        except Exception as exc:
            self.status_var.set("安装全局钩子失败")
            messagebox.showerror("APM 监视器", f"无法安装全局输入钩子。\n\n{exc}")
            self.root.destroy()
            return

        self.refresh_ui()
        self.root.mainloop()

    def refresh_ui(self):
        stats = self.tracker.snapshot()
        self.current_apm_var.set(str(stats["current_apm"]))
        self.average_apm_var.set(str(stats["average_apm"]))
        self.peak_apm_var.set(str(stats["peak_apm"]))
        self.total_var.set(str(stats["total_actions"]))
        self.breakdown_var.set(
            f"键盘 {stats['keyboard_actions']} | 鼠标 {stats['mouse_actions']}"
        )
        minutes, seconds = divmod(stats["uptime_seconds"], 60)
        self.uptime_var.set(f"运行时间 {minutes:02d}:{seconds:02d}")
        self.status_var.set("已暂停统计" if stats["paused"] else "正在监测全局输入")
        self.root.after(200, self.refresh_ui)

    def toggle_pause(self):
        paused = self.tracker.toggle_paused()
        self.pause_button.configure(text="继续" if paused else "暂停")

    def reset_stats(self):
        self.tracker.reset()
        self.status_var.set("统计已重置")

    def apply_topmost(self):
        self.root.attributes("-topmost", self.topmost_var.get())

    def on_close(self):
        self.hooks.stop()
        self.root.destroy()


def main():
    app = APMMonitorApp()
    app.run()


if __name__ == "__main__":
    main()
