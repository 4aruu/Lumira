import { describe, it, expect } from 'vitest'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import Toasts from './Toasts'

// Final review: a live region inserted already filled is often not announced; the region
// must exist before any toast, and an error must interrupt.
describe('Toasts', () => {
  it('keeps a polite live region on the page even with no toasts', () =>
    expect(renderToStaticMarkup(<Toasts toasts={[]} onDismiss={() => {}} />)).toMatch(/aria-live="polite"/))
  it('announces an error as an alert', () => {
    const html = renderToStaticMarkup(<Toasts toasts={[{ id: 1, message: 'Could not delete GUARD. Try again.', type: 'error' }]} onDismiss={() => {}} />)
    expect(html).toMatch(/role="alert"/)
  })
  it('does not make a success interrupt', () => {
    const html = renderToStaticMarkup(<Toasts toasts={[{ id: 1, message: 'Stats cleared.', type: 'success' }]} onDismiss={() => {}} />)
    expect(html).not.toMatch(/role="alert"/)
  })
})
