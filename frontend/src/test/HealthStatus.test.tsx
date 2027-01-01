import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { AppRoutes } from '../App';
import * as apiClient from '../api/client';
import { HEALTH_POLL_INTERVAL_MS } from '../utils/healthStatus';
import type { HealthResponse } from '../types/briefready';

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client');
  return {
    ...actual,
    fetchHealth: vi.fn(),
  };
});

const mockedClient = vi.mocked(apiClient);

const HEALTH_OK: HealthResponse = {
  status: 'ok',
  service: 'briefready-backend',
  version: '1.0.0',
  llm_provider: 'gemini',
  llm_configured: true,
  llm_model: 'gemini-3.5-flash-lite',
  groq_configured: false,
  groq_model: 'openai/gpt-oss-120b',
  gemini_configured: true,
  gemini_model: 'gemini-3.5-flash-lite',
};

function renderApp() {
  return render(
    <ProjectProvider>
      <MemoryRouter initialEntries={['/']}>
        <AppRoutes />
      </MemoryRouter>
    </ProjectProvider>
  );
}

function sidebarRow(label: RegExp): HTMLElement {
  const row = screen.getByText(label).closest('div');
  if (!row) throw new Error(`Could not find sidebar row for ${label}`);
  return row;
}

describe('Sidebar health status', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
  });

  it('shows Server Online when the health endpoint returns status ok and shows AI Provider separately', async () => {
    mockedClient.fetchHealth.mockResolvedValue(HEALTH_OK);
    renderApp();

    await waitFor(() => {
      expect(within(sidebarRow(/^Server$/)).getByText('Online')).toBeInTheDocument();
      expect(within(sidebarRow(/^AI Provider$/)).getByText('Gemini')).toBeInTheDocument();
    });
  });

  it('keeps Server status and AI Provider status independent when health status is not ok', async () => {
    mockedClient.fetchHealth.mockResolvedValue({
      ...HEALTH_OK,
      status: 'degraded',
      llm_provider: 'groq',
      llm_configured: true,
      groq_configured: true,
    });
    renderApp();

    await waitFor(() => {
      expect(within(sidebarRow(/^Server$/)).getByText('Offline')).toBeInTheDocument();
      expect(within(sidebarRow(/^AI Provider$/)).getByText('Groq')).toBeInTheDocument();
    });
  });

  it('recovers to Online after an initial failed health check and retries on focus', async () => {
    mockedClient.fetchHealth
      .mockRejectedValueOnce(new Error('Backend not started yet'))
      .mockResolvedValue(HEALTH_OK);
    renderApp();

    await waitFor(() => {
      expect(within(sidebarRow(/^Server$/)).getByText('Offline')).toBeInTheDocument();
    });

    act(() => {
      window.dispatchEvent(new Event('focus'));
    });

    await waitFor(() => {
      expect(within(sidebarRow(/^Server$/)).getByText('Online')).toBeInTheDocument();
      expect(within(sidebarRow(/^AI Provider$/)).getByText('Gemini')).toBeInTheDocument();
    });
  });

  it('automatically retries the health check while offline', async () => {
    vi.useFakeTimers();
    try {
      mockedClient.fetchHealth
        .mockRejectedValueOnce(new Error('Backend not started yet'))
        .mockResolvedValue(HEALTH_OK);
      renderApp();

      await act(async () => {
        await Promise.resolve();
      });
      expect(within(sidebarRow(/^Server$/)).getByText('Offline')).toBeInTheDocument();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(HEALTH_POLL_INTERVAL_MS);
      });

      expect(within(sidebarRow(/^Server$/)).getByText('Online')).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
