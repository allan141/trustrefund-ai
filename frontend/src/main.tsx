import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { BadgeCheck, Blocks, Bot, ChevronDown, ChevronsUpDown, ClipboardList, Fingerprint, LayoutGrid, LogOut, Menu, Moon,
  Scale, Settings2, ShieldCheck, Sun, Users, WalletCards, X } from 'lucide-react';
import { client, type Profile } from './api';
import { acquireEntraAccessToken, beginEntraLogin, endEntraSession, entraMode, restoreEntraSession } from './entraAuth';
import { Access, AgentCommerce, Assistant, type Session } from './tools';
import { Approvals, AuditTrail, Claims, Identity, Overview } from './workspace';
import { ErrorNotice, Pill, errorText } from './ui';
import './styles.css';

const routes = [
  ['overview', 'Overview', 'Visão geral', LayoutGrid], ['assistant', 'AI Assistant', 'Assistente de IA', Bot],
  ['claims', 'Claims Management', 'Solicitações', ClipboardList], ['approvals', 'Approvals', 'Aprovações', Scale],
  ['audit', 'Audit Trail', 'Auditoria', Fingerprint], ['identity', 'Agent Identity', 'Identidade', BadgeCheck],
  ['commerce', 'Agent Commerce', 'Comércio', WalletCards], ['access', 'Users & Access', 'Usuários e acesso', Users],
  ['settings', 'Settings', 'Configurações', Settings2],
] as const;
const descriptions: Record<string, string> = {
  overview: 'Monitor reimbursement workflows and verification activity.',
  assistant: 'Analyze a synthetic claim with the reimbursement agent.',
  claims: 'Find and review the latest decisions recorded in your workspace.',
  approvals: 'Manage requests that require independent human review.',
  audit: 'Review commitments and verify their Testnet proof.',
  identity: 'Resolve the public identity behind TrustRefund AI.',
  commerce: 'Test a synthetic agent-to-agent verification purchase.',
  access: 'Review your organization and credential scopes.',
  settings: 'Manage local workspace preferences and permitted operations.',
};

function Brand() {
  return <div className="brand"><span className="brand-mark"><ShieldCheck size={24} strokeWidth={2.25}/></span>
    <div><strong>TrustRefund <span>AI</span></strong><small>Claims operations</small></div></div>;
}

