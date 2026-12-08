import { api } from "../api.js";
import { campo, casilla, chipNivel, dia, entrada, formulario, globo, h, intentar, leer, mapaBase, num, selector, tabla } from "../ui.js";

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

function colorDe(m, escala) {
  if (escala === "niveles") {
    return (v) => rgb(m.escala.niveles.find((n) => n.hasta === null || v < n.hasta).color);
  }
  const paradas = m.escala.continua.map(rgb);
  const { minimo, maximo } = m.escala;
  return (v) => {
    const t = Math.min(1, Math.max(0, (v - minimo) / (maximo - minimo || 1))) * (paradas.length - 1);
    const a = Math.min(Math.floor(t), paradas.length - 2);
    return paradas[a].map((c, i) => c + (paradas[a + 1][i] - c) * (t - a));
  };
}

function imagen(m, escala) {
  const lienzo = document.createElement("canvas");
  lienzo.width = m.columnas; lienzo.height = m.filas;
  const ctx = lienzo.getContext("2d");
  const datos = ctx.createImageData(m.columnas, m.filas);
  const color = colorDe(m, escala);
  m.valores.forEach((fila, f) => fila.forEach((v, c) => {
    if (v === null) return;
    const i = ((m.filas - 1 - f) * m.columnas + c) * 4;   // la fila 0 de los datos es el sur
    datos.data.set([...color(v), 255], i);
  }));
  ctx.putImageData(datos, 0, 0);
  return lienzo.toDataURL();
}

/** Contorno de un conjunto de celdas: lados que no comparten con otra celda del mismo grupo. */
function contorno(m, celdas) {
  const dentro = new Set(celdas.map(([f, c]) => `${f},${c}`));
  const dLat = (m.limites.lat_max - m.limites.lat_min) / m.filas;
  const dLon = (m.limites.lon_max - m.limites.lon_min) / m.columnas;
  const lineas = [];
  for (const [f, c] of celdas) {
    const s = m.limites.lat_min + f * dLat, o = m.limites.lon_min + c * dLon, n = s + dLat, e = o + dLon;
    if (!dentro.has(`${f - 1},${c}`)) lineas.push([[s, o], [s, e]]);
    if (!dentro.has(`${f + 1},${c}`)) lineas.push([[n, o], [n, e]]);
    if (!dentro.has(`${f},${c - 1}`)) lineas.push([[s, o], [n, o]]);
    if (!dentro.has(`${f},${c + 1}`)) lineas.push([[s, e], [n, e]]);
  }
  return lineas;
}

function flechas(m) {
  const g = m.calculo.gradientes, max = Math.max(...g.map((x) => x.magnitud), 1e-9);
  const largo = Math.max(m.limites.lat_max - m.limites.lat_min, m.limites.lon_max - m.limites.lon_min) / 16;
  return g.flatMap((p) => {
    if (p.magnitud < max * 0.03) return [];
    const k = largo * (0.25 + 0.75 * p.magnitud / max), ang = Math.atan2(p.dy, p.dx);
    const punta = [p.latitud + k * Math.sin(ang), p.longitud + k * Math.cos(ang)];
    const ala = (a) => [punta[0] - 0.35 * k * Math.sin(ang + a), punta[1] - 0.35 * k * Math.cos(ang + a)];
    return [[[p.latitud, p.longitud], punta], [ala(0.5), punta, ala(-0.5)]];
  });
}

