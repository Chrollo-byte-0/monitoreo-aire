import { api } from "../api.js";
import { SERIES, campo, entrada, fecha, formulario, grafica, h, limpio, num, selector } from "../ui.js";
import { ahoraLocal, captura } from "./captura.js";

export default async function meteorologia(el, usuario) {
  const [estaciones, contaminantes] = await Promise.all([api.get("/estaciones"), api.get("/contaminantes")]);
  const temp = h("div", { class: "grafica" }), viento = h("div", { class: "grafica" });
  const historia = h("div", { class: "rejilla" },
    h("div", { class: "tarjeta" }, h("h2", {}, "Historial de temperatura"), temp),
    h("div", { class: "tarjeta" }, h("h2", {}, "Historial de velocidad del viento"), viento));

  async function graficar(f) {
    const r = await api.get("/meteorologia", { ...f, estacion_id: f.estacion_id || estaciones[0]?.id, tamano: 500 });
    const d = r.filas.slice().reverse();
    const nombre = d[0]?.estacion ?? "";
    const linea = (el, campoDato, unidad, color) => grafica(el, [{ type: "scatter", mode: "lines", x: d.map((x) => x.fecha_hora), y: d.map((x) => x[campoDato]),
      line: { color, width: 2 }, name: nombre }], { yaxis: { title: { text: `${unidad} · ${limpio(nombre)}` } }, hovermode: "x unified" });
    linea(temp, "temperatura", "°C", SERIES[1]);
    linea(viento, "viento_velocidad", "m/s", SERIES[0]);
  }

  const c = captura({
    ruta: "/meteorologia", puedeRegistrar: usuario.permisos.includes("registrar_datos"), estaciones, titulo: "observación meteorológica",
    camposForm: (x) => [
      campo("Temperatura (°C)", entrada("temperatura", { inputmode: "decimal", value: x?.temperatura ?? "" })),
      campo("Velocidad del viento", entrada("viento_velocidad", { inputmode: "decimal", value: x?.viento_velocidad ?? "" })),
      campo("Unidad de velocidad", selector("viento_unidad", [["m/s", "m/s"], ["km/h", "km/h"]], "m/s")),
      campo("Dirección (grados o N, NE, SO…)", entrada("viento_direccion", { value: x?.viento_direccion ?? "" }))],
    prepararDatos: (d) => d,
    columnas: [{ t: "Fecha y hora", v: (m) => fecha(m.fecha_hora) }, { t: "Estación", v: (m) => m.estacion },
      { t: "Temperatura °C", v: (m) => num(m.temperatura), num: true }, { t: "Viento m/s", v: (m) => num(m.viento_velocidad, 2), num: true },
      { t: "Dirección", v: (m) => (m.viento_direccion === null ? "—" : `${num(m.viento_direccion, 0)}° ${m.viento_cardinal}`) },
      { t: "Registró", v: (m) => m.registrado_por }],
    plantilla: ["plantilla_meteorologia.csv", `estacion,fecha_hora,temperatura,viento_velocidad,viento_unidad,viento_direccion\nEST-01,${ahoraLocal().replace("T", " ")},27.5,10,km/h,NE\n`],
    alFiltrar: (f) => graficar(f),
  });
  el.append(...c.nodos, historia);

  if (usuario.permisos.includes("analizar")) {
    const graf = h("div", { class: "grafica" }), texto = h("p", {});
    const form = formulario({ class: "filtros" }, async (d) => {
      const r = await api.get("/analisis/correlacion", d);
      const NOMBRES = { temperatura: "Temperatura (°C)", viento_velocidad: "Velocidad del viento (m/s)", viento_direccion: "Dirección del viento (°)" };
      texto.textContent = `${r.n} pares (misma estación y hora). ` + (r.r === null
        ? (d.variable === "viento_direccion" ? "La dirección es un ángulo, por eso solo se muestra la dispersión." : "No hay datos suficientes para calcular la correlación.")
        : `Correlación de Pearson r = ${r.r.toFixed(3)}. Pendiente: ${num(r.recta.pendiente, 3)} µg/m³ por unidad. Correlación no implica causa.`);
      const trazas = [{ type: "scatter", mode: "markers", name: "Observaciones", x: r.x, y: r.y, marker: { color: SERIES[0], size: 6, opacity: 0.45 } }];
      if (r.recta) {
        const ext = r.x.reduce(([a, b], v) => [Math.min(a, v), Math.max(b, v)], [Infinity, -Infinity]);
        trazas.push({ type: "scatter", mode: "lines", name: "Ajuste lineal", x: ext, y: ext.map((v) => r.recta.pendiente * v + r.recta.ordenada), line: { color: SERIES[1], width: 2 } });
      }
      grafica(graf, trazas, { xaxis: { title: { text: NOMBRES[d.variable] } }, yaxis: { title: { text: `${d.contaminante} (µg/m³)` } } });
    },
    campo("Contaminante", selector("contaminante", contaminantes.map((x) => [x.codigo, x.nombre]), "PM2.5")),
    campo("Variable meteorológica", selector("variable", [["viento_velocidad", "Velocidad del viento"], ["temperatura", "Temperatura"], ["viento_direccion", "Dirección del viento"]])),
    campo("Estación", selector("estacion_id", [["", "Todas"], ...estaciones.map((e) => [e.id, e.codigo])])),
    h("button", { type: "submit" }, "Relacionar"));
    el.append(h("div", { class: "tarjeta" }, h("h2", {}, "Relación entre clima y contaminación"), form, texto, graf));
    form.requestSubmit();
  }
  await c.listar();
  if (estaciones.length) await graficar({});
}
