/**
 * PathInput: where the Browse button leads.
 *
 * In the desktop app it opens the native dialog. In a browser it opens the
 * folder browser, when the page has a way to list folders. Without one there
 * is no button: the browser's own picker returns a folder's name, never its
 * path, and a name is not something Add Project can use.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { PathInput } from '../PathInput';
import type { FolderLister } from '../FolderBrowser';
import type { FolderListing } from '../../../types';

const WORK: FolderListing = {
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

const lister = () => vi.fn<FolderLister>(async () => WORK);
const browse = () => screen.queryByRole('button', { name: 'Browse for folder' });
const globals = window as unknown as Record<string, unknown>;

afterEach(() => {
  cleanup();
  delete globals.__TAURI__;
  delete globals.showDirectoryPicker;
});

describe('PathInput', () => {
  it('offers Browse in a browser when folders can be listed', () => {
    render(<PathInput value="" onChange={() => {}} listFolders={lister()} />);
    expect(browse()).toBeInTheDocument();
  });

  it('opens the folder browser at the typed path', async () => {
    const listFolders = lister();
    render(<PathInput value="/work" onChange={() => {}} listFolders={listFolders} />);
    fireEvent.click(browse()!);
    expect(await screen.findByRole('button', { name: /^repo\b/ })).toBeInTheDocument();
    expect(listFolders).toHaveBeenCalledWith('/work', { showHidden: false });
  });

  it('starts in the home folder when nothing is typed', async () => {
    const listFolders = lister();
    render(<PathInput value="  " onChange={() => {}} listFolders={listFolders} />);
    fireEvent.click(browse()!);
    await screen.findByRole('button', { name: /^repo\b/ });
    expect(listFolders).toHaveBeenCalledWith(undefined, { showHidden: false });
  });

  it('takes the chosen folder as its value and closes the browser', async () => {
    const onChange = vi.fn();
    render(<PathInput value="" onChange={onChange} listFolders={lister()} />);
    fireEvent.click(browse()!);
    await screen.findByRole('button', { name: /^repo\b/ });
    fireEvent.click(screen.getByRole('button', { name: 'Use this folder' }));
    expect(onChange).toHaveBeenCalledWith('/work');
    expect(screen.queryByRole('button', { name: 'Use this folder' })).toBeNull();
  });

  it('closes the browser when Browse is clicked again', async () => {
    render(<PathInput value="" onChange={() => {}} listFolders={lister()} />);
    fireEvent.click(browse()!);
    await screen.findByRole('button', { name: 'Use this folder' });
    fireEvent.click(browse()!);
    expect(screen.queryByRole('button', { name: 'Use this folder' })).toBeNull();
  });

  it('has no Browse button in a browser that cannot list folders', () => {
    // Chromium has its own picker, but it returns the folder's name only.
    globals.showDirectoryPicker = vi.fn();
    render(<PathInput value="" onChange={() => {}} />);
    expect(browse()).toBeNull();
  });

  it('uses the native dialog in the desktop app, not the folder browser', async () => {
    globals.__TAURI__ = {};
    const listFolders = lister();
    render(<PathInput value="" onChange={() => {}} listFolders={listFolders} />);
    fireEvent.click(browse()!);
    await Promise.resolve();
    expect(listFolders).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: 'Use this folder' })).toBeNull();
  });

  it('has no Browse button when the picker is turned off', () => {
    render(<PathInput value="" onChange={() => {}} listFolders={lister()} pickerMode="none" />);
    expect(browse()).toBeNull();
  });

  it('still hands Browse to a custom handler', () => {
    const onBrowse = vi.fn();
    render(<PathInput value="" onChange={() => {}} pickerMode="custom" onBrowse={onBrowse} />);
    fireEvent.click(browse()!);
    expect(onBrowse).toHaveBeenCalledTimes(1);
  });
});
