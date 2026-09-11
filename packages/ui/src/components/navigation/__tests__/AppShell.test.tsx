/**
 * AppShell overlay-slot tests.
 *
 * The structural tests are the point. happy-dom does no layout, so we cannot
 * assert pixels — but the defect this slot could have shipped is purely
 * structural: an `inset-y-0` overlay parented to the main-area div resolves
 * from the top of the TAB STRIP and occludes it (contract §8: the overlay must
 * not cover AppShell's tabs slot). So we assert the containing block instead —
 * the overlay's nearest positioned ancestor must not contain the tabs — and we
 * assert the overlay is a sibling of <main>, because inside <main> it would
 * scroll away with the canvas.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { AppShell } from '../AppShell';

afterEach(cleanup);

function renderShell(withTabs = false) {
  render(
    <AppShell
      sidebar={<nav data-testid="side">side</nav>}
      tabs={withTabs ? <div data-testid="tabs">tabs</div> : undefined}
      overlay={<div data-testid="ov">panel</div>}
    >
      <p>content</p>
    </AppShell>,
  );
}

describe('AppShell overlay slot', () => {
  it('renders the overlay when given one', () => {
    renderShell();
    expect(screen.getByTestId('ov')).toBeTruthy();
  });

  it('places the overlay inside the main area, not the sidebar', () => {
    renderShell();
    expect(screen.getByTestId('side').contains(screen.getByTestId('ov'))).toBe(false);
  });

  it('renders no overlay node when none is given', () => {
    render(<AppShell sidebar={<nav>side</nav>}><p>content</p></AppShell>);
    expect(screen.queryByTestId('ov')).toBeNull();
    expect(screen.getByRole('main').parentElement!.children.length).toBe(1);
  });

  it('is a sibling of <main>, not a child of it', () => {
    renderShell();
    const main = screen.getByRole('main');
    const overlay = screen.getByTestId('ov');
    expect(main.contains(overlay)).toBe(false);
    expect(overlay.parentElement).toBe(main.parentElement);
  });

  it('anchors to a positioning context that excludes the tabs strip', () => {
    renderShell(true);
    const overlay = screen.getByTestId('ov');
    let anchor: HTMLElement | null = overlay.parentElement;
    while (anchor && !anchor.classList.contains('relative')) anchor = anchor.parentElement;
    expect(anchor).not.toBeNull();
    expect(anchor!.contains(screen.getByTestId('tabs'))).toBe(false);
  });
});
