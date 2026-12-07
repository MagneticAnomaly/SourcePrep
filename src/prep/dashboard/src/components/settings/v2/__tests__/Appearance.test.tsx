import { describe, it, expect, afterEach, vi } from 'vitest';
import { render, cleanup, fireEvent, screen } from '@testing-library/react';
import { AppearancePage } from '../pages/Appearance';

afterEach(cleanup);

describe('AppearancePage', () => {
  it('renders Dark, Light, and Computer options in order with Dark checked by default', () => {
    render(<AppearancePage uiMode="dark" onModeChange={vi.fn()} systemPrefersDark={false} />);

    const radios = screen.getAllByRole('radio');
    expect(radios.map((r) => r.textContent)).toEqual(['Dark', 'Light', 'Computer']);

    expect(screen.getByTestId('appearance-mode-dark').getAttribute('aria-checked')).toBe('true');
    expect(screen.getByTestId('appearance-mode-light').getAttribute('aria-checked')).toBe('false');
    expect(screen.getByTestId('appearance-mode-system').getAttribute('aria-checked')).toBe('false');
    expect(screen.getByText(/currently Light/i)).toBeTruthy();
  });

  it('shows resolved OS state when OS prefers dark and emits mode changes', () => {
    const onModeChange = vi.fn();
    render(
      <AppearancePage uiMode="system" onModeChange={onModeChange} systemPrefersDark />,
    );

    expect(screen.getByTestId('appearance-mode-system').getAttribute('aria-checked')).toBe('true');
    expect(screen.getByText(/currently Dark/i)).toBeTruthy();

    fireEvent.click(screen.getByTestId('appearance-mode-dark'));
    expect(onModeChange).toHaveBeenCalledWith('dark');

    fireEvent.click(screen.getByTestId('appearance-mode-light'));
    expect(onModeChange).toHaveBeenCalledWith('light');

    fireEvent.click(screen.getByTestId('appearance-mode-system'));
    expect(onModeChange).toHaveBeenCalledWith('system');
  });
});
