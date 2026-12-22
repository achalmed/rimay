---
tipo: changelog
estado: activo
---
# CHANGELOG — rimay

## [Unreleased]

- **El chat reconoce el bloque `escrito`** (2026-12-21, prompt 08 de `03 escritura`): un escrito entero se pega en el Taller
  de Yachay, «Nuevo trabajo» → «Con ayuda de la IA»; aquí solo se reconoce.

- **El chat reconoce el bloque `revision-proyecto-de-ley`** (2026-12-21, prompt 36): `FORMATOS_PEGADO` lo lleva a
  Proyectos de ley, donde se pega en «Revisar con IA» del proyecto; aquí solo se reconoce.

- **`mover` sin publicar** (2026-12-16, Edison: la reunión del jueves llegó el miércoles al tema de la Semana). Un
  cambio con `publicar` falso pasa el aviso a su tema en Qillqa y solo retira su copia del tema viejo del grupo; no la
  publica en el nuevo (`mover_copia`). Qillqa lo pide para la actividad que no es de hoy: llega en su día.

- **`reenviar_copia` en «conversaciones.v1»** (2026-12-16): vuelve a poner en el grupo la copia de un aviso del sistema,
  con su texto de hoy y sus archivos, quitando antes la anterior si aún está. Lo usa «Volver a enviar la de hoy» de la
  programación del día, cuando la de la mañana ya no estaba en el grupo («message to edit not found»).

- **Un reinicio ya no deja en el grupo la copia de un aviso retirado** (2026-12-16): al reemplazar un aviso del sistema
  (`chat.retirar`), el retiro de su copia en Telegram entra en la cola durable (`rimay_telegram_pendientes`, operación
  «retiro») en la misma transacción que el `eliminado_en`, y `reanudar_pendientes` lo termina al arrancar; la copia que
  sale queda marcada con `quitado_en`. Antes era solo una tarea de asyncio: el reinicio de la API de ese día dejó en el
  grupo los avisos del OM-0020 y del OF-0309 con el PDF anterior a su corrección.

- **El enlace de las piezas de prensa lleva a «Noticias»** (2026-12-16): `/prensa?ver=noticias`, el registro que
  antes se llamaba «Piezas» en Qillqa (ahora «Piezas» son las del estudio).

- **El Chat toma las superficies del mosaico** (2026-12-13, el lenguaje del Inicio de Qillqa): la lista de conversaciones
  lleva su franja con el título, el buscador y «Nuevo» (ahora un botón redondo con su nombre al pasar el cursor), la
  conversación elegida queda en tinta y la conversación abierta va en su ficha.

- **Chat: respuestas rápidas, panel de la conversación y mejor presentación** (2026-12-13, Edison: mejora visual e
  interactiva del Chat). Sobre el cuadro de escribir, una fila de frases frecuentes que se desplaza: tocar una la pone
  en el cuadro, no la envía; se editan, se guardan en el equipo (`qillqa_chat_respuestas`) y se ocultan desde «+» o
  desde el botón de la fila (`rapidas.ts`, `RespuestasRapidas.tsx`); solo aparece con el cuadro vacío. Bajo el cuadro,
  en escritorio, la pista «Intro envía · Mayús + Intro, salto de línea». Desde 1280 px la conversación tiene su panel
  al costado (`PanelConversacion.tsx`): retrato, nombre, cargo, en línea, «Ver la ficha», lo vinculado, integrantes del
  grupo, archivos y enlaces recientes (un archivo lleva a su mensaje); se recoge y se recuerda con la pieza común de
  Tiqsi, y reemplaza a la tercera columna que solo salía con una entidad vinculada. En el celular y en un panel angosto
  de la vista dividida, la ficha sigue siendo ventana. El mensaje nuevo entra suave (sin movimiento si el equipo lo
  pide), lo propio de solo texto va en tinta y lo ajeno en superficie, los días se separan con más aire, la lista
  alinea hora, contador y última línea, el cuadro y el buscador muestran el foco, y los nombres de quien escribe se
  leen en oscuro (`letraDePersona`, contraste probado). El envío no cambia.
- **La Semana de representación tiene su aviso vivo por actividad** (2026-12-11): el flujo `representacion` guarda un
  solo aviso por actividad de la Agenda en ese tema (recordatorio, reprogramación y cambio de estado reemplazan al
  anterior), sin tocar los demás avisos de la Semana (`FLUJO_SOLO_DE`, `en_flujo`).
- **Chat: lo vinculado se oculta** (2026-12-11, Edison: «ocultar y mostrar secciones… en todos los módulos»): el panel de la entidad vinculada a la conversación se recoge con su
  flecha y vuelve con la pestaña del borde.
  Cada elección se recuerda en el equipo; la pieza común es `usePanelRecogido`, `BotonRecoger` y `PestanaPanel` de Tiqsi
  (`tiqsi/web/src/recoger.tsx`). Solo en escritorio.
- **El grupo tiene anclado un mensaje que abre Qillqa** (2026-12-09, Edison: «Sí, ancla el mensaje»). En un grupo
  Telegram no da botón de menú a ningún bot, así que la entrada fija a la Mini App es un mensaje anclado en el General,
  con el enlace `t.me/<bot>/<app>` escrito y su vista previa (que es de Telegram), sin botón de mensaje. Lo gobierna
  `TELEGRAM_MINI_APP`, igual que el botón del chat privado: declarada, el puente lo publica y lo ancla sin notificar
  UNA vez (`anclar_acceso`, su id queda en el ajuste `telegram_acceso`); en cada arranque solo comprueba que siga ahí
  y con el texto de hoy, y lo publica de nuevo si alguien lo borró. Si alguien lo desancla, así se queda: quien lo
  quitó manda, y el grupo no recibe un «fijó un mensaje» a cada reinicio. Al retirar la variable el mensaje se
  desancla y se borra (o queda en una línea sin enlace si Telegram ya no deja borrarlo). Sin Mini App y sin mensaje
  publicado el puente no llama a Telegram. Respeta la pausa del centro del bot.
