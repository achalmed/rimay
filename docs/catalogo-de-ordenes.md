# Catálogo de órdenes del asistente

> GENERADO por `python -m rimay.catalogo --aplicar` desde el registro real de órdenes; no editar a mano.
> Sirve igual para los temas de Telegram y para los temas del chat de Qillqa: un solo motor responde en los dos.

## 1. Cómo se usa

- **Sintaxis.** `/orden dato`: la orden, un espacio y el dato que pide (un número, un nombre, una fecha). Lo que va
  después de la orden en la columna «Sintaxis» es un ejemplo del dato; las órdenes sin dato se escriben solas.
- **Fechas.** `hoy`, `mañana`, `lunes`, `12/11`, `2026-11-12`; horas `15:30` o `3 pm`. Si una fecha es ambigua, el
  asistente pregunta en vez de adivinar.
- **Personas.** Por su usuario (`@rosa`) o por su nombre; si hay varias que coinciden, el asistente lista las opciones
  con botones.
- **Dónde responde.** En el mismo tema donde se preguntó. Lo que se pide en el chat de Qillqa se responde en el chat de
  Qillqa y no se copia a Telegram, y al revés.
- **Ayuda en cada tema.** `/ayuda` muestra solo las órdenes de ese tema (las que hacen un cambio, aparte, en
  «Gestionar»); `/menu` las da como botones. La lista de todas, `/comandos`, vive en el tema *Qillqa · Novedades y
  tutoriales*: en los demás temas solo dice dónde está, para no llenar el tema.
- **Sin «/».** En el tema *Consultas rápidas* se puede escribir la pregunta con palabras («recibidos del congreso»,
  «mis tareas»). En los demás temas, solo si se le habla al asistente («bot, …», «qillqa, …», o respondiendo a un
  mensaje suyo); así la conversación del equipo nunca se toma por una orden.

## 2. Permisos

| quién | qué puede |
|---|---|
| cuenta del equipo vinculada | consultar todo lo que su rol le deja ver en Qillqa y **gestionar con confirmación** |
| cuenta sin vincular a Qillqa | solo consultas generales; para gestionar, el administrador la vincula |
| invitado | no usa el asistente |
| administrador | además, las órdenes de administración (`/admin_…`, `/operaciones`) |

Los permisos se comprueban en cada orden, no solo al vincular la cuenta, y cada módulo vuelve a validar lo suyo: lo
que la web no deja hacer a una persona, el asistente tampoco.

## 3. Flujos

### 3.1 Consulta

1. La persona escribe la orden (o pulsa un botón del asistente).
2. El asistente lee el dato en su módulo y responde en el mismo tema, con botones para lo siguiente (abrir la ficha,
   ver el PDF, la orden que suele seguir) y, si se pidió, el PDF, el CSV o el gráfico adjunto.
3. Si el módulo no está disponible o aún no tiene esa capacidad, lo dice con claridad; nunca muestra un error técnico.

### 3.2 Gestión con confirmación

1. La persona pide el cambio: `/asignar_recibido 128 @rosa`.
2. El asistente **no cambia nada todavía**: responde «Confirme el cambio» con el resumen exacto y dos botones,
   **Confirmar** y **Cancelar**.
3. Solo puede confirmar **quien lo pidió** (o un administrador). La confirmación vence a los **10 minutos** y vale
   **una sola vez**.
4. Al confirmar, el módulo hace el cambio con sus propias reglas (las mismas de la web) y el asistente responde con el
   resultado; los botones desaparecen en todas las pantallas.
5. Cada operación queda registrada (quién, qué orden, módulo, registro, resultado): pendiente, hecha, cancelada,
   vencida, rechazada o fallida. El administrador la ve con `/operaciones`.

### 3.3 Formulario guiado

1. Una orden que gestiona y llega sin sus datos (por ejemplo `/nueva_tarea` sola) responde qué falta, con un ejemplo.
2. La **respuesta** de la misma persona a ese mensaje (citándolo en Telegram; respondiendo en la web), en el mismo
   tema y dentro de 10 minutos, completa la orden y sigue al paso 2 de la gestión con confirmación.
3. `cancelar` cierra el formulario.

### 3.4 Lo que nunca se hace desde el chat

Firmar, numerar, aprobar una revisión que numera, eliminar, enviar un documento oficial, publicar contenido oficial y
generar el informe de la Semana de representación. Para eso el asistente indica dónde se hace en Qillqa.

### 3.5 Los avisos automáticos no son órdenes

Lo que el sistema publica solo en cada tema (un recibido nuevo, la programación del día, un documento que cambia de
paso) sale de los módulos cuando ocurre algo real. Un reinicio de Qillqa no publica nada en los temas.

## 4. El menú «/» de Telegram

Telegram admite un solo menú «/» por grupo: **no permite un menú distinto por tema**. Por eso hay dos menús:

- **En el grupo**, uno corto con lo que sirve en todos los temas: `/menu` (botones con las órdenes del tema donde se
  escribe), `/ayuda` (las órdenes del tema, explicadas), `/buscar`, `/resumen` y `/cancelar`.
- **En el chat privado con el bot**, el completo: una selección de cada módulo (Telegram rechaza los menús muy largos).

Todas las órdenes funcionan igual aunque no aparezcan en el menú: se escriben, o se eligen con `/menu`. Las respuestas
van sin sangrías y sin citar el mensaje al que contestan. La columna «Menú
«/»» de la §7 se refiere al menú del chat privado.

**Cifras:** 232 órdenes, 171 alias, 38 que gestionan con confirmación, 6 de administración y 89 en el menú «/» de Telegram.

## 5. Órdenes por tema

Cada tema lista las órdenes que sirven allí; el detalle de cada una está en la §7. Las de la §6 sirven en cualquier tema.

### Equipo

#### General (`general`)

Lo que es de todos: avisos de la entidad, coordinación del día.

