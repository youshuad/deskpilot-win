"""DeskPilot's desktop UI."""

import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from urllib.parse import urlsplit

from PIL import Image, ImageTk

from . import VERSION
from .models import PRESETS, completion_url, plan


class Desktop:
    def __init__(self, root, driver):
        self.root = root
        self.driver = driver
        self.snapshot = None
        self.action = None
        self.photo = None
        self.busy = False
        self.results = queue.SimpleQueue()
        self.provider = tk.StringVar(value="DeepSeek")
        self.base = tk.StringVar()
        self.model = tk.StringVar()
        self.key = tk.StringVar()
        self.use_image = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="选择目标窗口后即可拍摄。")
        self.target = tk.StringVar(value="尚未拍摄")
        self.proposal = tk.StringVar(value="等待模型建议")
        self.root.title(f"DeskPilot for Windows · {VERSION}")
        self.root.geometry("1050x730")
        self.root.minsize(830, 640)
        self.build()
        self.apply_preset()
        self.root.after(80, self.poll)
        self.prompt.focus_set()

    def build(self):
        root = self.root
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Microsoft YaHei UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 24, "bold"), foreground="#163730")
        style.configure("Primary.TButton", foreground="white", background="#176653", padding=(12, 8))
        style.map("Primary.TButton", background=[("disabled", "#6e8580"), ("active", "#237e66")])
        container = ttk.Frame(root, padding=20)
        container.pack(fill="both", expand=True)
        ttk.Label(container, text="DeskPilot", style="Title.TLabel").pack(anchor="w")
        ttk.Label(container, text="Windows 桌面助手").pack(anchor="w", pady=(0, 12))
        config = ttk.LabelFrame(container, text="模型连接", padding=10)
        config.pack(fill="x")
        config.columnconfigure(3, weight=1)
        ttk.Label(config, text="服务").grid(row=0, column=0, sticky="w", padx=(0, 7))
        picker = ttk.Combobox(config, values=list(PRESETS), textvariable=self.provider,
                              state="readonly", width=14)
        picker.grid(row=0, column=1, sticky="ew")
        picker.bind("<<ComboboxSelected>>", self.apply_preset)
        ttk.Label(config, text="API 地址").grid(row=0, column=2, sticky="w", padx=9)
        ttk.Entry(config, textvariable=self.base).grid(row=0, column=3, sticky="ew")
        ttk.Label(config, text="模型 ID").grid(row=1, column=0, sticky="w", pady=(7, 0))
        ttk.Entry(config, textvariable=self.model, width=22).grid(row=1, column=1, sticky="ew", pady=(7, 0))
        ttk.Label(config, text="API Key").grid(row=1, column=2, sticky="w", padx=9, pady=(7, 0))
        ttk.Entry(config, textvariable=self.key, show="•").grid(row=1, column=3, sticky="ew", pady=(7, 0))

        columns = ttk.Frame(container)
        columns.pack(fill="both", expand=True, pady=12)
        columns.columnconfigure(0, weight=6, uniform="panel")
        columns.columnconfigure(1, weight=5, uniform="panel")
        columns.rowconfigure(0, weight=1)
        left = ttk.LabelFrame(columns, text="目标窗口", padding=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right = ttk.LabelFrame(columns, text="指令与建议", padding=10)
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        capture_bar = ttk.Frame(left)
        capture_bar.pack(fill="x")
        self.capture_button = ttk.Button(capture_bar, text="2 秒后拍摄", command=self.capture_screen)
        self.capture_button.pack(side="left")
        self.clear_button = ttk.Button(capture_bar, text="清除", command=self.clear_capture)
        self.clear_button.pack(side="left", padx=5)
        ttk.Label(left, textvariable=self.target, wraplength=370).pack(fill="x", pady=5)
        self.canvas = tk.Canvas(left, background="#122b27", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.render())

        ttk.Label(right, text="输入指令，或在输入框按 Win + H 听写。").pack(anchor="w")
        self.prompt = tk.Text(right, height=4, wrap="word", font=("Microsoft YaHei UI", 11),
                              padx=8, pady=7, undo=True)
        self.prompt.pack(fill="x", pady=(5, 5))
        self.image_check = ttk.Checkbutton(right, text="附上预览截图并发送给所选模型", variable=self.use_image)
        self.image_check.pack(anchor="w")
        self.request_button = ttk.Button(right, text="请求建议", style="Primary.TButton", command=self.request)
        self.request_button.pack(fill="x", pady=7)
        result_frame = ttk.Frame(right)
        result_frame.pack(fill="both", expand=True)
        self.reply = tk.Text(result_frame, height=5, wrap="word", font=("Microsoft YaHei UI", 10),
                             padx=8, pady=7, state="disabled", background="#f2f6f4")
        scrollbar = ttk.Scrollbar(result_frame, command=self.reply.yview)
        self.reply.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.reply.pack(side="left", fill="both", expand=True)
        ttk.Label(right, textvariable=self.proposal, wraplength=330).pack(fill="x", pady=7)
        self.execute_button = ttk.Button(right, text="确认并执行这一项", command=self.run_action, state="disabled")
        self.execute_button.pack(fill="x")
        ttk.Label(container, textvariable=self.status, wraplength=780).pack(anchor="w")

    def apply_preset(self, _event=None):
        base, model, variable = PRESETS[self.provider.get()]
        self.base.set(base)
        self.model.set(model)
        self.key.set(os.getenv(variable, "") if variable else "")

    def set_busy(self, busy):
        self.busy = busy
        for button in (self.request_button, self.capture_button, self.clear_button):
            button.configure(state="disabled" if busy else "normal")
        executable = self.action and self.action.kind != "point" and not busy
        self.execute_button.configure(state="normal" if executable else "disabled")

    def set_reply(self, text):
        self.reply.configure(state="normal")
        self.reply.delete("1.0", "end")
        self.reply.insert("1.0", text)
        self.reply.configure(state="disabled")

    def clear_action(self):
        self.action = None
        self.proposal.set("等待模型建议")
        self.execute_button.configure(state="disabled")

    def clear_capture(self):
        self.snapshot = None
        self.target.set("尚未拍摄")
        self.clear_action()
        self.set_reply("")
        self.render()

    def render(self):
        canvas = self.canvas
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if not self.snapshot:
            canvas.create_text(width / 2, height / 2, text="截图预览", fill="#c8e1da",
                               font=("Microsoft YaHei UI", 12))
            self.photo = None
            return
        image = self.snapshot.image.copy()
        image.thumbnail((max(1, width - 14), max(1, height - 14)), Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(image)
        ox, oy = (width - image.width) / 2, (height - image.height) / 2
        canvas.create_image(ox, oy, image=self.photo, anchor="nw")
        if self.action and self.action.kind != "type":
            x = ox + self.action.x * (image.width - 1) / 1000
            y = oy + self.action.y * (image.height - 1) / 1000
            canvas.create_oval(x - 14, y - 14, x + 14, y + 14, outline="#11342c", width=6)
            canvas.create_oval(x - 14, y - 14, x + 14, y + 14, outline="#a3ff55", width=3)

    def capture_screen(self):
        self.clear_capture()
        self.set_busy(True)
        self.status.set("请切换到要拍摄的窗口。")
        self.root.iconify()
        self.root.after(2000, self.finish_capture)

    def finish_capture(self):
        try:
            self.snapshot = self.driver.capture(os.getpid())
            self.target.set(self.snapshot.title[:110])
            self.status.set("截图已在本机预览。检查后再发送。")
        except (OSError, RuntimeError) as error:
            self.status.set(str(error))
        finally:
            self.show()
            self.set_busy(False)
            self.render()

    def show(self):
        self.root.deiconify()
        self.root.lift()

    def request(self):
        prompt = self.prompt.get("1.0", "end").strip()
        if not prompt:
            self.status.set("请输入一条指令。")
            return
        image = self.snapshot if self.use_image.get() else None
        if self.use_image.get() and image is None:
            self.status.set("请先拍摄窗口，或取消附上截图以发送纯文字。")
            return
        base, model, key = self.base.get(), self.model.get(), self.key.get().strip()
        try:
            hostname = urlsplit(completion_url(base)).netloc
            if not model.strip():
                raise ValueError("请输入模型 ID。")
        except ValueError as error:
            self.status.set(str(error))
            return
        if image and not messagebox.askokcancel("发送截图", f"将预览中的截图与指令发送至 {hostname}。", parent=self.root):
            return
        self.clear_action()
        self.set_reply("")
        self.render()
        self.set_busy(True)
        self.status.set(f"正在等待 {hostname} 返回建议…")
        worker = threading.Thread(target=self.fetch, args=(base, model, key, prompt, image), daemon=True)
        worker.start()

    def fetch(self, base, model, key, prompt, image):
        try:
            self.results.put((plan(base, model, key, prompt, image.jpeg() if image else None), None))
        except (ValueError, OSError) as error:
            self.results.put((None, str(error)))

    def poll(self):
        try:
            result, error = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            if error:
                self.status.set(error)
            else:
                message, self.action = result
                self.set_reply(message)
                self.proposal.set(self.action.describe() if self.action else "模型未提出桌面操作")
                self.status.set("回复完成。")
            self.set_busy(False)
            self.render()
        self.root.after(80, self.poll)

    def run_action(self):
        action = self.action
        if self.busy or not action or action.kind == "point" or not self.snapshot:
            return
        if not messagebox.askokcancel("确认桌面操作",
                                      f"窗口：{self.snapshot.title[:160]}\n\n{action.describe()}",
                                      parent=self.root):
            return
        self.clear_action()
        self.set_busy(True)
        self.root.iconify()
        self.root.after(600, self.finish_action, action)

    def finish_action(self, action):
        try:
            self.driver.execute(self.snapshot, action)
            status = "已发送这一步操作。请查看目标窗口，或重新拍摄以继续。"
        except (ValueError, RuntimeError, OSError) as error:
            status = str(error)
        finally:
            self.clear_capture()
            self.status.set(status)
            self.set_busy(False)
            self.show()


def main():
    if sys.platform != "win32":
        raise SystemExit("DeskPilot requires Windows.")
    from . import windows

    windows.dpi_awareness()
    root = tk.Tk()
    Desktop(root, windows)
    if "--self-test" in sys.argv:
        root.update_idletasks()
        root.destroy()
        return
    root.mainloop()
