import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { EndpointManager } from '../EndpointManager';

describe('EndpointManager concurrency visibility', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  function renderManager(onAdd = vi.fn()) {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('offline'));
    render(
      <EndpointManager
        endpoints={[]}
        onAdd={onAdd}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onTest={vi.fn().mockResolvedValue({ success: true, message: 'ok' })}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /Add New Endpoint/i }));
    return { onAdd };
  }

  it('uses adaptive auto (0) fallback for cloud OpenAI Compatible when plan-limits are offline', () => {
    const { onAdd } = renderManager();
    const selects = screen.getAllByRole('combobox');
    fireEvent.change(selects[0], { target: { value: 'openai-compatible' } });

    fireEvent.change(screen.getByPlaceholderText('e.g. Local Ollama'), {
      target: { value: 'Subquadratic' },
    });
    fireEvent.change(screen.getByPlaceholderText('e.g., http://localhost:11434'), {
      target: { value: 'https://api.subq.ai/v1' },
    });
    expect(screen.getByText('Concurrency')).toBeInTheDocument();
    expect(screen.getByText('Concurrent API Requests')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('sk-...'), {
      target: { value: 'test-key' },
    });

    fireEvent.click(screen.getByRole('button', { name: 'Add Endpoint' }));
    expect(onAdd).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'Subquadratic',
        provider: 'openai-compatible',
        url: 'https://api.subq.ai/v1',
        cloud_concurrency: 0,
        plan_tier: 'auto',
      }),
    );
  });

  it('treats localhost OpenAI Compatible as local even when plan-limits are offline', () => {
    const { onAdd } = renderManager();
    const selects = screen.getAllByRole('combobox');
    fireEvent.change(selects[0], { target: { value: 'openai-compatible' } });

    fireEvent.change(screen.getByPlaceholderText('e.g. Local Ollama'), {
      target: { value: 'Local vLLM' },
    });
    fireEvent.change(screen.getByPlaceholderText('e.g., http://localhost:11434'), {
      target: { value: 'http://localhost:1234/v1' },
    });

    expect(screen.getByText('Local GPU')).toBeInTheDocument();
    expect(screen.queryByText('Concurrent API Requests')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Add Endpoint' }));
    expect(onAdd).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'Local vLLM',
        provider: 'openai-compatible',
        url: 'http://localhost:1234/v1',
        cloud_concurrency: 0,
        plan_tier: undefined,
      }),
    );
  });

  it('shows Local GPU and Cloud Models for local Ollama', () => {
    renderManager();
    expect(screen.getByText('Concurrency')).toBeInTheDocument();
    expect(screen.getByText('Local GPU')).toBeInTheDocument();
    expect(screen.getByText('Cloud Models')).toBeInTheDocument();
  });

  it('shows only Local GPU for LM Studio', () => {
    renderManager();
    const selects = screen.getAllByRole('combobox');
    fireEvent.change(selects[0], { target: { value: 'lm-studio' } });

    expect(screen.getByText('Concurrency')).toBeInTheDocument();
    expect(screen.getByText('Local GPU')).toBeInTheDocument();
    expect(screen.queryByText('Cloud Models')).not.toBeInTheDocument();
  });
});
