export type Language = 'en-IN' | 'hi-IN' | 'hinglish'
type Result = { isFinal: boolean; 0: { transcript: string; confidence: number }; 1?: { transcript: string; confidence: number } }
type Recognition = {
  lang: string; continuous: boolean; interimResults: boolean; maxAlternatives: number
  onresult: ((event: {results: ArrayLike<Result>}) => void) | null
  onerror: ((event: {error: string}) => void) | null
  onend: (() => void) | null
  start(): void; stop(): void; abort(): void
}
type VoiceWindow = Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition }
export function locale(language: Language) {
  return language === 'en-IN' ? 'en-IN' : 'hi-IN'
}
export function recognition() {
  const browser = window as VoiceWindow
  return browser.SpeechRecognition || browser.webkitSpeechRecognition
}
export function speechError(error: string) {
  if (error === 'not-allowed' || error === 'service-not-allowed') return 'Microphone access was blocked. Allow it in your browser or use the editable transcript.'
  if (error === 'audio-capture') return 'A microphone could not be found. Connect one or use the editable transcript.'
  if (error === 'language-not-supported') return 'This speech language is unavailable. Try another language or use the editable transcript.'
  if (error === 'network') return 'The browser speech service is unreachable. Try again or use the editable transcript.'
  return 'I could not hear that clearly. Move somewhere quieter and repeat the unclear part.'
}
export function needsRepeat(confidence: number) {
  return confidence > 0 && confidence < 0.55
}
export function say(text: string, language: Language, slow: boolean, playing: (value: boolean) => void) {
  if (!('speechSynthesis' in window)) return false
  speechSynthesis.cancel()
  const voice = new SpeechSynthesisUtterance(text)
  voice.lang = locale(language)
  const installed = speechSynthesis.getVoices()
  voice.voice = installed.find(item => item.lang === voice.lang)
    || installed.find(item => item.lang.startsWith(voice.lang.slice(0, 2))) || null
  voice.rate = slow ? .78 : .94
  voice.onstart = () => playing(true)
  voice.onend = voice.onerror = () => playing(false)
  speechSynthesis.speak(voice)
  return true
}