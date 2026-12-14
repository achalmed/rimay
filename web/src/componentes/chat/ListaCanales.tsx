/**
 * LISTA DE CANALES (fase 8.3; como WhatsApp desde 2026-10-12, fase 9.4): arriba la búsqueda
 * de mensajes; debajo las secciones (Directos con los no leídos primero, Grupos, Temas con sus
 * subtemas y Comisiones, plegable), cada fila con avatar redondo (iniciales en el color de la
 * persona, o icono), nombre, última línea, hora y el contador en vino. «Nuevo» es un botón
 * flotante abajo a la derecha en el celular y un botón junto a la búsqueda en pantalla ancha.
 * Al escribir en la búsqueda (2026-11-13, como WhatsApp), la lista cede su sitio a lo que coincide:
 * arriba las conversaciones y las personas por su nombre, filtradas aquí mismo sin tildes ni
 * mayúsculas (`mensajes.ts::coincidenConversaciones`); con dos letras o más, debajo, los mensajes
 * de `GET /api/chat/buscar`. Pulsar un mensaje abre el canal en ese mensaje; una persona sin
 * directo, su directo (se crea si no existe). La foto propia lleva a «Mi perfil» (2026-10-12), como en Telegram.
 *
 * El mosaico (2026-12-13): la lista es una ficha con su franja propia («Chat», cuántas conversaciones y cuánto hay sin
 * leer; a la derecha la foto propia y «Nueva conversación», redondo), el buscador debajo, y la conversación ELEGIDA en
 * tinta: es la pieza en tinta de la pantalla. Las demás filas responden con un velo.
 *
 * Temas por sección (2026-10-13): los temas del equipo van agrupados en secciones plegables
 * (Equipo, Documentos, Agenda, Legislativo, Prensa y medios, Representación y las que cree quien
 * administra), cada una con cuántos temas tiene y, plegada, cuánto hay sin leer
 * (`entrega.ts::agruparTemas`). Se abre sola la que tiene algo sin leer o la conversación abierta;
 * lo que la persona pliega o despliega se recuerda en este dispositivo. Arriba, la invitación
 * breve a activar los avisos en el celular (la pieza «push.Invitacion» del anfitrión), una sola vez.
 */
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import Badge from '@mui/material/Badge'
import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import Fab from '@mui/material/Fab'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import LinearProgress from '@mui/material/LinearProgress'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import AddCommentOutlinedIcon from '@mui/icons-material/AddCommentOutlined'
import ClearIcon from '@mui/icons-material/Clear'
import ExpandMoreIcon from '@mui/icons-material/ExpandMore'
import ForumOutlinedIcon from '@mui/icons-material/ForumOutlined'
import BookmarkBorderOutlinedIcon from '@mui/icons-material/BookmarkBorderOutlined'
import SearchIcon from '@mui/icons-material/Search'
import { BotonRedondo, Desplazable, FranjaTitulo, VacioFicha, api, filaElegida, filaVelo, Pieza, PALETA } from '@qillqa/tiqsi'
import AvatarCanal from './AvatarCanal'
import AvatarPersona from './Avatar'
import { coincidenConversaciones, fechaCorta, secciones, vistaPrevia, type Canal, type Mensaje, type PersonaEquipo, type Tema } from './mensajes'
import { agruparTemas } from './entrega'

const CLAVE_PLEGADAS = 'qillqa_chat_secciones'
/** Donde se toca con el dedo (celular, tableta, laptop táctil). */
const TACTIL = '@media (pointer: coarse)'

function leerPlegado(): Record<string, boolean> {
  try {
    return JSON.parse(localStorage.getItem(CLAVE_PLEGADAS) || '{}') as Record<string, boolean>
  } catch {
    return {}
  }
}