- **El chat privado con el bot tiene el botón «Qillqa»** (2026-12-09, Edison, al abrir la Mini App por primera vez en
  el grupo de prueba: «el botón debe estar aquí, el botón de inicio», señalando el sitio a la izquierda del campo de
  texto). Ese sitio es el botón de menú del chat y Telegram solo lo ofrece en el chat PRIVADO con el bot; en un grupo
  no lo ocupa ningún bot. Con `TELEGRAM_MINI_APP` declarada el puente lo pone al arrancar (`poner_boton_de_menu`) y
  abre el mismo enlace `t.me/<bot>/<app>` de «Abrir en Qillqa»; al retirar la variable vuelve al menú «/» de siempre,
  sin ir a @BotFather. Sin Mini App declarada el puente solo mira y no escribe. No es un botón de mensaje: las
  decisiones del 2026-11-10 y del 2026-12-07 siguen en pie. A cambio, en el chat privado el menú «/» deja de tener su
  botón (las órdenes siguen saliendo al escribir «/»).
- **Las copias del grupo de Telegram se gobiernan desde Qillqa** (2026-12-07, Edison, tras el «Delete all from Qillqa»
  de Telegram Desktop: una secretaria quiso quitar UN aviso del bot y esa casilla de moderación se llevó todas sus
  copias, de todos los temas). Ese menú es de Telegram y no se puede cambiar, así que la orden se da desde la ficha del
  registro. «conversaciones.v1» suma dos operaciones:
  - `quitar_copia(mensaje_id)` → `{quitado, motivo}`: saca del grupo la copia de un aviso del SISTEMA sin borrarlo ni
    retirarlo en Qillqa (el aviso sigue vivo en el chat; solo desaparece del grupo). Borra el mensaje y sus archivos; lo
    que Telegram ya no deja borrar (pasadas 48 horas y el bot sin ser administrador) queda reducido a una línea sobria,
    como la limpieza de siempre. NO depende de «Borrar también en Telegram» (apagado en producción, y así sigue): es una
    orden puntual de una persona sobre un mensaje concreto, no la sincronización automática. La copia queda anotada con
    `quitado_en` sin perder el resto, para distinguir «nunca salió» de «salió y se quitó»; `motivo` cuenta en una frase
    qué pasó (no tenía copia, el bot está en pausa, Telegram la rechazó).
  - `copias_telegram(entidades)` → `[{entidad, mensaje_id, canal_id, tema, copia_id, enviado_en, quitado_en}]`: de qué
    registros hay copia en el grupo, para el indicador de las fichas y las listas. Toda la lista en UNA consulta.
  Desde ahora cada copia sella cuándo salió (`telegram.enviado_en`, solo la primera vez); las de antes valen por la
  fecha del aviso. El paso «borra o deja una línea» es ahora uno solo (`telegram._sacar_del_grupo`), compartido con el
  retiro de avisos reemplazados; lo que borra una persona conserva su propio camino.

- **/vencimientos dice lo que venció de verdad** (2026-11-25): la fecha y el «vencido» son los de la Mesa de Partes; lo que
  solo pasó un plazo sugerido va al pie, como demora.

- **Retirar del tablero vuelve a funcionar** (2026-11-24): un paréntesis mal puesto en `chat.avisos_de_flujo` hacía fallar toda
  retirada por «conversaciones.retirar» (un documento que volvía a borrador o se archivaba dejaba sus avisos en el grupo).
- **Un aviso retirado no se edita** (2026-11-24): `actualizar` pasa por alto lo retirado (subía archivos huérfanos al grupo
  mientras se borraba). «Solicitudes de reunión» es un flujo: la solicitud que cambia de fecha deja atrás su aviso anterior.
  El aviso que Telegram no deja borrar dice «Ya no está vigente» si el nuevo está en el mismo tema.
- **Los grupos del chat, en pausa; solo los chats personales** (2026-11-23, Edison: «el chat de Qillqa no lo usamos en
  nada, solo los chats personales; los grupales no: ponlos en pausa»). Con `chat_grupos_en_pausa` (de fábrica, sí; el .env
  lo vuelve con `CHAT_GRUPOS_EN_PAUSA=false`), la lista de chats, el contador y la búsqueda muestran solo los directos y
  «Mis notas»; un grupo o un tema no suena ni manda aviso push, y escribir en él responde 409 con el motivo. Los avisos
  del sistema siguen entrando a sus temas y saliendo a Telegram, y el bot sigue buscando en los temas abiertos.
- **Los avisos del sistema suben sus archivos a Telegram** (2026-11-23, Edison, ante «📎 En Qillqa: OF-0247….png» en
  «Por firmar y enviar»: «tiene que mandar el archivo aquí, no en Qillqa»). Con la sincronización en «solo mensajes»
  (la de fábrica desde el 2026-11-21), un aviso nombraba sus archivos en vez de subirlos. Ahora `difundir_sistema`,
  `reemplazar_adjuntos` y `_editar_leyenda` los suben siempre que el aviso sale; el ajuste de archivos queda para el
  chat (lo que una persona adjunta y lo que entra del grupo). `linea_de_archivos` se retira.
- **Los adjuntos viejos o pesados se pueden quitar sin borrar el mensaje** (2026-11-23). «conversaciones.v1» suma
  `adjuntos_viejos`, `quitar_adjuntos` y `devolver_adjuntos`: el adjunto se marca `referencia = "eliminado:<lote>"` (la ruta
  queda para devolverlo) y la web lo muestra como «archivo eliminado». Telegram no se toca.

- **Los archivos sin uso del chat llevan su fecha y su motivo** (2026-11-23), para la lista de «Archivos sin uso» de Qillqa.

- **Vaciar un tema, borrar sin tocar Telegram y los archivos que nadie nombra** (2026-11-23, Edison). `rimay/vaciar.py`:
  el administrador vacía un tema (`GET`/`POST /api/chat/canales/{id}/vaciar`, vista previa y confirmación); los mensajes
  se ocultan en un lote que se restaura entero durante 30 días (`/api/chat/vaciados`, ajuste `chat_vaciados`). La
  sincronización suma `borrar` (apagado de fábrica): lo que una PERSONA borra, vacía o archiva no toca el grupo (el tema
  archivado se cierra, no se borra); la limpieza del sistema sobre sus avisos sigue igual. «conversaciones.v1» ofrece
  `archivos_huerfanos`: los archivos de `chat/AAAA-MM/` que ningún mensaje nombra (solo lee).

