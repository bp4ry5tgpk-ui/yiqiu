# 译球 · 使用说明

网页上选中英文 → 点文字旁边冒出来的小圆钮 → 桌面悬浮球旁展开中文译文。

---

## 一、启动

双击 **`start.bat`**（或桌面「译球」快捷方式）。

屏幕右侧出现蓝色「译」球，右下角托盘也有图标。黑窗口闪一下是正常的，程序转到后台了。

出问题就双击 **`debug.bat`**，它会停在窗口里打印 python、PySide6 和日志。

---

## 二、装浏览器扩展（只做一次）

1. Edge 地址栏输入 `edge://extensions`
2. 左下角打开「**开发人员模式**」
3. 点「**加载解压缩的扩展**」，选择 **`extension`** 文件夹
4. 工具栏出现「译」图标，点开应显示 **绿点 · 连接正常**

然后打开任意英文网页，选中单词 → 字尾出现小圆钮 → 点它。

---

## 三、用法

| 操作 | 效果 |
| --- | --- |
| 左键悬浮球 | 展开 / 收起译文卡片 |
| 拖住球 | 移动，位置自动记住 |
| 闲置一会儿 | 球自动缩进最近的屏幕边缘，只露一点点；鼠标碰一下就滑出来 |
| 右键球 / 托盘 | 暂停翻译、翻译剪贴板、更换 API Key、打开配置、退出 |
| 卡片「复制」 | 复制译文 |
| `Alt+Q` | 不装扩展也能用：选中文字后按它取词翻译 |
| `Alt+S` | **框选翻译**：屏幕变暗后拖一个框，识别框里的文字并翻译 |
| 面板右上角「划词 / 框选」 | 切换单击悬浮球的行为：划词=展开面板，框选=直接拖框 |
| 卡片底部「▸ 快捷方式」 | 展开全部快捷键说明 |
| `Esc` | 关掉小圆钮 |

卡片 30 秒不碰自动收起；鼠标停在卡片上不会收。

---

## 四、目录结构

```
译球\
├─ start.bat              双击启动
├─ debug.bat              排障用，窗口不会关
├─ main.py                程序入口（托盘、单实例、信号接线）
├─ config.json            你的 Key / 端口 / 快捷键 / 球大小
├─ ui\
│  ├─ ball.py             悬浮球绘制、拖动、点击
│  ├─ panel.py            译文卡片布局与自动收起
│  ├─ key_dialog.py       首次使用 / 更换 Key
│  ├─ selector.py         框选用的全屏遮罩
│  └─ winfx.py            去掉 Windows 自带边框
├─ core\
│  ├─ translator.py       DeepSeek 调用、提示词、缓存
│  ├─ server.py           127.0.0.1:8765 本地服务
│  ├─ hotkey.py           Alt+Q / Alt+S 全局热键 + 模拟 Ctrl+C
│  ├─ ocr.py              调用 Windows 自带 OCR 识别图片文字
│  ├─ screen.py           截取屏幕指定区域
│  ├─ config.py           配置读写
│  └─ paths.py            exe 打包后的路径处理
├─ extension\             浏览器扩展
│  ├─ manifest.json       扩展清单（文件名不能改）
│  ├─ content.js          划词检测 + 小圆钮
│  ├─ background.js       转发到本机 8765
│  ├─ popup.html/js       连接状态面板
│  └─ icons\              16/32/48/128/512
├─ tools\
│  ├─ e2e_check.py        端到端自检
│  ├─ full_check.py       全量体检（19 项）
│  ├─ make_preview.py     生成 assets\preview.png
│  ├─ render_check.py     球和卡片单独渲染成 PNG
│  ├─ make_icons.py       重新生成扩展图标
│  ├─ package_source.py   打包「需要 Python」版
│  ├─ package_exe.py      打包「免安装 exe」版
│  └─ check_deps.py       检查裁剪后有没有缺 DLL
├─ assets\
│  ├─ app.ico             程序图标
│  ├─ preview.png         效果图
│  └─ key-dialog.png      填 Key 窗口截图
└─ startup.log            运行时自动生成
```

