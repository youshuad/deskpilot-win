"""DeskPilot's desktop workspace."""

import json
import os
import queue
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk
from urllib.parse import urlsplit

from PIL import Image, ImageTk

from . import VERSION
from .models import PRESETS, completion_url, plan

BG = "#eef2ed"
SURFACE = "#ffffff"
INK = "#152c24"
MUTED = "#40574c"
GREEN = "#1c5945"
DARK = "#142d26"
SCREEN = "主屏幕（问答与标注）"


class Desktop:
    def __init__(self, root, driver):
        self.root = root
        self.driver = driver
        self.results = queue.SimpleQueue()
        self.hotkeys = queue.SimpleQueue()
        self.operation = None
        self.serial = 0
        self.snapshot = None
        self.action = None
        self.photo = None
        self.targets = {}
        self.history = []
        self.history_scope = None
        self.settings_open = False
        self.provider = tk.StringVar(value="DeepSeek")
        self.base = tk.StringVar()
        self.model = tk.StringVar()
        self.key = tk.StringVar()
        self.target = tk.StringVar()
        self.mode = tk.StringVar(value="guide")
        self.attach = tk.BooleanVar(value=True)
        self.pin = tk.BooleanVar()
        self.destination = tk.StringVar()
        self.status = tk.StringVar(value="选好目标后，点击「拍摄」即可预览。")
        self.preview_label = tk.StringVar(value="还没有截图")
        self.proposal = tk.StringVar()
        self.shortcut = tk.StringVar(value="Ctrl + Alt + Space 唤出 · Win + H 听写")
        self.settings_path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DeskPilot" / "settings.json"
        root.title(f"DeskPilot for Windows · {VERSION}")
        root.geometry("950x650")
        root.minsize(730, 550)
        self.build()
        self.base.trace_add("write", lambda *_: self.on_base_changed())
        self.model.trace_add("write", lambda *_: self.update_destination())
        self.load_settings()
        self.refresh_targets()
        self.sync_controls()
        self.prompt.focus_set()
        root.bind("<Control-Return>", self.send_shortcut)
        root.bind("<Escape>", self.on_escape)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(70, self.poll)

    def build(self):
        root = self.root
        root.configure(background=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Microsoft YaHei UI", 10), background=BG, foreground=INK)
        style.configure("Title.TLabel", font=("Segoe UI", 26, "bold"))
        style.configure("Muted.TLabel", foreground=MUTED, font=("Microsoft YaHei UI", 9))
        style.configure("Panel.TFrame", background=SURFACE)
        style.configure("Panel.TLabel", background=SURFACE, padding=(0, 3))
        style.configure("Primary.TButton", padding=(12, 7), foreground=SURFACE, background=GREEN)
        style.map("Primary.TButton", background=[("disabled", "#6a8277"), ("active", "#28765d")])
        style.configure("TButton", padding=(8, 4))
        shell = ttk.Frame(root, padding=(18, 12, 18, 8))
        shell.pack(fill="both", expand=True)
        header = ttk.Frame(shell)
        header.pack(fill="x", pady=(0, 7))
        ttk.Label(header, text="DeskPilot", style="Title.TLabel").pack(side="left")
        ttk.Label(header, textvariable=self.shortcut, style="Muted.TLabel").pack(side="left", padx=13)
        self.settings_button = ttk.Button(header, text="模型设置", command=self.toggle_settings)
        self.settings_button.pack(side="right")
        ttk.Checkbutton(header, text="置顶", variable=self.pin, command=self.toggle_pin).pack(side="right", padx=8)

        self.config = ttk.LabelFrame(shell, text="模型连接", padding=7)
        self.config.columnconfigure(3, weight=1)
        ttk.Label(self.config, text="服务").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.picker = ttk.Combobox(self.config, values=list(PRESETS), textvariable=self.provider,
                                   state="readonly", width=14)
        self.picker.grid(row=0, column=1, sticky="ew")
        self.picker.bind("<<ComboboxSelected>>", self.apply_preset)
        ttk.Label(self.config, text="API 地址").grid(row=0, column=2, sticky="w", padx=8)
        self.base_entry = ttk.Entry(self.config, textvariable=self.base)
        self.base_entry.grid(row=0, column=3, sticky="ew")
        ttk.Label(self.config, text="模型 ID").grid(row=1, column=0, sticky="w", pady=(5, 0))
        self.model_entry = ttk.Entry(self.config, textvariable=self.model, width=18)
        self.model_entry.grid(row=1, column=1, sticky="ew", pady=(5, 0))
        ttk.Label(self.config, text="API Key").grid(row=1, column=2, sticky="w", padx=8, pady=(5, 0))
        self.key_entry = ttk.Entry(self.config, textvariable=self.key, show="•")
        self.key_entry.grid(row=1, column=3, sticky="ew", pady=(5, 0))
        ttk.Label(self.config, text="Key 仅在本次运行中使用。", style="Muted.TLabel").grid(
            row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))

        self.toolbar = ttk.Frame(shell)
        self.toolbar.pack(fill="x", pady=(3, 8))
        ttk.Label(self.toolbar, text="拍摄目标").pack(side="left", padx=(0, 6))
        self.target_picker = ttk.Combobox(self.toolbar, textvariable=self.target, state="readonly", width=32)
        self.target_picker.pack(side="left", fill="x", expand=True)
        self.target_picker.bind("<<ComboboxSelected>>", self.target_changed)
        self.refresh_button = ttk.Button(self.toolbar, text="刷新窗口", command=self.refresh_targets)
        self.refresh_button.pack(side="left", padx=5)
        self.capture_button = ttk.Button(self.toolbar, text="拍摄", style="Primary.TButton", command=self.start_capture)
        self.capture_button.pack(side="left")
        self.clear_image_button = ttk.Button(self.toolbar, text="清除截图", command=self.clear_image)
        self.clear_image_button.pack(side="left", padx=(5, 0))

        columns = ttk.Frame(shell)
        columns.pack(fill="both", expand=True)
        columns.columnconfigure(0, weight=6, uniform="workspace")
        columns.columnconfigure(1, weight=5, uniform="workspace")
        columns.rowconfigure(0, weight=1)
        left = ttk.Frame(columns, style="Panel.TFrame", padding=9)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        right = ttk.Frame(columns, style="Panel.TFrame", padding=9)
        right.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        ttk.Label(left, textvariable=self.preview_label, style="Panel.TLabel", wraplength=360).pack(fill="x")
        self.canvas = tk.Canvas(left, background=DARK, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.render())

        modebar = ttk.Frame(right, style="Panel.TFrame")
        modebar.pack(fill="x")
        self.guide = ttk.Radiobutton(modebar, text="看屏问答", variable=self.mode, value="guide", command=self.mode_changed)
        self.guide.pack(side="left")
        self.operate = ttk.Radiobutton(modebar, text="协助操作", variable=self.mode, value="operate", command=self.mode_changed)
        self.operate.pack(side="left", padx=5)
        self.reset_button = ttk.Button(modebar, text="新对话", command=self.reset_chat)
        self.reset_button.pack(side="right")
        transcript = ttk.Frame(right, style="Panel.TFrame")
        transcript.pack(fill="both", expand=True, pady=6)
        self.reply = tk.Text(transcript, height=5, wrap="word", font=("Microsoft YaHei UI", 10),
                             padx=9, pady=9, state="disabled", background="#f2f6f2",
                             foreground=INK, bd=0)
        self.reply.tag_configure("speaker", foreground=GREEN, font=("Microsoft YaHei UI", 10, "bold"))
        scrollbar = ttk.Scrollbar(transcript, command=self.reply.yview)
        self.reply.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.reply.pack(side="left", fill="both", expand=True)
        self.add_message("DeskPilot", "可以问「屏幕上有什么？」或「帮我标出来」。")
        self.action_bar = ttk.Frame(right, style="Panel.TFrame")
        self.action_label = ttk.Label(self.action_bar, textvariable=self.proposal, style="Panel.TLabel", wraplength=330)
        self.action_label.pack(fill="x")
        self.execute_button = ttk.Button(self.action_bar, text="确认执行这一步", command=self.run_action)
        self.execute_button.pack(fill="x", pady=(1, 4))

        self.prompt = tk.Text(right, height=3, wrap="word", font=("Microsoft YaHei UI", 11),
                              padx=8, pady=6, undo=True, highlightthickness=1,
                              highlightbackground="#a7baaf", highlightcolor=GREEN, bd=0)
        self.prompt.pack(fill="x")
        send_bar = ttk.Frame(right, style="Panel.TFrame")
        send_bar.pack(fill="x", pady=(5, 0))
        self.attach_box = ttk.Checkbutton(send_bar, text="附带截图", variable=self.attach, command=self.sync_controls)
        self.attach_box.pack(side="left")
        self.send_button = ttk.Button(send_bar, style="Primary.TButton", command=self.request)
        self.send_button.pack(side="right")
        ttk.Label(right, textvariable=self.destination, style="Panel.TLabel", wraplength=360).pack(fill="x")
        ttk.Label(shell, textvariable=self.status, style="Muted.TLabel", wraplength=680).pack(anchor="w", pady=(7, 0))

    def load_settings(self):
        try:
            config = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            config = {}
        if not isinstance(config, dict):
            config = {}
        provider = config.get("provider")
        if isinstance(provider, str) and provider in PRESETS:
            self.provider.set(provider)
        self.apply_preset()
        base = config.get("base")
        model = config.get("model")
        if isinstance(base, str) and base != self.base.get():
            self.base.set(base)
        if isinstance(model, str):
            self.model.set(model)

    def close(self):
        data = {"provider": self.provider.get(), "base": self.base.get(), "model": self.model.get()}
        try:
            # Store connection preferences only when the URL contains no credential or query.
            completion_url(data["base"])
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.settings_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.settings_path)
        except (OSError, ValueError):
            pass
        self.root.destroy()

    def toggle_settings(self):
        self.settings_open = not self.settings_open
        if self.settings_open:
            self.config.pack(fill="x", before=self.toolbar, pady=(0, 6))
            self.key_entry.focus_set()
        else:
            self.config.pack_forget()
            self.prompt.focus_set()

    def toggle_pin(self):
        self.root.attributes("-topmost", self.pin.get())

    def on_base_changed(self):
        self.key.set("")
        self.update_destination()

    def apply_preset(self, _event=None):
        base, model, variable = PRESETS[self.provider.get()]
        self.base.set(base)
        self.model.set(model)
        self.key.set(os.getenv(variable, "") if variable else "")
        self.update_destination()

    def update_destination(self):
        try:
            host = urlsplit(completion_url(self.base.get())).netloc
        except ValueError:
            host = "请配置模型地址"
        self.destination.set(f"{self.provider.get()} · {host}")

    def refresh_targets(self, preferred=None):
        previous = self.targets.get(self.target.get())
        prefer = preferred if preferred is not None else previous
        choices = self.driver.list_targets(os.getpid())
        self.targets = {f"{item.title[:74]}  ·  {item.handle:X}": item for item in choices}
        options = (*self.targets, SCREEN)
        self.target_picker.configure(values=options)
        if prefer:
            self.target.set(next((label for label, item in self.targets.items()
                                  if (item.handle, item.process_id) == (prefer.handle, prefer.process_id)), options[0]))
        elif previous is None and self.target.get() == SCREEN and preferred is None:
            self.target.set(SCREEN)
        else:
            self.target.set(options[0])
        current = self.targets.get(self.target.get())
        if previous != current:
            self.target_changed()
        if not choices:
            self.status.set("没有可选应用窗口。可以直接拍摄主屏幕。")

    def target_changed(self, _event=None):
        self.clear_image()
        self.status.set("拍摄目标已切换。点击「拍摄」预览。")

    def sync_controls(self):
        busy = self.operation is not None
        normal = "disabled" if busy else "normal"
        self.target_picker.configure(state="disabled" if busy else "readonly")
        self.picker.configure(state="disabled" if busy else "readonly")
        for widget in (self.refresh_button, self.capture_button, self.clear_image_button,
                       self.guide, self.operate, self.reset_button, self.attach_box,
                       self.base_entry, self.model_entry, self.key_entry):
            widget.configure(state=normal)
        caption = "发送文字"
        if self.attach.get():
            caption = "发送截图与问题" if self.snapshot else "拍摄并预览"
        if self.operation == "request":
            caption = "停止等待"
        self.send_button.configure(text=caption, state="normal" if self.operation == "request" else normal)
        executable = self.action and self.action.kind != "point" and self.snapshot and self.snapshot.executable
        if self.proposal.get():
            if not self.action_bar.winfo_manager():
                self.action_bar.pack(fill="x", before=self.prompt)
            if executable and not busy and self.mode.get() == "operate":
                self.execute_button.pack(fill="x", pady=(1, 4))
            else:
                self.execute_button.pack_forget()
        else:
            self.action_bar.pack_forget()

    def mode_changed(self):
        self.action = None
        self.proposal.set("")
        self.sync_controls()
        self.render()

    def reset_chat(self):
        self.history.clear()
        self.history_scope = None
        self.reply.configure(state="normal")
        self.reply.delete("1.0", "end")
        self.reply.configure(state="disabled")
        self.mode_changed()
        self.prompt.focus_set()

    def add_message(self, speaker, body):
        self.reply.configure(state="normal")
        self.reply.insert("end", speaker + "\n", "speaker")
        self.reply.insert("end", body + "\n\n")
        self.reply.configure(state="disabled")
        self.reply.see("end")

    def clear_image(self):
        self.snapshot = None
        self.action = None
        self.proposal.set("")
        self.preview_label.set("还没有截图")
        self.sync_controls()
        self.render()

    def render(self):
        self.canvas.delete("all")
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if not self.snapshot:
            self.photo = None
            message = "正在拍摄…" if self.operation == "capture" else "点击「拍摄」查看预览"
            self.canvas.create_text(width / 2, height / 2, text=message, fill="#d4e9dc",
                                    font=("Microsoft YaHei UI", 12))
            return
        image = self.snapshot.image.copy()
        image.thumbnail((max(1, width - 12), max(1, height - 12)), Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(image)
        ox, oy = (width - image.width) / 2, (height - image.height) / 2
        self.canvas.create_image(ox, oy, image=self.photo, anchor="nw")
        if self.action and self.action.kind != "type":
            x = ox + self.action.x * (image.width - 1) / 1000
            y = oy + self.action.y * (image.height - 1) / 1000
            self.canvas.create_oval(x - 14, y - 14, x + 14, y + 14, outline=DARK, width=7)
            self.canvas.create_oval(x - 14, y - 14, x + 14, y + 14, outline="#c5ff66", width=3)

    def show(self):
        self.root.deiconify()
        self.root.lift()

    def begin(self, name, status):
        self.serial += 1
        self.operation = name
        self.status.set(status)
        self.sync_controls()
        return self.serial

    def work(self, serial, function, *args, **kwargs):
        def run():
            try:
                self.results.put((serial, function(*args, **kwargs), None))
            except (OSError, RuntimeError, ValueError) as error:
                self.results.put((serial, None, str(error)))
        threading.Thread(target=run, daemon=True).start()

    def start_capture(self, from_composer=False):
        target = self.targets.get(self.target.get())
        self.clear_image()
        serial = self.begin("capture", "正在拍摄目标…")
        self.render()
        try:
            if target:
                self.driver.activate(target)
        except RuntimeError as error:
            self.finish_capture(None, str(error))
            return
        self.root.withdraw()
        function = self.driver.capture_window if target else self.driver.capture_primary
        args = (target,) if target else ()
        self.preview_hint = ("预览已准备好。确认后点击「发送截图与问题」。" if from_composer
                             else "截图已就绪，可以在右侧提问。")
        self.root.after(210, self.work, serial, function, *args)

    def finish_capture(self, snapshot, error):
        self.operation = None
        self.snapshot = snapshot
        self.show()
        if error:
            self.preview_label.set("拍摄失败")
            self.status.set(error)
        else:
            clock = datetime.now().strftime("%H:%M:%S")
            self.preview_label.set(f"{snapshot.title[:65]}  ·  {clock}")
            self.status.set(self.preview_hint if snapshot.executable else
                            "截图已就绪，可用于问答和标注。执行动作时请选择能置于前台的应用窗口。")
        self.sync_controls()
        self.render()
        self.prompt.focus_set()

    def send_shortcut(self, _event):
        self.request()
        return "break"

    def on_escape(self, _event):
        if self.operation == "request":
            self.stop_waiting()
        elif not self.operation and self.action:
            self.mode_changed()
            self.status.set("已取消这一步操作。")

    def stop_waiting(self):
        self.serial += 1
        self.operation = None
        self.status.set("已停止等待。已发送的请求仍可能由模型服务处理。")
        self.sync_controls()

    def request(self):
        if self.operation == "request":
            self.stop_waiting()
            return
        if self.operation:
            return
        prompt = self.prompt.get("1.0", "end").strip()
        if not prompt:
            self.status.set("请先输入一个问题或指令。")
            self.prompt.focus_set()
            return
        base, model, key = self.base.get(), self.model.get().strip(), self.key.get().strip()
        try:
            url = completion_url(base)
            host = urlsplit(url).netloc
            if not model:
                raise ValueError("请在模型设置中填写模型 ID。")
            if host in ("api.deepseek.com", "api.moonshot.cn", "api.moonshot.ai", "api.openai.com") and not key:
                raise ValueError("请在模型设置中填写 API Key。")
        except ValueError as error:
            if not self.settings_open:
                self.toggle_settings()
            self.status.set(str(error))
            return
        if self.attach.get() and not self.snapshot:
            self.start_capture(from_composer=True)
            return
        image = self.snapshot if self.attach.get() else None
        scope = (url, model, (image.handle, image.process_id) if image else None)
        if scope != self.history_scope:
            self.history.clear()
            self.history_scope = scope
        self.mode_changed()
        self.pending_prompt = prompt
        serial = self.begin("request", f"正在向 {host} 请求回复…")
        history = tuple(self.history)
        allow_actions = self.mode.get() == "operate" and bool(image and image.executable)

        def respond():
            return plan(base, model, key, prompt, image.jpeg() if image else None,
                        history=history, allow_actions=allow_actions)

        self.work(serial, respond)

    def finish_request(self, result, error):
        self.operation = None
        if error:
            self.status.set(error)
        else:
            message, self.action = result
            self.add_message("你", self.pending_prompt)
            self.add_message("DeskPilot", message)
            self.history.extend(({"role": "user", "content": self.pending_prompt},
                                 {"role": "assistant", "content": message}))
            del self.history[:-8]
            if self.prompt.get("1.0", "end").strip() == self.pending_prompt:
                self.prompt.delete("1.0", "end")
            if self.action:
                self.proposal.set("已在截图上标出位置。" if self.action.kind == "point" else self.action.describe())
            self.status.set("已回复。可以继续提问。")
        self.sync_controls()
        self.render()

    def poll(self):
        while not self.results.empty():
            serial, result, error = self.results.get_nowait()
            if serial != self.serial:
                continue
            if self.operation == "capture":
                self.finish_capture(result, error)
            elif self.operation == "request":
                self.finish_request(result, error)
            elif self.operation == "execute":
                self.finish_action(result, error)
        while not self.hotkeys.empty():
            event, handle = self.hotkeys.get_nowait()
            if event == "hotkey-unavailable":
                self.shortcut.set("快捷键已被占用 · Win + H 听写")
            elif not self.operation:
                target = self.driver.target_for_handle(handle, os.getpid())
                if target:
                    self.refresh_targets(preferred=target)
                    self.start_capture()
                else:
                    self.show()
                    self.prompt.focus_set()
        self.root.after(70, self.poll)

    def run_action(self):
        snapshot, action = self.snapshot, self.action
        if (self.operation or self.mode.get() != "operate" or not snapshot or not snapshot.executable
                or not action or action.kind == "point"):
            return
        target = self.targets.get(self.target.get())
        if not target or (snapshot.handle, snapshot.process_id) != (target.handle, target.process_id):
            self.clear_image()
            self.status.set("目标窗口已变更，请重新拍摄。")
            return
        self.mode_changed()
        serial = self.begin("execute", "正在执行已确认的操作…")
        try:
            self.driver.activate(target)
        except RuntimeError as error:
            self.finish_action(None, str(error))
            return
        self.root.withdraw()

        def perform():
            self.driver.execute(snapshot, action)
            return target

        self.root.after(250, self.work, serial, perform)

    def finish_action(self, target, error):
        self.clear_image()
        if error:
            self.operation = None
            self.show()
            self.status.set(error)
            self.sync_controls()
            return
        self.add_message("DeskPilot", "已执行你确认的操作。")
        self.preview_hint = "操作已执行，预览已更新。"
        serial = self.begin("capture", "操作已执行，正在更新预览…")
        self.root.after(230, self.work, serial, self.driver.capture_window, target)


def main():
    if sys.platform != "win32":
        raise SystemExit("DeskPilot requires Windows.")
    from . import windows

    windows.dpi_awareness()
    root = tk.Tk()
    app = Desktop(root, windows)
    if "--self-test" in sys.argv:
        root.update_idletasks()
        root.destroy()
        return
    threading.Thread(target=windows.listen_hotkey, args=(app.hotkeys,), daemon=True).start()
    root.mainloop()
