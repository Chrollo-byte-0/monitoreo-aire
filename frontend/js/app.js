import { api, cuandoExpire, guardarToken, hayToken } from "./api.js";
import { avisar, campo, entrada, formulario, h } from "./ui.js";
import panel from "./pages/panel.js";
import mapa from "./pages/mapa.js";
import terreno from "./pages/terreno.js";
import geografia from "./pages/geografia.js";
import estaciones from "./pages/estaciones.js";
import mediciones from "./pages/mediciones.js";
import meteorologia from "./pages/meteorologia.js";
import analisis from "./pages/analisis.js";
import reportes from "./pages/reportes.js";
import administracion from "./pages/administracion.js";
import cuenta from "./pages/cuenta.js";

const RUTAS = [
  ["panel", "Panel", "ver_mapas", panel],
  ["mapa", "Mapa de contaminación", "ver_mapas", mapa],
  ["terreno", "Terreno 3D", "ver_mapas", terreno],
  ["geografia", "Geografía", "gestionar_geografia", geografia],
  ["estaciones", "Estaciones", "ver_mapas", estaciones],
  ["mediciones", "Mediciones", "ver_datos", mediciones],
  ["meteorologia", "Meteorología", "ver_datos", meteorologia],
  ["analisis", "Análisis temporal", "ver_datos", analisis],
  ["reportes", "Reportes", "ver_reportes", reportes],
  ["administracion", "Administración", "administrar", administracion],
  ["cuenta", "Mi cuenta", null, cuenta],
];

const raiz = document.getElementById("app");
let usuario = null;
let limpiar = null;
let turno = 0;

function salirDePagina() { try { limpiar?.(); } catch { /* nada */ } limpiar = null; }

function pantallaAcceso() {
  salirDePagina();
  usuario = null;
  document.querySelectorAll(".velo").forEach((v) => v.remove());
  raiz.replaceChildren(h("div", { class: "acceso" }, formulario({}, async (d) => {
    const r = await api.post("/auth/login", d);
    guardarToken(r.token);
    usuario = r.usuario;
    location.hash = "#/panel";
    mostrar();
  },
  h("h1", {}, "AireMonitor"),
  h("p", { class: "subtitulo" }, "Sistema de monitoreo de contaminación del aire"),
  campo("Usuario", entrada("usuario", { required: true, autocomplete: "username" })),
  campo("Contraseña", entrada("password", { type: "password", required: true, autocomplete: "current-password" })),
  h("button", { type: "submit" }, "Iniciar sesión"))));
}

async function mostrar() {
  if (!usuario) return pantallaAcceso();
  const mias = RUTAS.filter(([, , permiso]) => !permiso || usuario.permisos.includes(permiso));
  const pedida = location.hash.replace("#/", "") || "panel";
  const [clave, titulo, , pagina] = mias.find(([c]) => c === pedida) || mias[0];
  salirDePagina();
  const mio = ++turno;
  const contenido = h("main", {});
  raiz.replaceChildren(h("div", { class: "marco" },
    h("nav", { class: "lateral" },
      h("div", { class: "logo" }, "AireMonitor"),
      mias.map(([c, t]) => h("a", { href: `#/${c}`, class: c === clave ? "activo" : null }, t)),
      h("div", { class: "usuario" }, h("strong", {}, usuario.nombre), h("div", {}, usuario.rol_nombre),
        h("button", { class: "secundario", onclick: async () => {
          try { await api.post("/auth/logout"); } catch { /* la sesión ya no existía */ }
          guardarToken(null);
          pantallaAcceso();
        } }, "Cerrar sesión"))),
    contenido));
  document.title = `${titulo} · AireMonitor`;
  contenido.append(h("h1", {}, titulo));
  try {
    const salida = await pagina(contenido, usuario);
    if (mio !== turno) salida?.(); else limpiar = salida || null;
  } catch (e) {
    if (mio === turno) avisar(e.message, true);
  }
}

cuandoExpire(() => { avisar("Tu sesión terminó. Vuelve a iniciar sesión.", true); pantallaAcceso(); });
window.addEventListener("hashchange", () => { document.querySelectorAll(".velo").forEach((v) => v.remove()); mostrar(); });

(async () => {
  if (hayToken()) { try { usuario = await api.get("/auth/yo"); } catch { guardarToken(null); } }
  mostrar();
})();
