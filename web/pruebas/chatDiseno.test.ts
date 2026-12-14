// Diseño medido del chat (2026-11-14): los colores de persona se leen como letra y las iniciales del avatar van en la
// escala de Qillqa. Correr: npm run web:pruebas (desde la raíz de Rimay).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { COLORES_PERSONA, COLORES_PERSONA_OSCURO, ESCALA_LETRA, letraDePersona, pasoDeEscala } from '../src/componentes/chat/mensajes.ts'

const lineal = (v: number) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }
const luz = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => lineal(parseInt(hex.slice(i, i + 2), 16)))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const contraste = (a: string, b: string) => { const x = luz(a), y = luz(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05) }

// El fondo más oscuro donde se lee un nombre: la cita (dos velos de tinta) sobre la burbuja propia.
const CITA_EN_BURBUJA_PROPIA = '#E0E0E2'

test('cada color de persona se lee como nombre (≥ 4,5:1) sobre el blanco y sobre la cita de la burbuja propia', () => {
  for (const c of COLORES_PERSONA) {
    assert.ok(contraste(c, '#FFFFFF') >= 4.5, `${c} sobre blanco`)
    assert.ok(contraste(c, CITA_EN_BURBUJA_PROPIA) >= 4.5, `${c} sobre la cita`)
  }
})

// En oscuro: la burbuja ajena (la superficie) y la cita dentro de ella (un velo encima).
const SUPERFICIE_OSCURA = '#2A2A2D'
const CITA_EN_OSCURO = '#3A3A3E'

test('en modo oscuro cada nombre se lee (≥ 4,5:1) sobre la burbuja y sobre la cita, y hay uno por cada color', () => {
  assert.equal(COLORES_PERSONA_OSCURO.length, COLORES_PERSONA.length)
  for (const c of COLORES_PERSONA_OSCURO) {
    assert.ok(contraste(c, SUPERFICIE_OSCURA) >= 4.5, `${c} sobre la burbuja`)
    assert.ok(contraste(c, CITA_EN_OSCURO) >= 4.5, `${c} sobre la cita`)
  }
  for (let id = 0; id < 20; id++) {
    assert.ok((COLORES_PERSONA as readonly string[]).includes(letraDePersona(id, false)))
    assert.ok((COLORES_PERSONA_OSCURO as readonly string[]).includes(letraDePersona(id, true)))
  }
})

test('las iniciales del avatar caen en la escala, con empate hacia arriba', () => {
  for (const t of [18, 30, 32, 34, 36, 42, 44, 64]) assert.ok((ESCALA_LETRA as readonly number[]).includes(pasoDeEscala(t * 0.38)))
  assert.equal(pasoDeEscala(42 * 0.38), 16) // 15,96
  assert.equal(pasoDeEscala(32 * 0.38), 12) // 12,16
  assert.equal(pasoDeEscala(12.5), 13)
  assert.equal(pasoDeEscala(4), 11)
})
