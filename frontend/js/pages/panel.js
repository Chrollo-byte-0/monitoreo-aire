import { api } from "../api.js";
import { SERIES, campo, chipNivel, fecha, grafica, h, intentar, limpio, num, selector, tabla } from "../ui.js";

export default async function panel(el) {
  const d = await api.get("/analisis/panel");
  el.append(h("p", { class: "subtitulo" }, "Promedio de las últimas 24 horas con datos de cada contaminante."),
    h("div", { class: "indicadores" }, d.indicadores.map((i) => h("div", { class: "indicador" },
      h("div", { class: "etiqueta" }, i.nombre),
      i.ultima ? [h("div", { class: "cifra" }, num(i.promedio), h("small", {}, " µg/m³")), chipNivel(i.nivel_nombre, i.color),
        h("div", { class: "detalle" }, `Máx. ${num(i.maximo)} en ${i.estacion_maxima} · al ${fecha(i.ultima)}`)]
        : h("div", { class: "detalle" }, "Sin mediciones")))),
    h("div", { class: "indicadores" }, [["Estaciones activas", `${d.totales.estaciones_activas} de ${d.totales.estaciones}`],
      ["Mediciones almacenadas", num(d.totales.mediciones, 0)], ["Zonas de estudio", d.totales.zonas]]
      .map(([t, v]) => h("div", { class: "indicador" }, h("div", { class: "etiqueta" }, t), h("div", { class: "cifra" }, v)))));

  const contaminantes = await api.get("/contaminantes");
  const sel = selector("contaminante", contaminantes.map((c) => [c.codigo, c.nombre]), "PM2.5");
  const graf = h("div", { class: "grafica" });
  const caja = h("div", {});
  el.append(h("div", { class: "tarjeta" }, h("h2", {}, "Estaciones con mayores registros (todo el historial)"),
    h("div", { style: "max-width:280px" }, campo("Contaminante", sel)), graf, caja));
  const cargar = () => intentar(async () => {
    const r = await api.get("/analisis/estadisticas", { contaminante: sel.value });
    graf.hidden = !r.estaciones.length;
    if (r.estaciones.length) grafica(graf, [{ type: "bar", x: r.estaciones.map((e) => limpio(e.codigo)),
      y: r.estaciones.map((e) => e.maximo), marker: { color: SERIES[0] },
      hovertemplate: "%{x}: máximo %{y:.1f} µg/m³<extra></extra>" }], { yaxis: { title: { text: "Máximo (µg/m³)" } } });
    caja.replaceChildren(tabla([{ t: "Estación", v: (e) => `${e.codigo} · ${e.nombre}` },
      { t: "Máximo", v: (e) => num(e.maximo), num: true }, { t: "Promedio", v: (e) => num(e.promedio), num: true },
      { t: "Mínimo", v: (e) => num(e.minimo), num: true }, { t: "Registros", v: (e) => num(e.n, 0), num: true }],
    r.estaciones));
  });
  sel.addEventListener("change", cargar);
  await cargar();
}
