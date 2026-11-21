import { readFileSync } from 'node:fs';
import type { Page, Route } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import {
  BEFORE_YOU_BUY_SESSION,
  CATALOG,
  CONVERSATION,
  DECLUTTERING_SESSION,
  DECLUTTERING_SESSIONS,
  DUPLICATES,
  PHOTO_FILES,
  RECOGNITION,
  TRIALS,
} from './sample-data';

type DuplicatesRequest = components['schemas']['DuplicatesRequest'];
type DuplicatesResponse = components['schemas']['DuplicatesResponse'];
type ErrorResponse = components['schemas']['ErrorResponse'];

const NOT_IN_SAMPLE: ErrorResponse = {
  error: { code: 'not_found', message: 'Not in the sample.', categories: null },
  usage: null,
};

const ITEM_PICTURE = /^\/api\/items\/([^/]+)\/(thumbnail|photo)$/;
const ITEM = /^\/api\/items\/([^/]+)$/;

/** The sample's answer to a request, or null for one that the sample does not know. */
const answer = (route: Route): Promise<void> | null => {
  const request = route.request();
  const { pathname } = new URL(request.url());
  const read = request.method() === 'GET';

  const picture = ITEM_PICTURE.exec(pathname);
  if (read && picture) {
    const file = PHOTO_FILES.get(picture[1]);
    return file
      ? route.fulfill({ contentType: 'image/jpeg', body: readFileSync(file) })
      : route.fulfill({ status: 404 });
  }
  if (read && pathname === '/api/items') return route.fulfill({ json: CATALOG });
  const item = ITEM.exec(pathname);
  if (read && item && item[1] !== 'duplicates') {
    const found = CATALOG.items.find(({ id }) => id === item[1]);
    return found ? route.fulfill({ json: found }) : null;
  }
  if (request.method() === 'POST' && pathname === '/api/items/duplicates') {
    const { items } = request.postDataJSON() as DuplicatesRequest;
    const response: DuplicatesResponse = {
      results: items.map(({ key, name }) => ({ key, candidates: DUPLICATES.get(name) ?? [] })),
    };
    return route.fulfill({ json: response });
  }
  if (request.method() === 'POST' && pathname === '/api/recognize') {
    return route.fulfill({ json: RECOGNITION });
  }
  if (read && pathname === '/api/assistant/messages') return route.fulfill({ json: CONVERSATION });
  if (read && pathname === '/api/decluttering/trials') return route.fulfill({ json: TRIALS });
  if (read && pathname === '/api/decluttering/sessions') {
    return route.fulfill({ json: DECLUTTERING_SESSIONS });
  }
  if (read && pathname === `/api/decluttering/sessions/${DECLUTTERING_SESSION.id}`) {
    return route.fulfill({ json: DECLUTTERING_SESSION });
  }
  if (read && pathname === `/api/before-you-buy/sessions/${BEFORE_YOU_BUY_SESSION.id}`) {
    return route.fulfill({ json: BEFORE_YOU_BUY_SESSION });
  }
  return null;
};

/**
 * Answer every API request with the sample, so that nothing reaches the dev server's proxy, and
 * collect the requests that the sample does not know, which the pictures must not depend on.
 */
export const mockSampleApi = async (page: Page): Promise<string[]> => {
  const unknown: string[] = [];
  await page.route(
    (url) => url.pathname.startsWith('/api/'),
    (route) => {
      const answered = answer(route);
      if (answered) return answered;
      const request = route.request();
      unknown.push(`${request.method()} ${new URL(request.url()).pathname}`);
      return route.fulfill({ status: 404, json: NOT_IN_SAMPLE });
    },
  );
  return unknown;
};
