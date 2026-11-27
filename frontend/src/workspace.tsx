import { useCallback, useState } from 'react';
import { Activity, ArrowRight, BadgeCheck, Blocks, ClipboardList, FileCheck2, Fingerprint, Scale, ShieldCheck } from 'lucide-react';
import { type Api, type Approval, type Audit, type Claim, type Profile, auditTransaction, badge, card, decisionLabel, explorer, json } from './api';
import { Empty, ErrorNotice, External, Loading, Pill, errorText, formatDate, shorten, useLoad } from './ui';

type Common = { api: Api; profile: Profile };

function useWorkspace({ api, profile }: Common, refresh = 0) {
  const claims = useLoad(useCallback(async signal => (await api<Claim[]>('/workspace/v1/claims', { signal })).data, [api]),
    profile.scopes.includes('claims:read'), refresh);
  const audit = useLoad(useCallback(async signal => (await api<Audit[]>('/audit/v1/events', { signal })).data, [api]),
    profile.scopes.includes('audit:read'), refresh);
  const approvals = useLoad(useCallback(async signal => (await api<Approval[]>('/security/approvals', { signal })).data, [api]),
    profile.scopes.includes('protocol:approve'), refresh);
  return { claims, audit, approvals };
}

export function Overview({ api, profile, navigate }: Common & { navigate: (page: string) => void }) {
  const data = useWorkspace({ api, profile });
  const claims = data.claims.data;
  const permitted = (scope: string) => profile.scopes.includes(scope);
  const metrics = [
    { label: 'Recorded claims', value: claims?.length, access: permitted('claims:read'), icon: ClipboardList, color: 'indigo', note: 'Your latest claim snapshots' },
    { label: 'Approved decisions', value: claims?.filter(c => ['APROVADO', 'APROVADO_PARCIAL'].includes(c.decisao)).length,
      access: permitted('claims:read'), icon: FileCheck2, color: 'mint', note: 'Full and partial approvals' },
    { label: 'Pending approvals', value: data.approvals.data?.length, access: permitted('protocol:approve'), icon: Scale, color: 'amber', note: 'Requests you can review' },
    { label: 'Confirmed audits', value: data.audit.data?.filter(a => a.state === 'confirmed').length,
      access: permitted('audit:read'), icon: Fingerprint, color: 'blue', note: 'Latest organization events' },
  ];
  const outcomes = Object.entries((claims ?? []).reduce<Record<string, number>>((result, claim) => {
    result[claim.decisao] = (result[claim.decisao] ?? 0) + 1;
    return result;
  }, {}));
  return <>
    <div className="intro"><div className="intro-content"><div className="intro-label"><Activity size={14}/> Claims operations</div>
      <h2>Your reimbursement workspace</h2><p>Review requests, manage approvals, and follow the evidence behind every recorded decision.</p>
      {permitted('chat:run') && <button className="hero-button" onClick={() => navigate('assistant')}>Open AI Assistant <ArrowRight size={16}/></button>}
      </div><div className="intro-art" aria-hidden="true"><div className="orbit o1"/><div className="orbit o2"/><div className="orbit o3"/><ShieldCheck size={108} strokeWidth={1.05}/></div>
    </div>
    <div className="metrics">{metrics.map(({ label, value, access, icon: Icon, color, note }) =>
      <section className="metric panel" key={label}><div className={`metric-icon ${color}`}><Icon size={19}/></div>
      <span className="metric-label">{label}</span><strong>{value ?? '—'}</strong><small>{access ? note : 'Scope required'}</small></section>)}</div>
    {Object.values(data).map((result, index) => result.error && <ErrorNotice key={index} message={result.error}/>)}
    <div className="overview-grid">
      <section className="panel block"><header><div><h2>Decision breakdown</h2><p>Distribution across your recorded claim snapshots</p></div><div className="head-icon"><Activity size={19}/></div></header>
        {data.claims.loading ? <Loading/> : outcomes.length ? <div className="outcome-list">{outcomes.map(([code, count]) => <div key={code}>
          <div><span>{decisionLabel(code)}</span><strong>{count}</strong></div><div className="bar"><i style={{ width: `${count * 100 / (claims?.length || 1)}%` }}/></div>
        </div>)}</div> : <Empty title="No decision data">{permitted('claims:read') ? 'New decisions will appear after analysis.' : 'Claim access is required to view this breakdown.'}</Empty>}
      </section>
      <section className="panel block identity-mini"><header><div><h2>Verification network</h2><p>Public identity and audit evidence</p></div><div className="head-icon"><Blocks size={19}/></div></header>
        <div className="identity-tile"><span className="metric-icon mint"><BadgeCheck size={22}/></span><div><strong>TrustRefund AI</strong><small>Concordium · Token 1532</small></div><Pill tone="green">Testnet</Pill></div>
        <External href={badge}>Open official badge</External>
        <button className="link-button" onClick={() => navigate('identity')}>View agent identity <ArrowRight size={15}/></button>
      </section>
    </div>
  </>;
}