/** Una sección de temas: cabecera tocable con su nombre, cuántos temas y, plegada, lo sin leer. */
function SeccionTemas({ categoria, temas, noLeidos, actual, yo, miId, alElegir }: {
  categoria: string; temas: Tema[]; noLeidos: number; actual: number | null; yo: string | null; miId: number | null; alElegir: (id: number) => void
}) {
  const dentro = temas.some((t) => t.canal.id === actual || t.hijos.some((h) => h.id === actual))
  const guardado = leerPlegado()[categoria]
  const [abierta, setAbierta] = useState<boolean>(guardado ?? (dentro || noLeidos > 0 || categoria === 'Equipo'))
  useEffect(() => {
    if (dentro) setAbierta(true)
  }, [dentro])
  const alternar = () => {
    const v = !abierta
    setAbierta(v)
    try {
      localStorage.setItem(CLAVE_PLEGADAS, JSON.stringify({ ...leerPlegado(), [categoria]: v }))
    } catch {
      /* sin almacenamiento: no se recuerda */
    }
  }
  return (
    <Box sx={{ pb: abierta ? 0.5 : 0 }}>
      <ButtonBase onClick={alternar} aria-expanded={abierta} sx={{ display: 'flex', width: '100%', alignItems: 'center', gap: 0.75, px: 2, pt: 1.1, pb: 0.5, textAlign: 'left' }}>
        <Typography component="h3" sx={{ fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: PALETA.textoTenue }}>{categoria}</Typography>
        <Typography component="span" sx={{ fontSize: 12, color: PALETA.textoTenue, flex: 1 }}>{temas.length}</Typography>
        {!abierta && noLeidos > 0 && <Box component="span" sx={CONTADOR}>{noLeidos > 99 ? '99+' : noLeidos}</Box>}
        <ExpandMoreIcon sx={{ fontSize: 18, color: PALETA.textoTenue, transform: abierta ? 'rotate(180deg)' : 'none', transition: 'transform .15s' }} />
      </ButtonBase>
      {abierta && temas.map((t) => (
        <Box key={t.canal.id}>
          <Fila c={t.canal} activa={t.canal.id === actual} yo={yo} miId={miId} alElegir={() => alElegir(t.canal.id)} />
          {t.hijos.map((h) => <Fila key={h.id} c={h} hijo activa={h.id === actual} yo={yo} miId={miId} alElegir={() => alElegir(h.id)} />)}
        </Box>
      ))}
    </Box>
  )
}

interface Props {
  canales: Canal[] | null
  actual: number | null
  equipo: PersonaEquipo[]
  miId: number | null
  alElegir: (id: number) => void
  alNuevo: () => void
  /** Con una conversación abierta al lado, «Nuevo» va delineado: la acción rellena es la de la conversación (Von
   *  Restorff, 2026-11-14). */
  secundario?: boolean
  /** «Mis notas» (2026-10-19): el chat de uno mismo, fijo arriba. */
  alNotas?: () => void
  alAbrirMensaje: (canal: number, mensaje: number) => void
  /** Abrir (o crear) el directo con una persona del equipo que aún no lo tiene (desde la búsqueda). */
  alDirecto?: (uid: number) => void
}

function Seccion({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <Box sx={{ pb: 0.5 }}>
      <Typography component="h3" sx={{ px: 2, pt: 1.25, pb: 0.25, fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: PALETA.textoTenue }}>{titulo}</Typography>
      {children}
    </Box>
  )
}

/** El contador de lo no leído: el mismo en cada fila, alineado a la derecha bajo la hora. */
const CONTADOR = {
  fontSize: 11, fontWeight: 700, lineHeight: '20px', height: 20, minWidth: 20, px: 0.75, borderRadius: 10, textAlign: 'center', fontVariantNumeric: 'tabular-nums',
  bgcolor: 'primary.main', color: 'primary.contrastText', flexShrink: 0,
} as const

/** Sobre la fila elegida (tinta) el contador se invierte: papel con letra de tinta. */
const CONTADOR_SOBRE_TINTA = { ...CONTADOR, bgcolor: 'background.paper', color: 'text.primary' } as const
/** El punto de «en línea»: su anillo es del color de lo que tiene debajo (papel, o tinta en la fila elegida). */
const puntoEnLinea = (activa: boolean) => ({
  '& .MuiBadge-badge': { bgcolor: PALETA.exito, width: 10, height: 10, borderRadius: 5, boxShadow: (t: { palette: { text: { primary: string }; background: { paper: string } } }) => `0 0 0 2px ${activa ? t.palette.text.primary : t.palette.background.paper}` },
})

