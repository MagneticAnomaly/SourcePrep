import { describe, expect, it, vi, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { CapacityHealth, isCloudCapacityEndpoint } from '../CapacityHealth';
import { ConcurrencyHealth } from '../ConcurrencyHealth';

describe('CapacityHealth & ConcurrencyHealth (Phase 155E)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('includes remote openai-compatible endpoints and excludes loopback hosts', () => {
    expect(
      isCloudCapacityEndpoint({ provider: 'openai-compatible', url: 'https://api.subq.ai/v1' }),
    ).toBe(true);
    expect(
      isCloudCapacityEndpoint({ provider: 'openai-compatible', url: 'http://localhost:1234/v1' }),
    ).toBe(false);
    expect(
      isCloudCapacityEndpoint({ provider: 'openai-compatible', url: 'http://127.0.0.1:8080/v1' }),
    ).toBe(false);
    expect(
      isCloudCapacityEndpoint({ provider: 'openai-compatible', url: 'http://192.168.1.50:8000/v1' }),
    ).toBe(false);
    expect(
      isCloudCapacityEndpoint({ provider: 'openai-compatible', url: 'http://10.0.0.5:1234/v1' }),
    ).toBe(false);
    expect(
      isCloudCapacityEndpoint({ provider: 'openai-compatible', url: 'http://gpu-box:8000/v1' }),
    ).toBe(false);
  });

  it('fetches and displays remote openai-compatible endpoint cards', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/settings')) {
        return {
          ok: true,
          json: async () => ({
            data: {
              llm_config: {
                saved_endpoints: [
                  {
                    id: 'subq',
                    name: 'Subquadratic',
                    provider: 'openai-compatible',
                    url: 'https://api.subq.ai/v1',
                    plan_tier: 'auto',
                    cloud_concurrency: 0,
                  },
                  {
                    id: 'local_oai',
                    name: 'Local vLLM',
                    provider: 'openai-compatible',
                    url: 'http://127.0.0.1:8000/v1',
                  },
                ],
              },
            },
          }),
        } as Response;
      }
      if (url.endsWith('/compute/scheduler')) {
        return { ok: true, json: async () => ({ data: { nodes: {} } }) } as Response;
      }
      return { ok: true, json: async () => ({ data: { probes: [] } }) } as Response;
    });

    render(<CapacityHealth baseUrl="http://127.0.0.1:8400" pollMs={0} />);

    await waitFor(() => {
      expect(screen.getByTestId('capacity-card-subq')).toBeInTheDocument();
    });
    expect(screen.queryByTestId('capacity-card-local_oai')).not.toBeInTheDocument();
  });

  it('renders 2D input-token concurrency and TPM limits in ConcurrencyHealth', () => {
    render(
      <ConcurrencyHealth
        initialNodes={{
          'cloud:subq': {
            max_concurrent: 10,
            current_load: 3,
            in_flight_requests: 3,
            current_limit: 8,
            in_flight_input_tokens: 1_200_000,
            max_concurrent_input_tokens: 5_000_000,
            input_tpm_used_60s: 850_000,
            input_tpm_limit: 5_000_000,
          },
        }}
        initialHistory={{ 'cloud:subq': [] }}
        pollMs={0}
      />,
    );

    const gate = screen.getByTestId('token-gate-cloud:subq');
    expect(gate).toHaveTextContent('In-flight input: 1.2M / 5.0M');
    expect(gate).toHaveTextContent('Input TPM (60s): 850K / 5.0M');
  });
});
