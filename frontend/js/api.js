// Comunicación con la API.
const BASE = (window.APP_CONFIG?.API_BASE || "").replace(/\/$/, "");
let token = null;
try { token = sessionStorage.getItem("token"); } catch { /* sin almacenamiento */ }
let alExpirar = () => {};

export function guardarToken(t) {
  token = t;
  try { t ? sessionStorage.setItem("token", t) : sessionStorage.removeItem("token"); } catch { /* nada */ }
}
export const hayToken = () => Boolean(token);
export const cuandoExpire = (fn) => { alExpirar = fn; };

function url(ruta, consulta) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(consulta || {})) {
    if (v === null || v === undefined || v === "") continue;
    (Array.isArray(v) ? v : [v]).forEach((x) => p.append(k, x));
  }
  const q = p.toString();
  return `${BASE}/api${ruta}${q ? "?" + q : ""}`;
}

async function pedir(ruta, { metodo = "GET", datos, archivo, consulta } = {}) {
  const opciones = { method: metodo, headers: {} };
  if (token) opciones.headers.Authorization = `Bearer ${token}`;
  if (datos !== undefined) { opciones.headers["Content-Type"] = "application/json"; opciones.body = JSON.stringify(datos); }
  if (archivo) { const f = new FormData(); f.append("archivo", archivo); opciones.body = f; }
  let r;
  try { r = await fetch(url(ruta, consulta), opciones); }
  catch { throw new Error("No se pudo conectar con el servidor"); }
  if (r.ok) return r;
  let detalle = `Error ${r.status}`;
  try { const j = await r.json(); if (typeof j.detail === "string") detalle = j.detail; } catch { /* sin cuerpo */ }
  if (r.status === 401 && ruta !== "/auth/login") { guardarToken(null); alExpirar(); }
  throw new Error(detalle);
}

export const api = {
  get: async (ruta, consulta) => (await pedir(ruta, { consulta })).json(),
  post: async (ruta, datos, consulta) => (await pedir(ruta, { metodo: "POST", datos, consulta })).json(),
  put: async (ruta, datos) => (await pedir(ruta, { metodo: "PUT", datos })).json(),
  patch: async (ruta, datos) => (await pedir(ruta, { metodo: "PATCH", datos })).json(),
  borrar: async (ruta, consulta) => (await pedir(ruta, { metodo: "DELETE", consulta })).json(),
  subir: async (ruta, archivo, consulta) => (await pedir(ruta, { metodo: "POST", archivo, consulta })).json(),
  async descargar(ruta, consulta, nombre) {
    const r = await pedir(ruta, { consulta });
    const enlace = document.createElement("a");
    const cabecera = r.headers.get("Content-Disposition") || "";
    enlace.href = URL.createObjectURL(await r.blob());
    enlace.download = nombre || /filename="([^"]+)"/.exec(cabecera)?.[1] || "descarga";
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(enlace.href), 4000);
  },
};
