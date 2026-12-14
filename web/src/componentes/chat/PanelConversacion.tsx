/**
 * EL PANEL DE LA CONVERSACIÓN (2026-12-13, Edison, con paneles de ejemplo a la vista): al costado, en pantalla ancha,
 * con quién se habla y qué se ha compartido. En un directo, el retrato, el nombre, el cargo y si está en línea, con
 * «Ver la ficha» (la tarjeta de contacto del anfitrión, la misma de siempre); en un grupo o un tema, sus integrantes
 * (los que antes solo se veían en la ventana «Integrantes» del menú ⋮, que sigue ahí para el celular). Debajo, los
 * archivos y los enlaces recientes: salen de los mensajes ya cargados (`rapidas.ts`), sin otra consulta, y un toque
 * lleva al mensaje. Si la conversación es la de una entidad (un proyecto, un documento), su mapa de relaciones, que
 * antes era un panel aparte.
 *
 * Se recoge con la pieza común de Tiqsi y se recuerda en el equipo (lo decide quien lo monta, `Conversacion.tsx`).
 * En el celular no existe: ahí la ficha y los integrantes siguen siendo su ventana.
 */
import { useMemo, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import Typography from '@mui/material/Typography'
import GraphicEqIcon from '@mui/icons-material/GraphicEq'
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined'
import LinkIcon from '@mui/icons-material/Link'
import OpenInNewIcon from '@mui/icons-material/OpenInNew'
import { BotonRecoger, Desplazable, MapaLocal, PALETA, entrada } from '@qillqa/tiqsi'
import { abrirTarjeta, hayTarjeta, rutaVinculo } from './apoyo'
import AvatarCanal from './AvatarCanal'
import AvatarPersona from './Avatar'
import { fechaCorta, nombreEntidad, otroDelDirecto, plural, type Canal, type Mensaje, type Miembro, type PersonaEquipo } from './mensajes'
import { archivosRecientes, enlacesRecientes } from './rapidas'

export const ANCHO_PANEL = 320

interface Props {
  canal: Canal
  miembros: Miembro[]
  equipo: PersonaEquipo[]
  miId: number | null
  mensajes: Mensaje[] | null
  /** Lleva la conversación hasta ese mensaje y lo resalta. */
  alIrAMensaje: (id: number) => void
  alRecoger: () => void
  /** «Añadir personas», si quien mira puede. */
  alAnadir?: () => void
}

function Seccion({ titulo, cuenta, orden, children }: { titulo: string; cuenta?: number; orden: number; children: ReactNode }) {
  return (
    <Box component="section" sx={{ ...entrada(orden) }}>
      <Typography component="h3" sx={{ px: 2, pt: 1.5, pb: 0.5, fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: PALETA.textoTenue }}>
        {titulo}{cuenta ? <Box component="span" sx={{ fontWeight: 400, ml: 0.75 }}>{cuenta}</Box> : null}
      </Typography>
      {children}
    </Box>
  )
}

const FILA = {
  display: 'flex', width: '100%', alignItems: 'center', gap: 1.25, px: 1, py: 0.6, minHeight: 40, textAlign: 'left', borderRadius: 2,
  transition: 'background-color 120ms', '&:hover': { bgcolor: PALETA.velo },
} as const

const Vacio = ({ children }: { children: ReactNode }) => (
  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', px: 2, pb: 0.5 }}>{children}</Typography>
)

/** El punto de «en línea», con su texto: el color dice algo y va acompañado de la palabra. */
function Presencia({ enLinea }: { enLinea: boolean }) {
  return (
    <Box sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.75, fontSize: 12, color: 'text.secondary' }}>
      <Box sx={{ width: 8, height: 8, borderRadius: '50%', bgcolor: enLinea ? PALETA.exito : 'transparent', border: enLinea ? 'none' : `1.5px solid ${PALETA.apagado}` }} />
      {enLinea ? 'En línea' : 'Sin conexión'}
    </Box>
  )
}

