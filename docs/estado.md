# Estado

## Etapa 1, base: construida
Instituciones aisladas, sedes, personas, tutores, roles, invitaciones por enlace, módulos,
color y vocabulario propios, freno de claves y preferencias de accesibilidad
(letra grande, alto contraste, modo simple, lectura en voz alta).

## Verificación en dos pasos: hecha
Adaptada de estudio-gestion (`cuentas/segundo_paso.py`): código de una aplicación del teléfono (TOTP) y
8 códigos de recuperación de un solo uso. Es obligatoria para quien sea dirección o administración en
cualquier institución (hasta que la active solo ve `/seguridad/`; no pueden apagarla). El resto puede
activarla desde "Seguridad". Los códigos equivocados cuentan para el mismo freno que las claves.
Para desarrollo sin ella: `PLAT_DOBLE_FACTOR_OBLIGATORIO=0` en `.env`.

## Accesibilidad: revisión automática hecha
Medido en el navegador con la cuenta de familia de la demo: sin desborde horizontal con texto al 200 %
(8 pantallas), todos los campos con etiqueta, ningún botón o enlace sin nombre, contraste AA en claro y
alto contraste, oscuro revisado a ojo. Falta lo que no se puede automatizar: recorrer con solo teclado
y con un lector de pantalla real (VoiceOver), y probar las pantallas de dirección y de turnos.

## Pendiente de la etapa 1
- Recuperar la clave y envío de invitaciones por correo (hace falta un servicio de correo; se espera).
- Alta de instituciones fuera de los datos de demo.

## Decisiones tomadas por el usuario
- Quién entra (adultos o también adolescentes): lo decide cada institución.
- Cuotas: catálogo de actividades propio con descripción; hermanos, mora, pago anticipado
  y créditos se activan por separado.
- Créditos sin usar: configurable; por defecto vencen.
- Asistente guiado para todos; IA como módulo opcional.
- Primera versión: además, avisos, turnos, certificados, entrevistas y asistente.
- Dictado por voz: llega con el asistente (etapa 6).

## Etapa 2, actividades y cuotas: construida
App `cuotas`: actividades con descripción y precio, inscripciones con historial, reglas por
institución, generación mensual (repetible, no duplica), comprobantes con revisión humana,
pago anotado en secretaría, anulación y archivos privados.

Reglas decididas: hermanos, recargo y combinación los configura cada institución. Un cambio de
precio o de reglas no toca cuotas generadas; avisa a quien lo hace (confirmación) y a las
familias inscriptas (aviso en Cuotas durante 30 días; el aviso al celular llega en la etapa 3).

Criterios que tomé (confirmados el 9/12/2026):
- Descuento anticipado y recargo se calculan con la fecha de envío del comprobante, no la de revisión.
  Si se rechaza y se vuelve a mandar, vale la fecha nueva.
- El descuento por hermanos se mantiene aunque se pague tarde; el recargo va sobre lo que queda.
- Hermanos: quienes comparten al menos un tutor.

Pendiente: planes con créditos (van con turnos, etapa 4), exportar la cobranza.

## Etapa 3, asistencia y avisos: construida
Apps `asistencia` y `notificaciones`. Varias listas por día; alerta de quien estaba y ya no está;
aviso o justificación de faltas por la familia, con adjunto privado; bandeja de avisos,
comunicados, avisos al celular (Web Push) y app instalable. Rol nuevo: preceptor.

Quién hace qué: dirección y preceptor toman lista en todo y revisan justificaciones; cada docente
solo en sus actividades y no ve certificados; administración no ve asistencia.
Al celular va solo el nombre de la institución y un título sin nombres.

Criterios que tomé (confirmados el 9/12/2026):
- Preceptor y docente cargan días pasados: 30 y 7 días. Los días pasados no mandan avisos.
- Una familia que avisó antes no recibe el aviso de falta (sí el de "estaba y ya no está").
- Comunicados: dirección, administración y preceptor, a todas las familias o a una actividad.
- La alerta compara listas por el orden en que se guardaron.

