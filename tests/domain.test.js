import test from 'node:test';
import assert from 'node:assert/strict';
import { setModule, amountDue, feeStatus, submitReceipt, reviewReceipt, markAttendance, absences } from '../app/js/domain.js';

const fee = { id: 'f1', amount: 1000, due: '2026-12-10', promo: { percent: 10, until: '2026-12-05' } };
const file = { name: 'a.pdf', hash: 'abc', url: 'data:,' };
const admin = { by: 'x', role: 'admin', today: '2026-12-06' };

test('los módulos respetan sus dependencias', () => {
  assert.deepEqual(setModule([], 'comprobantes', true), ['cuotas', 'comprobantes']);
  assert.deepEqual(setModule(['cuotas', 'comprobantes', 'asistencia'], 'cuotas', false), ['asistencia']);
  assert.throws(() => setModule([], 'nada', true));
});

test('la promoción vale hasta su fecha, inclusive', () => {
  assert.equal(amountDue(fee, '2026-12-05'), 900);
  assert.equal(amountDue(fee, '2026-12-06'), 1000);
});

test('un comprobante queda en revisión hasta que lo resuelve administración', () => {
  const sent = submitReceipt([], fee, file, '2026-12-04');
  assert.equal(feeStatus(fee, sent, '2026-12-20'), 'revision');
  assert.equal(sent[0].amount, 900);
  assert.throws(() => submitReceipt(sent, fee, file, '2026-12-04'));
  assert.throws(() => reviewReceipt(sent, 'r1', { ...admin, role: 'familia', approve: true }));
  const ok = reviewReceipt(sent, 'r1', { ...admin, approve: true });
  assert.equal(feeStatus(fee, ok, '2026-12-20'), 'pagada');
  assert.throws(() => reviewReceipt(ok, 'r1', { ...admin, approve: false, reason: 'x' }));
});

test('rechazar exige motivo y un archivo repetido se marca', () => {
  const sent = submitReceipt([], fee, file, '2026-12-04');
  assert.throws(() => reviewReceipt(sent, 'r1', { ...admin, approve: false }));
  const no = reviewReceipt(sent, 'r1', { ...admin, approve: false, reason: 'ilegible' });
  assert.equal(feeStatus(fee, no, '2026-12-11'), 'vencida');
  assert.equal(submitReceipt(no, fee, file, '2026-12-11')[1].duplicate, true);
});

test('volver a marcar asistencia corrige, no duplica', () => {
  const mark = { groupId: 'g', personId: 'p', date: '2026-12-01' };
  const records = markAttendance(markAttendance([], { ...mark, present: false }), { ...mark, present: true });
  assert.equal(records.length, 1);
  assert.deepEqual(absences(records, 'p'), []);
});
