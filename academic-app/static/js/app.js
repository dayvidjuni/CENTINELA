/* Portal Académico — lógica de la interfaz (JavaScript sin dependencias externas).
   Seguridad: todo dato del servidor se inserta con textContent (nunca innerHTML). */
"use strict";

const $ = (sel) => document.querySelector(sel);

/** Crea un elemento: h("div", {class: "x"}, "texto", hijo, ...) */
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") for (const [p, val] of Object.entries(v)) el.style.setProperty(p, val);
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

async function api(path, options = {}) {
  const opts = { credentials: "same-origin", headers: { "Accept": "application/json" }, ...options };
  if (opts.method && opts.method !== "GET") {
    opts.headers["X-Requested-With"] = "portal";
    if (opts.body) opts.headers["Content-Type"] = "application/json";
  }
  let res;
  try { res = await fetch(path, opts); }
  catch { throw new ApiError(0, "No se pudo contactar con el servidor"); }
  let data = {};
  try { data = await res.json(); } catch { /* respuesta vacía */ }
  if (!res.ok) throw new ApiError(res.status, data.error || `Error ${res.status}`);
  return data;
}

const nota = (v) => (v === null || v === undefined ? "—" : v.toFixed(1));
const claseNota = (v) => (v === null || v === undefined ? "pendiente" : v >= 10.5 ? "nota-aprobada" : "nota-desaprobada");
const fecha = (iso) => new Date(iso + (iso.length === 10 ? "T12:00:00" : "")).toLocaleDateString("es-PE", { day: "2-digit", month: "short", year: "numeric" });

/* ----------------------------------------------------- estado del servicio */
async function comprobarServicio() {
  let ok = false, texto = "Servicio no disponible";
  try {
    const r = await fetch("/api/health", { cache: "no-store" });
    const d = await r.json();
    ok = r.ok && d.status === "ok";
    texto = ok ? `Servicio disponible · BD ${d.latencia_db_ms} ms` : "Servicio degradado";
  } catch { /* sin respuesta: no disponible */ }
  document.querySelectorAll("[data-estado-servicio]").forEach((el) => {
    el.classList.toggle("ok", ok);
    el.classList.toggle("mal", !ok);
    el.querySelector(".texto").textContent = texto;
  });
}

/* ------------------------------------------------------------------ vistas */
const TITULOS = { inicio: "Inicio", cursos: "Mis cursos", calificaciones: "Calificaciones", horario: "Horario", perfil: "Mi perfil" };

const VISTAS = {
  async inicio() {
    const d = await api("/api/dashboard");
    const kpi = (valor, etiqueta) => h("div", { class: "tarjeta" }, h("div", { class: "valor" }, valor), h("div", { class: "etiqueta" }, etiqueta));
    const prox = d.proxima_clase;
    return [
      h("p", { class: "ayuda" }, `Hola, ${d.nombre}. Este es el resumen de tu periodo ${d.periodo}.`),
      h("div", { class: "rejilla kpi" },
        kpi(d.cursos, "Cursos matriculados"),
        kpi(d.creditos, "Créditos del periodo"),
        kpi(nota(d.promedio_ponderado), "Promedio ponderado parcial"),
        kpi(prox ? prox.dia_nombre : "—", prox ? `Próxima clase · ${prox.inicio}` : "Sin clases programadas")),
      h("div", { class: "dos-columnas" },
        h("section", { class: "tarjeta" }, h("h2", {}, "Calificaciones recientes"),
          d.notas_recientes.length
            ? h("ul", { class: "lista-simple" }, d.notas_recientes.map((n) =>
                h("li", {}, h("span", {}, h("strong", {}, n.curso), h("br"), `${n.evaluacion} · ${fecha(n.fecha)}`),
                  h("span", { class: claseNota(n.nota) }, nota(n.nota)))))
            : h("p", { class: "pendiente" }, "Aún no hay calificaciones.")),
        h("section", { class: "tarjeta" }, h("h2", {}, "Próxima clase"),
          prox ? h("div", { class: "bloque", style: { "--color": prox.color } },
                   h("strong", {}, prox.curso), h("span", { class: "hora" }, `${prox.dia_nombre} ${prox.inicio}–${prox.fin}`),
                   h("div", {}, `${prox.tipo} · ${prox.aula}`))
               : h("p", { class: "pendiente" }, "No hay clases programadas."),
          h("p", { class: "ayuda" }, h("a", { href: "#/horario" }, "Ver horario completo →")))),
    ];
  },

  async cursos() {
    const d = await api("/api/courses");
    return h("div", { class: "rejilla cursos" }, d.cursos.map((c) =>
      h("article", { class: "tarjeta curso", style: { "--color": c.color } },
        h("span", { class: "codigo" }, `${c.codigo} · SECCIÓN ${c.seccion}`),
        h("h3", {}, c.nombre),
        h("span", { class: "docente" }, c.docente),
        h("p", { class: "desc" }, c.descripcion),
        h("ul", {}, c.sesiones.map((s) => h("li", {}, s))),
        h("div", { class: "etiquetas" },
          h("span", { class: "etiqueta-c" }, `${c.creditos} créditos`),
          h("span", { class: "etiqueta-c ocre" }, `Promedio ${nota(c.promedio)}`),
          h("span", { class: "etiqueta-c" }, c.estado)))));
  },

  async calificaciones() {
    const d = await api("/api/grades");
    return [
      h("p", { class: "ayuda" }, `Escala vigesimal ${d.escala}. El promedio considera solo las evaluaciones ya calificadas.`),
      d.cursos.map((c) => h("section", { class: "tarjeta curso-notas", style: { "--color": c.color } },
        h("header", {}, h("h2", {}, `${c.codigo} · ${c.nombre}`),
          h("span", {}, "Promedio: ", h("strong", { class: claseNota(c.promedio) }, nota(c.promedio)), ` · avance ${c.avance}%`)),
        h("div", { class: "barra", "aria-hidden": "true" }, h("span", { style: { width: `${c.avance}%` } })),
        h("div", { class: "tabla-env" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Evaluación"), h("th", {}, "Fecha"), h("th", { class: "num" }, "Peso"), h("th", { class: "num" }, "Nota"))),
          h("tbody", {}, c.evaluaciones.map((e) => h("tr", {},
            h("td", {}, e.evaluacion),
            h("td", {}, e.fecha ? fecha(e.fecha) : h("span", { class: "pendiente" }, "Pendiente")),
            h("td", { class: "num" }, `${e.peso}%`),
            h("td", { class: `num ${claseNota(e.nota)}` }, nota(e.nota)))),
            h("tr", { class: "total" }, h("td", { colspan: "3" }, "Promedio ponderado parcial"),
              h("td", { class: `num ${claseNota(c.promedio)}` }, nota(c.promedio)))))))),
    ];
  },

  async horario() {
    const d = await api("/api/schedule");
    return h("div", { class: "horario" }, Object.entries(d.dias).map(([num, nombre]) =>
      h("section", { class: "dia" }, h("h3", {}, nombre),
        d.sesiones.filter((s) => String(s.dia) === num).map((s) =>
          h("div", { class: "bloque", style: { "--color": s.color } },
            h("span", { class: "hora" }, `${s.inicio}–${s.fin}`),
            h("strong", {}, s.curso),
            h("div", {}, `${s.tipo} · ${s.aula}`))))));
  },

  async perfil() {
    const d = await api("/api/me");
    const e = d.estudiante;
    const fila = (k, v) => [h("dt", {}, k), h("dd", {}, v)];
    return h("section", { class: "tarjeta perfil" }, h("h2", {}, `${e.nombres} ${e.apellidos}`),
      h("dl", {},
        fila("Código de estudiante", e.codigo), fila("Usuario", d.usuario),
        fila("Correo institucional", e.correo), fila("Programa", e.programa),
        fila("Ciclo", e.ciclo), fila("Año de ingreso", e.anio_ingreso),
        fila("Asesor académico", e.asesor),
        fila("Último acceso", d.ultimo_acceso ? new Date(d.ultimo_acceso).toLocaleString("es-PE") : "—")));
  },
};

