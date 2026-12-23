// Cierra «Más» al tocar afuera, al elegir una sección o con Escape.
"use strict";
(() => {
  const mas = document.querySelector(".riel-mas");
  if (!mas) return;
  document.addEventListener("click", (e) => { if (mas.open && !mas.contains(e.target)) mas.open = false; });
  mas.addEventListener("click", (e) => { if (e.target.closest("a")) mas.open = false; });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && mas.open) { mas.open = false; mas.querySelector("summary").focus(); }
  });
})();
