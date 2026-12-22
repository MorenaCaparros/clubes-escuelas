# Diseño y PWA

Tomado de `estudio-gestion` (Foja), `docs/diseno.md`.

- Estética B+C: fondo lila grisáceo, tarjetas blancas redondeadas sin borde, barra lateral oscura con íconos, bloques pastel con números, tira de dos semanas y fechas en monoespaciada.
- Celular (hasta 48rem): la barra lateral pasa a ser una barra flotante abajo; la tira muestra 7 días.
- Los componentes usan solo variables de `app/tokens.css`. El modo oscuro solo redefine roles.
- `--marca` es el color de cada institución. El bordó de Foja no se usa como marca.
- Fuentes: Inter o la del sistema. No se descargan fuentes.
- Accesibilidad: foco visible, íconos con texto o `aria-label`, `aria-current` en la sección actual.
- Al sumar algo: revisar en claro, oscuro y celular.

## PWA
- Instalable. El service worker no guarda nada en el teléfono: solo recibe avisos.
- Los avisos no incluyen nombres de menores ni datos sensibles.
- En iPhone hay que agregarla a la pantalla de inicio: explicarlo en pantalla (pendiente).
- Falta el envío de avisos: necesita servidor.

## Para la etapa con servidor
Revisar en Foja `docs/plataforma-web.md`: aislamiento por organización en varias capas,
membresías con rol y prueba de fuga entre dos organizaciones.
