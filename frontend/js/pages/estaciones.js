import { api } from "../api.js";
import { SERIES, avisar, campo, casilla, confirmar, entrada, fecha, formulario, globo, grafica, h, intentar, mapaBase, num, selector, tabla, ventana } from "../ui.js";

export default async function estaciones(el, usuario) {
  const admin = usuario.permisos.includes("gestionar_estaciones");
  const verDatos = usuario.permisos.includes("ver_datos");
  let lista = [], editando = null;
  const caja = h("div", { class: "mapa bajo" });
  const formCaja = h("div", {});
  const tablaCaja = h("div", { class: "tarjeta", style: "margin-top:12px" });
  el.append(h("p", { class: "subtitulo" }, "Verde: activa. Gris: desactivada."), caja, tablaCaja, formCaja);
  const mapa = mapaBase(caja);
  const capas = L.layerGroup().addTo(mapa);

  async function cargar(encuadrar) {
    lista = await api.get("/estaciones");
    capas.clearLayers();
    lista.forEach((e) => L.circleMarker([e.latitud, e.longitud], { radius: 8, color: "#fff", weight: 2, fillOpacity: 1, fillColor: e.activa ? "#0aac23" : "#8b959c" })
      .bindTooltip(h("span", {}, e.codigo))
      .bindPopup(globo(h("strong", {}, `${e.codigo} · ${e.nombre}`), h("div", {}, `${e.elevacion} m.s.n.m.`), h("div", {}, e.activa ? "Activa" : "Desactivada"))).addTo(capas));
    if (encuadrar && lista.length) mapa.fitBounds(lista.map((e) => [e.latitud, e.longitud]), { padding: [30, 30] });
    pintar();
  }

  async function historial(e) {
    const r = await api.get(`/estaciones/${e.id}/historial`);
    const graf = h("div", { class: "grafica" });
    const codigos = [...new Set(r.mediciones.map((m) => m.contaminante))].sort();
    const sel = selector("c", codigos.map((c) => [c, c]), codigos.includes("PM2.5") ? "PM2.5" : codigos[0]);
    const dibujar = () => {
      const datos = r.mediciones.filter((m) => m.contaminante === sel.value).reverse();
      grafica(graf, [{ type: "scatter", mode: "lines", x: datos.map((m) => m.fecha_hora), y: datos.map((m) => m.valor_ugm3),
        line: { color: SERIES[0], width: 2 } }], { yaxis: { title: { text: "µg/m³" } }, hovermode: "x unified" });
    };
    ventana(`Historial de ${e.codigo} · ${e.nombre}`, h("div", {},
      codigos.length ? [campo("Contaminante", sel), graf] : h("p", {}, "Sin mediciones."),
      h("h3", {}, "Mediciones recientes"), tabla([{ t: "Fecha", v: (m) => fecha(m.fecha_hora) }, { t: "Contaminante", v: (m) => m.contaminante },
        { t: "Valor", v: (m) => `${num(m.valor, 3)} ${m.unidad}`, num: true }, { t: "µg/m³", v: (m) => num(m.valor_ugm3, 2), num: true }], r.mediciones.slice(0, 200)),
      h("h3", {}, "Meteorología reciente"), tabla([{ t: "Fecha", v: (m) => fecha(m.fecha_hora) }, { t: "°C", v: (m) => num(m.temperatura), num: true },
        { t: "Viento m/s", v: (m) => num(m.viento_velocidad, 2), num: true }, { t: "Dirección", v: (m) => `${num(m.viento_direccion, 0)}° ${m.viento_cardinal}` }], r.meteorologia.slice(0, 200))));
    if (codigos.length) { sel.addEventListener("change", dibujar); dibujar(); }
  }

  function pintar() {
    tablaCaja.replaceChildren(h("h2", {}, "Estaciones registradas"), tabla([
      { t: "Código", v: (e) => e.codigo }, { t: "Nombre", v: (e) => e.nombre }, { t: "Ubicación", v: (e) => e.ubicacion || "—" },
      { t: "Latitud", v: (e) => e.latitud, num: true }, { t: "Longitud", v: (e) => e.longitud, num: true },
      { t: "Elevación", v: (e) => num(e.elevacion), num: true }, { t: "Estado", v: (e) => (e.activa ? "● Activa" : "○ Desactivada") },
      { t: "", v: (e) => h("div", { class: "acciones" },
        h("button", { class: "chico secundario", onclick: () => mapa.setView([e.latitud, e.longitud], 14) }, "Ver"),
        verDatos ? h("button", { class: "chico secundario", onclick: (ev) => intentar(() => historial(e), ev.currentTarget) }, "Historial") : null,
        admin ? [h("button", { class: "chico secundario", onclick: () => { editando = e; pintar(); formCaja.scrollIntoView(); } }, "Editar"),
          h("button", { class: "chico secundario", onclick: (ev) => intentar(async () => { await api.patch(`/estaciones/${e.id}/estado`, { activa: !e.activa }); await cargar(); }, ev.currentTarget) }, e.activa ? "Desactivar" : "Activar"),
          h("button", { class: "chico peligro", onclick: async () => { if (await confirmar(`¿Eliminar la estación ${e.codigo}?`)) intentar(async () => { await api.borrar(`/estaciones/${e.id}`); await cargar(); }); } }, "Eliminar")] : null) },
    ], lista));
    if (!admin) return;
    const e = editando || {};
    formCaja.replaceChildren(h("div", { class: "tarjeta" }, h("h2", {}, editando ? `Modificar ${e.codigo}` : "Registrar estación"),
      h("p", { class: "subtitulo" }, "También puedes hacer clic en el mapa para tomar las coordenadas."),
      formulario({ class: "formulario", id: "form-estacion" }, async (d) => {
        const datos = { ...d, latitud: Number(d.latitud), longitud: Number(d.longitud), elevacion: Number(d.elevacion) };
        editando ? await api.put(`/estaciones/${editando.id}`, datos) : await api.post("/estaciones", datos);
        avisar("Estación guardada"); editando = null; await cargar();
      },
      campo("Código", entrada("codigo", { required: true, pattern: "[A-Za-z0-9_\\-]{2,20}", value: e.codigo ?? "" })),
      campo("Nombre", entrada("nombre", { required: true, minlength: 2, value: e.nombre ?? "" })),
      campo("Latitud", entrada("latitud", { type: "number", step: "any", required: true, value: e.latitud ?? "" })),
      campo("Longitud", entrada("longitud", { type: "number", step: "any", required: true, value: e.longitud ?? "" })),
      campo("Elevación (m.s.n.m.)", entrada("elevacion", { type: "number", step: "any", required: true, value: e.elevacion ?? "" })),
      campo("Ubicación", entrada("ubicacion", { value: e.ubicacion ?? "" })),
      h("label", { class: "campo ancho" }, "Descripción", entrada("descripcion", { value: e.descripcion ?? "" })),
      casilla("activa", "Estación activa", e.activa ?? true),
      h("div", { class: "acciones" }, h("button", { type: "submit" }, editando ? "Guardar cambios" : "Registrar"),
        editando ? h("button", { type: "button", class: "secundario", onclick: () => { editando = null; pintar(); } }, "Cancelar") : null))));
  }

  mapa.on("click", ({ latlng }) => {
    const f = document.getElementById("form-estacion");
    if (f) { f.elements.latitud.value = latlng.lat.toFixed(6); f.elements.longitud.value = latlng.lng.toFixed(6); }
  });
  await cargar(true);
  return () => mapa.remove();
}
