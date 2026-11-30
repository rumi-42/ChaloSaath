import type { Language } from './voice'
export type Session = {code: string; token: string; id: string; name: string; demo_members?: Session[]}
export type Prefs = {
  city?: string; start?: string; end?: string; budget?: number; late?: number; early?: number;
  arrival_weekday?: number | null; departure_weekday?: number | null; categories?: string[]; activities?: string[];
  transport?: string[]; stay?: string[]; access?: string[]; diet?: string[]; duration?: number;
  unavailable?: string[]; excluded_weekdays?: number[]; scope?: string
}
export type Member = {id: string; name: string; confirmed: boolean; approval: string; preferences: Prefs}
export type Personal = {
  city: string; arrival: string; departure: string; transport: string; stay: string; activity: string;
  access: string[]; diet: string[]; total: number; costs: Record<string, number>
}
export type Plan = {
  destination: {id: string; name: string; region: string; season: string; pace: string};
  start: string; end: string; common_day: string; total: number; score: number; average: number; minimum: number;
  reason: string; compromises: string[]; scores: Record<string, number>; mine: Personal;
  timeline: {date: string; morning: string; meal: string; meeting: string; options: string[]}[]
}
export type Room = {
  title: string; mode: string; month: string; target_size: number | null; code: string; version: number;
  revision: number; notice: string; final: boolean; plan: Plan | null; proposals: Plan[]; members: Member[];
  conflicts: string[]; question: string | null;
  me: {id: string; name: string; language: Language; confirmed: boolean; prefs: Prefs; draft?: Prefs; change: string}
}
export async function request<T>(path: string, session?: Session, body?: unknown): Promise<T> {
  const response = await fetch('/api' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: {'Content-Type':'application/json', ...(session ? {Authorization:'Bearer ' + session.token} : {})},
    body: body === undefined ? undefined : JSON.stringify(body)
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw new Error(typeof error.detail === 'string' ? error.detail : 'The request failed. Check the details and try again.')
  }
  return response.json() as Promise<T>
}
export function summary(prefs: Prefs, lang: Language) {
  const parts = []
  const hindi = lang !== 'en-IN'
  if (prefs.city) parts.push(hindi ? `प्रस्थान शहर ${prefs.city}` : `Leaving from ${prefs.city}`)
  if (prefs.start) parts.push(hindi ? `${prefs.start} से ${prefs.end} तक उपलब्ध` : `Available ${prefs.start} through ${prefs.end}`)
  if (prefs.budget) parts.push(hindi ? `अधिकतम बजट ${prefs.budget} रुपये` : `Maximum budget ${prefs.budget} rupees`)
  for (const group of [prefs.categories, prefs.activities, prefs.transport, prefs.stay, prefs.access, prefs.diet]) if (group?.length) parts.push(group.join(', '))
  if (prefs.late) parts.push(hindi ? 'एक दिन बाद पहुँचेंगे' : 'Arriving one day later')
  if (prefs.early) parts.push(hindi ? 'एक दिन पहले लौटेंगे' : 'Returning one day early')
  const weekdays = hindi ? ['सोमवार','मंगलवार','बुधवार','गुरुवार','शुक्रवार','शनिवार','रविवार'] : ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
  if (prefs.arrival_weekday != null) parts.push(hindi ? `आगमन ${weekdays[prefs.arrival_weekday]}` : `Arriving ${weekdays[prefs.arrival_weekday]}`)
  if (prefs.departure_weekday != null) parts.push(hindi ? `वापसी ${weekdays[prefs.departure_weekday]}` : `Returning ${weekdays[prefs.departure_weekday]}`)
  if (prefs.unavailable?.length) parts.push((hindi ? 'अनुपलब्ध ' : 'Unavailable ') + prefs.unavailable.join(', '))
  if (prefs.excluded_weekdays?.length) parts.push((hindi ? 'अनुपलब्ध ' : 'Unavailable ') + prefs.excluded_weekdays.map(day => weekdays[day]).join(', '))
  if (prefs.duration) parts.push(hindi ? `${prefs.duration} दिन की यात्रा` : `Prefer ${prefs.duration} days`)
  if (prefs.scope) parts.push(prefs.scope)
  return parts.join('. ')
}