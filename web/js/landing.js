/* Landing view: "Try the demo" (§8.10) and sign-in for the owner. */

export function renderLanding(screen, onDemo) {
  screen.innerHTML = `
    <div class="landing">
      <h1>ANV</h1>
      <p>A private research workspace for a lawyer. Upload your judgment
        PDFs, ask a question in BM or English, and get a brief built only
        from your own files — every point pinned to a quoted paragraph.
        Runs on ILMU, in Malaysia.</p>
      <div class="actions">
        <button class="btn primary" id="try-demo">Try the demo</button>
      </div>
      <div id="login-area" style="margin-top:28px">
        <form id="login" style="display:inline-flex; gap:8px">
          <input id="pw" type="password" placeholder="Owner password"
                 style="background:var(--bg-raised);
                        border:1px solid var(--line); border-radius:10px;
                        color:var(--fg); padding:8px 12px; outline:none;">
          <button class="btn" type="submit">Sign in</button>
        </form>
        <div id="login-msg" class="error" style="margin-top:8px"></div>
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
