import {useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {request, summary, type Plan, type Room, type Session} from './api'
import {locale, needsRepeat, recognition, say, speechError, type Language} from './voice'
import './style.css'

const invite = new URLSearchParams(location.search).get('join')?.toUpperCase() || ''
const saved = (() => { try { return JSON.parse(sessionStorage.getItem('chalo-session') || 'null') as Session|null } catch { return null } })()
const money = (value: number) => '₹' + new Intl.NumberFormat('en-IN').format(value)
const fmt = (value: string) => new Intl.DateTimeFormat('en-IN', {day:'numeric',month:'short',year:'numeric', timeZone:'UTC'}).format(new Date(value + 'T12:00:00Z'))
const example = 'Create a reunion trip for my college friends in December.'
type Mode = 'create'|'join'|'preferences'|'decision'
function MicIcon() { return <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-3 0h6"/></svg> }
function App() {
  const [session, setSession] = useState<Session|null>(saved && (!invite || saved.code === invite) ? saved : null)
  const [demo, setDemo] = useState<Session[]>(saved?.demo_members || [])
  const [room, setRoom] = useState<Room|null>(null)
  const [mode, setMode] = useState<Mode>(invite ? 'join' : 'create')
  const [code, setCode] = useState(invite)
  const [name, setName] = useState('')
  const [language, setLanguage] = useState<Language>('en-IN')
  const [reunion, setReunion] = useState(false)
  const [large, setLarge] = useState(false)
  const [contrast, setContrast] = useState(false)
  const [slow, setSlow] = useState(false)
  const [text, setText] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [tab, setTab] = useState<'group'|'personal'>('group')
  const active = useRef<InstanceType<NonNullable<ReturnType<typeof recognition>>>|null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const sessionKey = session?.token
  function openSession(value: Session, sample = demo) {
    sessionStorage.setItem('chalo-session', JSON.stringify({...value, demo_members:sample}))
    setRoom(null); setSession(value); setMode('preferences'); setText(''); setStatus('')
  }
  function read(textToSpeak: string) {
    if (textToSpeak && !say(textToSpeak, language, slow || room?.mode === 'reunion', setSpeaking)) {
      setStatus('Speech playback is unavailable. Read the summary on screen.')
    }
  }
  useEffect(() => {
    if (!session) return
    let alive = true
    let latest = -1
    const refresh = () => request<Room>('/rooms/' + session.code, session).then(data => {
      if (alive && data.version >= latest) {
        if (latest === -1) setLanguage(data.me.language)
        latest = data.version
        setRoom(data)
      }
    }).catch(error => { if (alive) setStatus(error.message) })
    void refresh()
    const ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/api/rooms/' + session.code + '/live')
    ws.onopen = () => ws.send(session.token)
    ws.onmessage = () => void refresh()
    const polling = window.setInterval(() => { if (ws.readyState !== WebSocket.OPEN) void refresh() }, 2500)
    return () => { alive = false; ws.close(); window.clearInterval(polling) }
  }, [sessionKey])

  async function run(callback: () => Promise<void>) {
    setBusy(true); setStatus('')
    try { await callback() }
    catch (error) { setStatus(error instanceof Error ? error.message : 'Something went wrong.') }
    finally { setBusy(false) }
  }
  async function refresh(current: Session) {
    const updated = await request<Room>('/rooms/' + current.code, current)
    setRoom(existing => existing && existing.me.id === updated.me.id && existing.version > updated.version ? existing : updated)
    return updated
  }
  function create(transcript: string, sample = false) {
    void run(async () => {
      const result = await request<Session>('/rooms', undefined, {speech:transcript, name:name || 'Trip creator', language, reunion, demo:sample})
      const people = result.demo_members || []
      setDemo(people); openSession(result, people)
    })
  }
  function submit(transcript: string) {
    if (!transcript.trim() || busy) return
    if (!session) { create(transcript); return }
    void run(async () => {
      const result = await request<{question?:string;message?:string}>('/rooms/' + session.code + '/' + (mode === 'decision' ? 'decision' : 'preferences'), session, {text:transcript, ...(mode === 'decision' ? {revision:room?.revision} : {})})
      const updated = await refresh(session)
      const detail = summary(updated.me.draft || updated.me.prefs, language)
      const prompt = result.question || result.message || (language === 'en-IN' ? 'Is this correct? Say confirm or tell me what to change.' : 'क्या यह सही है? सही है बोलें या बदलाव बताएं।')
      setStatus(prompt)
      read(mode === 'preferences' && detail && !result.message ? detail + '. ' + prompt : prompt)
    })
  }
  function mic() {
    if (active.current) { active.current.stop(); return }
    const BrowserSpeech = recognition()
    if (!BrowserSpeech || !window.isSecureContext) {
      setStatus('Speech recognition needs a supported browser on localhost or HTTPS. Use the editable transcript here.')
      input.current?.focus(); return
    }
    if ('speechSynthesis' in window) speechSynthesis.cancel()
    setSpeaking(false)
    const instance = new BrowserSpeech()
    instance.lang = locale(language); instance.continuous = false; instance.interimResults = true; instance.maxAlternatives = 2
    instance.onresult = event => {
      const results = Array.from(event.results)
      const transcript = results.map(result => result[0].transcript).join(' ').trim()
      setText(transcript)
      const last = results.at(-1)
      if (!last?.isFinal || !transcript) return
      if (needsRepeat(last[0].confidence)) {
        const alternative = last[1]?.transcript
        const unclear = alternative && /\d/.test(transcript + alternative)
          ? 'I heard “' + transcript + '” or “' + alternative + '”. Please repeat the unclear amount or date.'
          : 'Please repeat the unclear part or edit the transcript before sending.'
        setStatus(unclear); read(unclear)
      } else submit(transcript)
    }
    instance.onerror = event => setStatus(speechError(event.error))
    instance.onend = () => { active.current = null; setListening(false) }
    try { instance.start(); active.current = instance; setStatus(''); setListening(true) }
    catch { setStatus('The microphone could not start. Use the editable transcript.'); input.current?.focus() }
  }
  function join(event: React.FormEvent) {
    event.preventDefault()
    void run(async () => {
      const result = await request<Session>('/rooms/' + encodeURIComponent(code.trim().toUpperCase()) + '/join', undefined, {name,language})
      setDemo([]); openSession(result, [])
    })
  }
  const link = room ? location.origin + '/?join=' + room.code : ''
  const approved = room?.members.filter(m => m.approval === 'Approved').length || 0
  const detail = room ? summary(room.me.draft || room.me.prefs, language) : ''
  const plan = room?.plan
  const currentMode = session && mode !== 'decision' ? 'preferences' : mode
  const micPanel = <div className="voice">
    <button className={'mic ' + (listening ? 'listening' : '')} aria-label={listening ? 'Stop listening' : 'Start microphone'} onClick={mic} disabled={busy}><MicIcon/></button>
    <strong>{listening ? 'Listening…' : speaking ? 'Speaking…' : 'Tap to speak'}</strong>
    <p>{currentMode === 'create' ? '“' + example + '”' : currentMode === 'decision' ? '“I approve” or say what you would like to change.' : 'Say your city, dates, budget and anything the group should know.'}</p>
    {!recognition() && <p>Voice recognition is unavailable in this browser. Use the transcript below.</p>}
    <label htmlFor="transcript">Editable transcript</label>
    <textarea id="transcript" ref={input} value={text} onChange={event => setText(event.target.value)} placeholder="Speak or type here" maxLength={session ? 1500 : 500}/>
    <button className="secondary" disabled={busy || !text.trim()} onClick={() => submit(text)}>{session ? 'Send transcript' : 'Create trip from transcript'}</button>
  </div>
  return <div className={['app',large?'large':'',contrast?'contrast':''].join(' ')}>
    <header><a className="brand" href="/" onClick={event => {event.preventDefault(); if (session) {active.current?.abort(); setSession(null);setRoom(null);setDemo([]);setText('');setStatus('');sessionStorage.removeItem('chalo-session');history.replaceState({},'', '/')}setMode('create')}}><span>◈</span> ChaloSaath</a>
      <div className="tools"><label className="sr-only" htmlFor="language">Speech language</label><select id="language" value={language} onChange={event=>setLanguage(event.target.value as Language)}><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option><option value="hinglish">Hinglish</option></select>
      <button aria-pressed={large} onClick={()=>setLarge(!large)}>Large text</button><button aria-pressed={contrast} onClick={()=>setContrast(!contrast)}>High contrast</button><button aria-pressed={slow} onClick={()=>setSlow(!slow)}>Slow voice</button></div>
    </header>
    <main>
    <div role="status" aria-live="polite" className={status ? 'notice' : 'sr-only'}>{status}</div>
    {!session && <section className="home">
      <div className="hero"><p className="eyebrow">VOICE-FIRST GROUP TRAVEL</p><h1>Different preferences.<br/><em>One shared journey.</em></h1>
        <p>Speak your plans in Hindi, English or Hinglish. Find dates and destinations that work for the whole group.</p>
        <div className="actions"><button className="primary" aria-pressed={mode==='create'} onClick={()=>{setMode('create');setStatus('')}}>Create trip</button><button className="secondary" aria-pressed={mode==='join'} onClick={()=>{setMode('join');setStatus('')}}>Join trip</button><button className="link-button" disabled={busy} onClick={()=>create('College Friends Reunion',true)}>Try six-member demo</button></div>
      </div>
      <div className="panel home-panel">{mode==='join' ? <form onSubmit={join}><h2>Join a room</h2><label htmlFor="room-code">Room code</label><input id="room-code" value={code} onChange={e=>setCode(e.target.value)} required maxLength={6}/><label htmlFor="join-name">Your name</label><input id="join-name" value={name} onChange={e=>setName(e.target.value)} maxLength={60} required/><button className="primary" disabled={busy}>Join room</button></form> : <><label className="check"><input type="checkbox" checked={reunion} onChange={e=>setReunion(e.target.checked)}/>Plan a relaxed reunion</label>{micPanel}</>}</div>
    </section>}
    {session && !room && <p>Loading trip room…</p>}
    {room && session && <>
      <section className="room-head"><div><p className="eyebrow">{room.mode==='reunion'?'REUNION':'GROUP TRIP'}{room.month ? ' / ' + room.month : ''}</p><h1>{room.title}</h1><p>Room <strong>{room.code}</strong> · {room.members.length}{room.target_size ? ' / ' + room.target_size : ''} travellers</p></div>
        <div className="actions"><button className="secondary" onClick={()=>void run(async()=>{await navigator.clipboard.writeText(link);setStatus('Invitation copied.')})}>Copy invitation</button><a className="secondary" href={'https://wa.me/?text=' + encodeURIComponent('Join our ChaloSaath trip: ' + link)} target="_blank" rel="noreferrer">Share on WhatsApp</a></div></section>
      {demo.length>0 && <label className="demo">Demo traveller <select value={session.id} onChange={event=>{const next=demo.find(x=>x.id===event.target.value);if(next)openSession(next)}}>{demo.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label>}
      <div className="room-grid">
        <section className="panel" id="traveller-voice"><h2>{currentMode==='decision'?'Your decision':'Your preferences'}</h2><p>Participating as <strong>{room.me.name}</strong></p>
          {plan && <div className="actions"><button className="secondary" aria-pressed={currentMode==='preferences'} onClick={()=>{setMode('preferences');setText('')}}>Update preferences</button><button className="secondary" aria-pressed={currentMode==='decision'} onClick={()=>{setMode('decision');setText('')}}>Approve or request changes</button></div>}
          {micPanel}
          {currentMode === 'decision' && room.me.change && <p>Your change request: {room.me.change}</p>}
          {detail && <div className="summary"><h3>{room.me.draft ? 'Review before confirming' : 'Your saved preferences'}</h3><p>{detail}</p><p>Your maximum budget is visible only to you.</p><button className="secondary" onClick={()=>read(detail)}>Repeat summary</button></div>}
        </section>
        <section className="panel"><h2>Travellers</h2><ul className="members">{room.members.map(m=><li key={m.id}><span className="avatar">{m.name.slice(0,1).toUpperCase()}</span><div><strong>{m.name}</strong><p>{m.confirmed?'Preferences confirmed':'Collecting preferences'}{plan?' · '+m.approval:''}</p>{[m.preferences.categories,m.preferences.activities,m.preferences.access].flat().filter(Boolean).join(', ')}</div></li>)}</ul></section>
      </div>
      {room.notice && <p className="notice">{room.notice}</p>}
      <section className="proposals"><h2>Ranked proposals</h2>
      {room.conflicts.length>0 && <div className="notice"><strong>{room.proposals.length?'What ruled out other options':'Planning conflicts'}</strong><ul>{room.conflicts.map(item=><li key={item}>{item}</li>)}</ul>{room.question && <p>{room.question}</p>}</div>}
      <div className="proposal-grid">{room.proposals.map(p=><article className="panel offer" key={p.destination.id}><p className="eyebrow">{p.destination.region}</p><h3>{p.destination.name}</h3><p>{fmt(p.start)} – {fmt(p.end)}</p><strong className="score">{p.score}% group fit</strong><p>Average {p.average}% · Lowest {p.minimum}%</p><p>{p.reason}</p><p>{p.compromises.join(' ')}</p><p>Group estimate {money(p.total)}</p><div className="actions"><button className="primary" disabled={busy} onClick={()=>void run(async()=>{await request('/rooms/'+room.code+'/plan',session,{destination:p.destination.id,version:room.version});const updated=await refresh(session);setMode('decision');setText('');if(updated.plan) read(personalNarration(updated.plan,language))})}>Select itinerary</button><button className="secondary" onClick={()=>read(p.reason)}>Hear why</button></div></article>)}</div></section>
      {plan && <section className="panel itinerary"><div className="room-head"><div><p className="eyebrow">{room.final?'FINALIZED':'AWAITING APPROVAL'}</p><h2>{plan.destination.name} itinerary</h2><p>Revision {room.revision} · {approved} of {room.members.length} members approved</p></div><button className="secondary" onClick={()=>read(tab==='group'?groupNarration(plan,language):personalNarration(plan,language))}>Hear {tab==='group'?'group':'personal'} plan</button></div>
        <div className="actions"><button className="secondary" aria-pressed={tab==='group'} onClick={()=>setTab('group')}>Group plan</button><button className="secondary" aria-pressed={tab==='personal'} onClick={()=>setTab('personal')}>My plan</button></div>
        <p className="notice">Illustrative estimates and simulated availability. Check providers before making reservations.</p>
        {tab==='group'?<><p><strong>{money(plan.total)}</strong> estimated for the group · {plan.destination.pace}. {plan.destination.season}.</p><ol className="timeline">{plan.timeline.map(day=><li key={day.date}><h3>{fmt(day.date)}</h3><p>{day.morning} · {day.options.join(' or ')}</p><p>{day.meal} · {day.meeting}</p></li>)}</ol><ul className="fits">{room.members.map(m=><li key={m.id}>{m.name} <meter min="0" max="100" value={plan.scores[m.id] || 0}/> {plan.scores[m.id]}%</li>)}</ul></>:<><p>{plan.mine.city} · {plan.mine.transport} · {plan.mine.stay}</p><p>Arrive {fmt(plan.mine.arrival)} · Return {fmt(plan.mine.departure)}</p><p>Parallel activity: {plan.mine.activity}. {[...plan.mine.access,...plan.mine.diet].join(', ')}</p><dl className="budget">{Object.entries(plan.mine.costs).map(([key,value])=><div key={key}><dt>{key}</dt><dd>{money(value)}</dd></div>)}<div><dt>Estimated total</dt><dd>{money(plan.mine.total)}</dd></div></dl></>}
        <div className="actions"><a className="primary" href="#traveller-voice" onClick={()=>{setMode('decision');setText('');read(personalNarration(plan,language))}}>Give your decision by voice</a></div><details><summary>Booking checklist</summary><ul><li>Verify fares and timings with <a href="https://www.irctc.co.in/" target="_blank" rel="noreferrer">IRCTC</a> or your transport provider.</li><li>Ask the hotel to confirm room type, accessibility and meal requirements.</li><li>Confirm activity openings, transfer details and cancellation policies.</li></ul></details>
      </section>}
    </>}
    </main><footer>ChaloSaath · Everyday access for all</footer>
  </div>
}
function groupNarration(p: Plan, language: Language) {
  return language === 'en-IN' ? `${p.destination.name}, ${p.start} through ${p.end}. Everyone meets on ${p.common_day}. The estimated group cost is ${p.total} rupees.` : `${p.destination.name} की यात्रा ${p.start} से ${p.end} तक है। सब ${p.common_day} को मिलेंगे। समूह का अनुमानित खर्च ${p.total} रुपये है।`
}
function personalNarration(p: Plan, language: Language) {
  return language === 'en-IN' ? `Travel from ${p.mine.city}. Arrive ${p.mine.arrival}, return ${p.mine.departure}. Your estimated cost is ${p.mine.total} rupees. Do you approve this plan?` : `${p.mine.city} से यात्रा। आगमन ${p.mine.arrival}, वापसी ${p.mine.departure}। आपका अनुमानित खर्च ${p.mine.total} रुपये है। क्या आपको यह योजना मंजूर है?`
}
createRoot(document.getElementById('root')!).render(<App/>)
