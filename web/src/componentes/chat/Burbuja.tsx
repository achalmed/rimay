/**
 * UN MENSAJE (fase 8.3; aspecto WhatsApp/Telegram desde 2026-10-12, fase 9.4): burbuja de radio
 * grande con cola sutil, las propias a la derecha en vino suave y las ajenas en blanco con el
 * nombre en el color de la persona (`colorDePersona`), la hora pequeña dentro, abajo a la
 * derecha. Los seguidos del mismo autor se agrupan (`inicio`/`fin`: el nombre va en el
 * primero; el avatar y la cola, en el último). Los del sistema (`autor_id` nulo) van en una
 * píldora centrada con sus botones pequeños («Registrar en Agenda», «Abrir y revisar»…).
 *
 * Gestos: pulsación larga (táctil) o el botón al pasar el ratón abren la barra de reacciones
 * (`EMOJIS`) con responder, copiar, editar y eliminar; deslizar a la derecha responde en hilo.
 * Un bloque `tipo: …` largo se muestra plegado («Ver el bloque»). Las acciones del mensaje
 * (registrar el bloque, mandar el archivo a Recibidos o a la Mediateca, abrir una ruta) las
 * ejecuta quien lo pinta (`alAccion`); las ya hechas (`hechas`) desaparecen.
 *
 * 2026-10-13: lo que publica el sistema con su tarjeta (numerado, llegó, agendado…) se pinta con
 * `TarjetaSistema` (ordenado, una sola acción, sin repetir el número); lo propio lleva junto a la
 * hora las marcas ✓ enviado · ✓✓ recibido · ✓✓ en color leído (`entrega.ts`), y la barra de la
 * pulsación larga ofrece «Info» («Leído por…»).
 *
 * 2026-10-18: el texto lleva el formato de WhatsApp y Telegram (`*negrita*`), y lo que el sistema
 * escribe como una persona (`tarjeta.estilo === 'mensaje'`: el recibido, la agenda, el estado del
 * expediente…) va en una burbuja ajena firmada por «Mesa de Partes», «Agenda»…, con «Abrir» y «Copiar».
 *
 * 2026-11-10: los botones del bot (`orden`: un atajo que envía la orden; `operacion`: Confirmar o
 * Cancelar una escritura) van como botones de texto en una fila o, si son más de tres o no caben,
 * en una lista vertical, con 40 px de alto en el celular (`disposicionAcciones` de `mensajes.ts`).
 *
 * 2026-11-13: la burbuja va memoizada (`memo`): sus manejadores reciben el mensaje (`alResponder(m)`…)
 * para que quien la pinta pase las mismas funciones a todas (estables, `Conversacion.tsx`) y escribir,
 * «está escribiendo…» o un mensaje nuevo no vuelvan a pintar toda la conversación. Los botones que
 * aparecen al pasar el ratón no reciben toques mientras están ocultos (en una laptop táctil, un toque
 * caía en «Eliminar» sin verlo).
 */