注意：`extension\manifest.json` 的文件名是 Chrome 规定的，不能改。

---

## 五、改哪里

| 想改 | 改哪 |
| --- | --- |
| 球的颜色 / 大小 / 文字 | `ui\ball.py` 的 `paintEvent`；大小在 `config.json` 的 `ball.size` |
| 闲置多久缩边 | `config.json` → `ball.idle_hide_seconds`（默认 12，0 = 永不缩） |
| 缩进去露多少 | `config.json` → `ball.peek_pixels`（默认 6） |
| 译文风格（更长/更短/加例句） | `core\translator.py` 顶部的 `SYSTEM_PROMPT` |
| 快捷键 | `config.json` → `hotkey.combo`（划词）、`capture.hotkey`（框选） |
| 卡片收起时间 | `config.json` → `auto_hide_seconds` |
| 换模型 / 换中转 | `config.json` → `model` / `api_base` |
| 小圆钮样式 | `extension\content.js` 顶部的 `CSS` |

配置改完要重启程序。改端口的话，`extension\background.js` 和 `extension\popup.js` 里的 `8765` 要一起改。

---

## 六、给别人用（分发）

**原则：Key 跟人不跟包。** 别人用他自己的 DeepSeek 账号。

| 包 | 体积 | 对方需要 |
| --- | --- | --- |
| `dist\yiqiu-portable.zip` | 约 45 MB | 什么都不用装，解压双击 `yiqiu.exe` |
| `dist\yiqiu-source.zip` | 约 100 KB | 装 Python 3.10+，再跑 `install-deps.bat` |

生成方式（产物都在 `dist\`）：

```bat
python tools\package_source.py        :: 需要 Python 的版本
python tools\package_exe.py           :: 免安装版本（需先 PyInstaller 打包）
python tools\check_deps.py            :: 裁剪后检查有没有缺 DLL
```

打包 exe（改代码后跑这个就行，已含版本信息）：

```bat
tools\build_exe.bat
```

它做的事等价于：

```bat
python -m PyInstaller --noconfirm --clean --windowed --onedir --name yiqiu ^
  --icon "%CD%\assets\app.ico" ^
  --version-file "%CD%\assets\version_info.txt" ^
  --distpath "dist\exe" --workpath "_build" --specpath "_build" main.py
```

版本号只改一个地方：`core\version.py` 里的 `APP_VERSION`，
同时 `assets\version_info.txt` 里的 `filevers` 和 `manifest.json` 的 `version` 要跟着改。

两个打包脚本都会自动清空 `api_key`、附上 `START-HERE.txt`。
**绝对不要发**你自己的 `config.json`、`startup.log`、`error.log`。

---

## 七、常见问题

**球看不见**
看 `startup.log` 最后一行：
- 只有 `[launcher]` → pythonw 没找到
- 有 `boot python=` 没有 `ball shown` → 启动崩了，看 `error.log`
- 有 `ball shown ... visible=True` → 是显示/遮挡问题

**扩展显示「未连接」**
桌面端没启动，或端口不是 8765。检查：`netstat -ano | findstr 8765`

**划词不弹圆钮**
刷新一下网页；`edge://`、扩展商店、浏览器自带 PDF 阅读器禁止注入脚本。

**`Alt+Q` 没反应**
被 QQ、截图工具抢了。改 `config.json` 的 `hotkey.combo`。

**报错含义**
`API Key 无效` / `余额不足` / `请求太频繁` / `网络错误`（代理或防火墙挡了 `api.deepseek.com`）。

---

## 八、隐私

- 选中的文字只发到 `api.deepseek.com`
- 本地服务只监听 `127.0.0.1:8765`，局域网访问不到
- API Key 只在本机 `config.json`
- 不截屏、不上传网页、不记浏览历史

---

## 九、自检

```bat
python main.py --selftest        只测 API
python tools\full_check.py       全量体检（19 项：服务、边界、并发、单实例、扩展资源）
python tools\e2e_check.py        测服务 → 翻译 → 卡片
python tools\make_preview.py     重新生成效果图
```