export default async function mapaPagina(el, usuario) {
  const [contaminantes, zonas, panel] = await Promise.all([api.get("/contaminantes"), api.get("/zonas"), api.get("/analisis/panel")]);
  const ultima = dia(panel.indicadores.find((i) => i.codigo === "PM2.5")?.ultima);
  let datos = null, consulta = null;
  const caja = h("div", { class: "mapa" });
  const detalle = h("div", {});
  const analiza = usuario.permisos.includes("analizar");

  const form = formulario({ class: "filtros" }, generar,
    campo("Contaminante", selector("contaminante", contaminantes.map((c) => [c.codigo, c.nombre]), "PM2.5")),
    campo("Desde (fecha y hora)", entrada("desde", { type: "datetime-local", value: ultima ? `${ultima}T00:00` : "" })),
    campo("Hasta", entrada("hasta", { type: "datetime-local", value: ultima ? `${ultima}T23:59` : "" })),
    campo("Valor por estación", selector("agregacion", [["promedio", "Promedio"], ["maximo", "Máximo"], ["ultimo", "Último"]])),
    campo("Método", selector("metodo", [["idw", "IDW"], ["kriging", "Kriging ordinario"]])),
    campo("Potencia IDW", entrada("potencia", { type: "number", min: 0.5, max: 6, step: 0.5, value: 2 })),
    campo("Zona", selector("zona_id", [["", "Área de las estaciones"], ...zonas.map((z) => [z.id, z.nombre])], zonas[0]?.id ?? "")),
    campo("Zona crítica a partir de", selector("umbral", [[1, "Moderado"], [2, "Malo"], [3, "Muy malo"]])),
    campo("Escala de color", selector("escala", [["continua", "Concentración (continua)"], ["niveles", "Niveles por umbral"]])),
    campo("Opacidad de la estimación", entrada("opacidad", { type: "range", min: 0.2, max: 1, step: 0.05, value: 0.7 })),
    casilla("ver_estaciones", "Estaciones", true), casilla("ver_criticas", "Zonas críticas", true),
    casilla("ver_gradiente", "Vectores gradiente ∇C"),
    h("button", { type: "submit" }, "Generar mapa"));

  el.append(h("p", { class: "subtitulo" }, "Los círculos son mediciones reales; la superficie de color es una estimación por interpolación."),
    h("div", { class: "tarjeta" }, form), caja, detalle);

  const mapa = mapaBase(caja);
  const capas = L.layerGroup().addTo(mapa);
  const leyenda = L.control({ position: "topright" });
  leyenda.onAdd = () => h("div", { class: "leyenda" });
  leyenda.addTo(mapa);
  const lectura = L.control({ position: "bottomleft" });
  lectura.onAdd = () => h("div", { class: "leyenda" }, "Pasa el cursor sobre el mapa");
  lectura.addTo(mapa);
  mapa.on("mousemove", ({ latlng }) => {
    if (!datos) return;
    const l = datos.limites;
    const f = Math.floor((latlng.lat - l.lat_min) / (l.lat_max - l.lat_min) * datos.filas);
    const c = Math.floor((latlng.lng - l.lon_min) / (l.lon_max - l.lon_min) * datos.columnas);
    const v = datos.valores[f]?.[c];
    lectura.getContainer().textContent = v === undefined || v === null ? "Fuera del área estimada"
      : `Estimado: ${num(v)} µg/m³ (${latlng.lat.toFixed(4)}, ${latlng.lng.toFixed(4)})`;
  });

  async function generar(d) {
    const nuevaConsulta = { contaminante: d.contaminante, desde: d.desde, hasta: d.hasta, agregacion: d.agregacion,
      metodo: d.metodo, potencia: d.potencia, zona_id: d.zona_id, umbral: d.umbral };
    datos = await api.get("/mapas/interpolacion", nuevaConsulta);
    consulta = nuevaConsulta;
    dibujar(true);
    describir();
  }

  function dibujar(encuadrar) {
    if (!datos) return;
    const d = leer(form), m = datos, l = m.limites;
    const limites = [[l.lat_min, l.lon_min], [l.lat_max, l.lon_max]];
    capas.clearLayers();
    L.imageOverlay(imagen(m, d.escala), limites, { opacity: Number(d.opacidad) }).addTo(capas);
    if (m.poligono) L.polygon(m.poligono, { color: "#222", weight: 2, fill: false, interactive: false }).addTo(capas);
    if (d.ver_criticas) {
      for (const z of m.zonas_criticas.zonas) {
        L.polyline(contorno(m, z.celdas), { color: "#7a0010", weight: 2.5, interactive: false }).addTo(capas);
        L.marker(z.punto_maximo, { icon: L.divIcon({ className: "", html: "<div style='background:#7a0010;color:#fff;border-radius:50%;width:22px;height:22px;display:flex;align-items:center;justify-content:center;font:600 12px system-ui;border:2px solid #fff'>" + Number(z.numero) + "</div>", iconSize: [22, 22], iconAnchor: [11, 30] }) })
          .bindPopup(globo(h("strong", {}, `Zona crítica ${z.numero}`), h("div", {}, `Máximo estimado ${num(z.maximo)} µg/m³`),
            h("div", {}, `Área ${num(z.area_km2, 2)} km²`))).addTo(capas);
      }
    }
    if (d.ver_gradiente) L.polyline(flechas(m), { color: "#10222e", weight: 1.6, interactive: false }).addTo(capas);
    if (d.ver_estaciones) {
      for (const e of m.estaciones) {
        L.circleMarker([e.latitud, e.longitud], { radius: 7, color: "#fff", weight: 2, fillColor: "#111", fillOpacity: 1 })
          .bindTooltip(h("span", { class: "etiqueta-estacion" }, `${e.codigo}: ${num(e.valor)}`), { permanent: true, direction: "right", offset: [8, 0] })
          .bindPopup(globo(h("strong", {}, `${e.codigo} · ${e.nombre}`), h("div", {}, `Medido: ${num(e.valor)} µg/m³ (${e.n} registros)`),
            h("div", {}, `Máximo: ${num(e.maximo)} µg/m³`), chipNivel(e.nivel_nombre))).addTo(capas);
      }
    }
    const caja = leyenda.getContainer();
    caja.replaceChildren(...[h("strong", {}, `${m.contaminante} (µg/m³)`),
      ...(d.escala === "niveles"
        ? m.escala.niveles.map((n) => h("div", {}, chipNivel(n.nombre, n.color), ` ${n.hasta === null ? "≥ " + n.desde : n.desde + " – " + n.hasta}`))
        : [h("div", { class: "barra", style: `background:linear-gradient(90deg,${m.escala.continua.join(",")})` }),
          h("div", { class: "extremos" }, h("span", {}, num(m.escala.minimo)), h("span", {}, num(m.escala.maximo)))]),
      h("div", {}, "● Medición en estación"), h("div", {}, "Color: valor ESTIMADO"),
      d.ver_criticas ? h("div", { style: "color:#7a0010" }, `▭ Zona ≥ ${num(m.zonas_criticas.umbral)}`) : null].filter(Boolean));
    if (encuadrar) mapa.fitBounds(limites);
  }

  function tablaZonas(zonasLista, vacio) {
    return tabla([{ t: "#", v: (z) => z.numero },
      { t: "Máx. estimado", v: (z) => num(z.maximo), num: true }, { t: "Promedio", v: (z) => num(z.promedio), num: true },
      { t: "Área km²", v: (z) => num(z.area_km2, 2), num: true }, { t: "Nivel", v: (z) => chipNivel(z.nivel_nombre) },
      { t: "Estación cercana", v: (z) => `${z.estacion_cercana} (${num(z.distancia_km, 1)} km)` },
      { t: "", v: (z) => h("button", { class: "chico secundario", onclick: () => { mapa.setView(z.punto_maximo, 14); caja.scrollIntoView({ behavior: "smooth" }); } }, "Ver") }],
    zonasLista, vacio);
  }

  function describir() {
    const m = datos, s = m.estadisticas, c = m.calculo;
    const cifra = (t, v, nota) => h("div", { class: "indicador" }, h("div", { class: "etiqueta" }, t),
      h("div", { class: "cifra" }, v), nota ? h("div", { class: "detalle" }, nota) : null);
    const bajar = (formato) => h("button", { class: "secundario", onclick: (ev) => intentar(() => api.descargar("/mapas/exportar",
      { ...consulta, formato, escala: leer(form).escala }), ev.currentTarget) }, `Exportar mapa ${formato.toUpperCase()}`);
    const reporte = (formato, texto) => h("button", { class: "secundario", onclick: (ev) => intentar(() =>
      api.descargar("/reportes/zonas-criticas", { ...consulta, formato }), ev.currentTarget) }, texto);
    detalle.replaceChildren(...[
      h("div", { class: "aviso", style: "margin-top:12px" }, m.aviso),
      h("div", { class: "acciones", style: "margin-bottom:12px" }, analiza ? [bajar("png"), bajar("pdf")] : null,
        reporte("pdf", "Reporte de zonas PDF"), reporte("xlsx", "Reporte de zonas Excel")),
      h("div", { class: "indicadores" },
        cifra("Máximo estimado", num(s.maximo), "µg/m³"), cifra("Mínimo estimado", num(s.minimo), "µg/m³"),
        cifra("Promedio en el área", num(c.valor_promedio_integral, 2), "(1/A) ∬ C dA"),
        cifra("Área analizada", num(c.area_km2, 1), "km²"),
        cifra("Mayor |∇C|", num(c.gradiente_maximo, 2), "µg/m³ por km"),
        cifra("Error (validación cruzada)", num(s.rmse_validacion_cruzada, 2), "RMSE dejando una estación fuera")),
      m.variograma ? h("p", { class: "subtitulo" }, `Variograma ${m.variograma.modelo}: pepita ${num(m.variograma.pepita, 2)}, meseta ${num(m.variograma.meseta, 2)}, alcance ${num(m.variograma.alcance_km, 1)} km. Desviación de kriging media: ${num(s.desviacion_kriging_media, 2)} µg/m³.`) : null,
      h("div", { class: "tarjeta" }, h("h2", {}, `Zonas críticas (nivel ${m.zonas_criticas.nivel_minimo} o mayor)`),
        tablaZonas(m.zonas_criticas.zonas, "Ninguna celda supera el umbral en este periodo.")),
      h("div", { class: "tarjeta" }, h("h2", {}, "Zonas de mayor concentración (10 % más alto del área)"),
        tablaZonas(m.zonas_mayor_concentracion.zonas)),
      h("div", { class: "rejilla" },
        h("div", { class: "tarjeta" }, h("h2", {}, "Puntos críticos (máximos locales de C)"),
          tabla([{ t: "Latitud", v: (p) => p.latitud.toFixed(5), num: true }, { t: "Longitud", v: (p) => p.longitud.toFixed(5), num: true },
            { t: "µg/m³", v: (p) => num(p.valor), num: true }, { t: "Nivel", v: (p) => chipNivel(p.nivel_nombre) }],
          c.maximos_locales, "No hay máximos en el interior del área.")),
        h("div", { class: "tarjeta" }, h("h2", {}, "Valores medidos en estaciones"),
          tabla([{ t: "Estación", v: (e) => e.codigo }, { t: "µg/m³", v: (e) => num(e.valor), num: true },
            { t: "Registros", v: (e) => e.n, num: true }, { t: "Nivel", v: (e) => chipNivel(e.nivel_nombre) }], m.estaciones)))].filter(Boolean));
  }

  for (const nombre of ["escala", "opacidad", "ver_estaciones", "ver_criticas", "ver_gradiente"]) {
    form.elements[nombre].addEventListener("input", () => dibujar(false));
  }
  intentar(() => generar(leer(form)));
  return () => mapa.remove();
}
