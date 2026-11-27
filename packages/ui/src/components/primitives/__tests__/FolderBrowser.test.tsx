/**
 * FolderBrowser: picking a folder from a list the daemon supplies.
 *
 * A page in a browser cannot learn the absolute path of a folder the user
 * picks, so the dashboard asks the daemon to list folders. The component
 * takes the lister as a prop and never parses a path itself: parents, crumbs
 * and places all arrive in the listing.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { FolderBrowser } from '../FolderBrowser';
import type { FolderLister } from '../FolderBrowser';
import type { FolderListing } from '../../../types';

afterEach(cleanup);

const PLACES = [
  { label: 'Home', path: '/home/dev' },
  { label: 'Fast Disk', path: '/Volumes/Fast Disk' },
];

function listing(path: string, names: string[], extra: Partial<FolderListing> = {}): FolderListing {
  const parts = path === '/' ? [] : path.slice(1).split('/');
  const crumbs = [{ name: '/', path: '/' }];
  parts.forEach((name, i) => crumbs.push({ name, path: '/' + parts.slice(0, i + 1).join('/') }));
  return {
    path,
    parent: path === '/' ? null : crumbs[crumbs.length - 2].path,
    crumbs,
    entries: names.map((name) => ({
      name,
      path: `${path === '/' ? '' : path}/${name}`,
      is_repo: name === 'repo',
    })),
    truncated: false,
    places: PLACES,
    ...extra,
  };
}

const TREE: Record<string, FolderListing> = {
  '/': listing('/', ['work']),
  '/home/dev': listing('/home/dev', ['code']),
  '/work': listing('/work', ['Alpha', 'locked', 'repo']),
  '/work/Alpha': listing('/work/Alpha', []),
  '/Volumes/Fast Disk': listing('/Volumes/Fast Disk', ['projects']),
};

/** A lister over TREE. No path means the home folder; an unknown path is refused. */
function fakeLister() {
  return vi.fn<FolderLister>(async (path) => {
    const found = TREE[path ?? '/home/dev'];
    if (!found) throw new Error(`The daemon is not allowed to read '${path}'.`);
    return found;
  });
}

function setup(initialPath: string | undefined, listFolders = fakeLister()) {
  const onSelect = vi.fn();
  const onCancel = vi.fn();
  render(
    <FolderBrowser
      listFolders={listFolders}
      initialPath={initialPath}
      onSelect={onSelect}
      onCancel={onCancel}
    />,
  );
  return { listFolders, onSelect, onCancel };
}

const folder = (name: string) => screen.findByRole('button', { name: new RegExp(`^${name}\\b`) });
const useThisFolder = () => screen.getByRole('button', { name: 'Use this folder' });

