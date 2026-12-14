/**
 * LO PURO DE LAS RESPUESTAS RÁPIDAS Y DEL PANEL DE LA CONVERSACIÓN (2026-12-13).
 *
 * Respuestas rápidas: unas pocas frases de uso frecuente que van en una fila sobre el cuadro de escribir; un toque
 * pone la frase en el cuadro (no la envía). Cada quien las edita a su gusto y se guardan EN EL EQUIPO
 * (`localStorage`, clave `qillqa_chat_respuestas`): no viajan al servidor ni se borran al salir.
 *
 * Panel: de los mensajes ya cargados salen los archivos y los enlaces recientes de la conversación, sin pedir nada
 * más al servidor.
 *
 * La prueba `pruebas/chatRapidas.test.ts` lo carga con `node --test`, así que no importa nada de `src/`.
 */

export const CLAVE_RAPIDAS = 'qillqa_chat_respuestas'
export const MAX_RAPIDAS = 8
export const MAX_LARGO_RAPIDA = 120

/** Las de entrada, hasta que la persona ponga las suyas. */
export const RAPIDAS_DE_FABRICA: readonly string[] = ['Recibido', 'Lo reviso y te aviso', 'Gracias', 'Ya lo envío', 'Te llamo en un momento']

export interface Rapidas {
  lista: string[]
  /** La fila se puede ocultar; se devuelve desde el «+» del cuadro. */
  visible: boolean
}

/** Sin vacías ni repetidas (sin mirar mayúsculas), recortadas y con tope de cantidad y de largo. */
export function limpiarRapidas(lista: unknown): string[] {
  if (!Array.isArray(lista)) return []
  const vistas = new Set<string>()
  const salida: string[] = []
  for (const x of lista) {
    if (typeof x !== 'string') continue
    const t = x.replace(/\s+/g, ' ').trim().slice(0, MAX_LARGO_RAPIDA).trim()
    const clave = t.toLocaleLowerCase('es')
    if (!t || vistas.has(clave)) continue
    vistas.add(clave)
    salida.push(t)
    if (salida.length >= MAX_RAPIDAS) break
  }
  return salida
}

/** Lo guardado (el JSON de `localStorage`) como estado; lo ilegible o ausente, las de fábrica a la vista. */
export function leerRapidas(guardado: string | null | undefined): Rapidas {
  const fabrica: Rapidas = { lista: [...RAPIDAS_DE_FABRICA], visible: true }
  if (!guardado) return fabrica
  try {
    const d = JSON.parse(guardado) as { lista?: unknown; visible?: unknown } | null
    if (!d || typeof d !== 'object' || !Array.isArray(d.lista)) return fabrica
    return { lista: limpiarRapidas(d.lista), visible: d.visible !== false }
  } catch {
    return fabrica
  }
}

export const guardarRapidas = (r: Rapidas): string => JSON.stringify({ lista: limpiarRapidas(r.lista), visible: r.visible })

// --- el panel: archivos y enlaces recientes --------------------------------------------------------------------

interface MensajeMinimo {
  id: number
  autor: string
  texto: string
  eliminado: boolean
  creado_en: string | null
  archivos: { id?: number; referencia: string; archivo?: string; nombre: string; duracion_ms?: number | null }[]
}

export interface ArchivoReciente {
  mensaje_id: number
  nombre: string
  autor: string
  creado_en: string | null
  /** Una nota de voz se dice así, no por su nombre de archivo. */
  voz: boolean
}

/** Los últimos archivos de lo cargado, el más nuevo primero. */
export function archivosRecientes(mensajes: readonly MensajeMinimo[], tope = 6): ArchivoReciente[] {
  const salida: ArchivoReciente[] = []
  for (let i = mensajes.length - 1; i >= 0 && salida.length < tope; i--) {
    const m = mensajes[i]
    if (m.eliminado) continue
    for (let k = m.archivos.length - 1; k >= 0 && salida.length < tope; k--) {
      const a = m.archivos[k]
      const voz = Boolean(a.duracion_ms)
      salida.push({ mensaje_id: m.id, nombre: voz ? 'Nota de voz' : a.nombre || 'Archivo', autor: m.autor, creado_en: m.creado_en, voz })
    }
  }
  return salida
}

export interface EnlaceReciente {
  mensaje_id: number
  url: string
  /** `ejemplo.gob.pe`, sin «www.». */
  sitio: string
  /** Lo que sigue al sitio, para distinguir dos enlaces del mismo. */
  resto: string
}

const URL_EN_TEXTO = /https?:\/\/[^\s<>"'`]+/g

/** Parte una dirección en sitio y resto, sin depender de `URL` (un texto mal formado no rompe la lista). */
export function partirEnlace(url: string): { sitio: string; resto: string } {
  const sin = url.replace(/^https?:\/\//, '')
  const corte = sin.search(/[/?#]/)
  const sitio = (corte === -1 ? sin : sin.slice(0, corte)).replace(/^www\./, '')
  const resto = corte === -1 ? '' : sin.slice(corte).replace(/\/$/, '')
  return { sitio, resto }
}

/** Los últimos enlaces escritos en lo cargado, sin repetir, el más nuevo primero. */
export function enlacesRecientes(mensajes: readonly MensajeMinimo[], tope = 5): EnlaceReciente[] {
  const vistos = new Set<string>()
  const salida: EnlaceReciente[] = []
  for (let i = mensajes.length - 1; i >= 0 && salida.length < tope; i--) {
    const m = mensajes[i]
    if (m.eliminado || !m.texto) continue
    const hallados = m.texto.match(URL_EN_TEXTO) ?? []
    for (let k = hallados.length - 1; k >= 0 && salida.length < tope; k--) {
      // La puntuación con que termina la frase no es de la dirección.
      const url = hallados[k].replace(/[.,;:!?)\]}*_]+$/, '')
      if (!url || vistos.has(url)) continue
      vistos.add(url)
      salida.push({ mensaje_id: m.id, url, ...partirEnlace(url) })
    }
  }
  return salida
}
