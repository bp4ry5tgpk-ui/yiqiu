// 划词检测：选中文字后，光标右下方弹出一个小圆钮。
// 点它 → 交给本机译球翻译，译文在桌面悬浮球里展开。

(() => {
  if (window.__yiqiuInjected) return;
  window.__yiqiuInjected = true;

  const MAX_LEN = 1500;
  const CSS = `
    :host { all: initial; }
    .chip {
      position: absolute; width: 30px; height: 30px; border-radius: 50%;
      background: linear-gradient(135deg, #608CFF 0%, #7C7BFA 55%, #925CF6 100%);
      color: #fff; font: 700 14px/30px "Microsoft YaHei", "PingFang SC", sans-serif;
      text-align: center; cursor: pointer; border: none; padding: 0;
      box-shadow: 0 4px 14px rgba(70, 90, 220, .42), inset 0 0 0 1px rgba(255,255,255,.28);
      user-select: none; -webkit-user-select: none;
      animation: pop .14s ease-out;
      transition: transform .12s ease;
    }
    .chip:hover { transform: scale(1.08); }
    .chip.loading {
      font-size: 0; background: linear-gradient(135deg, #6c86d8, #7f6fd0);
      animation: spin 1s linear infinite;
    }
    .chip.loading::after {
      content: ""; position: absolute; inset: 7px; border-radius: 50%;
      border: 2px solid rgba(255,255,255,.35); border-top-color: #fff;
    }
    .chip.error { background: linear-gradient(135deg, #b45a63, #8e4550); }
    @keyframes pop { from { transform: scale(.55); opacity: 0 } to { transform: scale(1); opacity: 1 } }
    @keyframes spin { to { transform: rotate(360deg) } }
    .toast {
      position: absolute; max-width: 240px; padding: 6px 10px; border-radius: 9px;
      background: rgba(32, 22, 26, .96); color: #ffb9b9;
      font: 12px/1.5 "Microsoft YaHei", "PingFang SC", sans-serif;
      border: 1px solid rgba(255, 120, 120, .28);
      box-shadow: 0 6px 20px rgba(0,0,0,.35); white-space: nowrap;
      overflow: hidden; text-overflow: ellipsis;
      animation: pop .12s ease-out;
    }
  `;

  let host = null;
  let root = null;
  let chip = null;
  let hideTimer = null;
  let lastText = "";
  let lastPos = { x: 0, y: 0 };

  function ensureHost() {
    if (host && host.isConnected) return;
    host = document.createElement("div");
    host.style.cssText =
      "all:initial;position:fixed;left:0;top:0;width:0;height:0;z-index:2147483647;";
    root = host.attachShadow({ mode: "open" });
    // 用 constructed stylesheet，绕开部分站点的 CSP 对内联样式的限制
    try {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(CSS);
      root.adoptedStyleSheets = [sheet];
    } catch (err) {
      const style = document.createElement("style");
      style.textContent = CSS;
      root.appendChild(style);
    }
    (document.body || document.documentElement).appendChild(host);
  }

  function makeChip() {
    ensureHost();
    if (chip) return chip;
    chip = document.createElement("button");
    chip.className = "chip";
    chip.type = "button";
    chip.title = "译球：翻译选中的文字";
    chip.textContent = "译";
    chip.addEventListener("mousedown", (e) => {
      e.preventDefault();
      e.stopPropagation();
    });
    chip.addEventListener("click", onChipClick);
    root.appendChild(chip);
    return chip;
  }

  function isOurs(node) {
    return !!host && !!node && (node === host || (node.composedPath && node.composedPath().includes(host)));
  }

  function hideIcon() {
    clearTimeout(hideTimer);
    if (chip) {
      chip.style.display = "none";
      chip.className = "chip";
      chip.textContent = "译";
    }
    if (root) {
      root.querySelectorAll(".toast").forEach((el) => el.remove());
    }
  }

  function showToast(message, x, y) {
    ensureHost();
    root.querySelectorAll(".toast").forEach((el) => el.remove());
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = message;
    el.style.left = Math.max(8, Math.min(x, window.innerWidth - 250)) + "px";
    el.style.top = y + "px";
    root.appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }

  function showIcon(x, y, text) {
    const el = makeChip();
    lastText = text;
    lastPos = { x, y };
    el.style.display = "block";
    el.style.left = x + "px";
    el.style.top = y + "px";
    el.className = "chip";
    el.textContent = "译";
    el.disabled = false;
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hideIcon, 9000);
  }

  function onChipClick(ev) {
    ev.preventDefault();
    ev.stopPropagation();
    if (!lastText) return;

    chip.disabled = true;
    chip.className = "chip loading";
    chip.textContent = "";

    chrome.runtime.sendMessage({ type: "translate", text: lastText }, (resp) => {
      if (chrome.runtime.lastError || !resp) {
        chip.className = "chip error";
        chip.textContent = "!";
        showToast("扩展连不上后台，刷新页面重试", lastPos.x, lastPos.y + 36);
        return;
      }
      if (resp.ok) {
        chip.style.display = "none";
        hideIcon();
        return;
      }
      chip.className = "chip error";
      chip.textContent = "!";
      showToast(resp.error || "翻译失败", lastPos.x, lastPos.y + 36);
      hideTimer = setTimeout(hideIcon, 3600);
    });
  }

  function editableTarget(target) {
    if (!target) return false;
    if (target.isContentEditable) return true;
    const tag = (target.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
  }

  // 选中的本来就是中文时，不弹翻译钮（省一次请求，也不打扰）
  function mostlyChinese(text) {
    const cjk = (text.match(/[\u4e00-\u9fff\u3400-\u4dbf]/g) || []).length;
    return cjk > 0 && cjk / text.length > 0.6;
  }

  function inspectSelection(ev) {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed) {
      hideIcon();
      return;
    }
    const text = (sel.toString() || "").trim();
    if (!text || text.length > MAX_LEN || mostlyChinese(text)) {
      hideIcon();
      return;
    }
    if (editableTarget(ev.target)) {
      hideIcon();
      return;
    }

    let rect = null;
    try {
      rect = sel.getRangeAt(0).getBoundingClientRect();
    } catch (err) {
      rect = null;
    }

    const vw = window.innerWidth;
    const vh = window.innerHeight;
    let x = ev.clientX;
    let y = ev.clientY;

    if (rect && rect.width > 0 && rect.width < vw * 0.9 && rect.height < vh * 0.6) {
      x = rect.right;
      y = rect.bottom;
    }

    x = Math.max(14, Math.min(x + 8, vw - 44));
    y = Math.max(14, Math.min(y + 8, vh - 44));
    showIcon(x, y, text);
  }

  document.addEventListener(
    "mouseup",
    (ev) => {
      if (ev.button !== 0) return;
      if (isOurs(ev.target)) return;
      setTimeout(() => inspectSelection(ev), 15);
    },
    true
  );

  document.addEventListener(
    "mousedown",
    (ev) => {
      if (isOurs(ev.target)) return;
      hideIcon();
    },
    true
  );

  document.addEventListener(
    "keydown",
    (ev) => {
      if (ev.key === "Escape") hideIcon();
    },
    true
  );

  window.addEventListener("scroll", hideIcon, true);
  window.addEventListener("resize", hideIcon, true);
})();
