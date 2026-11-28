import { useState, type Dispatch, type SetStateAction } from 'react';
import { Bot, CirclePlus, FileText, Paperclip, Send, ShieldCheck } from 'lucide-react';
import { type Api, type ChatResult, type Commerce, type Offer, type Profile, decisionLabel, encodeEnvelope, json } from './api';
import { Empty, ErrorNotice, Pill, errorText, shorten } from './ui';

type Common = { api: Api; profile: Profile };
type Turn = { prompt: string; result?: ChatResult; auditId?: string };
export type Session = { id: string; turns: Turn[]; closed?: boolean };
const freshSession = (): Session => ({ id: crypto.randomUUID(), turns: [] });

async function attachment(file: File) {
  if (file.size > 4 * 1024 * 1024) throw new Error('Attachments may contain up to 4 MiB.');
  const types = { pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp' };
  const mime = types[file.name.split('.').at(-1)?.toLowerCase() as keyof typeof types];
  if (!mime || (file.type && file.type !== mime)) throw new Error('Choose a PDF, PNG, JPEG, or WebP file.');
  return await new Promise<{ filename: string; mime_type: string; base64: string }>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Could not read the attachment.'));
    reader.onload = () => resolve({ filename: file.name, mime_type: mime, base64: String(reader.result).split(',')[1] });
    reader.readAsDataURL(file);
  });
}

export function Assistant({ api, profile, sessions, update }: Common & {
  sessions: Session[]; update: Dispatch<SetStateAction<Session[]>>;
}) {
  const [selected, select] = useState(sessions[0]?.id ?? '');
  const [message, setMessage] = useState('');
  const [file, setFile] = useState<File>();
  const [formKey, setFormKey] = useState(0);
  const [audit, setAudit] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const active = sessions.find(item => item.id === selected);
  async function send() {
    if ((!message.trim() && !file) || busy || active?.closed) return;
    const session = active ?? freshSession();
    setBusy(true); setError('');
    try {
      const anexo = file ? await attachment(file) : undefined;
      const response = await api<ChatResult>('/chat', { method: 'POST',
        headers: audit ? { 'X-Audit-Operation-Id': crypto.randomUUID() } : {},
        body: json({ session_id: session.id, mensagem: message, anexo }) });
      const turn = { prompt: message || 'Document submitted', result: response.data,
        auditId: response.headers.get('X-Audit-Event-Id') || undefined };
      const closed = response.headers.get('X-Conversation-Closed') === 'true';
      update(current => {
        const previous = current.find(item => item.id === session.id) ?? session;
        return [{ ...previous, closed, turns: [...previous.turns, turn] }, ...current.filter(item => item.id !== session.id)];
      });
      select(session.id); setMessage(''); setFile(undefined); setFormKey(key => key + 1);
    } catch (error) { setError(errorText(error)); } finally { setBusy(false); }
  }
  if (!profile.scopes.includes('chat:run')) return <Empty title="Assistant access required">Use a credential with chat:run.</Empty>;
  return <div className="assistant-grid">
    <section className="panel block sessions"><header><div><h2>Sessions</h2><p>Current browser session</p></div></header>
      <button className="secondary" disabled={busy} onClick={() => { select(''); setError(''); }}><CirclePlus size={16}/> New session</button>
      {sessions.map(session => <button className={`session-link ${selected === session.id ? 'selected' : ''}`} disabled={busy}
        key={session.id} onClick={() => { select(session.id); setError(''); }}>{session.turns[0]?.prompt.slice(0, 42) || shorten(session.id)}</button>)}
    </section>
    <section className="panel block chat"><header><div><h2>Reimbursement assistant</h2><p>Synthetic data workspace · replies follow the backend language</p></div><Pill tone="indigo">AI assisted</Pill></header>
      {!active?.turns.length && <Empty title="Start a reimbursement analysis">Use a synthetic membership reference or attach a supported synthetic document.</Empty>}
      <div className="messages" aria-live="polite">{active?.turns.map((turn, index) => <div key={index}>
        <div className="prompt">{turn.prompt}</div>
        {turn.result && <div className="answer"><Bot size={20}/><div><p>{turn.result.resposta}</p>
          {turn.result.decisao && <Pill tone="indigo">{decisionLabel(turn.result.decisao)}</Pill>}
          {!!turn.result.regras_aplicadas.length && <p>Policy references: {turn.result.regras_aplicadas.join(', ')}</p>}
          {!!turn.result.pendencias.length && <ul>{turn.result.pendencias.map(item => <li key={item}>{item}</li>)}</ul>}
          {turn.auditId && <p className="mono break">Audit event: {turn.auditId}</p>}
        </div></div>}
      </div>)}</div>
      {error && <ErrorNotice message={error}/>}
      {active?.closed ? <p role="status">Conversation closed. Choose New session to continue.</p> :
      <form className="composer" onSubmit={event => { event.preventDefault(); void send(); }}>
        <label>Message<textarea rows={3} maxLength={8000} value={message} onChange={event => setMessage(event.target.value)} placeholder="Ask about a synthetic claim…" /></label>
        <div className="actions composer-actions"><label className="file-label"><Paperclip size={16}/> Attach document
          <input key={formKey} aria-label="Attach document" type="file" accept=".pdf,.png,.jpeg,.jpg,.webp" onChange={event => setFile(event.target.files?.[0])}/></label>
          {file && <small className="break"><FileText size={14}/> {file.name}</small>}
          <button disabled={busy || (!message.trim() && !file)}>{busy ? 'Analyzing…' : 'Send message'} <Send size={15}/></button>
        </div>
        {profile.scopes.includes('audit:create') && <label className="checkbox"><input type="checkbox" checked={audit} onChange={event => setAudit(event.target.checked)}/> Record a decision audit</label>}
      </form>}
    </section>
  </div>;
}

