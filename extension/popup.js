const ENDPOINT = "http://127.0.0.1:8765/health";
const dot = document.getElementById("dot");
const statusEl = document.getElementById("status");
const detail = document.getElementById("detail");

function render(kind, title, text) {
  dot.className = "dot " + kind;
  statusEl.textContent = title;
  detail.textContent = text;
}

async function check() {
  render("", "检查中…", "正在连接本机译球…");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 4000);
  try {
    const resp = await fetch(ENDPOINT, { cache: "no-store", signal: controller.signal });
    const data = await resp.json();
    if (data && data.ok) {
      if (data.paused) {
        render("warn", "已暂停", "译球在运行，但已暂停翻译。点一下桌面悬浮球，在面板里点「继续翻译」。");
      } else {
        render("ok", "连接正常", "可以在网页里划词了：选中文字 → 点旁边的小圆钮。");
      }
    } else {
      render("bad", "响应异常", "译球返回了异常内容，试试重启它。");
    }
  } catch (err) {
    render(
      "bad",
      "未连接",
      "找不到 127.0.0.1:8765。先双击「start.bat」，看到桌面蓝色圆球后再试。"
    );
  } finally {
    clearTimeout(timer);
  }
}

document.getElementById("retry").addEventListener("click", check);
check();
