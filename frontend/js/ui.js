// Utilidades de interfaz. Todo el texto se inserta como texto (nunca como HTML).
export function h(etiqueta, atributos, ...hijos) {
  const el = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(atributos || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else if (k === "value") el.dataset.valor = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const hijo of hijos.flat(Infinity)) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    el.append(hijo instanceof Node ? hijo : String(hijo));
  }
  if (el.dataset.valor !== undefined) el.value = el.dataset.valor;
  return el;
}

export function avisar(texto, error = false) {
  const m = h("div", { class: "mensaje" + (error ? " error" : "") }, texto);
  document.getElementById("avisos").append(m);
  setTimeout(() => m.remove(), error ? 8000 : 4000);
}

/** Ejecuta una acción asíncrona mostrando los errores y bloqueando el botón mientras tanto. */
export async function intentar(accion, boton) {
  if (boton) boton.disabled = true;
  try { return await accion(); }
  catch (e) { avisar(e.message, true); return undefined; }
  finally { if (boton) boton.disabled = false; }
}

export function formulario(atributos, alEnviar, ...hijos) {
  const f = h("form", atributos, ...hijos);
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    intentar(() => alEnviar(leer(f), f), ev.submitter);
  });
  return f;
}

export function leer(f) {
  const datos = {};
  for (const el of f.elements) {
    if (!el.name) continue;
    datos[el.name] = el.type === "checkbox" ? el.checked : el.type === "file" ? el.files[0] : el.value.trim();
  }
  return datos;
}

export const campo = (etiqueta, control) => h("label", { class: "campo" }, etiqueta, control);
export const entrada = (name, atributos = {}) => h("input", { name, ...atributos });
export const casilla = (name, texto, marcada = false) =>
  h("label", { class: "casilla" }, h("input", { type: "checkbox", name, checked: marcada }), texto);
export function selector(name, opciones, valor, atributos = {}) {
  const s = h("select", { name, ...atributos }, opciones.map(([v, t]) => h("option", { value: v }, t)));
  if (valor !== undefined && valor !== null) s.value = valor;
  return s;
}

/** columnas: [{t: título, v: fila => valor|Node, num: bool}] */
export function tabla(columnas, filas, vacio = "No hay registros.") {
  if (!filas.length) return h("div", { class: "vacio" }, vacio);
  return h("div", { class: "tabla-caja" }, h("table", {},
    h("thead", {}, h("tr", {}, columnas.map((c) => h("th", { class: c.num ? "num" : null }, c.t)))),
    h("tbody", {}, filas.map((f) => h("tr", {}, columnas.map((c) => h("td", { class: c.num ? "num" : null }, c.v(f))))))));
}

export function ventana(titulo, contenido, alCerrar) {
  const cerrar = () => { velo.remove(); alCerrar?.(); };
  const velo = h("div", { class: "velo" },
    h("div", { class: "ventana", role: "dialog", "aria-label": titulo },
      h("header", {}, h("h2", {}, titulo), h("button", { class: "secundario", type: "button", onclick: cerrar }, "Cerrar")),
      contenido));
  document.body.append(velo);
  return cerrar;
}

export function confirmar(texto, accionTexto = "Eliminar") {
  return new Promise((resolver) => {
    let respuesta = false;
    const cuerpo = h("div", {}, h("p", {}, texto), h("button", {
      class: "peligro", type: "button", onclick: () => { respuesta = true; cerrar(); } }, accionTexto));
    const cerrar = ventana("Confirmar", cuerpo, () => resolver(respuesta));
  });
}

export const num = (v, d = 1) => (v === null || v === undefined ? "—" :
  Number(v).toLocaleString("es-MX", { maximumFractionDigits: d, minimumFractionDigits: 0 }));
export const fecha = (v) => (v ? String(v).replace("T", " ").slice(0, 16) : "—");
export const dia = (v) => (v ? String(v).slice(0, 10) : "");
export const chipNivel = (nombre, color) => h("span", { class: "nivel" },
  h("i", { style: `background:${color || COLOR_NIVEL[nombre]}` }), nombre);
export const COLOR_NIVEL = { Bueno: "#0aac23", Moderado: "#fbb315", Malo: "#f18a59", "Muy malo": "#dc3c3d" };
export const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"];

export function descargarTexto(nombre, texto) {
  const a = h("a", { href: URL.createObjectURL(new Blob(["﻿" + texto], { type: "text/csv" })), download: nombre });
  document.body.append(a); a.click(); a.remove();
}

export function grafica(el, trazas, diseno = {}) {
  const base = { margin: { l: 56, r: 16, t: 16, b: 56 }, font: { family: "system-ui, sans-serif", size: 12, color: "#17222b" },
    paper_bgcolor: "#fff", plot_bgcolor: "#fff", showlegend: trazas.length > 1, legend: { orientation: "h", y: 1.12 },
    xaxis: { gridcolor: "#eef1f3", automargin: true }, yaxis: { gridcolor: "#eef1f3", rangemode: "tozero" } };
  const final = { ...base, ...diseno, xaxis: { ...base.xaxis, ...diseno.xaxis }, yaxis: { ...base.yaxis, ...diseno.yaxis } };
  return Plotly.react(el, trazas, final, { responsive: true, displaylogo: false });
}
/** Plotly interpreta etiquetas HTML en sus textos: se neutralizan las que escriban los usuarios. */
export const limpio = (t) => String(t ?? "").replace(/</g, "‹").replace(/>/g, "›");

export function mapaBase(el, centro = [16.72, -93.1], zoom = 11) {
  const mapa = L.map(el, { zoomSnap: 0.25 }).setView(centro, zoom);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: "© colaboradores de OpenStreetMap", referrerPolicy: "strict-origin-when-cross-origin",
  }).addTo(mapa);
  setTimeout(() => mapa.invalidateSize(), 50);
  return mapa;
}
export const globo = (...contenido) => h("div", {}, ...contenido);
