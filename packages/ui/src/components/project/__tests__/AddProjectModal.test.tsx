/**
 * AddProjectModal: picking the project folder in a browser.
 *
 * The dashboard served by the daemon has no native folder dialog. Given a way
 * to list folders, both path fields get a Browse button that opens the folder
 * browser, and the chosen folder becomes the path that is added.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { AddProjectModal } from '../AddProjectModal';
import type { NativeFolderPicker } from '../../primitives/PathInput';
import type { FolderLister } from '../../primitives/FolderBrowser';
import type { FolderListing } from '../../../types';

afterEach(cleanup);

const WORK: FolderListing = {
  path: '/work/app',
  parent: '/work',
  crumbs: [
    { name: '/', path: '/' },
    { name: 'work', path: '/work' },
    { name: 'app', path: '/work/app' },
  ],
  entries: [],
  truncated: false,
  places: [{ label: 'Home', path: '/home/dev' }],
};

describe('AddProjectModal', () => {
  it('adds the folder picked in the folder browser', async () => {
    const onAdd = vi.fn();
    const listFolders = vi.fn<FolderLister>(async () => WORK);
    render(<AddProjectModal isOpen onClose={() => {}} onAdd={onAdd} listFolders={listFolders} />);

    fireEvent.click(screen.getByRole('button', { name: 'Browse for folder' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Use this folder' }));
    expect(screen.getByPlaceholderText('/path/to/your/project')).toHaveValue('/work/app');

    fireEvent.click(screen.getByRole('button', { name: 'Add Project' }));
    await waitFor(() =>
      expect(onAdd).toHaveBeenCalledWith('/work/app', 'app', 'standalone', undefined),
    );
  });

  it('offers Browse for a custom index location too', () => {
    const listFolders = vi.fn<FolderLister>(async () => WORK);
    render(<AddProjectModal isOpen onClose={() => {}} onAdd={vi.fn()} listFolders={listFolders} />);
    fireEvent.click(screen.getByRole('button', { name: /Custom/ }));
    expect(screen.getAllByRole('button', { name: 'Browse for folder' })).toHaveLength(2);
  });

  it('has no Browse button when folders cannot be listed', () => {
    render(<AddProjectModal isOpen onClose={() => {}} onAdd={vi.fn()} />);
    expect(screen.queryByRole('button', { name: 'Browse for folder' })).toBeNull();
  });

  it('uses the native OS folder picker when provided instead of opening the inline browser', async () => {
    const onAdd = vi.fn();
    const listFolders = vi.fn<FolderLister>(async () => WORK);
    const pickFolder = vi.fn<NativeFolderPicker>(async () => ({
      supported: true,
      cancelled: false,
      path: '/Volumes/4TB-BAD/HumanAI/MyApp',
    }));
    render(
      <AddProjectModal
        isOpen
        onClose={() => {}}
        onAdd={onAdd}
        pickFolder={pickFolder}
        listFolders={listFolders}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Browse for folder' }));
    await waitFor(() =>
      expect(screen.getByPlaceholderText('/path/to/your/project')).toHaveValue(
        '/Volumes/4TB-BAD/HumanAI/MyApp',
      ),
    );
    expect(listFolders).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Add Project' }));
    await waitFor(() =>
      expect(onAdd).toHaveBeenCalledWith(
        '/Volumes/4TB-BAD/HumanAI/MyApp',
        'MyApp',
        'standalone',
        undefined,
      ),
    );
  });
});
