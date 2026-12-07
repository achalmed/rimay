/**
 * Fusionar un tema en otro (2026-11-09, Edison: «¿es posible fusionar topics sin eliminar ni perder información?»): se elige
 * el tema que lo absorbe en una lista ordenada por sección (nada de nubes de pastillas) y se confirma. Sus mensajes e
 * integrantes pasan al destino; este queda archivado con la nota de adónde fue, y lo que el sistema publicaba aquí llega
 * allá. En Telegram, su tema se cierra con su historia (no se borra).
 */
import { useEffect, useMemo, useState } from 'react'
import Dialog from '@mui/material/Dialog'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import Typography from '@mui/material/Typography'
import useMediaQuery from '@mui/material/useMediaQuery'
import { useTheme } from '@mui/material/styles'
import { api, confirmar, ListaCatalogo } from '@qillqa/tiqsi'
import type { Canal } from './mensajes'
import { categoriaDe, ORDEN_CATEGORIAS, OTROS_TEMAS } from './entrega'

export default function DialogoFusionar({ canal, abierto, alCerrar, alFusionar, fallar }: {
  canal: Canal
  abierto: boolean
  alCerrar: () => void
  alFusionar: (destino: Canal) => void
  fallar: (texto: string) => void
}) {
  const tema = useTheme()
  const celular = useMediaQuery(tema.breakpoints.down('sm'))
  const [temas, setTemas] = useState<Canal[]>([])
  useEffect(() => {
    if (!abierto) return
    api<{ canales: Canal[] }>('/api/chat/canales').then((r) => setTemas(r.canales)).catch(() => setTemas([]))
  }, [abierto])
  const orden = (c: Canal) => {
    const i = (ORDEN_CATEGORIAS as readonly string[]).indexOf(categoriaDe(c))
    return i < 0 ? ORDEN_CATEGORIAS.length : i
  }
  const items = useMemo(() => temas
    .filter((c) => c.clase === 'tema' && !c.archivado && c.id !== canal.id && c.visibilidad === canal.visibilidad
      && !(c.entidad || '').startsWith('telegram:'))
    .sort((a, b) => orden(a) - orden(b) || a.nombre.localeCompare(b.nombre, 'es'))
    .map((c) => ({ clave: String(c.id), titulo: c.nombre, descripcion: c.descripcion, grupo: categoriaDe(c) || OTROS_TEMAS })),
  // eslint-disable-next-line react-hooks/exhaustive-deps
  [temas, canal.id, canal.visibilidad])

  const elegir = async (clave: string) => {
    const destino = temas.find((c) => String(c.id) === clave)
    if (!destino) return
    const ok = await confirmar(`¿Fusionar «${canal.nombre}» en «${destino.nombre}»? Sus mensajes e integrantes pasan a «${destino.nombre}» y `
      + `este tema queda archivado; no se pierde nada. En Telegram, su tema se cierra con su historia.`, { aceptar: 'Fusionar' })
    if (!ok) return
    try {
      await api(`/api/chat/canales/${canal.id}/fusionar`, { method: 'POST', body: JSON.stringify({ destino_id: destino.id }) })
      alFusionar(destino)
    } catch (e) {
      fallar(e instanceof Error ? e.message : 'No se pudo fusionar.')
    }
  }

  return (
    <Dialog open={abierto} onClose={alCerrar} fullScreen={celular} fullWidth maxWidth="sm">
      <DialogTitle>Fusionar «{canal.nombre}» con…</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
          Elija el tema que lo absorbe. Todo lo de este tema pasa allá.
        </Typography>
        <ListaCatalogo items={items} alElegir={(i) => void elegir(i.clave)} placeholder="Buscar un tema" vacio="No hay otro tema con quien fusionarlo." />
      </DialogContent>
    </Dialog>
  )
}
