/* BriefFork v3 upgrade (privacy-safe build): nothing is stored in the browser. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);

  /* 1) Count-up animation on the readiness score */
  const rv = $("readiness-value");
  if (rv) {
    let last = 0, busy = false;
    new MutationObserver(() => {
      if (busy) return;
      const m = /^(\d+)%$/.exec(rv.textContent.trim()); if (!m) return;
      const to = +m[1], from = last; last = to; if (from === to) return;
      busy = true; const t0 = performance.now(), D = 800;
      const step = (t) => {
        const p = Math.min(1, (t - t0) / D), e = 1 - Math.pow(1 - p, 3);
        rv.textContent = Math.round(from + (to - from) * e) + "%";
        p < 1 ? requestAnimationFrame(step) : (busy = false);
      };
      requestAnimationFrame(step);
    }).observe(rv, { childList: true, characterData: true, subtree: true });
  }

  /* 2) Ctrl/Cmd+Shift+C copies the client message from the Questions view */
  document.addEventListener("keydown", (e) => {
    const btn = $("copy-client-message-btn"), q = $("questions");
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "c" && btn && q && !q.classList.contains("hidden-section")) {
      e.preventDefault(); btn.click();
    }
  });

  /* 3) "How it works" strip so a judge can start with no walkthrough */
  const composer = document.querySelector("#workbench .composer");
  if (composer && !$("how-strip")) {
    const s = document.createElement("div");
    s.id = "how-strip"; s.className = "how-strip";
    s.innerHTML = [
      ["1", "Paste", "the client's message"],
      ["2", "Review", "confirmed, unclear and missing"],
      ["3", "Ask", "ranked questions, quick options"],
      ["4", "Update", "paste the reply, see the change log"],
      ["5", "Export", "a verified project brief"]
    ].map(([n, t, d]) => '<div class="how-step"><span class="how-num">' + n + '</span><div><strong>' + t + '</strong><p>' + d + '</p></div></div>').join("");
    composer.insertAdjacentElement("afterend", s);
  }

  /* 4) Scroll progress line under the fixed navbar */
  const hdr = document.querySelector("header");
  if (hdr && !$("scroll-progress")) {
    const bar = document.createElement("div");
    bar.id = "scroll-progress"; hdr.appendChild(bar);
    let tick = false;
    const upd = () => {
      tick = false;
      const h = document.documentElement.scrollHeight - window.innerHeight;
      bar.style.width = (h > 0 ? Math.min(100, 100 * window.scrollY / h) : 0) + "%";
    };
    window.addEventListener("scroll", () => { if (!tick) { tick = true; requestAnimationFrame(upd); } }, { passive: true });
    window.addEventListener("resize", upd); upd();
  }

  /* 5) Glow when the kickoff gate turns ready */
  const gate = $("kickoff-gate-analysis");
  if (gate) new MutationObserver(() => {
    const ok = /^Ready for kickoff/.test(gate.textContent.trim());
    [gate, $("kickoff-gate-brief")].forEach((el) => el && el.classList.toggle("ready-glow", ok));
  }).observe(gate, { childList: true, characterData: true, subtree: true });

  /* 6) Floating progress dock: cumulative across rounds, never resets to a smaller total */
  const qa = $("qa-list"), hint = $("qa-progress-hint"), qsec = $("questions");
  if (qa && qsec && !$("qa-dock")) {
    const dock = document.createElement("div");
    dock.id = "qa-dock"; dock.className = "qa-dock qa-dock-hidden";
    dock.setAttribute("role", "status"); dock.setAttribute("aria-live", "polite");
    dock.innerHTML = '<div class="qa-dock-info"><div class="qa-dock-top"><strong id="qa-dock-count"></strong><span id="qa-dock-msg"></span></div><div class="progress-track"><div id="qa-dock-fill" class="progress-fill" style="width:0%"></div></div><button type="button" id="qa-dock-early" class="qa-dock-early" hidden></button></div><button type="button" id="qa-dock-btn" class="btn-primary"></button>';
    document.body.appendChild(dock);
    const btn = $("qa-dock-btn"), early = $("qa-dock-early");
    let inView = !("IntersectionObserver" in window), mode = "sync";
    const seen = new Map(); /* question text -> answered? (kept across update rounds) */
    const keyOf = (c) => { const h = c.querySelector("h3"); return h ? h.textContent.replace(/^\s*\d+\.\s*/, "").trim() : ""; };
    const an = $("analyse-btn"), reqInput = $("client-request-input");
    if (an) an.addEventListener("click", () => { if (reqInput && reqInput.value.trim()) seen.clear(); });

    const nextOpen = () => Array.from(qa.querySelectorAll(".question-card")).find((c) => !c.classList.contains("qa-later") && !c.classList.contains("answered"));
    const goNext = () => {
      const c = nextOpen(); if (!c) return;
      c.scrollIntoView({ behavior: "smooth", block: "center" });
      const t = c.querySelector(".answer-box");
      if (t) setTimeout(() => t.focus({ preventScroll: true }), 400);
    };
    const refresh = () => {
      const cards = Array.from(qa.querySelectorAll(".question-card"));
      let answered = 0, highOpen = 0, shownOpen = 0, later = 0;
      cards.forEach((c) => {
        const t = c.querySelector(".answer-box");
        const a = !!(t && t.value.trim());
        c.classList.toggle("answered", a);
        const k = keyOf(c); if (k) seen.set(k, a);
        if (a) answered++; else if (c.querySelector(".prio-high")) highOpen++;
        /* show 4 open questions at a time; the next one appears as you answer */
        const hide = !a && shownOpen >= 4;
        if (!a && !hide) shownOpen++;
        if (hide) later++;
        c.classList.toggle("qa-later", hide);
      });
      let note = $("qa-later-note");
      if (!note && hint && hint.parentNode) {
        note = document.createElement("p");
        note.id = "qa-later-note"; note.className = "qa-later-note";
        hint.parentNode.insertBefore(note, hint);
      }
      if (note) {
        note.textContent = later ? later + " more question" + (later === 1 ? "" : "s") + " will appear as you answer these." : "";
        note.style.display = later ? "" : "none";
      }
      const left = cards.length - answered;
      const live = new Set(cards.map(keyOf));
      Array.from(seen.keys()).forEach((k) => { if (!seen.get(k) && !live.has(k)) seen.delete(k); }); /* server stopped asking it */
      let done = 0; seen.forEach((v) => { if (v) done++; });
      const total = seen.size;
      const conflicts = new Set(Array.from(document.querySelectorAll("#risk-alerts [data-resolve]")).map((b) => b.dataset.resolve)).size;
      const empty = Array.from(qa.children).find((el) => el.tagName === "P" && /^No client questions/.test(el.textContent));
      if (empty && total) empty.textContent = "All questions answered. Review the change log, resolve any conflicts, or open the brief.";

      let msg, label, show = true;
      early.hidden = true;
      if (cards.length) {
        btn.disabled = false;
        if (left) {
          mode = "next"; label = "Next question \u2192";
          if (!answered) msg = highOpen ? "Start with the " + highOpen + " high-priority question" + (highOpen === 1 ? "." : "s.") : "Tap an option or type the client's answer.";
          else msg = (highOpen ? highOpen + " high-priority open. " : "") + left + " left. Answer them all, then update.";
          if (answered) { early.hidden = false; early.textContent = "or update now with " + answered + " answered"; }
        } else { mode = "sync"; msg = "All answered. Click Update."; label = "Update project brief \u2192"; }
      } else if (total) {
        btn.disabled = false;
        if (conflicts) { mode = "resolve"; msg = (conflicts === 1 ? "1 conflict needs" : conflicts + " conflicts need") + " your decision before kickoff."; label = "Resolve now"; }
        else { mode = "brief"; msg = "Nothing left to ask. Review the brief or paste another reply."; label = "View project brief \u2192"; }
      } else { show = false; msg = ""; label = ""; }

      $("qa-dock-count").textContent = total ? (cards.length && !answered && done === 0 ? "0 of " + total + " answered" : done + " of " + total + " answered") : "";
      $("qa-dock-msg").textContent = msg;
      $("qa-dock-fill").style.width = (total ? Math.round(100 * done / total) : 0) + "%";
      btn.textContent = label;
      dock.classList.toggle("qa-dock-hidden", !(show && inView));
    };

    btn.addEventListener("click", () => {
      if (mode === "next") goNext();
      else if (mode === "sync") { const b = $("sync-brief-btn"); if (b && !b.disabled) b.click(); }
      else if (mode === "resolve") { const r = $("risk-alerts"); if (r) r.scrollIntoView({ behavior: "smooth", block: "center" }); }
      else { const n = document.querySelector('nav [data-view="brief"]'); if (n) n.click(); }
    });
    new MutationObserver(refresh).observe(qa, { childList: true });
    if (hint) new MutationObserver(refresh).observe(hint, { childList: true, characterData: true, subtree: true });
    const ra = $("risk-alerts"); if (ra) new MutationObserver(refresh).observe(ra, { childList: true });
    qa.addEventListener("input", refresh);
    early.addEventListener("click", () => { const b = $("sync-brief-btn"); if (b && !b.disabled) b.click(); });
    let chipFirst = false; /* a quick option tapped on a still-empty question jumps to the next one */
    qa.addEventListener("click", (e) => {
      const chip = e.target && e.target.closest ? e.target.closest(".quick-option") : null;
      const t = chip && chip.closest(".question-card") ? chip.closest(".question-card").querySelector(".answer-box") : null;
      chipFirst = !!t && !t.value.trim();
    }, true);
    qa.addEventListener("click", () => {
      setTimeout(refresh, 0);
      if (chipFirst) { chipFirst = false; setTimeout(() => { refresh(); goNext(); }, 450); }
    });
    qa.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && e.target.classList && e.target.classList.contains("answer-box")) { e.preventDefault(); refresh(); goNext(); }
    });
    if ("IntersectionObserver" in window) new IntersectionObserver((es) => { inView = es[0].isIntersecting; refresh(); }, { threshold: 0.05 }).observe(qsec);
    refresh();
  }


  /* 7) Hovering a requirement card must not scroll the page. Only a click or Enter jumps to the evidence. */
  const origScroll = Element.prototype.scrollIntoView;
  if (typeof origScroll === "function") {
    let allow = false;
    const arm = () => { allow = true; setTimeout(() => { allow = false; }, 80); };
    ["claims-list", "vague-terms-box"].forEach((id) => {
      const el = $(id);
      if (!el) return;
      el.addEventListener("click", arm, true);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") arm(); }, true);
    });
    Element.prototype.scrollIntoView = function (o) {
      if (this.classList && this.classList.contains("ev-hl") && !allow) return;
      return origScroll.call(this, o);
    };
  }

})();