/*!
 * SiteChat Inline — restricted contextual assistant for host apps.
 *
 * Mounts a scoped conversation panel inside a host-provided container
 * (e.g. Escola Carta's "Explicar esta regra" below a question).
 * Talks to POST /api/chat with mode:"explain" + a host-issued context_token
 * that resolves (server-side) to the bounded question payload.
 *
 * No launcher, no triggers, no handoff, no product cards.
 *
 * window.SiteChatInline.mount(el, {
 *   siteId: "1c2944f11314",
 *   apiUrl: "https://agent.swiftapps.cloud",
 *   contextToken: "<signed explain token>",
 *   title: "Assistente",       // optional (header is owned by the host)
 *   greeting: "Explica esta regra.",  // first synthesized ask (default PT)
 *   onClose: fn                // optional
 * })
 */
(function () {
  "use strict";

  var INLINE_CSS = `
    .sc-inline { display: flex; flex-direction: column; gap: 8px; font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }
    .sc-inline-messages { display: flex; flex-direction: column; gap: 10px; max-height: 340px; overflow-y: auto; }
    .sc-inline-row { display: flex; align-items: flex-end; gap: 7px; }
    .sc-inline-row.user { justify-content: flex-end; }
    .sc-inline-avatar { width: 26px; height: 26px; border-radius: 50%; object-fit: cover; flex: none; border: 1px solid #e2e8f0; }
    .sc-inline-msg { max-width: 92%; border-radius: 14px; padding: 9px 12px; font-size: 13.5px; line-height: 1.5; }
    .sc-inline-row .sc-inline-msg.bot { max-width: calc(92% - 33px); }
    .sc-inline-msg.bot { align-self: flex-start; background: #f1f5f9; color: #1e293b; border-top-left-radius: 4px; }
    .sc-inline-msg.user { align-self: flex-end; background: #e5092f; color: #fff; border-top-right-radius: 4px; }
    .sc-inline-msg p { margin: 0 0 6px; } .sc-inline-msg p:last-child { margin-bottom: 0; }
    .sc-inline-msg ul, .sc-inline-msg ol { margin: 4px 0; padding-left: 18px; }
    .sc-inline-msg code { background: rgba(0,0,0,.06); border-radius: 4px; padding: 1px 4px; font-size: 12.5px; }
    .sc-inline-typing { display: flex; gap: 4px; padding: 10px 12px; background: #f1f5f9; border-radius: 14px; border-top-left-radius: 4px; align-self: flex-start; }
    .sc-inline-typing span { width: 6px; height: 6px; border-radius: 50%; background: #94a3b8; animation: scinline-bounce 1.2s infinite; }
    .sc-inline-typing span:nth-child(2) { animation-delay: .15s; }
    .sc-inline-typing span:nth-child(3) { animation-delay: .3s; }
    @keyframes scinline-bounce { 0%,60%,100%{transform:translateY(0)} 30%{transform:translateY(-4px)} }
    .sc-inline-form { display: flex; gap: 8px; }
    .sc-inline-input {
      flex: 1; border: 1.5px solid #e2e8f0; border-radius: 12px; padding: 9px 12px;
      font: inherit; font-size: 13.5px; outline: none; min-height: 40px;
    }
    .sc-inline-input:focus { border-color: #e5092f; }
    .sc-inline-send {
      border: none; border-radius: 12px; background: #e5092f; color: #fff;
      min-width: 40px; min-height: 40px; display: flex; align-items: center; justify-content: center;
      cursor: pointer; transition: filter .15s ease;
    }
    .sc-inline-send:disabled { opacity: .5; cursor: default; }
    .sc-inline-send:hover:not(:disabled) { filter: brightness(1.08); }
    .sc-inline-send svg { width: 17px; height: 17px; }
    .sc-inline-error { font-size: 12.5px; color: #b91c1c; }
  `;

  var cssInjected = false;
  function injectCss() {
    if (cssInjected || typeof document === "undefined") return;
    var el = document.createElement("style");
    el.id = "sc-inline-css";
    el.textContent = INLINE_CSS;
    document.head.appendChild(el);
    cssInjected = true;
  }

  function escapeHtml(s) {
    var d = document.createElement("div");
    d.textContent = s == null ? "" : String(s);
    return d.innerHTML.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  // Minimal markdown (same subset as the floating widget): **bold**, `code`,
  // * / - lists, 1. lists, paragraphs.
  function markdownToHtml(text) {
    var escaped = escapeHtml(text || "");
    return escaped
      .split("\n\n")
      .map(function (p) { return p.trim(); })
      .filter(Boolean)
      .map(function (p) {
        p = p.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
             .replace(/`([^`]+)`/g, "<code>$1</code>");
        if (/^[\*\-]\s/m.test(p)) {
          var items = p.split("\n").map(function (l) { return l.replace(/^[\*\-]\s/, "").trim(); }).filter(Boolean);
          return "<ul>" + items.map(function (i) { return "<li>" + i + "</li>"; }).join("") + "</ul>";
        }
        if (/^\d+\.\s/m.test(p)) {
          var items2 = p.split("\n").map(function (l) { return l.replace(/^\d+\.\s/, "").trim(); }).filter(Boolean);
          return "<ol>" + items2.map(function (i) { return "<li>" + i + "</li>"; }).join("") + "</ol>";
        }
        return "<p>" + p.replace(/\n/g, "<br>") + "</p>";
      })
      .join("");
  }

  function mount(el, opts) {
    injectCss();
    opts = opts || {};

    var siteId = opts.siteId || "default";
    var apiUrl = String(opts.apiUrl || "").replace(/\/$/, "");
    var contextToken = opts.contextToken || undefined;
    var avatarUrl = opts.avatarUrl ? String(opts.avatarUrl) : null;
    var sessionId = "inline-" + Math.random().toString(36).slice(2) + Date.now().toString(36);

    var root = document.createElement("div");
    root.className = "sc-inline";
    root.innerHTML =
      '<div class="sc-inline-messages"></div>' +
      '<form class="sc-inline-form">' +
        '<input class="sc-inline-input" type="text" placeholder="Pergunta sobre esta regra…" autocomplete="off">' +
        '<button type="submit" class="sc-inline-send" disabled aria-label="Enviar">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>' +
        "</button>" +
      "</form>";
    el.appendChild(root);

    var messagesEl = root.querySelector(".sc-inline-messages");
    var form = root.querySelector(".sc-inline-form");
    var input = root.querySelector(".sc-inline-input");
    var sendBtn = root.querySelector(".sc-inline-send");

    input.addEventListener("input", function () {
      sendBtn.disabled = !input.value.trim();
    });

    function scroll() { messagesEl.scrollTop = messagesEl.scrollHeight; }

    function addMsg(text, role) {
      var row = document.createElement("div");
      row.className = "sc-inline-row " + role;
      var m = document.createElement("div");
      m.className = "sc-inline-msg " + role;
      m.innerHTML = role === "bot" ? markdownToHtml(text) : escapeHtml(text);
      if (role === "bot" && avatarUrl) {
        var av = document.createElement("img");
        av.className = "sc-inline-avatar";
        av.src = avatarUrl;
        av.alt = "";
        row.appendChild(av);
      }
      row.appendChild(m);
      messagesEl.appendChild(row);
      scroll();
      return m;
    }

    function typing() {
      var t = document.createElement("div");
      t.className = "sc-inline-typing";
      t.innerHTML = "<span></span><span></span><span></span>";
      messagesEl.appendChild(t);
      scroll();
      return t;
    }

    function ask(body) {
      var t = typing();
      return fetch(apiUrl + "/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({
          session_id: sessionId,
          site_id: siteId,
          mode: "explain",
          context_token: contextToken,
        }, body)),
      })
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        })
        .then(function (data) {
          t.remove();
          addMsg(data.answer || "", "bot");
        })
        .catch(function () {
          t.remove();
          addMsg("Não consegui responder agora. Tenta outra vez.", "bot");
        });
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var text = input.value.trim();
      if (!text) return;
      input.value = "";
      sendBtn.disabled = true;
      addMsg(text, "user");
      ask({ message: text });
    });

    // Initial explanation — the host event becomes the first assistant turn.
    ask({ message: ".", event: { type: "explain_request" } });

    return {
      sessionId: sessionId,
      unmount: function () { root.remove(); },
    };
  }

  if (typeof window !== "undefined") {
    window.SiteChatInline = { mount: mount };
  }
})();
