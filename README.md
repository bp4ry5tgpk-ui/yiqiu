<div align="center">

# 译球 · 划词翻译

**选中网页上的英文 → 点一下小圆钮 → 桌面悬浮球里弹出中文**

Windows 桌面划词翻译工具 · 常驻置顶圆球 + 浏览器扩展 + DeepSeek 翻译

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Manifest](https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-4285F4?logo=googlechrome&logoColor=white)

[![下载](https://img.shields.io/badge/%E2%AC%87_%E4%B8%8B%E8%BD%BD%E5%85%8D%E5%AE%89%E8%A3%85%E7%89%88-yiqiu--portable.zip-2ea44f?style=for-the-badge)](https://github.com/bp4ry5tgpk-ui/yiqiu/releases/latest)

![预览](assets/preview.png)

</div>

---

## 它解决什么问题

看英文网页时，遇到不认识的词，常规流程是「复制 → 切到翻译网站 → 粘贴 → 看 → 切回来」。
译球把它压缩成两步：**选中 → 点一下**。

- 不用切换窗口，译文直接浮在屏幕上
- 用 DeepSeek 翻译，单词和长句都能处理，比机翻通顺
- 一个词 0.4–1.2 秒出结果

## 特性

| | |
| --- | --- |
| 🎈 **常驻悬浮球** | 置顶、可拖动、位置自动记住；单击展开译文卡片，右键有菜单 |
| ✍️ **划词即译** | 网页上选中文字，字尾自动冒出小圆钮，点一下送到桌面端 |
| ⚡ **快** | 实测单词 0.4–1.2 秒；同一个词第二次走内存缓存，瞬间出 |
| 🎛 **随时开关** | 暂停后球变灰，划词不再打扰你 |
| 🫥 **会自己躲起来** | 闲置十几秒就缩进屏幕边缘，只露一点点；鼠标一碰就滑回来 |
| ⌨️ **不装扩展也能用** | 选中文字按 `Alt+Q`，程序自动模拟 Ctrl+C 取词，翻完还原剪贴板 |
| 🖼 **图片里的字也能翻** | 按 `Alt+S` 拖一个框，用系统 OCR 认字再翻译——按钮、图片、视频画面都行 |
| 🔐 **Key 只在本机** | 首次启动弹窗填自己的 Key，明文存在本地 `config.json`，不上传任何服务器 |
| 🪶 **轻** | 纯 Python + PySide6，无数据库、无后台服务，内存约 40 MB |

## 工作原理

```
浏览器扩展（划词检测）             桌面端（Python）
┌──────────────────┐   HTTP      ┌──────────────────────────┐
│  选中文字         │  POST       │  本地服务 127.0.0.1:8765  │
│  光标旁弹小圆钮   │ ──────────► │        │                 │
│  点击 → 发文字    │             │        ▼                 │
└──────────────────┘             │  DeepSeek API（HTTPS）    │
                                 │        │                 │
                                 │        ▼                 │
                                 │  悬浮球旁的译文卡片        │
                                 └──────────────────────────┘
```

扩展只负责「发现你选中了什么」，翻译和展示都在桌面端，所以不影响你用什么浏览器。

## 快速开始

### 方式一：免安装（推荐给普通用户）

1. 下载 Release 里的 `yiqiu-portable.zip`，解压
2. 双击 `yiqiu.exe`（首次启动约 3–8 秒）
3. 弹窗里填 [DeepSeek API Key](https://platform.deepseek.com/api_keys) —— 新账号有免费额度
4. 装扩展：Edge 打开 `edge://extensions` → 开发人员模式 → 加载解压缩的扩展 → 选 `extension` 文件夹

> 整个文件夹要一起拷，`yiqiu.exe` 和 `_internal` 是一体的。

### 方式二：从源码运行

```bat
git clone https://github.com/bp4ry5tgpk-ui/yiqiu.git
cd yiqiu
python -m pip install PySide6 requests
python main.py
```

需要 Python 3.10+。第一次启动会弹窗要 Key。

## 使用

| 操作 | 效果 |
| --- | --- |
| 左键悬浮球 | 展开 / 收起译文卡片 |
| 拖动球 | 移动位置，自动保存 |
| 右键球 / 托盘图标 | 暂停翻译、翻译剪贴板、更换 API Key、退出 |
| 选中文字 → 点小圆钮 | 翻译 |
| `Alt+Q` | 备用：不装扩展也能翻译选中内容 |

## 配置

首次启动后会在程序目录生成 `config.json`：

```json
{
  "api_key": "sk-...",
  "model": "deepseek-chat",
  "port": 8765,
  "hotkey": { "combo": "Alt+Q" },
  "auto_hide_seconds": 30,
  "ball": { "size": 56 }
}
```

改完重启生效。改端口的话，`extension/background.js` 和 `extension/popup.js` 里的 `8765` 要一起改。

## 项目结构

```
yiqiu/
├─ main.py                入口：托盘、单实例、信号接线
├─ start.bat              双击启动（隐藏控制台）
├─ debug.bat              排障用，窗口不关
├─ config.json            本地配置（含 Key，已被 .gitignore）
├─ ui/
│  ├─ ball.py             圆球绘制、拖动、点击、暂停态
│  ├─ panel.py            译文卡片布局与自动收起
│  ├─ key_dialog.py       首次使用 / 更换 Key（联网校验）
│  └─ winfx.py            去掉 Windows 自带边框/圆角/投影
├─ core/
│  ├─ translator.py       DeepSeek 调用 + 提示词 + 缓存
│  ├─ server.py           127.0.0.1:8765 HTTP 服务
│  ├─ hotkey.py           全局热键 + 模拟 Ctrl+C
│  ├─ config.py           配置读写
│  └─ paths.py            exe 打包后的路径处理
├─ extension/             Chrome / Edge MV3 扩展
│  ├─ manifest.json
│  ├─ content.js          划词检测 + 小圆钮
│  ├─ background.js       转发到本机 8765
│  └─ popup.html / .js    连接状态面板
├─ tools/                 自检、预览图、打包脚本
└─ assets/
```

## 几个实现上的坑（有兴趣可以看看）

- **`setWindowOpacity` 会毁掉透明窗口**：Windows 上调用它会从逐像素透明降级成整体不透明，窗口立刻露出灰底。所以卡片不做淡入动画，改用瞬时显示。
- **Win11 会给无边框窗口补边框和圆角**：需要 `DwmSetWindowAttribute` 关掉 `NCRENDERING_POLICY` / 圆角 / 边框色，否则圆球外面会套一个方框。
- **打包后 `__file__` 指向临时目录**：PyInstaller 的 exe 里要改用 `sys.executable` 的父目录，否则每次启动都像第一次。
- **扩展与本地服务通信**：走 Service Worker 的 `fetch`（有 `host_permissions` 不受页面 CORS 限制），内容脚本只负责 `sendMessage`。

## 常见问题

**球看不见？** 看程序目录的 `startup.log`，最后一行停在哪就是卡在哪。

**扩展显示「未连接」？** 桌面端没启动，或端口不是 8765。

**提示 API Key 无效？** Key 复制错了，或已在 DeepSeek 后台删除。

**会被杀毒软件拦？** 未签名的 PyInstaller exe 常见误报。

如果出现蓝色的 **「Windows 已保护你的电脑」**（SmartScreen）：

1. 点对话框里的 **「更多信息」**
2. 下面会多出 **「仍要运行」** 按钮，点它
3. 如果没看到「更多信息」：右键 `yiqiu.exe` → 属性 → 勾选 **「解除锁定」** → 确定

还不行就把整个文件夹加进 Windows 安全的「排除项」。
实在介意的话，用源码方式运行（`python main.py`），Python 官方签名不会被拦。

## 说明

- 仅供学习交流，翻译质量与额度由 DeepSeek 提供
- 请使用你自己的 API Key，不要把 `config.json` 提交到仓库
- 扩展未上架 Chrome 商店，需要开发者模式手动加载

## License

[MIT](LICENSE)
