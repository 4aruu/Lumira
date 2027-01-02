import { describe, it, expect, vi, afterAll } from 'vitest'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import Dashboard from './Dashboard'

// Each chat is logged as two rows (the question and its answer), so the message figures are
// about twice the questions asked. The dashboard shows the question figures.
const peak = (busy) => Array.from({ length: 24 }, (_, hour) => (hour === 14 ? busy : 0))
const ANALYTICS = {
    total_visitors: 3,
    total_messages: 10,
    avg_messages_per_session: 3.3,
    total_questions: 5,
    avg_questions_per_session: 1.7,
    avg_session_duration_sec: 160,
    peak_hours: peak(6),
    peak_question_hours: peak(3),
    projects: { 'GUARD.pdf': { visitors: 3, messages: 10, questions: 5 } },
}
const FILES = [{ name: 'GUARD.pdf', size: '1.2 MB', status: 'Active', qr_state: 'active', index: 'ready' }]
const render = (analyticsData) => renderToStaticMarkup(<Dashboard files={FILES} analyticsData={analyticsData} />)
const stat = (html, label) => html.match(new RegExp(`<dt[^>]*>${label}</dt><dd[^>]*>([^<]*)</dd>`))?.[1]

describe('Dashboard stats', () => {
    vi.stubGlobal('window', { location: new URL('http://localhost:5173/') }) // the QR's visitor link
    afterAll(() => vi.unstubAllGlobals())
    const html = render(ANALYTICS)
    it('shows questions asked', () => expect(stat(html, 'Questions asked')).toBe('5'))
    it('shows questions per visit', () => expect(stat(html, 'Questions per visit')).toBe('1.7'))
    it('no longer labels anything as messages', () => expect(html).not.toMatch(/messages?\b/i))
    it('counts questions in each project row', () => expect(html).toMatch(/3 visits · 5 questions/))
    it('charts questions per UTC hour', () => {
        expect(html).toMatch(/Busiest hours \(UTC\)/)
        expect(html).toMatch(/aria-label="Busiest at 14:00 UTC with 3 questions"/)
        expect(html).toMatch(/title="14:00 UTC — 3 questions"/)
    })
    it('says no questions yet when the chart is empty', () =>
        expect(render({ ...ANALYTICS, peak_question_hours: peak(0) })).toMatch(/No questions yet\./))
})