Avisos al celular: en Render van como variables PLAT_VAPID_* (ver render.yaml y docs/publicar.md).
`recordar_vencimientos` (solo avisa a las instituciones que lo activaron en Ajustes) y `depurar` una vez por día; poner un correo real en PLAT_VAPID_CONTACTO.

## Etapa 4, turnos con créditos: construida
App `turnos`: turnos con cupo y repetición semanal, reservas, cancelación, lista de espera, lista de
quienes vienen, paquetes comprados con comprobante o en secretaría y créditos incluidos en la cuota.

Configurable por institución: cierre de reserva, plazo de cancelación, lista de espera (no hay /
entra el primero / se avisa a todos), si la falta pierde el crédito, si reservan adolescentes,
cuándo se entregan los incluidos y qué pasa con los que no se usan.
Por defecto: reserva hasta 1 h antes, cancelación hasta 2 h, se avisa a quienes esperan, la falta pierde.

Criterios que tomé (confirmados el 9/12/2026):
- "Avisar" notifica a todos los que esperan, no solo al primero.
- En modo automático no se anota a nadie dentro del plazo de cancelación.
- El tope al acumular vale solo para créditos incluidos; lo comprado no se recorta.
- Cualquier integrante puede reservar cualquier actividad si tiene créditos (sin exigir inscripción).
- Los créditos sirven para cualquier actividad.

## Etapa 5, certificados y entrevistas: construida
App `certificados`: tipos configurables por institución (texto, requisito, sale solo o lo aprueba una
persona), pedido por la familia o secretaría, versión para imprimir con código, y copias de títulos u
otros documentos que se siguen viendo después de egresar (fecha de egreso en la ficha).
El libre deuda tiene texto fijo y es el único que mira deudas.

App `entrevistas`: cada persona del personal publica horarios; la familia reserva. Grabación solo con
permiso de la familia y de quien entrevista, cada uno desde su cuenta; transcripción local con Whisper
(modelo `small`, PLAT_WHISPER_MODELO). Apagada por defecto en cada institución.

Criterios que tomé (confirmados el 9/12/2026):
- Salen solos: alumno regular o socio, asistencia y libre deuda. Egreso lo aprueba una persona.
- Deuda = cuota vencida sin pago aprobado.
- Los certificados automáticos dicen "sin firma"; no hay firma digital.
- Ven la entrevista quien la da, quien la reservó y dirección. Otro tutor no la ve.
- El audio no lo escucha la familia; se borra a los 30 días de grabado, una vez transcripto.
- Retirar el permiso borra audio y texto, también si lo hace la familia después.

Pendiente: revisión legal de la grabación (borrador del contrato hecho, falta que lo revisen);
probar el micrófono en un teléfono real (requiere HTTPS); programar `transcribir` cada tanto
(reintenta lo pendiente y borra audios vencidos); que se pueda verificar el código del certificado desde afuera (hoy lo confirma la institución).

## Decisiones de la segunda tanda (9/12/2026)
Todas se configuran por institución, en Ajustes salvo donde se indica:
- **Cuotas a mitad de mes:** "Cómo se cobra" > si se inscribe a mitad de mes: mes entero (por defecto) o
  proporcional a los días que quedan (solo el primer mes).
- **Promociones:** cada institución las crea (menú Cuotas > Promociones). Con código, la familia lo escribe
  en su cuota; sin código, se aplica sola a las cuotas que se generen entre dos fechas. Se aplican como un
  descuento más y respetan "se suman / vale el más grande". No tocan cuotas ya generadas.
- **Comprobantes y certificados:** se ven 90 días (cada institución puede cambiarlo, 30 a 1095). Después se
  archivan: dejan de verse en la app pero se conservan; los archivos y certificados se borran al año
  (`DIAS_ARCHIVO` en settings, o el plazo de la institución si es más largo). El registro de cada pago
  (importe, fecha, quién aprobó) no se borra nunca. Lo hace `manage.py depurar`: **falta programarlo una vez por día**.
- **Docentes y comunicados:** dirección lo habilita en Ajustes; un docente solo escribe a las familias de
  las actividades que dicta.
