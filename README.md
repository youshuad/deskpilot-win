# DeskPilot for Windows

DeskPilot 是可自行构建的 Windows 桌面助手。你可以让模型看一张目标窗口截图、标出控件，或者在你确认后执行一次点击、滚动或文字输入。

[下载 Windows 版](../../releases/latest) · [主页与上手演示](https://youshuad.github.io/deskpilot-win/)

## 开始使用

1. 在 GitHub Releases 下载并解压 `DeskPilot-Windows-x64.zip`，双击 `DeskPilot-Windows-x64.exe`。建议使用 Windows 11 x64。便携版无需安装 Python。当前构建没有代码签名。
2. 展开「模型设置」，选择服务并填写 API Key。连接偏好可在重开后恢复，API Key 只保留在本次进程，也可从对应环境变量读取。
3. 打开记事本。在 DeskPilot 的「拍摄目标」中选择记事本并点击「拍摄」。如果列表里没有它，点「刷新窗口」，也可以改选「主屏幕」。DeskPilot 运行时，在其他应用按 **Ctrl + Alt + Space** 可拍摄当前窗口并唤出助手。
4. 看过预览后输入「帮我标出记事本的编辑区域」，点击「发送截图与问题」，或按 **Ctrl + Enter**。可在指令框按 **Win + H** 使用 Windows 的联机语音键入。看屏问答会在截图上标出位置。
5. 想让它代操作，切换到「协助操作」。核对建议后点「确认执行这一步」，执行后会自动更新预览。可以在同一窗口中继续追问。

纯文字问答可取消勾选「附上预览截图」。截图发送给所选端点，建议先关闭敏感内容和可能盖在窗口上的浮层。模型需要视觉能力才能看图。语音键入由 Windows 提供，DeskPilot 收到的是转写文字。

## 模型连接

| 服务 | Base URL | 示例模型 | 环境变量 |
| --- | --- | --- | --- |
| [DeepSeek](https://api-docs.deepseek.com/guides/vision/) | `https://api.deepseek.com` | `deepseek-flash` | `DEEPSEEK_API_KEY` |
| [Kimi 国内](https://platform.kimi.com/docs/api/overview) | `https://api.moonshot.cn/v1` | `kimi-k2.5` | `MOONSHOT_API_KEY` |
| [Kimi 国际](https://platform.kimi.ai/docs/api/overview) | `https://api.moonshot.ai/v1` | `kimi-k2.5` | `MOONSHOT_API_KEY` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4.1-mini` | `OPENAI_API_KEY` |
| Ollama | `http://127.0.0.1:11434/v1` | 填入已拉取的本地模型标签 | 可留空 |
| 其他服务 | 填入兼容地址 | 填入该服务的模型 ID | 界面填写 |

自定义端点须实现 OpenAI Chat Completions。图片请求使用 `image_url` 数据 URL。通过同类网关可以对接其他模型，具体能力随网关与模型而定。端点需使用 HTTPS，本机回环接口可以用 HTTP。模型 ID 和账单由各服务商管理。

## 首版范围

当前用逐次截图来获取窗口状态，语音使用系统听写。窗口无法切到前台时，会尝试取得仅用于问答的画面。主屏幕截图也可以用来问答和标注。桌面操作需要选定可切到前台的应用窗口。执行会检查前台窗口、窗口位置和截图变化，动画或弹出浮层时可能需要重拍。目标窗口须以普通用户权限运行，且输入文字前需先聚焦可编辑控件。

## Fork、开发与发布

在 GitHub 点击 **Fork**，克隆自己的仓库。在 Windows x64 上使用 Python 3.14 运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

- `deskpilot/models.py` 定义模型连接和动作校验。
- `deskpilot/windows.py` 负责截图和 Windows 输入。
- `deskpilot/ui.py` 负责预览、逐步确认和反馈。
- `docs/` 是静态主页。在仓库 **Settings → Pages → Deploy from a branch** 中选默认分支和 `/docs` 即可部署。普通项目站点会根据访问路径解析所属仓库，便于 fork 后复用。

执行 `python -m unittest discover -s tests` 检查模型接口和动作协议。Windows 构建流程会测试并生成便携 ZIP。推送 `v*` 标签后，工作流会把 ZIP 附到 GitHub Release。

项目采用 [MIT 许可证](LICENSE)，欢迎 fork、修改和提交 PR。
