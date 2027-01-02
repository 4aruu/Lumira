import { describe, it, expect } from 'vitest'
import { uploadProblem, withPlaceholder, takeFile } from './upload'

const pdf = (name, mb = 1) => ({ name, type: 'application/pdf', size: mb * 1024 * 1024 })

// Final review: checks must run before an existing project is deleted for a replace, and the
// placeholder must never share a name with the row it replaces.
describe('uploadProblem', () => {
  it('accepts a PDF up to 50 MB', () => expect(uploadProblem(pdf('GUARD.pdf', 50))).toBeNull())
  it('rejects anything but a PDF', () =>
    expect(uploadProblem({ name: 'a.docx', type: 'application/msword', size: 10 })).toBe('Only PDF files can be uploaded.'))
  it('rejects a PDF over 50 MB with its size', () =>
    expect(uploadProblem(pdf('GUARD.pdf', 60.2))).toBe('GUARD is 60.2 MB. The limit is 50 MB.'))
})

describe('withPlaceholder', () => {
  it('replaces a row of the same name instead of adding a second one', () => {
    const rows = withPlaceholder([{ name: 'GUARD.pdf', qr_state: 'active' }, { name: 'B.pdf' }], 'GUARD.pdf')
    expect(rows.map((r) => r.name)).toEqual(['GUARD.pdf', 'B.pdf'])
    expect(rows[0]).toEqual({ name: 'GUARD.pdf', size: 'Uploading…', status: 'Uploading…' })
  })
  it('puts a new project first', () =>
    expect(withPlaceholder([{ name: 'B.pdf' }], 'A.pdf').map((r) => r.name)).toEqual(['A.pdf', 'B.pdf']))
})

describe('takeFile', () => {
  it('returns the chosen file and clears the input so the same file can be picked again', () => {
    const file = pdf('GUARD.pdf')
    const target = { files: [file], value: 'C:\\fakepath\\GUARD.pdf' }
    expect(takeFile({ target })).toBe(file)
    expect(target.value).toBe('')
  })
  it('returns null when nothing was chosen', () => expect(takeFile({ target: { files: [] } })).toBeNull())
})
