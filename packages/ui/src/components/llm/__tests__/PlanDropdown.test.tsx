import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { PlanDropdown, type PlanLimitsTable } from '../PlanDropdown';

const LIMITS: PlanLimitsTable = {
  version: 2,
  providers: {
    openai_compatible: {
      label: 'OpenAI-compatible',
      capacity_model: 'adaptive',
      auto_detect: true,
      auto_detect_reason: 'Adapts to demand and rate-limit rejections',
      tiers: [],
    },
    google_gemini: {
      label: 'Google Gemini',
      capacity_model: 'adaptive',
      auto_detect: true,
      auto_detect_reason: 'Adapts to demand and 429 rejections',
      tiers: [{ tier_key: 'tier_1', tier_label: 'Tier 1 (paid)', concurrent: 10, source_url: 'https://ai.google.dev/gemini-api/docs/rate-limits' }],
    },
    ollama_cloud: {
      label: 'Ollama Cloud',
      capacity_model: 'fixed_plan',
      auto_detect: false,
      tiers: [{ tier_key: 'max', tier_label: 'Max', concurrent: 10, source_url: 'https://ollama.com/pricing' }],
    },
    // A table from before capacity_model: auto_detect still decides.
    legacy_headers: { label: 'Legacy', auto_detect: true, tiers: [] },
    legacy_plan: { label: 'Legacy plan', auto_detect: false, tiers: [] },
  },
};

describe('PlanDropdown frontier BYOK capacity', () => {
  afterEach(cleanup);

  it('emits the Auto sentinel for an adaptive endpoint', () => {
    const onChange = vi.fn();
    render(<PlanDropdown providerKey="openai_compatible" value={undefined} customConcurrent={1} limits={LIMITS} onChange={onChange} />);
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'auto' } });
    expect(onChange).toHaveBeenCalledWith({ plan_tier: 'auto', cloud_concurrency: 0 });
    expect(screen.getByText(/adapts to demand and rate limits/i)).toBeInTheDocument();
  });

  it('keeps a custom worker cap explicit', () => {
    const onChange = vi.fn();
    render(<PlanDropdown providerKey="openai_compatible" value="custom" customConcurrent={8} limits={LIMITS} onChange={onChange} />);
    fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '12' } });
    expect(onChange).toHaveBeenCalledWith({ plan_tier: 'custom', cloud_concurrency: 12 });
  });

  it('does not offer Auto for Ollama Cloud and labels its plans as before', () => {
    render(<PlanDropdown providerKey="ollama_cloud" value="max" customConcurrent={10} limits={LIMITS} onChange={vi.fn()} />);
    expect(screen.queryByRole('option', { name: /auto/i })).not.toBeInTheDocument();
    expect(screen.getByRole('option', { name: /max/i })).toHaveTextContent('Max (10 concurrent)');
  });

  it('offers Auto to Gemini, with its tiers as ceilings', () => {
    const onChange = vi.fn();
    render(<PlanDropdown providerKey="google_gemini" value="auto" customConcurrent={0} limits={LIMITS} onChange={onChange} />);
    expect(screen.getByRole('option', { name: /auto/i })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: /tier 1/i })).toHaveTextContent('Tier 1 (paid) — ceiling of 10');
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'tier_1' } });
    expect(onChange).toHaveBeenCalledWith({ plan_tier: 'tier_1', cloud_concurrency: 10 });
  });

  it('falls back to auto_detect for a table without capacity_model', () => {
    const { unmount } = render(<PlanDropdown providerKey="legacy_headers" value={undefined} customConcurrent={1} limits={LIMITS} onChange={vi.fn()} />);
    expect(screen.getByRole('option', { name: /auto/i })).toBeInTheDocument();
    unmount();
    render(<PlanDropdown providerKey="legacy_plan" value={undefined} customConcurrent={1} limits={LIMITS} onChange={vi.fn()} />);
    expect(screen.queryByRole('option', { name: /auto/i })).not.toBeInTheDocument();
  });
});
