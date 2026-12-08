"""DeepSeek 翻译：极简提示词 + 内存缓存 + 友好报错。"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Tuple

import requests

SYSTEM_PROMPT = (
    "你是极简翻译词典，服务对象是正在阅读英文网页的中文使用者。\n"
    "把用户提供的英文翻译成中文，规则：\n"
    "1. 单词：输出“词性 中文释义”，最多 3 个义项，用 / 分隔，例如：n. 意外发现珍奇事物的运气 / 意外之财。\n"
    "2. 短语或句子：给出自然通顺的中文译文，允许意译，不要逐字硬译。\n"
    "3. 不要输出原文、不要解释、不要加引号、不要分点编号、不要寒暄、不要重复问题。\n"
    "4. 专有名词保留常用中文译名。\n"
    "5. 只输出译文本身：一行最好，最多两行。"
)


class TranslationError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _mostly_chinese(text: str) -> bool:
    """选中的本来就是中文时，别白白花钱调接口。"""
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff" or "\u3400" <= ch <= "\u4dbf")
    return cjk > 0 and cjk / max(1, len(text)) > 0.6


class Translator:
    def __init__(
        self,
        api_key: str,
        api_base: str,
        model: str,
        cache_size: int = 400,
        timeout: Tuple[float, float] = (6.0, 25.0),
    ) -> None:
        self._key = (api_key or "").strip()
        self._url = (api_base or "https://api.deepseek.com").rstrip("/") + "/chat/completions"
        self._model = model or "deepseek-chat"
        self._timeout = timeout
        self._cache: "OrderedDict[str, str]" = OrderedDict()
        self._cache_size = max(20, int(cache_size))
        self._lock = threading.Lock()
        self._session = requests.Session()

    def update_key(self, api_key: str) -> None:
        """换 Key 后清空缓存，避免拿旧 Key 的结果。"""
        self._key = (api_key or "").strip()
        with self._lock:
            self._cache.clear()

    def translate(self, text: str) -> Tuple[str, float]:
        text = (text or "").strip()
        if not text:
            raise TranslationError("没有选中文字")
        if _mostly_chinese(text):
            raise TranslationError("这段看起来已经是中文了")
        key = text.lower()
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit, 0.0

        started = time.perf_counter()
        result = self._request(text)
        elapsed_ms = (time.perf_counter() - started) * 1000.0

        with self._lock:
            self._cache[key] = result
            self._cache.move_to_end(key)
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
        return result, elapsed_ms

    def _request(self, text: str) -> str:
        if not self._key:
            raise TranslationError("还没有配置 API Key（config.json）")

        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text[:3000]},
            ],
            "temperature": 0.2,
            "max_tokens": 260,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json; charset=utf-8",
        }

        try:
            resp = self._session.post(
                self._url, headers=headers, json=payload, timeout=self._timeout
            )
        except requests.Timeout:
            raise TranslationError("请求超时，检查一下网络") from None
        except requests.RequestException as exc:
            raise TranslationError(f"网络错误：{type(exc).__name__}") from None

        if resp.status_code == 401:
            raise TranslationError("API Key 无效")
        if resp.status_code == 402:
            raise TranslationError("账户余额不足")
        if resp.status_code == 429:
            raise TranslationError("请求太频繁，歇一下再试")
        if resp.status_code >= 500:
            raise TranslationError("服务繁忙，稍后再试")
        if resp.status_code >= 400:
            detail = ""
            try:
                detail = (resp.json().get("error") or {}).get("message", "")[:80]
            except Exception:
                pass
            raise TranslationError(f"接口错误 {resp.status_code} {detail}".strip())

        try:
            content = resp.json()["choices"][0]["message"]["content"]
        except Exception:
            raise TranslationError("返回格式异常") from None

        content = (content or "").strip()
        for prefix in ("翻译：", "译文：", "Translation:"):
            if content.startswith(prefix):
                content = content[len(prefix):].strip()
        content = content.strip().strip('"“”')
        if not content:
            raise TranslationError("没有拿到译文")
        return content