function App() {
  const [session, signIn] = useState<{ token: string; profile: Profile }>();
  const [entry, setEntry] = useState('');
  const [loginError, setLoginError] = useState('');
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState('overview');
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [language, setLanguage] = useState<'en' | 'pt'>('en');
  const [mobile, setMobile] = useState(false);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [resetArmed, setResetArmed] = useState(false);
  const [status, setStatus] = useState('');
  const sessionAbort = useRef<AbortController>(undefined);
  const leave = useCallback(() => {
    sessionAbort.current?.abort();
    signIn(undefined); setSessions([]); setPage('overview'); setEntry(''); setMobile(false); setStatus(''); setResetArmed(false);
  }, []);
  const unauthorized = useCallback(() => { leave(); setLoginError('Your credential expired or was revoked. Sign in again.'); }, [leave]);
  const tokenProvider = useCallback(async () => entraMode ? acquireEntraAccessToken() : session?.token ?? '', [session?.token]);
  const api = useMemo(() => client(tokenProvider, unauthorized, sessionAbort.current?.signal),
    [tokenProvider, unauthorized]);
  useEffect(() => {
    if (!entraMode) return;
    let cancelled = false;
    void (async () => {
      setBusy(true);
      try {
        const token = await restoreEntraSession();
        if (!token || cancelled) return;
        const profile = (await client(token, () => undefined)<Profile>('/workspace/v1/me')).data;
        if (cancelled) return;
        sessionAbort.current = new AbortController();
        signIn({ token: '', profile });
      } catch (error) {
        if (!cancelled) setLoginError(errorText(error));
      } finally {
        if (!cancelled) setBusy(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);
  useEffect(() => {
    if (!mobile) return;
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') setMobile(false); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [mobile]);
  const labels = language === 'en' ? ['Workspace', 'Governance', 'Administration'] : ['Área de trabalho', 'Governança', 'Administração'];
  const title = routes.find(item => item[0] === page)?.[language === 'en' ? 1 : 2] ?? 'Overview';
  const navigate = (next: string) => { setPage(next); setMobile(false); };
  const toggleTheme = () => setTheme(value => value === 'light' ? 'dark' : 'light');

  async function login(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setLoginError('');
    try {
      if (entraMode) {
        await beginEntraLogin();
        return;
      }
      const token = entry.trim();
      const profile = (await client(token, () => undefined)<Profile>('/workspace/v1/me')).data;
      sessionAbort.current = new AbortController();
      signIn({ token, profile }); setEntry('');
    } catch (error) { setLoginError(errorText(error)); } finally { setBusy(false); }
  }

  async function reset() {
    setStatus(''); setBusy(true);
    try {
      await api('/reset', { method: 'POST' }); setSessions([]); setStatus('Organization checkpoints cleared.'); setResetArmed(false);
    } catch (error) { setStatus(errorText(error)); } finally { setBusy(false); }
  }

  if (!session) return <div className="login" data-theme={theme}>
    <div className="login-brand"><Brand/></div>
    <main className="login-box panel"><span className="metric-icon indigo"><ShieldCheck size={22}/></span>
      <h1>Sign in to TrustRefund AI</h1><p>{entraMode ? 'Continue with your organization account.' : 'Use the individual access credential issued for your organization.'}</p>
      <form onSubmit={event => void login(event)}>
        {!entraMode && <label>Access credential<input autoComplete="off" type="password" value={entry} onChange={event => setEntry(event.target.value)}
          required maxLength={128} placeholder="Enter your credential"/></label>}
        {loginError && <ErrorNotice message={loginError}/>}
        <button disabled={busy || (!entraMode && !entry.trim())}>{busy ? 'Signing in…' : entraMode ? 'Sign in with Microsoft' : 'Sign in'}</button>
      </form>
    </main>
  </div>;

  const profile = session.profile;
  let content;
  switch (page) {
    case 'assistant': content = <Assistant api={api} profile={profile} sessions={sessions} update={setSessions}/>; break;
    case 'claims': content = <Claims api={api} profile={profile}/>; break;
    case 'approvals': content = <Approvals api={api} profile={profile}/>; break;
    case 'audit': content = <AuditTrail api={api} profile={profile}/>; break;
    case 'identity': content = <Identity/>; break;
    case 'commerce': content = <AgentCommerce api={api} profile={profile}/>; break;
    case 'access': content = <Access profile={profile}/>; break;
    case 'settings': content = <section className="panel block"><header><div><h2>Workspace preferences</h2><p>Settings for this browser session</p></div></header>
      <label>Theme<select value={theme} onChange={event => setTheme(event.target.value === 'dark' ? 'dark' : 'light')}><option value="light">Light</option><option value="dark">Dark</option></select></label>
      <label>Navigation language<select value={language} onChange={event => setLanguage(event.target.value === 'pt' ? 'pt' : 'en')}><option value="en">English</option><option value="pt">Português</option></select></label>
      <p>Organization: <strong>{profile.tenant}</strong></p>
      {profile.scopes.includes('sessions:reset') && <div className="details"><h3>Reset conversation checkpoints</h3>
        <p>Clears this organization's active checkpoints in the backend process.</p>
        {!resetArmed ? <button className="secondary" onClick={() => setResetArmed(true)}>Review reset</button> : <div className="actions">
          <button disabled={busy} onClick={() => void reset()}>Confirm reset</button><button className="secondary" onClick={() => setResetArmed(false)}>Cancel</button></div>}
        {status && <p role="status">{status}</p>}</div>}
      </section>; break;
    default: content = <Overview api={api} profile={profile} navigate={navigate}/>;
  }

  return <div className="shell" data-theme={theme}>
    <a className="skip" href="#content">Skip to content</a>
    {mobile && <button className="scrim" aria-label="Close navigation overlay" onClick={() => setMobile(false)}/>}
    <aside className={`sidebar ${mobile ? 'open' : ''}`}>
      <Brand/>
      <div className="tenant"><span>{profile.tenant.slice(0, 2).toUpperCase()}</span><div><strong>{profile.tenant}</strong><small>Organization workspace</small></div><ChevronsUpDown size={15}/></div>
      <nav aria-label="Workspace navigation">{[[0, 3], [3, 7], [7, 9]].map(([start, end], index) =>
        <div className="nav-group" key={start}><span>{labels[index]}</span>{routes.slice(start, end).map(([id, en, pt, Icon]) =>
          <button key={id} aria-current={page === id ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={18}/>{language === 'en' ? en : pt}</button>)}</div>)}</nav>
      <div className="sidebar-foot"><span className="network-icon"><Blocks size={16}/></span><div><strong>Concordium Testnet</strong><small>Registry token 1532</small></div></div>
    </aside>
    <div className="stage">
      <header className="topbar"><div className="breadcrumb">
        <button className="icon-button mobile-toggle" aria-label={mobile ? 'Close navigation' : 'Open navigation'} aria-expanded={mobile} onClick={() => setMobile(!mobile)}>{mobile ? <X size={21}/> : <Menu size={21}/>}</button>
        <span>{labels[0]}</span><ChevronDown size={12} className="crumb-divider"/><strong>{title}</strong>
      </div><div className="toolbar"><Pill tone="indigo">Synthetic workspace</Pill><button className="icon-button" aria-label="Toggle color theme" onClick={toggleTheme}>{theme === 'light' ? <Moon size={19}/> : <Sun size={19}/>}</button>
        <div className="user-label"><span className="avatar">{profile.subject.slice(0, 2).toUpperCase()}</span><strong>{profile.subject}</strong></div>
        <button className="icon-button" aria-label="Sign out" onClick={() => {
          if (entraMode) void endEntraSession().catch(() => { leave(); });
          leave(); setLoginError('');
        }}><LogOut size={18}/></button>
      </div></header>
      <main id="content" className="content"><div className="page-heading"><div><h1>{title}</h1><p>{descriptions[page]}</p></div><span className="environment"><i/> Testnet environment</span></div>
        {content}<footer>TrustRefund AI <span>·</span> Synthetic operations workspace</footer>
      </main>
    </div>
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
