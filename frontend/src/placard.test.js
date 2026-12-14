import { describe, it, expect } from 'vitest'
import { projectTitle, qrStatus, formatVisit, visitsLine, cleanCode, pickSelected, hasPeak } from './placard'

describe('projectTitle', () => {
  it('cleans a file name', () => expect(projectTitle('Smart_Irrigation-dataset.pdf')).toBe('Smart Irrigation'))
  it('keeps GUARD', () => expect(projectTitle('GUARD.pdf')).toBe('GUARD'))
  it('falls back', () => expect(projectTitle('')).toBe('this project'))
  it('keeps a long name whole for the layout to wrap', () =>
    expect(projectTitle('Smart_Irrigation_System_for_Semi_Arid_Farms_dataset.pdf')).toBe('Smart Irrigation System for Semi Arid Farms'))
})

describe('qrStatus', () => {
  it('on', () => expect(qrStatus('active')).toEqual({ word: 'QR on', tone: 'on' }))
  it('paused', () => expect(qrStatus('inactive')).toEqual({ word: 'QR paused', tone: 'paused' }))
  it('retired', () => expect(qrStatus('destroyed')).toEqual({ word: 'QR retired', tone: 'retired' }))
  it('unknown is paused', () => expect(qrStatus(undefined).tone).toBe('paused'))
})

describe('formatVisit', () => {
  it.each([[null, '—'], [undefined, '—'], [0, '—'], [45, '45s'], [160, '2m 40s'], [3780, '1h 3m']])(
    '%s seconds', (s, out) => expect(formatVisit(s)).toBe(out))
})

describe('visitsLine', () => {
  it('missing', () => expect(visitsLine(undefined)).toBe('0 visits · 0 questions'))
  it('singular', () => expect(visitsLine({ visitors: 1, questions: 1 })).toBe('1 visit · 1 question'))
  it('plural', () => expect(visitsLine({ visitors: 3, questions: 7 })).toBe('3 visits · 7 questions'))
  // Each question is logged with its answer, so `messages` is twice the questions asked.
  it('counts questions, not messages', () =>
    expect(visitsLine({ visitors: 2, messages: 8, questions: 4 })).toBe('2 visits · 4 questions'))
})

describe('cleanCode', () => {
  it('drops spaces', () => expect(cleanCode('123 456')).toBe('123456'))
  it('drops dashes', () => expect(cleanCode('123-456')).toBe('123456'))
  it('keeps six digits', () => expect(cleanCode('12345678')).toBe('123456'))
  it('drops letters', () => expect(cleanCode('ab')).toBe(''))
})

describe('pickSelected', () => {
  it('nothing to pick', () => expect(pickSelected([], null)).toBe(null))
  it('first by default', () => expect(pickSelected([{ name: 'a' }, { name: 'b' }], null)).toBe('a'))
  it('keeps the choice', () => expect(pickSelected([{ name: 'a' }, { name: 'b' }], 'b')).toBe('b'))
  it('moves on when the choice is gone', () => expect(pickSelected([{ name: 'a' }], 'gone')).toBe('a'))
  it('nothing left after deleting the last', () => expect(pickSelected([], 'a')).toBe(null))
})

describe('hasPeak', () => {
  it('no data', () => expect(hasPeak(undefined)).toBe(false))
  it('all zero', () => expect(hasPeak(Array(24).fill(0))).toBe(false))
  it('some visits', () => expect(hasPeak([0, 2])).toBe(true))
})

// Final review: the global focus ring must not reshape the visitor screen's pill-shaped controls.
import { readFileSync } from 'node:fs'
describe('placard.css focus ring', () => {
  it('draws an outline without changing the element shape', () => {
    const css = readFileSync(new URL('./styles/placard.css', import.meta.url), 'utf8')
    const rule = css.match(/\.pc-app :focus-visible \{([^}]*)\}/)
    expect(rule).not.toBeNull()
    expect(rule[1]).not.toMatch(/border-radius/)
  })
})
