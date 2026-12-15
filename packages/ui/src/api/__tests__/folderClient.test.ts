/**
 * The API client's folder listing.
 *
 * The dashboard reaches the daemon through `useApiClient(): ApiClient`, so
 * the method has to be on the interface, on the real client and on the mock
 * that Storybook uses. The request is a POST: the daemon's Origin check only
 * covers writes, and a path in a query string would land in its access log.
 */
import { describe, it, expect, vi } from 'vitest';
import { PrepApiClient } from '../client';
import { MockApiClient } from '../mock';

const LISTING = {
  path: '/work',
  parent: '/',
  crumbs: [
    { name: '/', path: '/' },
    { name: 'work', path: '/work' },
  ],
  entries: [{ name: 'repo', path: '/work/repo', is_repo: true }],
  truncated: false,
  places: [{ label: 'Home', path: '/home/dev' }],
};

function clientAnswering(data: unknown) {
  const fetchImpl = vi.fn(async () =>
    new Response(JSON.stringify({ success: true, data, error: null }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    }),
  );
  const client = new PrepApiClient({
    baseUrl: 'http://127.0.0.1:8400',
    fetchImpl: fetchImpl as unknown as typeof fetch,
  });
  return { client, fetchImpl };
}

function sent(fetchImpl: ReturnType<typeof vi.fn>) {
  const [url, init] = fetchImpl.mock.calls[0] as [string, RequestInit];
  return { url, method: init.method, body: JSON.parse(String(init.body)) };
}

describe('listFolders', () => {
  it('posts the path in the body, not in the URL', async () => {
    const { client, fetchImpl } = clientAnswering(LISTING);
    const listing = await client.listFolders('/work');
    expect(listing).toEqual(LISTING);
    expect(sent(fetchImpl)).toEqual({
      url: 'http://127.0.0.1:8400/folders/list',
      method: 'POST',
      body: { path: '/work', show_hidden: false },
    });
  });

  it('asks for the home folder when given no path', async () => {
    const { client, fetchImpl } = clientAnswering(LISTING);
    await client.listFolders();
    expect(sent(fetchImpl).body).toEqual({ path: null, show_hidden: false });
  });

  it('asks for hidden folders on request', async () => {
    const { client, fetchImpl } = clientAnswering(LISTING);
    await client.listFolders('/work', { showHidden: true });
    expect(sent(fetchImpl).body).toEqual({ path: '/work', show_hidden: true });
  });

  it('is answered by the mock client, which walks into the folders it lists', async () => {
    const mock = new MockApiClient();
    const home = await mock.listFolders();
    expect(home.entries.length).toBeGreaterThan(0);
    const child = await mock.listFolders(home.entries[0].path);
    expect(child.path).toBe(home.entries[0].path);
    expect(child.parent).toBe(home.path);
  });
});

describe('pickFolder', () => {
  it('posts to /folders/pick and returns the chosen native OS path', async () => {
    const picked = { supported: true, cancelled: false, path: '/Volumes/4TB-BAD/repo' };
    const { client, fetchImpl } = clientAnswering(picked);
    const res = await client.pickFolder({ initialPath: '/Volumes/4TB-BAD', directory: true });
    expect(res).toEqual(picked);
    expect(sent(fetchImpl)).toEqual({
      url: 'http://127.0.0.1:8400/folders/pick',
      method: 'POST',
      body: {
        initial_path: '/Volumes/4TB-BAD',
        directory: true,
        prompt: null,
      },
    });
  });

  it('defaults to directory=true and null initial_path', async () => {
    const { client, fetchImpl } = clientAnswering({ supported: true, cancelled: true, path: null });
    await client.pickFolder();
    expect(sent(fetchImpl).body).toEqual({
      initial_path: null,
      directory: true,
      prompt: null,
    });
  });

  it('is answered by MockApiClient with supported=false for headless fallback', async () => {
    const mock = new MockApiClient();
    expect(await mock.pickFolder()).toEqual({
      supported: false,
      cancelled: false,
      path: null,
    });
  });
});
