"""Windows global hotkey hosted by the floating toolbar process."""

import ctypes
from ctypes import wintypes
import os
import threading


class Hotkey:
    def __init__(self, events):
        self.events = events
        self.thread_id = None
        if os.name == "nt":
            threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.thread_id = kernel32.GetCurrentThreadId()
        wm_hotkey = 0x0312
        choices = (0x0001 | 0x0002, 0x0001 | 0x0002 | 0x0004)
        denied = False
        for number, modifiers in enumerate(choices, 1):
            if user32.RegisterHotKey(None, number, modifiers | 0x4000, ord("K")):
                label = "Ctrl+Alt+K" if number == 1 else "Ctrl+Alt+Shift+K"
                self.events.put(("hotkey_status", label))
                break
            denied |= ctypes.get_last_error() == 5
        else:
            self.events.put(("hotkey_status", "环境不允许全局快捷键" if denied else "快捷键已被占用"))
            return
        message = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == wm_hotkey:
                    self.events.put(("hotkey", None))
        finally:
            user32.UnregisterHotKey(None, number)

    def close(self):
        if self.thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
            self.thread_id = None
