import { api } from "../api.js";
import { campo, dia, entrada, formulario, h, selector } from "../ui.js";

export default async function reportes(el) {
  const [estaciones, contaminantes, zonas, panel] = await Promise.all([
    api.get("/estaciones"), api.get("/contaminantes"), api.get("/zonas"), api.get("/analisis/panel")]);
  const opciones = contaminantes.map((c) => [c.codigo, c.nombre]);
  const ultima = dia(panel.indicadores.find((i) => i.codigo === "PM2.5")?.ultima);
  const tarjeta = (titulo, texto, ruta, ...campos) => h("div", { class: "tarjeta" }, h("h2", {}, titulo), h("p", { class: "subtitulo" }, texto),
    formulario({ class: "formulario" }, async (d) => api.descargar(ruta, d),
      campos, campo("Desde", entrada("desde", { type: "date", value: ultima })), campo("Hasta", entrada("hasta", { type: "date", value: ultima })),
      campo("Formato", selector("formato", [["pdf", "PDF"], ["xlsx", "Excel"]])), h("button", { type: "submit" }, "Descargar")));
  el.append(h("p", { class: "subtitulo" }, "Deja las fechas vacías para incluir todo el historial."), h("div", { class: "rejilla" },
    tarjeta("Por contaminante", "Resumen por estación y detalle de mediciones.", "/reportes/contaminante",
      campo("Contaminante", selector("contaminante", opciones, "PM2.5"))),
    tarjeta("Por estación", "Contaminantes y meteorología de una estación.", "/reportes/estacion",
      campo("Estación", selector("estacion_id", estaciones.map((e) => [e.id, `${e.codigo} · ${e.nombre}`])))),
    tarjeta("Zonas de mayor concentración", "Áreas críticas estimadas por contaminante.", "/reportes/zonas-criticas",
      campo("Contaminante", selector("contaminante", opciones, "PM2.5")),
      campo("Zona", selector("zona_id", [["", "Área de las estaciones"], ...zonas.map((z) => [z.id, z.nombre])])),
      campo("Método", selector("metodo", [["idw", "IDW"], ["kriging", "Kriging ordinario"]])),
      campo("Crítico a partir de", selector("umbral", [[1, "Moderado"], [2, "Malo"], [3, "Muy malo"]])))));
}