export function Claims({ api, profile }: Common) {
  const { claims } = useWorkspace({ api, profile });
  const [filter, setFilter] = useState('');
  const [selected, setSelected] = useState<Claim>();
  const rows = (claims.data ?? []).filter(row => [row.session_id, decisionLabel(row.decisao), row.categoria_documento]
    .some(value => value?.toLowerCase().includes(filter.trim().toLowerCase())));
  if (!profile.scopes.includes('claims:read')) return <Empty title="Claim access required">Use a credential with claims:read.</Empty>;
  return <section className="panel block"><header><div><h2>Claim register</h2><p>Latest decision and cited rules for each of your sessions</p></div>
    <input aria-label="Filter claims" value={filter} onChange={event => setFilter(event.target.value)} placeholder="Filter claims"/></header>
    {claims.loading && <Loading/>}{claims.error && <ErrorNotice message={claims.error}/>}
    {!claims.loading && !rows.length && !claims.error && <Empty title={filter ? 'No matching claims' : 'No recorded claims'}/>}
    {!!rows.length && <div className="table-wrap"><table><thead><tr><th>Session</th><th>Decision</th><th>Updated</th><th>Details</th></tr></thead><tbody>
      {rows.map(row => <tr key={row.session_id}><td className="mono">{shorten(row.session_id)}</td><td><Pill tone="indigo">{decisionLabel(row.decisao)}</Pill></td>
        <td>{formatDate(row.updated_at)}</td><td><button className="secondary" onClick={() => setSelected(row)}>Review</button></td></tr>)}</tbody></table></div>}
    {selected && <div className="details"><h3>Claim details</h3><p className="mono break">{selected.session_id}</p>
      <p>{selected.categoria_documento ?? 'No document category'}</p><p>Evidence: {selected.regras_aplicadas.join(', ') || 'No cited rules'}</p>
      <button className="secondary" onClick={() => setSelected(undefined)}>Close details</button></div>}
  </section>;
}

export function Approvals({ api, profile }: Common) {
  const [refresh, setRefresh] = useState(0);
  const { approvals } = useWorkspace({ api, profile }, refresh);
  const [choice, setChoice] = useState<{ item: Approval; action: 'approve' | 'reject' }>();
  const [digest, setDigest] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  async function review() {
    if (!choice || digest !== choice.item.payload_digest) return;
    setBusy(true); setError('');
    try {
      const path = `/security/approvals/${choice.item.id}` + (choice.action === 'reject' ? '/reject' : '');
      await api(path, { method: 'PUT', body: json({ payload_digest: digest }) });
      setMessage(choice.action === 'approve' ? 'Request approved.' : 'Request rejected.');
      setChoice(undefined); setRefresh(value => value + 1);
    } catch (error) { setError(errorText(error)); } finally { setBusy(false); }
  }
  if (!profile.scopes.includes('protocol:approve')) return <Empty title="Reviewer access required">Only a different analyst in the same organization can review a request.</Empty>;
  return <section className="panel block"><header><div><h2>Approval queue</h2><p>Review the exact fingerprint against the authorized facts before acting.</p></div>
    <button className="secondary" onClick={() => setRefresh(value => value + 1)}>Refresh</button></header>
    {approvals.loading && <Loading/>}{(approvals.error || error) && <ErrorNotice message={approvals.error || error}/>}
    {message && <p role="status">{message}</p>}
    {approvals.data?.length === 0 && <Empty title="No pending requests"/>}
    {approvals.data?.map(item => <div className="details" key={item.id}><div className="row"><strong className="mono">{shorten(item.id)}</strong><Pill tone="amber">Pending</Pill></div>
      <p>Expires {formatDate(item.expires * 1000)}</p><p className="mono break">{item.payload_digest}</p>
      <div className="actions">{(['approve', 'reject'] as const).map(action => <button key={action} className="secondary" onClick={() => {
        setChoice({ item, action }); setDigest(''); setMessage('');
      }}>{action === 'approve' ? 'Approve' : 'Reject'}</button>)}</div></div>)}
    {choice && <form className="details" onSubmit={event => { event.preventDefault(); void review(); }}><h3>Confirm {choice.action === 'approve' ? 'approval' : 'rejection'}</h3>
      <label>Reviewed fingerprint<input value={digest} onChange={event => setDigest(event.target.value)} required maxLength={64}/></label>
      <div className="actions"><button disabled={busy || digest !== choice.item.payload_digest}>Confirm {choice.action}</button>
        <button type="button" className="secondary" onClick={() => setChoice(undefined)}>Cancel</button></div></form>}
  </section>;
}

