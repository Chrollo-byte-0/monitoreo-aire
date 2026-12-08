import { api } from "../api.js";
import { campo, entrada, fecha, h, num, selector } from "../ui.js";
import { ahoraLocal, captura } from "./captura.js";

export default async function mediciones(el, usuario) {
  const [estaciones, contaminantes] = await Promise.all([api.get("/estaciones"), api.get("/contaminantes")]);
  const opciones = contaminantes.map((c) => [c.codigo, c.nombre]);
  const ayuda = h("p", { class: "subtitulo" }, "Los valores se validan contra el rango configurado de cada contaminante. Los gases admiten ppm y ppb (conversión a 25 °C y 1 atm).");
  const c = captura({
    ruta: "/mediciones", puedeRegistrar: usuario.permisos.includes("registrar_datos"), estaciones, titulo: "medición",
    camposForm: (x) => [
      campo("Contaminante", selector("contaminante", opciones, x?.contaminante ?? "PM2.5")),
      campo("Concentración", entrada("valor", { required: true, inputmode: "decimal", value: x?.valor ?? "" })),
      campo("Unidad", selector("unidad", ["µg/m³", "mg/m³", "ppm", "ppb"].map((u) => [u, u]), x?.unidad ?? "µg/m³"))],
    prepararDatos: (d) => d,
    filtrosExtra: [campo("Contaminante", selector("contaminante", [["", "Todos"], ...opciones]))],
    columnas: [{ t: "Fecha y hora", v: (m) => fecha(m.fecha_hora) }, { t: "Estación", v: (m) => m.estacion },
      { t: "Contaminante", v: (m) => m.contaminante }, { t: "Valor", v: (m) => `${num(m.valor, 4)} ${m.unidad}`, num: true },
      { t: "µg/m³", v: (m) => num(m.valor_ugm3, 2), num: true },
      { t: "Registró", v: (m) => m.registrado_por + (m.modificado_en ? " (corregido)" : "") }],
    plantilla: ["plantilla_mediciones.csv", `estacion,contaminante,fecha_hora,valor,unidad\nEST-01,PM2.5,${ahoraLocal().replace("T", " ")},18.5,µg/m³\n`],
  });
  el.append(ayuda, ...c.nodos);
  await c.listar();
}