| orden | qué hace | tipo |
|---|---|---|
| [`/aviso`](#orden-aviso) | Publicar un aviso a todos | administración · gestiona |
| [`/avisos`](#orden-avisos) | Avisos vigentes | consulta |
| [`/equipo`](#orden-equipo) | El equipo y sus cargos | consulta |
| [`/novedades`](#orden-novedades) | Novedades de Qillqa | consulta |
| [`/resumen_equipo`](#orden-resumen-equipo) | Lo abierto de cada persona | consulta |
| [`/tutorial`](#orden-tutorial) | Cómo se hace algo en Qillqa | consulta |
| [`/abrir`](#orden-abrir) | Enlace a un registro en Qillqa | consulta |
| [`/menu`](#orden-menu) | Órdenes de este tema | consulta |
| [`/perfil`](#orden-perfil) | Mi cuenta | consulta |
| [`/permisos`](#orden-permisos) | Lo que puedo hacer desde el chat | consulta |
| [`/resumen`](#orden-resumen) | Resumen del día | consulta |
| [`/start`](#orden-start) | Bienvenida | consulta |

#### Coordinación del equipo (`coordinacion`)

La coordinación del día a día: quién hace qué, turnos y pedidos rápidos entre el equipo.

| orden | qué hace | tipo |
|---|---|---|
| [`/contacto`](#orden-contacto) | Buscar en el directorio | consulta |
| [`/responsable`](#orden-responsable) | Autoridades de una institución | consulta |
| [`/avisos`](#orden-avisos) | Avisos vigentes | consulta |
| [`/equipo`](#orden-equipo) | El equipo y sus cargos | consulta |
| [`/resumen_equipo`](#orden-resumen-equipo) | Lo abierto de cada persona | consulta |
| [`/abrir`](#orden-abrir) | Enlace a un registro en Qillqa | consulta |
| [`/menu`](#orden-menu) | Órdenes de este tema | consulta |
| [`/perfil`](#orden-perfil) | Mi cuenta | consulta |
| [`/permisos`](#orden-permisos) | Lo que puedo hacer desde el chat | consulta |
| [`/resumen`](#orden-resumen) | Resumen del día | consulta |
| [`/start`](#orden-start) | Bienvenida | consulta |

#### Directorio y contactos (`directorio`)

Contactos de autoridades, instituciones y del equipo; /contacto busca en el Directorio de Qillqa.

| orden | qué hace | tipo |
|---|---|---|
| [`/contacto`](#orden-contacto) | Buscar en el directorio | consulta |
| [`/contacto_actualizar`](#orden-contacto-actualizar) | Corregir la ficha de un contacto | gestiona (con confirmación) |
| [`/contacto_agregar`](#orden-contacto-agregar) | Agregar un contacto al directorio | gestiona (con confirmación) |
| [`/contactos`](#orden-contactos) | Mis contactos favoritos | consulta |
| [`/entidad`](#orden-entidad) | Ficha de una institución | consulta |
| [`/persona`](#orden-persona) | Ficha de una persona del directorio | consulta |
| [`/responsable`](#orden-responsable) | Autoridades de una institución | consulta |

#### Qillqa · Novedades y tutoriales (`qillqa-novedades`)

Lo nuevo de Qillqa en cada actualización y las guías para usarlo (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/novedades`](#orden-novedades) | Novedades de Qillqa | consulta |
| [`/tutorial`](#orden-tutorial) | Cómo se hace algo en Qillqa | consulta |
| [`/version`](#orden-version) | Versión de Qillqa | consulta |
| [`/comandos`](#orden-comandos) | Todas las órdenes | consulta |

### Mesa de Partes

#### Recibidos · Nacional (`recibidos`)

Lo que llega de entidades, organizaciones, empresas y personas de fuera de la región y espera respuesta (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/accion_caso`](#orden-accion-caso) | Registrar una acción en un caso | gestiona (con confirmación) |
| [`/acciones`](#orden-acciones) | Acciones pendientes de los casos | consulta |
| [`/archivar_recibido`](#orden-archivar-recibido) | Archivar un recibido | gestiona (con confirmación) |
| [`/asignar_recibido`](#orden-asignar-recibido) | Asignar un recibido | gestiona (con confirmación) |
| [`/casos`](#orden-casos) | Casos abiertos | consulta |
| [`/clasificar`](#orden-clasificar) | Clasificar la atención de un recibido | gestiona (con confirmación) |
| [`/materia`](#orden-materia) | Cambiar la materia de un recibido | gestiona (con confirmación) |
| [`/misrecibidos`](#orden-misrecibidos) | Mis recibidos por atender | consulta |
| [`/nota_recibido`](#orden-nota-recibido) | Anotar en un recibido | gestiona (con confirmación) |
| [`/pdf`](#orden-pdf) | PDF de un recibido | consulta |
| [`/pendientes`](#orden-pendientes) | Lo que espera atención y su plazo | consulta |
| [`/plazo_recibido`](#orden-plazo-recibido) | Cambiar el plazo de un recibido | gestiona (con confirmación) |
| [`/reabrir_recibido`](#orden-reabrir-recibido) | Reabrir un recibido | gestiona (con confirmación) |
| [`/recibido`](#orden-recibido) | Ficha de un recibido | consulta |
| [`/recibidos`](#orden-recibidos) | Recibidos de este tema | consulta |
| [`/recibidos_csv`](#orden-recibidos-csv) | Recibidos en CSV | consulta |
| [`/recientes`](#orden-recientes) | Lo último que llegó | consulta |
| [`/registrar_recibido`](#orden-registrar-recibido) | Cómo registrar un recibido | consulta |
| [`/sinresponsable`](#orden-sinresponsable) | Recibidos sin responsable | consulta |
| [`/std`](#orden-std) | Buscar un recibido por su n.º STD | consulta |
| [`/vencidos`](#orden-vencidos) | Recibidos vencidos | consulta |
| [`/vencimientos`](#orden-vencimientos) | Lo vencido y lo que vence en 7 días | consulta |
| [`/vincular_atencion`](#orden-vincular-atencion) | Un documento nuestro atiende el recibido | gestiona (con confirmación) |
| [`/vincular_respuesta`](#orden-vincular-respuesta) | El recibido responde a un documento nuestro | gestiona (con confirmación) |
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |

#### Recibidos · Región (`recibidos-region`)

Lo que envía quien tiene su sede en la región y espera respuesta (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/accion_caso`](#orden-accion-caso) | Registrar una acción en un caso | gestiona (con confirmación) |
| [`/acciones`](#orden-acciones) | Acciones pendientes de los casos | consulta |
| [`/archivar_recibido`](#orden-archivar-recibido) | Archivar un recibido | gestiona (con confirmación) |
| [`/asignar_recibido`](#orden-asignar-recibido) | Asignar un recibido | gestiona (con confirmación) |
| [`/casos`](#orden-casos) | Casos abiertos | consulta |
| [`/clasificar`](#orden-clasificar) | Clasificar la atención de un recibido | gestiona (con confirmación) |
| [`/materia`](#orden-materia) | Cambiar la materia de un recibido | gestiona (con confirmación) |
| [`/misrecibidos`](#orden-misrecibidos) | Mis recibidos por atender | consulta |
| [`/nota_recibido`](#orden-nota-recibido) | Anotar en un recibido | gestiona (con confirmación) |
| [`/pdf`](#orden-pdf) | PDF de un recibido | consulta |
| [`/pendientes`](#orden-pendientes) | Lo que espera atención y su plazo | consulta |
| [`/plazo_recibido`](#orden-plazo-recibido) | Cambiar el plazo de un recibido | gestiona (con confirmación) |
| [`/reabrir_recibido`](#orden-reabrir-recibido) | Reabrir un recibido | gestiona (con confirmación) |
| [`/recibido`](#orden-recibido) | Ficha de un recibido | consulta |
| [`/recibidos`](#orden-recibidos) | Recibidos de este tema | consulta |
| [`/recibidos_csv`](#orden-recibidos-csv) | Recibidos en CSV | consulta |
| [`/recientes`](#orden-recientes) | Lo último que llegó | consulta |
| [`/registrar_recibido`](#orden-registrar-recibido) | Cómo registrar un recibido | consulta |
| [`/sinresponsable`](#orden-sinresponsable) | Recibidos sin responsable | consulta |
| [`/std`](#orden-std) | Buscar un recibido por su n.º STD | consulta |
| [`/vencidos`](#orden-vencidos) | Recibidos vencidos | consulta |
| [`/vencimientos`](#orden-vencimientos) | Lo vencido y lo que vence en 7 días | consulta |
| [`/vincular_atencion`](#orden-vincular-atencion) | Un documento nuestro atiende el recibido | gestiona (con confirmación) |
| [`/vincular_respuesta`](#orden-vincular-respuesta) | El recibido responde a un documento nuestro | gestiona (con confirmación) |
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |

#### Recibidos · En físico (`recibidos-fisico`)

Lo que llegó impreso, confirmado por quien lo registró (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/accion_caso`](#orden-accion-caso) | Registrar una acción en un caso | gestiona (con confirmación) |
| [`/acciones`](#orden-acciones) | Acciones pendientes de los casos | consulta |
| [`/archivar_recibido`](#orden-archivar-recibido) | Archivar un recibido | gestiona (con confirmación) |
| [`/asignar_recibido`](#orden-asignar-recibido) | Asignar un recibido | gestiona (con confirmación) |
| [`/casos`](#orden-casos) | Casos abiertos | consulta |
| [`/clasificar`](#orden-clasificar) | Clasificar la atención de un recibido | gestiona (con confirmación) |
| [`/materia`](#orden-materia) | Cambiar la materia de un recibido | gestiona (con confirmación) |
| [`/misrecibidos`](#orden-misrecibidos) | Mis recibidos por atender | consulta |
| [`/nota_recibido`](#orden-nota-recibido) | Anotar en un recibido | gestiona (con confirmación) |
| [`/pdf`](#orden-pdf) | PDF de un recibido | consulta |
| [`/pendientes`](#orden-pendientes) | Lo que espera atención y su plazo | consulta |
| [`/plazo_recibido`](#orden-plazo-recibido) | Cambiar el plazo de un recibido | gestiona (con confirmación) |
| [`/reabrir_recibido`](#orden-reabrir-recibido) | Reabrir un recibido | gestiona (con confirmación) |
| [`/recibido`](#orden-recibido) | Ficha de un recibido | consulta |
| [`/recibidos`](#orden-recibidos) | Recibidos de este tema | consulta |
| [`/recibidos_csv`](#orden-recibidos-csv) | Recibidos en CSV | consulta |
| [`/recientes`](#orden-recientes) | Lo último que llegó | consulta |
| [`/registrar_recibido`](#orden-registrar-recibido) | Cómo registrar un recibido | consulta |
| [`/sinresponsable`](#orden-sinresponsable) | Recibidos sin responsable | consulta |
| [`/std`](#orden-std) | Buscar un recibido por su n.º STD | consulta |
| [`/vencidos`](#orden-vencidos) | Recibidos vencidos | consulta |
| [`/vencimientos`](#orden-vencimientos) | Lo vencido y lo que vence en 7 días | consulta |
| [`/vincular_atencion`](#orden-vincular-atencion) | Un documento nuestro atiende el recibido | gestiona (con confirmación) |
| [`/vincular_respuesta`](#orden-vincular-respuesta) | El recibido responde a un documento nuestro | gestiona (con confirmación) |
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |

#### Recibidos · Internos (Congreso) (`recibidos-congreso`)

Lo que envían las dependencias del propio Congreso, por su membrete y su firma: Oficialía Mayor, Mesa Directiva, comisiones, despachos y oficinas (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/accion_caso`](#orden-accion-caso) | Registrar una acción en un caso | gestiona (con confirmación) |
| [`/acciones`](#orden-acciones) | Acciones pendientes de los casos | consulta |
| [`/archivar_recibido`](#orden-archivar-recibido) | Archivar un recibido | gestiona (con confirmación) |
| [`/asignar_recibido`](#orden-asignar-recibido) | Asignar un recibido | gestiona (con confirmación) |
| [`/casos`](#orden-casos) | Casos abiertos | consulta |
| [`/clasificar`](#orden-clasificar) | Clasificar la atención de un recibido | gestiona (con confirmación) |
| [`/materia`](#orden-materia) | Cambiar la materia de un recibido | gestiona (con confirmación) |
| [`/misrecibidos`](#orden-misrecibidos) | Mis recibidos por atender | consulta |
| [`/nota_recibido`](#orden-nota-recibido) | Anotar en un recibido | gestiona (con confirmación) |
| [`/pdf`](#orden-pdf) | PDF de un recibido | consulta |
| [`/pendientes`](#orden-pendientes) | Lo que espera atención y su plazo | consulta |
| [`/plazo_recibido`](#orden-plazo-recibido) | Cambiar el plazo de un recibido | gestiona (con confirmación) |
| [`/reabrir_recibido`](#orden-reabrir-recibido) | Reabrir un recibido | gestiona (con confirmación) |
| [`/recibido`](#orden-recibido) | Ficha de un recibido | consulta |
| [`/recibidos`](#orden-recibidos) | Recibidos de este tema | consulta |
| [`/recibidos_csv`](#orden-recibidos-csv) | Recibidos en CSV | consulta |
| [`/recientes`](#orden-recientes) | Lo último que llegó | consulta |
| [`/registrar_recibido`](#orden-registrar-recibido) | Cómo registrar un recibido | consulta |
| [`/sinresponsable`](#orden-sinresponsable) | Recibidos sin responsable | consulta |
| [`/std`](#orden-std) | Buscar un recibido por su n.º STD | consulta |
| [`/vencidos`](#orden-vencidos) | Recibidos vencidos | consulta |
| [`/vencimientos`](#orden-vencimientos) | Lo vencido y lo que vence en 7 días | consulta |
| [`/vincular_atencion`](#orden-vincular-atencion) | Un documento nuestro atiende el recibido | gestiona (con confirmación) |
| [`/vincular_respuesta`](#orden-vincular-respuesta) | El recibido responde a un documento nuestro | gestiona (con confirmación) |
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |

#### Recibidos atendidos (`recibidos-atendidos`)

Lo que llegó a Mesa de Partes y ya se respondió (lo publica el sistema; sale de «Recibidos por atender»).

| orden | qué hace | tipo |
|---|---|---|
| [`/accion_caso`](#orden-accion-caso) | Registrar una acción en un caso | gestiona (con confirmación) |
| [`/acciones`](#orden-acciones) | Acciones pendientes de los casos | consulta |
| [`/archivar_recibido`](#orden-archivar-recibido) | Archivar un recibido | gestiona (con confirmación) |
| [`/asignar_recibido`](#orden-asignar-recibido) | Asignar un recibido | gestiona (con confirmación) |
| [`/casos`](#orden-casos) | Casos abiertos | consulta |
| [`/clasificar`](#orden-clasificar) | Clasificar la atención de un recibido | gestiona (con confirmación) |
| [`/materia`](#orden-materia) | Cambiar la materia de un recibido | gestiona (con confirmación) |
| [`/misrecibidos`](#orden-misrecibidos) | Mis recibidos por atender | consulta |
| [`/nota_recibido`](#orden-nota-recibido) | Anotar en un recibido | gestiona (con confirmación) |
| [`/pdf`](#orden-pdf) | PDF de un recibido | consulta |
| [`/pendientes`](#orden-pendientes) | Lo que espera atención y su plazo | consulta |
| [`/plazo_recibido`](#orden-plazo-recibido) | Cambiar el plazo de un recibido | gestiona (con confirmación) |
| [`/reabrir_recibido`](#orden-reabrir-recibido) | Reabrir un recibido | gestiona (con confirmación) |
| [`/recibido`](#orden-recibido) | Ficha de un recibido | consulta |
| [`/recibidos`](#orden-recibidos) | Recibidos de este tema | consulta |
| [`/recibidos_csv`](#orden-recibidos-csv) | Recibidos en CSV | consulta |
| [`/recientes`](#orden-recientes) | Lo último que llegó | consulta |
| [`/registrar_recibido`](#orden-registrar-recibido) | Cómo registrar un recibido | consulta |
| [`/sinresponsable`](#orden-sinresponsable) | Recibidos sin responsable | consulta |
| [`/std`](#orden-std) | Buscar un recibido por su n.º STD | consulta |
| [`/vencidos`](#orden-vencidos) | Recibidos vencidos | consulta |
| [`/vencimientos`](#orden-vencimientos) | Lo vencido y lo que vence en 7 días | consulta |
| [`/vincular_atencion`](#orden-vincular-atencion) | Un documento nuestro atiende el recibido | gestiona (con confirmación) |
| [`/vincular_respuesta`](#orden-vincular-respuesta) | El recibido responde a un documento nuestro | gestiona (con confirmación) |
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |

#### Notificaciones · Plazos (`atendidos-agendados`)

Los recibidos que vencieron sin respuesta, juntos en un resumen por pasada (lo publica el sistema). Lo agendado va a «Agenda».

| orden | qué hace | tipo |
|---|---|---|
| [`/accion_caso`](#orden-accion-caso) | Registrar una acción en un caso | gestiona (con confirmación) |
| [`/acciones`](#orden-acciones) | Acciones pendientes de los casos | consulta |
| [`/archivar_recibido`](#orden-archivar-recibido) | Archivar un recibido | gestiona (con confirmación) |
| [`/asignar_recibido`](#orden-asignar-recibido) | Asignar un recibido | gestiona (con confirmación) |
| [`/casos`](#orden-casos) | Casos abiertos | consulta |
| [`/clasificar`](#orden-clasificar) | Clasificar la atención de un recibido | gestiona (con confirmación) |
| [`/materia`](#orden-materia) | Cambiar la materia de un recibido | gestiona (con confirmación) |
| [`/misrecibidos`](#orden-misrecibidos) | Mis recibidos por atender | consulta |
| [`/nota_recibido`](#orden-nota-recibido) | Anotar en un recibido | gestiona (con confirmación) |
| [`/pdf`](#orden-pdf) | PDF de un recibido | consulta |
| [`/pendientes`](#orden-pendientes) | Lo que espera atención y su plazo | consulta |
| [`/plazo_recibido`](#orden-plazo-recibido) | Cambiar el plazo de un recibido | gestiona (con confirmación) |
| [`/reabrir_recibido`](#orden-reabrir-recibido) | Reabrir un recibido | gestiona (con confirmación) |
| [`/recibido`](#orden-recibido) | Ficha de un recibido | consulta |
| [`/recibidos`](#orden-recibidos) | Recibidos de este tema | consulta |
| [`/recibidos_csv`](#orden-recibidos-csv) | Recibidos en CSV | consulta |
| [`/recientes`](#orden-recientes) | Lo último que llegó | consulta |
| [`/registrar_recibido`](#orden-registrar-recibido) | Cómo registrar un recibido | consulta |
| [`/sinresponsable`](#orden-sinresponsable) | Recibidos sin responsable | consulta |
| [`/std`](#orden-std) | Buscar un recibido por su n.º STD | consulta |
| [`/vencidos`](#orden-vencidos) | Recibidos vencidos | consulta |
| [`/vencimientos`](#orden-vencimientos) | Lo vencido y lo que vence en 7 días | consulta |
| [`/vincular_atencion`](#orden-vincular-atencion) | Un documento nuestro atiende el recibido | gestiona (con confirmación) |
| [`/vincular_respuesta`](#orden-vincular-respuesta) | El recibido responde a un documento nuestro | gestiona (con confirmación) |
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |

#### Atendidos · Para conocimiento (`atendidos-conocimiento`)

Lo recibido que se leyó y se archivó sin respuesta (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/accion_caso`](#orden-accion-caso) | Registrar una acción en un caso | gestiona (con confirmación) |
| [`/acciones`](#orden-acciones) | Acciones pendientes de los casos | consulta |
| [`/archivar_recibido`](#orden-archivar-recibido) | Archivar un recibido | gestiona (con confirmación) |
| [`/asignar_recibido`](#orden-asignar-recibido) | Asignar un recibido | gestiona (con confirmación) |
| [`/casos`](#orden-casos) | Casos abiertos | consulta |
| [`/clasificar`](#orden-clasificar) | Clasificar la atención de un recibido | gestiona (con confirmación) |
| [`/materia`](#orden-materia) | Cambiar la materia de un recibido | gestiona (con confirmación) |
| [`/misrecibidos`](#orden-misrecibidos) | Mis recibidos por atender | consulta |
| [`/nota_recibido`](#orden-nota-recibido) | Anotar en un recibido | gestiona (con confirmación) |
| [`/pdf`](#orden-pdf) | PDF de un recibido | consulta |
| [`/pendientes`](#orden-pendientes) | Lo que espera atención y su plazo | consulta |
| [`/plazo_recibido`](#orden-plazo-recibido) | Cambiar el plazo de un recibido | gestiona (con confirmación) |
| [`/reabrir_recibido`](#orden-reabrir-recibido) | Reabrir un recibido | gestiona (con confirmación) |
| [`/recibido`](#orden-recibido) | Ficha de un recibido | consulta |
| [`/recibidos`](#orden-recibidos) | Recibidos de este tema | consulta |
| [`/recibidos_csv`](#orden-recibidos-csv) | Recibidos en CSV | consulta |
| [`/recientes`](#orden-recientes) | Lo último que llegó | consulta |
| [`/registrar_recibido`](#orden-registrar-recibido) | Cómo registrar un recibido | consulta |
| [`/sinresponsable`](#orden-sinresponsable) | Recibidos sin responsable | consulta |
| [`/std`](#orden-std) | Buscar un recibido por su n.º STD | consulta |
| [`/vencidos`](#orden-vencidos) | Recibidos vencidos | consulta |
| [`/vencimientos`](#orden-vencimientos) | Lo vencido y lo que vence en 7 días | consulta |
| [`/vincular_atencion`](#orden-vincular-atencion) | Un documento nuestro atiende el recibido | gestiona (con confirmación) |
| [`/vincular_respuesta`](#orden-vincular-respuesta) | El recibido responde a un documento nuestro | gestiona (con confirmación) |
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |

### Documentos

#### Borradores y revisión (`borradores`)

Lo que pasa a revisión u observado (lo publica el sistema) y los borradores que se comentan entre todos.

| orden | qué hace | tipo |
|---|---|---|
| [`/a_revision`](#orden-a-revision) | Mandar un documento a revisión | gestiona (con confirmación) |
| [`/doc_aprobar_revision`](#orden-doc-aprobar-revision) | Aprobar revisión (se hace en Qillqa) | consulta |
| [`/doc_eliminar`](#orden-doc-eliminar) | Eliminar (se hace en Qillqa) | consulta |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/enrevision`](#orden-enrevision) | Documentos en revisión | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/observar`](#orden-observar) | Observar un documento | gestiona (con confirmación) |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |
| [`/reasignar`](#orden-reasignar) | Encargar un documento a otra persona | gestiona (con confirmación) |

#### Documentos listos (`documentos-listos`)

Lo firmado, listo para enviar (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/doc_enviar`](#orden-doc-enviar) | Envío oficial (se hace en Qillqa) | consulta |
| [`/doc_solicitar_firma`](#orden-doc-solicitar-firma) | Firmar (se hace en Qillqa) | consulta |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |
| [`/porenviar`](#orden-porenviar) | Documentos por enviar | consulta |
| [`/porfirmar`](#orden-porfirmar) | Documentos por firmar | consulta |
| [`/reasignar`](#orden-reasignar) | Encargar un documento a otra persona | gestiona (con confirmación) |

#### Documentos enviados (`documentos-enviados`)

Lo que salió de la entidad (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/actuacion`](#orden-actuacion) | Anotar una gestión de seguimiento | gestiona (con confirmación) |
| [`/doc_enviar`](#orden-doc-enviar) | Envío oficial (se hace en Qillqa) | consulta |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/documentos_de`](#orden-documentos-de) | Documentos dirigidos a una entidad | consulta |
| [`/enseguimiento`](#orden-enseguimiento) | Enviados en seguimiento | consulta |
| [`/enviados`](#orden-enviados) | Documentos enviados | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/observar`](#orden-observar) | Observar un documento | gestiona (con confirmación) |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |

#### Seguimiento de documentos (`seguimiento`)

Actuaciones del seguimiento y respuestas a lo enviado (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/actuacion`](#orden-actuacion) | Anotar una gestión de seguimiento | gestiona (con confirmación) |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/documentos_de`](#orden-documentos-de) | Documentos dirigidos a una entidad | consulta |
| [`/enseguimiento`](#orden-enseguimiento) | Enviados en seguimiento | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/observar`](#orden-observar) | Observar un documento | gestiona (con confirmación) |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |
| [`/pedidos_info`](#orden-pedidos-info) | Pedidos de información | consulta |
| [`/reasignar`](#orden-reasignar) | Encargar un documento a otra persona | gestiona (con confirmación) |
| [`/respuestas`](#orden-respuestas) | Documentos ya respondidos | consulta |
| [`/seguimiento_vencido`](#orden-seguimiento-vencido) | Seguimiento con plazo vencido | consulta |

#### Respuestas · Del Congreso (`respuestas-congreso`)

Lo que contestan las oficinas del Congreso a los documentos que les enviamos (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/actuacion`](#orden-actuacion) | Anotar una gestión de seguimiento | gestiona (con confirmación) |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/documentos_de`](#orden-documentos-de) | Documentos dirigidos a una entidad | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |
| [`/respuesta_congreso`](#orden-respuesta-congreso) | Respuestas del Congreso | consulta |
| [`/respuestas`](#orden-respuestas) | Documentos ya respondidos | consulta |

#### Respuestas · De entidades externas (`respuestas-externas`)

Lo que contestan las entidades de fuera del Congreso a nuestros oficios, mientras el despacho lo atiende (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/actuacion`](#orden-actuacion) | Anotar una gestión de seguimiento | gestiona (con confirmación) |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/documentos_de`](#orden-documentos-de) | Documentos dirigidos a una entidad | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |
| [`/respuesta_externa`](#orden-respuesta-externa) | Respuestas de entidades externas | consulta |
| [`/respuestas`](#orden-respuestas) | Documentos ya respondidos | consulta |

#### Respuestas · Pedidos de información (`respuestas-pedidos`)

Las respuestas a nuestros pedidos de información: atiende, atiende en parte, deriva o pide prórroga (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/actuacion`](#orden-actuacion) | Anotar una gestión de seguimiento | gestiona (con confirmación) |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/documentos_de`](#orden-documentos-de) | Documentos dirigidos a una entidad | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |
| [`/pedidos_info`](#orden-pedidos-info) | Pedidos de información | consulta |
| [`/respuestas`](#orden-respuestas) | Documentos ya respondidos | consulta |

#### Documentos (`documentos`)

Oficios numerados, firmados y enviados (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/doc_eliminar`](#orden-doc-eliminar) | Eliminar (se hace en Qillqa) | consulta |
| [`/documento`](#orden-documento) | Ficha de un documento | consulta |
| [`/documento_anexos`](#orden-documento-anexos) | Anexos de un documento | consulta |
| [`/documento_cargo`](#orden-documento-cargo) | Cargo de recepción de un documento | consulta |
| [`/documento_historial`](#orden-documento-historial) | Historial de un documento | consulta |
| [`/documento_relacionados`](#orden-documento-relacionados) | Documentos relacionados | consulta |
| [`/documentos`](#orden-documentos) | Tablero de documentos | consulta |
| [`/documentos_csv`](#orden-documentos-csv) | Documentos en CSV | consulta |
| [`/documentos_de`](#orden-documentos-de) | Documentos dirigidos a una entidad | consulta |
| [`/enrevision`](#orden-enrevision) | Documentos en revisión | consulta |
| [`/enseguimiento`](#orden-enseguimiento) | Enviados en seguimiento | consulta |
| [`/enviados`](#orden-enviados) | Documentos enviados | consulta |
| [`/esperanrespuesta`](#orden-esperanrespuesta) | Enviados que esperan respuesta | consulta |
| [`/expediente`](#orden-expediente) | Un documento por su expediente o n.º STD | consulta |
| [`/misdocumentos`](#orden-misdocumentos) | Mis documentos | consulta |
| [`/pdf_documento`](#orden-pdf-documento) | PDF de un documento | consulta |
| [`/porenviar`](#orden-porenviar) | Documentos por enviar | consulta |
| [`/porfirmar`](#orden-porfirmar) | Documentos por firmar | consulta |
| [`/reasignar`](#orden-reasignar) | Encargar un documento a otra persona | gestiona (con confirmación) |
| [`/seguimiento_vencido`](#orden-seguimiento-vencido) | Seguimiento con plazo vencido | consulta |

### Agenda

#### Programación del día (`programacion`)

Cada mañana, las actividades del día (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/cancelar_actividad`](#orden-cancelar-actividad) | Cancelar una actividad | gestiona (con confirmación) |
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/dia`](#orden-dia) | Agenda de un día | consulta |
| [`/evento`](#orden-evento) | Ficha de una actividad | consulta |
| [`/hoy`](#orden-hoy) | Agenda de hoy | consulta |
| [`/manana`](#orden-manana) | Agenda de mañana | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/programacion`](#orden-programacion) | Programación del día | consulta |
| [`/reprogramar`](#orden-reprogramar) | Cambiar fecha u hora de una actividad | gestiona (con confirmación) |
| [`/semana`](#orden-semana) | Agenda de 7 días | consulta |
| [`/sesiones`](#orden-sesiones) | Sesiones del Pleno y comisiones | consulta |

#### Agenda (`agenda`)

Eventos agendados y recordatorios (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/cancelar_actividad`](#orden-cancelar-actividad) | Cancelar una actividad | gestiona (con confirmación) |
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/confirmar_reunion`](#orden-confirmar-reunion) | Confirmar una reunión | gestiona (con confirmación) |
| [`/dia`](#orden-dia) | Agenda de un día | consulta |
| [`/evento`](#orden-evento) | Ficha de una actividad | consulta |
| [`/hoy`](#orden-hoy) | Agenda de hoy | consulta |
| [`/manana`](#orden-manana) | Agenda de mañana | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/porconfirmar`](#orden-porconfirmar) | Lo que espera confirmación | consulta |
| [`/programacion`](#orden-programacion) | Programación del día | consulta |
| [`/rechazar_reunion`](#orden-rechazar-reunion) | Descartar una solicitud de reunión | gestiona (con confirmación) |
| [`/reprogramar`](#orden-reprogramar) | Cambiar fecha u hora de una actividad | gestiona (con confirmación) |
| [`/reuniones`](#orden-reuniones) | Reuniones de los próximos 7 días | consulta |
| [`/semana`](#orden-semana) | Agenda de 7 días | consulta |
| [`/solicitar_reunion`](#orden-solicitar-reunion) | Pedir una reunión | gestiona (con confirmación) |
| [`/sesiones`](#orden-sesiones) | Sesiones del Pleno y comisiones | consulta |

#### Solicitudes de reunión (`solicitudes-reunion`)

Quién pide reunirse con el despacho y para qué; lo que se confirma pasa a la Agenda.

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/confirmar_reunion`](#orden-confirmar-reunion) | Confirmar una reunión | gestiona (con confirmación) |
| [`/evento`](#orden-evento) | Ficha de una actividad | consulta |
| [`/hoy`](#orden-hoy) | Agenda de hoy | consulta |
| [`/manana`](#orden-manana) | Agenda de mañana | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/porconfirmar`](#orden-porconfirmar) | Lo que espera confirmación | consulta |
| [`/rechazar_reunion`](#orden-rechazar-reunion) | Descartar una solicitud de reunión | gestiona (con confirmación) |
| [`/reprogramar`](#orden-reprogramar) | Cambiar fecha u hora de una actividad | gestiona (con confirmación) |
| [`/reuniones`](#orden-reuniones) | Reuniones de los próximos 7 días | consulta |
| [`/semana`](#orden-semana) | Agenda de 7 días | consulta |
| [`/solicitar_reunion`](#orden-solicitar-reunion) | Pedir una reunión | gestiona (con confirmación) |

#### Reuniones y acuerdos (`reuniones`)

Documentos, actas y acuerdos después de cada reunión.

| orden | qué hace | tipo |
|---|---|---|
| [`/cancelar_actividad`](#orden-cancelar-actividad) | Cancelar una actividad | gestiona (con confirmación) |
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/confirmar_reunion`](#orden-confirmar-reunion) | Confirmar una reunión | gestiona (con confirmación) |
| [`/dia`](#orden-dia) | Agenda de un día | consulta |
| [`/evento`](#orden-evento) | Ficha de una actividad | consulta |
| [`/hoy`](#orden-hoy) | Agenda de hoy | consulta |
| [`/manana`](#orden-manana) | Agenda de mañana | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/porconfirmar`](#orden-porconfirmar) | Lo que espera confirmación | consulta |
| [`/rechazar_reunion`](#orden-rechazar-reunion) | Descartar una solicitud de reunión | gestiona (con confirmación) |
| [`/reprogramar`](#orden-reprogramar) | Cambiar fecha u hora de una actividad | gestiona (con confirmación) |
| [`/reuniones`](#orden-reuniones) | Reuniones de los próximos 7 días | consulta |
| [`/semana`](#orden-semana) | Agenda de 7 días | consulta |
| [`/solicitar_reunion`](#orden-solicitar-reunion) | Pedir una reunión | gestiona (con confirmación) |

#### Tareas del equipo (`tareas`)

Cada tarea que se asigna a alguien del equipo, con su responsable y su plazo (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/hoy`](#orden-hoy) | Agenda de hoy | consulta |
| [`/manana`](#orden-manana) | Agenda de mañana | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/semana`](#orden-semana) | Agenda de 7 días | consulta |
| [`/asignar`](#orden-asignar) | Asignar una tarea | gestiona (con confirmación) |
| [`/avance`](#orden-avance) | Anotar un avance en una tarea | gestiona (con confirmación) |
| [`/completar`](#orden-completar) | Marcar una tarea como hecha | gestiona (con confirmación) |
| [`/enespera`](#orden-enespera) | Tareas en espera | consulta |
| [`/mistareas`](#orden-mistareas) | Mis tareas abiertas | consulta |
| [`/nueva_tarea`](#orden-nueva-tarea) | Crear una tarea | gestiona (con confirmación) |
| [`/plazo_tarea`](#orden-plazo-tarea) | Cambiar el plazo de una tarea | gestiona (con confirmación) |
| [`/plazos`](#orden-plazos) | Tareas que vencen pronto | consulta |
| [`/reabrir_tarea`](#orden-reabrir-tarea) | Reabrir una tarea hecha o cancelada | gestiona (con confirmación) |
| [`/tarea`](#orden-tarea) | Ficha de una tarea | consulta |
| [`/tareas`](#orden-tareas) | Tareas del equipo | consulta |
| [`/vencidas`](#orden-vencidas) | Tareas vencidas | consulta |

#### Plazos por vencer (`plazos`)

Cada mañana, lo que vence hoy y en los próximos días: recibidos y tareas (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/hoy`](#orden-hoy) | Agenda de hoy | consulta |
| [`/manana`](#orden-manana) | Agenda de mañana | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/semana`](#orden-semana) | Agenda de 7 días | consulta |
| [`/asignar`](#orden-asignar) | Asignar una tarea | gestiona (con confirmación) |
| [`/avance`](#orden-avance) | Anotar un avance en una tarea | gestiona (con confirmación) |
| [`/completar`](#orden-completar) | Marcar una tarea como hecha | gestiona (con confirmación) |
| [`/enespera`](#orden-enespera) | Tareas en espera | consulta |
| [`/mistareas`](#orden-mistareas) | Mis tareas abiertas | consulta |
| [`/nueva_tarea`](#orden-nueva-tarea) | Crear una tarea | gestiona (con confirmación) |
| [`/plazo_tarea`](#orden-plazo-tarea) | Cambiar el plazo de una tarea | gestiona (con confirmación) |
| [`/plazos`](#orden-plazos) | Tareas que vencen pronto | consulta |
| [`/reabrir_tarea`](#orden-reabrir-tarea) | Reabrir una tarea hecha o cancelada | gestiona (con confirmación) |
| [`/tarea`](#orden-tarea) | Ficha de una tarea | consulta |
| [`/tareas`](#orden-tareas) | Tareas del equipo | consulta |
| [`/vencidas`](#orden-vencidas) | Tareas vencidas | consulta |

### Legislativo

#### Pleno (`pleno`)

Sesiones del Pleno: agenda, citaciones y votaciones (lo agendado como Pleno lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/pls`](#orden-pls) | Proyectos del Congreso | consulta |
| [`/sesiones`](#orden-sesiones) | Sesiones del Pleno y comisiones | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |

#### Comisiones (`comisiones`)

Un canal por comisión: citaciones, agendas, dictámenes y acuerdos.

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/pls`](#orden-pls) | Proyectos del Congreso | consulta |
| [`/sesiones`](#orden-sesiones) | Sesiones del Pleno y comisiones | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |

#### Proyectos de ley (`proyectos`)

Partes aprobadas, fases hechas.

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/antecedentes`](#orden-antecedentes) | Antecedentes en el Congreso | consulta |
| [`/aprobar_parte`](#orden-aprobar-parte) | Aprobar una parte (se hace en Qillqa) | consulta |
| [`/observar_parte`](#orden-observar-parte) | Observar una parte de un proyecto | gestiona (con confirmación) |
| [`/parecidos`](#orden-parecidos) | Proyectos parecidos | consulta |
| [`/partes`](#orden-partes) | Partes de un proyecto y su estado | consulta |
| [`/proyecto`](#orden-proyecto) | Ficha de un proyecto de ley | consulta |
| [`/proyectos`](#orden-proyectos) | Proyectos de ley de la entidad | consulta |
| [`/proyectos_pendientes`](#orden-proyectos-pendientes) | Proyectos en trabajo | consulta |
| [`/proyectos_tema`](#orden-proyectos-tema) | Proyectos sobre un tema | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |

#### Análisis de proposiciones legislativas (`analisis-pl`)

Los proyectos que llegan para opinión, firma, adhesión o patrocinio: quién propone, qué pide y para cuándo (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/antecedentes`](#orden-antecedentes) | Antecedentes en el Congreso | consulta |
| [`/parecidos`](#orden-parecidos) | Proyectos parecidos | consulta |
| [`/pls`](#orden-pls) | Proyectos del Congreso | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |

#### Bancada (`bancada`)

La bancada: acuerdos, posiciones, votaciones y comunicados que se coordinan.

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/pls`](#orden-pls) | Proyectos del Congreso | consulta |
| [`/proyecto`](#orden-proyecto) | Ficha de un proyecto de ley | consulta |
| [`/proyectos`](#orden-proyectos) | Proyectos de ley de la entidad | consulta |
| [`/proyectos_pendientes`](#orden-proyectos-pendientes) | Proyectos en trabajo | consulta |
| [`/proyectos_tema`](#orden-proyectos-tema) | Proyectos sobre un tema | consulta |
| [`/sesiones`](#orden-sesiones) | Sesiones del Pleno y comisiones | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |

#### Grupo parlamentario (`grupo-parlamentario`)

El grupo parlamentario: convocatorias, agenda, vocerías y decisiones del grupo.

| orden | qué hace | tipo |
|---|---|---|
| [`/comisiones`](#orden-comisiones) | Sesiones de comisión | consulta |
| [`/pleno`](#orden-pleno) | Sesiones del Pleno | consulta |
| [`/pls`](#orden-pls) | Proyectos del Congreso | consulta |
| [`/proyecto`](#orden-proyecto) | Ficha de un proyecto de ley | consulta |
| [`/proyectos`](#orden-proyectos) | Proyectos de ley de la entidad | consulta |
| [`/proyectos_pendientes`](#orden-proyectos-pendientes) | Proyectos en trabajo | consulta |
| [`/proyectos_tema`](#orden-proyectos-tema) | Proyectos sobre un tema | consulta |
| [`/sesiones`](#orden-sesiones) | Sesiones del Pleno y comisiones | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |

### Inteligencia Legislativa

#### Inteligencia Legislativa (`inteligencia`)

Alertas sobre las normas que citan los documentos de la entidad (derogadas, suspendidas o cambiadas) y las novedades que importan (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/acervo`](#orden-acervo) | Buscar en el acervo normativo | consulta |
| [`/alerta_normativa`](#orden-alerta-normativa) | Ficha de una alerta normativa | consulta |
| [`/alertas`](#orden-alertas) | Alertas normativas | consulta |
| [`/cerrar_alerta`](#orden-cerrar-alerta) | Cerrar una alerta normativa | gestiona (con confirmación) |
| [`/cuadernos`](#orden-cuadernos) | Cuadernos de investigación | consulta |
| [`/dejar_de_seguir`](#orden-dejar-de-seguir) | Dejar de seguir | gestiona (con confirmación) |
| [`/elperuano`](#orden-elperuano) | El Peruano de los últimos días | consulta |
| [`/norma`](#orden-norma) | Ficha de una norma | consulta |
| [`/norma_analizar`](#orden-norma-analizar) | Analizar una norma (en un cuaderno) | consulta |
| [`/normas`](#orden-normas) | Normas de El Peruano de un día | consulta |
| [`/normas_tema`](#orden-normas-tema) | Normas sobre un tema | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |
| [`/seguidas`](#orden-seguidas) | Lo que sigo | consulta |
| [`/seguir`](#orden-seguir) | Seguir una norma o un tema | gestiona (con confirmación) |

#### Inteligencia · Normas del día (`normas-del-dia`)

Las normas publicadas en El Peruano que tocan al despacho (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/acervo`](#orden-acervo) | Buscar en el acervo normativo | consulta |
| [`/alertas`](#orden-alertas) | Alertas normativas | consulta |
| [`/dejar_de_seguir`](#orden-dejar-de-seguir) | Dejar de seguir | gestiona (con confirmación) |
| [`/elperuano`](#orden-elperuano) | El Peruano de los últimos días | consulta |
| [`/norma`](#orden-norma) | Ficha de una norma | consulta |
| [`/norma_analizar`](#orden-norma-analizar) | Analizar una norma (en un cuaderno) | consulta |
| [`/normas`](#orden-normas) | Normas de El Peruano de un día | consulta |
| [`/normas_entidad`](#orden-normas-entidad) | Normas de una entidad | consulta |
| [`/normas_tema`](#orden-normas-tema) | Normas sobre un tema | consulta |
| [`/seguidas`](#orden-seguidas) | Lo que sigo | consulta |
| [`/seguir`](#orden-seguir) | Seguir una norma o un tema | gestiona (con confirmación) |

#### Inteligencia · Proyectos en el Congreso (`congreso-proyectos`)

Los proyectos de ley que el despacho sigue, cuando cambian de estado (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/antecedentes`](#orden-antecedentes) | Antecedentes en el Congreso | consulta |
| [`/parecidos`](#orden-parecidos) | Proyectos parecidos | consulta |
| [`/pls`](#orden-pls) | Proyectos del Congreso | consulta |
| [`/acervo`](#orden-acervo) | Buscar en el acervo normativo | consulta |
| [`/dejar_de_seguir`](#orden-dejar-de-seguir) | Dejar de seguir | gestiona (con confirmación) |
| [`/elperuano`](#orden-elperuano) | El Peruano de los últimos días | consulta |
| [`/norma`](#orden-norma) | Ficha de una norma | consulta |
| [`/pl`](#orden-pl) | Proyecto del Congreso por su número | consulta |
| [`/seguidas`](#orden-seguidas) | Lo que sigo | consulta |
| [`/seguir`](#orden-seguir) | Seguir una norma o un tema | gestiona (con confirmación) |

#### Inteligencia · Cuadernos de investigación (`cuadernos`)

Lo que los asesores investigan y anotan en sus cuadernos.

| orden | qué hace | tipo |
|---|---|---|
| [`/acervo`](#orden-acervo) | Buscar en el acervo normativo | consulta |
| [`/cuaderno`](#orden-cuaderno) | Cuaderno de un tema | consulta |
| [`/cuaderno_agregar`](#orden-cuaderno-agregar) | Sumar una fuente a un cuaderno | gestiona (con confirmación) |
| [`/cuaderno_buscar`](#orden-cuaderno-buscar) | Buscar en los cuadernos | consulta |
| [`/cuaderno_crear`](#orden-cuaderno-crear) | Crear un cuaderno | gestiona (con confirmación) |
| [`/cuaderno_nota`](#orden-cuaderno-nota) | Nota de un cuaderno | consulta |
| [`/cuadernos`](#orden-cuadernos) | Cuadernos de investigación | consulta |
| [`/dejar_de_seguir`](#orden-dejar-de-seguir) | Dejar de seguir | gestiona (con confirmación) |
| [`/elperuano`](#orden-elperuano) | El Peruano de los últimos días | consulta |
| [`/norma`](#orden-norma) | Ficha de una norma | consulta |
| [`/nota`](#orden-nota) | Escribir una nota en un cuaderno | gestiona (con confirmación) |
| [`/seguidas`](#orden-seguidas) | Lo que sigo | consulta |
| [`/seguir`](#orden-seguir) | Seguir una norma o un tema | gestiona (con confirmación) |

### Presupuesto y datos

#### Análisis presupuestal (`analisis-presupuestal`)

La ley de presupuesto, su ejecución y lo que el despacho analiza y pide sobre ella.

| orden | qué hace | tipo |
|---|---|---|
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |
| [`/indicador`](#orden-indicador) | Ficha de un indicador | consulta |
| [`/inversiones`](#orden-inversiones) | Inversión pública que seguimos | consulta |
| [`/observatorio`](#orden-observatorio) | Cifras del Observatorio | consulta |
| [`/presupuesto`](#orden-presupuesto) | Ejecución del presupuesto | consulta |
| [`/presupuesto_pedidos`](#orden-presupuesto-pedidos) | Respuestas presupuestales a pedidos | consulta |
| [`/presupuesto_pendientes`](#orden-presupuesto-pendientes) | Documentos presupuestales por atender | consulta |
| [`/video_indicador`](#orden-video-indicador) | Video corto de un indicador | consulta |

#### Inversión pública y CUI (`inversion-cui`)

Proyectos de inversión: pedidos de priorización, su CUI y los oficios que se envían por ellos.

| orden | qué hace | tipo |
|---|---|---|
| [`/cui`](#orden-cui) | Ficha de un proyecto de inversión (CUI) | consulta |
| [`/cui_buscar`](#orden-cui-buscar) | Buscar proyectos de inversión | consulta |
| [`/cui_crear`](#orden-cui-crear) | Crear la ficha de un CUI con los datos del MEF | gestiona (con confirmación) |
| [`/cui_distrito`](#orden-cui-distrito) | Inversiones de un distrito | consulta |
| [`/cui_documentos`](#orden-cui-documentos) | Documentos de un CUI | consulta |
| [`/cui_entidad`](#orden-cui-entidad) | Inversiones de una entidad | consulta |
| [`/cui_provincia`](#orden-cui-provincia) | Inversiones de una provincia | consulta |
| [`/inversiones`](#orden-inversiones) | Inversión pública que seguimos | consulta |
| [`/presupuesto`](#orden-presupuesto) | Ejecución del presupuesto | consulta |
| [`/video_indicador`](#orden-video-indicador) | Video corto de un indicador | consulta |

#### Observatorio (`observatorio`)

Los datos del Observatorio cuando se actualizan: presupuesto, ejecución e indicadores, con su gráfico (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/comparar`](#orden-comparar) | Comparar un indicador entre regiones | consulta |
| [`/grafico`](#orden-grafico) | Gráfico de un indicador | consulta |
| [`/indicador`](#orden-indicador) | Ficha de un indicador | consulta |
| [`/indicadores`](#orden-indicadores) | Indicadores del Observatorio | consulta |
| [`/observatorio`](#orden-observatorio) | Cifras del Observatorio | consulta |
| [`/presupuesto`](#orden-presupuesto) | Ejecución del presupuesto | consulta |
| [`/serie`](#orden-serie) | Serie de un indicador | consulta |
| [`/video_indicador`](#orden-video-indicador) | Video corto de un indicador | consulta |

### Representación

#### Semana de representación (`representacion`)

Actividades, pedidos y oficios de la Semana.

| orden | qué hace | tipo |
|---|---|---|
| [`/actas_sr`](#orden-actas-sr) | Actas de la entidad | consulta |
| [`/derivar_pedido`](#orden-derivar-pedido) | Derivar un pedido a oficio | gestiona (con confirmación) |
| [`/pedidos`](#orden-pedidos) | Pedidos de la Semana | consulta |
| [`/semanasr`](#orden-semanasr) | Semana de representación en curso | consulta |
| [`/sr_actividad`](#orden-sr-actividad) | Ficha de una actividad de la Semana | consulta |
| [`/sr_actividades`](#orden-sr-actividades) | Actividades de la Semana | consulta |
| [`/sr_informe`](#orden-sr-informe) | Informe de la Semana (se hace en Qillqa) | consulta |
| [`/sr_oficios`](#orden-sr-oficios) | Oficios de la Semana | consulta |

#### Atención ciudadana (`atencion`)

Pedidos de la ciudadanía y acceso a la información pública.

| orden | qué hace | tipo |
|---|---|---|
| [`/atenciones`](#orden-atenciones) | Atención ciudadana | consulta |
| [`/solicitud`](#orden-solicitud) | Ficha de una solicitud ciudadana | consulta |

#### Denuncias (`denuncias`)

Denuncias de la ciudadanía: cada caso, sus pruebas y lo que se hace (fiscalización, oficios).

| orden | qué hace | tipo |
|---|---|---|
| [`/denuncia`](#orden-denuncia) | Ficha de una denuncia | consulta |
| [`/denuncias`](#orden-denuncias) | Denuncias y fiscalización | consulta |

### Prensa y medios

#### Noticias (`noticias`)

Noticias locales, nacionales e internacionales (las piezas de Prensa de esa clase las publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/noticias`](#orden-noticias) | Noticias registradas | consulta |
| [`/noticias_locales`](#orden-noticias-locales) | Noticias locales y regionales | consulta |
| [`/pieza`](#orden-pieza) | Ficha de una pieza de prensa | consulta |
| [`/pieza_estado`](#orden-pieza-estado) | Cambiar el estado de una pieza | gestiona (con confirmación) |
| [`/piezas`](#orden-piezas) | Piezas de prensa | consulta |

#### Noticias · Nacionales (`noticias-nacionales`)

Lo que dicen los medios nacionales (las notas de Prensa de esa clase las publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/noticias`](#orden-noticias) | Noticias registradas | consulta |
| [`/noticias_nacionales`](#orden-noticias-nacionales) | Noticias nacionales | consulta |
| [`/pieza`](#orden-pieza) | Ficha de una pieza de prensa | consulta |
| [`/pieza_estado`](#orden-pieza-estado) | Cambiar el estado de una pieza | gestiona (con confirmación) |
| [`/piezas`](#orden-piezas) | Piezas de prensa | consulta |

#### Noticias · Internacionales (`noticias-internacionales`)

Lo de afuera que toca al despacho o al país (las notas de Prensa de esa clase las publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/noticias`](#orden-noticias) | Noticias registradas | consulta |
| [`/noticias_internacionales`](#orden-noticias-internacionales) | Noticias internacionales | consulta |
| [`/pieza`](#orden-pieza) | Ficha de una pieza de prensa | consulta |
| [`/pieza_estado`](#orden-pieza-estado) | Cambiar el estado de una pieza | gestiona (con confirmación) |
| [`/piezas`](#orden-piezas) | Piezas de prensa | consulta |

#### Prensa (`prensa`)

Piezas, publicaciones y materiales.

| orden | qué hace | tipo |
|---|---|---|
| [`/notas`](#orden-notas) | Notas de prensa y comunicados | consulta |
| [`/pieza`](#orden-pieza) | Ficha de una pieza de prensa | consulta |
| [`/pieza_estado`](#orden-pieza-estado) | Cambiar el estado de una pieza | gestiona (con confirmación) |
| [`/piezas`](#orden-piezas) | Piezas de prensa | consulta |
| [`/fotos_oficiales`](#orden-fotos-oficiales) | Fotos y videos oficiales | consulta |

#### Prensa · Diseños y piezas gráficas (`prensa-disenos`)

Publicaciones para redes con la plantilla de la marca, afiches y tarjetas: lo que sale del editor de piezas y del de fotos.

| orden | qué hace | tipo |
|---|---|---|
| [`/pieza`](#orden-pieza) | Ficha de una pieza de prensa | consulta |
| [`/pieza_estado`](#orden-pieza-estado) | Cambiar el estado de una pieza | gestiona (con confirmación) |
| [`/piezas`](#orden-piezas) | Piezas de prensa | consulta |
| [`/fotos`](#orden-fotos) | Fotos de la Mediateca | consulta |
| [`/medio`](#orden-medio) | Ficha de una foto o video | consulta |

#### Prensa · Videos editados (`prensa-videos`)

Videos terminados, con títulos, música y subtítulos: lo que sale del editor de video.

| orden | qué hace | tipo |
|---|---|---|
| [`/pieza`](#orden-pieza) | Ficha de una pieza de prensa | consulta |
| [`/pieza_estado`](#orden-pieza-estado) | Cambiar el estado de una pieza | gestiona (con confirmación) |
| [`/piezas`](#orden-piezas) | Piezas de prensa | consulta |
| [`/medio`](#orden-medio) | Ficha de una foto o video | consulta |
| [`/videos`](#orden-videos) | Videos de la Mediateca | consulta |

#### Prensa · Transmisiones en vivo (`prensa-transmisiones`)

Rótulos, pantallas y el aviso de cada transmisión (el kit de transmisiones).

Sin órdenes propias: sirven las de la §6.

#### Prensa · Entrevistas y agenda de medios (`prensa-medios`)

Entrevistas pedidas o hechas y la agenda con los medios (lo publica el sistema).

| orden | qué hace | tipo |
|---|---|---|
| [`/entrevistas`](#orden-entrevistas) | Entrevistas y agenda de medios | consulta |
| [`/pieza`](#orden-pieza) | Ficha de una pieza de prensa | consulta |
| [`/pieza_estado`](#orden-pieza-estado) | Cambiar el estado de una pieza | gestiona (con confirmación) |
| [`/piezas`](#orden-piezas) | Piezas de prensa | consulta |

#### Fotos y videos · Oficiales (`fotos-oficiales`)

El material escogido para publicar.

| orden | qué hace | tipo |
|---|---|---|
| [`/albumes`](#orden-albumes) | Álbumes de la Mediateca | consulta |
| [`/fotos`](#orden-fotos) | Fotos de la Mediateca | consulta |
| [`/fotos_oficiales`](#orden-fotos-oficiales) | Fotos y videos oficiales | consulta |
| [`/medio`](#orden-medio) | Ficha de una foto o video | consulta |
| [`/videos`](#orden-videos) | Videos de la Mediateca | consulta |

#### Fotos y videos (`fotos`)

Fotos y videos de las actividades; desde aquí se guardan en la Mediateca.

| orden | qué hace | tipo |
|---|---|---|
| [`/albumes`](#orden-albumes) | Álbumes de la Mediateca | consulta |
| [`/fotos`](#orden-fotos) | Fotos de la Mediateca | consulta |
| [`/medio`](#orden-medio) | Ficha de una foto o video | consulta |
| [`/videos`](#orden-videos) | Videos de la Mediateca | consulta |

#### Programa de radio (`radio`)

El programa de radio: temas de la semana, invitados, guion y transmisión.

Sin órdenes propias: sirven las de la §6.

### Herramientas

#### Tools · PDF (`herramientas-pdf`)

Unir, dividir, comprimir, pasar a texto (OCR) y convertir Word, Excel o imágenes a PDF.

| orden | qué hace | tipo |
|---|---|---|
| [`/a_pdf`](#orden-a-pdf) | Convertir a PDF | consulta |
| [`/herramientas`](#orden-herramientas) | Qué hace cada tema de Tools | consulta |
| [`/pdf_comprimir`](#orden-pdf-comprimir) | Comprimir un PDF | consulta |
| [`/pdf_extraer`](#orden-pdf-extraer) | Extraer páginas de un PDF | consulta |
| [`/pdf_imagenes`](#orden-pdf-imagenes) | PDF a imágenes | consulta |
| [`/pdf_info`](#orden-pdf-info) | Datos de un PDF | consulta |
| [`/pdf_ocr`](#orden-pdf-ocr) | Reconocer texto (OCR) | consulta |
| [`/pdf_pdfa`](#orden-pdf-pdfa) | PDF a PDF/A | consulta |
| [`/pdf_reparar`](#orden-pdf-reparar) | Reparar un PDF | consulta |
| [`/pdf_revisar`](#orden-pdf-revisar) | Revisar si un PDF está dañado | consulta |
| [`/pdf_separar`](#orden-pdf-separar) | Separar un PDF | consulta |
| [`/pdf_texto`](#orden-pdf-texto) | PDF a texto | consulta |
| [`/pdf_unir`](#orden-pdf-unir) | Unir PDF | consulta |
| [`/pdf_web`](#orden-pdf-web) | Optimizar un PDF para la web | consulta |
| [`/pdf_word`](#orden-pdf-word) | PDF a Word | consulta |
| [`/resultado`](#orden-resultado) | Archivos de un trabajo de Tools | consulta |
| [`/trabajo`](#orden-trabajo) | Detalle de un trabajo de Tools | consulta |
| [`/trabajos`](#orden-trabajos) | Mis trabajos de Tools | consulta |

#### Tools · Descargar video y audio (`herramientas-descargas`)

Se pega el enlace de Facebook, YouTube o TikTok y vuelve el archivo.

| orden | qué hace | tipo |
|---|---|---|
| [`/descargar`](#orden-descargar) | Descargar un video | consulta |
| [`/descargar_audio`](#orden-descargar-audio) | Descargar el audio | consulta |
| [`/herramientas`](#orden-herramientas) | Qué hace cada tema de Tools | consulta |
| [`/resultado`](#orden-resultado) | Archivos de un trabajo de Tools | consulta |
| [`/trabajo`](#orden-trabajo) | Detalle de un trabajo de Tools | consulta |
| [`/trabajos`](#orden-trabajos) | Mis trabajos de Tools | consulta |

#### Tools · Transcribir (`herramientas-transcribir`)

Audio o video a texto: entrevistas, sesiones y reuniones.

| orden | qué hace | tipo |
|---|---|---|
| [`/herramientas`](#orden-herramientas) | Qué hace cada tema de Tools | consulta |
| [`/resultado`](#orden-resultado) | Archivos de un trabajo de Tools | consulta |
| [`/subtitulos`](#orden-subtitulos) | Subtítulos de un audio o video | consulta |
| [`/trabajo`](#orden-trabajo) | Detalle de un trabajo de Tools | consulta |
| [`/trabajos`](#orden-trabajos) | Mis trabajos de Tools | consulta |
| [`/traducir_audio`](#orden-traducir-audio) | Traducir al inglés un audio o video | consulta |
| [`/transcribir`](#orden-transcribir) | Transcribir audio o video | consulta |

#### Tools · Imágenes (`herramientas-imagenes`)

Convertir, comprimir y ajustar imágenes a las medidas de las redes.

| orden | qué hace | tipo |
|---|---|---|
| [`/herramientas`](#orden-herramientas) | Qué hace cada tema de Tools | consulta |
| [`/imagen`](#orden-imagen) | Editar una imagen | consulta |
| [`/imagen_comprimir`](#orden-imagen-comprimir) | Comprimir una imagen | consulta |
| [`/imagen_convertir`](#orden-imagen-convertir) | Cambiar el formato de una imagen | consulta |
| [`/imagen_recortar`](#orden-imagen-recortar) | Recortar una imagen | consulta |
| [`/imagen_redes`](#orden-imagen-redes) | Imagen a medida para redes | consulta |
| [`/imagen_redimensionar`](#orden-imagen-redimensionar) | Cambiar la medida de una imagen | consulta |
| [`/resultado`](#orden-resultado) | Archivos de un trabajo de Tools | consulta |
| [`/trabajo`](#orden-trabajo) | Detalle de un trabajo de Tools | consulta |
| [`/trabajos`](#orden-trabajos) | Mis trabajos de Tools | consulta |

#### Consultas rápidas (`consultas`)

Las órdenes de consulta del bot (/pendientes, /hoy, /mistareas…), fuera de los demás temas.

| orden | qué hace | tipo |
|---|---|---|
| [`/abrir`](#orden-abrir) | Enlace a un registro en Qillqa | consulta |
| [`/estado`](#orden-estado) | Estado del asistente | consulta |
| [`/menu`](#orden-menu) | Órdenes de este tema | consulta |
| [`/perfil`](#orden-perfil) | Mi cuenta | consulta |
| [`/permisos`](#orden-permisos) | Lo que puedo hacer desde el chat | consulta |
| [`/resumen`](#orden-resumen) | Resumen del día | consulta |
| [`/start`](#orden-start) | Bienvenida | consulta |
| [`/version`](#orden-version) | Versión de Qillqa | consulta |
| [`/herramientas`](#orden-herramientas) | Qué hace cada tema de Tools | consulta |
| [`/resultado`](#orden-resultado) | Archivos de un trabajo de Tools | consulta |
| [`/trabajo`](#orden-trabajo) | Detalle de un trabajo de Tools | consulta |
| [`/trabajos`](#orden-trabajos) | Mis trabajos de Tools | consulta |

## 6. Órdenes que sirven en cualquier tema

| orden | qué hace | tipo |
|---|---|---|
| [`/impreso`](#orden-impreso) | ¿Se recibió impreso? | consulta |
| [`/mp_agendado_pendientes`](#orden-mp-agendado-pendientes) | Para agendar por atender | consulta |
| [`/mp_agendados`](#orden-mp-agendados) | Recibidos para agendar | consulta |
| [`/mp_congreso`](#orden-mp-congreso) | Recibidos internos (Congreso) | consulta |
| [`/mp_congreso_pendientes`](#orden-mp-congreso-pendientes) | Internos (Congreso) por atender | consulta |
| [`/mp_conocimiento`](#orden-mp-conocimiento) | Recibidos para conocimiento | consulta |
| [`/mp_fisico`](#orden-mp-fisico) | Recibidos en físico | consulta |
| [`/mp_fisico_pendientes`](#orden-mp-fisico-pendientes) | Físicos por atender | consulta |
| [`/mp_nacional`](#orden-mp-nacional) | Recibidos nacionales | consulta |
| [`/mp_nacional_pendientes`](#orden-mp-nacional-pendientes) | Nacionales por atender | consulta |
| [`/mp_region`](#orden-mp-region) | Recibidos de la región | consulta |
| [`/mp_respondidos`](#orden-mp-respondidos) | Recibidos respondidos | consulta |
| [`/rendiciones`](#orden-rendiciones) | Mis rendiciones de viáticos | consulta |
| [`/feriados`](#orden-feriados) | Feriados de los próximos 60 días | consulta |
| [`/habiles`](#orden-habiles) | Fecha tras N días hábiles | consulta |
| [`/obra`](#orden-obra) | Buscar en la biblioteca | consulta |
| [`/buscar`](#orden-buscar) | Buscar en todo Qillqa | consulta |
| [`/admin_estado`](#orden-admin-estado) | (Administración) Estado con cifras | administración |
| [`/admin_topics`](#orden-admin-topics) | (Administración) Temas y su enlace a Telegram | administración |
| [`/admin_usuario`](#orden-admin-usuario) | (Administración) Una cuenta | administración |
| [`/admin_usuarios`](#orden-admin-usuarios) | (Administración) Cuentas de Qillqa | administración |
| [`/ayuda`](#orden-ayuda) | Ayuda de este tema | consulta |
| [`/cancelar`](#orden-cancelar) | Cancelar todo lo suyo pendiente de confirmar | consulta |
| [`/operaciones`](#orden-operaciones) | Últimas operaciones desde el chat | administración |

## 7. Referencia de cada orden

Por módulo. «Archivo» es donde vive la orden y donde se cambian sus textos y su respuesta.

### 📥 Mesa de Partes

Lo que llega al despacho: qué espera atención, sus plazos y la ficha de cada recibido.

<a id="orden-accion-caso"></a>

#### `/accion_caso`

Registrar una acción en un caso

| | |
|---|---|
| Sintaxis | `/accion_caso 12 Reiterar el pedido plazo=20/11/2026` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-acciones"></a>

#### `/acciones`

Acciones pendientes de los casos

| | |
|---|---|
| Sintaxis | `/acciones mías` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «acciones pendientes», «acciones de los casos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-archivar-recibido"></a>

#### `/archivar_recibido`

Archivar un recibido

| | |
|---|---|
| Sintaxis | `/archivar_recibido 128 Duplicado` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/mp_conocimiento_archivar` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-asignar-recibido"></a>

#### `/asignar_recibido`

Asignar un recibido

| | |
|---|---|
| Sintaxis | `/asignar_recibido 128 Rosa` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/mp_nacional_derivar`, `/mp_region_derivar`, `/mp_congreso_derivar`, `/mp_fisico_derivar`, `/derivar_recibido` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-casos"></a>

#### `/casos`

Casos abiertos

| | |
|---|---|
| Sintaxis | `/casos agua` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «casos abiertos», «casos de la mesa de partes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-clasificar"></a>

#### `/clasificar`

Clasificar la atención de un recibido

| | |
|---|---|
| Sintaxis | `/clasificar 128 conocimiento` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/clasificar_recibido` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-impreso"></a>

#### `/impreso`

¿Se recibió impreso?

| | |
|---|---|
| Sintaxis | `/impreso 128 si` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-materia"></a>

#### `/materia`

Cambiar la materia de un recibido

| | |
|---|---|
| Sintaxis | `/materia 128 obra pública` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/materia_recibido` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-misrecibidos"></a>

#### `/misrecibidos`

Mis recibidos por atender

| | |
|---|---|
| Sintaxis | `/misrecibidos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «mis recibidos», «recibidos a mi cargo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-agendado-pendientes"></a>

#### `/mp_agendado_pendientes`

Para agendar por atender

| | |
|---|---|
| Sintaxis | `/mp_agendado_pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-agendados"></a>

#### `/mp_agendados`

Recibidos para agendar

| | |
|---|---|
| Sintaxis | `/mp_agendados` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-congreso"></a>

#### `/mp_congreso`

Recibidos internos (Congreso)

| | |
|---|---|
| Sintaxis | `/mp_congreso` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-congreso-pendientes"></a>

#### `/mp_congreso_pendientes`

Internos (Congreso) por atender

| | |
|---|---|
| Sintaxis | `/mp_congreso_pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-conocimiento"></a>

#### `/mp_conocimiento`

Recibidos para conocimiento

| | |
|---|---|
| Sintaxis | `/mp_conocimiento` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-fisico"></a>

#### `/mp_fisico`

Recibidos en físico

| | |
|---|---|
| Sintaxis | `/mp_fisico` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-fisico-pendientes"></a>

#### `/mp_fisico_pendientes`

Físicos por atender

| | |
|---|---|
| Sintaxis | `/mp_fisico_pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-nacional"></a>

#### `/mp_nacional`

Recibidos nacionales

| | |
|---|---|
| Sintaxis | `/mp_nacional` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-nacional-pendientes"></a>

#### `/mp_nacional_pendientes`

Nacionales por atender

| | |
|---|---|
| Sintaxis | `/mp_nacional_pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-region"></a>

#### `/mp_region`

Recibidos de la región

| | |
|---|---|
| Sintaxis | `/mp_region` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/mp_region_pendientes` |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-mp-respondidos"></a>

#### `/mp_respondidos`

Recibidos respondidos

| | |
|---|---|
| Sintaxis | `/mp_respondidos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-nota-recibido"></a>

#### `/nota_recibido`

Anotar en un recibido

| | |
|---|---|
| Sintaxis | `/nota_recibido 128 Se llamó a la entidad` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/anotar_recibido` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-pdf"></a>

#### `/pdf`

PDF de un recibido

| | |
|---|---|
| Sintaxis | `/pdf 128` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-pendientes"></a>

#### `/pendientes`

Lo que espera atención y su plazo

| | |
|---|---|
| Sintaxis | `/pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «mesa de partes», «recibidos pendientes», «por atender», «pendientes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-plazo-recibido"></a>

#### `/plazo_recibido`

Cambiar el plazo de un recibido

| | |
|---|---|
| Sintaxis | `/plazo_recibido 128 15/11/2026` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-reabrir-recibido"></a>

#### `/reabrir_recibido`

Reabrir un recibido

| | |
|---|---|
| Sintaxis | `/reabrir_recibido 128` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/mp_conocimiento_recuperar` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-recibido"></a>

#### `/recibido`

Ficha de un recibido

| | |
|---|---|
| Sintaxis | `/recibido 128` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/mp_nacional_ver`, `/mp_region_ver`, `/mp_fisico_ver`, `/mp_congreso_ver`, `/mp_respuesta_ver`, `/mp_conocimiento_ver` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-recibidos"></a>

#### `/recibidos`

Recibidos de este tema

| | |
|---|---|
| Sintaxis | `/recibidos entidad=Municipalidad estado=todos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «lista de recibidos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-recibidos-csv"></a>

#### `/recibidos_csv`

Recibidos en CSV

| | |
|---|---|
| Sintaxis | `/recibidos_csv estado=todos desde=01/11/2026` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «recibidos en csv», «exportar los recibidos», «exportar recibidos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-recientes"></a>

#### `/recientes`

Lo último que llegó

| | |
|---|---|
| Sintaxis | `/recientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «ultimos recibidos», «que llego», «recibidos recientes», «ultimos documentos que llegaron» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-registrar-recibido"></a>

#### `/registrar_recibido`

Cómo registrar un recibido

| | |
|---|---|
| Sintaxis | `/registrar_recibido` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/mp_nacional_registrar`, `/mp_region_registrar`, `/mp_fisico_registrar`, `/mp_congreso_registrar` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-sinresponsable"></a>

#### `/sinresponsable`

Recibidos sin responsable

| | |
|---|---|
| Sintaxis | `/sinresponsable` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «recibidos sin responsable», «recibidos sin asignar» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-std"></a>

#### `/std`

Buscar un recibido por su n.º STD

| | |
|---|---|
| Sintaxis | `/std 2026-0123456` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-vencidos"></a>

#### `/vencidos`

Recibidos vencidos

| | |
|---|---|
| Sintaxis | `/vencidos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «recibidos vencidos», «recibidos con plazo vencido» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-vencimientos"></a>

#### `/vencimientos`

Lo vencido y lo que vence en 7 días

| | |
|---|---|
| Sintaxis | `/vencimientos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | sí |
| También con palabras | «vencimientos», «que vence», «plazos vencidos», «por vencer» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-vincular-atencion"></a>

#### `/vincular_atencion`

Un documento nuestro atiende el recibido

| | |
|---|---|
| Sintaxis | `/vincular_atencion 128 OF-0204` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/atendido_por` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

<a id="orden-vincular-respuesta"></a>

#### `/vincular_respuesta`

El recibido responde a un documento nuestro

| | |
|---|---|
| Sintaxis | `/vincular_respuesta 128 OF-0204` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/responde_a` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/mesa.py` |

### 📑 Documentos

Lo que el despacho redacta y envía: en qué paso está cada documento y lo que espera respuesta.

<a id="orden-a-revision"></a>

#### `/a_revision`

Mandar un documento a revisión

| | |
|---|---|
| Sintaxis | `/a_revision 245 @usuario` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/doc_revision_asignar` |
| Temas | `borradores` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-actuacion"></a>

#### `/actuacion`

Anotar una gestión de seguimiento

| | |
|---|---|
| Sintaxis | `/actuacion 245 llamada: confirmaron la recepción` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/doc_seguimiento_registrar` |
| Temas | `seguimiento`, `documentos-enviados`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-doc-aprobar-revision"></a>

#### `/doc_aprobar_revision`

Aprobar revisión (se hace en Qillqa)

| | |
|---|---|
| Sintaxis | `/doc_aprobar_revision 245` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-doc-eliminar"></a>

#### `/doc_eliminar`

Eliminar (se hace en Qillqa)

| | |
|---|---|
| Sintaxis | `/doc_eliminar 245` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-doc-enviar"></a>

#### `/doc_enviar`

Envío oficial (se hace en Qillqa)

| | |
|---|---|
| Sintaxis | `/doc_enviar 245` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `documentos-listos`, `documentos-enviados` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-doc-solicitar-firma"></a>

#### `/doc_solicitar_firma`

Firmar (se hace en Qillqa)

| | |
|---|---|
| Sintaxis | `/doc_solicitar_firma 245` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/doc_firmar`, `/firmar` |
| Temas | `documentos-listos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documento"></a>

#### `/documento`

Ficha de un documento

| | |
|---|---|
| Sintaxis | `/documento 245` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/documento_estado`, `/doc_revision_ver`, `/doc_firma_ver`, `/doc_firmado`, `/doc_enviado_ver`, `/doc_seguimiento_ver`, `/respuesta_congreso_ver`, `/respuesta_externa_ver`, `/pedido_info_ver` |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documento-anexos"></a>

#### `/documento_anexos`

Anexos de un documento

| | |
|---|---|
| Sintaxis | `/documento_anexos 245` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documento-cargo"></a>

#### `/documento_cargo`

Cargo de recepción de un documento

| | |
|---|---|
| Sintaxis | `/documento_cargo 245` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/cargo_documento`, `/doc_cargo` |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documento-historial"></a>

#### `/documento_historial`

Historial de un documento

| | |
|---|---|
| Sintaxis | `/documento_historial 245` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/doc_envio_historial` |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documento-relacionados"></a>

#### `/documento_relacionados`

Documentos relacionados

| | |
|---|---|
| Sintaxis | `/documento_relacionados 245` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documentos"></a>

#### `/documentos`

Tablero de documentos

| | |
|---|---|
| Sintaxis | `/documentos estado=por_firmar desde=01/11` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | sí |
| También con palabras | «tablero de documentos», «como van los documentos», «estado de los documentos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documentos-csv"></a>

#### `/documentos_csv`

Documentos en CSV

| | |
|---|---|
| Sintaxis | `/documentos_csv estado=enviado desde=01/11` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/documento_consolidar` |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «documentos csv» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-documentos-de"></a>

#### `/documentos_de`

Documentos dirigidos a una entidad

| | |
|---|---|
| Sintaxis | `/documentos_de Municipalidad de Huanta` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `documentos-enviados`, `seguimiento`, `documentos`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-enrevision"></a>

#### `/enrevision`

Documentos en revisión

| | |
|---|---|
| Sintaxis | `/enrevision` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/doc_revision` |
| Temas | `borradores`, `documentos` |
| Menú «/» | sí |
| También con palabras | «documentos en revision», «en revision», «documentos observados» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-enseguimiento"></a>

#### `/enseguimiento`

Enviados en seguimiento

| | |
|---|---|
| Sintaxis | `/enseguimiento Gobierno Regional` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/doc_seguimiento` |
| Temas | `seguimiento`, `documentos-enviados`, `documentos` |
| Menú «/» | sí |
| También con palabras | «documentos en seguimiento» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-enviados"></a>

#### `/enviados`

Documentos enviados

| | |
|---|---|
| Sintaxis | `/enviados 01/11 10/11` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/doc_enviados` |
| Temas | `documentos-enviados`, `documentos` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-esperanrespuesta"></a>

#### `/esperanrespuesta`

Enviados que esperan respuesta

| | |
|---|---|
| Sintaxis | `/esperanrespuesta` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «esperan respuesta», «sin respuesta», «pendientes de respuesta» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-expediente"></a>

#### `/expediente`

Un documento por su expediente o n.º STD

| | |
|---|---|
| Sintaxis | `/expediente 2026-0012345` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-misdocumentos"></a>

#### `/misdocumentos`

Mis documentos

| | |
|---|---|
| Sintaxis | `/misdocumentos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | sí |
| También con palabras | «mis documentos», «mis oficios» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-observar"></a>

#### `/observar`

Observar un documento

| | |
|---|---|
| Sintaxis | `/observar 245 falta el anexo del presupuesto` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/doc_observar` |
| Temas | `borradores`, `documentos-enviados`, `seguimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-pdf-documento"></a>

#### `/pdf_documento`

PDF de un documento

| | |
|---|---|
| Sintaxis | `/pdf_documento 245` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/documento_pdf` |
| Temas | `borradores`, `documentos-listos`, `documentos-enviados`, `seguimiento`, `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-pedidos-info"></a>

#### `/pedidos_info`

Pedidos de información

| | |
|---|---|
| Sintaxis | `/pedidos_info pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `respuestas-pedidos`, `seguimiento` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-porenviar"></a>

#### `/porenviar`

Documentos por enviar

| | |
|---|---|
| Sintaxis | `/porenviar` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `documentos-listos`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «documentos por enviar», «por enviar», «falta enviar» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-porfirmar"></a>

#### `/porfirmar`

Documentos por firmar

| | |
|---|---|
| Sintaxis | `/porfirmar` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/doc_firma` |
| Temas | `documentos-listos`, `documentos` |
| Menú «/» | sí |
| También con palabras | «documentos por firmar», «por firmar», «falta firmar» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-reasignar"></a>

#### `/reasignar`

Encargar un documento a otra persona

| | |
|---|---|
| Sintaxis | `/reasignar 245 @usuario: revise el anexo` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `borradores`, `documentos-listos`, `seguimiento`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-respuesta-congreso"></a>

#### `/respuesta_congreso`

Respuestas del Congreso

| | |
|---|---|
| Sintaxis | `/respuesta_congreso` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `respuestas-congreso` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-respuesta-externa"></a>

#### `/respuesta_externa`

Respuestas de entidades externas

| | |
|---|---|
| Sintaxis | `/respuesta_externa` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `respuestas-externas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-respuestas"></a>

#### `/respuestas`

Documentos ya respondidos

| | |
|---|---|
| Sintaxis | `/respuestas externas` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `respuestas-congreso`, `respuestas-externas`, `respuestas-pedidos`, `seguimiento` |
| Menú «/» | sí |
| También con palabras | «que respuestas llegaron», «respuestas a nuestros documentos», «respuestas a nuestros oficios» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

<a id="orden-seguimiento-vencido"></a>

#### `/seguimiento_vencido`

Seguimiento con plazo vencido

| | |
|---|---|
| Sintaxis | `/seguimiento_vencido` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/doc_seguimiento_vencidos` |
| Temas | `seguimiento`, `documentos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «seguimiento vencido», «documentos vencidos sin respuesta» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/documentos.py` |

### 🗓️ Agenda

Las actividades de la entidad: hoy, mañana, la semana, el Pleno, las comisiones y lo por confirmar.

<a id="orden-cancelar-actividad"></a>

#### `/cancelar_actividad`

Cancelar una actividad

| | |
|---|---|
| Sintaxis | `/cancelar_actividad 57` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/actividad_cancelar` |
| Temas | `agenda`, `programacion`, `reuniones` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-comisiones"></a>

#### `/comisiones`

Sesiones de comisión

| | |
|---|---|
| Sintaxis | `/comisiones salud` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/comision` |
| Temas | `programacion`, `agenda`, `solicitudes-reunion`, `reuniones`, `tareas`, `plazos`, `pleno`, `comisiones`, `proyectos`, `analisis-pl`, `bancada`, `grupo-parlamentario` |
| Menú «/» | sí |
| También con palabras | «sesiones de comision» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-confirmar-reunion"></a>

#### `/confirmar_reunion`

Confirmar una reunión

| | |
|---|---|
| Sintaxis | `/confirmar_reunion 57` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/actividad_confirmar`, `/solicitud_reunion_aprobar` |
| Temas | `solicitudes-reunion`, `reuniones`, `agenda` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-dia"></a>

#### `/dia`

Agenda de un día

| | |
|---|---|
| Sintaxis | `/dia 12/11` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/agenda` |
| Temas | `agenda`, `programacion`, `reuniones` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-evento"></a>

#### `/evento`

Ficha de una actividad

| | |
|---|---|
| Sintaxis | `/evento 57` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/actividad`, `/reunion`, `/solicitud_reunion_ver` |
| Temas | `agenda`, `programacion`, `reuniones`, `solicitudes-reunion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-hoy"></a>

#### `/hoy`

Agenda de hoy

| | |
|---|---|
| Sintaxis | `/hoy` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `programacion`, `agenda`, `solicitudes-reunion`, `reuniones`, `tareas`, `plazos` |
| Menú «/» | sí |
| También con palabras | «que hay hoy», «agenda de hoy», «actividades de hoy», «hoy» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-manana"></a>

#### `/manana`

Agenda de mañana

| | |
|---|---|
| Sintaxis | `/manana` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/mañana` |
| Temas | `programacion`, `agenda`, `solicitudes-reunion`, `reuniones`, `tareas`, `plazos` |
| Menú «/» | sí |
| También con palabras | «que hay mañana», «agenda de mañana», «mañana» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-pleno"></a>

#### `/pleno`

Sesiones del Pleno

| | |
|---|---|
| Sintaxis | `/pleno 12/11` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `programacion`, `agenda`, `solicitudes-reunion`, `reuniones`, `tareas`, `plazos`, `pleno`, `comisiones`, `proyectos`, `analisis-pl`, `bancada`, `grupo-parlamentario` |
| Menú «/» | sí |
| También con palabras | «sesiones del pleno», «cuando hay pleno», «pleno» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-porconfirmar"></a>

#### `/porconfirmar`

Lo que espera confirmación

| | |
|---|---|
| Sintaxis | `/porconfirmar` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/solicitudes`, `/solicitudes_reunion`, `/reuniones_pendientes` |
| Temas | `solicitudes-reunion`, `reuniones`, `agenda` |
| Menú «/» | sí |
| También con palabras | «por confirmar», «invitaciones pendientes», «reuniones por confirmar» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-programacion"></a>

#### `/programacion`

Programación del día

| | |
|---|---|
| Sintaxis | `/programacion 12/11` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `programacion`, `agenda` |
| Menú «/» | sí |
| También con palabras | «programacion del dia» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-rechazar-reunion"></a>

#### `/rechazar_reunion`

Descartar una solicitud de reunión

| | |
|---|---|
| Sintaxis | `/rechazar_reunion 57` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/solicitud_reunion_rechazar` |
| Temas | `solicitudes-reunion`, `reuniones`, `agenda` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-reprogramar"></a>

#### `/reprogramar`

Cambiar fecha u hora de una actividad

| | |
|---|---|
| Sintaxis | `/reprogramar 57 jueves 15:00` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `agenda`, `programacion`, `reuniones`, `solicitudes-reunion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-reuniones"></a>

#### `/reuniones`

Reuniones de los próximos 7 días

| | |
|---|---|
| Sintaxis | `/reuniones 12/11` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `reuniones`, `solicitudes-reunion`, `agenda` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «proximas reuniones», «reuniones de la semana» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-semana"></a>

#### `/semana`

Agenda de 7 días

| | |
|---|---|
| Sintaxis | `/semana lunes` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/programacion_semana` |
| Temas | `programacion`, `agenda`, `solicitudes-reunion`, `reuniones`, `tareas`, `plazos` |
| Menú «/» | sí |
| También con palabras | «agenda de la semana», «que hay esta semana», «esta semana» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-solicitar-reunion"></a>

#### `/solicitar_reunion`

Pedir una reunión

| | |
|---|---|
| Sintaxis | `/solicitar_reunion lunes 10:00 Reunión con la junta vecinal` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `solicitudes-reunion`, `reuniones`, `agenda` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

### ✅ Tareas

Lo que cada persona tiene por hacer, con sus plazos.

<a id="orden-asignar"></a>

#### `/asignar`

Asignar una tarea

| | |
|---|---|
| Sintaxis | `/asignar 312 @rosa` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/tarea_asignar` |
| Temas | `tareas`, `plazos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-avance"></a>

#### `/avance`

Anotar un avance en una tarea

| | |
|---|---|
| Sintaxis | `/avance 312 Se llamó a la municipalidad` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/tarea_avance` |
| Temas | `tareas`, `plazos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-completar"></a>

#### `/completar`

Marcar una tarea como hecha

| | |
|---|---|
| Sintaxis | `/completar 312` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/tarea_completar` |
| Temas | `tareas`, `plazos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-enespera"></a>

#### `/enespera`

Tareas en espera

| | |
|---|---|
| Sintaxis | `/enespera @rosa` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `tareas`, `plazos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «tareas en espera», «tareas bloqueadas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-mistareas"></a>

#### `/mistareas`

Mis tareas abiertas

| | |
|---|---|
| Sintaxis | `/mistareas` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `tareas`, `plazos` |
| Menú «/» | sí |
| También con palabras | «mis tareas», «que tengo pendiente», «que tengo que hacer», «mis pendientes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-nueva-tarea"></a>

#### `/nueva_tarea`

Crear una tarea

| | |
|---|---|
| Sintaxis | `/nueva_tarea Llamar al gremio @rosa mañana` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/tarea_crear` |
| Temas | `tareas`, `plazos` |
| Menú «/» | sí |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-plazo-tarea"></a>

#### `/plazo_tarea`

Cambiar el plazo de una tarea

| | |
|---|---|
| Sintaxis | `/plazo_tarea 312 viernes` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/plazo_actualizar`, `/plazo_reprogramar` |
| Temas | `plazos`, `tareas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-plazos"></a>

#### `/plazos`

Tareas que vencen pronto

| | |
|---|---|
| Sintaxis | `/plazos 7` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `plazos`, `tareas` |
| Menú «/» | sí |
| También con palabras | «plazos por vencer», «proximos plazos», «proximos vencimientos de tareas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-reabrir-tarea"></a>

#### `/reabrir_tarea`

Reabrir una tarea hecha o cancelada

| | |
|---|---|
| Sintaxis | `/reabrir_tarea 312` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/tarea_reabrir` |
| Temas | `tareas`, `plazos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-tarea"></a>

#### `/tarea`

Ficha de una tarea

| | |
|---|---|
| Sintaxis | `/tarea 312` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `tareas`, `plazos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-tareas"></a>

#### `/tareas`

Tareas del equipo

| | |
|---|---|
| Sintaxis | `/tareas @rosa en curso` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/tareas_de` |
| Temas | `tareas`, `plazos` |
| Menú «/» | sí |
| También con palabras | «tareas del equipo», «tareas abiertas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

<a id="orden-vencidas"></a>

#### `/vencidas`

Tareas vencidas

| | |
|---|---|
| Sintaxis | `/vencidas @rosa` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/plazos_vencidos` |
| Temas | `plazos`, `tareas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «tareas vencidas», «tareas atrasadas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/agenda.py` |

### ⚖️ Legislativo

Los proyectos de ley de la entidad: en qué fase está cada uno y lo pendiente.

<a id="orden-antecedentes"></a>

#### `/antecedentes`

Antecedentes en el Congreso

| | |
|---|---|
| Sintaxis | `/antecedentes Ley 27444` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/analisis_antecedentes` |
| Temas | `analisis-pl`, `proyectos`, `congreso-proyectos` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-aprobar-parte"></a>

#### `/aprobar_parte`

Aprobar una parte (se hace en Qillqa)

| | |
|---|---|
| Sintaxis | `/aprobar_parte PL-2026-001` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `proyectos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-observar-parte"></a>

#### `/observar_parte`

Observar una parte de un proyecto

| | |
|---|---|
| Sintaxis | `/observar_parte PL-2026-001 2 Falta citar la norma que se modifica` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `proyectos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-parecidos"></a>

#### `/parecidos`

Proyectos parecidos

| | |
|---|---|
| Sintaxis | `/parecidos agua potable rural` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/analisis_similares`, `/proyectos_congreso_similares` |
| Temas | `analisis-pl`, `proyectos`, `congreso-proyectos` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-partes"></a>

#### `/partes`

Partes de un proyecto y su estado

| | |
|---|---|
| Sintaxis | `/partes PL-2026-001` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/proyecto_versiones`, `/proyecto_observaciones` |
| Temas | `proyectos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-pls"></a>

#### `/pls`

Proyectos del Congreso

| | |
|---|---|
| Sintaxis | `/pls agua potable` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/proposiciones`, `/proyectos_congreso` |
| Temas | `analisis-pl`, `pleno`, `comisiones`, `congreso-proyectos`, `bancada`, `grupo-parlamentario` |
| Menú «/» | sí |
| También con palabras | «proyectos del congreso» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-proyecto"></a>

#### `/proyecto`

Ficha de un proyecto de ley

| | |
|---|---|
| Sintaxis | `/proyecto PL-2026-001` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/proyecto_documentos` |
| Temas | `proyectos`, `bancada`, `grupo-parlamentario` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-proyectos"></a>

#### `/proyectos`

Proyectos de ley de la entidad

| | |
|---|---|
| Sintaxis | `/proyectos observados` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `proyectos`, `bancada`, `grupo-parlamentario` |
| Menú «/» | sí |
| También con palabras | «proyectos de ley de la entidad», «nuestros proyectos de ley», «proyectos de ley» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-proyectos-pendientes"></a>

#### `/proyectos_pendientes`

Proyectos en trabajo

| | |
|---|---|
| Sintaxis | `/proyectos_pendientes míos` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/proyecto_pendientes` |
| Temas | `proyectos`, `bancada`, `grupo-parlamentario` |
| Menú «/» | sí |
| También con palabras | «proyectos pendientes», «proyectos de ley pendientes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-proyectos-tema"></a>

#### `/proyectos_tema`

Proyectos sobre un tema

| | |
|---|---|
| Sintaxis | `/proyectos_tema agua potable` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `proyectos`, `bancada`, `grupo-parlamentario` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

<a id="orden-sesiones"></a>

#### `/sesiones`

Sesiones del Pleno y comisiones

| | |
|---|---|
| Sintaxis | `/sesiones 12/11` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `pleno`, `comisiones`, `bancada`, `grupo-parlamentario`, `agenda`, `programacion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «proximas sesiones», «sesiones de la semana» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/legislativo.py` |

### 🤝 Representación

La Semana de representación (actividades por distrito, pedidos, oficios y actas), la atención ciudadana y las denuncias.

<a id="orden-actas-sr"></a>

#### `/actas_sr`

Actas de la entidad

| | |
|---|---|
| Sintaxis | `/actas_sr SR-02` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/sr_actas` |
| Temas | `representacion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «actas de la semana de representacion», «actas de representacion» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-atenciones"></a>

#### `/atenciones`

Atención ciudadana

| | |
|---|---|
| Sintaxis | `/atenciones pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `atencion` |
| Menú «/» | sí |
| También con palabras | «atencion ciudadana», «solicitudes ciudadanas», «atenciones pendientes», «pedidos ciudadanos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-denuncia"></a>

#### `/denuncia`

Ficha de una denuncia

| | |
|---|---|
| Sintaxis | `/denuncia 128` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/denuncia_seguimiento`, `/denuncia_documentos` |
| Temas | `denuncias` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-denuncias"></a>

#### `/denuncias`

Denuncias y fiscalización

| | |
|---|---|
| Sintaxis | `/denuncias pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/fiscalizacion` |
| Temas | `denuncias` |
| Menú «/» | sí |
| También con palabras | «denuncias ciudadanas», «denuncias pendientes», «lista de denuncias», «denuncias recibidas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-derivar-pedido"></a>

#### `/derivar_pedido`

Derivar un pedido a oficio

| | |
|---|---|
| Sintaxis | `/derivar_pedido SR-02 P-003` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/sr_derivar` |
| Temas | `representacion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-pedidos"></a>

#### `/pedidos`

Pedidos de la Semana

| | |
|---|---|
| Sintaxis | `/pedidos SR-02 registrados` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/sr_pedidos` |
| Temas | `representacion` |
| Menú «/» | sí |
| También con palabras | «pedidos de la semana de representacion», «pedidos de la semana», «pedidos de representacion» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-semanasr"></a>

#### `/semanasr`

Semana de representación en curso

| | |
|---|---|
| Sintaxis | `/semanasr` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/representacion`, `/sr_semana` |
| Temas | `representacion` |
| Menú «/» | sí |
| También con palabras | «semana de representacion» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-solicitud"></a>

#### `/solicitud`

Ficha de una solicitud ciudadana

| | |
|---|---|
| Sintaxis | `/solicitud 128` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/atencion`, `/solicitud_seguimiento` |
| Temas | `atencion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-sr-actividad"></a>

#### `/sr_actividad`

Ficha de una actividad de la Semana

| | |
|---|---|
| Sintaxis | `/sr_actividad SR-02 A-01` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `representacion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-sr-actividades"></a>

#### `/sr_actividades`

Actividades de la Semana

| | |
|---|---|
| Sintaxis | `/sr_actividades Distrito Uno` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/semana_distrito`, `/sr_distrito` |
| Temas | `representacion` |
| Menú «/» | sí |
| También con palabras | «actividades por distrito», «actividades de la semana de representacion» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-sr-informe"></a>

#### `/sr_informe`

Informe de la Semana (se hace en Qillqa)

| | |
|---|---|
| Sintaxis | `/sr_informe SR-02` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/sr_reporte`, `/sr_consolidar` |
| Temas | `representacion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

<a id="orden-sr-oficios"></a>

#### `/sr_oficios`

Oficios de la Semana

| | |
|---|---|
| Sintaxis | `/sr_oficios SR-02` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/oficios_sr` |
| Temas | `representacion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «oficios de la semana de representacion», «oficios de representacion» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/representacion.py` |

### 🧠 Yachay

El acervo normativo: normas y su vigencia, proyectos del Congreso, El Peruano del día y la búsqueda en todo el acervo.

<a id="orden-acervo"></a>

#### `/acervo`

Buscar en el acervo normativo

| | |
|---|---|
| Sintaxis | `/acervo agua potable rural` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inteligencia`, `normas-del-dia`, `congreso-proyectos`, `cuadernos` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-alerta-normativa"></a>

#### `/alerta_normativa`

Ficha de una alerta normativa

| | |
|---|---|
| Sintaxis | `/alerta_normativa 12` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inteligencia` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-alertas"></a>

#### `/alertas`

Alertas normativas

| | |
|---|---|
| Sintaxis | `/alertas` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/alertas_normativas` |
| Temas | `inteligencia`, `normas-del-dia` |
| Menú «/» | sí |
| También con palabras | «alertas normativas», «normas que cambiaron», «alertas abiertas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-cerrar-alerta"></a>

#### `/cerrar_alerta`

Cerrar una alerta normativa

| | |
|---|---|
| Sintaxis | `/cerrar_alerta 12 no aplica Se revisó el oficio` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/alerta_normativa_revisar` |
| Temas | `inteligencia` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-cuaderno"></a>

#### `/cuaderno`

Cuaderno de un tema

| | |
|---|---|
| Sintaxis | `/cuaderno 4` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `cuadernos` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-cuaderno-agregar"></a>

#### `/cuaderno_agregar`

Sumar una fuente a un cuaderno

| | |
|---|---|
| Sintaxis | `/cuaderno_agregar 4 Ley 27444 \| base del análisis` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-cuaderno-buscar"></a>

#### `/cuaderno_buscar`

Buscar en los cuadernos

| | |
|---|---|
| Sintaxis | `/cuaderno_buscar agua potable` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-cuaderno-crear"></a>

#### `/cuaderno_crear`

Crear un cuaderno

| | |
|---|---|
| Sintaxis | `/cuaderno_crear Agua potable rural` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-cuaderno-nota"></a>

#### `/cuaderno_nota`

Nota de un cuaderno

| | |
|---|---|
| Sintaxis | `/cuaderno_nota 31` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-cuadernos"></a>

#### `/cuadernos`

Cuadernos de investigación

| | |
|---|---|
| Sintaxis | `/cuadernos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `cuadernos`, `inteligencia` |
| Menú «/» | sí |
| También con palabras | «cuadernos de estudio», «cuadernos de investigacion», «cuadernos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-dejar-de-seguir"></a>

#### `/dejar_de_seguir`

Dejar de seguir

| | |
|---|---|
| Sintaxis | `/dejar_de_seguir Ley 27444` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `inteligencia`, `normas-del-dia`, `congreso-proyectos`, `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-elperuano"></a>

#### `/elperuano`

El Peruano de los últimos días

| | |
|---|---|
| Sintaxis | `/elperuano` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/normas_resumen` |
| Temas | `inteligencia`, `normas-del-dia`, `congreso-proyectos`, `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «el peruano», «normas del dia», «normas de hoy» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-norma"></a>

#### `/norma`

Ficha de una norma

| | |
|---|---|
| Sintaxis | `/norma Ley 27444` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inteligencia`, `normas-del-dia`, `congreso-proyectos`, `cuadernos` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-norma-analizar"></a>

#### `/norma_analizar`

Analizar una norma (en un cuaderno)

| | |
|---|---|
| Sintaxis | `/norma_analizar Ley 27444` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inteligencia`, `normas-del-dia` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-normas"></a>

#### `/normas`

Normas de El Peruano de un día

| | |
|---|---|
| Sintaxis | `/normas 10/11` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/elperuano_dia` |
| Temas | `normas-del-dia`, `inteligencia` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-normas-entidad"></a>

#### `/normas_entidad`

Normas de una entidad

| | |
|---|---|
| Sintaxis | `/normas_entidad Ministerio de Salud` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `normas-del-dia` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-normas-tema"></a>

#### `/normas_tema`

Normas sobre un tema

| | |
|---|---|
| Sintaxis | `/normas_tema agua potable` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `normas-del-dia`, `inteligencia` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-nota"></a>

#### `/nota`

Escribir una nota en un cuaderno

| | |
|---|---|
| Sintaxis | `/nota 4 Lo que dijo la entidad sobre…` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-pl"></a>

#### `/pl`

Proyecto del Congreso por su número

| | |
|---|---|
| Sintaxis | `/pl 1234/2025-CR` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/proyecto_congreso`, `/proposicion` |
| Temas | `congreso-proyectos`, `inteligencia`, `pleno`, `comisiones`, `proyectos`, `analisis-pl`, `bancada`, `grupo-parlamentario` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-seguidas"></a>

#### `/seguidas`

Lo que sigo

| | |
|---|---|
| Sintaxis | `/seguidas normas` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/seguimientos` |
| Temas | `inteligencia`, `normas-del-dia`, `congreso-proyectos`, `cuadernos` |
| Menú «/» | sí |
| También con palabras | «mis seguimientos», «normas que sigo», «proyectos que sigo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

<a id="orden-seguir"></a>

#### `/seguir`

Seguir una norma o un tema

| | |
|---|---|
| Sintaxis | `/seguir Ley 27444` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/norma_guardar` |
| Temas | `inteligencia`, `normas-del-dia`, `congreso-proyectos`, `cuadernos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/inteligencia.py` |

### 🧾 Viáticos

Las rendiciones de cuentas de viáticos y en qué estado está cada una.

<a id="orden-rendiciones"></a>

#### `/rendiciones`

Mis rendiciones de viáticos

| | |
|---|---|
| Sintaxis | `/rendiciones` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | sí |
| También con palabras | «rendiciones de viaticos», «mis rendiciones», «rendiciones» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

### 📇 Directorio y consulta

Personas e instituciones del directorio, feriados y días hábiles, y la biblioteca de referencias.

<a id="orden-contacto"></a>

#### `/contacto`

Buscar en el directorio

| | |
|---|---|
| Sintaxis | `/contacto Gobierno Regional de Ayacucho` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `directorio`, `coordinacion` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-contacto-actualizar"></a>

#### `/contacto_actualizar`

Corregir la ficha de un contacto

| | |
|---|---|
| Sintaxis | `/contacto_actualizar 245 cargo=Director general, correo=dgeneral@ejemplo.pe` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `directorio` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-contacto-agregar"></a>

#### `/contacto_agregar`

Agregar un contacto al directorio

| | |
|---|---|
| Sintaxis | `/contacto_agregar Ana Rojas Paz cargo=Asesora, institucion=MEF, celular=999000111` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `directorio` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-contactos"></a>

#### `/contactos`

Mis contactos favoritos

| | |
|---|---|
| Sintaxis | `/contactos prensa` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/contactos_frecuentes` |
| Temas | `directorio` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «mis contactos», «contactos favoritos», «contactos frecuentes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-entidad"></a>

#### `/entidad`

Ficha de una institución

| | |
|---|---|
| Sintaxis | `/entidad MEF` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/institucion` |
| Temas | `directorio` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-feriados"></a>

#### `/feriados`

Feriados de los próximos 60 días

| | |
|---|---|
| Sintaxis | `/feriados` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | sí |
| También con palabras | «feriados», «dias no laborables» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-habiles"></a>

#### `/habiles`

Fecha tras N días hábiles

| | |
|---|---|
| Sintaxis | `/habiles 15` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-obra"></a>

#### `/obra`

Buscar en la biblioteca

| | |
|---|---|
| Sintaxis | `/obra descentralización fiscal` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

<a id="orden-persona"></a>

#### `/persona`

Ficha de una persona del directorio

| | |
|---|---|
| Sintaxis | `/persona 245` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `directorio` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-responsable"></a>

#### `/responsable`

Autoridades de una institución

| | |
|---|---|
| Sintaxis | `/responsable Municipalidad de Huanta` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `directorio`, `coordinacion` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

### 💬 Chat

Lo conversado en el chat de Qillqa.

<a id="orden-buscar"></a>

#### `/buscar`

Buscar en todo Qillqa

| | |
|---|---|
| Sintaxis | `/buscar presupuesto` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/consultar` |
| Temas | cualquiera |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_modulos.py` |

### 📊 Presupuesto y datos

Las cifras del Observatorio, la inversión pública por CUI y los documentos presupuestales, con su fuente y su fecha.

<a id="orden-comparar"></a>

#### `/comparar`

Comparar un indicador entre regiones

| | |
|---|---|
| Sintaxis | `/comparar anemia entre Cusco, Puno y Junín` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `observatorio` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-cui"></a>

#### `/cui`

Ficha de un proyecto de inversión (CUI)

| | |
|---|---|
| Sintaxis | `/cui 2345678` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/cui_ficha` |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento`, `inversion-cui`, `analisis-presupuestal` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-cui-buscar"></a>

#### `/cui_buscar`

Buscar proyectos de inversión

| | |
|---|---|
| Sintaxis | `/cui_buscar agua potable` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inversion-cui` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-cui-crear"></a>

#### `/cui_crear`

Crear la ficha de un CUI con los datos del MEF

| | |
|---|---|
| Sintaxis | `/cui_crear 2345678 Ayacucho, Huanta` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Temas | `recibidos`, `recibidos-region`, `recibidos-fisico`, `recibidos-congreso`, `recibidos-atendidos`, `atendidos-agendados`, `atendidos-conocimiento`, `inversion-cui`, `analisis-presupuestal` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-cui-distrito"></a>

#### `/cui_distrito`

Inversiones de un distrito

| | |
|---|---|
| Sintaxis | `/cui_distrito Santa Rosa` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inversion-cui` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-cui-documentos"></a>

#### `/cui_documentos`

Documentos de un CUI

| | |
|---|---|
| Sintaxis | `/cui_documentos 2345678` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inversion-cui` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-cui-entidad"></a>

#### `/cui_entidad`

Inversiones de una entidad

| | |
|---|---|
| Sintaxis | `/cui_entidad Municipalidad Distrital de Santa Rosa` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inversion-cui` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-cui-provincia"></a>

#### `/cui_provincia`

Inversiones de una provincia

| | |
|---|---|
| Sintaxis | `/cui_provincia Huaura` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inversion-cui` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-grafico"></a>

#### `/grafico`

Gráfico de un indicador

| | |
|---|---|
| Sintaxis | `/grafico anemia cusco` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/grafica` |
| Temas | `observatorio` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-indicador"></a>

#### `/indicador`

Ficha de un indicador

| | |
|---|---|
| Sintaxis | `/indicador anemia cusco` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `observatorio`, `analisis-presupuestal` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-indicadores"></a>

#### `/indicadores`

Indicadores del Observatorio

| | |
|---|---|
| Sintaxis | `/indicadores pobreza` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `observatorio` |
| Menú «/» | sí |
| También con palabras | «indicadores del observatorio» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-inversiones"></a>

#### `/inversiones`

Inversión pública que seguimos

| | |
|---|---|
| Sintaxis | `/inversiones Santa Rosa` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `inversion-cui`, `analisis-presupuestal` |
| Menú «/» | sí |
| También con palabras | «proyectos de inversion» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-observatorio"></a>

#### `/observatorio`

Cifras del Observatorio

| | |
|---|---|
| Sintaxis | `/observatorio Cusco` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `observatorio`, `analisis-presupuestal` |
| Menú «/» | sí |
| También con palabras | «observatorio», «cifras del observatorio», «datos del observatorio» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-presupuesto"></a>

#### `/presupuesto`

Ejecución del presupuesto

| | |
|---|---|
| Sintaxis | `/presupuesto Municipalidad de Santa Rosa 2026` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/presupuesto_documentos` |
| Temas | `analisis-presupuestal`, `inversion-cui`, `observatorio` |
| Menú «/» | sí |
| También con palabras | «ejecucion presupuestal», «ejecucion del presupuesto», «documentos presupuestales» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-presupuesto-pedidos"></a>

#### `/presupuesto_pedidos`

Respuestas presupuestales a pedidos

| | |
|---|---|
| Sintaxis | `/presupuesto_pedidos pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `analisis-presupuestal` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «respuestas presupuestales», «pedidos presupuestales» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-presupuesto-pendientes"></a>

#### `/presupuesto_pendientes`

Documentos presupuestales por atender

| | |
|---|---|
| Sintaxis | `/presupuesto_pendientes Gobierno Regional` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `analisis-presupuestal` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «documentos presupuestales pendientes», «presupuestales por atender» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-serie"></a>

#### `/serie`

Serie de un indicador

| | |
|---|---|
| Sintaxis | `/serie anemia cusco desde=2015` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `observatorio` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

<a id="orden-video-indicador"></a>

#### `/video_indicador`

Video corto de un indicador

| | |
|---|---|
| Sintaxis | `/video_indicador pobreza ayacucho` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `analisis-presupuestal`, `inversion-cui`, `observatorio` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/datos.py` |

### 👥 Equipo y Qillqa

Quiénes somos, el día de la entidad, lo que tiene cada uno, los avisos a todos y las novedades y el manual de Qillqa.

<a id="orden-aviso"></a>

#### `/aviso`

Publicar un aviso a todos

| | |
|---|---|
| Sintaxis | `/aviso Mañana no hay atención presencial.` |
| Tipo | administración · gestiona |
| Permiso | administrador |
| Temas | `general` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-avisos"></a>

#### `/avisos`

Avisos vigentes

| | |
|---|---|
| Sintaxis | `/avisos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `general`, `coordinacion` |
| Menú «/» | sí |
| También con palabras | «avisos vigentes», «avisos de la entidad», «hay algun aviso», «aviso vigente» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-equipo"></a>

#### `/equipo`

El equipo y sus cargos

| | |
|---|---|
| Sintaxis | `/equipo` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `general`, `coordinacion` |
| Menú «/» | sí |
| También con palabras | «integrantes del equipo», «quienes somos», «miembros del equipo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-novedades"></a>

#### `/novedades`

Novedades de Qillqa

| | |
|---|---|
| Sintaxis | `/novedades` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `qillqa-novedades`, `general` |
| Menú «/» | sí |
| También con palabras | «novedades de qillqa», «que hay de nuevo», «novedades del sistema», «que cambio en qillqa» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-resumen-equipo"></a>

#### `/resumen_equipo`

Lo abierto de cada persona

| | |
|---|---|
| Sintaxis | `/resumen_equipo` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `coordinacion`, `general` |
| Menú «/» | sí |
| También con palabras | «resumen del equipo», «carga del equipo», «que tiene cada uno», «pendientes del equipo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

<a id="orden-tutorial"></a>

#### `/tutorial`

Cómo se hace algo en Qillqa

| | |
|---|---|
| Sintaxis | `/tutorial mesa de partes` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/manual`, `/faq` |
| Temas | `qillqa-novedades`, `general` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/equipo.py` |

### 🏠 Inicio

Lo que vale en cualquier tema: el resumen del día, su cuenta y sus permisos, el estado del asistente y los enlaces a Qillqa.

<a id="orden-abrir"></a>

#### `/abrir`

Enlace a un registro en Qillqa

| | |
|---|---|
| Sintaxis | `/abrir recibido 128` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `general`, `coordinacion`, `consultas` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-admin-estado"></a>

#### `/admin_estado`

(Administración) Estado con cifras

| | |
|---|---|
| Sintaxis | `/admin_estado` |
| Tipo | administración |
| Permiso | administrador |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-admin-topics"></a>

#### `/admin_topics`

(Administración) Temas y su enlace a Telegram

| | |
|---|---|
| Sintaxis | `/admin_topics agenda` |
| Tipo | administración |
| Permiso | administrador |
| Alias | `/admin_temas`, `/topic_config` |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-admin-usuario"></a>

#### `/admin_usuario`

(Administración) Una cuenta

| | |
|---|---|
| Sintaxis | `/admin_usuario ana` |
| Tipo | administración |
| Permiso | administrador |
| Alias | `/admin_permisos` |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-admin-usuarios"></a>

#### `/admin_usuarios`

(Administración) Cuentas de Qillqa

| | |
|---|---|
| Sintaxis | `/admin_usuarios activas` |
| Tipo | administración |
| Permiso | administrador |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-estado"></a>

#### `/estado`

Estado del asistente

| | |
|---|---|
| Sintaxis | `/estado` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `consultas` |
| Menú «/» | sí |
| También con palabras | «estado del asistente», «estado del bot» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-menu"></a>

#### `/menu`

Órdenes de este tema

| | |
|---|---|
| Sintaxis | `/menu agenda` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `general`, `coordinacion`, `consultas` |
| Menú «/» | sí |
| También con palabras | «menu del tema», «menu de ordenes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-perfil"></a>

#### `/perfil`

Mi cuenta

| | |
|---|---|
| Sintaxis | `/perfil` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/sesion` |
| Temas | `general`, `coordinacion`, `consultas` |
| Menú «/» | sí |
| También con palabras | «mi perfil», «mi cuenta», «quien soy» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-permisos"></a>

#### `/permisos`

Lo que puedo hacer desde el chat

| | |
|---|---|
| Sintaxis | `/permisos` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `general`, `coordinacion`, `consultas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «mis permisos», «que permisos tengo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-resumen"></a>

#### `/resumen`

Resumen del día

| | |
|---|---|
| Sintaxis | `/resumen agenda` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `general`, `coordinacion`, `consultas` |
| Menú «/» | sí |
| También con palabras | «resumen del dia», «resumen de hoy», «resumen de la entidad» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-start"></a>

#### `/start`

Bienvenida

| | |
|---|---|
| Sintaxis | `/start` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/inicio` |
| Temas | `general`, `coordinacion`, `consultas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

<a id="orden-version"></a>

#### `/version`

Versión de Qillqa

| | |
|---|---|
| Sintaxis | `/version` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `qillqa-novedades`, `consultas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «que version», «version de qillqa», «version del sistema» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/general.py` |

### 🛠 Herramientas

PDF, descargas, transcripciones e imágenes: se manda el archivo o el enlace a su tema de Tools y vuelve el resultado, en Telegram y en Qillqa.

<a id="orden-a-pdf"></a>

#### `/a_pdf`

Convertir a PDF

| | |
|---|---|
| Sintaxis | `/a_pdf` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_convertir` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «convertir a pdf» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-descargar"></a>

#### `/descargar`

Descargar un video

| | |
|---|---|
| Sintaxis | `/descargar https://… 720` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/descargar_video` |
| Temas | `herramientas-descargas` |
| Menú «/» | sí |
| También con palabras | «descargar video», «bajar video» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-descargar-audio"></a>

#### `/descargar_audio`

Descargar el audio

| | |
|---|---|
| Sintaxis | `/descargar_audio https://… m4a` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-descargas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «descargar audio», «bajar audio» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-herramientas"></a>

#### `/herramientas`

Qué hace cada tema de Tools

| | |
|---|---|
| Sintaxis | `/herramientas pdf` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/tools` |
| Temas | `herramientas-pdf`, `herramientas-descargas`, `herramientas-transcribir`, `herramientas-imagenes`, `consultas` |
| Menú «/» | sí |
| También con palabras | «herramientas», «que herramientas hay» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-imagen"></a>

#### `/imagen`

Editar una imagen

| | |
|---|---|
| Sintaxis | `/imagen recortar 4:5` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-imagenes` |
| Menú «/» | sí |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-imagen-comprimir"></a>

#### `/imagen_comprimir`

Comprimir una imagen

| | |
|---|---|
| Sintaxis | `/imagen_comprimir calidad 60` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-imagenes` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «comprimir imagen», «comprimir foto» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-imagen-convertir"></a>

#### `/imagen_convertir`

Cambiar el formato de una imagen

| | |
|---|---|
| Sintaxis | `/imagen_convertir webp` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-imagenes` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «convertir imagen», «convertir foto» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-imagen-recortar"></a>

#### `/imagen_recortar`

Recortar una imagen

| | |
|---|---|
| Sintaxis | `/imagen_recortar 4:5` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-imagenes` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «recortar imagen», «recortar foto» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-imagen-redes"></a>

#### `/imagen_redes`

Imagen a medida para redes

| | |
|---|---|
| Sintaxis | `/imagen_redes` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-imagenes` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-imagen-redimensionar"></a>

#### `/imagen_redimensionar`

Cambiar la medida de una imagen

| | |
|---|---|
| Sintaxis | `/imagen_redimensionar 1080x1080` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-imagenes` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «redimensionar imagen», «redimensionar foto» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-comprimir"></a>

#### `/pdf_comprimir`

Comprimir un PDF

| | |
|---|---|
| Sintaxis | `/pdf_comprimir a 2 MB` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/comprimir_pdf` |
| Temas | `herramientas-pdf` |
| Menú «/» | sí |
| También con palabras | «comprimir pdf» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-extraer"></a>

#### `/pdf_extraer`

Extraer páginas de un PDF

| | |
|---|---|
| Sintaxis | `/pdf_extraer 3-7` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_paginas` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «extraer paginas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-imagenes"></a>

#### `/pdf_imagenes`

PDF a imágenes

| | |
|---|---|
| Sintaxis | `/pdf_imagenes 1-5 en jpg` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «pdf a imagenes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-info"></a>

#### `/pdf_info`

Datos de un PDF

| | |
|---|---|
| Sintaxis | `/pdf_info` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_metadatos` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «informacion del pdf» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-ocr"></a>

#### `/pdf_ocr`

Reconocer texto (OCR)

| | |
|---|---|
| Sintaxis | `/pdf_ocr en inglés` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «ocr pdf» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-pdfa"></a>

#### `/pdf_pdfa`

PDF a PDF/A

| | |
|---|---|
| Sintaxis | `/pdf_pdfa` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-reparar"></a>

#### `/pdf_reparar`

Reparar un PDF

| | |
|---|---|
| Sintaxis | `/pdf_reparar` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «reparar pdf» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-revisar"></a>

#### `/pdf_revisar`

Revisar si un PDF está dañado

| | |
|---|---|
| Sintaxis | `/pdf_revisar` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_validar` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «pdf danado» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-separar"></a>

#### `/pdf_separar`

Separar un PDF

| | |
|---|---|
| Sintaxis | `/pdf_separar cada 5` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_dividir` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «separar pdf», «dividir pdf» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-texto"></a>

#### `/pdf_texto`

PDF a texto

| | |
|---|---|
| Sintaxis | `/pdf_texto` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «pdf a texto» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-unir"></a>

#### `/pdf_unir`

Unir PDF

| | |
|---|---|
| Sintaxis | `/pdf_unir` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/unir_pdf` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «unir pdf» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-web"></a>

#### `/pdf_web`

Optimizar un PDF para la web

| | |
|---|---|
| Sintaxis | `/pdf_web` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_linearizar` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-pdf-word"></a>

#### `/pdf_word`

PDF a Word

| | |
|---|---|
| Sintaxis | `/pdf_word` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_a_word` |
| Temas | `herramientas-pdf` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «pdf a word» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-resultado"></a>

#### `/resultado`

Archivos de un trabajo de Tools

| | |
|---|---|
| Sintaxis | `/resultado 3` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_resultado`, `/descargar_resultado`, `/imagen_resultado`, `/transcripcion_texto` |
| Temas | `herramientas-pdf`, `herramientas-descargas`, `herramientas-transcribir`, `herramientas-imagenes`, `consultas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-subtitulos"></a>

#### `/subtitulos`

Subtítulos de un audio o video

| | |
|---|---|
| Sintaxis | `/subtitulos vtt` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/transcribir_srt` |
| Temas | `herramientas-transcribir` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «sacar subtitulos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-trabajo"></a>

#### `/trabajo`

Detalle de un trabajo de Tools

| | |
|---|---|
| Sintaxis | `/trabajo 3` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/pdf_estado`, `/descargar_estado`, `/transcripcion_estado`, `/imagen_estado` |
| Temas | `herramientas-pdf`, `herramientas-descargas`, `herramientas-transcribir`, `herramientas-imagenes`, `consultas` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-trabajos"></a>

#### `/trabajos`

Mis trabajos de Tools

| | |
|---|---|
| Sintaxis | `/trabajos todos` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/mis_trabajos` |
| Temas | `herramientas-pdf`, `herramientas-descargas`, `herramientas-transcribir`, `herramientas-imagenes`, `consultas` |
| Menú «/» | sí |
| También con palabras | «mis trabajos», «estado de mis trabajos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-traducir-audio"></a>

#### `/traducir_audio`

Traducir al inglés un audio o video

| | |
|---|---|
| Sintaxis | `/traducir_audio del portugués` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `herramientas-transcribir` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «traducir audio», «traducir video» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

<a id="orden-transcribir"></a>

#### `/transcribir`

Transcribir audio o video

| | |
|---|---|
| Sintaxis | `/transcribir en inglés` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/transcribir_audio`, `/transcribir_video` |
| Temas | `herramientas-transcribir` |
| Menú «/» | sí |
| También con palabras | «transcribir audio», «transcribir video» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/herramientas.py` |

### 📰 Prensa y medios

Las piezas de prensa: noticias, notas, comunicados, entrevistas y diseños, con su estado.

<a id="orden-entrevistas"></a>

#### `/entrevistas`

Entrevistas y agenda de medios

| | |
|---|---|
| Sintaxis | `/entrevistas pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/agenda_medios`, `/medios_agenda` |
| Temas | `prensa-medios` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «agenda de medios», «entrevistas agendadas», «proximas entrevistas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-notas"></a>

#### `/notas`

Notas de prensa y comunicados

| | |
|---|---|
| Sintaxis | `/notas pendientes` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/comunicados`, `/notas_prensa` |
| Temas | `prensa` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «notas de prensa», «notas y comunicados» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-noticias"></a>

#### `/noticias`

Noticias registradas

| | |
|---|---|
| Sintaxis | `/noticias semana` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `noticias`, `noticias-nacionales`, `noticias-internacionales` |
| Menú «/» | sí |
| También con palabras | «ultimas noticias», «noticias registradas» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-noticias-internacionales"></a>

#### `/noticias_internacionales`

Noticias internacionales

| | |
|---|---|
| Sintaxis | `/noticias_internacionales semana` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/noticia_internacional_resumen` |
| Temas | `noticias-internacionales` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «noticias internacionales» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-noticias-locales"></a>

#### `/noticias_locales`

Noticias locales y regionales

| | |
|---|---|
| Sintaxis | `/noticias_locales semana` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/noticia_local_resumen`, `/noticias_regionales` |
| Temas | `noticias` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «noticias locales», «noticias regionales» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-noticias-nacionales"></a>

#### `/noticias_nacionales`

Noticias nacionales

| | |
|---|---|
| Sintaxis | `/noticias_nacionales semana` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/noticia_nacional_resumen` |
| Temas | `noticias-nacionales` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| También con palabras | «noticias nacionales» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-pieza"></a>

#### `/pieza`

Ficha de una pieza de prensa

| | |
|---|---|
| Sintaxis | `/pieza 7` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/diseno`, `/noticia`, `/noticia_local`, `/noticia_nacional`, `/noticia_internacional`, `/entrevista`, `/comunicado`, `/pieza_ver` |
| Temas | `noticias`, `noticias-nacionales`, `noticias-internacionales`, `prensa`, `prensa-disenos`, `prensa-medios`, `prensa-videos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-pieza-estado"></a>

#### `/pieza_estado`

Cambiar el estado de una pieza

| | |
|---|---|
| Sintaxis | `/pieza_estado 7 en trabajo` |
| Tipo | gestiona (con confirmación) |
| Permiso | equipo, con cuenta vinculada |
| Alias | `/diseno_estado`, `/estado_pieza` |
| Temas | `noticias`, `noticias-nacionales`, `noticias-internacionales`, `prensa`, `prensa-disenos`, `prensa-medios`, `prensa-videos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-piezas"></a>

#### `/piezas`

Piezas de prensa

| | |
|---|---|
| Sintaxis | `/piezas en trabajo` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/disenos`, `/piezas_prensa` |
| Temas | `noticias`, `noticias-nacionales`, `noticias-internacionales`, `prensa`, `prensa-disenos`, `prensa-medios`, `prensa-videos` |
| Menú «/» | sí |
| También con palabras | «piezas de prensa», «diseños de prensa» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

### 🖼️ Mediateca

Las fotos y los videos de la entidad: los oficiales, los del equipo, los editados y los álbumes.

<a id="orden-albumes"></a>

#### `/albumes`

Álbumes de la Mediateca

| | |
|---|---|
| Sintaxis | `/albumes semana de representación` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/album` |
| Temas | `fotos-oficiales`, `fotos` |
| Menú «/» | sí |
| También con palabras | «albumes de fotos», «albumes», «colecciones de fotos» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-fotos"></a>

#### `/fotos`

Fotos de la Mediateca

| | |
|---|---|
| Sintaxis | `/fotos inauguración del puente` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/media_equipo`, `/fotos_equipo` |
| Temas | `fotos-oficiales`, `fotos`, `prensa-disenos` |
| Menú «/» | sí |
| También con palabras | «ultimas fotos», «fotos del equipo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-fotos-oficiales"></a>

#### `/fotos_oficiales`

Fotos y videos oficiales

| | |
|---|---|
| Sintaxis | `/fotos_oficiales puente` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/media_oficial`, `/media_oficial_buscar`, `/oficiales` |
| Temas | `fotos-oficiales`, `prensa` |
| Menú «/» | sí |
| También con palabras | «fotos oficiales», «material oficial», «videos oficiales» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-medio"></a>

#### `/medio`

Ficha de una foto o video

| | |
|---|---|
| Sintaxis | `/medio 12` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/media_oficial_ver`, `/media_ver`, `/foto`, `/video` |
| Temas | `fotos-oficiales`, `fotos`, `prensa-disenos`, `prensa-videos` |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

<a id="orden-videos"></a>

#### `/videos`

Videos de la Mediateca

| | |
|---|---|
| Sintaxis | `/videos editados` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | `prensa-videos`, `fotos-oficiales`, `fotos` |
| Menú «/» | sí |
| También con palabras | «ultimos videos», «videos editados», «videos del equipo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes_extra/prensa.py` |

### ❓ Ayuda

Qué hace este grupo y cómo se usan las órdenes.

<a id="orden-ayuda"></a>

#### `/ayuda`

Ayuda de este tema

| | |
|---|---|
| Sintaxis | `/ayuda` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/help` |
| Temas | cualquiera |
| Menú «/» | sí |
| También con palabras | «ayuda», «que puedes hacer», «que sabes hacer», «como funciona» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes.py` |

<a id="orden-cancelar"></a>

#### `/cancelar`

Cancelar todo lo suyo pendiente de confirmar

| | |
|---|---|
| Sintaxis | `/cancelar` |
| Tipo | consulta |
| Permiso | equipo |
| Temas | cualquiera |
| Menú «/» | sí |
| También con palabras | «cancelar», «cancela la operacion», «cancela todo» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes.py` |

<a id="orden-comandos"></a>

#### `/comandos`

Todas las órdenes

| | |
|---|---|
| Sintaxis | `/comandos` |
| Tipo | consulta |
| Permiso | equipo |
| Alias | `/ordenes` |
| Temas | `qillqa-novedades` |
| Menú «/» | sí |
| También con palabras | «comandos», «todas las ordenes», «lista de ordenes» |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes.py` |

<a id="orden-operaciones"></a>

#### `/operaciones`

Últimas operaciones desde el chat

| | |
|---|---|
| Sintaxis | `/operaciones` |
| Tipo | administración |
| Permiso | administrador |
| Alias | `/admin_auditoria` |
| Temas | cualquiera |
| Menú «/» | no (se escribe o se pide con /ayuda) |
| Flujo | consulta (§3.1) |
| Archivo | `rimay/ordenes.py` |
