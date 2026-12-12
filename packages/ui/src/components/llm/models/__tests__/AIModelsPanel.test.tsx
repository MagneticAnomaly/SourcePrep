import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { useState } from 'react';
import type { LLMConfig } from '../../../../types';
import { AIModelsPanel, type AIModelsPanelProps } from '../AIModelsPanel';

const endpoints = [
  { id: 'local', name: 'Default Ollama', provider: 'ollama' as const, url: 'http://localhost:11434' },
  { id: 'cloud', name: 'Ollama Cloud', provider: 'ollama' as const, url: 'https://ollama.com' },
];

const baseConfig = (over: Partial<LLMConfig> = {}): LLMConfig => ({
  embedding: { source: 'huggingface', hf_downloaded: true },
  small_model: { enabled: true, endpoint_id: 'local', model: 'gemma3:12b' },
  large_model: { enabled: false },
  code_model: { enabled: false },
  saved_endpoints: endpoints,
  ...over,
});

function Harness({ initial, overrides = {} }: { initial: LLMConfig; overrides?: Partial<AIModelsPanelProps> }) {
  const [config, setConfig] = useState(initial);
  return (
    <AIModelsPanel
      config={config}
      onConfigChange={setConfig}
      onAddEndpoint={vi.fn()}
      onEditEndpoint={vi.fn()}
      onDeleteEndpoint={vi.fn()}
      onTestEndpoint={vi.fn().mockResolvedValue({ success: true, message: 'ok' })}
      onFetchModels={vi.fn().mockResolvedValue([])}
      onTestModel={vi.fn().mockResolvedValue({ success: true, message: 'ok' })}
      onHFDownload={vi.fn()}
      availableModels={{ local: ['gemma3:12b', 'gemma3:27b'], cloud: ['kimi-k2.5:cloud'] }}
      {...overrides}
    />
  );
}

