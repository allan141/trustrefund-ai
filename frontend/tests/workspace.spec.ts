import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';

const directory = '../frontend-local';
const credentials = () => JSON.parse(readFileSync(`${directory}/e2e-credentials.json`, 'utf8')) as Record<string, string>;
async function login(page: Page, subject: string) {
  await page.goto('/');
  await page.getByLabel('Access credential').fill(credentials()[subject]);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible();
}
async function open(page: Page, name: string) {
  await page.getByRole('navigation').getByRole('button', { name, exact: true }).click();
}

test('authentication and session lifecycle', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Access credential').fill('invalid-credential');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Valid credentials required', { timeout: 15_000 });
  await login(page, 'operator');
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0]);
  await page.reload();
  await expect(page.getByLabel('Access credential')).toBeVisible();
});

test('claims, independent approval and organization isolation', async ({ page, browser }) => {
  await login(page, 'operator');
  await open(page, 'AI Assistant');
  await page.getByLabel('Message', { exact: true }).fill('Analyze a synthetic consultation.');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByText('Synthetic fixture: eligibility check completed.')).toBeVisible();
  await open(page, 'Claims Management');
  await page.getByRole('button', { name: 'Review', exact: true }).first().click();
  await expect(page.getByText('Evidence: ART-43')).toBeVisible();
  await open(page, 'AI Assistant');
  await page.getByRole('button', { name: 'New session' }).click();
  await page.getByLabel('Message', { exact: true }).fill('Request independent review.');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByText('Synthetic fixture: independent review required.')).toBeVisible();
  await open(page, 'Approvals');
  await expect(page.getByText('Reviewer access required')).toBeVisible();
  const analyst = await browser.newPage();
  await login(analyst, 'analyst');
  await open(analyst, 'Approvals');
  await analyst.getByRole('button', { name: 'Approve', exact: true }).first().click();
  await expect(analyst.getByRole('button', { name: 'Confirm approve' })).toBeDisabled();
  await analyst.getByLabel('Reviewed fingerprint').fill('a'.repeat(64));
  await analyst.getByRole('button', { name: 'Confirm approve' }).click();
  await expect(analyst.getByText('Request approved.')).toBeVisible();
  await analyst.close();
  const outsider = await browser.newPage();
  await login(outsider, 'outsider');
  await open(outsider, 'Claims Management');
  await expect(outsider.getByText('No recorded claims')).toBeVisible();
  await outsider.close();
});

test('desktop and mobile layout, dark mode, identity and retry', async ({ page, browser }) => {
  mkdirSync(directory, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await login(page, 'operator');
  await expect(page.getByRole('heading', { name: 'Decision breakdown' })).toBeVisible();
  await expect(page.getByText('Loading workspace data…')).toHaveCount(0);
  await page.screenshot({ path: `${directory}/overview-desktop.png`, fullPage: true });
  await open(page, 'Agent Identity');
  await expect(page.getByRole('link', { name: 'Official badge verifier' })).toHaveAttribute('href', /network=testnet/);
  await page.getByRole('button', { name: 'Toggle color theme' }).click();
  await expect(page.locator('.shell')).toHaveAttribute('data-theme', 'dark');
  await page.screenshot({ path: `${directory}/identity-dark.png`, fullPage: true });
  await open(page, 'AI Assistant');
  await page.route('**/api/chat', route => route.abort(), { times: 1 });
  await page.getByLabel('Message', { exact: true }).fill('Synthetic retry check.');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByRole('alert')).toContainText('unreachable');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByText('Synthetic fixture: eligibility check completed.')).toBeVisible();
  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await login(mobile, 'operator');
  await expect(mobile.getByText('Loading workspace data…')).toHaveCount(0);
  await mobile.screenshot({ path: `${directory}/overview-mobile.png`, fullPage: true });
  await mobile.getByRole('button', { name: 'Open navigation' }).click();
  await open(mobile, 'Audit Trail');
  await expect(mobile.getByRole('link', { name: 'Open transaction in CCDExplorer' })).toBeVisible();
  expect(await mobile.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await mobile.close();
});

test('separate commerce reviewer releases only a simulated receipt', async ({ page, browser }) => {
  await login(page, 'consumer');
  await open(page, 'Agent Commerce');
  await page.getByRole('button', { name: 'Request test quote' }).click();
  const quote = page.getByText(/^Simulation quote: /);
  await expect(quote).toBeVisible();
  const id = (await quote.textContent())?.replace('Simulation quote: ', '') ?? '';
  const reviewer = await browser.newPage();
  await login(reviewer, 'reviewer');
  await open(reviewer, 'Agent Commerce');
  await reviewer.getByLabel('Simulation quote ID').fill(id);
  await reviewer.getByRole('button', { name: 'Approve simulation' }).click();
  await expect(reviewer.getByText('Simulation quote approved.')).toBeVisible();
  await page.getByRole('button', { name: 'Redeem approved quote' }).click();
  await expect(page.getByText(/^Simulated receipt sim:/)).toContainText('Missing fields: total.');
  await reviewer.close();
});
