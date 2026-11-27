import { useEffect, useState, type ReactNode } from 'react';
import { ArrowUpRight, CircleAlert, Inbox, LoaderCircle } from 'lucide-react';

export type Load<T> = { data?: T; error?: string; loading: boolean };
export const errorText = (value: unknown) => value instanceof Error ? value.message : 'Unexpected error.';
export const formatDate = (value: string | number) => new Intl.DateTimeFormat('en', {
  dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(value));
export const shorten = (value: string) => value.length > 22 ? value.slice(0, 12) + '…' + value.slice(-8) : value;

export function useLoad<T>(load: (signal: AbortSignal) => Promise<T>, enabled: boolean, refresh = 0): Load<T> {
  const [state, setState] = useState<Load<T>>({ loading: enabled });
  useEffect(() => {
    if (!enabled) return;
    const abort = new AbortController();
    void load(abort.signal).then(data => {
      if (!abort.signal.aborted) setState({ data, loading: false });
    }, error => {
      if (!abort.signal.aborted) setState({ error: errorText(error), loading: false });
    });
    return () => abort.abort();
  }, [enabled, load, refresh]);
  return state;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><span className="empty-icon"><Inbox size={22}/></span><strong>{title}</strong>{children && <p>{children}</p>}</div>;
}
export function ErrorNotice({ message }: { message: string }) {
  return <div className="notice" role="alert"><CircleAlert size={17}/><span>{message}</span></div>;
}
export function Loading() { return <div className="loading" role="status"><LoaderCircle size={18}/> Loading workspace data…</div>; }
export function External({ href, children }: { href: string; children: ReactNode }) {
  return <a href={href} target="_blank" rel="noreferrer" className="external">{children}<ArrowUpRight size={15}/></a>;
}
export function Pill({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'green' | 'indigo' | 'amber' }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}