export default function PanelConversacion({ canal, miembros, equipo, miId, mensajes, alIrAMensaje, alRecoger, alAnadir }: Props) {
  const navegar = useNavigate()
  const directo = canal.clase === 'directo'
  const otro = directo ? otroDelDirecto(canal.clave, miId) : null
  const notas = directo && miId != null && otro === miId
  const persona = directo ? equipo.find((p) => p.id === otro) ?? null : null
  const enLinea = useMemo(() => new Set(equipo.filter((p) => p.en_linea).map((p) => p.id)), [equipo])
  const cargos = useMemo(() => new Map(equipo.map((p) => [p.id, p.cargo])), [equipo])
  const archivos = useMemo(() => archivosRecientes(mensajes ?? []), [mensajes])
  const enlaces = useMemo(() => enlacesRecientes(mensajes ?? []), [mensajes])
  const rutaEntidad = canal.entidad ? rutaVinculo(canal.entidad) : null
  // Primero quien está en línea; dentro de cada grupo, por nombre.
  const ordenados = useMemo(
    () => [...miembros].sort((a, b) => Number(enLinea.has(b.usuario_id)) - Number(enLinea.has(a.usuario_id)) || a.nombre.localeCompare(b.nombre, 'es')),
    [miembros, enLinea],
  )
  const conectados = miembros.filter((m) => enLinea.has(m.usuario_id)).length
  const descripcion = notas ? 'Lo que quiera guardar para usted' : directo ? persona?.cargo ?? '' : canal.descripcion
  const resumen = directo ? '' : miembros.length ? plural(miembros.length, 'integrante', 'integrantes') : canal.clase === 'tema' ? 'Abierto a todo el equipo' : ''

  return (
    <Box component="aside" aria-label="Sobre esta conversación" sx={{ height: '100%', minHeight: 0 }}>
    <Desplazable sx={{ height: '100%', bgcolor: 'background.paper' }} sxContenido={{ pb: 2 }}>
      <Box sx={{ display: 'flex', justifyContent: 'flex-end', px: 0.75, pt: 0.75, minHeight: 0 }}>
        <BotonRecoger lado="derecha" alPulsar={alRecoger} rotulo="Ocultar el panel" />
      </Box>
      <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center', gap: 0.5, px: 2, pb: 1.5, mt: -1, ...entrada(0) }}>
        <Box sx={{ mb: 0.5 }}><AvatarCanal canal={canal} miId={miId} tamano={64} /></Box>
        <Typography sx={{ fontSize: 16, fontWeight: 600, lineHeight: 1.3, overflowWrap: 'anywhere' }}>{notas ? 'Mis notas' : canal.nombre}</Typography>
        {descripcion && <Typography sx={{ fontSize: 13, color: 'text.secondary', lineHeight: 1.35, overflowWrap: 'anywhere' }}>{descripcion}</Typography>}
        {directo && !notas && persona && <Presencia enLinea={persona.en_linea} />}
        {resumen && <Typography sx={{ fontSize: 12, color: 'text.secondary' }}>{resumen}{conectados > 0 ? ` · ${conectados} en línea` : ''}</Typography>}
        {directo && !notas && hayTarjeta() && (
          <Button size="small" variant="outlined" onClick={() => abrirTarjeta(otro)} sx={{ mt: 0.75 }}>Ver la ficha</Button>
        )}
      </Box>

      {canal.entidad && (
        <Seccion titulo="Vinculado" orden={1}>
          <Box sx={{ px: 2, display: 'flex', alignItems: 'center', gap: 1, mb: 0.75 }}>
            <LinkIcon sx={{ fontSize: 16, color: PALETA.textoTenue, flexShrink: 0 }} />
            <Typography noWrap sx={{ fontSize: 13, flex: 1, minWidth: 0 }}>{nombreEntidad(canal.entidad, canal.entidad_etiqueta)}</Typography>
            {rutaEntidad && <Button size="small" startIcon={<OpenInNewIcon />} onClick={() => navegar(rutaEntidad)}>Abrir</Button>}
          </Box>
          <Box sx={{ px: 1 }}><MapaLocal foco={canal.entidad} alto={240} /></Box>
        </Seccion>
      )}

      {!directo && (
        <Seccion titulo="Integrantes" cuenta={miembros.length || undefined} orden={2}>
          {miembros.length === 0 && <Vacio>{canal.clase === 'tema' ? 'Todo el equipo puede leer y escribir aquí.' : 'Sin integrantes registrados.'}</Vacio>}
          <Box sx={{ px: 1 }}>
            {ordenados.map((p) => (
              <ButtonBase key={p.usuario_id} onClick={() => abrirTarjeta(p.usuario_id)} sx={FILA}>
                <Box sx={{ position: 'relative', flexShrink: 0, lineHeight: 0 }}>
                  <AvatarPersona id={p.usuario_id} nombre={p.nombre} tamano={30} />
                  {enLinea.has(p.usuario_id) && <Box aria-label="En línea" sx={{ position: 'absolute', right: -1, bottom: -1, width: 9, height: 9, borderRadius: '50%', bgcolor: PALETA.exito, boxShadow: `0 0 0 2px ${PALETA.superficie}` }} />}
                </Box>
                <Box sx={{ minWidth: 0, flex: 1 }}>
                  <Typography noWrap sx={{ fontSize: 14, lineHeight: 1.3 }}>{p.nombre}{p.usuario_id === miId ? ' (usted)' : ''}</Typography>
                  <Typography noWrap sx={{ fontSize: 12, color: 'text.secondary', lineHeight: 1.3 }}>{[cargos.get(p.usuario_id) || `@${p.cuenta}`, p.papel === 'admin' ? 'administra' : ''].filter(Boolean).join(' · ')}</Typography>
                </Box>
              </ButtonBase>
            ))}
          </Box>
          {alAnadir && <Box sx={{ px: 1.5, pt: 0.5 }}><Button size="small" onClick={alAnadir}>Añadir personas</Button></Box>}
        </Seccion>
      )}

      <Seccion titulo="Archivos recientes" orden={3}>
        {archivos.length === 0 && <Vacio>{mensajes === null ? 'Cargando…' : 'Sin archivos en lo último conversado.'}</Vacio>}
        <Box sx={{ px: 1 }}>
          {archivos.map((a, i) => (
            <ButtonBase key={`${a.mensaje_id}-${i}`} onClick={() => alIrAMensaje(a.mensaje_id)} title="Ir al mensaje" sx={FILA}>
              <Box sx={{ width: 30, height: 30, borderRadius: 1.5, display: 'flex', alignItems: 'center', justifyContent: 'center', bgcolor: PALETA.superficieMedia, color: 'text.secondary', flexShrink: 0 }}>
                {a.voz ? <GraphicEqIcon sx={{ fontSize: 18 }} /> : <InsertDriveFileOutlinedIcon sx={{ fontSize: 18 }} />}
              </Box>
              <Box sx={{ minWidth: 0, flex: 1 }}>
                <Typography noWrap sx={{ fontSize: 13, lineHeight: 1.3 }}>{a.nombre}</Typography>
                <Typography noWrap sx={{ fontSize: 12, color: 'text.secondary', lineHeight: 1.3 }}>{[a.autor, a.creado_en ? fechaCorta(a.creado_en) : ''].filter(Boolean).join(' · ')}</Typography>
              </Box>
            </ButtonBase>
          ))}
        </Box>
      </Seccion>

      <Seccion titulo="Enlaces recientes" orden={4}>
        {enlaces.length === 0 && <Vacio>{mensajes === null ? 'Cargando…' : 'Sin enlaces en lo último conversado.'}</Vacio>}
        <Box sx={{ px: 1 }}>
          {enlaces.map((e) => (
            <ButtonBase key={e.url} component="a" href={e.url} target="_blank" rel="noopener noreferrer" sx={FILA}>
              <Box sx={{ width: 30, height: 30, borderRadius: 1.5, display: 'flex', alignItems: 'center', justifyContent: 'center', bgcolor: PALETA.superficieMedia, color: 'text.secondary', flexShrink: 0 }}>
                <LinkIcon sx={{ fontSize: 18 }} />
              </Box>
              <Box sx={{ minWidth: 0, flex: 1 }}>
                <Typography noWrap sx={{ fontSize: 13, lineHeight: 1.3 }}>{e.sitio}</Typography>
                {e.resto && <Typography noWrap sx={{ fontSize: 12, color: 'text.secondary', lineHeight: 1.3 }}>{e.resto}</Typography>}
              </Box>
              <OpenInNewIcon sx={{ fontSize: 14, color: PALETA.apagado, flexShrink: 0 }} />
            </ButtonBase>
          ))}
        </Box>
      </Seccion>
    </Desplazable>
    </Box>
  )
}