import { memo, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Divider from '@mui/material/Divider'
import IconButton from '@mui/material/IconButton'
import Popover from '@mui/material/Popover'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import AddReactionOutlinedIcon from '@mui/icons-material/AddReactionOutlined'
import ContentCopyOutlinedIcon from '@mui/icons-material/ContentCopyOutlined'
import DoneAllIcon from '@mui/icons-material/DoneAll'
import DoneIcon from '@mui/icons-material/Done'
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined'
import ScheduleIcon from '@mui/icons-material/Schedule'
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline'
import EditOutlinedIcon from '@mui/icons-material/EditOutlined'
import ForumOutlinedIcon from '@mui/icons-material/ForumOutlined'
import LinkIcon from '@mui/icons-material/Link'
import ReplyOutlinedIcon from '@mui/icons-material/ReplyOutlined'
import { copiarTexto, rutaVinculo, abrirTarjeta } from './apoyo'
import { CURVA, PALETA, modo } from '@qillqa/tiqsi'
import Adjunto from './Adjunto'
import VistaEncuesta from './Encuesta'
import TarjetaSistema, { AvatarSistema, colorDeIcono, tieneTarjeta } from './TarjetaSistema'
import type { EstadoEntrega } from './entrega'
import AvatarPersona from './Avatar'
import {
  bloqueLargo, claveAccion, disposicionAcciones, EMOJIS, esMensajeHumano, fragmento, horaDe, letraDePersona, lineasOrdenadas, nombreEntidad, partirBloque, pesoAccion, plural,
  rotuloAccion, tituloBloque, trozosConFormato,
  type Accion, type Mensaje,
} from './mensajes'

interface Props {
  m: Mensaje
  propio: boolean
  puedeEliminar: boolean
  /** Dentro de un hilo no se vuelve a abrir otro hilo. */
  enHilo: boolean
  resaltado: boolean
  cuentas: string[]
  /** Primero y último de un grupo de seguidos del mismo autor (`marcarConsecutivos`). */
  inicio: boolean
  fin: boolean
  /** En un hilo: el mensaje al que se responde, citado en la burbuja. */
  citado?: Mensaje | null
  /** Claves `${mensaje}:${índice}` de las acciones ya ejecutadas. */
  hechas?: ReadonlySet<string>
  // Los manejadores reciben el mensaje: así quien pinta pasa la MISMA función a todas las burbujas (memo).
  alResponder?: (m: Mensaje) => void
  /** «Responder» cita en la misma conversación (directos) en vez de abrir un hilo. */
  cita?: boolean
  alEditar?: (m: Mensaje) => void
  alEliminar?: (m: Mensaje) => void
  alReaccionar?: (m: Mensaje, emoji: string) => void
  alAccion?: (a: Accion, clave: string) => Promise<void>
  alFallar: (texto: string) => void
  /** Encuesta (fase 9.6): votar una opción y cerrarla (autor o quien administra). */
  alVotar?: (m: Mensaje, opcion: number) => Promise<void>
  alCerrarEncuesta?: (m: Mensaje) => Promise<void>
  puedeCerrarEncuesta?: boolean
  /** Marca de entrega de un mensaje propio (2026-10-13). */
  entrega?: EstadoEntrega
  /** «Info» del mensaje propio: quién lo recibió y quién lo leyó. */
  alInfo?: (m: Mensaje) => void
  /** El anterior también es del sistema (las tarjetas seguidas van más juntas). */
  seguidaSistema?: boolean
  /** Llegó (o se envió) con la conversación ya abierta: entra suave, subiendo un poco (2026-12-13). */
  nuevo?: boolean
}

/** La entrada de un mensaje nuevo: sube 6 px y aparece, sin rebote. Solo rellena hacia atrás (`backwards`): al terminar
 *  no deja su `transform` puesto, que taparía el del gesto de deslizar para responder. */
const ENTRA = {
  '@keyframes rimay-mensaje-entra': { from: { opacity: 0, transform: 'translateY(6px)' }, to: { opacity: 1, transform: 'none' } },
  animation: `rimay-mensaje-entra 240ms ${CURVA} backwards`,
  '@media (prefers-reduced-motion: reduce)': { animation: 'none' },
} as const

const PULSACION_MS = 450
const DESLIZ_PX = 56

const ROTULO_ENTREGA: Record<EstadoEntrega, string> = { pendiente: 'Pendiente de envío', enviado: 'Enviado', recibido: 'Recibido', leido: 'Leído' }

/** ✓ enviado · ✓✓ recibido · ✓✓ en color leído · reloj pendiente (como en WhatsApp, con la paleta de Qillqa). */
export function MarcaEntrega({ estado, sobreTinta }: { estado: EstadoEntrega; sobreTinta?: boolean }) {
  // Sobre la burbuja en tinta no hay color que valga: leído va pleno y lo demás, atenuado.
  const sx = sobreTinta
    ? { fontSize: 16, verticalAlign: '-3px', ml: 0.4, color: 'inherit', opacity: estado === 'leido' ? 1 : 0.55 }
    : { fontSize: 16, verticalAlign: '-3px', ml: 0.4, color: estado === 'leido' ? PALETA.info : PALETA.textoTenue }
  const Icono = estado === 'pendiente' ? ScheduleIcon : estado === 'enviado' ? DoneIcon : DoneAllIcon
  return <Icono sx={estado === 'pendiente' ? { ...sx, fontSize: 13, verticalAlign: '-2px' } : sx} aria-label={ROTULO_ENTREGA[estado]} titleAccess={ROTULO_ENTREGA[estado]} />
}

/** La hora (y «editado») que va dentro de la burbuja, abajo a la derecha: flota al final de la última línea del texto. */
function Pie({ texto, estado, sobreTinta }: { texto: string; estado?: EstadoEntrega; sobreTinta?: boolean }) {
  return (
    <Box component="span" sx={{ float: 'right', ml: 1, mt: '6px', position: 'relative', top: 1, fontSize: 11, lineHeight: 1.2, color: sobreTinta ? 'primary.contrastText' : PALETA.textoTenue, whiteSpace: 'nowrap', userSelect: 'none' }}>
      <Box component="span" sx={{ opacity: sobreTinta ? 0.7 : 1 }}>{texto}</Box>
      {estado && <MarcaEntrega estado={estado} sobreTinta={sobreTinta} />}
    </Box>
  )
}

/** ¿El último trozo del texto es el botón «Ver el bloque»? Entonces la hora no cabe dentro y va debajo. */
function ultimoEsBoton(texto: string, abierto: boolean): boolean {
  const { bloque, despues } = partirBloque(texto)
  return bloque !== null && bloqueLargo(bloque) && !abierto && !despues
}

const PARRAFO = { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.4, '&::after': { content: '""', display: 'block', clear: 'both' } } as const

/**
 * Los trozos de un texto ya formateado (`trozosConFormato`): mención, negrita y, desde 2026-10-18, los
 * enlaces, que se abren en otra pestaña. El enlace detiene el gesto de la burbuja (pulsación larga,
 * deslizar para responder) para que tocarlo no abra la barra ni responda.
 */
function Trozos({ texto, cuentas, sobreTinta }: { texto: string; cuentas: string[]; sobreTinta?: boolean }) {
  const acento = sobreTinta ? 'inherit' : 'primary.main'
  return (
    <>
      {trozosConFormato(texto, cuentas).map((x, i) =>
        x.enlace ? (
          <Box key={i} component="a" href={x.enlace} target="_blank" rel="noopener noreferrer"
            onPointerDown={(e: React.PointerEvent) => e.stopPropagation()} onClick={(e: React.MouseEvent) => e.stopPropagation()}
            sx={{ color: acento, textDecoration: 'underline', textUnderlineOffset: 2, fontWeight: x.negrita ? 700 : undefined, wordBreak: 'break-all' }}>
            {x.texto}
          </Box>
        ) : x.mencion ? <Box key={i} component="span" sx={{ fontWeight: x.negrita ? 700 : 600, color: acento }}>{x.texto}</Box>
          : x.negrita ? <Box key={i} component="strong" sx={{ fontWeight: 700, fontStyle: x.cursiva ? 'italic' : undefined }}>{x.texto}</Box>
          : x.cursiva ? <Box key={i} component="em">{x.texto}</Box> : <span key={i}>{x.texto}</span>,
      )}
    </>
  )
}

/**
 * El texto con menciones y, si trae un bloque `tipo: …`, el bloque en monoespaciada (plegado si
 * es largo). `pie` (la hora) se cuelga al final del último trozo.
 */
function Texto({ texto, cuentas, tenue, pie, abierto, alAlternar, sobreTinta }: { texto: string; cuentas: string[]; tenue?: boolean; pie?: React.ReactNode; abierto: boolean; alAlternar: (v: boolean) => void; sobreTinta?: boolean }) {
  const { antes, bloque, despues } = partirBloque(texto)
  const largo = bloqueLargo(bloque)
  const parrafo = (t: string, conPie: boolean) =>
    t || conPie ? (
      <Typography variant="body2" component="div" sx={{ ...PARRAFO, fontSize: { xs: 16, md: 14 }, color: sobreTinta ? 'primary.contrastText' : tenue ? 'text.secondary' : 'text.primary' }}>
        <Trozos texto={t} cuentas={cuentas} sobreTinta={sobreTinta} />
        {conPie && pie}
      </Typography>
    ) : null
  if (bloque === null) return parrafo(texto, true)
  const pieEnPre = !despues && !(largo && !abierto)
  return (
    <>
      {parrafo(antes, false)}
      {largo && !abierto ? (
        <ButtonBase onClick={() => alAlternar(true)} sx={{ display: 'flex', alignItems: 'center', gap: 0.75, width: '100%', textAlign: 'left', mt: antes ? 0.5 : 0, px: 1, py: 0.6, borderRadius: 1.5, bgcolor: PALETA.velo, fontFamily: 'ui-monospace, monospace', fontSize: 13 }}>
          <Typography component="span" noWrap sx={{ flex: 1, minWidth: 0, fontFamily: 'inherit', fontSize: 'inherit', color: 'text.secondary' }}>{tituloBloque(bloque)}</Typography>
          <Typography component="span" sx={{ fontSize: 13, fontWeight: 600, color: 'primary.main', flexShrink: 0 }}>Ver el bloque</Typography>
        </ButtonBase>
      ) : (
        <Box component="pre" sx={{ ...PARRAFO, m: 0, mt: antes ? 0.5 : 0, px: 1, py: 0.6, borderRadius: 1.5, bgcolor: PALETA.velo, fontFamily: 'ui-monospace, monospace', fontSize: 13, maxHeight: 420, overflow: 'auto' }}>
          {bloque}
          {largo && <Box component="span" onClick={() => alAlternar(false)} sx={{ display: 'block', mt: 0.5, fontFamily: 'inherit', fontWeight: 600, color: 'primary.main', cursor: 'pointer' }}>Ocultar el bloque</Box>}
          {pieEnPre && pie}
        </Box>
      )}
      {parrafo(despues, Boolean(despues))}
    </>
  )
}

/** Ancho de la columna de la marca (el emoji o la viñeta) en un mensaje ordenado. */
const COLUMNA = '1.7em'

/**
 * Un mensaje escrito como en Telegram (2026-10-18): una fila por línea con la marca en su columna y
 * el texto al lado, con sangría colgante (lo que salta de línea queda bajo el texto, no bajo el
 * emoji); la línea sin marca va en la columna del texto y la viñeta, un nivel adentro. La hora se
 * cuelga al final de la última línea.
 */
function TextoOrdenado({ texto, cuentas, pie }: { texto: string; cuentas: string[]; pie: React.ReactNode }) {
  const lineas = lineasOrdenadas(texto)
  const ultima = lineas.map((l) => !l.vacia).lastIndexOf(true)
  return (
    <Typography variant="body2" component="div" sx={{ fontSize: { xs: 16, md: 14 }, lineHeight: 1.4, color: 'text.primary', overflowWrap: 'anywhere', '&::after': { content: '""', display: 'block', clear: 'both' } }}>
      {lineas.slice(0, ultima + 1).map((l, i) =>
        l.vacia ? <Box key={i} sx={{ height: '0.55em' }} /> : (
          <Box key={i} sx={{ display: 'flex', alignItems: 'baseline', pl: l.nivel ? COLUMNA : 0 }}>
            <Box component="span" aria-hidden={!l.marca} sx={{ flex: `0 0 ${COLUMNA}`, textAlign: l.marca === '•' ? 'center' : 'left', color: l.marca === '•' ? 'text.secondary' : undefined }}>{l.marca}</Box>
            <Box component="span" sx={{ flex: 1, minWidth: 0, whiteSpace: 'pre-wrap' }}>
              <Trozos texto={l.texto} cuentas={cuentas} />
              {i === ultima && pie}
            </Box>
          </Box>
        ),
      )}
    </Typography>
  )
}

/** El botón de una fila del bot: de texto, con el alto de un toque; «Confirmar» relleno y «Cancelar» tenue. */
const BOTON_FILA = { minHeight: { xs: 40, md: 36 }, px: 1.5, py: 0.5, fontSize: 14, lineHeight: 1.25, borderRadius: 2, textTransform: 'none', maxWidth: '100%' } as const

/** Los botones de un mensaje: abrir una entidad o una ruta, registrar el bloque, mandar el archivo a su módulo.
 *  En el mensaje «humano» del sistema (`humano`), sin el chip de la entidad (ya lo abre «Abrir») y con
 *  «Copiar»: el texto tal cual, para pegarlo en el grupo de Telegram o WhatsApp.
 *
 *  Los botones del bot (2026-11-10, `disposicionAcciones`) no van como pastillas: hasta tres que quepan,
 *  en una fila de botones de texto; más, o de rótulo largo, en una lista vertical. «Confirmar» resalta y
 *  «Cancelar» va discreto; mientras hay algo por confirmar no se ofrece «Copiar». */
function Acciones({ m, hechas, alAccion, centrado, humano, alFallar }: {
  m: Mensaje; hechas?: ReadonlySet<string>; alAccion?: (a: Accion, clave: string) => Promise<void>; centrado?: boolean; humano?: boolean; alFallar?: (t: string) => void
}) {
  const navegar = useNavigate()
  const [ocupada, setOcupada] = useState<number | null>(null)
  const [copiado, setCopiado] = useState(false)
  const entidad = m.entidad ? rutaVinculo(m.entidad) : null
  const pendientes = m.acciones.map((a, i) => ({ a, i, clave: claveAccion(m.id, a, i) })).filter((x) => !hechas?.has(x.clave))
  if (m.eliminado || (!humano && pendientes.length === 0 && !m.entidad)) return null
  const copiar = async () => {
    try {
      await copiarTexto(m.texto)
      setCopiado(true)
      window.setTimeout(() => setCopiado(false), 1600)
    } catch (e) {
      alFallar?.(e instanceof Error ? e.message : 'No se pudo copiar.')
    }
  }
  const pulsar = async (a: Accion, clave: string, i: number) => {
    if (a.ruta) return navegar(a.ruta)
    if (a.accion && alAccion) {
      setOcupada(i)
      try {
        await alAccion(a, clave)
      } finally {
        setOcupada(null)
      }
      return
    }
    const ruta = a.entidad ? rutaVinculo(a.entidad) : null
    if (ruta) navegar(ruta)
  }
  const disposicion = disposicionAcciones(pendientes.map((x) => x.a))
  const porConfirmar = pendientes.some((x) => x.a.accion === 'operacion')
  const chip = m.entidad && !humano
    ? <Chip size="small" variant="outlined" icon={<LinkIcon sx={{ fontSize: '15px !important' }} />} label={nombreEntidad(m.entidad, m.entidad_etiqueta)} onClick={entidad ? () => navegar(entidad) : undefined} sx={{ bgcolor: 'background.paper' }} />
    : null
  const botonCopiar = (sx: object) => humano && m.texto && !porConfirmar ? (
    <Button size="small" variant="text" onClick={() => void copiar()} startIcon={<ContentCopyOutlinedIcon sx={{ fontSize: '15px !important' }} />}
      sx={{ py: 0.25, px: 1, minHeight: 28, fontSize: 13, lineHeight: 1.2, borderRadius: 999, textTransform: 'none', color: 'text.secondary', ...sx }}>
      {copiado ? 'Copiado' : 'Copiar'}
    </Button>
  ) : null

  if (disposicion === 'clasica') {
    return (
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75, justifyContent: centrado ? 'center' : 'flex-start', mt: 0.75 }}>
        {chip}
        {pendientes.map(({ a, i, clave }) => {
          const sinDestino = !a.ruta && !a.accion && !(a.entidad && rutaVinculo(a.entidad))
          return (
            <Button key={i} size="small" variant={a.accion ? 'contained' : 'outlined'} disableElevation disabled={sinDestino || ocupada !== null} onClick={() => void pulsar(a, clave, i)}
              startIcon={ocupada === i ? <CircularProgress size={12} color="inherit" /> : undefined}
              sx={{ py: 0.25, px: 1.25, minHeight: 28, fontSize: 13, lineHeight: 1.2, borderRadius: 999, textTransform: 'none' }}>
              {rotuloAccion(a)}
            </Button>
          )
        })}
        {botonCopiar({})}
      </Box>
    )
  }

  const sinDestino = (a: Accion) => !a.ruta && !a.accion && !(a.entidad && rutaVinculo(a.entidad))
  return (
    <Box sx={{ mt: 0.75, textAlign: 'left' }}>
      {chip && <Box sx={{ display: 'flex', justifyContent: centrado ? 'center' : 'flex-start', mb: 0.5 }}>{chip}</Box>}
      {disposicion === 'fila' ? (
        <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 0.5, justifyContent: centrado ? 'center' : 'flex-start' }}>
          {pendientes.map(({ a, i, clave }) => {
            const peso = pesoAccion(a)
            return (
              <Button key={i} variant={peso === 'principal' ? 'contained' : 'text'} disableElevation disabled={sinDestino(a) || ocupada !== null} onClick={() => void pulsar(a, clave, i)}
                startIcon={ocupada === i ? <CircularProgress size={14} color="inherit" /> : undefined}
                sx={{ ...BOTON_FILA, fontWeight: peso === 'discreta' ? 400 : 600, ...(peso === 'discreta' ? { color: 'text.secondary' } : {}) }}>
                {rotuloAccion(a)}
              </Button>
            )
          })}
          {botonCopiar({ ml: centrado ? 0 : 'auto' })}
        </Box>
      ) : (
        <>
          <Box sx={{ display: 'flex', flexDirection: 'column' }}>
            {pendientes.map(({ a, i, clave }) => {
              const peso = pesoAccion(a)
              return (
                <ButtonBase key={i} disabled={sinDestino(a) || ocupada !== null} onClick={() => void pulsar(a, clave, i)}
                  sx={{
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1, width: '100%', minHeight: { xs: 40, md: 36 }, px: 0.5, py: 0.5,
                    textAlign: 'left', fontSize: 14, lineHeight: 1.25, fontWeight: peso === 'principal' ? 700 : 400,
                    color: peso === 'discreta' ? 'text.secondary' : 'primary.main', borderTop: '1px solid', borderColor: 'divider',
                    '&:hover': { bgcolor: PALETA.velo }, '&.Mui-disabled': { opacity: 0.5 },
                  }}>
                  <Box component="span" sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>{rotuloAccion(a)}</Box>
                  {ocupada === i && <CircularProgress size={14} color="inherit" sx={{ flexShrink: 0 }} />}
                </ButtonBase>
              )
            })}
          </Box>
          {botonCopiar({ mt: 0.5 })}
        </>
      )}
    </Box>
  )
}