/* ---------------------------------------------------------- navegación */
async function mostrarRuta() {
  if ($("#vista-app").hidden) return;   // sin sesión no se navega
  const ruta = (location.hash.replace(/^#\//, "") || "inicio");
  const nombre = VISTAS[ruta] ? ruta : "inicio";
  document.querySelectorAll(".lateral nav a").forEach((a) => a.classList.toggle("activa", a.dataset.ruta === nombre));
  $("#cab-titulo").textContent = TITULOS[nombre];
  const cont = $("#contenido");
  cont.replaceChildren(h("p", { class: "cargando" }, "Cargando…"));
  try {
    const vista = await VISTAS[nombre]();
    cont.replaceChildren(...[vista].flat(2));
    cont.focus();
  } catch (err) {
    if (err.status === 401) return mostrarLogin("Tu sesión ha finalizado. Inicia sesión de nuevo.");
    cont.replaceChildren(h("div", { class: "aviso" }, `No se pudo cargar la información: ${err.message}`));
  }
}

function mostrarLogin(mensaje, tipo = "error") {
  $("#vista-app").hidden = true;
  $("#vista-login").hidden = false;
  const err = $("#login-error");
  err.className = tipo === "info" ? "info" : "error";
  err.hidden = !mensaje;
  err.textContent = mensaje || "";
  $("#usuario").focus();
}

async function mostrarApp() {
  const me = await api("/api/me");
  $("#usuario-chip").textContent = `${me.estudiante.nombres.split(" ")[0]} ${me.estudiante.apellidos.split(" ")[0]} · ${me.estudiante.codigo}`;
  $("#vista-login").hidden = true;
  $("#vista-app").hidden = false;
  await mostrarRuta();
}

async function iniciar() {
  comprobarServicio();
  setInterval(comprobarServicio, 5000);   // 5 s: la demo de cuarentena se aprecia en vivo
  window.addEventListener("hashchange", mostrarRuta);

  $("#form-login").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const usuario = $("#usuario").value.trim().toLowerCase();
    const password = $("#password").value;
    if (!/^[a-z0-9._-]{3,50}$/.test(usuario) || !password) {
      return mostrarLogin("Revisa el usuario y la contraseña.");
    }
    const btn = $("#btn-login");
    btn.disabled = true;
    try {
      await api("/api/login", { method: "POST", body: JSON.stringify({ usuario, password }) });
      $("#password").value = "";
      if (!location.hash) location.hash = "#/inicio";
      await mostrarApp();
    } catch (err) {
      mostrarLogin(err.status === 401 || err.status === 422 ? "Usuario o contraseña incorrectos." : err.message);
    } finally { btn.disabled = false; }
  });

  $("#btn-logout").addEventListener("click", async () => {
    try { await api("/api/logout", { method: "POST" }); } catch { /* se cierra igualmente */ }
    // replaceState no dispara "hashchange": evita que la vista intente recargarse sin sesión
    history.replaceState(null, "", location.pathname);
    mostrarLogin("Sesión cerrada correctamente.", "info");
  });

  try { await mostrarApp(); } catch { mostrarLogin(); }
}

document.addEventListener("DOMContentLoaded", iniciar);
