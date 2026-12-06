/* The ANV loader (UI refresh, 7 Dec): a quill inks a line across while
   the words underneath say what is happening. loader(messages) returns
   HTML for full-screen waits; quillWig() is the 16px inline version for
   buttons and pills. Keyframes (fill, mini, msg, wig) and the quill path
   come from the owner-approved mock-up docs/design/mockups/Loaders.dc.html
   (option 3) and SkelToday.dc.html. With prefers-reduced-motion the
   quill and the ink line stand still — only the words show. */

const QUILL_PATH =
  "M0 0 C18 -28 40 -58 82 -80 C86 -64 76 -48 60 -40 L68 -38" +
  " C56 -26 40 -20 26 -18 L32 -14 C22 -8 12 -4 0 0 Z";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

export function loader(messages) {
  const msgs = (Array.isArray(messages) ? messages : [messages])
    .filter(Boolean);
  const spans = msgs.map((m) => `<span>${esc(m)}</span>`).join("");
  // one message: the words sit still instead of cycling
  const single = msgs.length <= 1 ? " loader-single" : "";
  return `
<div class="anv-loader${single}" role="status" aria-live="polite">
  <div class="anv-loader-bar">
    <div class="anv-loader-fill"></div>
    <svg class="anv-loader-quill" viewBox="0 0 34 34" aria-hidden="true">
      <g class="anv-loader-wig"><g transform="translate(2 32) scale(.36)">
        <path d="${QUILL_PATH}" fill="var(--accent)"/>
      </g></g>
    </svg>
  </div>
  <div class="anv-loader-msgs">${spans}</div>
</div>`;
}

/* 16px wiggling quill for inside buttons and pills */
export function quillWig() {
  return `
<svg class="quill-wig" width="16" height="16" viewBox="0 0 16 16"
     aria-hidden="true">
  <g class="quill-wig-g"><g transform="translate(1 15) scale(.17)">
    <path d="${QUILL_PATH}" fill="currentColor"/>
  </g></g>
</svg>`;
}

/* Skeleton rows for the Library and Inbox lists while they load:
   icon square + two shimmering lines, inside a card. */
export function skeletonRows(n = 3) {
  const rows = Array.from({ length: n }, () => `
    <div class="skel-row">
      <div class="skel-ic"></div>
      <div class="skel-body">
        <div class="sk" style="width:65%"></div>
        <div class="sk" style="width:40%"></div>
      </div>
    </div>`).join("");
  return `<div class="skel-card" aria-hidden="true">${rows}</div>`;
}
