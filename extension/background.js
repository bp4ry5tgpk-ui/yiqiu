// 背景服务：把内容脚本发来的文字转给本机译球（http://127.0.0.1:8765）。
// 走扩展自身权限，不经过页面 CORS，最稳。

const ENDPOINT = "http://127.0.0.1:8765/translate";

async function translate(text) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30000);
  try {
    const resp = await fetch(ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
      signal: controller.signal,
    });
    let data = null;
    try {
      data = await resp.json();
    } catch (err) {
      data = null;
    }
    if (!resp.ok) {
      return {
        ok: false,
        error: (data && (data.message || data.error)) || "HTTP " + resp.status,
      };
    }
    return { ok: true, translation: (data && data.translation) || "" };
  } catch (err) {
    const aborted = err && err.name === "AbortError";
    return {
      ok: false,
      error: aborted ? "翻译超时，检查网络" : "译球没在运行：先双击「start.bat」",
    };
  } finally {
    clearTimeout(timer);
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || msg.type !== "translate") return undefined;
  translate(String(msg.text || ""))
    .then(sendResponse)
    .catch((err) => sendResponse({ ok: false, error: String(err) }));
  return true; // 异步响应
});
