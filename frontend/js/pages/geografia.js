import { api } from "../api.js";
import { avisar, campo, confirmar, descargarTexto, entrada, fecha, formulario, globo, h, intentar, mapaBase, num, selector, tabla, ventana } from "../ui.js";

export function mostrarResultado(titulo, resumen, r) {
  ventana(titulo, h("div", {}, h("p", {}, resumen),
    r.total_errores ? [h("p", {}, `${r.total_errores} registro(s) no se importaron:`),
      h("ul", { class: "errores" }, r.errores.map((e) => h("li", {}, e)))] : h("p", {}, "Sin errores.")));
}

export default async function geografia(el) {
  let zonas = [], puntos = [], modelos = [], pestana = "puntos", editando = null, dibujo = null;
  const caja = h("div", { class: "mapa bajo" });
  const barra = h("div", { class: "pestanas", style: "margin-top:12px" });
  const cuerpo = h("div", {});
  el.append(h("p", { class: "subtitulo" }, "Coordenadas, elevaciones, zonas de estudio y modelos de elevación. Haz clic en el mapa para tomar coordenadas."), caja, barra, cuerpo);
  const mapa = mapaBase(caja);
  const capas = L.layerGroup().addTo(mapa);
  const trazo = L.layerGroup().addTo(mapa);

  const campoLat = entrada("latitud", { type: "number", step: "any", min: -90, max: 90, required: true });
  const campoLon = entrada("longitud", { type: "number", step: "any", min: -180, max: 180, required: true });

  mapa.on("click", ({ latlng }) => {
    const p = [Number(latlng.lat.toFixed(6)), Number(latlng.lng.toFixed(6))];
    if (dibujo) { dibujo.vertices.push(p); pintarTrazo(); return; }
    if (pestana === "puntos") { campoLat.value = p[0]; campoLon.value = p[1]; }
  });

  function pintarTrazo() {
    trazo.clearLayers();
    if (!dibujo) return;
    dibujo.vertices.forEach((v) => L.circleMarker(v, { radius: 4, color: "#7a0010", interactive: false }).addTo(trazo));
    if (dibujo.vertices.length > 1) L.polygon(dibujo.vertices, { color: "#7a0010", dashArray: "6 4", interactive: false }).addTo(trazo);
    dibujo.contador.textContent = `${dibujo.vertices.length} vértice(s)`;
  }

  async function cargar(encuadrar) {
    [zonas, puntos, modelos] = await Promise.all([api.get("/zonas"), api.get("/puntos"), api.get("/dem")]);
    capas.clearLayers();
    const limites = [];
    for (const z of zonas) {
      L.polygon(z.poligono, { color: "#1c6e8c", weight: 2, fillOpacity: 0.06, interactive: false })
        .bindTooltip(h("span", {}, z.nombre), { sticky: true }).addTo(capas);
      limites.push(...z.poligono);
    }
    for (const p of puntos) {
      L.circleMarker([p.latitud, p.longitud], { radius: 4, color: "#17586f", fillOpacity: 0.8, bubblingMouseEvents: false })
        .bindPopup(globo(h("strong", {}, p.nombre || "Punto"), h("div", {}, `${p.latitud}, ${p.longitud}`),
          h("div", {}, p.elevacion === null ? "Sin elevación" : `${p.elevacion} m.s.n.m.`))).addTo(capas);
      limites.push([p.latitud, p.longitud]);
    }
    if (encuadrar && limites.length) mapa.fitBounds(limites, { padding: [20, 20] });
    pintar();
  }

  const quitar = (texto, ruta) => async (ev) => {
    const boton = ev.currentTarget;
    if (await confirmar(texto)) intentar(async () => { await api.borrar(ruta); await cargar(); }, boton);
  };
  const opcionesZona = () => [["", "Sin zona"], ...zonas.map((z) => [z.id, z.nombre])];

  function vistaPuntos() {
    const p = editando || {};
    campoLat.value = p.latitud ?? ""; campoLon.value = p.longitud ?? "";
    const alta = formulario({ class: "formulario" }, async (d) => {
      const datos = { nombre: d.nombre, latitud: Number(d.latitud), longitud: Number(d.longitud),
        elevacion: d.elevacion === "" ? null : Number(d.elevacion), zona_id: d.zona_id ? Number(d.zona_id) : null };
      editando ? await api.put(`/puntos/${editando.id}`, datos) : await api.post("/puntos", datos);
      avisar("Punto guardado"); editando = null; await cargar();
    },
    campo("Nombre", entrada("nombre", { maxlength: 120, value: p.nombre ?? "" })), campo("Latitud", campoLat), campo("Longitud", campoLon),
    campo("Elevación (m.s.n.m.)", entrada("elevacion", { type: "number", step: "any", min: -500, max: 9000, value: p.elevacion ?? "" })),
    campo("Zona", selector("zona_id", opcionesZona(), p.zona_id ?? "")),
    h("div", { class: "acciones" }, h("button", { type: "submit" }, editando ? "Guardar cambios" : "Registrar punto"),
      editando ? h("button", { type: "button", class: "secundario", onclick: () => { editando = null; pintar(); } }, "Cancelar") : null));
    const importar = formulario({ class: "formulario" }, async (d, f) => {
      const r = await api.subir("/puntos/importar", d.archivo, { zona_id: d.zona_id });
      mostrarResultado("Importación", `Se importaron ${r.puntos} punto(s) y ${r.zonas} zona(s).`, r);
      f.reset(); await cargar(true);
    },
    campo("Archivo CSV, Excel, GeoJSON o KML", entrada("archivo", { type: "file", accept: ".csv,.xlsx,.geojson,.json,.kml", required: true })),
    campo("Asignar a la zona", selector("zona_id", opcionesZona())),
    h("div", { class: "acciones" }, h("button", { type: "submit" }, "Importar"),
      h("button", { type: "button", class: "secundario", onclick: () => descargarTexto("plantilla_puntos.csv", "nombre,latitud,longitud,elevacion\nEjemplo,16.7530,-93.1160,520\n") }, "Plantilla CSV")));
    return [h("div", { class: "tarjeta" }, h("h2", {}, editando ? "Modificar punto" : "Registrar punto"), alta),
      h("div", { class: "tarjeta" }, h("h2", {}, "Importar coordenadas"), importar),
      h("div", { class: "tarjeta" }, h("h2", {}, `Puntos registrados (${puntos.length})`), tabla([
        { t: "Nombre", v: (x) => x.nombre || "—" }, { t: "Latitud", v: (x) => x.latitud, num: true },
        { t: "Longitud", v: (x) => x.longitud, num: true }, { t: "Elevación", v: (x) => num(x.elevacion), num: true },
        { t: "Zona", v: (x) => zonas.find((z) => z.id === x.zona_id)?.nombre || "—" }, { t: "Origen", v: (x) => x.origen },
        { t: "", v: (x) => h("div", { class: "acciones" },
          h("button", { class: "chico secundario", onclick: () => { editando = x; pintar(); cuerpo.scrollIntoView(); } }, "Editar"),
          h("button", { class: "chico peligro", onclick: quitar(`¿Eliminar el punto "${x.nombre}"?`, `/puntos/${x.id}`) }, "Eliminar")) },
      ], puntos))];
  }

  function vistaZonas() {
    const z = editando || {};
    const contador = h("span", {}, "");
    const vertices = h("textarea", { name: "vertices", rows: 4, placeholder: "16.78, -93.15\n16.78, -93.08\n16.72, -93.10" });
    vertices.value = (z.poligono || []).map((v) => v.join(", ")).join("\n");
    const botonDibujo = h("button", { type: "button", class: "secundario", onclick: () => {
      if (!dibujo) {
        dibujo = { vertices: [], contador };
        botonDibujo.textContent = "Terminar dibujo";
        mapa.doubleClickZoom.disable();
        avisar("Haz clic en el mapa en cada vértice y pulsa «Terminar dibujo».");
        caja.scrollIntoView({ behavior: "smooth" });
      } else {
        vertices.value = dibujo.vertices.map((v) => v.join(", ")).join("\n");
        dibujo = null; trazo.clearLayers(); mapa.doubleClickZoom.enable();
        botonDibujo.textContent = "Dibujar en el mapa";
      }
    } }, "Dibujar en el mapa");
    const alta = formulario({ class: "formulario" }, async (d) => {
      const poligono = d.vertices.split("\n").map((l) => l.split(/[,\s;]+/).filter(Boolean).map(Number)).filter((v) => v.length);
      if (dibujo) throw new Error("Pulsa «Terminar dibujo» antes de guardar");
      if (poligono.some((v) => v.length !== 2 || v.some(Number.isNaN))) throw new Error("Escribe un vértice por línea: latitud, longitud");
      const datos = { nombre: d.nombre, descripcion: d.descripcion, poligono };
      editando ? await api.put(`/zonas/${editando.id}`, datos) : await api.post("/zonas", datos);
      avisar("Zona guardada"); editando = null; await cargar(true);
    },
    campo("Nombre de la zona", entrada("nombre", { required: true, maxlength: 120, value: z.nombre ?? "" })),
    campo("Descripción", entrada("descripcion", { maxlength: 500, value: z.descripcion ?? "" })),
    h("label", { class: "campo ancho" }, "Vértices (latitud, longitud; uno por línea)", vertices),
    h("div", { class: "acciones ancho" }, botonDibujo, contador, h("button", { type: "submit" }, editando ? "Guardar cambios" : "Guardar zona"),
      editando ? h("button", { type: "button", class: "secundario", onclick: () => { editando = null; pintar(); } }, "Cancelar") : null));
    return [h("div", { class: "tarjeta" }, h("h2", {}, editando ? "Modificar zona" : "Delimitar zona de estudio"), alta),
      h("div", { class: "tarjeta" }, h("h2", {}, "Zonas de estudio"), tabla([
        { t: "Nombre", v: (x) => x.nombre }, { t: "Descripción", v: (x) => x.descripcion || "—" },
        { t: "Área km²", v: (x) => num(x.area_km2, 2), num: true }, { t: "Vértices", v: (x) => x.poligono.length, num: true },
        { t: "", v: (x) => h("div", { class: "acciones" },
          h("button", { class: "chico secundario", onclick: () => mapa.fitBounds(x.poligono) }, "Ver"),
          h("button", { class: "chico secundario", onclick: () => { editando = x; pintar(); } }, "Editar"),
          h("button", { class: "chico peligro", onclick: quitar(`¿Eliminar la zona "${x.nombre}"? Sus puntos se conservan.`, `/zonas/${x.id}`) }, "Eliminar")) },
      ], zonas))];
  }

  function vistaModelos() {
    const subir = formulario({ class: "formulario" }, async (d, f) => {
      await api.subir("/dem", d.archivo, { nombre: d.nombre });
      avisar("Modelo de elevación importado y procesado"); f.reset(); await cargar();
    },
    campo("Nombre", entrada("nombre", { maxlength: 120 })),
    campo("Archivo (.asc, .tif, .hgt o .csv)", entrada("archivo", { type: "file", accept: ".asc,.tif,.tiff,.hgt,.csv,.xyz,.xlsx", required: true })),
    h("button", { type: "submit" }, "Importar y procesar"));
    return [h("div", { class: "tarjeta" }, h("h2", {}, "Importar modelo digital de elevación (DEM)"),
      h("p", { class: "subtitulo" }, "Coordenadas geográficas WGS84. Al importar se rellenan celdas sin dato y se remuestrea a un máximo de 200 × 200."), subir),
    h("div", { class: "tarjeta" }, h("h2", {}, "Modelos disponibles"), tabla([
      { t: "Nombre", v: (m) => m.nombre }, { t: "Formato", v: (m) => m.formato }, { t: "Celdas", v: (m) => `${m.filas} × ${m.columnas}` },
      { t: "Latitud", v: (m) => `${m.lat_min.toFixed(3)} a ${m.lat_max.toFixed(3)}` },
      { t: "Longitud", v: (m) => `${m.lon_min.toFixed(3)} a ${m.lon_max.toFixed(3)}` }, { t: "Importado", v: (m) => fecha(m.creado_en) },
      { t: "", v: (m) => h("button", { class: "chico peligro", onclick: quitar(`¿Eliminar el modelo "${m.nombre}"?`, `/dem/${m.id}`) }, "Eliminar") },
    ], modelos))];
  }

  const VISTAS = { puntos: ["Puntos y elevaciones", vistaPuntos], zonas: ["Zonas (polígonos)", vistaZonas], modelos: ["Modelos de elevación", vistaModelos] };
  function pintar() {
    dibujo = null; trazo.clearLayers(); mapa.doubleClickZoom.enable();
    barra.replaceChildren(...Object.entries(VISTAS).map(([k, [t]]) => h("button", {
      class: k === pestana ? "activa" : null, onclick: () => { pestana = k; editando = null; pintar(); } }, t)));
    cuerpo.replaceChildren(...VISTAS[pestana][1]());
  }
  await cargar(true);
  return () => mapa.remove();
}
