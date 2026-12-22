// Reglas del negocio. Sin DOM ni almacenamiento, para poder probarlas y llevarlas al servidor.

export const MODULES = {
  cuotas: { name: 'Cuotas y promociones', requires: [] },
  comprobantes: { name: 'Pago con comprobante', requires: ['cuotas'] },
  asistencia: { name: 'Asistencia y faltas', requires: [] },
};

export const isOn = (inst, id) => inst.modules.includes(id);

// Prender un módulo prende lo que necesita; apagarlo apaga lo que depende de él.
export function setModule(active, id, on) {
  if (!MODULES[id]) throw new Error(`Módulo desconocido: ${id}`);
  const set = new Set(active);
  if (on) {
    const add = (m) => { set.add(m); MODULES[m].requires.forEach(add); };
    add(id);
  } else {
    const remove = (m) => {
      set.delete(m);
      for (const [other, def] of Object.entries(MODULES)) {
        if (def.requires.includes(m) && set.has(other)) remove(other);
      }
    };
    remove(id);
  }
  return Object.keys(MODULES).filter((m) => set.has(m));
}

// Montos en pesos enteros. La promoción vale si se paga hasta su fecha límite.
export function amountDue(fee, today) {
  const promo = fee.promo && today <= fee.promo.until ? fee.promo.percent : 0;
  return Math.round(fee.amount * (100 - promo) / 100);
}

// Estados: pagada | revision | vencida | pendiente
export function feeStatus(fee, receipts, today) {
  const own = receipts.filter((r) => r.feeId === fee.id);
  if (own.some((r) => r.status === 'aprobado')) return 'pagada';
  if (own.some((r) => r.status === 'revision')) return 'revision';
  return today > fee.due ? 'vencida' : 'pendiente';
}

export function submitReceipt(receipts, fee, file, today) {
  const status = feeStatus(fee, receipts, today);
  if (status === 'pagada') throw new Error('Esta cuota ya está pagada.');
  if (status === 'revision') throw new Error('Ya hay un comprobante en revisión.');
  const receipt = {
    id: `r${receipts.length + 1}`,
    feeId: fee.id,
    fileName: file.name,
    hash: file.hash,
    url: file.url,
    sentOn: today,
    // La promoción se fija con la fecha de envío, no con la de revisión.
    amount: amountDue(fee, today),
    duplicate: receipts.some((r) => r.hash === file.hash),
    status: 'revision',
  };
  return [...receipts, receipt];
}

// Solo una persona de administración resuelve un comprobante.
export function reviewReceipt(receipts, id, { approve, reason = '', by, role, today }) {
  if (role !== 'admin') throw new Error('Solo administración puede revisar comprobantes.');
  const target = receipts.find((r) => r.id === id);
  if (!target || target.status !== 'revision') throw new Error('El comprobante no está en revisión.');
  if (!approve && !reason.trim()) throw new Error('Escribí el motivo del rechazo.');
  return receipts.map((r) => r.id !== id ? r : {
    ...r,
    status: approve ? 'aprobado' : 'rechazado',
    reason: approve ? '' : reason.trim(),
    reviewedBy: by,
    reviewedOn: today,
  });
}

// Una marca por persona, grupo y día: volver a tomar asistencia corrige la anterior.
export function markAttendance(records, { groupId, personId, date, present }) {
  const rest = records.filter((r) => !(r.groupId === groupId && r.personId === personId && r.date === date));
  return [...rest, { groupId, personId, date, present }];
}

export const absences = (records, personId) =>
  records.filter((r) => r.personId === personId && !r.present).map((r) => r.date).sort();