function Reacciones({ m, propio, alReaccionar }: { m: Mensaje; propio: boolean; alReaccionar?: (emoji: string) => void }) {
  const lista = m.reacciones ?? []
  if (lista.length === 0 || m.eliminado) return null
  return (
    <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: -0.75, mb: 0.25, px: 0.75, justifyContent: propio ? 'flex-end' : 'flex-start', position: 'relative', zIndex: 1 }}>
      {lista.map((r) => (
        <ButtonBase key={r.emoji} onClick={alReaccionar ? () => alReaccionar(r.emoji) : undefined} aria-label={`${r.emoji} ${r.n}${r.mia ? ', suya' : ''}`}
          sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.4, px: 0.75, py: 0.15, minHeight: 24, borderRadius: 999, fontSize: 13, bgcolor: 'background.paper', border: '1px solid', borderColor: r.mia ? 'primary.main' : 'divider', boxShadow: '0 1px 2px rgba(36,31,28,.10)', color: r.mia ? 'primary.main' : 'text.secondary', fontWeight: r.mia ? 700 : 400 }}>
          <span>{r.emoji}</span>
          {r.n > 1 && <span>{r.n}</span>}
        </ButtonBase>
      ))}
    </Box>
  )
}

/** La barra que abre la pulsación larga (o el botón al pasar el ratón): emojis y lo que se puede hacer con el mensaje. */
function BarraMensaje({ ancla, m, propio, puedeEliminar, enHilo, alCerrar, alResponder, alEditar, alEliminar, alReaccionar, alFallar, alInfo }: {
  ancla: HTMLElement | null; m: Mensaje; propio: boolean; puedeEliminar: boolean; enHilo: boolean; alCerrar: () => void
  alResponder?: () => void; alEditar?: () => void; alEliminar?: () => void; alReaccionar?: (emoji: string) => void; alFallar: (t: string) => void
  alInfo?: () => void
}) {
  const mia = new Set((m.reacciones ?? []).filter((r) => r.mia).map((r) => r.emoji))
  const con = (f?: () => void) => () => {
    alCerrar()
    f?.()
  }
  const copiar = async () => {
    alCerrar()
    try {
      await copiarTexto(m.texto)
    } catch (e) {
      alFallar(e instanceof Error ? e.message : 'No se pudo copiar.')
    }
  }
  const acciones = [
    alResponder && !enHilo ? { icono: <ReplyOutlinedIcon />, texto: 'Responder', f: con(alResponder) } : null,
    m.texto ? { icono: <ContentCopyOutlinedIcon />, texto: 'Copiar', f: () => void copiar() } : null,
    propio && alInfo ? { icono: <InfoOutlinedIcon />, texto: 'Info', f: con(alInfo) } : null,
    propio && alEditar ? { icono: <EditOutlinedIcon />, texto: 'Editar', f: con(alEditar) } : null,
    puedeEliminar && alEliminar ? { icono: <DeleteOutlineIcon />, texto: 'Eliminar', f: con(alEliminar) } : null,
  ].filter((x): x is { icono: JSX.Element; texto: string; f: () => void } => x !== null)
  return (
    <Popover open={Boolean(ancla)} anchorEl={ancla} onClose={alCerrar} anchorOrigin={{ vertical: 'top', horizontal: propio ? 'right' : 'left' }} transformOrigin={{ vertical: 'bottom', horizontal: propio ? 'right' : 'left' }}
      slotProps={{ paper: { sx: { borderRadius: 3, boxShadow: PALETA.sombraFlotante, mt: -0.5, overflow: 'hidden' } } }}>
      {alReaccionar && (
        <Box sx={{ display: 'flex', px: 0.5, py: 0.25 }}>
          {EMOJIS.map((e) => (
            <ButtonBase key={e} onClick={con(() => alReaccionar(e))} aria-label={`Reaccionar ${e}`} sx={{ width: 40, height: 40, borderRadius: '50%', fontSize: 24, bgcolor: mia.has(e) ? PALETA.guindaSuave : 'transparent', '&:hover': { bgcolor: PALETA.superficieMedia } }}>{e}</ButtonBase>
          ))}
        </Box>
      )}
      {alReaccionar && acciones.length > 0 && <Divider />}
      {acciones.length > 0 && (
        <Box sx={{ display: 'flex', py: 0.25 }}>
          {acciones.map((a) => (
            <ButtonBase key={a.texto} onClick={a.f} sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 0.25, px: 1.25, py: 0.75, minWidth: 68, fontSize: 12, color: 'text.secondary', '& svg': { fontSize: 20 }, borderRadius: 2 }}>
              {a.icono}
              {a.texto}
            </ButtonBase>
          ))}
        </Box>
      )}
    </Popover>
  )
}

