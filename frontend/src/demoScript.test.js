import { describe, it, expect } from 'vitest'
import { VISIT, frames, stillFrame } from './demoScript'

describe('frames', () => {
  it('plays a visit where every moment lasts a while', () => {
    const shown = frames()
    expect(shown.length).toBeGreaterThan(0)
    expect(shown.every((frame) => frame.ms > 0)).toBe(true)
  })
})

describe('stillFrame', () => {
  it('shows Lumira speaking the first answer, with its page', () => {
    const frame = stillFrame()
    expect(frame.status).toBe('speaking')
    const last = frame.messages.at(-1)
    expect(last.text).toBe(VISIT[0].answer)
    expect(last.pages).toEqual([1])
  })

  it('has the whole answer spoken, so nothing is left greyed out', () => {
    const frame = stillFrame()
    const speakingFrames = frames().filter((f) => f.status === 'speaking' && f.spoken.id === frame.spoken.id)
    expect(frame.spoken.index).toBe(speakingFrames.length - 1)
  })
})
