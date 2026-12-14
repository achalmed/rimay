/**
 * RESPUESTAS RÁPIDAS (2026-12-13, Edison, con paneles de ejemplo a la vista): unas pocas frases de uso frecuente
 * en UNA fila sobre el cuadro de escribir, que se desplaza de lado si no caben. Un toque pone la frase en el cuadro
 * (no la envía: se puede completar antes); solo se ven con el cuadro vacío. Cada quien las edita a su gusto
 * (`DialogoRapidas`) y puede ocultar la fila; se devuelve desde el «+» del cuadro. Se guardan en este equipo
 * (`rapidas.ts`), no en el servidor.
 *
 * No son pastillas: botones de texto con borde fino y esquina de 8 px, en una sola fila y pocas (tope en `rapidas.ts`).
 */
import { useEffect, useState } from 'react'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import FormControlLabel from '@mui/material/FormControlLabel'
import IconButton from '@mui/material/IconButton'
import Switch from '@mui/material/Switch'
import TextField from '@mui/material/TextField'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import AddIcon from '@mui/icons-material/Add'
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline'
import TuneIcon from '@mui/icons-material/Tune'
import { PALETA } from '@qillqa/tiqsi'
import { CLAVE_RAPIDAS, MAX_LARGO_RAPIDA, MAX_RAPIDAS, RAPIDAS_DE_FABRICA, guardarRapidas, leerRapidas, limpiarRapidas, type Rapidas } from './rapidas'

const SUCESO = 'qillqa:chat-rapidas'
/** Donde se toca con el dedo (celular, tableta, laptop táctil). */
const TACTIL = '@media (pointer: coarse)'
const QUIETO = '@media (prefers-reduced-motion: reduce)'

function leer(): Rapidas {
  try {
    return leerRapidas(localStorage.getItem(CLAVE_RAPIDAS))
  } catch {
    return leerRapidas(null)
  }
}

/** Las respuestas rápidas de este equipo: al día en todos los cuadros abiertos (la conversación, el hilo, otra pestaña). */
export function useRapidas(): [Rapidas, (r: Rapidas) => void] {
  const [estado, setEstado] = useState<Rapidas>(leer)
  useEffect(() => {
    const refrescar = () => setEstado(leer())
    window.addEventListener(SUCESO, refrescar)
    window.addEventListener('storage', refrescar)
    return () => {
      window.removeEventListener(SUCESO, refrescar)
      window.removeEventListener('storage', refrescar)
    }
  }, [])
  const poner = (r: Rapidas) => {
    const limpio = { lista: limpiarRapidas(r.lista), visible: r.visible }
    setEstado(limpio)
    try {
      localStorage.setItem(CLAVE_RAPIDAS, guardarRapidas(limpio))
    } catch {
      /* sin almacenamiento: vale para esta visita */
    }
    window.dispatchEvent(new Event(SUCESO))
  }
  return [estado, poner]
}

/** Que pulsar no le quite el foco al campo: el teclado del celular se queda abierto. */
const sinQuitarFoco = (e: React.SyntheticEvent) => e.preventDefault()