/** Fragmento del mensaje al que se responde, como en WhatsApp: barra de color y una línea. */
function Cita({ m, sobreTinta }: { m: Mensaje; sobreTinta?: boolean }) {
  const color = sobreTinta ? 'inherit' : m.autor_id === null ? PALETA.textoTenue : letraDePersona(m.autor_id, modo() === 'oscuro')
  return (
    // Sobre la tinta, la cita es una superficie aparte: un velo del color del texto, con su línea al costado.
    <Box sx={sobreTinta
      ? { color: 'primary.contrastText', borderLeft: '2px solid', borderColor: 'currentColor', borderRadius: 0.5, pl: 1, pr: 0.5, py: 0.25, mb: 0.5, opacity: 0.85 }
      : { bgcolor: PALETA.velo, borderRadius: 1.5, px: 1, py: 0.5, mb: 0.5 }}>
      <Typography sx={{ fontSize: 12, fontWeight: 700, color, lineHeight: 1.3 }} noWrap>{m.autor}</Typography>
      <Typography sx={{ fontSize: 13, color: sobreTinta ? 'inherit' : 'text.secondary', lineHeight: 1.3 }} noWrap>{m.eliminado ? 'Mensaje eliminado' : fragmento(m.texto || (m.archivos.length ? m.archivos[0].nombre : ''))}</Typography>
    </Box>
  )
}

