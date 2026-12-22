import { MODULES, isOn, setModule, amountDue, feeStatus, submitReceipt, reviewReceipt, markAttendance, absences } from './domain.js';
import { load, save, seed, localDate } from './data.js';

const state = load();
const view = { inst: 'escuela', role: 'familia', group: null, message: '' };
const root = document.getElementById('app');

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = (n) => n.toLocaleString('es-AR', { style: 'currency', currency: 'ARS', maximumFractionDigits: 0 });
const date = (s) => s.split('-').reverse().join('/');
const inst = () => state.institutions.find((i) => i.id === view.inst);
const STATUS = { pagada: 'Pagada', revision: 'En revisión', vencida: 'Vencida', pendiente: 'Pendiente' };
const fileLink = (r) => `<a href="${esc(r.url)}" download="${esc(r.fileName)}">${esc(r.fileName)}</a>`;

const icon = (id) => `<svg class="ic" aria-hidden="true"><use href="iconos.svg#${id}"></use></svg>`;
const block = (color, number, text) => `<div class="bloque ${color}"><span class="cifra">${number}</span>${text}</div>`;

function strip(i, fees) {
  const today = localDate();
  const open = fees.filter((f) => feeStatus(f, i.receipts, today) !== 'pagada');
  const days = Array.from({ length: 14 }, (_, n) => {
    const d = new Date();
    d.setDate(d.getDate() + n);
    const iso = localDate(d);
    const dues = open.filter((f) => f.due === iso).length;
    const promos = open.filter((f) => f.promo?.until === iso).length;
    const label = `${date(iso)}: ${dues} vencimientos, ${promos} promociones que terminan`;
    return `<div class="dia ${n ? '' : 'hoy'}" role="listitem" aria-label="${label}"><span>${d.toLocaleDateString('es-AR', { weekday: 'short' })}</span><b>${d.getDate()}</b>
      <span class="puntos">${dues ? '<i class="punto"></i>' : ''}${promos ? '<i class="punto promo"></i>' : ''}</span></div>`;
  }).join('');
  return `<section class="tarjeta"><h2>Próximos días</h2><div class="tira" role="list">${days}</div>
    <small><i class="punto" style="display:inline-block"></i> vence una cuota · <i class="punto promo" style="display:inline-block"></i> termina un descuento</small></section>`;
}

function familyView(i) {
  const today = localDate();
  const fees = isOn(i, 'cuotas') ? i.fees.filter((f) => i.family.includes(f.personId)) : [];
  const open = fees.filter((f) => !['pagada', 'revision'].includes(feeStatus(f, i.receipts, today)));
  const overdue = open.filter((f) => f.due < today).length;
  const missed = i.family.reduce((n, id) => n + absences(i.attendance, id).length, 0);
  let html = '<div class="bloques">';
  if (isOn(i, 'cuotas')) html += block('lila', money(open.reduce((n, f) => n + amountDue(f, today), 0)), 'por pagar') + block('rosa', overdue, 'cuotas vencidas');
  if (isOn(i, 'asistencia')) html += block('menta', missed, 'faltas');
  html += '</div>';
  if (isOn(i, 'cuotas')) html += strip(i, fees);
  return html + familyCards(i);
}

function familyCards(i) {
  const today = localDate();
  const kids = i.people.filter((p) => i.family.includes(p.id));
  return kids.map((p) => {
    const group = i.groups.find((g) => g.id === p.groupId);
    let html = `<section class="tarjeta"><h2>${esc(p.name)}</h2><p><small>${esc(group.name)}</small></p>`;
    if (isOn(i, 'cuotas')) {
      for (const fee of i.fees.filter((f) => f.personId === p.id)) {
        const status = feeStatus(fee, i.receipts, today);
        const last = i.receipts.filter((r) => r.feeId === fee.id).at(-1);
        const amount = last && last.status !== 'rechazado' ? last.amount : amountDue(fee, today);
        html += `<h3>${esc(fee.label)} <span class="etiqueta ${status}">${STATUS[status]}</span></h3>
          <p class="cifra">${money(amount)}</p><p>Vence el <time>${date(fee.due)}</time>.</p>`;
        if (status !== 'pagada' && status !== 'revision') {
          if (fee.promo && today <= fee.promo.until) html += `<p>${fee.promo.percent}% de descuento pagando hasta el ${date(fee.promo.until)}.</p>`;
          if (last?.status === 'rechazado') html += `<p class="aviso">Comprobante rechazado: ${esc(last.reason)}</p>`;
          if (isOn(i, 'comprobantes')) html += `<p>Transferí al alias <strong>${esc(i.alias)}</strong> (de ejemplo).</p>
            <label class="casilla">Subir comprobante<input type="file" accept="image/jpeg,image/png,application/pdf" data-fee="${fee.id}"></label>`;
        }
      }
    }
    if (isOn(i, 'asistencia')) {
      const missed = absences(i.attendance, p.id);
      html += `<h3>Faltas: ${missed.length}</h3>${missed.length ? `<p>${missed.map(date).join(', ')}</p>` : ''}`;
    }
    return `${html}</section>`;
  }).join('');
}

