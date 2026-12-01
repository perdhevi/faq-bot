/* Embeddable FAQ chat widget.
 * Usage on any page:
 *   <script src="https://YOUR-API-HOST/widget.js" data-title="Ask me anything" defer></script>
 * The API host is taken from the script's own URL unless data-api is set.
 */
(function () {
  const script = document.currentScript;
  const api = (script.dataset.api || new URL(script.src).origin).replace(/\/$/, "");
  const title = script.dataset.title || "Ask me anything";

  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = host.attachShadow({ mode: "open" });

  root.innerHTML = `
  <style>
    :host { all: initial; }
    * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
    .wrap { --view-height:100vh; --view-bottom:0px; --bg:#ffffff; --fg:#1b1f24; --muted:#5f6b7a; --line:#e3e7ec; --accent:#0f766e; --accent-fg:#ffffff; --bot:#f1f4f7; }
    @supports (height:100dvh) { .wrap { --view-height:100dvh; } }
    @media (prefers-color-scheme: dark) {
      .wrap { --bg:#16191d; --fg:#e8ecf0; --muted:#9aa5b1; --line:#2a3037; --accent:#2dd4bf; --accent-fg:#0b1214; --bot:#1f242a; }
    }
    .fab { position:fixed; right:20px; bottom:calc(var(--view-bottom) + 20px); width:64px; height:64px; padding:0; border-radius:50%; border:0;
           background:transparent; color:var(--accent); cursor:pointer;
           display:grid; place-items:center; z-index:2147483646; }
    .fab:focus-visible { outline:3px solid var(--accent); outline-offset:4px; }
    .avatar { width:64px; height:64px; overflow:visible; filter:drop-shadow(0 4px 5px rgba(0,0,0,.22));
              transform-origin:50% 85%; animation:avatar-idle 12s ease-in-out infinite; }
    .avatar-eyes { transform-box:fill-box; transform-origin:center; animation:avatar-blink 5s infinite; }
    .fab.speaking .avatar { animation-play-state:paused; }
    @keyframes avatar-idle {
      0%, 12%, 40%, 52%, 82%, 100% { transform:translateY(0) rotate(0deg); }
      22%, 30% { transform:translateY(-2px) rotate(-8deg); }
      62%, 70% { transform:translateY(-2px) rotate(7deg); }
      90% { transform:translateY(-3px) rotate(0deg); }
    }
    @keyframes avatar-blink { 0%, 42%, 46%, 100% { transform:scaleY(1); } 44% { transform:scaleY(.08); } }
    .avatar-mouth-open { display:none; transform-box:fill-box; transform-origin:center; }
    .fab.speaking .avatar-mouth-smile { display:none; }
    .fab.speaking .avatar-mouth-open { display:block; animation:avatar-talk .32s ease-in-out infinite; }
    @keyframes avatar-talk { 0%, 100% { transform:scaleY(.25); } 50% { transform:scaleY(1); } }
    @media (prefers-reduced-motion:reduce) { .avatar, .avatar-eyes, .fab.speaking .avatar-mouth-open { animation:none; } }
    .panel { position:fixed; right:20px; bottom:calc(var(--view-bottom) + 96px); width:min(360px, calc(100vw - 32px)); height:min(520px, max(0px, calc(var(--view-height) - 112px)));
             background:var(--bg); color:var(--fg); border:1px solid var(--line); border-radius:14px; display:none;
             flex-direction:column; overflow:hidden; box-shadow:0 12px 40px rgba(0,0,0,.25); z-index:2147483647; }
    .panel.open { display:flex; }
    @media (max-width:480px) { .panel { right:16px; bottom:calc(var(--view-bottom) + 76px); height:min(520px, max(0px, calc(var(--view-height) - 88px))); } .fab { right:16px; bottom:calc(var(--view-bottom) + 8px); } header { padding:10px 12px; } }
    header { flex-shrink:0; padding:10px 16px; border-bottom:1px solid var(--line); font-weight:600; font-size:15px; display:flex; justify-content:space-between; align-items:center; }
    header small { font-weight:400; color:var(--muted); font-size:12px; }
    .log { flex:1; min-height:0; overflow-y:auto; overscroll-behavior:contain; padding:14px; display:flex; flex-direction:column; gap:10px; }
    .msg { flex-shrink:0; overflow-wrap:anywhere; max-width:85%; padding:9px 12px; border-radius:12px; font-size:14px; line-height:1.45; white-space:pre-wrap; }
    .me { align-self:flex-end; background:var(--accent); color:var(--accent-fg); border-bottom-right-radius:4px; }
    .bot { align-self:flex-start; background:var(--bot); border-bottom-left-radius:4px; }
    .bot a { color:var(--accent); text-decoration:underline; overflow-wrap:anywhere; }
    .bot a:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
    .chips { flex-shrink:0; display:flex; flex-wrap:wrap; gap:6px; }
    .chip { border:1px solid var(--line); background:transparent; color:var(--fg); border-radius:999px; padding:5px 10px; font-size:12.5px; cursor:pointer; }
    .chip:hover { border-color:var(--accent); }
    form { flex-shrink:0; display:flex; gap:8px; padding:10px; border-top:1px solid var(--line); }
    input { flex:1; min-width:0; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:var(--bg); color:var(--fg); font-size:16px; }
    input:focus { outline:2px solid var(--accent); outline-offset:-1px; }
    button.send { border:0; border-radius:10px; padding:0 14px; background:var(--accent); color:var(--accent-fg); font-weight:600; cursor:pointer; }
    button:disabled { opacity:.55; cursor:wait; }
  </style>
  <div class="wrap">
    <button class="fab" type="button" aria-label="Open chat" aria-expanded="false" aria-controls="faq-panel">
      <svg class="avatar" viewBox="0 0 80 80" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg">
        <!-- Edit the hair, skin, and glasses colors here to personalize the avatar. -->
        <path d="M11 45C5 27 10 11 27 7q9-4 17 2C58 0 75 17 69 39l-4 15H15Z" fill="#252322" stroke="#1c1b1b" stroke-width="2"/>
        <ellipse cx="14" cy="47" rx="6" ry="8" fill="#dba47c"/>
        <ellipse cx="66" cy="47" rx="6" ry="8" fill="#dba47c"/>
        <path d="M15 32Q40 18 65 32v19c0 14-12 24-25 24S15 65 15 51Z" fill="#edbd94" stroke="#664b3d" stroke-width="1.5"/>
        <!-- Swept, parted hair and rectangular frames inspired by the reference photo. -->
        <path d="M11 41C6 24 16 9 30 9q8-2 14 3C57 4 72 18 68 39l-5 5-3-15q-11 0-17-10-7 10-22 13l-5 12-1-10Z" fill="#252322"/>
        <g fill="none" stroke-linecap="round">
          <path d="M17 26Q26 15 38 14M22 28q11-5 17-11M48 14q11 1 15 10" stroke="#49433c" stroke-width="2.5"/>
          <path d="M19 35q8-4 15-1m12 0q8-4 15 0" stroke="#39302a" stroke-width="3"/>
        </g>
        <g class="avatar-eyes" fill="#2c2522">
          <ellipse cx="28" cy="47" rx="4" ry="5"/><ellipse cx="52" cy="47" rx="4" ry="5"/>
          <g fill="#fff"><circle cx="29" cy="45" r="1.5"/><circle cx="53" cy="45" r="1.5"/></g>
        </g>
        <g fill="none" stroke="#211f20" stroke-width="3.2">
          <path d="M17 39q9-2 20 1l-1 12q-1 3-5 3h-9q-4 0-4-4Z"/>
          <path d="M43 40q11-3 20-1l-1 12q0 4-4 4h-9q-4 0-5-3Z"/>
          <path d="M37 43q3-2 6 0M13 41h4m46 0h4"/>
        </g>
        <g fill="#e8d8c6"><path d="m18 41 3 1-3 1Z"/><path d="m62 41-3 1 3 1Z"/></g>
        <path d="m40 51-2 5q2 2 4 0" fill="none" stroke="#c28e68" stroke-width="1.5" stroke-linecap="round"/>
        <g fill="#d98d7c" opacity=".35"><ellipse cx="23" cy="59" rx="5" ry="2"/><ellipse cx="57" cy="59" rx="5" ry="2"/></g>
        <path d="M32 60q3-2 5-1m6 0q3-1 5 1M29 68q11 9 22 0" fill="none" stroke="#6a5040" stroke-width="1.2" stroke-linecap="round" stroke-dasharray=".5 2.5" opacity=".55"/>
        <path class="avatar-mouth-smile" d="M35 61q5 6 10 0" fill="none" stroke="#874c4b" stroke-width="2" stroke-linecap="round"/>
        <g class="avatar-mouth-open">
          <ellipse cx="40" cy="63" rx="5" ry="4" fill="#743e48"/>
          <ellipse cx="40" cy="65" rx="3" ry="1.5" fill="#ef9b98"/>
        </g>
      </svg>
    </button>
    <section class="panel" id="faq-panel" role="dialog">
      <header><span class="title"></span><small>answers from a fixed FAQ</small></header>
      <div class="log" aria-live="polite"></div>
      <form><input placeholder="Type a question…" maxlength="500" aria-label="Your question"><button class="send" type="submit">Send</button></form>
    </section>
  </div>`;

  const $ = (s) => root.querySelector(s);
  const panel = $(".panel"), log = $(".log"), form = $("form"), input = $("input");
  // Mobile keyboards resize/pan the visual viewport without resizing the page.
  const viewport = window.visualViewport;
  const wrap = $(".wrap");
  let viewportFrame = null;
  function updateViewport() {
    viewportFrame = null;
    const follow = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
    const height = viewport ? viewport.height : window.innerHeight;
    const bottom = viewport ? Math.max(0, window.innerHeight - viewport.offsetTop - height) : 0;
    wrap.style.setProperty("--view-height", height + "px");
    wrap.style.setProperty("--view-bottom", bottom + "px");
    if (follow) log.scrollTop = log.scrollHeight;
  }
  function scheduleViewportUpdate() {
    if (viewportFrame === null) viewportFrame = requestAnimationFrame(updateViewport);
  }
  viewport?.addEventListener("resize", scheduleViewportUpdate);
  viewport?.addEventListener("scroll", scheduleViewportUpdate);
  window.addEventListener("resize", scheduleViewportUpdate);
  updateViewport();

  // Set as text, never as HTML, so data-title can't inject markup.
  $(".title").textContent = title;
  panel.setAttribute("aria-label", title);
  let started = false;
  let busy = false;
  let finishReply = null;
  let introTimer = null;
  let interacted = false;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  // Build links with DOM nodes, never by treating answer text as HTML.
  function renderAnswer(element, text) {
    element.textContent = "";
    const urls = /\[([^\]\n]+)\]\(([^\s()]+)\)|https?:\/\/[^\s<>"']+/giu;
    let offset = 0;
    for (const match of text.matchAll(urls)) {
      const labeled = match[1] !== undefined;
      const url = labeled ? match[2] : match[0].replace(/[.,!?;:)\]}]+$/u, "");
      element.appendChild(document.createTextNode(text.slice(offset, match.index)));
      let parsed;
      try { parsed = new URL(url); } catch (_) { /* Keep malformed URLs as text. */ }
      if (parsed && ["http:", "https:"].includes(parsed.protocol)) {
        const link = document.createElement("a");
        link.href = parsed.href;
        link.textContent = labeled ? match[1] : url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        element.appendChild(link);
      } else {
        element.appendChild(document.createTextNode(labeled ? match[0] : url));
      }
      offset = match.index + (labeled ? match[0].length : url.length);
    }
    element.appendChild(document.createTextNode(text.slice(offset)));
  }

  function bubble(text, who) {
    const d = document.createElement("div");
    d.className = "msg " + who;
    if (who === "bot") renderAnswer(d, text);
    else d.textContent = text;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
    return d;
  }

  // Reveal the received answer word by word; the API still returns one JSON response.
  function reply(text) {
    if (reducedMotion.matches || !panel.classList.contains("open") || document.hidden || !text) {
      bubble(text, "bot");
      return Promise.resolve();
    }
    const message = bubble("", "bot");
    message.setAttribute("aria-busy", "true");
    // Animate visible labels, not Markdown syntax or hidden destination URLs.
    const preview = document.createElement("div");
    renderAnswer(preview, text);
    const words = preview.textContent.match(/\S+\s*|\s+/gu) || [];
    const duration = Math.min(words.length * 65, 9000);
    launcher.classList.add("speaking");
    return new Promise((resolve) => {
      let frame;
      let shown = 0;
      const start = performance.now();
      const followScroll = () => log.scrollHeight - log.scrollTop - log.clientHeight < 60;
      finishReply = () => {
        cancelAnimationFrame(frame);
        const follow = followScroll();
        renderAnswer(message, text);
        message.removeAttribute("aria-busy");
        launcher.classList.remove("speaking");
        finishReply = null;
        if (follow) log.scrollTop = log.scrollHeight;
        resolve();
      };
      function tick(now) {
        const count = Math.min(words.length, Math.floor((now - start) / duration * words.length) + 1);
        if (count > shown) {
          const follow = followScroll();
          message.textContent += words.slice(shown, count).join("");
          shown = count;
          if (follow) log.scrollTop = log.scrollHeight;
        }
        if (shown >= words.length) finishReply();
        else frame = requestAnimationFrame(tick);
      }
      frame = requestAnimationFrame(tick);
    });
  }

  function setBusy(value) {
    busy = value;
    root.querySelectorAll(".send, .chip").forEach((button) => { button.disabled = value; });
  }
  // Finish immediately if the widget is hidden or motion preferences change.
  document.addEventListener("visibilitychange", () => { if (document.hidden) finishReply?.(); });
  reducedMotion.addEventListener("change", () => { if (reducedMotion.matches) finishReply?.(); });

  function chips(list) {
    if (!list || !list.length) return;
    const wrap = document.createElement("div");
    wrap.className = "chips";
    list.forEach((q) => {
      const b = document.createElement("button");
      b.className = "chip"; b.type = "button"; b.textContent = q;
      b.disabled = busy;
      b.onclick = () => send(q);
      wrap.appendChild(b);
    });
    log.appendChild(wrap);
    log.scrollTop = log.scrollHeight;
  }

  async function send(q) {
    keepChatOpen();
    q = q.trim();
    if (!q || busy) return;
    setBusy(true);
    bubble(q, "me");
    input.value = "";
    try {
      const r = await fetch(api + "/ask", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }),
      });
      if (r.status === 429) {
        await reply("You're sending questions too fast. Please wait a minute and try again.");
        return;
      }
      const data = await r.json();
      if (!r.ok || typeof data.answer !== "string") throw new Error("bad response");
      await reply(data.answer);
      if (!data.answered) chips(data.suggestions);
    } catch (e) {
      await reply("Can't reach the server right now. Please try again later.");
    } finally {
      setBusy(false);
    }
  }

  const launcher = $(".fab");
  function setOpen(open, moveFocus = true) {
    if (!open) finishReply?.();
    panel.classList.toggle("open", open);
    if (open) scheduleViewportUpdate();
    launcher.setAttribute("aria-expanded", String(open));
    launcher.setAttribute("aria-label", open ? "Close chat" : "Open chat");
    if (moveFocus) {
      if (open) input.focus({ preventScroll: true });
      else launcher.focus();
    }
  }
  function keepChatOpen() {
    interacted = true;
    clearTimeout(introTimer);
    introTimer = null;
  }
  // Automatic greetings must not steal focus or close while someone is using the chat.
  panel.addEventListener("pointerdown", keepChatOpen);
  panel.addEventListener("focusin", keepChatOpen);
  panel.addEventListener("input", keepChatOpen);
  panel.addEventListener("wheel", keepChatOpen, { passive: true });
  root.addEventListener("keydown", (event) => {
    keepChatOpen();
    if (event.key === "Escape" && panel.classList.contains("open")) {
      event.preventDefault();
      setOpen(false);
    }
  });
  async function startChat() {
    if (started) return;
    started = true;
    bubble("Hi! I'm your FAQ assistant. Have a question? Click my avatar anytime to chat, or pick a question below.", "bot");
    try { chips((await (await fetch(api + "/questions")).json()).slice(0, 4)); } catch (e) {}
  }
  launcher.onclick = () => {
    keepChatOpen();
    setOpen(!panel.classList.contains("open"));
    startChat();
  };
  form.onsubmit = (e) => { e.preventDefault(); send(input.value); };

  function introduce() {
    if (interacted || started) return;
    // Wait until the visitor can actually see the introduction.
    if (document.hidden) {
      document.addEventListener("visibilitychange", introduceWhenVisible);
      return;
    }
    setOpen(true, false);
    startChat();
    introTimer = setTimeout(() => {
      introTimer = null;
      if (!interacted) setOpen(false, false);
    }, 8000);
  }
  function introduceWhenVisible() {
    if (document.hidden) return;
    document.removeEventListener("visibilitychange", introduceWhenVisible);
    introduce();
  }
  if (document.readyState === "complete") introduce();
  else window.addEventListener("load", introduce, { once: true });
})();
