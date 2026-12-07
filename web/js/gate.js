/* The landing gate (Claude polish, ILMUCODE-CL-LP): a page of its own,
   shown on every visit before anything from inside the app loads. The
   visitor picks "Try the demo" or "Sign in"; the password box appears
   only after Sign in. Owner-picked from the mock-up canvas: look A
   ("Chambers at night"), word set 2, animation 5 + 6 (A, N, V come into
   focus, a light sweeps the wordmark, brass dust drifts through a
   breathing glow) over one of ILMU's pictures blended in brass. EN/BM
   switch replays the intro in the new language. Plain CSS animation,
   no library; prefers-reduced-motion stills everything.

   showGate({ mode }) resolves with "demo" or "real" once the hand-over
   to the app has played. */

const WORDS = {
  en: {
    eyebrow: "Your chambers, sorted",
    head: "Every point, pinned to its source.",
    line: "Research built only from your own files.",
    demo: "Try the demo",
    signin: "Sign in",
    pwLabel: "Owner password",
    back: "Back",
    orDemo: "Just looking?",
    wrong: "That password didn’t match. Try again.",
    locked: "Too many tries. Wait 15 minutes, then try again.",
    unavailable: "Sign-in isn’t available right now.",
    empty: "Type your password first.",
    powered: "Powered by",
    langLabel: "Language",
  },
  bm: {
    eyebrow: "Kamar anda, tersusun",
    head: "Setiap hujah, berpaut pada sumbernya.",
    line: "Penyelidikan yang dibina hanya daripada fail anda sendiri.",
    demo: "Cuba demo",
    signin: "Log masuk",
    pwLabel: "Kata laluan pemilik",
    back: "Kembali",
    orDemo: "Sekadar melihat?",
    wrong: "Kata laluan tidak sepadan. Cuba lagi.",
    locked: "Terlalu banyak cubaan. Tunggu 15 minit, kemudian cuba lagi.",
    unavailable: "Log masuk tidak tersedia buat masa ini.",
    empty: "Taip kata laluan anda dahulu.",
    powered: "Dikuasakan oleh",
    langLabel: "Bahasa",
  },
};

/* The four backgrounds still in the running. ?bg=<name> picks one so the
   owner can show people each version; the owner's final pick becomes the
   only one. */
const BACKGROUNDS = ["horizon", "hibiscus", "sculpture", "horizon-purple"];
const DEFAULT_BG = "horizon";

const QUILL_PATH =
  "M0 0 C18 -28 40 -58 82 -80 C86 -64 76 -48 60 -40 L68 -38" +
  " C56 -26 40 -20 26 -18 L32 -14 C22 -8 12 -4 0 0 Z";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

function pickBackground() {
  const q = new URLSearchParams(location.search).get("bg");
  return BACKGROUNDS.includes(q) ? q : DEFAULT_BG;
}

/* Small seeded random so the particles sit in the same places every
   visit (no flicker of a different layout between loads). */
