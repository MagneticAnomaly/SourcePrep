import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { PlanDropdown, type PlanLimitsTable } from '../PlanDropdown';

const LIMITS: PlanLimitsTable = {
  version: 1,
  providers: {
    openai_compatible: {
      label: 'OpenAI-compatible BYOK',
      auto_detect: true,
      discovery_mode: 'reactive',
      auto_detect_reason: 'Adaptive from demand and rate-limit responses',
      tiers: [],
    },
    ollama_cloud: {
      label: 'Ollama Cloud',
      auto_detect: false,
      tiers: [{ tier_key: 'max', tier_label: 'Max', concurrent: 10, source_url: 'https://ollama.com/pricing' }],
    },
  },
};

describe('PlanDropdown frontier BYOK capacity', () => {
  afterEach(cleanup);  afterEach(cleanup);  afterEach(cleanup);  it('emits the Auto sentinel for reactive compatible endpoints', () => {
    const onChange = vi.fn();
    render(<PlanDropdown providerKey="openai_compatible" value={undefined} customConcurrent={1} limits={LIMITS} onChange={onChange} />);
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'auto' } });
    expect(onChange).toHaveBeenCalledWith({ plan_tier: 'auto', cloud_concurrency: 0 });
    expect(screen.getByText(/adaptive from demand and rate limits/i)).toBeInTheDocument();
  });

  it('keeps a custom worker cap explicit', () => {
    const onChange = vi.fn();
    render(<PlanDropdown providerKey="openai_compatible" value="custom" customConcurrent={8} limits={LIMITS} onChange={onChange} />);
    fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '12' } });
    expect(onChange).toHaveBeenCalledWith({ plan_tier: 'custom', cloud_concurrency: 12 });
  });

  it('does not offer Auto for Ollama Cloud', () => {
    render(<PlanDropdown providerKey="ollama_cloud" value="max" customConcurrent={10} limits={LIMITS} onChange={vi.fn()} />);
    expect(screen.queryByRole('option', { name: /auto/i })).not.toBeInTheDocument();
    expect(screen.getByRole('option', { name: /max/i })).toHaveTextContent('Max');
  });
});