export function AgentCommerce({ api, profile }: Common) {
  const [offer, setOffer] = useState<Offer>();
  const [operation, setOperation] = useState('');
  const [quote, setQuote] = useState('');
  const [output, setOutput] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const consumer = profile.scopes.includes('commerce:consume');
  const approver = profile.scopes.includes('commerce:approve');
  const quoteId = offer?.extensions['trustrefund-simulation'].quoteId;
  async function purchase(resume: boolean) {
    if (resume && !offer) return;
    setBusy(true); setError(''); setOutput('');
    const key = resume ? operation : crypto.randomUUID();
    const headers = new Headers({ 'Idempotency-Key': key });
    if (resume && offer) headers.set('Payment-Signature', encodeEnvelope({ x402Version: 2, resource: offer.resource,
      accepted: offer.accepts[0], payload: { simulationQuote: quoteId } }));
    try {
      const response = await api<Commerce | { detail: string }>('/commerce/v1/synthetic-verification',
        { method: 'POST', headers, body: json({ fixture: 'missing-total' }) }, [200, 402]);
      if (response.status === 402) {
        const challenge = response.headers.get('Payment-Required');
        if (!challenge) throw new Error('Simulation quote is missing.');
        setOffer(JSON.parse(atob(challenge)) as Offer); setOperation(key);
        setOutput((response.data as { detail: string }).detail);
      } else {
        const data = response.data as Commerce;
        const receipt = response.headers.get('Payment-Response');
        const simulated = receipt ? JSON.parse(atob(receipt)) as { transaction: string } : null;
        setOutput(`Simulated receipt ${simulated?.transaction ?? 'unavailable'}. Missing fields: ${data.missing_fields.join(', ') || 'none'}.`);
      }
    } catch (error) { setError(errorText(error)); } finally { setBusy(false); }
  }
  async function approve() {
    setBusy(true); setError('');
    try { await api(`/commerce/v1/simulation/quotes/${encodeURIComponent(quote)}/approve`, { method: 'PUT' });
      setOutput('Simulation quote approved.'); } catch (error) { setError(errorText(error)); } finally { setBusy(false); }
  }
  return <section className="panel block"><header><div><h2>Synthetic document verification</h2><p>Test the x402 challenge for a fixture missing a required total.</p></div><Pill tone="amber">Simulation only</Pill></header>
    {error && <ErrorNotice message={error}/>}
    {consumer && <div className="actions"><button disabled={busy} onClick={() => void purchase(false)}>Request test quote</button>
      <button className="secondary" disabled={!offer || busy} onClick={() => void purchase(true)}>Redeem approved quote</button></div>}
    {quoteId && <p className="mono break">Simulation quote: {quoteId}</p>}
    {approver && <form className="details" onSubmit={event => { event.preventDefault(); void approve(); }}>
      <label>Simulation quote ID<input value={quote} onChange={event => setQuote(event.target.value)} maxLength={36} required/></label>
      <button disabled={busy || quote.length !== 36}>Approve simulation</button></form>}
    {!consumer && !approver && <Empty title="Commerce scope required">Use the consumer or commerce approver credential to run the simulation.</Empty>}
    {output && <p role="status" className="break">{output}</p>}
  </section>;
}

export function Access({ profile }: { profile: Profile }) {
  return <section className="panel block"><header><div><h2>Current access</h2><p>Permissions assigned by the backend to this credential</p></div><ShieldCheck size={24}/></header>
    <dl className="facts"><dt>Organization</dt><dd>{profile.tenant}</dd><dt>Subject</dt><dd>{profile.subject}</dd></dl>
    <div className="actions">{profile.scopes.map(scope => <Pill key={scope}>{scope}</Pill>)}</div>
    <p>Credential issuance, rotation and revocation are managed by the authorized host operator.</p>
  </section>;
}
