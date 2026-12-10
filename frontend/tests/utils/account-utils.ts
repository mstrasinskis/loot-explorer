import { randomBytes, randomUUID } from 'node:crypto';
import type { Page, Request } from '@playwright/test';

/** The cookie in which the server keeps a sign-in's secret, out of the page's reach. */
const SIGN_IN_COOKIE = 'loot_sign_in';

const THIRTY_DAYS = 30 * 24 * 60 * 60 * 1000;

/** A new sign-in's secret in the backend's format. Tests make their secrets at run time. */
export const makeSignInSecret = (): string => `loot_${randomBytes(16).toString('hex')}`;

/** The header with which a mocked sign-in sets its cookie, with the server's attributes. */
export const signInCookieHeader = (secret: string): Record<string, string> => ({
  'set-cookie': `${SIGN_IN_COOKIE}=${secret}; HttpOnly; SameSite=Lax; Path=/api; Max-Age=${THIRTY_DAYS / 1000}`,
});

/**
 * The secret in the sign-in's cookie that `request` carries, or null for none. WebKit's routes do
 * not see a request's Cookie header, so there it is the cookie that the browser holds for the
 * request's address, which it sends with it: `tests-built/` sees it reach the real server.
 */
export const sentSignIn = async (request: Request): Promise<string | null> => {
  const context = request.frame().page().context();
  if (context.browser()?.browserType().name() === 'webkit') {
    const held = await context.cookies(request.url());
    return held.find((cookie) => cookie.name === SIGN_IN_COOKIE)?.value ?? null;
  }
  const cookies = (await request.headerValue('cookie')) ?? '';
  const cookie = cookies.split('; ').find((part) => part.startsWith(`${SIGN_IN_COOKIE}=`));
  return cookie === undefined ? null : cookie.slice(SIGN_IN_COOKIE.length + 1);
};

/**
 * Sign this device in with `secret` as a sign-in leaves it: the server's cookie, and before every
 * page load the sign-in that the app stores, keeping what else the app stored, such as the theme.
 */
export const storeSignIn = async (page: Page, secret: string): Promise<void> => {
  await page.context().addCookies([
    {
      name: SIGN_IN_COOKIE,
      value: secret,
      domain: 'localhost',
      path: '/api',
      httpOnly: true,
      sameSite: 'Lax',
    },
  ]);
  const signIn = { id: randomUUID(), expiresAt: Date.now() + THIRTY_DAYS };
  await page.addInitScript((value) => {
    // What zustand's persist middleware stores for `useUserStore` in src/store.ts.
    const stored = JSON.parse(localStorage.getItem('user-storage') ?? 'null');
    localStorage.setItem(
      'user-storage',
      JSON.stringify({ state: { ...stored?.state, signIn: value }, version: 17 }),
    );
  }, signIn);
};
