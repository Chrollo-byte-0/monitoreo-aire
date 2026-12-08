// Pantalla común de captura: formulario, importación, filtros y tabla paginada.
import { api } from "../api.js";
import { avisar, campo, confirmar, descargarTexto, entrada, formulario, h, intentar, selector, tabla } from "../ui.js";
import { mostrarResultado } from "./geografia.js";

export const ahoraLocal = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); };

export function captura({ ruta, puedeRegistrar, estaciones, titulo, camposForm, prepararDatos, columnas, plantilla, filtrosExtra = [], alFiltrar }) {
  let editando = null, pagina = 1, filtros = {};
  const formCaja = h("div", {}), listaCaja = h("div", {});
  const opciones = estaciones.map((e) => [e.id, `${e.codigo} · ${e.nombre}${e.activa ? "" : " (desactivada)"}`]);

  function pintarForm() {
    if (!puedeRegistrar) return;
    const alta = formulario({ class: "formulario" }, async (d, f) => {
      const datos = prepararDatos({ ...d, estacion_id: Number(d.estacion_id) });
      editando ? await api.put(`${ruta}/${editando.id}`, datos) : await api.post(ruta, datos);
      avisar(editando ? "Registro corregido" : "Registro guardado");
      if (editando) { editando = null; pintarForm(); }
      await listar();
    },
    campo("Estación", selector("estacion_id", opciones, editando?.estacion_id)),
    campo("Fecha y hora", entrada("fecha_hora", { type: "datetime-local", required: true, value: editando ? editando.fecha_hora.slice(0, 16) : ahoraLocal() })),
    camposForm(editando),
    h("div", { class: "acciones" }, h("button", { type: "submit" }, editando ? "Guardar corrección" : "Registrar"),
      editando ? h("button", { type: "button", class: "secundario", onclick: () => { editando = null; pintarForm(); } }, "Cancelar") : null));
    const importar = formulario({ class: "formulario" }, async (d, f) => {
      const r = await api.subir(`${ruta}/importar`, d.archivo);
      mostrarResultado("Importación", `Se importaron ${r.importadas} registro(s).`, r);
      f.reset(); await listar();
    },
    campo("Archivo CSV o Excel", entrada("archivo", { type: "file", accept: ".csv,.xlsx", required: true })),
    h("div", { class: "acciones" }, h("button", { type: "submit" }, "Importar"),
      h("button", { type: "button", class: "secundario", onclick: () => descargarTexto(plantilla[0], plantilla[1]) }, "Plantilla CSV")));
    formCaja.replaceChildren(h("div", { class: "tarjeta" }, h("h2", {}, editando ? `Corregir ${titulo}` : `Registrar ${titulo}`), alta),
      h("div", { class: "tarjeta" }, h("h2", {}, "Importar desde archivo"), importar));
  }

  async function listar() {
    const r = await api.get(ruta, { ...filtros, pagina, tamano: 50 });
    const paginas = Math.max(1, Math.ceil(r.total / r.tamano));
    if (pagina > paginas) { pagina = paginas; return listar(); }
    const acciones = puedeRegistrar ? [{ t: "", v: (x) => h("div", { class: "acciones" },
      h("button", { class: "chico secundario", onclick: () => { editando = x; pintarForm(); formCaja.scrollIntoView(); } }, "Corregir"),
      h("button", { class: "chico peligro", onclick: async () => {
        if (await confirmar("¿Eliminar este registro?")) intentar(async () => { await api.borrar(`${ruta}/${x.id}`); await listar(); });
      } }, "Eliminar")) }] : [];
    const ir = (n) => () => { pagina = n; intentar(listar); };
    listaCaja.replaceChildren(tabla([...columnas, ...acciones], r.filas, "No hay registros con esos filtros."),
      h("div", { class: "acciones", style: "margin-top:10px;align-items:center" },
        h("button", { class: "chico secundario", disabled: pagina <= 1, onclick: ir(pagina - 1) }, "← Anterior"),
        h("span", {}, `Página ${pagina} de ${paginas} · ${r.total} registro(s)`),
        h("button", { class: "chico secundario", disabled: pagina >= paginas, onclick: ir(pagina + 1) }, "Siguiente →")));
    return undefined;
  }

  const buscar = formulario({ class: "filtros", style: "margin-bottom:12px" }, async (d) => {
    filtros = d; pagina = 1; await listar(); alFiltrar?.(d);
  },
  campo("Estación", selector("estacion_id", [["", "Todas"], ...opciones])), filtrosExtra,
  campo("Desde", entrada("desde", { type: "date" })), campo("Hasta", entrada("hasta", { type: "date" })),
  h("button", { type: "submit" }, "Consultar"));

  pintarForm();
  return { nodos: [formCaja, h("div", { class: "tarjeta" }, h("h2", {}, "Consultar registros"), buscar, listaCaja)], listar };
}
