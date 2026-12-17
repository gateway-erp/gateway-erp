# Pendientes — Sistema de Gestión Integral Gateway

---

## 🔴 Envío de presupuestos por mail — falta aprobación de Postmark para dominios externos

Implementado y confirmado funcionando en producción (ver "Resueltos" más abajo): migrado de SMTP directo (bloqueado por Render a nivel de red) a Brevo, y de Brevo a **Postmark** (Brevo agregaba un link de "Darse de baja" a todos los mails en planes no-Enterprise, incluidos los transaccionales — inaceptable en un presupuesto). Remitente, copia en "Enviados" y respuesta dentro del hilo del mail original, todo verificado con envíos reales.

Variables de entorno en Render (`gateway-erp` → Environment), estado actual:
```
POSTMARK_API_TOKEN = cargada
MAIL_ADDRESS        = administracion@gateway.com.ar
MAIL_FROM_NOMBRE    = (opcional, default "Gateway")

-- para la copia en "Sent" (opcional, no bloquea el envío si falta) --
MAIL_PASSWORD     = cargada
MAIL_IMAP_HOST    = xj000030.ferozo.com
MAIL_IMAP_PORT    = 993
MAIL_SENT_FOLDER  = (opcional, default INBOX.Sent — es la carpeta "Sent", NO la vieja "Enviados" que se ve en el webmail)
```
`GET /api/mail/estado` ya devuelve `{"configurado": true}`.

Configuración ya hecha en Postmark + DonWeb: dominio `gateway.com.ar` autenticado (DKIM por TXT, Return-Path por CNAME `pm-bounces.gateway.com.ar` → `pm.mtasv.net`), ambos verificados.

**Pendiente antes de dar por cerrado el feature:**
- [ ] **Completar el pedido de aprobación de la cuenta Postmark.** Mientras esté pendiente de aprobación, la API solo deja enviar a destinatarios del mismo dominio que el remitente (`ErrorCode 412` para cualquier otro) — confirmado con una prueba directa por curl. Hoy funciona para pruebas internas `@gateway.com.ar`, pero **no para clientes reales** hasta que se apruebe la cuenta.

---

## Módulo Presupuestos / Pipeline — pendientes técnicos

- [ ] **Auto-extracción de PDFs con pymupdf**: al subir una OC, factura u OP, que el sistema lea el PDF y pre-complete los campos del popup automáticamente. Formatos ya analizados: Toyota OC (SAP), Toyota OP, Swetech OP, Master Bus (3 PDFs), Facturas Gateway AFIP.
- [ ] **Vista LISTA** como alternativa al kanban — toggle en el dashboard para ver todos los presupuestos en tabla con filtros por estado, cliente, fecha.
- [ ] **Limpieza de filas vacías** en la hoja `clientes` de Sheets (códigos 2-10 generados durante debugging). Hacer manualmente desde Google Sheets.
- [ ] **Endpoint /debug-error**: sacar de producción una vez estabilizado (o dejarlo solo para IPs internas).
- [ ] **Dashboard no es responsive — a propósito, a la espera**: `dashboard.html` no tiene ni una sola media query. En mobile el topbar se corta, el calendario desborda con scroll horizontal, y cualquier modal (confirmado con el popup de aviso de Remitos) queda mal centrado porque hereda ese desborde. Detectado al probar el popup de novedades en el celular (2026-11-24). Se decidió **no** arreglarlo todavía: el usuario está evaluando un rediseño del dashboard (demos de "clientes como raíz" / "mapa de clientes" / "kanban con antigüedad plegada" ya mostradas). De las 3, "clientes como raíz" ya se implementó como la 4ta vista (ver Resueltos, 2026-11-28) — sigue sin ser responsive. Retomar el responsive recién cuando se elija el diseño definitivo del dashboard.

## Módulo Presupuestos — mejoras de UX pendientes

