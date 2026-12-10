"""用 Windows 自带的 OCR 引擎识别图片里的文字。

不需要装任何第三方库：调用系统里的 Windows.Media.Ocr（WinRT）。
实现方式是把一段 PowerShell 脚本写到临时目录再执行，
结果通过一个 UTF-8 文本文件回传（避免控制台编码问题）。

为什么用内存流而不是 StorageFile：
    GetFileFromPathAsync 在受限进程里会报「拒绝访问」，
    把图片字节读进 InMemoryRandomAccessStream 就绕开了这个限制。
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"

_PS_SCRIPT = r"""
param([Parameter(Mandatory=$true)][string]$In, [Parameter(Mandatory=$true)][string]$Out)

Add-Type -AssemblyName System.Runtime.WindowsRuntime | Out-Null
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Foundation, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq "IAsyncOperation``1"
})[0]

function Await($op, $type) {
    $task = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
    $task.Wait(-1) | Out-Null
    $task.Result
}

try {
    $bytes  = [System.IO.File]::ReadAllBytes($In)
    $stream = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
    $writer = [Windows.Storage.Streams.DataWriter]::new($stream)
    $writer.WriteBytes($bytes)
    $null = Await ($writer.StoreAsync()) ([uint32])
    $writer.DetachStream() | Out-Null
    $stream.Seek(0)

    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap  = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])

    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    if ($null -eq $engine) {
        $lang = [Windows.Globalization.Language]::new("zh-Hans-CN")
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
    }
    if ($null -eq $engine) {
        [System.IO.File]::WriteAllText($Out, "ERROR:no-engine", [System.Text.Encoding]::UTF8)
        exit 0
    }

    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $text = ($result.Lines | ForEach-Object { $_.Text }) -join "`n"
    [System.IO.File]::WriteAllText($Out, $text, [System.Text.Encoding]::UTF8)
} catch {
    [System.IO.File]::WriteAllText($Out, "ERROR:" + $_.Exception.Message, [System.Text.Encoding]::UTF8)
}
"""

_script_path: Optional[Path] = None

# 中文字符之间被 OCR 插进去的空格要去掉，但英文单词之间的空格要保留
_CJK = r"\u4e00-\u9fff\u3400-\u4dbf\u3000-\u303f\uff01-\uff5e"
_CJK_SPACE = re.compile(rf"(?<=[{_CJK}])\s+(?=[{_CJK}])")


class OcrError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _ensure_script() -> Path:
    global _script_path
    if _script_path and _script_path.exists():
        return _script_path
    target = Path(tempfile.gettempdir()) / "yiqiu_ocr.ps1"
    target.write_text(_PS_SCRIPT, encoding="ascii", errors="ignore")
    _script_path = target
    return target


def tidy(text: str) -> str:
    """清理 OCR 结果：去掉 BOM、汉字之间的空格、空行。"""
    text = text.replace("\ufeff", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CJK_SPACE.sub("", text)
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def recognize(image_path: str | Path, timeout: int = 25) -> str:
    """识别一张图片，返回纯文本。识别不到内容时返回空字符串。"""
    image_path = Path(image_path)
    if not image_path.exists():
        raise OcrError("截图文件不存在")

    script = _ensure_script()
    out_path = image_path.with_suffix(".ocr.txt")
    try:
        proc = subprocess.run(
            [
                POWERSHELL,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-File", str(script),
                "-In", str(image_path),
                "-Out", str(out_path),
            ],
            capture_output=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise OcrError("识别超时，试试框小一点") from None

    if not out_path.exists():
        detail = proc.stderr.decode("mbcs", "replace")[:200].strip()
        raise OcrError(f"OCR 没跑起来：{detail or '未知错误'}")

    raw = out_path.read_text(encoding="utf-8", errors="replace")
    out_path.unlink(missing_ok=True)

    if raw.startswith("ERROR:"):
        message = raw[6:].strip()
        if message == "no-engine":
            raise OcrError("系统里没有可用的 OCR 语言包")
        raise OcrError(f"识别失败：{message}")

    return tidy(raw)


# ---------------------------------------------------------------------------
# 多方案重试：原图认不出时，换放大/灰度、再换反相各试一次
# ---------------------------------------------------------------------------

def _candidates(image: QImage):
    """按「成功率从高到低」给出几种处理结果。"""
    width, height = image.width(), image.height()

    yield "orig", image

    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    if width < 420:                       # 小图放大两倍，细笔画更容易认
        gray = gray.scaled(
            width * 2, height * 2,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        yield "gray2x", gray
    else:
        yield "gray", gray

    inverted = image.copy()
    inverted.invertPixels()               # 深色背景浅色字的情况
    yield "invert", inverted


def recognize_best(image_path: str | Path, tries: int = 3) -> tuple[str, str]:
    """返回 (文字, 用了哪种处理)。全部失败时文字为空。"""
    path = Path(image_path)
    image = QImage(str(path))
    if image.isNull():
        raise OcrError("图片读取失败")

    for name, variant in list(_candidates(image))[:tries]:
        probe = path.with_name(f"yiqiu_variant_{name}.png")
        try:
            variant.save(str(probe), "PNG")
            text = recognize(probe)
        finally:
            probe.unlink(missing_ok=True)
            probe.with_suffix(".ocr.txt").unlink(missing_ok=True)
        if text.strip():
            return text, name
    return "", "none"
