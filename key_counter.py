import csv
import ctypes
import os
from ctypes import wintypes
from datetime import datetime, timedelta


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104

HOOKPROC = ctypes.WINFUNCTYPE(wintypes.LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.CallNextHookEx.restype = wintypes.LRESULT
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.GetMessageW.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]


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


def csv_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "key_count_log.csv")


def ensure_csv_header(path):
    if not os.path.exists(path):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["minute_start", "minute_end", "key_count", "total_count"])


class MinuteCounter:
    def __init__(self, path):
        self.path = path
        self.minute_start = datetime.now()
        self.current_minute_count = 0
        self.total_count = 0

    def write_minute(self, minute_end):
        with open(self.path, "a", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                self.minute_start.strftime("%Y-%m-%d %H:%M:%S"),
                minute_end.strftime("%Y-%m-%d %H:%M:%S"),
                self.current_minute_count,
                self.total_count,
            ])
        print(f"[{minute_end.strftime('%H:%M:%S')}] Keys this minute: {self.current_minute_count} | Total: {self.total_count}")

    def flush_completed_minutes(self):
        now = datetime.now()
        while (now - self.minute_start).total_seconds() >= 60:
            minute_end = self.minute_start + timedelta(minutes=1)
            self.write_minute(minute_end)
            self.minute_start = minute_end
            self.current_minute_count = 0

    def on_key(self):
        self.flush_completed_minutes()
        self.current_minute_count += 1
        self.total_count += 1


def main():
    path = csv_path()
    ensure_csv_header(path)
    counter = MinuteCounter(path)

    print("Started global keyboard counting.")
    print(f"A line is printed every minute and saved to: {path}")
    print("Press Ctrl+C to stop.")

    global keyboard_proc

    @HOOKPROC
    def keyboard_proc(n_code, w_param, l_param):
        if n_code >= 0 and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
            counter.on_key()
        return user32.CallNextHookEx(hook_id, n_code, w_param, l_param)

    global hook_id
    hook_id = user32.SetWindowsHookExW(
        WH_KEYBOARD_LL,
        keyboard_proc,
        kernel32.GetModuleHandleW(None),
        0,
    )

    if not hook_id:
        raise ctypes.WinError(ctypes.get_last_error())

    msg = MSG()
    try:
        while True:
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result == 0 or result == -1:
                break
    except KeyboardInterrupt:
        pass
    finally:
        counter.flush_completed_minutes()
        user32.UnhookWindowsHookEx(hook_id)


if __name__ == "__main__":
    main()
