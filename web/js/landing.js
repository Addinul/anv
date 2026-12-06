/* Landing view: "Try the demo" (§8.10) and sign-in for the owner.
   Design refresh (7 Dec): the first screen a judge sees now carries the
   chambers world at full commit — serif wordmark, brass eyebrow, and
   the proof line under the actions — instead of bare centered text.
   Behavior and copy intent unchanged. */

export function renderLanding(screen, onDemo) {
  screen.innerHTML = `
    <div class="landing">
      <h1 class="landing-mark">ANV</h1>
      <p class="eyebrow">Your chambers, sorted</p>
      <p class="lede">A private research workspace for a lawyer. Upload your
        judgment PDFs, ask a question in BM or English, and get a brief built
        only from your own files — every point pinned to a quoted paragraph.</p>
      <div class="actions">
        <button class="btn primary" id="try-demo">Try the demo</button>
      </div>
      <p class="runs">Runs on <a href="#/ilmu">ILMU</a>, in Malaysia — every
        point traceable, nothing invented.</p>
      <div class="login" id="login-area">
        <form id="login">
          <label class="login-label" for="pw">Owner sign-in</label>
          <input id="pw" type="password" placeholder="Owner password"
                 autocomplete="current-password">
          <button class="btn" type="submit">Sign in</button>
        </form>
        <div id="login-msg" class="error"></div>
      </div>
    </div>`;
  screen.querySelector("#try-demo").onclick = () => {
    localStorage.setItem("anv_ws", "demo");
    location.reload();
  };
  screen.querySelector("#login").onsubmit = async (e) => {
    e.preventDefault();
    const pw = screen.querySelector("#pw").value;
    const msg = screen.querySelector("#login-msg");
    try {
      const r = await fetch("/api/real/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: pw }),
      });
      if (r.ok) {
        localStorage.setItem("anv_ws", "real");
        location.reload();
      } else {
        const body = await r.json().catch(() => ({}));
        msg.textContent = body.detail || "Login failed.";
      }
    } catch (err) {
      msg.textContent = err.message;
    }
  };
}