- **Certificados automáticos:** cada institución escribe la aclaración al pie (por defecto, que no llevan
  firma y se comprueban con el código); si firman a mano la dejan vacía.
- **Entrevistas:** el personal también puede citar (desde "Horarios sin reservar"). Un docente solo cita a
  quienes cursan con él. La familia recibe aviso y puede cancelar. Una citada la ven todas las cuentas a
  cargo de la persona (la reservada por una familia la sigue viendo solo quien la reservó).
- **Audio:** se borra a los 30 días, como estaba.
- **Contrato de grabación:** borrador en `docs/consentimiento-grabacion.md`, a revisar por un abogado o abogada.
  Después se conecta con la pantalla de permiso (versión aceptada y fecha por persona).
- Los criterios de las etapas 2 a 5 que tomé quedan confirmados.

## Nombre
Elegido: Patio (22/12/2026). Se cambia con PLAT_NOMBRE y PLAT_NOMBRE_CORTO. Logo, paleta y tipografía salen de propuesta.html. Tipografía de títulos: Bricolage Grotesque, alojada en static/fuentes (licencia OFL).

## Puesta en marcha en Render y Supabase (22/12/2026)
- Alta de instituciones reales: `manage.py crear_institucion "Nombre" --tipo club|escuela|ambos` crea la institución
  (módulos básicos y certificados de arranque) y devuelve un enlace de un solo uso para que la dirección cree su cuenta.
  Nadie maneja contraseñas ajenas.
- Render gratis no tiene Shell: `plataforma/contra_supabase.sh <comando>` corre cualquier comando de manage.py desde la
  compu contra la base de Supabase, con las variables SUPABASE_* del `.env` de la raíz.
- Datos de demo en la base de Supabase (cargados el 22/12/2026, claves en `plataforma/acceso-supabase.txt`, fuera de git).
  `datos_demo` solo corre en desarrollo o con `PLAT_PERMITIR_DEMO=1`.
- Tareas diarias (recordatorios y depuración): `POST /tareas/diarias/` con `Authorization: Bearer <PLAT_TAREAS_CLAVE>`,
  disparado por `.github/workflows/tareas-diarias.yml` a las 8 (Argentina). Faltan los secretos `TAREAS_CLAVE` y
  `SITIO_URL` en GitHub y la variable `PLAT_TAREAS_CLAVE` en Render.

## Etapa 6, asistente: primera versión construida (22/12/2026)
App `asistente` (módulo "Asistente", lo prende cada institución). Decidido por Morena:
- Es un chat **sin IA por defecto**: guías paso a paso, consultas a la base y preguntas frecuentes.
  La IA es opcional, la prende cada institución en Ajustes ("el asistente puede usar inteligencia artificial")
  y va por **OpenRouter** (`PLAT_OPENROUTER_CLAVE`, `PLAT_OPENROUTER_MODELO`, tope `PLAT_ASISTENTE_IA_POR_DIA`).
- Para familias y personal; el adolescente tiene una versión limitada (solo sus faltas y actividades, sin cuotas).
- **Anonimizar**: documento, foto, correo y teléfono nunca salen. La IA no ve la base: solo puede pedir lo que
  ya piden las consultas, con los permisos de quien pregunta. Los nombres sí viajan (decisión de Morena).
  Se pide a OpenRouter solo proveedores que no guardan ni entrenan (`data_collection: deny`).
- No se guarda ninguna pregunta ni respuesta; solo cuántas consultas con IA hizo cada cuenta por día.
- El motivo de una falta (puede traer datos de salud) nunca aparece.
- Dictado por voz con el navegador (es-AR), en el equipo si puede; si no, el audio lo procesa el servicio de voz
  del navegador y la pantalla lo avisa. Lectura de respuestas en voz alta solo con voces instaladas en el equipo.
- "Cuántas faltas le quedan": la institución define faltas sin justificar permitidas por año (opcional).
  Un día cuenta una vez y no cuenta si después estuvo presente.
Pendiente: probar el dictado en un celular real; las guías repiten textos de botones (hay una prueba que avisa si
alguno deja de existir); más preguntas frecuentes según lo que pregunte la gente.
