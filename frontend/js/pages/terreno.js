import { api } from "../api.js";
import { campo, dia, entrada, formulario, h, intentar, leer, limpio, num, selector } from "../ui.js";

export default async function terreno(el) {
  const [modelos, zonas, contaminantes, panel] = await Promise.all([
    api.get("/dem"), api.get("/zonas"), api.get("/contaminantes"), api.get("/analisis/panel")]);
  const ultima = dia(panel.indicadores.find((i) => i.codigo === "PM2.5")?.ultima);
  const graf = h("div", { class: "grafica alta" });
  const info = h("p", { class: "subtitulo" });
  let datos = null;
  const fuentes = [...modelos.map((m) => [`dem:${m.id}`, m.nombre]), ["puntos:", "Generar desde todos los puntos topográficos"],
    ...zonas.map((z) => [`puntos:${z.id}`, `Generar desde puntos de: ${z.nombre}`])];
  const form = formulario({ class: "filtros" }, cargar,
    campo("Fuente de elevación", selector("fuente", fuentes)),
    campo("Superponer contaminante", selector("contaminante", [["", "Ninguno (solo relieve)"], ...contaminantes.map((c) => [c.codigo, c.nombre])])),
    campo("Desde", entrada("desde", { type: "date", value: ultima })),
    campo("Hasta", entrada("hasta", { type: "date", value: ultima })),
    campo("Método", selector("metodo", [["idw", "IDW"], ["kriging", "Kriging ordinario"]])),
    campo("Exageración vertical", entrada("exageracion", { type: "range", min: 0.05, max: 0.8, step: 0.05, value: 0.25 })),
    h("button", { type: "submit" }, "Generar modelo 3D"));
  el.append(h("p", { class: "subtitulo" }, "Arrastra para rotar, usa la rueda para acercar o alejar y arrastra con el botón derecho para desplazar."),
    h("div", { class: "tarjeta" }, form), info, h("div", { class: "tarjeta" }, graf));

  async function cargar(d) {
    const [tipo, id] = d.fuente.split(":");
    datos = await api.get("/terreno", { dem_id: tipo === "dem" ? id : null, zona_id: tipo === "puntos" ? id : null,
      contaminante: d.contaminante, desde: d.contaminante ? d.desde : null, hasta: d.contaminante ? d.hasta : null, metodo: d.metodo });
    dibujar();
  }

  function dibujar() {
    if (!datos) return;
    const t = datos, c = t.contaminacion, s = t.estadisticas;
    info.textContent = `${t.origen}. Elevación ${num(s.minima, 0)} – ${num(s.maxima, 0)} m.s.n.m. (media ${num(s.media, 0)}). Pendiente |∇h| media ${num(s.pendiente_media)} %, máxima ${num(s.pendiente_maxima)} %.`;
    const escala = (colores) => colores.map((x, i) => [i / (colores.length - 1), x]);
    const superficie = {
      type: "surface", x: t.longitudes, y: t.latitudes, z: t.elevaciones, showscale: true,
      surfacecolor: c ? c.valores : t.elevaciones,
      colorscale: escala(c ? c.escala : ["#eef4e6", "#b9d29c", "#83ac66", "#547f45", "#2f5a30", "#183a20"]),
      colorbar: { title: { text: c ? `${c.codigo}<br>µg/m³<br>(estimado)` : "m.s.n.m." }, thickness: 14, len: 0.65 },
      customdata: c ? c.valores : undefined,
      hovertemplate: `Lat %{y:.4f}<br>Lon %{x:.4f}<br>Elevación %{z:.0f} m${c ? `<br>${c.codigo} estimado %{customdata:.1f} µg/m³` : ""}<extra></extra>`,
    };
    const alza = (s.maxima - s.minima) * 0.04 + 5;
    const estaciones = {
      type: "scatter3d", mode: "markers+text", name: "Estaciones",
      x: t.estaciones.map((e) => e.longitud), y: t.estaciones.map((e) => e.latitud), z: t.estaciones.map((e) => e.terreno + alza),
      text: t.estaciones.map((e) => limpio(e.codigo)), textposition: "top center",
      marker: { size: 5, color: "#111", line: { color: "#fff", width: 1 } },
      hovertext: t.estaciones.map((e) => `${limpio(e.codigo)} · ${limpio(e.nombre)}<br>Elevación registrada ${num(e.elevacion, 0)} m${c && c.estaciones[e.codigo] !== undefined ? `<br>Medido: ${num(c.estaciones[e.codigo])} µg/m³` : ""}`),
      hoverinfo: "text",
    };
    const lat = t.latitudes, lon = t.longitudes;
    const ancho = (lon.at(-1) - lon[0]) * Math.cos(lat[0] * Math.PI / 180), alto = lat.at(-1) - lat[0];
    const k = Math.max(ancho, alto);
    Plotly.react(graf, [superficie, estaciones], {
      margin: { l: 0, r: 0, t: 0, b: 0 }, showlegend: false, uirevision: leer(form).fuente,
      scene: { xaxis: { title: { text: "Longitud" } }, yaxis: { title: { text: "Latitud" } }, zaxis: { title: { text: "m.s.n.m." } },
        aspectmode: "manual", aspectratio: { x: 1.5 * ancho / k, y: 1.5 * alto / k, z: Number(leer(form).exageracion) * 1.5 },
        camera: { eye: { x: -1.1, y: -1.5, z: 1.1 } } },
    }, { responsive: true, displaylogo: false });
  }

  form.elements.exageracion.addEventListener("change", dibujar);
  intentar(() => cargar(leer(form)));
  return () => Plotly.purge(graf);
}