- [ ] Al aprobar un presupuesto sin adjuntar PDF de OC, el sistema avanza igualmente. Implementado "Editar OC" para corrección posterior — OK. Evaluar si agregar validación de campos mínimos (al menos N° OC).
- [ ] Regenerar PDF de presupuestos viejos (pre-Drive) y subirlos a Drive retroactivamente — los 12 de prueba de agosto 2026 están perdidos, no urgente.

## Pipeline — funcionalidades pendientes

- [ ] **Indicador de días sin respuesta** en cards Enviados — mostrar cuántos días pasaron desde la fecha del presupuesto para que el operador sepa qué hacer seguimiento.
- [ ] **Historial de acciones** por presupuesto — registro de cuándo cambió de estado y quién lo hizo (preparación para multi-usuario).
- [ ] **Notificación** cuando un presupuesto lleva N días sin respuesta (email o banner en dashboard).

## Decisiones de negocio (pendientes de definición)

- [ ] ¿El número de OC lo genera el sistema o lo ingresa el operador copiando el que manda el cliente? → **Confirmado**: lo ingresa el operador desde la OC del cliente.
- [ ] ¿Cuál es el límite mensual de facturación actual? (para configurar la alerta futura)
- [ ] ¿Facturación electrónica AFIP? (módulo más complejo, a decidir si entra en el alcance)
- [ ] ¿Los técnicos van a tener acceso al sistema para ver sus tareas asignadas, o solo lo ve el programador?
- [ ] ¿Los 15 mantenimientos mensuales tienen cliente/fecha/frecuencia definidos para precargarlos?

## Módulo Agenda de Mantenimientos — pendientes técnicos

