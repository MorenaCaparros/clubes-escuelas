// Graba en este equipo y sube al terminar. Sin micrófono disponible queda la opción de subir un archivo.
const caja = document.getElementById('grabador');
const boton = document.getElementById('grabar');
const estado = document.getElementById('estado-grabacion');
const formulario = document.getElementById('subir');
let grabadora, partes, reloj, pendiente;

const avisarAlSalir = e => { e.preventDefault(); e.returnValue = ''; };

async function subir() {
  boton.disabled = true;
  estado.textContent = 'Subiendo…';
  const datos = new FormData(formulario);
  datos.set('audio', pendiente.audio, pendiente.nombre);
  try {
    const r = await fetch(formulario.action, { method: 'POST', body: datos, headers: { 'X-Grabador': '1' } });
    if (r.status !== 204) throw new Error(r.status === 400 ? await r.text() : '');
    window.removeEventListener('beforeunload', avisarAlSalir);
    location.reload();
  } catch (error) {
    estado.textContent = `No se pudo subir. ${error.message} La grabación sigue acá: no cierres la pantalla.`;
    boton.textContent = 'Reintentar';
    boton.disabled = false;
  }
}

async function empezar() {
  let flujo;
  try {
    flujo = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    estado.textContent = 'No hay permiso para usar el micrófono.';
    return;
  }
  const tipo = ['audio/webm', 'audio/mp4', 'audio/ogg'].find(t => MediaRecorder.isTypeSupported(t));
  grabadora = new MediaRecorder(flujo, { mimeType: tipo, audioBitsPerSecond: 32000 });
  partes = [];
  grabadora.addEventListener('dataavailable', e => partes.push(e.data));
  grabadora.addEventListener('stop', () => {
    clearInterval(reloj);
    flujo.getTracks().forEach(t => t.stop());
    const extension = tipo.includes('webm') ? 'webm' : tipo.includes('mp4') ? 'm4a' : 'ogg';
    pendiente = { audio: new Blob(partes, { type: tipo }), nombre: `entrevista.${extension}` };
    subir();
  });
  grabadora.start(1000);
  window.addEventListener('beforeunload', avisarAlSalir);
  const inicio = Date.now();
  boton.textContent = 'Terminar y guardar';
  estado.textContent = 'Grabando 0:00';
  reloj = setInterval(() => {
    const s = Math.floor((Date.now() - inicio) / 1000);
    estado.textContent = `Grabando ${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }, 1000);
}

if (navigator.mediaDevices && window.MediaRecorder) {
  caja.hidden = false;
  boton.addEventListener('click', () => {
    if (pendiente) subir();
    else if (grabadora && grabadora.state === 'recording') grabadora.stop();
    else empezar();
  });
}
