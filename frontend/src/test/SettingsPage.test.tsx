import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ProjectProvider } from '../context/ProjectContext';
import { SettingsPage } from '../pages/SettingsPage';
import * as apiClient from '../api/client';

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client');
  return {
    ...actual,
    fetchHealth: vi.fn(),
    fetchApprovedBrief: vi.fn(),
  };
});

describe('SettingsPage project draft sync', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    vi.mocked(apiClient.fetchHealth).mockResolvedValue({
      status: 'ok',
      service: 'briefready-backend',
      version: '1.0.0',
      llm_provider: 'gemini',
      llm_configured: false,
      llm_model: 'gemini-2.5-flash',
      gemini_configured: false,
      gemini_model: 'gemini-2.5-flash',
    });
  });

  it('syncs project name and client draft fields when loading seed demo project', () => {
    render(
      <ProjectProvider>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </ProjectProvider>
    );

    const loadBtn = screen.getByRole('button', { name: /Load Seed Demo Project/i });
    fireEvent.click(loadBtn);

    const inputs = screen.getAllByRole('textbox') as HTMLInputElement[];
    expect(inputs[0].value).toContain('Simple Checkout Storefront');
    expect(inputs[1].value.length).toBeGreaterThan(0);
  });
});
