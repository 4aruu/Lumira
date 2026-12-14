import { describe, it, expect } from 'vitest'
import { cardHost, cardTitleLayout, cardFileName } from './qrCard'

// A stand-in for canvas measureText: every character is half the font size wide.
const measure = (text, px) => text.length * px * 0.5

describe('cardHost', () => {
  it('shows the visitor address', () =>
    expect(cardHost('https://lumira.aaronjacobsunil.me/?project=GUARD.pdf')).toBe('lumira.aaronjacobsunil.me'))
  it('shows this laptop when no visitor address is set', () =>
    expect(cardHost('http://localhost:8000/?project=a.pdf')).toBe('localhost:8000'))
})

describe('cardTitleLayout', () => {
  it('keeps a short name on one big line', () =>
    expect(cardTitleLayout('GUARD', measure)).toEqual({ lines: ['GUARD'], px: 96 }))

  it('wraps a long name onto two lines that fit', () => {
    const title = 'Smart Irrigation System for Semi Arid Farms in India'
    const { lines, px } = cardTitleLayout(title, measure)
    expect(lines).toHaveLength(2)
    lines.forEach((line) => expect(measure(line, px)).toBeLessThanOrEqual(920))
    expect(lines.join(' ')).toBe(title)
  })

  it('shrinks a very long name to the floor and shortens the second line', () => {
    const title = 'word '.repeat(40).trim()
    const { lines, px } = cardTitleLayout(title, measure)
    expect(px).toBe(56)
    expect(lines).toHaveLength(2)
    lines.forEach((line) => expect(measure(line, px)).toBeLessThanOrEqual(920))
    expect(lines[1].endsWith('…')).toBe(true)
  })

  it('cuts one unbroken giant word instead of overflowing', () => {
    const { lines, px } = cardTitleLayout('X'.repeat(200), measure)
    lines.forEach((line) => expect(measure(line, px)).toBeLessThanOrEqual(920))
  })
})

describe('cardFileName', () => {
  it('names the PNG after the project', () => expect(cardFileName('GUARD.pdf')).toBe('Lumira-QR-GUARD.png'))
  it('joins words with dashes', () => expect(cardFileName('Smart_Irrigation-dataset.pdf')).toBe('Lumira-QR-Smart-Irrigation.png'))
})