- **Telegram ya no escribe en Qillqa y «Notificaciones · Plazos»** (2026-11-23, Edison). De fábrica, la sincronización es
  solo de Qillqa a Telegram (`SINCRONIZACION_DE_FABRICA`: «salida»); lo que alguien eligió en el centro del bot se respeta.
  `pegados` (apagado de fábrica): un bloque pegado que el sistema reconoce no sale tal cual al grupo, porque al registrarlo
  sale su aviso (`control_bot.sale_lo_escrito`); `bot_sincronizacion` lo acepta. El tema «Atendidos · Agendados» se llama
  «Notificaciones · Plazos» (una vez, `chat.nombrar_notificaciones`; la clave no cambia y su tema de Telegram toma el nombre
  en la puesta al día de los temas, al arrancar), sale del flujo de recibidos y su `/recibidos` lista lo vencido.

- **La sincronización con Telegram, a elección y sin archivos por omisión** (2026-11-21, Edison: el PDF de un recibido
  salía a Telegram y volvía al chat, y el disco se llena). El ajuste del centro de control (`telegram_control`) suma
  `sincronizacion`: el sentido («ninguno», «salida», «entrada» o «ambos») y si viajan los archivos. De fábrica, los dos
  sentidos y solo mensajes. Sin salida no sale ningún aviso ni copia (tampoco se encola para después) y los temas del grupo
  no se tocan; sin entrada, nada del grupo entra al chat (un botón se contesta para no quedar cargando); «ninguno» calla
  toda escritura como la pausa. Con solo mensajes, un aviso y una persona nombran sus archivos («📎 En Qillqa: …») en vez
  de subirlos, y lo que llega del grupo no se baja (con /registrar o /mediateca se dice por qué). Y lo que el bot subió no
  vuelve a bajar: su `file_unique_id` queda anotado con la ruta local (`telegram_propios`) y, si vuelve, entra al chat
  como enlace duro de su original. Lo ofrece «conversaciones.v1».`bot_sincronizacion`; `bot_estado` la muestra.

- **Las fuentes del chat, en APA 7** (2026-11-16, Edison: «estrictamente en sistema APA, en todo el sistema»): `f.referencia` escribe una fuente como referencia APA entera, escapada y con el título en cursiva (las marcas de `tiqsi.apa.CURSIVA`). La usan la ejecución del presupuesto, la ficha de un indicador (una sola referencia en vez de institución, cita, publicación y dirección sueltas y recortadas), /serie, /grafico y comparar (`_apa`: la fuente del paquete, su URL y el año del estudio; sin autor, la institución), y la ficha de una pieza de prensa (`referencia_noticia`). Las instituciones van con su nombre, no la sigla (`_fuente`); la lista de temas ya no recorta sus fuentes (van en la ficha del tema, como «Instituciones»).

- **El módulo de normas y estudios se llama «Yachay»** (2026-11-15, fase H de `yachay/docs/propuesta-escritura-en-qillqa.md` §6): en Telegram, la ayuda y los encabezados de sus órdenes («Yachay · Hoy»), los pies («el resto, en Yachay»), lo que no está en el acervo y adónde lleva un pegado en el chat. Los temas y las secciones del chat («Inteligencia Legislativa», «Inteligencia · Alertas normativas») no cambian: son claves guardadas (`canales.categoria`) y su contenido es legislativo.
- **El texto de una norma corregido** (2026-11-15, prompt 32 y esquema `texto-de-norma` de Qillqa): la web del chat reconoce el
  bloque antes de enviarlo («Inteligencia Legislativa › Normas»); revisarlo y guardarlo es de la ficha de la norma.
- **La idea de ley** (2026-11-15, prompt 31 y esquema `idea-de-ley` de Qillqa): la web del chat reconoce el bloque antes de
  enviarlo («Inteligencia Legislativa › Ideas de ley»); revisarlo y guardarlo es de Ideas de ley.

- **Citar un aviso anterior** (2026-11-15, «Volver a enviar a Telegram» de la Mesa de Partes): `publicar_sistema` acepta
  `responde_a_id`; en el chat sale como respuesta a ese mensaje (que no se retira) y en Telegram responde a su copia del grupo
  (`reply_parameters`, `copia_citable`). Sin cita, como siempre: el bot no cita lo que contesta.

- **La noticia que se comparte** (2026-11-14, prompt 30 y esquema `noticia` de Qillqa). La web del chat reconoce el bloque
  `noticia` antes de enviarlo («Noticias (el tema de su ámbito) · se ofrecerá registrarlo»), y en Telegram el aviso cuya
  tarjeta pide `vista_previa` sale con la vista previa de su enlace (el de la noticia, al final del aviso); los demás
  avisos siguen sin ella.
- **Centro de control del bot** (2026-11-14). `rimay/control_bot.py` guarda en un solo ajuste (`telegram_control`, sin
  tabla nueva) el modo silencio y los permisos de las órdenes que el administrador ajusta desde Qillqa. Con la pausa, el
  bot no escribe en el grupo (avisos, respuestas ni temas nuevos; `_mandar` lo corta) y lo que se publica mientras tanto
  no entra a la cola de copias: al reanudar no se suelta de golpe. Cada orden puede subirse a administración, apagarse o
  negarse a una cuenta; el nivel de fábrica es un piso (una de administración no se abre al equipo) y `/ayuda`, `/menu`
  y `/start` no se apagan. El último envío aceptado y los errores recientes del Bot API quedan en memoria. «conversaciones.v1»
  suma `bot_estado`, `bot_comprobar`, `bot_pausar`, `bot_ordenes`, `bot_fijar_orden`, `bot_cuentas` y `bot_temas`.