function teacherView(i) {
  if (!isOn(i, 'asistencia')) return '<p>El módulo de asistencia está apagado.</p>';
  const today = localDate();
  const groupId = i.groups.some((g) => g.id === view.group) ? view.group : i.groups[0].id;
  const rows = i.people.filter((p) => p.groupId === groupId).map((p) => {
    const mark = i.attendance.find((r) => r.personId === p.id && r.groupId === groupId && r.date === today);
    const btn = (present, label) => `<button class="boton suave" data-mark="${p.id}" data-present="${present}" data-group="${groupId}" aria-pressed="${mark?.present === present}">${label}</button>`;
    return `<li><span>${esc(p.name)}</span><span>${btn(true, 'Presente')} ${btn(false, 'Ausente')}</span></li>`;
  }).join('');
  return `<section class="tarjeta"><h2>Asistencia del ${date(today)}</h2>
    <label>${esc(i.words.group)} <select id="group">${i.groups.map((g) => `<option value="${g.id}" ${g.id === groupId ? 'selected' : ''}>${esc(g.name)}</option>`).join('')}</select></label>
    <ul class="lista">${rows}</ul></section>`;
}

function adminView(i) {
  const statuses = i.fees.map((f) => feeStatus(f, i.receipts, localDate()));
  const count = (s) => statuses.filter((x) => x === s).length;
  let html = isOn(i, 'cuotas') ? `<div class="bloques">${block('ambar', count('revision'), 'en revisión')}${block('rosa', count('vencida'), 'vencidas')}${block('menta', count('pagada'), 'pagadas')}</div>` : '';
  if (isOn(i, 'comprobantes')) {
    const queue = i.receipts.filter((r) => r.status === 'revision').map((r) => {
      const fee = i.fees.find((f) => f.id === r.feeId);
      const person = i.people.find((p) => p.id === fee.personId);
      return `<li class="apilada"><strong>${esc(person.name)}: ${money(r.amount)}</strong>
        <span>${fileLink(r)}, enviado el ${date(r.sentOn)}</span>
        ${r.duplicate ? '<span class="aviso">Este mismo archivo ya se había subido. Revisalo con cuidado.</span>' : ''}
        <label>Motivo (si rechazás) <input id="reason-${r.id}"></label>
        <span><button class="boton" data-review="${r.id}" data-approve="true">Aprobar</button> <button class="boton suave" data-review="${r.id}" data-approve="false">Rechazar</button></span></li>`;
    }).join('');
    html += `<section class="tarjeta"><h2>Comprobantes por revisar</h2>${queue ? `<ul class="lista">${queue}</ul>` : '<p>No hay comprobantes pendientes.</p>'}</section>`;
  }
  if (isOn(i, 'cuotas')) {
    const today = localDate();
    html += `<section class="tarjeta"><h2>Estado de cuotas</h2><ul class="lista">${i.fees.map((f) => {
      const s = feeStatus(f, i.receipts, today);
      return `<li><span>${esc(i.people.find((p) => p.id === f.personId).name)}</span><span class="etiqueta ${s}">${STATUS[s]}</span></li>`;
    }).join('')}</ul></section>`;
  }
  html += `<section class="tarjeta"><h2>Módulos</h2>${Object.entries(MODULES).map(([id, m]) =>
    `<label class="casilla"><input type="checkbox" data-module="${id}" ${isOn(i, id) ? 'checked' : ''}> ${m.name}</label>`).join('')}
    <p><button class="boton suave" id="reset">Borrar los datos de prueba</button></p></section>`;
  return html;
}

