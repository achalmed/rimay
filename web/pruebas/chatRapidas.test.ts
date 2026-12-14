// Respuestas rápidas y panel de la conversación (2026-12-13): lo que se guarda en el equipo y lo que sale de los
// mensajes cargados. Correr: npm run web:pruebas (desde la raíz de Rimay).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  MAX_LARGO_RAPIDA, MAX_RAPIDAS, RAPIDAS_DE_FABRICA, archivosRecientes, enlacesRecientes, guardarRapidas, leerRapidas, limpiarRapidas, partirEnlace,
} from '../src/componentes/chat/rapidas.ts'

test('sin nada guardado o con algo ilegible, las de fábrica a la vista', () => {
  for (const g of [null, undefined, '', '{', '[]', '{"lista":"x"}', 'null']) {
    assert.deepEqual(leerRapidas(g), { lista: [...RAPIDAS_DE_FABRICA], visible: true })
  }
  assert.ok(RAPIDAS_DE_FABRICA.length <= MAX_RAPIDAS)
})

test('limpiar: recorta, quita vacías y repetidas y respeta los topes', () => {
  assert.deepEqual(limpiarRapidas(['  Recibido ', 'recibido', '', '   ', 7, 'Lo  reviso\ny aviso']), ['Recibido', 'Lo reviso y aviso'])
  assert.equal(limpiarRapidas(Array.from({ length: 20 }, (_, i) => `frase ${i}`)).length, MAX_RAPIDAS)
  assert.equal(limpiarRapidas(['x'.repeat(500)])[0].length, MAX_LARGO_RAPIDA)
  assert.deepEqual(limpiarRapidas('no es lista'), [])
})

test('lo guardado vuelve igual; la lista vacía y la fila oculta se respetan', () => {
  const r = { lista: ['Gracias', 'Mañana lo vemos'], visible: false }
  assert.deepEqual(leerRapidas(guardarRapidas(r)), r)
  assert.deepEqual(leerRapidas('{"lista":[]}'), { lista: [], visible: true })
})

const m = (id: number, texto: string, archivos: { nombre: string; duracion_ms?: number }[] = [], eliminado = false) =>
  ({ id, autor: 'Ana', texto, eliminado, creado_en: null, archivos: archivos.map((a) => ({ referencia: '', ...a })) })

test('archivos recientes: el más nuevo primero, sin lo eliminado, la nota de voz por su nombre', () => {
  const lista = [m(1, '', [{ nombre: 'a.pdf' }]), m(2, '', [{ nombre: 'b.pdf' }], true), m(3, '', [{ nombre: 'c.png' }, { nombre: 'nota.webm', duracion_ms: 4000 }])]
  assert.deepEqual(archivosRecientes(lista).map((a) => a.nombre), ['Nota de voz', 'c.png', 'a.pdf'])
  assert.equal(archivosRecientes(lista, 2).length, 2)
  assert.equal(archivosRecientes(lista)[0].mensaje_id, 3)
})

test('enlaces recientes: sin repetir, sin la puntuación del final y partidos en sitio y resto', () => {
  const lista = [
    m(1, 'Mira https://www.ejemplo.gob.pe/normas/123. Y también (https://otro.pe)'),
    m(2, 'otra vez https://www.ejemplo.gob.pe/normas/123'),
    m(3, 'borrado https://no.pe', [], true),
  ]
  const e = enlacesRecientes(lista)
  assert.deepEqual(e.map((x) => x.url), ['https://www.ejemplo.gob.pe/normas/123', 'https://otro.pe'])
  assert.deepEqual([e[0].sitio, e[0].resto, e[0].mensaje_id], ['ejemplo.gob.pe', '/normas/123', 2])
  assert.deepEqual(partirEnlace('http://x.pe/?q=1'), { sitio: 'x.pe', resto: '/?q=1' })
  assert.deepEqual(partirEnlace('https://x.pe/'), { sitio: 'x.pe', resto: '' })
})
