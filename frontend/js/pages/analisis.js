import { api } from "../api.js";
import { SERIES, campo, dia, entrada, formulario, grafica, h, intentar, leer, limpio, num, selector, tabla } from "../ui.js";

export default async function analisis(el, usuario) {
  const [estaciones, contaminantes, panel] = await Promise.all([api.get("/estaciones"), api.get("/contaminantes"), api.get("/analisis/panel")]);
  const opciones = contaminantes.map((c) => [c.codigo, c.nombre]);
  const grupos = [["dia", "Día"], ["semana", "Semana"], ["mes", "Mes"], ["anio", "Año"]];
  const ultima = dia(panel.indicadores.find((i) => i.codigo === "PM2.5")?.ultima) || new Date().toISOString().slice(0, 10);
  const antes = (n) => { const d = new Date(`${ultima}T12:00:00`); d.setDate(d.getDate() - n); return d.toISOString().slice(0, 10); };

  const graf = h("div", { class: "grafica" }), tablaSerie = h("div", {});
  const serie = formulario({ class: "filtros" }, async (d) => {
    const r = await api.get("/analisis/series", d);
    const x = r.periodos.map((p) => p.periodo);
    grafica(graf, [["Promedio", "promedio", SERIES[0]], ["Máximo", "maximo", SERIES[1]]].map(([name, k, color]) => ({
      type: "scatter", mode: x.length > 60 ? "lines" : "lines+markers", name, x, y: r.periodos.map((p) => p[k]), line: { color, width: 2 }, marker: { size: 8 } })),
    { xaxis: { type: "category", nticks: 12 }, yaxis: { title: { text: "µg/m³" } }, hovermode: "x unified" });
    tablaSerie.replaceChildren(tabla([{ t: "Periodo", v: (p) => p.periodo }, { t: "Promedio", v: (p) => num(p.promedio, 2), num: true },
      { t: "Máximo", v: (p) => num(p.maximo, 2), num: true }, { t: "Mínimo", v: (p) => num(p.minimo, 2), num: true },
      { t: "Registros", v: (p) => p.n, num: true }], r.periodos, "Sin mediciones en ese periodo."));
  },
  campo("Contaminante", selector("contaminante", opciones, "PM2.5")),
  campo("Agrupar por", selector("agrupacion", grupos, "dia")),
  campo("Estación", selector("estacion_id", [["", "Todas"], ...estaciones.map((e) => [e.id, e.codigo])])),
  campo("Desde", entrada("desde", { type: "date" })), campo("Hasta", entrada("hasta", { type: "date" })),
  h("button", { type: "submit" }, "Consultar"));
  el.append(h("div", { class: "tarjeta" }, h("h2", {}, "Mediciones por día, semana, mes o año"), serie, graf, tablaSerie));

  if (usuario.permisos.includes("analizar")) {
    const fechas = h("div", { class: "filtros", style: "display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end" });
    const agregar = (valor) => {
      if (fechas.querySelectorAll("input").length >= 5) return;
      fechas.append(campo(`Fecha ${fechas.querySelectorAll("input").length + 1}`, h("input", { type: "date", "data-fecha": true, value: valor })));
    };
    agregar(antes(7)); agregar(ultima);
    const g2 = h("div", { class: "grafica" }), resultado = h("div", {});
    const comparar = formulario({}, async (d) => {
      const elegidas = [...fechas.querySelectorAll("input")].map((i) => i.value).filter(Boolean);
      const r = await api.get("/analisis/comparar", { contaminante: d.contaminante, agrupacion: d.agrupacion, fechas: elegidas });
      grafica(g2, r.periodos.map((p, i) => ({ type: "bar", name: p.periodo, x: r.estaciones.map((e) => limpio(e.estacion)),
        y: r.estaciones.map((e) => e.promedios[i]), marker: { color: SERIES[i] } })),
      { barmode: "group", bargap: 0.25, bargroupgap: 0.08, yaxis: { title: { text: "Promedio (µg/m³)" } } });
      resultado.replaceChildren(h("h3", {}, "Resumen general"), tabla([{ t: "Periodo", v: (p) => p.periodo },
        { t: "Promedio", v: (p) => num(p.promedio, 2), num: true }, { t: "Máximo", v: (p) => num(p.maximo, 2), num: true },
        { t: "Mínimo", v: (p) => num(p.minimo, 2), num: true }, { t: "Registros", v: (p) => p.n, num: true }], r.periodos),
      h("h3", {}, "Por estación (cambio entre el primer y el último periodo)"), tabla([{ t: "Estación", v: (e) => e.estacion },
        ...r.periodos.map((p, i) => ({ t: p.periodo, v: (e) => num(e.promedios[i], 2), num: true })),
        { t: "Cambio", v: (e) => (e.cambio === null ? "—" : `${e.cambio > 0 ? "▲ +" : e.cambio < 0 ? "▼ " : ""}${num(e.cambio, 2)}`), num: true },
        { t: "%", v: (e) => (e.cambio_porcentual === null ? "—" : `${e.cambio_porcentual > 0 ? "+" : ""}${num(e.cambio_porcentual)} %`), num: true }],
      r.estaciones, "Sin mediciones en las fechas elegidas."));
    },
    h("div", { class: "filtros", style: "display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px" },
      campo("Contaminante", selector("contaminante", opciones, "PM2.5")), campo("Comparar", selector("agrupacion", grupos, "dia"))),
    fechas,
    h("div", { class: "acciones", style: "margin-top:10px" }, h("button", { type: "button", class: "secundario", onclick: () => agregar("") }, "+ Otra fecha"),
      h("button", { type: "submit" }, "Comparar")));
    el.append(h("div", { class: "tarjeta" }, h("h2", {}, "Comparación entre fechas"),
      h("p", { class: "subtitulo" }, "Elige de 2 a 5 fechas. Con semana, mes o año se compara el periodo que contiene cada fecha."), comparar, g2, resultado));
    intentar(() => comparar.requestSubmit());
  }
  serie.requestSubmit();
}