- [ ] **Drag & drop en modo Manual**: por ahora Manual es "click en pendiente → elegir fecha/turno en modal". El usuario no confirmó si quiere además poder arrastrar cards directo sobre la grilla.
- [ ] Confirmar si los 6 mantenimientos cargados son la lista completa o falta agregar más (el usuario dijo que sí son todos, pero originalmente se habló de "15 mantenimientos mensuales" — revisar si esa cifra vieja sigue vigente).
- [ ] Evaluar si conviene integrar la vista de mantenimientos dentro del dashboard principal (agenda actual del dashboard es un calendario de texto libre aparte) en vez de página separada `/agenda`.
- [x] **Dos UIs de mantenimientos en paralelo — resuelto (paso 1/2)**: se decidió que `/agenda` es el único lugar para editar. Paso 1 hecho: el widget del dashboard (`#agenda-mant`) perdió toda capacidad de edición (se sacó el modal, `aClickVisita`/`mmSetTurno`/`mmCerrar`/`mmAccion` y el onclick de las cards) — ahora es solo informativo (nombre, cliente, estado por color).
- [ ] **Paso 2 pendiente**: el widget del dashboard debería linkear a `/agenda` (el título "Agenda Operativa" o un botón) en vez de no hacer nada al click.
- [x] Cards del dashboard mostraban "Sem 1..4" fijas aunque el mantenimiento tenga menos visitas reales, y MCCAIN perdía una por colisión de índice — ahora muestran "Visita 1..N" según el patrón real (`aVisitasEsperadas`)
- [x] Colores de estado (verde/ámbar/rojo) no coincidían entre dashboard y `/agenda` — unificados con una sola regla en ambos lugares
- [x] Generador de WhatsApp rediseñado: soporta 2+ equipos el mismo día, cada uno con técnicos elegidos a mano y tareas desde pendientes (con un click) o texto libre
- [ ] No usar tildes/ñ en nombres de parámetros de ruta de FastAPI (`{año}` nunca matcheaba en runtime aunque aparecía en el schema — usar `{anio}`, `{numero}`, etc.)
- [ ] No usar comas dentro de strings guardados en Sheets vía `USER_ENTERED` si el valor podría parecer numérico (Sheets locale es-AR las interpreta como separador de miles) — usar `;` o forzar texto con comilla inicial.
- [x] **Bug grave: semana que cruza de mes perdía los datos del mes siguiente** — `cargar()` solo pedía un mes (el del miércoles de la semana visible), así que jueves/viernes de la semana quedaban vacíos si ya eran del mes siguiente. Ahora se piden todos los meses que toque la semana y se mergean. Reproducido y confirmado en vivo con la semana real 28/09-2/10/2026.
- [x] "Arrastrado" seguía marcado como tal aunque ya tuviera fecha asignada (el filtro no miraba `fecha_real`) — corregido en `cargar_agenda_completa`.
- [x] Texto libre del generador de WhatsApp no se guardaba en ningún lado — ahora se agrega al "trabajo libre" del día al confirmar. Limitación conocida: sacarlo del compositor no revierte el texto ya guardado en la celda (hay que editarla a mano si hace falta).
- [x] **Dos calendarios de texto libre sin unificar — resuelto**: `/agenda` guardaba todo bajo `turno="libre"` (un campo por día) mientras el dashboard solo lee `turno="manana"`/`"tarde"` — por eso el texto libre confirmado desde WhatsApp no se veía en el dashboard. Ahora `/agenda` tiene dos campos por día (☀️ Mañana / 🌙 Tarde) con las mismas claves que el dashboard. Se migró manualmente el único dato real que había bajo "libre" (nota del 5/10 de Nestor) a "manana". Confirmado en vivo en ambas pantallas.
- [x] **"Tarea de texto libre" vs "Nota extra" — separadas**: el usuario aclaró que una tarea de texto libre (cargada dentro de un equipo en el generador WS) es una tarea real, mismo nivel que un mantenimiento — no debía mezclarse con el campo general de notas Mañana/Tarde. Ahora se guarda en su propia celda (`tareas_libres`, JSON) y se ve como tarjeta propia en `/agenda` y como popup de solo texto en el dashboard. La "Nota extra" (comentario, no tarea) se persiste aparte (`nota_extra`) y se ve como ícono 📌 con popup en `/agenda`.
- [x] **Panel de WhatsApp no se limpiaba al confirmar — resuelto**: después de confirmar, el equipo recién cargado seguía ahí sin distinguirse de uno nuevo, lo que impedía en la práctica cargar un 2do equipo para el mismo día (ej. turno tarde). Ahora el panel se recarga desde lo ya guardado al confirmar, dejándolo listo para sumar otro equipo sin mezclar técnicos. Confirmado en vivo con 2 equipos reales el mismo día.
- [x] **Turno Noche (🌕) agregado**: solo existían Mañana/Tarde. Ahora hay 3 turnos en todos lados (selector del generador WS, modal de mantenimiento, mensaje, imagen, campo de notas de `/agenda`, fila "N" en el dashboard). De paso se corrigió un bug en `wsBuildModel()` que perdía el turno "noche" (lo colapsaba a "mañana" en el mensaje/imagen aunque se guardara bien).
- [x] **Bug grave #4 — tareas recargadas con el mes global en vez del real**: `wsPoblarDesdeDia()` etiquetaba las tareas de mantenimiento con el mes "general" de la página en vez del mes real de la visita guardada. Se volvió visible tras el fix del panel-se-limpia-al-confirmar (corre en cada confirmación). No llegó a corromper datos reales (verificado), pero cualquier acción futura sobre esas tareas habría apuntado al mes equivocado. Corregido usando `v.año`/`v.mes`. El botón "Confirmar tareas" también avisa "Nada para confirmar" en vez de no reaccionar cuando no hay nada pendiente.
- [x] **Equipos del generador WS indistinguibles visualmente**: se reprodujo el flujo de "cargar 2do equipo" en vivo y los datos se mantenían separados correctamente — el problema era que los bloques se veían iguales entre sí. Ahora cada uno muestra "EQUIPO N — técnicos" y un borde de color distinto.
- [x] **Mantenimientos invisibles en el calendario del dashboard — resuelto de verdad**: un ícono con tooltip no alcanzaba (feedback del usuario: "son las tareas que van a hacer ese día... no podemos dejar el calendario vacío"). Ahora el mantenimiento se muestra como ficha real dentro de la celda M/T/N correspondiente (color según estado), no como algo que hay que descubrir pasando el cursor.
- [x] **Densidad de info en el calendario del dashboard**: comparado con su planilla Excel vieja (mucho más densa), el usuario pidió más contenido visible por celda. Las fichas de mantenimiento ahora muestran "NOMBRE — Técnicos" (antes solo el nombre), con salto de línea en vez de corte con "…". Las tareas de texto libre ya se mostraban con el mismo estilo de ficha visible (fix anterior).
- [x] **Botones del generador de WhatsApp simplificados**: se sacó "Copiar mensaje" (texto plano) y se renombró "Copiar como imagen" a "Copiar mensaje" — la imagen es lo único que se copia y envía ahora.
- [x] **Ficha de texto libre sin equipo visible + dato viejo corrupto encontrado**: la ficha mostraba solo la tarea, sin el equipo (ahora sí, "tarea — EQUIPO"). Al revisar los datos reales se encontró que dos tareas del 19/10 tenían guardado `"CAMILO + PABLO + MATIAS + NACHO"` como equipo (los 4 técnicos mezclados) — esto confirma retroactivamente el bug de "equipo de 4 mezclado" reportado antes: era un dato ya corrupto de antes de los fixes de esta sesión (numeración de equipos, separación visual), no un bug vigente. Se corrigió el dato a mano a "MATIAS + NACHO".
- [x] **Bug grave #2: mantenimiento reprogramado a otro mes no se veía en el mes destino** (ej. de septiembre reprogramado al 5/10 — invisible en el dashboard de octubre). Arreglado en `cargar_agenda_completa` incluyendo filas de otro mes de origen cuya fecha_real caiga en el mes pedido. Confirmado en vivo.
- [ ] Edge case conocido sin resolver: si se reprograma un mantenimiento a otro mes y DESPUÉS se corre "Completar mes" sobre ese mes destino para el mismo slot, puede quedar una fila nativa duplicada compitiendo con la reprogramada. Poco frecuente, no resuelto a propósito (evitar mover filas físicamente entre meses y arriesgar colisiones).
- [x] Grilla semanal de `/agenda` pasaba por alto sábado y domingo (solo lun-vie) — el operador trabaja fines de semana seguido. Ahora muestra 7 días, y el selector de día del generador de WhatsApp también los incluye.
- [x] Dato corrupto: 4 mantenimientos tenían una visita con `semana` fuera de su patrón real (semana=4 en mantenimientos cuyo patrón es "1;3" o "3") — restos de pruebas previas al fix de las comas en Sheets. Corregidas las 4 filas.
- [x] Agregado botón "Quitar — enviar a pendientes sin fecha" en el modal principal de `/agenda` — antes no había forma de desasignar una tarea ya cargada en la grilla, solo marcarla realizado/vencido/cambiar fecha.
- [x] **Tareas libres "pegadas" — no se podían borrar**: `wsQuitarTarea()` solo revertía el backend para tareas de tipo "mant"; una tarea libre ya confirmada se sacaba de la vista pero reaparecía al reabrir el día (seguía guardada en `tareas_libres`). Ahora cada tarea libre carga su índice real dentro del array guardado (`_rawIdx`) y al quitarla se reescribe el array sin ese elemento.
- [x] **Botón "Confirmar tareas" sin hacer nada**: era consecuencia del bug anterior — las tareas ya estaban confirmadas, por eso no había nada que confirmar. El botón ya avisaba "Nada para confirmar" (ver bug #4 arriba), pero no se veía porque el fix vivía en un commit que no había llegado a producción (ver nota de proceso más abajo).
- [x] **Tareas libres de un equipo "no aparecían" en el dashboard**: sí se guardaban bien, pero se dibujaban como un ícono de 10px que exigía pasar el mouse para leer el texto — invisible en la práctica. Ahora se muestran como chip con texto (`.libre-chip`), igual que los mantenimientos.
- [x] **Borrado directo de una tarea libre desde su propia tarjeta**: se agregó una ✕ en cada tarjeta `.lcard` de la grilla semanal (con confirmación antes de borrar) — mejor flujo que tener que ir hasta el panel de WhatsApp para sacarla.
- [x] Dropdown de día del generador de WhatsApp — fue y volvió: se restringió a "desde mañana" (no programar en el pasado), después se amplió a "últimos 7 días + futuro" (para poder reabrir y editar tareas ya cargadas), y finalmente volvió a "desde HOY en adelante" porque el borrado directo con ✕ en la tarjeta (punto anterior) resuelve la edición de días pasados sin tener que mezclar pasado en este selector — se navega con las flechas de semana (‹ ›) en su lugar.
- [ ] **Visualización del calendario del dashboard poco adaptable**: al tener 3 turnos (M/T/N) y varias tareas apiladas, las celdas se ven "mini". La grilla es una `<table>` HTML real, así que toda la fila comparte altura entre los 7 días de la semana — si un día tiene 4 tareas, esa fila crece para todos aunque el resto esté vacío. Para que cada celda crezca/achique de forma independiente habría que migrar de `<table>` a CSS Grid, un cambio grande (1500+ líneas, toca painting de colores, click-to-edit, drag, feriados). **Decisión: no se hace por ahora** — queda anotado como mejora cosmética, no urgente.

### Nota de proceso — commits sin pushear
El 2026-10-13 se detectó que un fix ya hecho y commiteado localmente nunca llegó a `gestion.gateway.com.ar` porque el commit no se había pusheado a `origin/master`. El usuario probó en vivo y "seguía todo igual" — no era que el fix estuviera mal, es que nunca se desplegó. **Regla a partir de ahora: después de cada fix, hacer `git push` (con confirmación del usuario) antes de pedirle que verifique en el sitio en vivo.** Además, no hay ningún archivo de config de deploy (`render.yaml`, `Procfile`, Dockerfile, GitHub Actions) en el repo — el deploy parece estar configurado manualmente en el panel del hosting, no se pudo confirmar si hay auto-deploy desde `origin/master`.

## Módulos nuevos — por arrancar

- [ ] **Autenticación Google Login**: control de acceso con roles (operador, facturación, etc.)

---

## Resueltos ✓

- [x] **Remitos**: campos "Orden de Compra Nº" / "Atte." dedicados en el formulario (antes había que escribirlos a mano como ítem suelto) — se agregan automáticamente como últimas filas del detalle si se completan. Marca de agua (ícono Gateway, alpha 0.18 tras ajuste en vivo) agregada al PDF. (2026-11-23)
- [x] **Popup de aviso de novedades en el dashboard**: modal al abrir `/` avisando que remitos ya tiene OC+Atte y marca de agua, con casilla "No volver a mostrar" (persiste en `localStorage`, clave versionada para poder reusar el mecanismo con el próximo aviso). (2026-11-24)
- [x] **Marca de agua de remitos — ajuste final + fix estético**: opacidad subida de 0.06 a 0.14 ("de normal no se ve") y finalmente a 0.18 a pedido explícito del usuario. De paso, columna "CANTIDAD" que se partía en dos líneas por falta de ancho — corregida. (2026-11-23/24)
- [x] **4ta vista del dashboard: "Clientes como raíz"**: panel lateral de clientes (ordenado por antigüedad del pendiente más viejo, no alfabético — decisión de diseño explícita pedida por el usuario), filtra el kanban existente sin tocar nada del backend ni de las tarjetas. Colapsable al elegir cliente, agregado como 4ta opción del selector de vistas de arriba (con popup de descripción al pasar el cursor en los 4 íconos). (2026-11-27/28)
- [x] **Fix: contador de columna no reflejaba el filtro por cliente**: los encabezados de columna (ej. "87") no bajaban al filtrar por cliente. Ahora se recalculan al filtrar y al volver a "Todos". (2026-11-28)
- [x] **Fix: el filtro de cliente no afectaba a Rechazados**: esas tarjetas viven fuera del `.kanban` y no tenían `data-cliente` — quedaban siempre visibles sin importar el cliente elegido. Agregado el atributo y ampliado el filtro para incluirlas; el contador del acordeón "Rechazados (N)" también se actualiza. Aviso de novedades actualizado para mencionar la nueva vista. (2026-11-28)
- [x] **Fix: el badge "vencidos" tampoco respetaba el filtro de cliente**: se calculaba una sola vez al cargar la página sobre todas las tarjetas, sin importar si después quedaban ocultas por el filtro. Ahora se recalcula solo con las tarjetas visibles. (2026-11-28)
- [x] **Panel de clientes disponible en las 4 vistas (no solo en "Clientes como raíz")**: primer intento lo ocultó fuera de la vista 4 por error — el usuario aclaró que tiene que verse siempre, el único ajuste real era que en la vista 2 ("mitad y mitad" con la agenda) el panel arranque colapsado (a un chip) para no robarle ancho, en vez de aparecer apretado al costado. El filtro de cliente elegido ahora persiste al cambiar de vista (antes se reseteaba). De paso se corrigió que el panel quedaba colapsado para siempre después de visitar la vista 2 una vez — ahora se re-expande solo al entrar a cualquier otra vista (salvo que ya haya un cliente elegido). (2026-11-28)
- [x] **Envío de presupuestos por mail — implementado y confirmado en producción (pendiente solo la aprobación de Postmark, ver 🔴 arriba)**: pedido del operador para no tener que pasar a Outlook/webmail a mano. No es un módulo aparte: es un paso más de la propia creación del presupuesto. Cada cliente puede tener varios emails guardados (con etiqueta opcional, ej. "Compras"). Al apretar "Generar PDF" (o "Actualizar PDF" al editar), además de descargarse el PDF como siempre, aparece un modal "¿Enviar el presupuesto por mail?" con los destinatarios guardados de ese cliente precargados como chips — se puede escribir para filtrar esa lista (autocomplete tipo el buscador de clientes), abrir un desplegable "▾ todos" para ver todos sin filtrar, sacar algún chip, o escribir un mail nuevo (si no matchea ninguno guardado, ofrece "+ Agregar y guardarlo para este cliente", que lo suma a la ficha del cliente en la misma hoja de Sheets). El envío es por la API HTTP de Postmark (ver abajo por qué no Brevo ni SMTP directo) y deja además una copia en la carpeta "Sent" del buzón por IMAP APPEND. Se puede "Omitir" sin mandar nada. Además se dejó un botón "✉ Mail" en el kanban (presupuestos Enviados) como atajo para reenviar más tarde sin tener que regenerar el PDF. Todo gateado por variables de entorno — mientras no estén cargadas, muestra un error claro en vez de fallar silenciosamente. (2026-11-30/2026-12-01)
- [x] **Mail: migración de Brevo a Postmark** — Brevo agrega un link de "Darse de baja" a todos los mails (incluso transaccionales) en planes no-Enterprise; Postmark no. Dominio re-autenticado (DKIM + Return-Path) en Postmark+DonWeb. (2026-12-08/09)
- [x] **Mail: responder dentro del hilo del mail original del cliente** — headers `In-Reply-To`/`References` + "RE: " en el asunto; el operador elige de un listado (últimos 7 días de Entrada, pre-filtrado por palabra clave del cliente, con búsqueda libre de fallback en toda la bandeja) a qué mail original responde. Mismo listado y mismos campos (Asunto/Mensaje editables) en los dos modales de enviar mail de la app. (2026-12-14/16)
- [x] **Fix: remitente invisible en la lista de mails originales** — `esc()` no escapaba `<`/`>`, y el remitente viene con formato `<direccion@dominio>`; el navegador lo descartaba al interpretarlo como etiqueta HTML inválida. (2026-12-16/17)
- [x] **Fix: presupuesto nuevo caía en USD por default en vez de ARS** — `GET /nuevo` pasaba `"USD"` como default de moneda cuando no se pedía ninguna por query string. (2026-12-17)
- [x] **Fix: borrar un presupuesto no eliminaba el PDF de Drive** — `codigo_cliente` llegaba mal formateado (`"C-0001"` en vez del número) a la función que busca el archivo en Drive, y después el service account no tenía permiso para mandar a la papelera un archivo subido por el OAuth del usuario real. (2026-12-17)
- [x] Hosting: Render free plan — `gestion.gateway.com.ar` live
- [x] Google Sheets como DB — Service Account configurado, todas las hojas activas
- [x] Google Drive como almacenamiento persistente — PDFs subidos automáticamente por cliente
- [x] API del dólar: dolarapi.com (oficial=billete, mayorista=divisa), cache 30 min
- [x] Pipeline completo Enviado→Aprobado→Facturado→Cobrado con popups y Drive upload
- [x] Kanban dashboard con dot verde/rojo para estado de cobro
- [x] Hojas Sheets: `historial` (+ columnas OC), `facturas` (nueva)
- [x] Editar OC desde cards Aprobados sin cambiar de estado
- [x] Módulo Agenda de Mantenimientos: vista semanal, modo Automático/Manual, auto-validación día a día, arrastre de pendientes entre meses, generador de mensaje WhatsApp — LIVE en `/agenda` (2026-09-27)
- [x] Navegación "volver al inicio" unificada en las 7 pantallas del sistema (logo + etiqueta "‹ Inicio")
- [x] Dashboard: scroll independiente por columna en vista-2 (agenda | presupuestos) — antes scrolleaba todo junto
- [x] Dashboard: modal propio para mantenimientos (reemplaza `prompt()` nativo) — fecha, turno, Realizado/Guardar/Desmarcar
- [x] `/agenda`: dropdown de WhatsApp arranca desde mañana; input de fecha del modal no permite fechas pasadas (`min=hoy`)
- [x] Scroll de vista-2 (definitivo): la altura fija no descontaba el alto de la barra de post-its — ahora se calcula por JS y se recalcula en cada cambio
- [x] Layout de mantenimientos del dashboard: de columna angosta lateral a fila horizontal debajo del calendario, a todo el ancho
- [x] Etiqueta "Dashboard" unificada bajo el logo en las 7 pantallas (antes "‹ Inicio")
- [x] Limpiado dato corrupto: TBAR CCTV sem 1 tenía fecha "2016" guardada por error, quedaba siempre en verde
- [x] Nav tab que iba a "/" decía "Presupuestos", renombrado a "Dashboard" en las 6 pantallas
- [x] Etiqueta chica bajo el logo sacada del dashboard (redundante con el tab activo); se mantiene en las otras 6
- [x] Logo de Clientes y Nuevo Presupuesto usaba `logo.png` (fondo negro, desentonaba) — unificado a `logo-gateway.jpeg`
- [x] **Bug grave #3**: "Quitar"/cualquier acción del modal fallaba en visitas prestadas de otro mes de origen (creaba fila fantasma en el mes equivocado, la original quedaba intacta). Arreglado con `modalOrigen` guardando el año/mes real. Confirmado en vivo.
- [x] Mensaje de WhatsApp ahora lleva un marco visual (estrellas + título, sin el emoji de calendario que confundía) para destacarse del resto del chat
- [x] Generador de imagen "tipo cartel" para WhatsApp: fondo claro, logo de Gateway, tareas en grilla simétrica de 2 columnas, copia directo al portapapeles (o descarga como respaldo)
- [x] Imagen de agenda: encabezado reordenado — fecha arriba y más grande (resalta más), "📅🔧 AGENDA DEL DÍA" abajo en azul

---
*Última actualización: 2026-12-17 (mail: migrado de Brevo a Postmark por el link de "Darse de baja" forzado; agregada respuesta dentro del hilo del mail original con listado de últimos 7 días + búsqueda libre de fallback; pendiente solo la aprobación de Postmark para enviar a dominios externos; fixes: remitente invisible en la lista de originales, presupuesto nuevo cayendo en USD por default, y borrado de presupuesto sin eliminar el PDF de Drive)*
