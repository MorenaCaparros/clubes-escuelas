// "Escuchar esta pantalla". Solo usa voces instaladas en el equipo: las voces en línea
// mandarían el texto (con datos de menores) a un servicio externo.
"use strict";
(() => {
  const boton = document.getElementById("escuchar");
  if (!boton || !("speechSynthesis" in window)) return;
  const voz = () => speechSynthesis.getVoices().find((v) => v.localService && v.lang.startsWith("es"));
  const estado = document.getElementById("estado-voz");
  const rotular = (hablando) => { boton.textContent = hablando ? "Dejar de escuchar" : "Escuchar esta pantalla"; };
  boton.hidden = false;
  speechSynthesis.getVoices();
  boton.addEventListener("click", () => {
    if (speechSynthesis.speaking) { speechSynthesis.cancel(); rotular(false); return; }
    const elegida = voz();
    if (!elegida) { estado.textContent = "Este equipo no tiene una voz en español instalada."; return; }
    const texto = new SpeechSynthesisUtterance(document.getElementById("contenido").innerText);
    texto.voice = elegida;
    texto.lang = elegida.lang;
    texto.onend = () => rotular(false);
    rotular(true);
    speechSynthesis.speak(texto);
  });
  window.addEventListener("pagehide", () => speechSynthesis.cancel());
})();