export function FilaRapidas({ lista, alElegir, alEditar }: { lista: string[]; alElegir: (texto: string) => void; alEditar: () => void }) {
  return (
    <Box sx={{
      // Alineada con el cuadro: en pantalla ancha empieza donde empieza el campo, no bajo el «+».
      display: 'flex', alignItems: 'center', gap: 0.5, mb: 0.75, pl: { xs: 0.5, sm: 5.5 },
      '@keyframes rimay-aparece': { from: { opacity: 0 }, to: { opacity: 1 } }, animation: 'rimay-aparece 180ms ease-out', [QUIETO]: { animation: 'none' },
    }}>
      <Box role="group" aria-label="Respuestas rápidas" sx={{
        flex: 1, minWidth: 0, display: 'flex', gap: 0.75, overflowX: 'auto', scrollbarWidth: 'none', '&::-webkit-scrollbar': { display: 'none' },
        // Lo que sigue más allá del borde se desvanece: se ve que la fila continúa.
        maskImage: 'linear-gradient(to right, #000 calc(100% - 24px), transparent)', pr: 3,
      }}>
        {lista.map((t) => (
          <ButtonBase key={t} onPointerDown={sinQuitarFoco} onMouseDown={sinQuitarFoco} onClick={() => alElegir(t)} title={t.length > 34 ? t : undefined}
            sx={{
              flex: '0 0 auto', maxWidth: 260, height: 28, px: 1.25, borderRadius: 2, border: '1px solid', borderColor: PALETA.bordeFuerte, bgcolor: 'background.paper',
              fontSize: 13, lineHeight: 1, color: 'text.secondary', transition: 'background-color 120ms, border-color 120ms, color 120ms',
              '&:hover': { bgcolor: PALETA.velo, borderColor: 'text.secondary', color: 'text.primary' },
              '&.Mui-focusVisible': { borderColor: 'primary.main', color: 'text.primary' },
              [TACTIL]: { height: 36, fontSize: 14, px: 1.5 },
            }}>
            <Box component="span" sx={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{t}</Box>
          </ButtonBase>
        ))}
      </Box>
      <Tooltip title="Editar las respuestas rápidas">
        <IconButton size="small" aria-label="Editar las respuestas rápidas" onClick={alEditar} sx={{ color: 'text.secondary', flexShrink: 0, [TACTIL]: { width: 36, height: 36 } }}>
          <TuneIcon sx={{ fontSize: 18 }} />
        </IconButton>
      </Tooltip>
    </Box>
  )
}

export function DialogoRapidas({ abierto, estado, alCerrar, alGuardar }: { abierto: boolean; estado: Rapidas; alCerrar: () => void; alGuardar: (r: Rapidas) => void }) {
  const [lista, setLista] = useState<string[]>([])
  const [visible, setVisible] = useState(true)
  useEffect(() => {
    if (!abierto) return
    setLista(estado.lista.length ? estado.lista : [''])
    setVisible(estado.visible)
    // Solo al abrir: lo que se edita no se pisa si otra pestaña guarda mientras tanto.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [abierto])
  const cambiar = (i: number, v: string) => setLista((l) => l.map((x, k) => (k === i ? v : x)))
  const guardar = () => alGuardar({ lista: limpiarRapidas(lista), visible })
  return (
    <Dialog open={abierto} onClose={alCerrar} fullWidth maxWidth="xs">
      <DialogTitle>Respuestas rápidas</DialogTitle>
      <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
        <Typography variant="body2" color="text.secondary">Un toque pone la frase en el cuadro; no se envía sola. Se guardan en este equipo.</Typography>
        {lista.map((t, i) => (
          <Box key={i} sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
            <TextField size="small" fullWidth value={t} autoFocus={i === lista.length - 1 && t === ''} placeholder="Escriba la frase"
              onChange={(e) => cambiar(i, e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); guardar() } }}
              inputProps={{ 'aria-label': `Respuesta rápida ${i + 1}`, maxLength: MAX_LARGO_RAPIDA }}
              sx={{ '& input': { fontSize: { xs: 16, md: 14 } } }} />
            <Tooltip title="Quitar">
              <IconButton size="small" aria-label={`Quitar la respuesta ${i + 1}`} onClick={() => setLista((l) => l.filter((_, k) => k !== i))} sx={{ color: 'text.secondary', [TACTIL]: { width: 40, height: 40 } }}>
                <DeleteOutlineIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </Box>
        ))}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
          <Button size="small" startIcon={<AddIcon />} disabled={lista.length >= MAX_RAPIDAS} onClick={() => setLista((l) => [...l, ''])}>Añadir</Button>
          <Typography variant="caption" color="text.secondary">{lista.length >= MAX_RAPIDAS ? `Hasta ${MAX_RAPIDAS}.` : ''}</Typography>
        </Box>
        <FormControlLabel sx={{ mt: 0.5, ml: 0 }} control={<Switch size="small" checked={visible} onChange={(e) => setVisible(e.target.checked)} />}
          label={<Typography variant="body2" sx={{ ml: 0.5 }}>Mostrar la fila sobre el cuadro de escribir</Typography>} />
      </DialogContent>
      <DialogActions>
        <Button onClick={() => setLista([...RAPIDAS_DE_FABRICA])} sx={{ mr: 'auto', color: 'text.secondary' }}>Restablecer</Button>
        <Button onClick={alCerrar}>Cancelar</Button>
        <Button variant="contained" disableElevation onClick={guardar}>Guardar</Button>
      </DialogActions>
    </Dialog>
  )
}
