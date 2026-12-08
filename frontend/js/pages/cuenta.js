import { api, guardarToken } from "../api.js";
import { avisar, campo, entrada, formulario, h } from "../ui.js";

export default async function cuenta(el, u) {
  el.append(h("div", { class: "tarjeta" }, h("h2", {}, u.nombre), h("p", {}, `Usuario: ${u.usuario} · Rol: ${u.rol_nombre}`)),
    h("div", { class: "tarjeta" }, h("h2", {}, "Cambiar contraseña"), formulario({ class: "formulario" }, async (d, f) => {
      if (d.nueva !== d.repetir) throw new Error("Las contraseñas nuevas no coinciden");
      const r = await api.post("/auth/password", { actual: d.actual, nueva: d.nueva });
      guardarToken(r.token); f.reset(); avisar(r.mensaje);
    },
    campo("Contraseña actual", entrada("actual", { type: "password", required: true, autocomplete: "current-password" })),
    campo("Nueva contraseña", entrada("nueva", { type: "password", required: true, minlength: 8, autocomplete: "new-password" })),
    campo("Repite la nueva", entrada("repetir", { type: "password", required: true, autocomplete: "new-password" })),
    h("button", { type: "submit" }, "Cambiar contraseña"))));
}
