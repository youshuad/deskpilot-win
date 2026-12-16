"""Capture and input for the active Windows desktop."""

import ctypes as ct
import io
from ctypes import wintypes as wt
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageGrab

user32 = ct.WinDLL("user32", use_last_error=True)
user32.GetForegroundWindow.restype = wt.HWND
user32.GetAncestor.argtypes = (wt.HWND, wt.UINT)
user32.GetAncestor.restype = wt.HWND
user32.GetWindowRect.argtypes = (wt.HWND, ct.POINTER(wt.RECT))
user32.GetWindowThreadProcessId.argtypes = (wt.HWND, ct.POINTER(wt.DWORD))
user32.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ct.c_int)
user32.WindowFromPoint.argtypes = (wt.POINT,)
user32.WindowFromPoint.restype = wt.HWND


class MouseInput(ct.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD),
                ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", ct.c_size_t)]


class KeyboardInput(ct.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", ct.c_size_t)]


class InputData(ct.Union):
    _fields_ = [("mouse", MouseInput), ("keyboard", KeyboardInput)]


class Input(ct.Structure):
    _fields_ = [("type", wt.DWORD), ("data", InputData)]


user32.SendInput.argtypes = (wt.UINT, ct.POINTER(Input), ct.c_int)
user32.SendInput.restype = wt.UINT


@dataclass(frozen=True)
class Capture:
    handle: int
    process_id: int
    title: str
    bounds: tuple
    image: Image.Image

    def jpeg(self):
        image = self.image.copy()
        image.thumbnail((1600, 1200), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        image.save(output, "JPEG", quality=87)
        return output.getvalue()


def dpi_awareness():
    user32.SetProcessDpiAwarenessContext(ct.c_void_p(-4))


def foreground_handle():
    return user32.GetForegroundWindow()


def window_identity(handle):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(handle, ct.byref(pid))
    return pid.value


def window_bounds(handle):
    rect = wt.RECT()
    if not user32.GetWindowRect(handle, ct.byref(rect)):
        raise RuntimeError("无法读取目标窗口的位置。")
    left = user32.GetSystemMetrics(76)
    top = user32.GetSystemMetrics(77)
    right = left + user32.GetSystemMetrics(78)
    bottom = top + user32.GetSystemMetrics(79)
    bounds = (max(rect.left, left), max(rect.top, top),
              min(rect.right, right), min(rect.bottom, bottom))
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        raise RuntimeError("目标窗口不在可见桌面。")
    return bounds


def capture(excluded_process):
    handle = foreground_handle()
    pid = window_identity(handle) if handle else 0
    title = ct.create_unicode_buffer(512)
    if not pid or pid == excluded_process or not user32.GetWindowTextW(handle, title, len(title)):
        raise RuntimeError("请切到一个有标题的目标窗口，再拍摄。")
    bounds = window_bounds(handle)
    image = ImageGrab.grab(bbox=bounds, all_screens=True).convert("RGB")
    if foreground_handle() != handle or window_bounds(handle) != bounds:
        raise RuntimeError("拍摄时目标窗口发生变化，请重拍。")
    return Capture(handle, pid, title.value, bounds, image)


def changed(before, after, threshold):
    before = before.convert("L")
    after = after.convert("L")
    histogram = ImageChops.difference(before, after).histogram()
    return sum(histogram[18:]) > before.width * before.height * threshold


def send_inputs(events):
    batch = (Input * len(events))(*events)
    if user32.SendInput(len(batch), batch, ct.sizeof(Input)) != len(batch):
        raise RuntimeError("Windows 拒绝或只完成了部分输入。请检查目标窗口和权限。")


def mouse_event(flags, data=0):
    return Input(0, InputData(mouse=MouseInput(0, 0, data, flags, 0, 0)))


def keyboard_event(unit, flags):
    return Input(1, InputData(keyboard=KeyboardInput(0, unit, flags, 0, 0)))


def assert_target(snapshot):
    handle = snapshot.handle
    if (foreground_handle() != handle or window_identity(handle) != snapshot.process_id
            or window_bounds(handle) != snapshot.bounds):
        raise RuntimeError("目标窗口已切换、移动或关闭，请重新拍摄。")


def execute(snapshot, action):
    assert_target(snapshot)
    live = ImageGrab.grab(bbox=snapshot.bounds, all_screens=True).convert("RGB")
    position = (round(action.x * (live.width - 1) / 1000),
                round(action.y * (live.height - 1) / 1000))
    size = (min(240, live.width), min(160, live.height))
    if changed(snapshot.image.resize(size), live.resize(size), 0.025):
        raise RuntimeError("窗口内容已变化，请重新拍摄。")
    if action.kind == "type":
        encoded = action.text.encode("utf-16-le")
        events = []
        for index in range(0, len(encoded), 2):
            unit = int.from_bytes(encoded[index:index + 2], "little")
            events.extend((keyboard_event(unit, 0x0004), keyboard_event(unit, 0x0006)))
        assert_target(snapshot)
        send_inputs(events)
        return
    if action.kind not in ("click", "scroll"):
        raise ValueError("该动作只用于截图标注。")
    x, y = position
    area = (max(0, x - 26), max(0, y - 26), min(live.width, x + 27), min(live.height, y + 27))
    if changed(snapshot.image.crop(area), live.crop(area), 0.035):
        raise RuntimeError("操作位置附近发生变化，请重新拍摄。")
    left, top, _, _ = snapshot.bounds
    point = wt.POINT(left + x, top + y)
    assert_target(snapshot)
    if user32.GetAncestor(user32.WindowFromPoint(point), 2) != snapshot.handle:
        raise RuntimeError("目标位置被其他窗口遮挡，请重新拍摄。")
    if not user32.SetCursorPos(point.x, point.y):
        raise RuntimeError("无法移动鼠标到目标。")
    events = [mouse_event(0x0002), mouse_event(0x0004)]
    if action.kind == "scroll":
        events = [mouse_event(0x0800, action.steps * 120)]
    assert_target(snapshot)
    send_inputs(events)
