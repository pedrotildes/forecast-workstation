// Saving exported files: inside the desktop app the server shows the native «Guardar»
// dialog; in a normal browser the file is downloaded.

let mode = null;

async function desktop() {
  if (mode === null) {
    try { mode = (await (await fetch("/api/export/mode")).json()).desktop === true; } catch { mode = false; }
  }
  return mode;
}

export async function saveBlob(blob, name) {
  if (await desktop()) {
    const r = await fetch(`/api/export/save?name=${encodeURIComponent(name)}`, { method: "POST", body: blob });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
    return (await r.json()).path;          // null when cancelled
  }
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  return name;
}
