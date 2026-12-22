const boton = document.getElementById('imprimir');
boton.hidden = false;
boton.addEventListener('click', () => window.print());