function seeded(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

function particles(bg, phone) {
  const rnd = seeded(bg.length * 97 + 7);
  const between = (a, b) => a + rnd() * (b - a);
  const pick = (list) => list[Math.floor(rnd() * list.length)];
  // pixels for the pixel pictures, round dust for the sculpture
  const kind = bg === "sculpture" ? "mote" : bg === "hibiscus" ? "petal" : "pixel";
  const count = phone ? 14 : 26;
  const area = {
    pixel: [[6, 94], [70, 96]],
    petal: [[55, 94], [62, 96]],
    mote: [[38, 98], [20, 95]],
  }[kind];
  let out = "";
  for (let i = 0; i < count; i++) {
    const size = kind === "mote" ? pick([2, 3, 3, 4]) : pick([3, 4, 4, 6]);
    out += `<span class="gate-p gate-p-${kind}" style="left:${between(...area[0]).toFixed(1)}%;`
      + `top:${between(...area[1]).toFixed(1)}%;width:${size}px;height:${size}px;`
      + `animation-duration:${between(9, 17).toFixed(1)}s;`
      + `animation-delay:-${between(0, 16).toFixed(1)}s"></span>`;
  }
  return out;
}

function langNow() {
  const saved = localStorage.getItem("anv_lang");
  return saved === "bm" ? "bm" : "en";
}

export function showGate({ mode = "choose" } = {}) {
  return new Promise((resolve) => {
    const gate = document.getElementById("gate");
    const bg = pickBackground();
    const phone = matchMedia("(max-width: 700px)").matches;
    let lang = langNow();
    let view = mode === "signin" ? "signin" : "choose";
    let run = 0;
    let busy = false;

    gate.dataset.bg = bg;
    gate.hidden = false;
    document.documentElement.lang = lang === "bm" ? "ms" : "en";
    gate.innerHTML = `
      <div class="gate-bg" aria-hidden="true">
        <div class="gate-pic"></div>
        <div class="gate-glow"></div>
        <div class="gate-dust">${particles(bg, phone)}</div>
        <div class="gate-pool"></div>
      </div>
      <header class="gate-top">
        <div class="gate-lang" role="group" aria-label="${WORDS[lang].langLabel}">
          <button type="button" data-lang="en">EN</button>
          <button type="button" data-lang="bm">BM</button>
        </div>
      </header>
      <main class="gate-main" id="gate-main"></main>
      <footer class="gate-foot" id="gate-foot"></footer>
      <div class="gate-paper" aria-hidden="true"></div>`;

    const main = gate.querySelector("#gate-main");
    const foot = gate.querySelector("#gate-foot");

    function paint() {
      const t = WORDS[lang];
      run += 1;
      // a new run class restarts every intro animation, so switching
      // language replays the reveal instead of swapping words in place
      main.className = `gate-main run-${run % 2 ? "a" : "b"}`;
      const mark = `
        <svg class="gate-quill" width="64" height="64" viewBox="-4 -86 94 92" aria-hidden="true">
          <path d="${QUILL_PATH}"/></svg>
        <h1 class="gate-mark" aria-label="ANV">
          <span class="gate-l l1"><span class="gate-sheen">A</span></span><span
            class="gate-l l2"><span class="gate-sheen">N</span></span><span
            class="gate-l l3"><span class="gate-sheen">V</span></span>
        </h1>
        <div class="gate-rule"></div>
        <p class="gate-eyebrow gate-in i2">${esc(t.eyebrow)}</p>`;
      if (view === "choose") {
        main.innerHTML = `${mark}
          <p class="gate-head gate-in i2">${esc(t.head)}</p>
          <p class="gate-line gate-in i3">${esc(t.line)}</p>
          <div class="gate-actions gate-in i3">
            <button type="button" class="gate-btn primary" id="gate-demo">${esc(t.demo)}</button>
            <button type="button" class="gate-btn" id="gate-signin">${esc(t.signin)}</button>
          </div>`;
        main.querySelector("#gate-demo").onclick = () => leave("demo");
        main.querySelector("#gate-signin").onclick = () => {
          view = "signin";
          paint();
        };
      } else {
        main.innerHTML = `${mark}
          <form class="gate-form gate-in i2" id="gate-form" novalidate>
            <label for="gate-pw">${esc(t.pwLabel)}</label>
            <input id="gate-pw" type="password" autocomplete="current-password"
                   aria-describedby="gate-msg">
            <p class="gate-msg" id="gate-msg" role="alert"></p>
            <button type="submit" class="gate-btn primary">${esc(t.signin)}</button>
            <button type="button" class="gate-btn ghost" id="gate-back">${esc(t.back)}</button>
          </form>
          <p class="gate-or gate-in i3">${esc(t.orDemo)}
            <button type="button" class="gate-link" id="gate-demo">${esc(t.demo)}</button></p>`;
        const pw = main.querySelector("#gate-pw");
        const msg = main.querySelector("#gate-msg");
        main.querySelector("#gate-back").onclick = () => {
          view = "choose";
          paint();
        };
        main.querySelector("#gate-demo").onclick = () => leave("demo");
        main.querySelector("#gate-form").onsubmit = (e) => {
          e.preventDefault();
          signIn(pw, msg);
        };
        // focus after the field has faded in, so a phone keyboard
        // doesn't jump the layout mid-animation
        setTimeout(() => pw.focus({ preventScroll: true }), 450);
      }
      foot.innerHTML = `<span>${esc(t.powered)}</span>
        <img src="/img/landing/ilmucode-logo-white.png" alt="ILMUcode" width="106" height="22">`;
      for (const b of gate.querySelectorAll("[data-lang]")) {
        const on = b.dataset.lang === lang;
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      }
    }

    async function signIn(pw, msg) {
      if (busy) return;
      const t = WORDS[lang];
      if (!pw.value) {
        msg.textContent = t.empty;
        pw.focus();
        return;
      }
      busy = true;
      msg.textContent = "";
      try {
        const r = await fetch("/api/real/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ password: pw.value }),
        });
        if (r.ok) {
          leave("real");
          return;
        }
        msg.textContent = r.status === 401 ? t.wrong
          : r.status === 429 ? t.locked : t.unavailable;
        pw.select();
      } catch (err) {
        msg.textContent = t.unavailable;
      }
      busy = false;
    }

    function leave(choice) {
      if (gate.classList.contains("leaving")) return;
      gate.classList.add("leaving");
      const done = () => resolve(choice);
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) done();
      else setTimeout(done, 650);
    }

    for (const b of gate.querySelectorAll("[data-lang]")) {
      b.onclick = () => {
        if (b.dataset.lang === lang) return;
        lang = b.dataset.lang;
        localStorage.setItem("anv_lang", lang);
        document.documentElement.lang = lang === "bm" ? "ms" : "en";
        gate.querySelector(".gate-lang")
          .setAttribute("aria-label", WORDS[lang].langLabel);
        paint();
      };
    }
    paint();
  });
}

/* Removes the gate once the app has been shown underneath it. */
export function closeGate() {
  const gate = document.getElementById("gate");
  gate.hidden = true;
  gate.innerHTML = "";
  gate.classList.remove("leaving");
  document.documentElement.lang = "en";
  document.documentElement.classList.add("entered");
  const theme = document.querySelector('meta[name="theme-color"]');
  if (theme) theme.content = "#f6f3ec";
}