- **Diseño medido en el chat** (2026-11-14). Los colores de persona bajan la luz en OKLCH (el tono se conserva) hasta
  ≥ 4,5:1 sobre la cita de la burbuja propia (#E0E0E2) y con las iniciales blancas: el nombre citado daba 3,50:1; lo
  prueba `pruebas/chatDiseno.test.ts`. Las iniciales del avatar van al paso más cercano de la escala (`pasoDeEscala`:
  15,96 → 16, 12,16 → 12; el avatar de 18 px del celular, de 8 a 11). Una sola acción rellena: con una conversación
  abierta al lado, «Nuevo» va delineado; con el hilo abierto, el botón redondo de la conversación también, y solo el
  del hilo queda relleno.

- **El chat en el celular, como WhatsApp** (2026-11-13, Edison: un día solo con el celular «fue horrible»). La búsqueda
  de la lista filtra al instante las conversaciones y las personas por su nombre, sin tildes ni mayúsculas
  (`coincidenConversaciones`), arriba de los mensajes; una persona sin directo lo abre. El servidor busca los mensajes
  sin tildes, por comienzo de palabra y con todas las palabras («presupu» halla «Presupuesto»; `translate(lower(…))`,
  sin `unaccent`), además del texto completo de siempre, hasta 50. En una pantalla táctil Enter salta de línea y se
  envía con el botón, que ya no le quita el foco al campo. Los botones ocultos de la burbuja no reciben toques; la
  burbuja va memoizada con manejadores estables. La resta de la barra inferior cuenta la franja segura del iPhone, el
  ajuste al teclado rige también en tabletas y abrir una conversación en el celular apila una entrada: Atrás vuelve a
  la lista. «N respuestas», quitar y anotar una imagen por enviar y limpiar la búsqueda crecen a 36–40 px al tacto.

- **Un documento se busca por su número en un solo lugar** (2026-11-13, «Asistente · arreglos del motor» de Qillqa):
  `ordenes_extra/_documento.py` (`referencia`, `candidatos`) lo usan el grupo de Documentos y `/abrir`, que antes copiaba
  la lectura del número y el filtro por serie y año. `/abrir documento 245` pide ahora al módulo el filtro `numero` y
  `anio` en vez de listar por texto hasta mil filas (con un Qillqasqa anterior, por texto, como antes). Lo que se ve no
  cambia: en un lugar compartido, solo lo público; en «Mis notas», también los borradores propios.

- **`/reabrir_tarea`** (2026-11-12, «Asistente · funciones que faltan en los contratos» de Qillqa): lo hecho o cancelado
  vuelve a «Por hacer», con confirmación, por `tareas.v1`.`reabrir` (alias `tarea_reabrir`, frase «reabre la tarea N»);
  lo automático y lo abierto no se reabren. La ficha de una tarea cerrada ofrece «Reabrir», y lo cerrado que se quiere
  asignar, cambiar de plazo o completar dice cómo reabrirlo. Con un Minka sin `reabrir`, se dice lo de siempre (se
  reabre desde Tareas) y no se prepara ninguna operación.

### 2026-11-12 · Escala de diseño de Qillqa

- Tamaños y pesos escritos a mano llevados a la escala de `qillqa/frontend/src/diseno.ts` (letra 11 a 24 px; pesos
  400, 600 y 700; el 500 pasa a 400); colores fijos y controles de menos de 24 px corregidos donde la medición los
  encontró (qillqa/docs/plataforma/rediseno-macos.md §Tercera fase).

- **Lo nuevo de los contratos, con el camino de antes de respaldo** (2026-11-12, «Asistente · funciones que faltan en los
  contratos» de Qillqa): `conversaciones.v1` ofrece `contar_muestras` (cuenta lo que `retirar_muestras` retiraría);
  `/pedidos_info` pide `es_pedido` al módulo; `/novedades 0.1.0` trae las de esa versión; el departamento de una pregunta
  se reconoce también por la lista del Observatorio (`departamentos`); y `/pls` entiende las etapas que da Inteligencia
  Legislativa (`etapas`). Con un módulo anterior, todo sigue como estaba.

- **Arreglos del motor de órdenes** (2026-11-12, «Asistente · arreglos del motor» de Qillqa):
  - una «/orden» que no existe en la web contesta «No conozco la orden /x», con las parecidas; `firmar` es alias de
    `/doc_solicitar_firma`; «bot, ¿qué tareas tengo?» lleva a /mistareas;
  - `/cancelar` cancela todo lo pendiente de la persona en cualquier tema, cierra sus formularios a medio llenar y dice
    cuántas ya habían vencido;
  - una confirmación que nadie pulsa pierde sus botones al vencer (`operaciones.vigilar_vencidas`, cada minuto);
  - los botones de /buscar dicen «Recibido N.º 32»; dos indicadores con el mismo nombre se distinguen en /grafico;
  - un botón de Herramientas deja el trabajo a nombre de quien lo pulsó.

- **Las copias a Telegram sobreviven al reinicio** (2026-11-12, hueco I de Qillqa): lo que una persona escribe en un tema
  y los avisos de los módulos se anotan en `rimay_telegram_pendientes` antes de salir al grupo (`telegram.encolar`) y dejan
  la cola al salir. Si la API se reinicia con el envío en curso, el puente las reintenta al arrancar
  (`reanudar_pendientes`), una a una y sin repetir las que el mensaje ya anota como enviadas; tras tres intentos o 24 horas
  salen de la cola con su motivo en el registro. La tabla la crea `create_all`. Ediciones, borrados y cambios de tema
  siguen en memoria.

- **Lo vinculado, vigente también en vivo** (2026-11-12, «Todo vinculado, lo que falta» de Qillqa): el mensaje nuevo,
  el puesto al día (`actualizar`) y el movido de tema se difunden con su `entidad_etiqueta` (`vigentes_seguro`), como la
  lista; antes la web mostraba «Documento 12» o se quedaba con la etiqueta vieja. Y el canal de un proyecto de ley se lista
  con su código y su título VIGENTES (`nombre_de_proyecto`) mientras conserve el nombre con que se creó; uno renombrado
  por una persona queda.

- **Los avisos de módulo, completos** (2026-11-12, el pendiente del 2026-11-09 de Qillqa): el chat guarda las entidades
  `observatorio:` (Qhawana) e `inteligencia:` (Yachay), que antes quedaban vacías, y los `adjuntos` de `publicar_sistema`
  (los gráficos del Observatorio y los archivos de los avisos de reglas de Qillqa) entran al chat como archivos del mensaje
  (`chat.archivos_de_adjuntos`) por enlace duro, sin ocupar disco; si el enlace no se puede, solo se copia una imagen de
  hasta 2 MB. Se ven en la web y Telegram los sigue leyendo de su ruta.

- **El chat guarda más entidades** (2026-11-12, auditoría de integraciones de Qillqa, pendiente 9): `pieza`, `rend`,
  `norma` y `anuncio`; sus mensajes ya no pierden la entidad, el «Abrir» ni la puesta al día.

- **Sin «Cerrar» abajo donde está la X** (2026-11-12, Edison: «quita el botón Cerrar de abajo donde ya está la X»): las ventanas con título ya no repiten el cierre abajo; la X de la barra de arriba (Tiqsi web, `ventanaZen`) hace lo mismo. Donde el botón decía «Cerrar» o «Cancelar» según el caso, queda solo «Cancelar».

- **Los recibidos, por quién envía** (2026-11-11, Edison: «la elección de tema hay que reforzarla bien, no podemos
  confundirnos»): los cuatro temas de lo que llega se llaman «Recibidos · Nacional», «Recibidos · Internos (Congreso)»,
  «Recibidos · En físico» y «Recibidos · Región <departamento del .env>» (las claves no cambian; `nombrar_recibidos`
  renombra una vez lo que conserva el nombre de fábrica, y Telegram lo toma en su puesta al día). Al registrar un
  recibido desde el chat (Telegram con /registrar o un bloque pegado; la web con «Registrar»), si la Mesa de Partes ve un
  escaneo (`recibidos.v1.parece_escaneo`), el chat pregunta «¿Se recibió impreso?» con Sí y No: solo quien lo registró o
  un administrador, una vez; Sí lo pasa a «En físico» (`confirmar_impreso`). `/recibidos organizacion|entidad|empresa|particular`
  (o `tipo=`) filtra por quién envía (`tipo_remitente`). Con una Punku sin lo nuevo, no se pregunta y el filtro se ignora.

- **El video corto de un indicador** (2026-11-10, Edison: «videos bien cortitos sobre el comportamiento histórico o
  temporal de una variable… muy ejecutivo y elegante para el despacho»): `/video_indicador <indicador> [territorio]`
  (temas del Observatorio, del análisis presupuestal y de la inversión por CUI) responde con una línea y el MP4 de diez
  segundos que arma el Observatorio («observatorio.v1», `video`), que sube a Telegram como video. `/video <palabras>` llega
  al mismo lugar: «/video» sigue siendo alias de `/medio` (la Mediateca, «/video 12»), que con palabras y sin número lo
  pasa. Con menos de tres datos, sin ffmpeg en el servidor o con un Qhawana sin actualizar, lo dice. La ficha, la serie y
  el gráfico ofrecen el botón «🎬 Video».

- **El aviso y su archivo, un solo mensaje** (2026-11-10, Edison: el PDF de un aviso quedaba pegado al siguiente y
  parecía suyo): el aviso va como leyenda de su archivo; con varios, en un álbum con la leyenda en el último. Si el texto no
  cabe en una leyenda (1 000 caracteres), como antes. Editar, retirar y borrar tratan la leyenda (`editMessageCaption`,
  `editMessageMedia`).

- **Avisos del grupo más limpios en el celular** (2026-11-10, Edison): sin los botones «Abrir» y «Copiar»
  (`BOTONES_EN_AVISOS`), el cargo debajo del nombre sin sangría y el número del documento (y el STD, el CUI…) en negrita,
  sin el formato de código para copiar.

- **Nada entra solo desde el grupo** (2026-11-10, Edison): una foto o un video del grupo de Telegram se queda en el chat;
  entra a la Mediateca solo con `/mediateca`, y un documento a la Mesa de Partes solo con `/registrar`, en su leyenda o
  respondiendo a él.

- **Pasar el bot a otro grupo sin perder nada** (2026-11-10, Edison): un grupo nuevo empieza en adopción (el bot no crea
  temas; un aviso sin tema no cae al General); `/temas pendientes`, `/temas crear` y `/presentar [todos]` (mensaje de
  inicio, una vez por tema); `python -m rimay.temas_telegram exportar|importar` lleva el mapa de temas por clave a otra
  base (la de prueba).

- **Ayuda solo del tema, /comandos en su tema y respuestas sin sangría** (2026-11-10, Edison): `/ayuda` en un tema
  muestra solo lo de ese tema; `/comandos` lista todo solo en «Qillqa · Novedades y tutoriales» (y en el chat privado) y
  sale del menú corto del grupo; `Respuesta` alinea cada renglón a la izquierda (salvo `<pre>`); las fuentes del
  Observatorio dicen la institución, sin el «cálculo propio sobre…».

### Añadido

- **Descripciones breves y sin citas** (2026-11-10, Edison): las 223 órdenes con una descripción corta y exacta
  (media de 59 a 25 caracteres); `/menu` lista «/orden · descripción» sin el ejemplo (lo da `/ayuda`); el bot ya no
  cita en Telegram el mensaje al que contesta (orden, botón, archivo o foto).
- **Menú corto en el grupo de Telegram** (2026-11-10, Edison): Telegram no admite un menú «/» por tema; en el grupo
  quedan `/menu`, `/ayuda`, `/buscar`, `/resumen`, `/comandos` y `/cancelar` (alcance del chat), y el chat privado con el
  bot conserva el menú completo. `ordenes.MENU_GRUPO` y `ordenes.menu_grupo()`.
- **Catálogo de órdenes** (2026-11-10, Edison): `docs/catalogo-de-ordenes.md`, generado desde el registro con
  `python -m rimay.catalogo --aplicar` (simula sin la opción): las órdenes por tema, la referencia de cada una (sintaxis,
  alias, permiso, flujo y el archivo donde vive su respuesta) y los flujos de consulta, confirmación y formulario.
  `tests/test_catalogo.py` falla si quedó viejo.

### Cambiado

- **Lo reservado, con una sola regla** (2026-11-10, revisión adversaria; `ordenes_extra/_reserva.py`). Solo «Mis notas»
  (`Contexto.privado`) es un lugar privado; un `canal_id` en None ya no lo es (en Telegram es el General, un tema sin
  canal o un grupo sin temas, que lee el grupo entero). Así, en un lugar compartido: `/contacto` y `/persona` no muestran
  el celular ni el correo alterno; `/abrir documento` y `/proyecto` no listan borradores privados; `/acervo`, `/buscar` y
  `/cuaderno` buscan con lo del equipo y sin las notas en borrador. Mesa de Partes aplica la regla de Representación a la
  atención ciudadana, las denuncias y lo que firma una persona: sin remitente, resumen, notas ni archivos en `/recibido`,
  `/pdf`, las listas, `/buscar` y `/recibidos_csv`, y una búsqueda por un nombre no los trae.
- **«qillqa:» ya no llama al bot** (2026-11-10): solo el vocativo con coma («bot,», «qillqa,») o la mención; con dos
  puntos es como el equipo rotula un aviso sobre el sistema.
- **Lo que se le pide al asistente en la web no avisa a nadie** (2026-11-10): la orden y su respuesta se publican con
  `chat.publicar(..., alertar=False)`, sin sonido, push ni campana para los demás de un directo o un tema.
- `pyproject.toml` declara todos los paquetes de `rimay/` (`packages.find`): la rueda no traía `rimay.ordenes_extra`, y
  una instalación que no fuera editable no arrancaba. `tests/test_fronteras.py` recorre también los subpaquetes.

- En los avisos de Telegram, el cargo alinea con el nombre: espacios duros, tantos como mide la etiqueta (2026-11-09).
- «Copiar» en Telegram copia solo el texto, sin asteriscos; un aviso de más de 256 caracteres no lleva el botón (se copia
  entero al mantenerlo presionado). El número del documento, el registro STD, el expediente, «Responde a» y «Respondido
  con» se copian con un toque (2026-11-09).
- **Qillqa y Telegram, sincronizados** (2026-11-09):
  - **Fusionar temas sin perder nada** (`POST /canales/{id}/fusionar`, menú ⋮): los mensajes y los integrantes pasan al
    destino, el origen se archiva con su nota y lo que el sistema publicaba ahí llega al destino (`chat_fusiones`). En
    Telegram, el tema viejo se cierra con su historia.
  - **«Quitar de Telegram»** por tema (`canales.en_telegram`).
  - **`/buscar` del bot, solo en los temas del equipo**: antes también buscaba en los directos y en «Mis notas».
  - **Lo escrito en Qillqa sale firmado con el usuario.** Editar o borrar se refleja en los dos sentidos (`edited_message`).
  - **Los avisos del sistema suben sus archivos debajo** (`adjuntos`, con el `file_id` en caché). Un aviso que cambia de
    tema (`conversaciones.mover`) lleva su copia y sus archivos.
  - **Temas «Inteligencia Legislativa» y «Observatorio»** (sección «Observatorio y datos», ícono 📈).

- **Las respuestas del bot, más limpias** (2026-11-09; Edison: «que no se vea abrumador… los números alineados
  verticalmente… los comandos uno debajo de otro»). La bienvenida es un párrafo y, por módulo, las órdenes en columna. Las
  cifras van en un bloque alineado (`ordenes_formato.tabla`); las listas, agrupadas por estado o por día («🔴 Vencidos
  (7)», «📅 Hoy») con el número en ancho fijo y un detalle breve debajo (`grupo`, `fila`, `relativo`); los plazos dicen
  «venció hace 3 días» en vez de la fecha; las tareas, por plazo y sin la cola repetida del título; la búsqueda en el chat
  muestra de cada aviso solo su titular y su documento, con el tema y la hora.
- **Un solo General y los temas por sección en Telegram** (2026-11-09; Edison: «tenemos dos General… el tema Documentos ya
  no tiene uso… en Telegram no tenemos el agrupamiento de los temas»). El General de Qillqa es el General del grupo (lo
  que se escribe ahí entra al General de Qillqa); al arrancar, el puente borra del grupo el tema que se había creado para
  el General y los de temas archivados («Documentos»), y pone a cada tema el ícono de su sección (💬 Equipo, 📁 Mesa de
  Partes, 📝 Documentos, 📆 Agenda, 🏛 Legislativo, 📰 Prensa y medios, 🗣 Representación).

### Añadido

- **Un solo motor de órdenes para Telegram y el chat de Qillqa** (2026-11-10; Edison: «aumente sus capacidades a
  detalle»). `rimay/ordenes.py` atiende las dos entradas con el mismo registro (`orden()`, `buscador()`, `atender()`):
  `Contexto` (quién y dónde, con `privado` solo en «Mis notas»), `Respuesta` con botones y adjuntos, y `Confirmar`. En la
  web, la orden y su respuesta quedan en el tema y no salen a Telegram (`ordenes_web.py`, `POST /api/chat/operaciones/{id}`).
- **Las escrituras, con confirmación y auditoría** (2026-11-10): una orden que gestiona valida sin escribir y devuelve el
  resumen con «Confirmar» y «Cancelar»; solo quien la pidió (o quien administra) confirma, una vez y antes de 10 minutos.
  Cada una queda en `operaciones_chat` (pendiente, hecha, cancelada, vencida, rechazada, fallida); `/operaciones` y
  `/cancelar` las muestran y las anulan (`rimay/operaciones.py`).
- **Órdenes por tema para once grupos** (2026-11-10, `rimay/ordenes_extra/`): general, equipo, mesa, documentos, agenda,
  legislativo, inteligencia, datos, representación, prensa y herramientas, cada una en los temas donde vive; los nombres
  del catálogo de Edison van como alias de la misma orden. `/ayuda` lista primero lo del tema; las órdenes de
  administración solo se le muestran a quien administra.
- **Formulario guiado** (2026-11-10): una orden que escribe y llega sin datos contesta qué falta; la respuesta de quien
  la pidió (mismo tema, 10 minutos) trae los datos y sigue a la confirmación.
- **Un módulo de antes nunca da una traza** (2026-11-10): `FuncionAusente` y `CapacidadAusente` contestan que esa
  capacidad llega con la próxima actualización (`capacidad`, `tiene`).
- **Frases sin «/», sin IA y sin secuestrar la conversación** (2026-11-10, `rimay/intenciones.py`): se interpretan solo
  en el tema Consultas, con «bot,», «qillqa,» o la mención, o (en Telegram) contestando a una respuesta del asistente;
  en este último caso, en modo estricto: un acuse («Recibido, gracias», «Plazo vencido») es conversación. Cada orden
  declara sus `frases=` (palabras clave o expresión regular); un empate ofrece hasta 4 botones.
- **El registro completo, vigilado** (2026-11-10, `tests/test_registro.py`): ningún nombre ni alias repetido, ningún
  grupo pisa la orden de otro (`ordenes.REEMPLAZOS`), el menú «/» de Telegram no pasa de 100, lo de administración pide
  administrador, y cada orden, con los módulos apagados o «de antes», contesta sin el error genérico.
  `ordenes.sumar_alias` suma un alias a la orden de otro grupo sin volver a registrarla.
- `/pdf` sin número en un tema de Herramientas va a la herramienta; una leyenda «/orden» con su archivo en Herramientas
  la lee la herramienta; `/start <dato>` de un enlace profundo da la bienvenida; `telegram.temas_del_grupo()` da el mapa
  tema → hilo sin llamar a Telegram (2026-11-10).
- La tabla `operaciones_chat` nace con `create_all` al arrancar: hace falta reiniciar la API para estrenarla.

- **Los cuatro temas de Herramientas, operativos** (2026-11-09; Edison: «implementemos según sea el caso, de manera que
  todos los topics ya estén operativos al 100 %»), desde Telegram y desde la web, con Raphi por «pdf.v1»
  (`rimay/herramientas.py`): un archivo o un enlace al tema y el resultado vuelve al mismo tema, firmado «Herramientas»,
  con sus archivos (en Telegram, como documentos). Con la palabra en el mensaje («comprimir», «ocr», «word», «texto»,
  «unir», «pdf», «audio», «subtitulos», «redes», «png», «jpg», «webp») se hace eso; con una sola opción lógica, directo;
  con varias, un menú (botones `hz:<mensaje>:<opción>` en Telegram, acciones `herramienta` en la web, `POST
  /api/chat/mensajes/{id}/herramienta`), al que también se responde con la palabra. Cada opción corre una vez, en segundo
  plano, con «⏳ Procesando…» si tarda; un álbum de Telegram se atiende junto. En esos temas lo que llega ya no se
  registra en la Mesa de Partes ni en la Mediateca. El puente recibe además audios, notas de voz y videos redondos, y
  dice claro cuando un archivo pasa de los 20 MB que el bot puede bajar.

- **Las órdenes del bot, por módulo de Qillqa** (2026-11-09; Edison: «con un solo comando acceder a la información… las
  respuestas profesionales, ordenadas… cada módulo de Qillqa debe tener sus comandos»). `ordenes.py` (registro, menú «/»,
  bienvenida y `/ayuda <módulo>`), `ordenes_formato.py` (encabezado con emoji, secciones, campos en negrita, listas,
  fechas en hora de Lima, todo escapado; un mensaje largo se parte) y `ordenes_modulos.py`: 40 órdenes de solo lectura
  en Mesa de Partes, Documentos, Agenda, Tareas, Legislativo, Semana de representación, Inteligencia Legislativa,
  Viáticos, Directorio y consulta, y Chat. Cada una lee por el contrato del módulo; si el módulo no está, lo dice; un
  fallo se anota y responde con un aviso. Lo oculto o privado de Gestión documental no sale (`documentos.v1.publicos`).
  La bienvenida deja el «Este grupo es un canal del chat…» por una presentación institucional. Reemplaza `ORDENES`,
  `AYUDA`, `respuesta_resumen` y `respuesta_caso` de `telegram.py`.

- **Los temas como un tablero, con un aviso vivo por cosa** (2026-11-09; Edison: «cuando pase de un tópico a otro el
  mensaje debe eliminarse del antiguo… como mover pósits en un tablero»). `FLUJOS` agrupa los temas de un recorrido (lo
  que llega: «Recibidos por atender» → «Recibidos atendidos»; lo que sale: «En revisión» → «Por firmar y enviar» →
  «Enviados» → «En seguimiento»; Agenda, Pleno y Comisiones, cada uno el suyo): al publicarse un aviso del sistema, el
  anterior de la misma entidad en su flujo se retira (`avisos_que_reemplaza`, `retirar`); en «Programación del día»
  queda solo el último. Lo retirado no se lista ni se ve (la web lo quita en vivo); el de una persona sigue como
  «Mensaje eliminado». «conversaciones.retirar» {entidad, flujo} saca una cosa del tablero. `reorganizar_temas`, una
  vez (ajuste `chat_tablero`): renombra los temas de fábrica que conservan su nombre, crea «Recibidos atendidos», pasa
  lo que llega a la sección nueva «Mesa de Partes», archiva «Documentos» y retira los avisos repetidos de antes,
  anotando sus ids para deshacerlo. La lista sigue el orden del flujo en cada sección (`ORDEN_TEMAS`).
- **La copia en Telegram sigue al aviso** (2026-11-09): cada mensaje guarda dónde quedó su copia en el grupo
  (`mensajes.telegram`); al retirarse se borra allá (más de 48 horas: queda una línea «↪️ Pasó a «…».» sin botones), al
  ponerse al día se edita, y al arrancar el puente renombra los temas del grupo como los de Qillqa y cierra los de temas
  archivados (`sincronizar_temas`; también al renombrar o archivar un tema en la web).

### Corregido

- **El reinicio no escribe en los temas** (2026-11-10): la huella de cada tema ya puesto al día se guarda en el ajuste
  `telegram_temas` (`sincronizado`), así un arranque sin cambios no edita ningún tema ni deja «tema editado» en el grupo;
  la única llamada es `getChat`. Cambiar un canal en la web pone al día solo ese tema (`sincronizar_temas(solo=)`).
- **Una actualización de Telegram no se atiende dos veces** (2026-11-10): el desplazamiento se guarda tras cada una; lo
  ya atendido no se repite y, tras arrancar, un mensaje que ya está en el chat no entra otra vez. Lo que falla se
  reintenta dos veces y se deja.
- Las órdenes de `ordenes_extra` se registran al arrancar (paso `_ordenes` del manifiesto), haya Telegram o no: una
  confirmación pulsada en la web justo tras un reinicio encuentra su orden (2026-11-10).
- **Telegram, listo para encender** (2026-11-09): el token ya no llega al registro (httpx registra cada petición con su
  URL y el Bot API lleva el token en la ruta: un filtro lo tapa como `bot<token>`); si `getUpdates` responde con error
  (401 token que no vale, 409 webhook u otra instancia leyendo), el puente lo dice una vez y reintenta cada minuto en vez
  de repetir sin pausa; sin `TELEGRAM_CHAT` no lee ningún chat (antes leía cualquiera, también los privados al bot) y
  solo envía.
- **La barra de desplazamiento de la lista de conversaciones, de la conversación y del panel del vínculo** (2026-11-09):
  con `Desplazable` de Tiqsi web, fina y tenue, se ve aunque el navegador esconda la suya (Zen y Firefox en Linux); la
  conversación sigue abriendo en el último mensaje.

### Añadido

- **El aviso en Telegram, como la tarjeta de la web** (2026-11-09, Edison, con la captura de un «Recibido respondido»:
  «debe ser igual al del sistema Qillqa… su botón de Copiar… y Abrir… no solo los botones sino la información
  también»): el mismo texto del aviso, con quien lo firma arriba («Mesa de Partes», «Agenda»…), y los botones de sus
  acciones con su nombre («Abrir», no «Abrir en Qillqa») y «Copiar», que copia el texto tal cual (con sus asteriscos):
  el botón nativo de Telegram si cabe en 256 caracteres; si no, el bot responde en el mismo tema con el texto en un
  bloque que se copia con un toque y lo borra a los dos minutos (el bucle atiende `callback_query`).
- **Los temas del chat, en el grupo de Telegram** (2026-11-09, Edison: «las capacidades del bot deben ser las mismas
  que las de los mensajes automáticos que hace el sistema en la web»; elegidas: un tema por cada tema, todos los del
  sistema, con botón). Cada aviso del sistema de un tema abierto (`publicar_sistema`) sale también a su tema de Telegram,
  que el bot crea la primera vez (`createForumTopic`; el mapa, en `rimay_ajustes.telegram_temas`), con las *negritas*
  como negritas y el botón «Abrir en Qillqa» (`QILLQA_URL_PUBLICA` + `/ir?a=<entidad>`, o la ruta de su acción). Lo
  que se escribe en un tema de Telegram entra al mismo tema de Qillqa, y lo que el equipo escribe en un tema abierto de
  Qillqa sale a su tema de Telegram; las respuestas del bot caen en el tema del mensaje. Solo temas abiertos al equipo
  (nada de directos, grupos ni temas privados). Sin temas en el grupo, los avisos van al hilo principal con el nombre de
  su tema delante. Los envíos van en segundo plano, de a uno y con un respiro (429: espera lo que pide Telegram); un
  tema borrado en Telegram se vuelve a crear. `comprobar` dice si el grupo tiene temas, si el bot puede crearlos
  («Gestionar temas») y si hay enlace público para el botón.
- **La ayuda del bot como la de BotFather, en español, y el menú «/»** (2026-11-09, Edison, con capturas del grupo de
  prueba): `/ayuda` responde en secciones (Mesa de Partes, Chat, Ayuda, Archivos) con una orden por línea y su
  descripción (`parse_mode` HTML); al arrancar, el puente registra el menú de órdenes en español (`setMyCommands`, desde
  `ORDENES`), que Telegram muestra en el botón «/» y al escribir «/». Las respuestas ya no empiezan con «Qillqa:» (el bot
  ya se llama así); `/buscar` dice qué falta: el texto o vincular la cuenta. Un mensaje de un grupo que no es
  `TELEGRAM_CHAT` se anota una vez con su id y su nombre, para pasar del grupo de prueba al del despacho.
- **Los archivos adjuntados en Qillqa llegan al grupo de Telegram** (2026-11-09; era el pendiente del 2026-11-07): en el
  canal `telegram:<chat>`, cada archivo del chat sube al grupo (foto, video o documento según su tipo, con «autor:
  nombre» de leyenda); lo que no es un archivo (una referencia a un recibido o un documento) o pasa de 50 MB se nombra
  en el texto, como antes.
- **`python -m rimay.telegram comprobar`** (2026-11-09): dice si el bot está conectado sin mostrar el token: si el token
  vale, si lee todo el grupo (privacidad), si hay un webhook puesto, el grupo de `TELEGRAM_CHAT` y el papel del bot en él
  (o, sin `TELEGRAM_CHAT`, los grupos que le escribieron, para copiar su id), y los remitentes autorizados. Sale 0
  conectado, 1 con avisos, 2 fallo, 3 apagado. Solo lee del Bot API.
- **Telegram como extensión del chat** (2026-11-07, Edison: «Telegram debe funcionar como una extensión del módulo de Chat»):
  cada mensaje del grupo entra al canal `telegram:<chat>` a nombre de la cuenta autorizada (o firmado por el sistema con el
  nombre de Telegram), con sus archivos guardados como los del chat; se reconoce un bloque pegado y, si la cuenta puede, se
  registra; cada archivo entra por su puerta; lo que el equipo escribe en ese canal desde Qillqa sale al grupo
  (`reenviar_al_grupo`); `/buscar` busca en los chats que la cuenta ve. Sin token, nada cambia.

- **Telegram, con remitentes autorizados** (2026-11-07): `TELEGRAM_CUENTAS` («id:usuario,…») limita quién registra documentos (a nombre de SU cuenta) y consulta; las consultas de solo lectura `/pendientes` y `/cui <n>` (por `recibidos.v1`); el formato `analisis-documental` en el chat.
- El chat reconoce el formato `estudio-documental` (los estudios de documentos de Inteligencia Legislativa) (2026-11-03).
- El chat reconoce el formato `proyecto-ley-recibido` (prompt 25 de `06 legislativo`) y lo atribuye a la Mesa de Partes (2026-11-03).
- El chat reconoce el formato `mensaje-envio` (prompt 24 de `06 legislativo`) y lo atribuye a Gestión documental (2026-10-31).
- «Raphi ▸» en la tarjeta de un adjunto (comprimir, a Word, a PDF); solo descarga (Raphi R6, 2026-10-27).
- «Raphi ▸» sobre cada imagen por enviar: «Mandar esta» la cambia por la comprimida o achicada antes de subirla (Raphi R6, 2026-10-27).
- **El formato `mocion`** (2026-10-26) en `FORMATOS_PEGADO` (`web/src/componentes/chat/mensajes.ts`): un bloque de la
  moción de orden del día pegado en el chat ofrece abrir «Nueva moción» en Qillqa (prompt 21 de `06 legislativo`).
- **Rimay nace** (2026-10-22, fase 10.3 de Qillqa): el chat sale de Qillqa (commit `58b6228`) con su backend (`rimay/`: API,
  el chat, el puente con Telegram, su base propia, su contrato «conversaciones.v1» y el arranque solo), sus pruebas, su
  paquete web `@qillqa/rimay` (con su superficie pública) y las pruebas de su lógica, su página sola y la receta de su
  demo (`demo/`, sobre `tiqsi.demo`); su prueba de fronteras exige que no importe nada de Qillqa.
