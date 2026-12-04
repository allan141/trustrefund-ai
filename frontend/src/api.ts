export type Profile = { tenant: string; subject: string; scopes: string[] };
export type Claim = { session_id: string; updated_at: string; decisao: string;
  categoria_documento: string | null; regras_aplicadas: string[] };
export type ChatResult = { resposta: string; decisao: string | null; regras_aplicadas: string[];
  categoria_documento: string | null; protocolo: string | null; pendencias: string[]; valor_reembolso_brl: string | null };
export type Approval = { id: string; payload_digest: string; expires: number };
export type Audit = { event_id: string; state: string; commitment: string; transaction_hash: string | null; timestamp: string };
export type Proof = Pick<Audit, 'state' | 'commitment' | 'transaction_hash'>;
export type Offer = { x402Version: number; resource: unknown; accepts: unknown[];
  extensions: { 'trustrefund-simulation': { quoteId: string; expiresAt: number } } };
export type Commerce = { mode: 'simulation'; valid: boolean; missing_fields: string[] };

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

export function client(token: string | (() => Promise<string>), onUnauthorized: () => void, sessionSignal?: AbortSignal) {
  return async function request<T>(path: string, options: RequestInit = {}, accepted = [200]) {
    const headers = new Headers(options.headers);
    const accessToken = typeof token === 'function' ? await token() : token;
    headers.set('Authorization', `Bearer ${accessToken}`);
    if (options.body) headers.set('Content-Type', 'application/json');
    let response: Response;
    const signal = sessionSignal && options.signal
      ? AbortSignal.any([sessionSignal, options.signal]) : sessionSignal ?? options.signal;
    try {
      response = await fetch('/api' + path, { ...options, signal, headers, cache: 'no-store', redirect: 'error' });
    } catch (error) {
      if (signal?.aborted) throw error;
      throw new ApiError(0, 'The workspace API is unreachable. Check the connection and retry.');
    }
    const payload = await response.json().catch(() => null);
    signal?.throwIfAborted();
    if (response.status === 401) onUnauthorized();
    if (!accepted.includes(response.status)) {
      throw new ApiError(response.status, response.status >= 500
        ? 'The backend is temporarily unavailable. Try again.'
        : typeof payload?.detail === 'string' ? payload.detail : `Request failed (${response.status}).`);
    }
    return { data: payload as T, headers: response.headers, status: response.status };
  };
}

export type Api = ReturnType<typeof client>;
export const json = (value: unknown) => JSON.stringify(value);
export const badge = 'https://agent-registry-mcp.concordium.com/v1/check-badge/JyP9YeEngjHhvMPUu2xn9?network=testnet';
export const card = 'https://trustrefund-identity.allancavalcante141.workers.dev/badge-v1/agent-card.json';
export const explorer = (hash: string) => `https://ccdexplorer.io/testnet/transaction/${encodeURIComponent(hash)}`;
export const auditTransaction = 'f851f5713f4d9855b09091d44119e54499d1c9ceffef45b752a8c5c66d81b73c';
export const decisionLabel = (value: string | null) => ({
  APROVADO: 'Approved', APROVADO_PARCIAL: 'Partially approved', NEGADO: 'Denied',
  PENDENTE_DOCUMENTO: 'Awaiting documents', ESCALADO_ANALISTA: 'Analyst review', FORA_DE_ESCOPO: 'Out of scope',
}[value ?? ''] ?? value ?? 'In progress');

export function encodeEnvelope(value: unknown): string {
  return btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(value))));
}
