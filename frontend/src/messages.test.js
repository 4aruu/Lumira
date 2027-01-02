import { describe, it, expect } from 'vitest'
import * as msg from './messages'

const f = 'GUARD.pdf'

describe('messages', () => {
  it.each([
    [msg.qrOn(f), 'QR for GUARD is on.'],
    [msg.qrPaused(f), 'QR for GUARD is paused.'],
    [msg.qrRetired(f), 'QR for GUARD retired. Printed copies no longer open Lumira.'],
    [msg.qrRestored(f), 'QR for GUARD is back, paused. Printed copies work again once you turn it on.'],
    [msg.statsCleared(), 'Stats cleared.'],
    [msg.uploaded(f), 'Uploaded GUARD. Getting ready to answer.'],
    [msg.converted(f), 'Made GUARD from your file. Getting ready to answer.'],
    [msg.onlyPdf(), 'Only PDF files can be uploaded.'],
    [msg.tooLarge(f, 72), 'GUARD is 72 MB. The limit is 50 MB.'],
    [msg.confirmDelete(f), 'Delete GUARD? Its QR codes stop working. This cannot be undone.'],
    [msg.confirmReplace(f), 'GUARD is already uploaded. Replace it with this file?'],
    [msg.confirmRetire(f), 'Retire the QR for GUARD? Printed copies stop opening Lumira until you bring the QR back. The project and its stats stay.'],
    [msg.confirmClearStats(), 'Clear the visitor stats for every project? This cannot be undone.'],
    [msg.failed('delete GUARD'), 'Could not delete GUARD. Try again.'],
    [msg.failed('upload GUARD', 'The server is busy.'), 'Could not upload GUARD. The server is busy.'],
  ])('%s', (actual, expected) => expect(actual).toBe(expected))

  it('names a long project the way the dashboard does', () =>
    expect(msg.qrOn('Smart_Irrigation-dataset.pdf')).toBe('QR for Smart Irrigation is on.'))

  it('never uses emoji', () => {
    const all = [
      msg.qrOn(f), msg.qrPaused(f), msg.qrRetired(f), msg.qrRestored(f), msg.statsCleared(),
      msg.uploaded(f), msg.converted(f), msg.onlyPdf(), msg.tooLarge(f, 60), msg.confirmDelete(f),
      msg.confirmReplace(f), msg.confirmRetire(f), msg.confirmClearStats(), msg.failed('x', 'y'),
    ]
    all.forEach((text) => expect(text).not.toMatch(/\p{Extended_Pictographic}/u))
  })
})

describe('sentence', () => {
  it('ends a server detail with a full stop', () => expect(msg.sentence('File already exists')).toBe('File already exists.'))
  it('keeps one that already ends a sentence', () => expect(msg.sentence(' Busy right now. ')).toBe('Busy right now.'))
  it('drops anything that is not text for people', () => {
    expect(msg.sentence(undefined)).toBeUndefined()
    expect(msg.sentence('   ')).toBeUndefined()
    expect(msg.sentence([{ loc: ['body'], msg: 'field required' }])).toBeUndefined()
  })
})
