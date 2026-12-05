/* ANV api client: fetch wrapper with workspace and friendly errors. */

const WS = localStorage.getItem("anv_ws") || "demo";

function api(path, options = {}) {
  return fetch(`/api/${WS}${path}`, {
    headers: options.body instanceof FormData
      ? undefined
      : { "Content-Type": "application/json" },
    ...options,
  }).then(async (r) => {
    if (r.ok) return r.json();
    let detail = r.statusText;
    try { detail = (await r.json()).detail || detail; } catch (e) { /* */ }
    const err = new Error(detail);
    err.status = r.status;
    throw err;
  });
}

function wsLabel() { return WS; }

export { api, WS };
