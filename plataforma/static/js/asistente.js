// Chat del asistente: envía la pregunta sin recargar, la dicta y lee las respuestas en voz alta.
// Todo se arma con textContent (nunca innerHTML), y la voz solo usa voces instaladas en el equipo.
"use strict";
(() => {
  const form = document.getElementById("form-asistente");
  if (!form) return;
  const campo = document.getElementById("texto");
  const registro = document.getElementById("conversacion");
  const estado = document.getElementById("estado-asistente");
  const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const leer = document.getElementById("leer-respuestas");

  const nodo = (etiqueta, texto, clase) => {
    const n = document.createElement(etiqueta);
    if (texto !== undefined) n.textContent = texto;
    if (clase) n.className = clase;
    return n;
  };
  const oculto = (texto) => nodo("span", texto, "saltar");

  const mensajeMio = (texto) => {
    const m = nodo("p", texto, "mensaje mio");
    m.prepend(oculto("Vos: "));
    registro.append(m);
  };

  const mensajeSuyo = (r) => {
    const m = nodo("div", undefined, "mensaje suyo");
    m.append(oculto("Asistente: "));
    if (r.texto) m.append(nodo("p", r.texto));
    if (r.pasos && r.pasos.length) {
      const ol = nodo("ol");
      r.pasos.forEach((p) => ol.append(nodo("li", p)));
      m.append(ol);
    }
    if (r.enlaces && r.enlaces.length) {
      const grupo = nodo("p", undefined, "grupo");
      r.enlaces.forEach((e) => {
        const a = nodo("a", e.texto, "boton suave");
        a.href = e.url;
        grupo.append(a);
      });
      m.append(grupo);
    }
    registro.append(m);
    m.scrollIntoView({ block: "nearest" });
    return m;
  };

  const voz = () => speechSynthesis.getVoices().find((v) => v.localService && v.lang.startsWith("es"));
  const decir = (r) => {
    if (!leer || !leer.checked || !("speechSynthesis" in window)) return;
    const elegida = voz();
    if (!elegida) { estado.textContent = "Este equipo no tiene una voz en español instalada."; return; }
    speechSynthesis.cancel();
    const partes = [r.texto, ...(r.pasos || []).map((p, i) => `Paso ${i + 1}. ${p}`)];
    const dicho = new SpeechSynthesisUtterance(partes.join(". "));
    dicho.voice = elegida;
    dicho.lang = elegida.lang;
    speechSynthesis.speak(dicho);
  };

  const preguntar = async (texto) => {
    mensajeMio(texto);
    estado.textContent = "Buscando la respuesta…";
    const datos = new FormData();
    datos.append("texto", texto);
    try {
      const resp = await fetch(form.action, {
        method: "POST", body: datos, headers: { "X-CSRFToken": csrf, Accept: "application/json" },
      });
      if (!resp.ok) throw new Error(resp.status);
      const r = await resp.json();
      estado.textContent = "";
      mensajeSuyo(r);
      decir(r);
    } catch (e) {
      estado.textContent = "No pude conectarme. Revisá tu internet y probá de nuevo.";
    }
  };

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const texto = campo.value.trim();
    if (!texto) return;
    campo.value = "";
    preguntar(texto);
  });

  document.querySelectorAll(".sugerencia").forEach((b) =>
    b.addEventListener("click", () => preguntar(b.dataset.pregunta)));

  // Leer en voz alta: solo si el equipo tiene voz.
  if ("speechSynthesis" in window) {
    speechSynthesis.getVoices();
    document.getElementById("opcion-leer").hidden = false;
    leer.checked = localStorage.getItem("asistente-leer") === "1";
    leer.addEventListener("change", () => {
      localStorage.setItem("asistente-leer", leer.checked ? "1" : "0");
      if (!leer.checked) speechSynthesis.cancel();
    });
  }

  // Dictado.
  const Reconocimiento = window.SpeechRecognition || window.webkitSpeechRecognition;
  const hablar = document.getElementById("hablar");
  if (Reconocimiento && hablar) {
    hablar.hidden = false;
    let rec = null;
    const parar = () => { hablar.setAttribute("aria-pressed", "false"); hablar.textContent = "Hablar"; rec = null; };
    hablar.addEventListener("click", async () => {
      if (rec) { rec.stop(); return; }
      rec = new Reconocimiento();
      rec.lang = "es-AR";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      try {
        // Si el equipo puede reconocer la voz sin internet, el audio no sale de él.
        if (Reconocimiento.available) {
          const d = await Reconocimiento.available({ langs: ["es-AR"], processLocally: true });
          if (d === "available") rec.processLocally = true;
        }
      } catch (e) { /* navegador sin esa opción */ }
      rec.onresult = (ev) => {
        campo.value = ev.results[0][0].transcript;
        form.requestSubmit();
      };
      rec.onerror = (ev) => {
        estado.textContent = ev.error === "not-allowed"
          ? "Para hablar, permití el micrófono en tu navegador."
          : "No pude escucharte. Probá de nuevo o escribí.";
      };
      rec.onend = parar;
      hablar.setAttribute("aria-pressed", "true");
      hablar.textContent = "Escuchando… tocá para terminar";
      estado.textContent = "Hablá ahora.";
      rec.start();
    });
  } else if (hablar) {
    document.getElementById("estado-asistente").textContent = "";
  }
  window.addEventListener("pagehide", () => { if ("speechSynthesis" in window) speechSynthesis.cancel(); });
})();