describe('FolderBrowser', () => {
  it('lists the folders of the folder it starts in', async () => {
    const { listFolders } = setup('/work');
    expect(await folder('Alpha')).toBeInTheDocument();
    expect(await folder('repo')).toBeInTheDocument();
    expect(listFolders).toHaveBeenCalledWith('/work', { showHidden: false });
  });

  it('starts in the home folder when given no path', async () => {
    const { listFolders } = setup(undefined);
    expect(await folder('code')).toBeInTheDocument();
    expect(listFolders).toHaveBeenCalledWith(undefined, { showHidden: false });
  });

  it('opens a folder when it is clicked', async () => {
    const { listFolders } = setup('/work');
    fireEvent.click(await folder('Alpha'));
    expect(await screen.findByText('No folders here.')).toBeInTheDocument();
    expect(listFolders).toHaveBeenLastCalledWith('/work/Alpha', { showHidden: false });
  });

  it('hands back the folder on show, not a folder merely listed', async () => {
    const { onSelect } = setup('/work');
    await folder('Alpha');
    fireEvent.click(useThisFolder());
    expect(onSelect).toHaveBeenCalledWith('/work');
  });

  it('hands back the folder walked to', async () => {
    const { onSelect } = setup('/work');
    fireEvent.click(await folder('Alpha'));
    await screen.findByText('No folders here.');
    fireEvent.click(useThisFolder());
    expect(onSelect).toHaveBeenCalledWith('/work/Alpha');
  });

  it('goes back up through a crumb', async () => {
    setup('/work/Alpha');
    await screen.findByText('No folders here.');
    const crumbs = screen.getByRole('navigation', { name: 'Folder path' });
    fireEvent.click(crumbs.querySelector('button[data-path="/work"]')!);
    expect(await folder('repo')).toBeInTheDocument();
  });

  it('marks the folder on show as the current crumb', async () => {
    setup('/work');
    await folder('Alpha');
    const crumbs = screen.getByRole('navigation', { name: 'Folder path' });
    expect(crumbs.querySelector('[aria-current="location"]')).toHaveTextContent('work');
  });

  it('jumps to a place', async () => {
    setup('/work');
    await folder('Alpha');
    fireEvent.click(screen.getByRole('button', { name: 'Fast Disk' }));
    expect(await folder('projects')).toBeInTheDocument();
  });

  it('marks a folder that is a git repository', async () => {
    setup('/work');
    expect(await folder('repo')).toHaveTextContent('git');
    expect(await folder('Alpha')).not.toHaveTextContent('git');
  });

  it('keeps the listing and says why when a folder cannot be opened', async () => {
    const { onSelect } = setup('/work');
    fireEvent.click(await folder('locked'));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      "The daemon is not allowed to read '/work/locked'.",
    );
    expect(await folder('Alpha')).toBeInTheDocument();
    fireEvent.click(useThisFolder());
    expect(onSelect).toHaveBeenCalledWith('/work');
  });

  it('shows the hint that comes with a refusal', async () => {
    const listFolders = vi.fn<FolderLister>(async (path) => {
      if (path === '/work/locked') {
        throw Object.assign(new Error('Not allowed.'), {
          apiError: { code: 'PATH_NOT_READABLE', message: 'Not allowed.', hint: 'Grant access.' },
        });
      }
      return TREE[path ?? '/home/dev'];
    });
    setup('/work', listFolders);
    fireEvent.click(await folder('locked'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed. Grant access.');
  });

  it('clears the refusal once another folder opens', async () => {
    setup('/work');
    fireEvent.click(await folder('locked'));
    await screen.findByRole('alert');
    fireEvent.click(await folder('Alpha'));
    await screen.findByText('No folders here.');
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('falls back to the home folder when the starting path cannot be listed', async () => {
    const { listFolders } = setup('/half/typed');
    expect(await folder('code')).toBeInTheDocument();
    expect(listFolders).toHaveBeenNthCalledWith(1, '/half/typed', { showHidden: false });
    expect(listFolders).toHaveBeenNthCalledWith(2, undefined, { showHidden: false });
    // A half-typed path is not worth an error message.
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('says so when nothing can be listed at all', async () => {
    const listFolders = vi.fn<FolderLister>(async () => {
      throw new Error('Network error contacting SourcePrep daemon');
    });
    setup(undefined, listFolders);
    expect(await screen.findByRole('alert')).toHaveTextContent('Network error');
    expect(useThisFolder()).toBeDisabled();
  });

  it('lists hidden folders on request', async () => {
    const { listFolders } = setup('/work');
    await folder('Alpha');
    fireEvent.click(screen.getByRole('checkbox', { name: 'Show hidden folders' }));
    await waitFor(() =>
      expect(listFolders).toHaveBeenLastCalledWith('/work', { showHidden: true }),
    );
    // The choice carries into the next folder.
    fireEvent.click(await folder('Alpha'));
    await waitFor(() =>
      expect(listFolders).toHaveBeenLastCalledWith('/work/Alpha', { showHidden: true }),
    );
  });

  it('says when a long listing was cut', async () => {
    const listFolders = vi.fn<FolderLister>(async () =>
      listing('/work', ['a', 'b'], { truncated: true }),
    );
    setup('/work', listFolders);
    expect(await screen.findByText(/first 2 folders/)).toBeInTheDocument();
  });

  it('closes without picking', async () => {
    const { onSelect, onCancel } = setup('/work');
    await folder('Alpha');
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onSelect).not.toHaveBeenCalled();
  });

  it('ignores a slow answer that arrives after a newer one', async () => {
    let releaseSlow: (value: FolderListing) => void = () => {};
    const listFolders = vi.fn<FolderLister>((path) => {
      if (path === '/work/Alpha') {
        return new Promise<FolderListing>((resolve) => {
          releaseSlow = resolve;
        });
      }
      return Promise.resolve(TREE[path ?? '/home/dev']);
    });
    setup('/work', listFolders);
    fireEvent.click(await folder('Alpha')); // slow, still pending
    fireEvent.click(screen.getByRole('button', { name: 'Fast Disk' })); // answers first
    expect(await folder('projects')).toBeInTheDocument();
    releaseSlow(TREE['/work/Alpha']);
    await Promise.resolve();
    expect(await folder('projects')).toBeInTheDocument();
    expect(screen.queryByText('No folders here.')).toBeNull();
  });
});
