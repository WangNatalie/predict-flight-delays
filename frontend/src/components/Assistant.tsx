"use client";

import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import type { Role } from '@/lib/types';
import { IconClose, IconSpark, IconUp } from './Icons';

interface Msg { from: 'me' | 'bot'; text: string; draft?: string | null; refused?: boolean; fallback?: string | null }

interface Props {
  role: Role;
  open: boolean;
  flightId: string | null;
  date: string;
  rightOffset: number;
  onToggle: () => void;
}

const INTRO: Record<Role, string> = {
  planner: "I answer questions about these delay scores. I can explain why a flight is flagged or what to do next. I can't change schedules or predict exact delay minutes.",
  gate: "I help you explain this flight to passengers. I can put the risk in plain words or draft an announcement. I can't rebook anyone or promise a departure time.",
};
const CHIPS: Record<Role, string[]> = {
  planner: ['Why is this flight flagged?', 'What should I do first?', 'Which flights should I handle first?'],
  gate: ['Explain the risk', 'Draft an announcement', 'What should I do first?'],
};

/** Floating "Ask assistant" button, back-to-top button and the chat pop-up. */
export default function Assistant({ role, open, flightId, date, rightOffset, onToggle }: Props) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [session] = useState(() => crypto.randomUUID());
  const body = useRef<HTMLDivElement>(null);
  const [ai, setAi] = useState<boolean | null>(null);

  useEffect(() => { setMsgs([]); }, [flightId, role]);
  useEffect(() => {
    if (open) api.health().then((h) => setAi(h.assistant.mode === 'ai')).catch(() => setAi(false));
  }, [open]);
  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight }); }, [msgs]);

  const send = async (message: string) => {
    if (!message.trim() || busy) return;
    setMsgs((m) => [...m, { from: 'me', text: message }]);
    setText('');
    setBusy(true);
    try {
      const r = await api.assistant({ role, message, flight_id: flightId, date, session_id: session });
      setMsgs((m) => [...m, { from: 'bot', text: r.reply, draft: r.draft, refused: r.refused, fallback: r.fallback_reason }]);
      if (r.source === 'ai') setAi(true);
      else if (r.fallback_reason) setAi(false);
    } catch (e) {
      setMsgs((m) => [...m, { from: 'bot', text: `Couldn't reach the assistant (${(e as Error).message}).`, refused: true }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {open && (
        <section className="chat" role="dialog" aria-label="Delay assistant" style={{ right: rightOffset }}>
          <div className="chat-head">
            <span className="avatar" style={{ width: 34, height: 34, background: '#E6E8FF' }} aria-hidden="true"><IconSpark size={16} color="#3B44B8" /></span>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="row" style={{ gap: 8 }}>
                <span className="strong">Delay assistant</span>
                {ai !== null && (
                  <span className="pill" title={ai ? 'Connected to the AI model' : 'AI model not connected; giving basic answers'}
                    style={{ background: ai ? 'var(--low-bg)' : '#EEF0F3', color: ai ? 'var(--low-fg)' : 'var(--muted)', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <i aria-hidden="true" style={{ width: 7, height: 7, borderRadius: 99, background: ai ? '#1F9D55' : '#9AA0AC' }} />
                    {ai ? 'AI on' : 'Basic mode'}
                  </span>
                )}
              </div>
              <div className="sub" style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{flightId ? `About ${flightId.split('-')[0].replace(/^([A-Z0-9]{2})/, '$1 ')}` : 'Open a flight to ask about it'}</div>
            </div>
            <button type="button" className="icon-btn ghost" style={{ width: 36, height: 36 }} onClick={onToggle} aria-label="Close assistant"><IconClose /></button>
          </div>
          <div className="chat-body" ref={body} aria-live="polite">
            <div style={{ background: '#F6F7F9', borderRadius: 12, padding: '10px 12px', color: 'var(--ink-2)' }}>
              <b style={{ display: 'block', color: 'var(--ink)', marginBottom: 2 }}>What I can help with</b>{INTRO[role]}
            </div>
            <div className="row wrap" style={{ gap: 6 }}>
              {CHIPS[role].map((c) => <button key={c} type="button" className="chat-chip" onClick={() => send(c)}>{c}</button>)}
            </div>
            {msgs.map((m, i) => m.from === 'me'
              ? <div key={i} className="bubble-me">{m.text}</div>
              : (
                <div key={i} className={`bubble-bot${m.refused ? ' refused' : ''}`}>
                  {m.refused && <b style={{ display: 'block', fontSize: 11, color: '#7A4D00', marginBottom: 2 }}>Outside what I can do</b>}
                  {m.text}
                  {m.draft && (
                    <div style={{ marginTop: 8, background: '#fff', border: '1px solid var(--line)', borderRadius: 10, padding: '8px 10px' }}>
                      <span className="sub" style={{ fontSize: 11, marginBottom: 2 }}>Announcement to read out</span>{m.draft}
                    </div>
                  )}
                  {m.fallback && <span className="sub" style={{ display: 'block', fontSize: 11, marginTop: 6 }}>Short answer: the AI assistant is not available right now.</span>}
                </div>
              ))}
            {busy && <div className="bubble-bot note">Thinking…</div>}
          </div>
          <form style={{ padding: '10px 12px 12px', borderTop: '1px solid var(--line-2)' }} onSubmit={(e) => { e.preventDefault(); send(text); }}>
            <div className="chat-input">
              <input type="text" aria-label="Message the assistant" placeholder={flightId ? 'Ask about this flight' : 'Ask about these flights'} value={text} onChange={(e) => setText(e.target.value)} />
              <button type="submit" className="send" aria-label="Send"><IconUp size={15} /></button>
            </div>
          </form>
        </section>
      )}
      <div className="float" style={{ right: rightOffset }}>
        <button type="button" className="round-btn" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} aria-label="Back to top of page" title="Back to top"><IconUp /></button>
        <button type="button" className="fab" onClick={onToggle} aria-expanded={open}><IconSpark />{open ? 'Close assistant' : 'Ask assistant'}</button>
      </div>
    </>
  );
}