function Fila({ c, activa, enLinea, yo, miId, hijo, alElegir }: { c: Canal; activa: boolean; enLinea?: boolean; yo: string | null; miId: number | null; hijo?: boolean; alElegir: () => void }) {
  const conNoLeidos = c.no_leidos > 0
  const tamano = hijo ? 32 : 44
  return (
    <ButtonBase
      onClick={alElegir}
      aria-current={activa ? 'true' : undefined}
      sx={{
        ...FILA_LISTA, pl: hijo ? 3.75 : 0.75, py: hijo ? 0.6 : 0.9,
        ...(activa ? filaElegida : filaVelo),
      }}
    >
      <Badge overlap="circular" variant="dot" anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }} invisible={!enLinea} sx={puntoEnLinea(activa)}>
        <AvatarCanal canal={c} miId={miId} tamano={tamano} />
      </Badge>
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 1 }}>
          <Typography noWrap sx={{ fontSize: hijo ? 14 : 16, lineHeight: 1.3, fontWeight: conNoLeidos ? 600 : 400, flex: 1, minWidth: 0 }}>{c.nombre}</Typography>
          {c.ultimo && <Typography variant="caption" className={conNoLeidos ? undefined : 'fila-tenue'} sx={{ flexShrink: 0, fontSize: 12, lineHeight: 1.3, fontVariantNumeric: 'tabular-nums', color: conNoLeidos ? 'text.primary' : PALETA.textoTenue, fontWeight: conNoLeidos ? 600 : 400 }}>{fechaCorta(c.ultimo.creado_en)}</Typography>}
        </Box>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 0.25, minHeight: 20 }}>
          <Typography noWrap className={conNoLeidos ? undefined : 'fila-tenue'} sx={{ flex: 1, minWidth: 0, fontSize: 13, lineHeight: '20px', color: conNoLeidos ? 'text.primary' : 'text.secondary' }}>{vistaPrevia(c, yo)}</Typography>
          {conNoLeidos && (
            <Box component="span" aria-label={`${c.no_leidos} sin leer`} sx={activa ? CONTADOR_SOBRE_TINTA : CONTADOR}>
              {c.no_leidos > 99 ? '99+' : c.no_leidos}
            </Box>
          )}
        </Box>
      </Box>
    </ButtonBase>
  )
}

/** Una fila de la lista: un recuadro con aire a los lados y esquinas suaves (la activa y la que se señala se ven como
 *  una pieza, no como una franja de borde a borde). */
const FILA_LISTA = {
  display: 'flex', width: 'calc(100% - 12px)', mx: 0.75, pr: 0.75, textAlign: 'left', alignItems: 'center', gap: 1.5, borderRadius: '14px',
} as const

/** El tema «Comisiones» con sus canales plegados; se abre solo si una comisión tiene no leídos o está abierta. */
function Comisiones({ t, actual, yo, miId, alElegir }: { t: Tema; actual: number | null; yo: string | null; miId: number | null; alElegir: (id: number) => void }) {
  const sinLeer = t.hijos.reduce((n, h) => n + h.no_leidos, 0)
  const dentro = t.hijos.some((h) => h.id === actual)
  const [abierto, setAbierto] = useState(dentro || sinLeer > 0)
  useEffect(() => {
    if (dentro) setAbierto(true)
  }, [dentro])
  return (
    <Box sx={{ pb: 0.5 }}>
      <ButtonBase onClick={() => setAbierto((v) => !v)} aria-expanded={abierto} sx={{ display: 'flex', width: '100%', alignItems: 'center', gap: 0.5, px: 2, pt: 1.25, pb: 0.25, textAlign: 'left' }}>
        <Typography component="h3" sx={{ flex: 1, fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: PALETA.textoTenue }}>Comisiones</Typography>
        {!abierto && sinLeer > 0 && <Box component="span" sx={CONTADOR}>{sinLeer}</Box>}
        <ExpandMoreIcon sx={{ fontSize: 18, color: PALETA.textoTenue, transform: abierto ? 'rotate(180deg)' : 'none', transition: 'transform .15s' }} />
      </ButtonBase>
      <Fila c={t.canal} activa={t.canal.id === actual} yo={yo} miId={miId} alElegir={() => alElegir(t.canal.id)} />
      {abierto && t.hijos.map((h) => <Fila key={h.id} c={h} hijo activa={h.id === actual} yo={yo} miId={miId} alElegir={() => alElegir(h.id)} />)}
    </Box>
  )
}