describe('AIModelsPanel', () => {
  afterEach(cleanup);
  it('shows only the core roles and collapses the optional ones', () => {
    render(<Harness initial={baseConfig()} />);
    expect(screen.getByRole('button', { name: 'Fast & parsing' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Deep reasoning' })).toBeInTheDocument();
    // Optional roles live behind one summary line, not as disabled cards.
    expect(screen.queryByRole('button', { name: 'Swarm coordinator' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /More roles/ })).toBeInTheDocument();
    // Archeology is a single opt-in row.
    expect(screen.queryByRole('button', { name: 'Subsystem archeologist' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Set up…' })).toBeInTheDocument();
  });

  it('shows an inherited role as "Same as …" with the resolved model', () => {
    render(<Harness initial={baseConfig()} />);
    const deep = screen.getByRole('button', { name: 'Deep reasoning' });
    expect(deep).toHaveTextContent('Same as Fast & parsing');
    expect(deep).toHaveTextContent('gemma3:12b');
  });

  it('toggles provider accordions open and closed, and writes the chosen model', async () => {
    const onTestModel = vi.fn().mockResolvedValue({ success: true, message: 'ok' });
    render(<Harness initial={baseConfig()} overrides={{ onTestModel }} />);
    fireEvent.click(screen.getByRole('button', { name: 'Deep reasoning' }));
    const list = screen.getByRole('listbox', { name: 'Deep reasoning' });
    expect(within(list).getByText('Same as Fast & parsing')).toBeInTheDocument();

    const localHeader = within(list).getByRole('button', { name: /Default Ollama/ });
    const cloudHeader = within(list).getByRole('button', { name: /Ollama Cloud/ });
    // With multiple providers, accordions start closed so every provider is visible.
    expect(localHeader).toHaveAttribute('aria-expanded', 'false');
    expect(cloudHeader).toHaveAttribute('aria-expanded', 'false');
    expect(within(list).queryByRole('option', { name: /kimi-k2\.5:cloud/ })).not.toBeInTheDocument();

    // Open and close Default Ollama like an accordion.
    fireEvent.click(localHeader);
    expect(localHeader).toHaveAttribute('aria-expanded', 'true');
    expect(within(list).getByRole('option', { name: /gemma3:27b/ })).toBeInTheDocument();
    fireEvent.click(localHeader);
    expect(localHeader).toHaveAttribute('aria-expanded', 'false');
    expect(within(list).queryByRole('option', { name: /gemma3:27b/ })).not.toBeInTheDocument();

    // Open Ollama Cloud and pick a model.
    fireEvent.click(cloudHeader);
    await act(async () => {
      fireEvent.click(within(list).getByRole('option', { name: /kimi-k2\.5:cloud/ }));
    });
    expect(screen.getByRole('button', { name: 'Deep reasoning' })).toHaveTextContent('kimi-k2.5:cloud');
    // Verify-on-select runs once the new choice has landed.
    expect(onTestModel).toHaveBeenCalledWith('large');
  });

  it('reveals models inside closed accordions while searching and hides them again when cleared', () => {
    render(<Harness initial={baseConfig()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Deep reasoning' }));
    const list = screen.getByRole('listbox', { name: 'Deep reasoning' });
    const search = screen.getByRole('combobox', { name: /Search models for Deep reasoning/ });

    // Closed before searching.
    expect(within(list).queryByRole('option', { name: /kimi-k2\.5:cloud/ })).not.toBeInTheDocument();

    // Searching surfaces matches from inside closed accordions.
    fireEvent.change(search, { target: { value: 'kimi' } });
    expect(within(list).getByRole('option', { name: /kimi-k2\.5:cloud/ })).toBeInTheDocument();
    expect(within(list).queryByText('Default Ollama')).not.toBeInTheDocument();

    // Clearing the search returns the models back inside their closed accordions.
    fireEvent.click(screen.getByRole('button', { name: 'Clear search' }));
    expect(within(list).queryByRole('option', { name: /kimi-k2\.5:cloud/ })).not.toBeInTheDocument();
    expect(within(list).getByRole('button', { name: /Default Ollama/ })).toHaveAttribute('aria-expanded', 'false');
    expect(within(list).getByRole('button', { name: /Ollama Cloud/ })).toHaveAttribute('aria-expanded', 'false');
  });

  it('keeps a saved model that the provider no longer lists', () => {
    render(<Harness initial={baseConfig({ small_model: { enabled: true, endpoint_id: 'local', model: 'old-model' } })} />);
    fireEvent.click(screen.getByRole('button', { name: 'Fast & parsing' }));
    const list = screen.getByRole('listbox', { name: 'Fast & parsing' });
    expect(within(list).getByRole('option', { name: /old-model.*Not listed on Default Ollama/ })).toBeInTheDocument();
  });

  it('reveals an optional role permanently once it is overridden', () => {
    render(<Harness initial={baseConfig({ code_model: { enabled: true, endpoint_id: 'local', model: 'gemma3:27b' } })} />);
    expect(screen.getByRole('button', { name: 'Code' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Swarm coordinator' })).not.toBeInTheDocument();
  });

  it('opens the archeology rows from "Set up…"', () => {
    render(<Harness initial={baseConfig()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Set up…' }));
    expect(screen.getByRole('button', { name: 'Subsystem archeologist' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Archeology coordinator' })).toHaveTextContent('Same as Subsystem archeologist');
  });

  it('opens straight at a deep-linked archeology row', () => {
    render(<Harness initial={baseConfig()} overrides={{ focus: 'archeology' }} />);
    expect(screen.getByRole('button', { name: 'Subsystem archeologist' })).toBeInTheDocument();
  });

  it('on first run asks for a provider and hides the other roles', () => {
    render(<Harness initial={baseConfig({ saved_endpoints: [], small_model: { enabled: false } })} />);
    expect(screen.getByText('Connect a provider to assign models for enrichment.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Search embeddings' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Fast & parsing' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Quick setup/ })).not.toBeInTheDocument();
  });

  it('shows Safeguards only when something applies', () => {
    const { unmount } = render(<Harness initial={baseConfig()} />);
    expect(screen.queryByText('Safeguards')).not.toBeInTheDocument();
    unmount();
    render(<Harness initial={baseConfig({ large_model: { enabled: true, endpoint_id: 'local', model: 'kimi-k2.5:cloud' } })} />);
    expect(screen.getByText('Safeguards')).toBeInTheDocument();
  });

  it('disables every picker when read-only, and says why', () => {
    render(<Harness initial={baseConfig()} overrides={{ readOnlyReason: 'Daemon offline' }} />);
    expect(screen.getByText('Daemon offline')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Fast & parsing' })).toBeDisabled();
  });

  it('asks before removing a provider that roles use', () => {
    const onDeleteEndpoint = vi.fn();
    render(<Harness initial={baseConfig()} overrides={{ onDeleteEndpoint }} />);
    fireEvent.click(screen.getByRole('button', { name: 'Options for Default Ollama' }));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Remove…' }));
    expect(onDeleteEndpoint).not.toHaveBeenCalled();
    expect(screen.getByText(/Fast & parsing uses this provider/)).toBeInTheDocument();
  });
});