function render() {
  const i = inst();
  document.documentElement.style.setProperty('--marca', i.color);
  const current = (on) => (on ? 'aria-current="page"' : '');
  const rail = [['familia', 'inicio', 'Familia'], ['profe', 'personas', 'Profe'], ['admin', 'administrar', 'Gestión']]
    .map(([role, ic, label]) => `<button class="riel-item" data-role="${role}" ${current(view.role === role)}>${icon(ic)}<span>${label}</span></button>`).join('');
  const body = { familia: familyView, profe: teacherView, admin: adminView }[view.role](i);
  const dark = document.documentElement.dataset.tema === 'oscuro';
  root.innerHTML = `<div class="franja-demo" role="note"><strong>DEMO de prueba.</strong> Datos inventados. No cargar nombres ni comprobantes reales.</div>
    <div class="app"><nav class="riel" aria-label="Ver como">${rail}</nav>
    <div class="area"><header class="cima">
      <div class="pestanas" role="group" aria-label="Institución">${state.institutions.map((x) => `<button data-inst="${x.id}" ${current(view.inst === x.id)}>${esc(x.name)}</button>`).join('')}</div>
      <button class="boton suave" id="cambiar-tema" aria-label="Pasar a modo ${dark ? 'claro' : 'oscuro'}">${icon(dark ? 'sol' : 'luna')}</button>
    </header>
    <main><h1>${esc(i.name)}</h1><p class="aviso" role="status">${esc(view.message)}</p>${body}</main></div></div>`;
}

// Aplica un cambio, lo guarda y vuelve a dibujar. Si algo falla, no se guarda nada.
function commit(change) {
  const i = inst();
  const before = structuredClone(i);
  view.message = '';
  try {
    change(i);
    save(state);
  } catch (error) {
    Object.assign(i, before);
    view.message = error.name === 'QuotaExceededError' ? 'No hay más espacio en este navegador para la demo.' : error.message;
  }
  render();
}

const readDataUrl = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(reader.result);
  reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(file);
});

async function upload(input) {
  const file = input.files[0];
  if (!file) return;
  const i = inst();
  if (!['image/jpeg', 'image/png', 'application/pdf'].includes(file.type) || file.size > 1_000_000) {
    view.message = 'Subí una foto JPG o PNG, o un PDF, de hasta 1 MB.';
    return render();
  }
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
  const hash = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
  const url = await readDataUrl(file);
  view.inst = i.id;
  commit((current) => {
    const fee = current.fees.find((f) => f.id === input.dataset.fee);
    current.receipts = submitReceipt(current.receipts, fee, { name: file.name, hash, url }, localDate());
  });
}

root.addEventListener('click', (event) => {
  const b = event.target.closest('button');
  if (!b) return;
  const d = b.dataset;
  if (d.inst || d.role) {
    if (d.inst) view.inst = d.inst;
    if (d.role) view.role = d.role;
    view.message = '';
    render();
  } else if (d.mark) {
    commit((i) => { i.attendance = markAttendance(i.attendance, { groupId: d.group, personId: d.mark, date: localDate(), present: d.present === 'true' }); });
  } else if (d.review) {
    const reason = document.getElementById(`reason-${d.review}`).value;
    commit((i) => { i.receipts = reviewReceipt(i.receipts, d.review, { approve: d.approve === 'true', reason, by: 'Administración demo', role: view.role, today: localDate() }); });
  } else if (b.id === 'reset') {
    Object.assign(state, seed());
    save(state);
    render();
  }
});

root.addEventListener('change', (event) => {
  const t = event.target;
  if (t.dataset.fee) upload(t).catch((error) => { view.message = error.message; render(); });
  else if (t.dataset.module) commit((i) => { i.modules = setModule(i.modules, t.dataset.module, t.checked); });
  else if (t.id === 'group') { view.group = t.value; render(); }
});

render();
if ('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js');
