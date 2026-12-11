/* Bitácora TI — cliente web (JS sin dependencias) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dash = v => (v === null || v === undefined || v === "") ? "—" : esc(v);
const isAdmin = window.ROL === "admin";
let META = {estados: [], tipos: [], campos: []};
let SUG = {};

const TIPOS_EQUIPO = ["Escritorio", "Portátil", "Todo en uno", "Servidor", "Estación de trabajo",
                      "Impresora", "Monitor", "Switch / Red", "Otro"];

// ───────────────────────────────────────────────────────────── utilidades
async function api(url, opt = {}) {
  const o = {headers: {"Content-Type": "application/json"}, ...opt};
  if (o.body && typeof o.body !== "string") o.body = JSON.stringify(o.body);
  let r;
  try { r = await fetch(url, o); } catch { throw new Error("No hay conexión con el servidor"); }
  if (r.status === 401) { location.href = "/login"; throw new Error("Sesión expirada"); }
  const j = await r.json().catch(() => ({ok: false, error: `Error ${r.status}`}));
  if (!j.ok) throw new Error(j.error || "Error inesperado");
  return j;
}
function toast(msg, error = false) {
  const d = document.createElement("div");
  d.textContent = msg; if (error) d.className = "e";
  $("#toast").appendChild(d); setTimeout(() => d.remove(), error ? 6000 : 3200);
}
const fail = e => toast(e.message || String(e), true);
function qs(obj) {
  const p = new URLSearchParams();
  Object.entries(obj).forEach(([k, v]) => { if (v !== "" && v != null) p.set(k, v); });
  return p.toString();
}
function fmtFecha(s) {
  if (!s) return "—";
  const [d, t] = s.split(" "); const [y, m, dd] = d.split("-");
  return `${dd}/${m}/${y}` + (t ? ` ${t.slice(0, 5)}` : "");
}
const estadoTag = e => `<span class="tag ${esc(e)}${e === "En mantenimiento" ? " mant" : ""}${e === "En bodega" ? " bodega" : ""}">${dash(e)}</span>`;
const options = (list, sel = "", vacio = null) =>
  (vacio !== null ? `<option value="">${esc(vacio)}</option>` : "") +
  list.map(v => `<option${v === sel ? " selected" : ""}>${esc(v)}</option>`).join("");
const datalist = (id, list) => `<datalist id="${id}">${(list || []).map(v => `<option value="${esc(v)}">`).join("")}</datalist>`;
function ahoraLocal() {
  const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}
function setTop(titulo, acciones = "") { $("#titulo").textContent = titulo; $("#acciones").innerHTML = acciones; }
async function cargarSugerencias() { try { SUG = (await api("/api/sugerencias")).data; } catch { SUG = {}; } }
function leerArchivoJSON() {
  return new Promise((res, rej) => {
    const inp = document.createElement("input"); inp.type = "file"; inp.accept = ".json,application/json";
    inp.onchange = () => {
      const f = inp.files[0]; if (!f) return;
      const rd = new FileReader();
      rd.onload = () => { try { res(JSON.parse(String(rd.result).replace(/^﻿/, ""))); } catch { rej(new Error("El archivo no es un JSON válido")); } };
      rd.readAsText(f, "utf-8");
    };
    inp.click();
  });
}

// ───────────────────────────────────────────────────────────── modal
function modal(html, size = "") {
  const m = $("#modal"); m.className = "modal " + size; m.innerHTML = html;
  $("#ov").classList.add("on");
  $$("[data-close]", m).forEach(b => b.onclick = cerrar);
  const first = $("input:not([type=hidden]),select,textarea", m); if (first) first.focus();
  return m;
}
function cerrar() { $("#ov").classList.remove("on"); $("#modal").innerHTML = ""; }
$("#ov").addEventListener("mousedown", e => { if (e.target.id === "ov") cerrar(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") cerrar(); });
function datosForm(form) {
  const o = {}; new FormData(form).forEach((v, k) => o[k] = typeof v === "string" ? v.trim() : v); return o;
}

// ───────────────────────────────────────────────────────────── router
const RUTAS = {panel: vPanel, activos: vActivos, activo: vActivo, bitacora: vBitacora,
               soporteti: vSoporteTI, usuarios: vUsuarios};
async function router() {
  const [, v = "panel", arg] = location.hash.split("/");
  $$("#nav a").forEach(a => a.classList.toggle("on", a.dataset.v === (v === "activo" ? "activos" : v)));
  const fn = RUTAS[v] || vPanel;
  $("#vista").innerHTML = `<div class="empty">Cargando…</div>`;
  try { await fn(arg); } catch (e) { $("#vista").innerHTML = `<div class="card"><div class="empty">${esc(e.message)}</div></div>`; }
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", router);

// ───────────────────────────────────────────────────────────── panel
const barras = (rows, k, n = "n") => {
  if (!rows.length) return `<div class="empty">Sin datos todavía</div>`;
  const max = Math.max(...rows.map(r => r[n]));
  return `<div class="bars">${rows.map(r => `<div class="bar"><span title="${esc(r[k])}">${esc(r[k])}</span>
    <div class="tr"><div class="fl" style="width:${Math.max(3, r[n] / max * 100)}%"></div></div><b>${r[n]}</b></div>`).join("")}</div>`;
};
async function vPanel() {
  setTop("Panel", `<button class="btn pri" id="pNuevo">+ Nuevo equipo</button>`);
  $("#pNuevo").onclick = () => formActivo();
  const d = (await api("/api/panel")).data, e = d.por_estado;
  const horas = (d.minutos_mes / 60).toFixed(1).replace(".", ",");
  const lista = (rows, fn, vacio) => rows.length ? `<table class="t"><tbody>${rows.map(fn).join("")}</tbody></table>` : `<div class="empty">${vacio}</div>`;
  $("#vista").innerHTML = `
  <div class="grid g4">
    <div class="card kpi"><div class="l">Equipos registrados</div><div class="v">${d.total}</div><div class="s">${e["Baja"] || 0} dados de baja</div></div>
    <div class="card kpi ok"><div class="l">Activos</div><div class="v">${e["Activo"] || 0}</div><div class="s">${e["En bodega"] || 0} en bodega</div></div>
    <div class="card kpi warn"><div class="l">En mantenimiento</div><div class="v">${e["En mantenimiento"] || 0}</div><div class="s">equipos fuera de servicio</div></div>
    <div class="card kpi"><div class="l">Registros este mes</div><div class="v">${d.eventos_mes}</div><div class="s">${horas} h de trabajo técnico</div></div>
  </div>
  <div class="grid g32" style="margin-top:16px">
    <div class="card"><div class="hd"><h2>Actividad reciente</h2><a href="#/bitacora" class="small">Ver bitácora →</a></div>
      ${lista(d.recientes, r => `<tr class="click" data-id="${r.activo_id}"><td style="width:110px" class="small muted">${fmtFecha(r.fecha)}</td>
        <td><span class="num">${esc(r.numero_activo)}</span> <span class="muted">${esc(r.nombre_equipo || "")}</span><br>
        <span class="small">${esc(r.descripcion).slice(0, 140)}</span></td><td style="width:1%"><span class="tag ev">${esc(r.tipo)}</span></td></tr>`,
        "Aún no hay registros. Cree un equipo para empezar.")}</div>
    <div class="grid">
      <div class="card"><div class="hd"><h2>Equipos por área</h2></div><div class="bd">${barras(d.por_area, "area")}</div></div>
      <div class="card"><div class="hd"><h2>Registros por tipo (90 días)</h2></div><div class="bd">${barras(d.por_tipo, "tipo")}</div></div>
    </div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="hd"><h2>Sin mantenimiento en 6 meses</h2></div>
      ${lista(d.sin_revision, r => `<tr class="click" data-id="${r.id}"><td class="num">${esc(r.numero_activo)}</td><td>${dash(r.nombre_equipo)}</td>
        <td class="muted">${dash(r.area)}</td><td class="small muted">${r.ultimo ? fmtFecha(r.ultimo) : "Nunca"}</td></tr>`, "Todo al día")}</div>
    <div class="card"><div class="hd"><h2>Garantías que vencen en 90 días</h2></div>
      ${lista(d.garantias, r => `<tr class="click" data-id="${r.id}"><td class="num">${esc(r.numero_activo)}</td><td>${dash(r.nombre_equipo)}</td>
        <td class="small">${fmtFecha(r.garantia_hasta)}</td></tr>`, "Ninguna por vencer")}</div>
  </div>`;
  $$("tr[data-id]").forEach(tr => tr.onclick = () => location.hash = `#/activo/${tr.dataset.id}`);
}

// ───────────────────────────────────────────────────────────── equipos
const F = {q: "", area: "", estado: "", tipo_equipo: "", page: 1};
async function vActivos() {
  setTop("Equipos", `<button class="btn" id="aImp">Importar ficha SoporteTI</button>
    <button class="btn" id="aExp">Exportar Excel</button><button class="btn pri" id="aNuevo">+ Nuevo equipo</button>`);
  await cargarSugerencias();
  $("#vista").innerHTML = `
  <div class="toolbar">
    <input class="f search" id="fq" placeholder="Buscar por activo, nombre, serie, IP, responsable…" value="${esc(F.q)}">
    <select class="f" id="farea">${options(SUG.area || [], F.area, "Todas las áreas")}</select>
    <select class="f" id="ftipo">${options(SUG.tipo_equipo || [], F.tipo_equipo, "Todos los tipos")}</select>
    <select class="f" id="festado">${options(META.estados, F.estado, "Todos los estados")}</select>
    <span class="grow"></span><span class="muted small" id="total"></span>
  </div>
  <div class="card"><div class="tw"><table class="t"><thead><tr><th>N° activo</th><th>Equipo</th><th>Área / ubicación</th>
    <th>Responsable</th><th>Modelo</th><th>Sistema operativo</th><th>Estado</th><th>Último registro</th></tr></thead>
    <tbody id="filas"></tbody></table></div><div class="pager" id="pager"></div></div>`;
  let timer;
  $("#fq").oninput = e => { clearTimeout(timer); timer = setTimeout(() => { F.q = e.target.value; F.page = 1; cargar(); }, 250); };
  [["#farea", "area"], ["#ftipo", "tipo_equipo"], ["#festado", "estado"]].forEach(([s, k]) =>
    $(s).onchange = e => { F[k] = e.target.value; F.page = 1; cargar(); });
  $("#aNuevo").onclick = () => formActivo();
  $("#aExp").onclick = () => location.href = "/exportar/activos?" + qs({...F, page: ""});
  $("#aImp").onclick = importarFicha;
  async function cargar() {
    const j = await api("/api/activos?" + qs({...F, per: 25})).catch(fail); if (!j) return;
    $("#total").textContent = `${j.total} equipo${j.total === 1 ? "" : "s"}`;
    $("#filas").innerHTML = j.data.length ? j.data.map(a => `<tr class="click" data-id="${a.id}">
      <td class="num">${esc(a.numero_activo)}</td><td>${dash(a.nombre_equipo)}<br><span class="small muted">${esc(a.tipo_equipo || "")}</span></td>
      <td>${dash(a.area)}<br><span class="small muted">${esc(a.ubicacion || "")}</span></td><td>${dash(a.responsable)}</td>
      <td>${dash([a.fabricante, a.modelo].filter(Boolean).join(" "))}</td><td class="small">${dash(a.so)}</td>
      <td>${estadoTag(a.estado)}</td><td class="small muted">${fmtFecha(a.ultimo_evento)}</td></tr>`).join("")
      : `<tr><td colspan="8"><div class="empty">No hay equipos que coincidan.<br><br><button class="btn pri" id="vacioNuevo">+ Registrar el primero</button></div></td></tr>`;
    $$("#filas tr[data-id]").forEach(tr => tr.onclick = () => location.hash = `#/activo/${tr.dataset.id}`);
    if ($("#vacioNuevo")) $("#vacioNuevo").onclick = () => formActivo();
    const pags = Math.max(1, Math.ceil(j.total / j.per));
    $("#pager").innerHTML = `<span class="muted small">Página ${j.page} de ${pags}</span>
      <button class="btn sm" id="pPrev" ${j.page <= 1 ? "disabled" : ""}>‹ Anterior</button>
      <button class="btn sm" id="pNext" ${j.page >= pags ? "disabled" : ""}>Siguiente ›</button>`;
    $("#pPrev").onclick = () => { F.page--; cargar(); };
    $("#pNext").onclick = () => { F.page++; cargar(); };
  }
  cargar();
}

async function importarFicha() {
  let j;
  try { j = await leerArchivoJSON(); } catch (e) { return fail(e); }
  try {
    const r = (await api("/api/mapear_ficha", {method: "POST", body: j})).data;
    const num = r.campos.numero_activo;
    if (num) {
      const ex = (await api("/api/activos?" + qs({q: num, per: 5}))).data.find(a => a.numero_activo.toLowerCase() === num.toLowerCase());
      if (ex) {
        await api("/api/importar", {method: "POST", body: {...r.campos, ficha: r.ficha}});
        toast(`Equipo ${num} actualizado con la ficha`); location.hash = `#/activo/${ex.id}`; return router();
      }
    }
    formActivo(null, r.campos, r.ficha);
  } catch (e) { fail(e); }
}

async function formActivo(a = null, pre = {}, ficha = null) {
  await cargarSugerencias();
  const v = {...(a || {estado: "Activo"}), ...pre};
  const inp = (k, lbl, extra = "", cls = "") => `<div class="${cls}"><label class="lb">${lbl}</label>
    <input class="f" name="${k}" value="${esc(v[k] ?? "")}" ${extra}></div>`;
  const m = modal(`<form id="fa">
    <div class="hd"><h3>${a ? "Editar equipo " + esc(a.numero_activo) : "Nuevo equipo"}</h3><button type="button" class="x" data-close>×</button></div>
    <div class="bd">
      <div class="hint" style="margin-bottom:14px;display:flex;gap:10px;align-items:center">
        <span style="flex:1">${ficha ? "✓ Ficha técnica de SoporteTI cargada. Revise y complete los datos administrativos." :
          "Puede llenar las características técnicas automáticamente con la ficha exportada por SoporteTI."}</span>
        <button type="button" class="btn sm" id="cargarFicha">Cargar ficha (.json)</button></div>
      <fieldset><legend>Identificación</legend><div class="form">
        ${inp("numero_activo", 'N° de activo <span class="req">*</span>', "required maxlength=60", "")}
        ${inp("nombre_equipo", "Nombre de equipo (hostname)")}
        ${inp("tipo_equipo", "Tipo de equipo", 'list="dl_tipo"')}
      </div></fieldset>
      <fieldset><legend>Ubicación y responsable</legend><div class="form">
        ${inp("area", "Área / servicio", 'list="dl_area"')}${inp("ubicacion", "Ubicación física", 'list="dl_ubic" placeholder="Edificio, piso, oficina"')}
        ${inp("responsable", "Responsable / usuario", 'list="dl_resp"')}
      </div></fieldset>
      <fieldset><legend>Características técnicas</legend><div class="form">
        ${inp("fabricante", "Fabricante", 'list="dl_fab"')}${inp("modelo", "Modelo")}${inp("numero_serie", "N° de serie")}
        ${inp("cpu", "Procesador", "", "c2")}${inp("ram_gb", "Memoria RAM (GB)", 'inputmode="decimal"')}
        ${inp("almacenamiento", "Almacenamiento", "", "c3")}
        ${inp("so", "Sistema operativo", "", "c2")}${inp("so_build", "Compilación")}
        ${inp("bios_version", "Versión de BIOS")}${inp("bios_fecha", "Fecha de BIOS")}${inp("ip", "Dirección IP")}
        ${inp("mac", "Dirección MAC")}
      </div></fieldset>
      <fieldset><legend>Datos administrativos</legend><div class="form">
        <div><label class="lb">Estado</label><select class="f" name="estado">${options(META.estados, v.estado)}</select></div>
        ${inp("fecha_adquisicion", "Fecha de adquisición", 'type="date"')}${inp("garantia_hasta", "Garantía hasta", 'type="date"')}
        <div class="c3"><label class="lb">Notas</label><textarea class="f" name="notas" rows="3">${esc(v.notas || "")}</textarea></div>
      </div></fieldset>
      ${datalist("dl_tipo", [...new Set([...TIPOS_EQUIPO, ...(SUG.tipo_equipo || [])])])}${datalist("dl_area", SUG.area)}
      ${datalist("dl_ubic", SUG.ubicacion)}${datalist("dl_resp", SUG.responsable)}${datalist("dl_fab", SUG.fabricante)}
    </div>
    <div class="ft"><button type="button" class="btn" data-close>Cancelar</button><button class="btn pri">${a ? "Guardar cambios" : "Registrar equipo"}</button></div>
  </form>`);
  $("#cargarFicha", m).onclick = async () => {
    try {
      const j = await leerArchivoJSON();
      const r = (await api("/api/mapear_ficha", {method: "POST", body: j})).data;
      ficha = r.ficha;
      Object.entries(r.campos).forEach(([k, val]) => { const el = $(`[name="${k}"]`, m); if (el && (!el.value || k !== "numero_activo")) el.value = val; });
      $(".hint span", m).textContent = "✓ Ficha técnica cargada. Revise y complete los datos administrativos.";
    } catch (e) { fail(e); }
  };
  $("#fa").onsubmit = async ev => {
    ev.preventDefault();
    const d = datosForm(ev.target); if (ficha) d.ficha = ficha;
    try {
      if (a) {
        const r = await api(`/api/activos/${a.id}`, {method: "PUT", body: d});
        toast(r.data.cambios ? "Cambios guardados y registrados en la bitácora" : "Sin cambios");
        cerrar(); router();
      } else {
        const r = await api("/api/activos", {method: "POST", body: d});
        toast("Equipo registrado"); cerrar(); location.hash = `#/activo/${r.data.id}`;
      }
    } catch (e) { fail(e); }
  };
}

// ───────────────────────────────────────────────────────────── ficha de equipo
function kv(pares) {
  return `<dl class="kv">${pares.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${dash(v)}</dd>`).join("")}</dl>`;
}
function fichaExtendida(f) {
  if (!f) return "";
  const L = x => Array.isArray(x) ? x : (x ? [x] : []);
  const s = [];
  const ram = L(f.RamModules).map(m => `${m.GB} GB ${m.MHz ? m.MHz + " MHz" : ""} ${m.Maker || ""}`.trim());
  if (f.CpuCores) s.push(["Núcleos / hilos", `${f.CpuCores} / ${f.CpuThreads}`]);
  if (ram.length) s.push(["Módulos RAM", ram.join(" · ")]);
  L(f.Gpu).forEach((g, i) => s.push([`GPU ${i + 1}`, `${g.Name}${g.Driver ? " (driver " + g.Driver + ")" : ""}`]));
  L(f.Volumes).forEach(v => s.push([`Unidad ${v.Letter || ""}`, `${v.FreeGB} GB libres de ${v.GB} GB`]));
  L(f.Net).forEach((n, i) => s.push([`Red ${i + 1}`, `${n.Desc} · ${n.IP || "—"} · ${n.MAC || "—"}`]));
  if (f.Board) s.push(["Placa base", f.Board]);
  if (f.FwMode) s.push(["Arranque", `${f.FwMode}${f.SecureBoot != null ? " · Secure Boot " + (f.SecureBoot ? "activo" : "inactivo") : ""}`]);
  if (f.OsArch) s.push(["Arquitectura", f.OsArch]);
  if (f.OsInstall) s.push(["SO instalado", f.OsInstall]);
  if (f.Domain) s.push(["Dominio", f.Domain]);
  if (f.User) s.push(["Último usuario", f.User]);
  return s.length ? `<div class="sec-t">Detalle de SoporteTI</div>${kv(s)}` : "";
}

async function vActivo(id) {
  const a = (await api(`/api/activos/${id}`)).data;
  setTop(`Equipo ${a.numero_activo}`, `<button class="btn" onclick="history.back()">‹ Volver</button>
    <button class="btn" id="eImp">Imprimir</button><button class="btn" id="eFicha">Actualizar con ficha</button>
    <button class="btn" id="eEdit">Editar</button>${isAdmin ? '<button class="btn danger" id="eDel">Eliminar</button>' : ""}`);
  await cargarSugerencias();
  $("#vista").innerHTML = `
  <div class="card" style="margin-bottom:16px"><div class="bd ficha-hd">
    <div style="flex:1"><div class="id">${esc(a.numero_activo)} ${estadoTag(a.estado)}</div>
      <div class="sub">${dash(a.nombre_equipo)} · ${dash([a.fabricante, a.modelo].filter(Boolean).join(" "))} · ${dash(a.tipo_equipo)}</div></div>
    <div class="small muted" style="text-align:right">Registrado ${fmtFecha(a.creado_en)}<br>Actualizado ${fmtFecha(a.actualizado_en)}</div>
  </div></div>
  <div class="grid g2" style="grid-template-columns:minmax(0,5fr) minmax(0,6fr)">
    <div class="card"><div class="hd"><h2>Ficha del equipo</h2></div><div class="bd">
      <div class="sec-t">Ubicación</div>${kv([["Área", a.area], ["Ubicación", a.ubicacion], ["Responsable", a.responsable]])}
      <div class="sec-t">Características técnicas</div>${kv([["Nombre de equipo", a.nombre_equipo], ["Fabricante", a.fabricante],
        ["Modelo", a.modelo], ["N° de serie", a.numero_serie], ["Procesador", a.cpu], ["RAM", a.ram_gb != null ? a.ram_gb + " GB" : ""],
        ["Almacenamiento", a.almacenamiento], ["Sistema operativo", a.so], ["Compilación", a.so_build],
        ["Versión BIOS", a.bios_version], ["Fecha BIOS", a.bios_fecha], ["IP", a.ip], ["MAC", a.mac]])}
      ${fichaExtendida(a.ficha)}
      <div class="sec-t">Administrativo</div>${kv([["Adquisición", a.fecha_adquisicion && fmtFecha(a.fecha_adquisicion)],
        ["Garantía hasta", a.garantia_hasta && fmtFecha(a.garantia_hasta)], ["Notas", a.notas]])}
    </div></div>
    <div class="card"><div class="hd"><h2>Bitácora del equipo</h2><button class="btn pri sm noprint" id="eNuevo">+ Nuevo registro</button></div>
      <div class="bd"><ul class="tl" id="tl"></ul></div></div>
  </div>`;
  $("#eEdit").onclick = () => formActivo(a);
  $("#eNuevo").onclick = () => formEvento(a);
  $("#eImp").onclick = () => window.print();
  $("#eFicha").onclick = async () => {
    try {
      const j = await leerArchivoJSON();
      const r = (await api("/api/mapear_ficha", {method: "POST", body: j})).data;
      await api("/api/importar", {method: "POST", body: {...r.campos, numero_activo: a.numero_activo, ficha: r.ficha}});
      toast("Ficha técnica actualizada"); router();
    } catch (e) { fail(e); }
  };
  if ($("#eDel")) $("#eDel").onclick = async () => {
    if (!confirm(`¿Eliminar el equipo ${a.numero_activo} y toda su bitácora? Esta acción no se puede deshacer.`)) return;
    try { await api(`/api/activos/${a.id}`, {method: "DELETE"}); toast("Equipo eliminado"); location.hash = "#/activos"; } catch (e) { fail(e); }
  };
  const ev = (await api(`/api/activos/${id}/bitacora`)).data;
  $("#tl").innerHTML = ev.length ? ev.map(e => `<li>
    <div class="meta"><span class="tag ev">${esc(e.tipo)}</span><span class="when">${fmtFecha(e.fecha)} · ${dash(e.tecnico)}${e.tiempo_min ? " · " + e.tiempo_min + " min" : ""}</span>
      ${isAdmin ? `<button class="btn sm danger noprint" data-del="${e.id}" style="margin-left:auto">Eliminar</button>` : ""}</div>
    <div class="what">${esc(e.descripcion)}</div>${e.solucion ? `<div class="sol"><b>Solución:</b> ${esc(e.solucion)}</div>` : ""}</li>`).join("")
    : `<div class="empty">Sin registros</div>`;
  $$("[data-del]").forEach(b => b.onclick = async () => {
    if (!confirm("¿Eliminar este registro de la bitácora?")) return;
    try { await api(`/api/bitacora/${b.dataset.del}`, {method: "DELETE"}); router(); } catch (e) { fail(e); }
  });
}

function formEvento(a) {
  modal(`<form id="fe">
    <div class="hd"><h3>Nuevo registro — ${esc(a.numero_activo)}</h3><button type="button" class="x" data-close>×</button></div>
    <div class="bd"><div class="form" style="grid-template-columns:1fr 1fr">
      <div><label class="lb">Tipo <span class="req">*</span></label><select class="f" name="tipo">${options(META.tipos, "Mantenimiento correctivo")}</select></div>
      <div><label class="lb">Fecha y hora</label><input class="f" type="datetime-local" name="fecha" value="${ahoraLocal()}"></div>
      <div class="c3"><label class="lb">Descripción / falla reportada <span class="req">*</span></label><textarea class="f" name="descripcion" rows="4" required></textarea></div>
      <div class="c3"><label class="lb">Solución / trabajo realizado</label><textarea class="f" name="solucion" rows="3"></textarea></div>
      <div><label class="lb">Técnico</label><input class="f" name="tecnico" list="dl_tec" value="${esc(document.querySelector('.who b').textContent)}"></div>
      <div><label class="lb">Tiempo invertido (min)</label><input class="f" name="tiempo_min" type="number" min="0" step="5"></div>
      <div class="c3"><label class="lb">Cambiar estado del equipo</label><select class="f" name="nuevo_estado">${options(META.estados, "", `Mantener (${a.estado})`)}</select></div>
    </div>${datalist("dl_tec", SUG.tecnico)}</div>
    <div class="ft"><button type="button" class="btn" data-close>Cancelar</button><button class="btn pri">Guardar registro</button></div></form>`, "sm");
  $("#fe").onsubmit = async ev => {
    ev.preventDefault();
    try { await api(`/api/activos/${a.id}/bitacora`, {method: "POST", body: datosForm(ev.target)}); toast("Registro guardado"); cerrar(); router(); }
    catch (e) { fail(e); }
  };
}

// ───────────────────────────────────────────────────────────── bitácora global
const B = {desde: "", hasta: "", tipo: "", tecnico: "", area: "", q: ""};
async function vBitacora() {
  setTop("Bitácora", `<button class="btn" id="bExp">Exportar Excel</button>`);
  await cargarSugerencias();
  $("#vista").innerHTML = `
  <div class="toolbar">
    <input class="f search" id="bq" placeholder="Buscar en descripción, solución o equipo…" value="${esc(B.q)}">
    <label class="small muted">Desde</label><input class="f" type="date" id="bdesde" value="${B.desde}">
    <label class="small muted">Hasta</label><input class="f" type="date" id="bhasta" value="${B.hasta}">
    <select class="f" id="btipo">${options(META.tipos, B.tipo, "Todos los tipos")}</select>
    <select class="f" id="btec">${options(SUG.tecnico || [], B.tecnico, "Todos los técnicos")}</select>
    <select class="f" id="barea">${options(SUG.area || [], B.area, "Todas las áreas")}</select>
    <span class="grow"></span><span class="muted small" id="btot"></span>
  </div>
  <div class="card"><div class="tw"><table class="t"><thead><tr><th>Fecha</th><th>Equipo</th><th>Área</th><th>Tipo</th>
    <th>Descripción</th><th>Técnico</th><th>Min</th></tr></thead><tbody id="bfilas"></tbody></table></div></div>`;
  let timer;
  $("#bq").oninput = e => { clearTimeout(timer); timer = setTimeout(() => { B.q = e.target.value; cargar(); }, 250); };
  [["#bdesde", "desde"], ["#bhasta", "hasta"], ["#btipo", "tipo"], ["#btec", "tecnico"], ["#barea", "area"]]
    .forEach(([s, k]) => $(s).onchange = e => { B[k] = e.target.value; cargar(); });
  $("#bExp").onclick = () => location.href = "/exportar/bitacora?" + qs(B);
  async function cargar() {
    const j = await api("/api/bitacora?" + qs(B)).catch(fail); if (!j) return;
    $("#btot").textContent = `${j.data.length} registro${j.data.length === 1 ? "" : "s"}${j.data.length >= 300 ? " (máx. 300 en pantalla; exporte para ver todos)" : ""}`;
    $("#bfilas").innerHTML = j.data.length ? j.data.map(r => `<tr class="click" data-id="${r.activo_id}">
      <td class="small" style="white-space:nowrap">${fmtFecha(r.fecha)}</td><td><span class="num">${esc(r.numero_activo)}</span><br><span class="small muted">${esc(r.nombre_equipo || "")}</span></td>
      <td>${dash(r.area)}</td><td><span class="tag ev">${esc(r.tipo)}</span></td>
      <td>${esc(r.descripcion)}${r.solucion ? `<div class="small" style="color:var(--ok);margin-top:4px">✓ ${esc(r.solucion)}</div>` : ""}</td>
      <td>${dash(r.tecnico)}</td><td>${dash(r.tiempo_min)}</td></tr>`).join("")
      : `<tr><td colspan="7"><div class="empty">Sin registros para estos filtros</div></td></tr>`;
    $$("#bfilas tr[data-id]").forEach(tr => tr.onclick = () => location.hash = `#/activo/${tr.dataset.id}`);
  }
  cargar();
}

// ───────────────────────────────────────────────────────────── SoporteTI
async function vSoporteTI() {
  setTop("Conectar SoporteTI");
  let token = "";
  if (isAdmin) { try { token = (await api("/api/usuarios")).api_token; } catch {} }
  $("#vista").innerHTML = `<div class="grid g2">
    <div class="card"><div class="hd"><h2>Opción 1 — Envío directo desde SoporteTI</h2></div><div class="bd">
      <p>En el equipo a inventariar, abra <b>SoporteTI</b> → pestaña <b>Equipo</b> → <b>Enviar a Bitácora TI</b> y complete:</p>
      ${kv([["Servidor", location.origin], ["Token", isAdmin ? "" : "Solicítelo al administrador"]])}
      ${isAdmin ? `<p style="margin-top:10px"><code class="tok" id="tok">${esc(token)}</code></p>
        <button class="btn sm" id="copTok">Copiar token</button> <button class="btn sm danger" id="regTok">Generar nuevo token</button>
        <p class="small muted">Al generar uno nuevo, el anterior deja de funcionar en todos los equipos.</p>` : ""}
      <p class="muted small">SoporteTI recuerda el servidor y el token en su carpeta, así que solo se configura una vez por USB.
        Si el número de activo ya existe, el equipo se actualiza y queda un registro de inventario en su bitácora.</p>
    </div></div>
    <div class="card"><div class="hd"><h2>Opción 2 — Archivo de ficha (sin red)</h2></div><div class="bd">
      <p>Si el equipo no tiene acceso a la red del servidor:</p>
      <ol><li>En SoporteTI pulse <b>Exportar ficha (.json)</b> y guárdela en la USB.</li>
        <li>Aquí, en <b>Equipos → Importar ficha SoporteTI</b>, seleccione el archivo.</li>
        <li>Complete número de activo, área y ubicación y guarde.</li></ol>
      <button class="btn pri" id="impAqui">Importar una ficha ahora</button>
    </div></div></div>`;
  $("#impAqui").onclick = importarFicha;
  if (isAdmin) {
    $("#copTok").onclick = () => navigator.clipboard.writeText($("#tok").textContent).then(() => toast("Token copiado"), () => toast("Copie el token manualmente", true));
    $("#regTok").onclick = async () => {
      if (!confirm("¿Generar un token nuevo? Deberá actualizarlo en SoporteTI.")) return;
      try { $("#tok").textContent = (await api("/api/token", {method: "POST"})).data; toast("Token regenerado"); } catch (e) { fail(e); }
    };
  }
}

// ───────────────────────────────────────────────────────────── usuarios
async function vUsuarios() {
  setTop("Usuarios", `<button class="btn pri" id="uNuevo">+ Nuevo usuario</button>`);
  const us = (await api("/api/usuarios")).data;
  $("#vista").innerHTML = `<div class="card"><table class="t"><thead><tr><th>Nombre</th><th>Usuario</th><th>Rol</th><th>Estado</th><th>Creado</th><th></th></tr></thead>
    <tbody>${us.map(u => `<tr><td><b>${esc(u.nombre)}</b></td><td>${esc(u.usuario)}</td>
      <td><select class="f" data-rol="${u.id}" style="width:auto">${["tecnico", "admin"].map(r => `<option value="${r}"${r === u.rol ? " selected" : ""}>${r === "admin" ? "Administrador" : "Técnico"}</option>`).join("")}</select></td>
      <td>${u.activo ? '<span class="tag Activo">Activo</span>' : '<span class="tag Baja">Inactivo</span>'}</td><td class="small muted">${fmtFecha(u.creado_en)}</td>
      <td style="text-align:right;white-space:nowrap"><button class="btn sm" data-clave="${u.id}">Restablecer contraseña</button>
        <button class="btn sm" data-act="${u.id}" data-v="${u.activo ? 0 : 1}">${u.activo ? "Desactivar" : "Activar"}</button></td></tr>`).join("")}</tbody></table></div>`;
  const put = async (id, body, msg) => { try { await api(`/api/usuarios/${id}`, {method: "PUT", body}); toast(msg); router(); } catch (e) { fail(e); router(); } };
  $$("[data-rol]").forEach(s => s.onchange = () => put(s.dataset.rol, {rol: s.value}, "Rol actualizado"));
  $$("[data-act]").forEach(b => b.onclick = () => put(b.dataset.act, {activo: b.dataset.v === "1"}, "Usuario actualizado"));
  $$("[data-clave]").forEach(b => b.onclick = () => {
    const c = prompt("Nueva contraseña (mínimo 8 caracteres):"); if (c) put(b.dataset.clave, {clave: c}, "Contraseña restablecida");
  });
  $("#uNuevo").onclick = () => {
    modal(`<form id="fu"><div class="hd"><h3>Nuevo usuario</h3><button type="button" class="x" data-close>×</button></div>
      <div class="bd"><div class="form" style="grid-template-columns:1fr 1fr">
        <div class="c3"><label class="lb">Nombre completo</label><input class="f" name="nombre" required></div>
        <div><label class="lb">Usuario</label><input class="f" name="usuario" required autocomplete="off"></div>
        <div><label class="lb">Rol</label><select class="f" name="rol"><option value="tecnico">Técnico</option><option value="admin">Administrador</option></select></div>
        <div class="c3"><label class="lb">Contraseña inicial (mín. 8)</label><input class="f" name="clave" type="password" minlength="8" required autocomplete="new-password"></div>
      </div><p class="small muted">Técnico: registra y edita equipos y bitácora. Administrador: además elimina, gestiona usuarios y el token de SoporteTI.</p></div>
      <div class="ft"><button type="button" class="btn" data-close>Cancelar</button><button class="btn pri">Crear usuario</button></div></form>`, "sm");
    $("#fu").onsubmit = async ev => {
      ev.preventDefault();
      try { await api("/api/usuarios", {method: "POST", body: datosForm(ev.target)}); toast("Usuario creado"); cerrar(); router(); } catch (e) { fail(e); }
    };
  };
}

$("#cambiarClave").onclick = e => {
  e.preventDefault();
  modal(`<form id="fc"><div class="hd"><h3>Cambiar contraseña</h3><button type="button" class="x" data-close>×</button></div>
    <div class="bd"><div class="form" style="grid-template-columns:1fr">
      <div><label class="lb">Contraseña actual</label><input class="f" type="password" name="actual" required></div>
      <div><label class="lb">Nueva contraseña (mín. 8)</label><input class="f" type="password" name="nueva" minlength="8" required></div>
    </div></div><div class="ft"><button type="button" class="btn" data-close>Cancelar</button><button class="btn pri">Guardar</button></div></form>`, "sm");
  $("#fc").onsubmit = async ev => {
    ev.preventDefault();
    try { await api("/api/mi_clave", {method: "PUT", body: datosForm(ev.target)}); toast("Contraseña actualizada"); cerrar(); } catch (e) { fail(e); }
  };
};

// ───────────────────────────────────────────────────────────── inicio
(async () => {
  try { META = (await api("/api/me")).data; } catch (e) { return fail(e); }
  router();
})();