export default function ListaCanales({ canales, actual, equipo, miId, alElegir, alNuevo, alNotas, alAbrirMensaje, alDirecto, secundario = false }: Props) {
  const [q, setQ] = useState('')
  const [resultados, setResultados] = useState<Mensaje[] | null>(null)
  const [buscando, setBuscando] = useState(false)
  const yo = localStorage.getItem('qillqa_nombre')
  const navegar = useNavigate()

  useEffect(() => {
    const texto = q.trim()
    if (texto.length < 2) {
      setResultados(null)
      setBuscando(false)
      return
    }
    setBuscando(true)
    const t = window.setTimeout(() => {
      api<{ mensajes: Mensaje[] }>(`/api/chat/buscar?q=${encodeURIComponent(texto)}`)
        .then((r) => setResultados(r.mensajes))
        .catch(() => setResultados([]))
        .finally(() => setBuscando(false))
    }, 300)
    return () => window.clearTimeout(t)
  }, [q])

  const enLinea = new Set(equipo.filter((p) => p.en_linea).map((p) => p.nombre))
  const nombreCanal = (id: number) => canales?.find((c) => c.id === id)?.nombre ?? ''
  // El chat de uno mismo (clave «u:X-u:X») sale de la lista de directos: va fijo arriba como «Mis notas».
  const notas = canales?.find((c) => c.clase === 'directo' && miId != null && c.clave === `u:${miId}-u:${miId}`) ?? null
  const s = canales ? secciones(canales.filter((c) => c !== notas)) : null
  // Lo sin leer de toda la lista (la misma suma que hacen los contadores de las filas).
  const sinLeer = (canales ?? []).reduce((n, c) => n + (c.no_leidos > 0 ? c.no_leidos : 0), 0)
  const buscandoTexto = q.trim().length > 0
  // Lo que coincide por nombre, en el cliente y al instante; los mensajes del servidor, debajo.
  const hallados = useMemo(
    () => (buscandoTexto ? coincidenConversaciones(canales ?? [], equipo, q, miId) : null),
    [buscandoTexto, canales, equipo, q, miId],
  )

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, bgcolor: 'background.paper', position: 'relative' }}>
      {/* La franja de la lista: el nombre del módulo con sus cifras y, a la derecha, la foto propia y «Nueva conversación».
          Con una conversación abierta, la acción rellena es la de su caja de escritura y esta va delineada. */}
      <Box sx={{ px: { xs: 1.5, md: 1.75 }, pt: { xs: 1.25, md: 1.5 }, pb: 1, flexShrink: 0 }}>
        <FranjaTitulo plana titulo="Chat" vacio={canales === null ? 'Cargando…' : 'Sin conversaciones todavía'}
          contexto={[
            { n: canales?.length ?? 0, texto: 'conversaciones', uno: 'conversación' },
            { n: sinLeer, texto: 'sin leer' },
          ]}
          sx={{ flexDirection: 'row', alignItems: 'center', gap: 1, px: 0, py: 0, '& h2': { fontSize: { xs: 26, md: 30 } } }}>
          <IconButton onClick={() => navegar('/perfil')} aria-label="Mi perfil" title="Mi perfil" sx={{ p: 0.25, flexShrink: 0 }}>
            <AvatarPersona id={miId} nombre={yo || '·'} tamano={36} />
          </IconButton>
          <BotonRedondo titulo="Nueva conversación" alPulsar={alNuevo} relleno={!secundario} sx={{ display: { xs: 'none', sm: 'inline-flex' } }}>
            <AddCommentOutlinedIcon />
          </BotonRedondo>
        </FranjaTitulo>
        <Box sx={{ mt: 1.25 }}>
          <TextField
            size="small"
            fullWidth
            placeholder="Buscar"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            inputProps={{ 'aria-label': 'Buscar conversaciones, personas y mensajes', enterKeyHint: 'search' }}
            InputProps={{
              startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" sx={{ color: PALETA.textoTenue }} /></InputAdornment>,
              endAdornment: q ? <InputAdornment position="end"><IconButton size="small" aria-label="Limpiar" onClick={() => setQ('')} sx={{ [TACTIL]: { width: 40, height: 40, mr: -1 } }}><ClearIcon sx={{ fontSize: 16, [TACTIL]: { fontSize: 22 } }} /></IconButton></InputAdornment> : undefined,
            }}
            sx={{ '& input': { fontSize: { xs: 16, md: 14 }, py: 0.9 }, '& .MuiOutlinedInput-root': { borderRadius: 999, bgcolor: PALETA.fondo, transition: 'background-color 150ms, box-shadow 150ms', '& fieldset': { borderColor: 'transparent' }, '&:hover fieldset': { borderColor: PALETA.borde }, '&.Mui-focused': { bgcolor: 'background.paper', boxShadow: `0 0 0 3px ${PALETA.veloMedio}` }, '&.Mui-focused fieldset': { borderWidth: 1, borderColor: 'primary.main' } } }}
          />
        </Box>
      </Box>
      {buscando && <LinearProgress />}
      <Pieza pieza="push.Invitacion" />
      <Desplazable sx={{ flex: 1 }} sxContenido={{ pb: { xs: 10, sm: 1 } }}>
        {hallados !== null ? (
          <>
            {hallados.canales.length > 0 && (
              <Seccion titulo="Conversaciones">
                {hallados.canales.map((c) => <Fila key={c.id} c={c} activa={c.id === actual} enLinea={c.clase === 'directo' && enLinea.has(c.nombre)} yo={yo} miId={miId} alElegir={() => alElegir(c.id)} />)}
              </Seccion>
            )}
            {alDirecto && hallados.personas.length > 0 && (
              <Seccion titulo="Personas">
                {hallados.personas.map((p) => (
                  <ButtonBase key={p.id} onClick={() => alDirecto(p.id)} sx={{ ...FILA_LISTA, ...filaVelo, pl: 0.75, py: 0.9 }}>
                    <Badge overlap="circular" variant="dot" anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }} invisible={!p.en_linea} sx={puntoEnLinea(false)}>
                      <AvatarPersona id={p.id} nombre={p.nombre} tamano={44} />
                    </Badge>
                    <Box sx={{ minWidth: 0, flex: 1 }}>
                      <Typography noWrap sx={{ fontSize: 16 }}>{p.nombre}</Typography>
                      <Typography noWrap sx={{ fontSize: 13, color: 'text.secondary' }}>{p.cargo || `@${p.cuenta}`}</Typography>
                    </Box>
                  </ButtonBase>
                ))}
              </Seccion>
            )}
            {resultados !== null && (
              <Seccion titulo="Mensajes">
                {resultados.length === 0 && (
                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', px: 2, py: 0.75 }}>Sin mensajes con ese texto.</Typography>
                )}
                {resultados.map((m) => (
                  <ButtonBase key={m.id} onClick={() => alAbrirMensaje(m.canal_id, m.id)} sx={{ ...FILA_LISTA, ...filaVelo, display: 'block', px: 1.25, py: 0.9 }}>
                    <Typography variant="caption" color="text.secondary" noWrap component="div">
                      {nombreCanal(m.canal_id) || 'Canal'} · {m.autor} · {fechaCorta(m.creado_en)}
                    </Typography>
                    <Typography variant="body2" sx={{ display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>{m.texto}</Typography>
                  </ButtonBase>
                ))}
              </Seccion>
            )}
            {resultados === null && !buscando && hallados.canales.length === 0 && (!alDirecto || hallados.personas.length === 0) && (
              <Typography variant="caption" color="text.secondary" sx={{ display: 'block', px: 2, py: 0.75 }}>Sin conversaciones ni personas con ese nombre.</Typography>
            )}
          </>
        ) : canales === null ? (
          <LinearProgress />
        ) : canales.length === 0 ? (
          <VacioFicha icono={<ForumOutlinedIcon />} titulo="Sin conversaciones" texto="Empiece una con «Nueva conversación»." sx={{ py: 4 }} />
        ) : (
          <>
            {alNotas && miId != null && (
              <ButtonBase onClick={alNotas} aria-current={notas && notas.id === actual ? 'true' : undefined} sx={{ ...FILA_LISTA, pl: 0.75, py: 0.9, mt: 0.25, ...(notas && notas.id === actual ? filaElegida : filaVelo) }}>
                <Box sx={{ width: 44, height: 44, borderRadius: '50%', bgcolor: PALETA.superficieMedia, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'primary.main', flexShrink: 0 }}><BookmarkBorderOutlinedIcon /></Box>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography sx={{ fontSize: 16, lineHeight: 1.3 }} noWrap>Mis notas</Typography>
                  <Typography noWrap className="fila-tenue" sx={{ fontSize: 13, lineHeight: '20px', mt: 0.25, color: 'text.secondary' }}>{notas?.ultimo?.texto || 'Lo que quiera guardar para usted'}</Typography>
                </Box>
                {notas && notas.no_leidos > 0 && <Box component="span" sx={notas.id === actual ? CONTADOR_SOBRE_TINTA : CONTADOR}>{notas.no_leidos}</Box>}
              </ButtonBase>
            )}
            {s!.directos.length > 0 && (
              <Seccion titulo="Directos">
                {s!.directos.map((c) => <Fila key={c.id} c={c} activa={c.id === actual} enLinea={enLinea.has(c.nombre)} yo={yo} miId={miId} alElegir={() => alElegir(c.id)} />)}
              </Seccion>
            )}
            {s!.grupos.length > 0 && (
              <Seccion titulo="Grupos">
                {s!.grupos.map((c) => <Fila key={c.id} c={c} activa={c.id === actual} yo={yo} miId={miId} alElegir={() => alElegir(c.id)} />)}
              </Seccion>
            )}
            {(() => {
              // Las comisiones (su carpeta de siempre) van justo después de la sección Legislativo.
              const grupos = agruparTemas(s!.temas)
              const iLeg = grupos.findIndex((g) => g.categoria === 'Legislativo')
              const com = s!.comisiones ? <Comisiones key="comisiones" t={s!.comisiones} actual={actual} yo={yo} miId={miId} alElegir={alElegir} /> : null
              return [
                ...grupos.flatMap((g, i) => [
                  <SeccionTemas key={g.categoria} categoria={g.categoria} temas={g.temas} noLeidos={g.noLeidos} actual={actual} yo={yo} miId={miId} alElegir={alElegir} />,
                  ...(i === iLeg && com ? [com] : []),
                ]),
                ...(iLeg === -1 && com ? [com] : []),
              ]
            })()}
          </>
        )}
      </Desplazable>
      {/* Dentro de Qillqa, en el celular, crear está al centro de su barra inferior: el anfitrión apaga este botón con
          `--qillqa-crear-al-centro` (2026-12-13). Corriendo solo, se ve como siempre. */}
      <Fab aria-label="Nueva conversación" onClick={alNuevo} sx={{ position: 'absolute', right: 16, bottom: 16, display: { xs: 'var(--qillqa-crear-al-centro, inline-flex)', sm: 'none' }, boxShadow: PALETA.sombraFlotante }}>
        <AddCommentOutlinedIcon />
      </Fab>
    </Box>
  )
}
