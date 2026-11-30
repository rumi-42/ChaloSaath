import {describe, expect, it} from 'vitest'
import {locale, needsRepeat, speechError} from './voice'
import {summary} from './api'

describe('speech and verification', () => {
  it('routes Hindi and Hinglish to the browser Hindi locale', () => {
    expect(locale('en-IN')).toBe('en-IN')
    expect(locale('hi-IN')).toBe('hi-IN')
    expect(locale('hinglish')).toBe('hi-IN')
  })
  it('flags noisy recognition and gives an editable fallback', () => {
    expect(needsRepeat(.31)).toBe(true)
    expect(needsRepeat(.92)).toBe(false)
    expect(needsRepeat(0)).toBe(false)
    expect(speechError('not-allowed')).toContain('editable transcript')
  })
  it('reads exact dates, private spending limit and travel city back', () => {
    const prefs = {city:'Delhi', start:'2026-12-05', end:'2026-12-06', budget:8000}
    for (const phrase of [summary(prefs,'en-IN'), summary(prefs,'hi-IN')]) {
      expect(phrase).toContain('Delhi')
      expect(phrase).toContain('2026-12-05')
      expect(phrase).toContain('8000')
    }
  })
})
