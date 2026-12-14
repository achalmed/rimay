---
tipo: decision
titulo: "Decisiones de Rimay: el chat, su puente con Telegram y su asistente, con fecha"
estado: activo
---
# Decisiones de Rimay

Registro acumulativo, por tema, con la fecha de cada decisión (modelo: `qillqa/docs/decisiones.md`). Qué cambió en
cada versión está en `CHANGELOG.md`; cómo se usa y qué ofrece, en `README.md`. «Edison» es el dueño de la entidad, que
decide el producto; las decisiones anteriores al 2026-12-07 viven en `qillqa/docs/decisiones.md`, de donde salió el
chat.

## El puente con el grupo de Telegram

- **Lo que Qillqa manda a Telegram se gobierna desde Qillqa, no desde el cliente de Telegram** (2026-12-07, Edison).
  El 2026-12-07 una secretaria quiso borrar un aviso del bot desde Telegram Desktop y marcó «Delete all from Qillqa»,
  la casilla de moderación que borra TODOS los mensajes del bot en todos los temas del grupo: se perdieron las copias
  (los avisos siguen en Qillqa, porque nacen ahí). Ese menú es de Telegram y no se puede cambiar. La decisión: quitar
  una copia, reenviarla actualizada y saber qué registros tienen copia allá se hacen desde la ficha del documento.
  Edison descartó expresamente poner botones dentro de los mensajes de Telegram: la ficha es el único lugar.
- **Quitar una copia no depende de «Borrar también en Telegram»** (2026-12-07). Ese interruptor
  (`control_bot.borra_en_telegram`, apagado en producción desde el 2026-11-23 y así sigue) gobierna la sincronización
  AUTOMÁTICA: lo que una persona borra en el chat, borrado también en el grupo. `quitar_copia` es otra cosa: una orden
  puntual de una persona sobre un mensaje concreto, como la limpieza que el propio sistema hace sobre sus avisos
  reemplazados (`retirar_copias`, 2026-11-23), que tampoco depende de él. Por eso comparten el mismo paso de salida.
- **Quitar la copia no toca el aviso en Qillqa** (2026-12-07): el aviso sigue vivo en el chat, con su hilo y sus
  reacciones; solo desaparece del grupo. Hasta hoy el único camino era borrar el mensaje en el chat, que es más de lo
  que se pedía.
- **La anotación de la copia se conserva al quitarla** (2026-12-07): se añade `quitado_en` y no se vacía nada. El
  indicador de Qillqa necesita distinguir tres estados, no dos: «nunca salió al grupo» (sin copia anotada), «está en
  el grupo» y «salió y se quitó».
- **La copia que Telegram ya no deja borrar queda reducida a una línea sobria** (2026-12-07, como el retiro de avisos
  del 2026-11-24): pasadas 48 horas un bot no puede borrar si no es administrador del grupo, así que el mensaje se
  edita a «🚫 Copia retirada desde Qillqa. El aviso sigue ahí.» y sin botones. Cuenta como quitada: allá ya no hay un
  aviso, y pedirlo otra vez no cambiaría nada.
- **Con el bot en pausa no se quita nada** (2026-12-07): Telegram sí dejaría borrar (`deleteMessage` no escribe en el
  grupo), pero la línea de respaldo no saldría y la copia quedaría a medias. La orden espera a que se le quite la
  pausa, y lo dice.
- **El indicador se pinta con una sola consulta** (2026-12-07): `copias_telegram` resuelve toda la lista de entidades
  de golpe, porque Qillqa lo muestra en fichas y en listas de decenas de filas.
- **Telegram se queda; el chat propio pasa a suspenso** (2026-12-09, Edison: «eso de chat propio va a quedar en
  suspenso, vamos a seguir usando Telegram sí o sí»). Deroga la decisión del 2026-10-06
  (`qillqa/docs/decisiones.md`), que daba el puente por transitorio hasta reemplazar a Telegram por un chat dentro
  del sistema. Rimay sigue siendo el chat del sistema y el dueño del puente; lo que queda en suspenso es la
  migración. Consecuencia: el puente no es código de transición y se mantiene como pieza permanente, y conviene
  revisar si algo se estaba construyendo solo para esa migración.
- **El enlace «Abrir en Qillqa» pasará a abrir la Mini App, y sigue siendo un enlace** (2026-12-09). Qillqa se
  mostrará dentro de Telegram como Mini App (el diseño, en `qillqa/docs/plataforma/propuesta-mini-app-telegram.md`),
  y se abre con el enlace directo `t.me/<bot>/<app>?startapp=…`: el mismo `<a href>` que el bot ya escribe, con otra
  dirección de destino. **No se añade ningún botón a los mensajes**, por la decisión del 2026-12-07 de arriba. Las
  seis copias de ese enlace (`ordenes_modulos.py`, `ordenes_extra/mesa.py`, `agenda.py`, `legislativo.py`,
  `inteligencia.py`, `equipo.py`) se centralizan en una función, que es también donde se comprueba `/api/health`
  para no escribir el enlace de la Mini App cuando el sistema no responde.