/** Donde se toca con el dedo (celular, tableta, laptop táctil). */
const TACTIL = '@media (pointer: coarse)'

function Burbuja({ m, propio, puedeEliminar, enHilo, resaltado, cuentas, inicio, fin, citado, hechas, alAccion, alFallar, puedeCerrarEncuesta = false, entrega, seguidaSistema, cita = false, nuevo = false, ...manejadores }: Props) {
  // Los manejadores, ya ligados a este mensaje, para las piezas de dentro.
  const { alResponder: responderA, alEditar: editarA, alEliminar: eliminarA, alReaccionar: reaccionarA, alVotar: votarA, alCerrarEncuesta: cerrarA, alInfo: infoA } = manejadores
  const alResponder = responderA ? () => responderA(m) : undefined
  const alEditar = editarA ? () => editarA(m) : undefined
  const alEliminar = eliminarA ? () => eliminarA(m) : undefined
  const alReaccionar = reaccionarA ? (emoji: string) => reaccionarA(m, emoji) : undefined
  const alVotar = votarA ? (opcion: number) => votarA(m, opcion) : undefined
  const alCerrarEncuesta = cerrarA ? () => cerrarA(m) : undefined
  const alInfo = infoA ? () => infoA(m) : undefined
  const [ancla, setAncla] = useState<HTMLElement | null>(null)
  const [desliz, setDesliz] = useState(0)
  const [bloqueAbierto, setBloqueAbierto] = useState(false)
  const burbuja = useRef<HTMLDivElement | null>(null)
  const gesto = useRef<{ x: number; y: number; temporizador: number | null; tactil: boolean; largo: boolean } | null>(null)
  const hora = horaDe(m.creado_en)
  const rotuloHora = `${hora}${m.editado_en && !m.eliminado ? ' · editado' : (m.tarjeta as { actualizado_en?: string } | undefined)?.actualizado_en && !m.eliminado ? ' · actualizado' : ''}`
  const borde = resaltado ? `2px solid ${PALETA.dorado}` : undefined

  // --- gestos: pulsación larga abre la barra; deslizar a la derecha responde -------------------
  const cancelarPulsacion = () => {
    const g = gesto.current
    if (g?.temporizador !== null && g?.temporizador !== undefined) window.clearTimeout(g.temporizador)
    if (g) g.temporizador = null
  }
  const alPulsar = (e: React.PointerEvent<HTMLDivElement>) => {
    if (m.eliminado || e.pointerType === 'mouse') return
    const temporizador = window.setTimeout(() => {
      if (gesto.current) gesto.current.largo = true
      if (navigator.vibrate) navigator.vibrate(10)
      setAncla(burbuja.current)
    }, PULSACION_MS)
    gesto.current = { x: e.clientX, y: e.clientY, temporizador, tactil: true, largo: false }
  }
  const alMover = (e: React.PointerEvent<HTMLDivElement>) => {
    const g = gesto.current
    if (!g) return
    const dx = e.clientX - g.x
    const dy = e.clientY - g.y
    if (Math.abs(dx) > 8 || Math.abs(dy) > 8) cancelarPulsacion()
    if (alResponder && !enHilo && dx > 0 && Math.abs(dy) < 40) setDesliz(Math.min(72, dx))
  }
  const alSoltar = () => {
    cancelarPulsacion()
    if (desliz >= DESLIZ_PX && alResponder) alResponder()
    setDesliz(0)
    gesto.current = null
  }

  // Lo que el sistema escribe como una persona (2026-10-18, `redaccion_chat.py`) va en la burbuja de
  // siempre, firmada por «Mesa de Partes», «Agenda»…; cada uno es un mensaje entero (sin agrupar).
  const humano = !m.eliminado && esMensajeHumano(m)
  if (m.autor_id === null && !m.eliminado && !humano && tieneTarjeta(m)) {
    return <TarjetaSistema m={m} resaltado={resaltado} hechas={hechas} alAccion={alAccion} seguida={seguidaSistema} />
  }
  if (m.autor_id === null && !humano) {
    return (
      <Box id={`mensaje-${m.id}`} sx={{ display: 'flex', justifyContent: 'center', px: 2, py: 0.5, ...(nuevo ? ENTRA : {}) }}>
        <Box sx={{ maxWidth: 'min(92%, 520px)', bgcolor: 'background.paper', borderRadius: 3, px: 1.5, py: 0.75, textAlign: 'center', outline: borde, boxShadow: '0 1px 1px rgba(36,31,28,.06)' }}>
          {m.eliminado ? (
            <Typography variant="body2" component="div" sx={{ ...PARRAFO, color: 'text.disabled', fontStyle: 'italic' }}>Mensaje eliminado<Pie texto={hora} /></Typography>
          ) : (
            <Box sx={{ textAlign: 'left' }}><Texto texto={m.texto} cuentas={cuentas} tenue pie={<Pie texto={hora} />} abierto={bloqueAbierto} alAlternar={setBloqueAbierto} /></Box>
          )}
          {!m.eliminado && ultimoEsBoton(m.texto, bloqueAbierto) && <Typography variant="caption" sx={{ display: 'block', textAlign: 'right', color: PALETA.textoTenue, fontSize: 11 }}>{hora}</Typography>}
          <Acciones m={m} hechas={hechas} alAccion={alAccion} centrado />
        </Box>
      </Box>
    )
  }

  const firma = humano && m.tarjeta && 'firma' in m.tarjeta ? m.tarjeta.firma || 'Sistema' : m.autor
  const icono = humano && m.tarjeta && 'icono' in m.tarjeta ? m.tarjeta.icono : undefined
  const color = humano ? colorDeIcono(icono) : letraDePersona(m.autor_id, modo() === 'oscuro')
  if (humano) {
    inicio = true
    fin = true
  }
  const encuesta = !m.eliminado && m.encuesta ? m.encuesta : null
  const conTexto = !m.eliminado && m.texto.trim().length > 0 && !encuesta
  const radio = 18
  const chico = 6
  const esquinas = propio
    ? { borderTopRightRadius: inicio ? radio : chico, borderBottomRightRadius: fin ? 0 : chico }
    : { borderTopLeftRadius: inicio ? radio : chico, borderBottomLeftRadius: fin ? 0 : chico }
  // La jerarquía (2026-12-13): lo propio que es solo texto va EN TINTA, con la letra clara; lo ajeno, en superficie. Lo
  // propio que lleva algo dentro (un archivo, una encuesta, un bloque, botones) sigue en tinta suave: lo de dentro
  // tiene sus propios colores y no se invierte.
  const sobreTinta = propio && conTexto && m.archivos.length === 0 && m.acciones.length === 0 && !m.entidad && partirBloque(m.texto).bloque === null
  const fondo = sobreTinta ? 'primary.main' : propio ? PALETA.guindaSuave : PALETA.superficie
  // La hora va dentro del texto (flotando al final) salvo cuando lo último es el botón del bloque o no hay texto.
  const pieDentro = conTexto && !ultimoEsBoton(m.texto, bloqueAbierto)
  const marca = propio && !m.eliminado ? entrega : undefined

  return (
    <Box
      id={`mensaje-${m.id}`}
      onPointerDown={alPulsar}
      onPointerMove={alMover}
      onPointerUp={alSoltar}
      onPointerCancel={alSoltar}
      onContextMenu={(e) => {
        if (gesto.current?.tactil || gesto.current?.largo) e.preventDefault()
      }}
      sx={{
        display: 'flex', flexDirection: propio ? 'row-reverse' : 'row', alignItems: 'flex-end', gap: 0.75, px: { xs: 1, sm: 2 },
        pt: inicio ? 0.75 : 0.2, pb: 0.2, touchAction: 'pan-y', position: 'relative',
        transform: desliz ? `translateX(${desliz}px)` : undefined, transition: desliz ? undefined : 'transform .18s',
        ...(nuevo ? ENTRA : {}),
        // Ocultos, tampoco reciben el toque ni el clic (una laptop táctil tocaba «Eliminar» sin verlo).
        '& .acciones': { opacity: 0, pointerEvents: 'none', transition: 'opacity .12s' },
        '&:hover .acciones, &:focus-within .acciones': { opacity: 1, pointerEvents: 'auto' },
        '@media (hover: none)': { '& .acciones': { display: 'none' }, userSelect: 'none', WebkitUserSelect: 'none', WebkitTouchCallout: 'none' },
      }}
    >
      {desliz > 0 && (
        <Box sx={{ position: 'absolute', left: -desliz + 12, top: '50%', mt: -1.5, width: 28, height: 28, borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', bgcolor: desliz >= DESLIZ_PX ? 'primary.main' : PALETA.apagado, color: '#fff', transition: 'background-color .12s' }}>
          <ReplyOutlinedIcon sx={{ fontSize: 16 }} />
        </Box>
      )}
      {!propio && (
        // En el celular (< 600 px) no hay columna del avatar: va pequeño junto al nombre, dentro de la burbuja (2026-11-13).
        <Box sx={{ width: 30, flexShrink: 0, display: { xs: 'none', sm: 'block' } }}>
          {fin && humano && <Tooltip title={`${firma} · mensaje automático`}><Box><AvatarSistema icono={icono} /></Box></Tooltip>}
          {fin && !humano && (
            <Tooltip title={m.autor}>
              {/* Tocar el avatar o el nombre abre la tarjeta de contacto (2026-10-12). */}
              <ButtonBase onPointerDown={(e) => e.stopPropagation()} onClick={() => abrirTarjeta(m.autor_id)} aria-label={`Contacto de ${m.autor}`} sx={{ borderRadius: '50%' }}>
                <AvatarPersona id={m.autor_id} nombre={m.autor} tamano={30} sx={{ fontSize: 12 }} />
              </ButtonBase>
            </Tooltip>
          )}
        </Box>
      )}
      <Box sx={{ maxWidth: { xs: propio ? '88%' : '92%', sm: 'min(76%, 640px)' }, minWidth: 0, display: 'flex', flexDirection: 'column', alignItems: propio ? 'flex-end' : 'flex-start' }}>
        <Box
          ref={burbuja}
          sx={{
            position: 'relative', bgcolor: fondo, borderRadius: `${radio}px`, ...esquinas, px: 1.25, pt: 0.6, pb: conTexto ? 0.6 : 0.5, outline: borde,
            boxShadow: `0 1px 1px ${PALETA.texto}12`, minWidth: 72, maxWidth: '100%',
            ...(fin ? {
              '&::after': {
                content: '""', position: 'absolute', bottom: 0, width: 9, height: 15, bgcolor: fondo,
                ...(propio ? { right: -8, clipPath: 'polygon(0 0, 100% 100%, 0 100%)' } : { left: -8, clipPath: 'polygon(100% 0, 100% 100%, 0 100%)' }),
              },
            } : {}),
          }}
        >
          {inicio && humano && (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mb: 0.25, minWidth: 0 }}>
              <Box sx={{ display: { xs: 'block', sm: 'none' }, flexShrink: 0 }}><AvatarSistema icono={icono} tamano={18} /></Box>
              <Typography sx={{ fontSize: 13, fontWeight: 700, color, lineHeight: 1.3, minWidth: 0 }} noWrap>{firma}</Typography>
            </Box>
          )}
          {inicio && !propio && !m.eliminado && !humano && (
            <Box onPointerDown={(e) => e.stopPropagation()} onClick={() => abrirTarjeta(m.autor_id)} sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mb: 0.25, minWidth: 0, cursor: 'pointer', '&:hover .nombre': { textDecoration: 'underline' } }}>
              <Box sx={{ display: { xs: 'block', sm: 'none' }, flexShrink: 0 }}><AvatarPersona id={m.autor_id} nombre={m.autor} tamano={18} sx={{ fontSize: 11 }} /></Box>
              <Typography className="nombre" sx={{ fontSize: 13, fontWeight: 700, color, lineHeight: 1.3, minWidth: 0 }} noWrap>{m.autor}</Typography>
            </Box>
          )}
          {citado && (inicio || m.responde_a_id) && !m.eliminado && <Cita m={citado} sobreTinta={sobreTinta} />}
          {m.eliminado ? (
            <Typography variant="body2" component="div" sx={{ ...PARRAFO, color: 'text.disabled', fontStyle: 'italic', fontSize: { xs: 16, md: 14 } }}>Mensaje eliminado<Pie texto={rotuloHora} /></Typography>
          ) : (
            <>
              {m.archivos.length > 0 && (
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5, mb: conTexto ? 0.5 : 0, mt: 0.25 }}>
                  {m.archivos.map((a, i) => <Adjunto key={a.id ?? i} a={a} alFallar={alFallar} />)}
                </Box>
              )}
              {conTexto && humano && <TextoOrdenado texto={m.texto} cuentas={cuentas} pie={<Pie texto={rotuloHora} />} />}
              {conTexto && !humano && <Texto texto={m.texto} cuentas={cuentas} pie={<Pie texto={rotuloHora} estado={marca} sobreTinta={sobreTinta} />} abierto={bloqueAbierto} alAlternar={setBloqueAbierto} sobreTinta={sobreTinta} />}
              {encuesta && <VistaEncuesta e={encuesta} hora={rotuloHora} puedeCerrar={puedeCerrarEncuesta} alVotar={alVotar} alCerrar={alCerrarEncuesta} />}
              {!pieDentro && !encuesta && (
                <Typography variant="caption" sx={{ display: 'block', textAlign: 'right', color: PALETA.textoTenue, fontSize: 11, lineHeight: 1.2, mt: 0.5 }}>{rotuloHora}{marca && <MarcaEntrega estado={marca} />}</Typography>
              )}
              <Acciones m={m} hechas={hechas} alAccion={alAccion} humano={humano} alFallar={alFallar} />
            </>
          )}
        </Box>
        <Reacciones m={m} propio={propio} alReaccionar={alReaccionar} />
        {m.respuestas > 0 && !enHilo && alResponder && (
          <Button size="small" startIcon={<ForumOutlinedIcon />} onClick={alResponder} sx={{ py: 0, minHeight: 24, fontSize: 13, textTransform: 'none', [TACTIL]: { minHeight: 40, px: 1.25, fontSize: 14 } }}>
            {plural(m.respuestas, 'respuesta', 'respuestas')}
          </Button>
        )}
      </Box>
      {!m.eliminado && (
        <Box className="acciones" sx={{ display: 'flex', flexShrink: 0, alignSelf: 'center' }}>
          {alReaccionar && (
            <Tooltip title="Reaccionar"><IconButton size="small" aria-label="Reaccionar" onClick={() => setAncla(burbuja.current)}><AddReactionOutlinedIcon sx={{ fontSize: 18 }} /></IconButton></Tooltip>
          )}
          {alResponder && !enHilo && (
            <Tooltip title={cita ? 'Responder' : 'Responder en hilo'}><IconButton size="small" aria-label={cita ? 'Responder' : 'Responder en hilo'} onClick={alResponder}><ReplyOutlinedIcon sx={{ fontSize: 18 }} /></IconButton></Tooltip>
          )}
          {propio && alEditar && (
            <Tooltip title="Editar"><IconButton size="small" aria-label="Editar" onClick={alEditar}><EditOutlinedIcon sx={{ fontSize: 18 }} /></IconButton></Tooltip>
          )}
          {puedeEliminar && alEliminar && (
            <Tooltip title="Eliminar"><IconButton size="small" aria-label="Eliminar" onClick={alEliminar}><DeleteOutlineIcon sx={{ fontSize: 18 }} /></IconButton></Tooltip>
          )}
        </Box>
      )}
      <BarraMensaje ancla={ancla} m={m} propio={propio} puedeEliminar={puedeEliminar} enHilo={enHilo} alCerrar={() => setAncla(null)}
        alResponder={alResponder} alEditar={alEditar} alEliminar={alEliminar} alReaccionar={alReaccionar} alFallar={alFallar} alInfo={alInfo} />
    </Box>
  )
}

export default memo(Burbuja)
