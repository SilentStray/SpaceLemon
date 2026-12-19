"""Stops the engine when SpaceLemon Studio closes, however it closes."""
import ctypes, os, threading

NODE_CLASS_MAPPINGS = {}


def _wait(pid):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    h = k.OpenProcess(0x00100000, False, pid)
    if h:
        k.WaitForSingleObject(h, 0xFFFFFFFF)
    os._exit(0)


if os.environ.get("STUDIO_PID", "").isdigit():
    threading.Thread(target=_wait, args=(int(os.environ["STUDIO_PID"]),), daemon=True).start()
