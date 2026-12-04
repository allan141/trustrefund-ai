import {
  BrowserCacheLocation,
  InteractionRequiredAuthError,
  PublicClientApplication,
  type AuthenticationResult,
} from '@azure/msal-browser';

export const entraMode = import.meta.env.VITE_TRUSTREFUND_AUTH_MODE === 'entra';
const clientId = import.meta.env.VITE_ENTRA_CLIENT_ID ?? '';
const tenantId = import.meta.env.VITE_ENTRA_TENANT_ID ?? '';
const apiScope = import.meta.env.VITE_ENTRA_API_SCOPE ?? '';

if (entraMode && (!clientId || !tenantId || !apiScope)) {
  throw new Error('Microsoft Entra authentication is enabled but its public client configuration is incomplete.');
}

const application = entraMode ? new PublicClientApplication({
  auth: {
    clientId,
    authority: `https://login.microsoftonline.com/${tenantId}`,
    redirectUri: new URL('/redirect.html', window.location.origin).href,
  },
  cache: { cacheLocation: BrowserCacheLocation.SessionStorage },
}) : undefined;

let initialized: Promise<void> | undefined;

async function ready() {
  if (!application) throw new Error('Microsoft Entra authentication is disabled.');
  initialized ??= application.initialize().then(async () => {
    const response = await application.handleRedirectPromise();
    if (response?.account) application.setActiveAccount(response.account);
    if (!application.getActiveAccount() && application.getAllAccounts().length === 1) {
      application.setActiveAccount(application.getAllAccounts()[0]);
    }
  });
  await initialized;
}

function account() {
  const selected = application?.getActiveAccount();
  if (!selected) throw new Error('Select a Microsoft work account to continue.');
  return selected;
}

export async function beginEntraLogin(): Promise<void> {
  await ready();
  await application!.loginRedirect({ scopes: [apiScope] });
}

export async function restoreEntraSession(): Promise<string | undefined> {
  await ready();
  if (!application!.getActiveAccount()) return undefined;
  try {
    const result: AuthenticationResult = await application!.acquireTokenSilent({
      account: account(), scopes: [apiScope],
    });
    return result.accessToken;
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) {
      await application!.acquireTokenRedirect({ account: account(), scopes: [apiScope] });
      return undefined;
    }
    throw new Error('Microsoft Entra sign-in could not be restored.');
  }
}

export async function acquireEntraAccessToken(): Promise<string> {
  await ready();
  try {
    const result = await application!.acquireTokenSilent({ account: account(), scopes: [apiScope] });
    return result.accessToken;
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) {
      await application!.acquireTokenRedirect({ account: account(), scopes: [apiScope] });
      throw new Error('Microsoft Entra sign-in is required to continue.');
    }
    throw new Error('Microsoft Entra token renewal failed.');
  }
}

export async function endEntraSession(): Promise<void> {
  await ready();
  await application!.logoutRedirect({
    account: application!.getActiveAccount() ?? undefined,
    postLogoutRedirectUri: window.location.origin,
  });
}