export function AuditTrail({ api, profile }: Common) {
  const [refresh, setRefresh] = useState(0);
  const { audit } = useWorkspace({ api, profile }, refresh);
  const [eventId, setEventId] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const canVerify = profile.scopes.includes('audit:verify');
  async function verify(id: string) {
    setBusy(true); setError(''); setMessage('');
    try {
      const { data } = await api<{ state: string }>(`/audit/v1/events/${encodeURIComponent(id)}/verify`, { method: 'POST' });
      setMessage(`Proof status: ${data.state.replaceAll('_', ' ')}`); setRefresh(i => i + 1);
    } catch (error) { setError(errorText(error)); } finally { setBusy(false); }
  }
  return <><section className="panel block"><header><div><h2>Audit records</h2><p>Latest organization events and cryptographic commitments</p></div>
    <button className="secondary" onClick={() => setRefresh(i => i + 1)}>Refresh</button></header>
    {audit.loading && <Loading/>}{(audit.error || error) && <ErrorNotice message={audit.error || error}/>}
    {message && <p role="status">{message}</p>}
    {!audit.loading && !audit.data?.length && !audit.error && <Empty title={profile.scopes.includes('audit:read') ? 'No audit records' : 'Audit read scope required'}/>}
    {audit.data?.map(item => <div className="details audit-row" key={item.event_id}>
      <div className="row"><strong className="mono">{shorten(item.event_id)}</strong><Pill tone={item.state === 'confirmed' ? 'green' : 'neutral'}>{item.state.replaceAll('_',' ')}</Pill></div>
      <p>{formatDate(item.timestamp)}</p><p className="mono break">{item.commitment}</p>
      <div className="actions">{item.transaction_hash && <External href={explorer(item.transaction_hash)}>View transaction</External>}
        {canVerify && <button className="secondary" disabled={busy} onClick={() => void verify(item.event_id)}>Verify integrity</button>}</div>
    </div>)}
    {canVerify && <form className="details" onSubmit={event => { event.preventDefault(); void verify(eventId); }}>
      <label>Event ID<input value={eventId} onChange={event => setEventId(event.target.value)} required maxLength={36}/></label>
      <button disabled={busy || eventId.length !== 36}>{busy ? 'Verifying…' : 'Verify event'}</button>
    </form>}
  </section><section className="panel block"><header><div><h2>Public Testnet proof</h2><p>Finalized synthetic RegisterData commitment from Phase 06</p></div></header>
    <External href={explorer(auditTransaction)}>Open transaction in CCDExplorer</External></section></>;
}

export function Identity() {
  return <section className="panel block"><header><div><h2>Concordium agent registration</h2><p>Public verification links on Testnet</p></div><Pill tone="green">Testnet</Pill></header>
    <div className="identity-tile"><span className="metric-icon mint"><BadgeCheck size={25}/></span><div><strong>TrustRefund AI</strong><small>Verified by Concordium · Token 1532</small></div></div>
    <dl className="facts"><dt>Registry</dt><dd>CIS-8004 · 12802,0</dd><dt>Owner</dt><dd className="mono break">3UicG1GAQtP4QVsY5ine35QtkjtUftom3JcsxoCTDB2T7kqawd</dd>
    <dt>Agent Card SHA-256</dt><dd className="mono break">720bb41f7f40cbe513394ea746668e756c259d588bd9bb1c73b0c545fb5c4212</dd></dl>
    <div className="actions"><External href={badge}>Official badge verifier</External><External href={card}>Public Agent Card</External>
      <External href={explorer('11db2d1fb5f67a3f209cb93b63215c68770dc633f17308adb302576f9b61764d')}>Registration transaction</External></div>
  </section>;
}
