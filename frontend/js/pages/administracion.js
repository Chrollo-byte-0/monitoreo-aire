import { api } from "../api.js";
import { avisar, campo, casilla, confirmar, entrada, formulario, h, intentar, selector, tabla, ventana } from "../ui.js";

export default async function administracion(el, yo) {
  const [roles, contaminantes] = await Promise.all([api.get("/roles"), api.get("/contaminantes")]);
  const opcionesRol = roles.map((r) => [r.rol, r.nombre]);
  const lista = h("div", {});
  const cargar = async () => {
    const usuarios = await api.get("/usuarios");
    lista.replaceChildren(tabla([{ t: "Usuario", v: (u) => u.usuario }, { t: "Nombre", v: (u) => u.nombre },
      { t: "Rol", v: (u) => u.rol_nombre }, { t: "Estado", v: (u) => (u.activo ? "● Activo" : "○ Desactivado") },
      { t: "", v: (u) => h("div", { class: "acciones" }, h("button", { class: "chico secundario", onclick: () => editar(u) }, "Editar"),
        u.id !== yo.id ? h("button", { class: "chico peligro", onclick: async () => {
          if (await confirmar(`¿Eliminar al usuario ${u.usuario}?`)) intentar(async () => { await api.borrar(`/usuarios/${u.id}`); await cargar(); });
        } }, "Eliminar") : null) }], usuarios));
  };
  function editar(u) {
    const cerrar = ventana(`Editar ${u.usuario}`, formulario({ class: "formulario" }, async (d) => {
      await api.put(`/usuarios/${u.id}`, { ...d, password: d.password || null });
      cerrar(); avisar("Usuario actualizado"); await cargar();
    },
    campo("Nombre", entrada("nombre", { required: true, value: u.nombre })), campo("Rol", selector("rol", opcionesRol, u.rol)),
    campo("Restablecer contraseña (opcional)", entrada("password", { type: "password", autocomplete: "new-password" })),
    casilla("activo", "Cuenta activa", u.activo), h("button", { type: "submit" }, "Guardar")));
  }
  const alta = formulario({ class: "formulario" }, async (d, f) => {
    await api.post("/usuarios", d); f.reset(); avisar("Usuario creado"); await cargar();
  },
  campo("Usuario", entrada("usuario", { required: true, minlength: 3, autocomplete: "off" })),
  campo("Nombre completo", entrada("nombre", { required: true, minlength: 2 })), campo("Rol", selector("rol", opcionesRol, "consulta")),
  campo("Contraseña (8+, letras y números)", entrada("password", { type: "password", required: true, minlength: 8, autocomplete: "new-password" })),
  h("button", { type: "submit" }, "Crear usuario"));

  const PERMISOS = { ver_mapas: "Ver mapas e indicadores", ver_reportes: "Descargar reportes", ver_datos: "Consultar datos",
    registrar_datos: "Registrar y corregir datos", gestionar_geografia: "Gestionar geografía", analizar: "Análisis comparativo y exportar mapas",
    gestionar_estaciones: "Gestionar estaciones", administrar: "Usuarios y configuración" };
  const matriz = tabla([{ t: "Permiso", v: ([, t]) => t }, ...roles.map((r) => ({ t: r.nombre, v: ([k]) => (r.permisos.includes(k) ? "✔" : "—") }))], Object.entries(PERMISOS));

  const NUMEROS = [["minimo", "Mínimo válido"], ["maximo", "Máximo válido"], ["umbral_moderado", "Moderado ≥"], ["umbral_malo", "Malo ≥"], ["umbral_muy_malo", "Muy malo ≥"]];
  const config = contaminantes.map((c) => formulario({ class: "formulario", style: "margin-bottom:12px" }, async (d) => {
    await api.put(`/contaminantes/${c.codigo}`, Object.fromEntries(Object.entries(d).map(([k, v]) => [k, Number(v)])));
    avisar(`Configuración de ${c.codigo} guardada`);
  }, h("strong", {}, c.nombre), NUMEROS.map(([k, t]) => campo(t, entrada(k, { type: "number", step: "any", required: true, value: c[k] }))),
  h("button", { type: "submit" }, "Guardar")));

  el.append(h("div", { class: "tarjeta" }, h("h2", {}, "Crear usuario"), alta),
    h("div", { class: "tarjeta" }, h("h2", {}, "Usuarios"), lista),
    h("div", { class: "tarjeta" }, h("h2", {}, "Roles y permisos"), matriz),
    h("div", { class: "tarjeta" }, h("h2", {}, "Rangos válidos y umbrales (µg/m³)"),
      h("div", { class: "aviso" }, "Los valores iniciales son de ejemplo. Ajústalos a la norma ambiental vigente antes de usarlos para decidir."), config));
  await cargar();
}
