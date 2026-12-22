// Datos de ejemplo inventados. Se guardan solo en este navegador.
const KEY = 'demo-v1';

const day = (offset) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return localDate(d);
};

export const localDate = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

function institution(id, name, words, color, groups, people, fees, family) {
  return { id, name, words, color, modules: ['cuotas', 'comprobantes', 'asistencia'], alias: `demo.${id}.pagos`, groups, people, fees, family, receipts: [], attendance: [] };
}

export function seed() {
  return {
    institutions: [
      institution('escuela', 'Colegio de ejemplo', { member: 'alumno', members: 'Alumnos', group: 'Curso' }, '#1f4f8a',
        [{ id: 'g1', name: '4.º B' }, { id: 'g2', name: '1.º A' }],
        [{ id: 'p1', name: 'Alumna Uno', groupId: 'g1' }, { id: 'p2', name: 'Alumno Dos', groupId: 'g2' }, { id: 'p3', name: 'Alumno Tres', groupId: 'g1' }],
        [
          { id: 'f1', personId: 'p1', label: 'Cuota del mes', amount: 120000, due: day(7), promo: { percent: 10, until: day(3) } },
          { id: 'f2', personId: 'p2', label: 'Cuota del mes', amount: 105000, due: day(-4) },
          { id: 'f3', personId: 'p3', label: 'Cuota del mes', amount: 120000, due: day(7) },
        ],
        ['p1', 'p2']),
      institution('club', 'Club de ejemplo', { member: 'deportista', members: 'Deportistas', group: 'Grupo' }, '#14603f',
        [{ id: 'g1', name: 'Fútbol, categoría 2016' }, { id: 'g2', name: 'Natación, nivel 2' }],
        [{ id: 'p1', name: 'Jugador Uno', groupId: 'g1' }, { id: 'p2', name: 'Nadadora Dos', groupId: 'g2' }],
        [
          { id: 'f1', personId: 'p1', label: 'Cuota social y fútbol', amount: 28000, due: day(5) },
          { id: 'f2', personId: 'p2', label: 'Cuota de natación', amount: 32000, due: day(10) },
        ],
        ['p1', 'p2']),
    ],
  };
}

export function load() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) ?? seed();
  } catch {
    return seed();
  }
}

export function save(state) {
  localStorage.setItem(KEY, JSON.stringify(state));
}
