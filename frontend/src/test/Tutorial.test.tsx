import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { TutorialPage } from '../pages/TutorialPage';
import { TUTORIAL_PAGES } from '../data/tutorialChapters';

function renderTutorial() {
  return render(
    <MemoryRouter initialEntries={['/tutorial']}>
      <TutorialPage />
    </MemoryRouter>
  );
}

describe('BriefReady Tutorial', () => {
  it('renders six workflow page cards with descriptions and Explore buttons', () => {
    renderTutorial();

    expect(TUTORIAL_PAGES).toHaveLength(6);

    for (const page of TUTORIAL_PAGES) {
      expect(
        screen.getByRole('heading', { level: 2, name: page.pageName })
      ).toBeInTheDocument();
      expect(screen.getByText(page.description)).toBeInTheDocument();
      expect(
        screen.getByRole('button', { name: `Explore ${page.pageName}` })
      ).toBeInTheDocument();
    }

    expect(screen.getAllByText('Explore')).toHaveLength(6);
    expect(screen.queryByText(/What you can do here/i)).not.toBeInTheDocument();
  });

  it('opens a compact explanation from Explore and returns with Back to all pages', async () => {
    const user = userEvent.setup();
    renderTutorial();

    await user.click(screen.getByRole('button', { name: /Explore Dashboard/i }));

    expect(
      screen.getByRole('heading', { level: 2, name: /Dashboard/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/Start here to understand where your active project stands/i)).toBeInTheDocument();
    expect(screen.getByText(/What you can do here/i)).toBeInTheDocument();
    expect(screen.getByText(/Acme Retail snapshot/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Open Dashboard/i })).toHaveAttribute(
      'href',
      '/'
    );
    expect(screen.getByRole('link', { name: /Create a Project/i })).toHaveAttribute(
      'href',
      '/intake'
    );

    await user.click(screen.getByRole('button', { name: /Back to all pages/i }));

    expect(
      screen.getByRole('button', { name: /Explore Dashboard/i })
    ).toBeInTheDocument();
    expect(screen.queryByText(/What you can do here/i)).not.toBeInTheDocument();
  });

  it('opens an explanation when clicking the card itself and links to the real page', async () => {
    const user = userEvent.setup();
    renderTutorial();

    await user.click(screen.getByRole('heading', { level: 2, name: /Decision Replay/i }));

    expect(
      screen.getByText(/Decision Replay shows the approved scope and decisions saved/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/Compare v1 and v3/i)).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: /Open Decision Replay/i })
    ).toHaveAttribute('href', '/replay');
    expect(
      screen.getByRole('button', { name: /Back to all pages/i })
    ).toBeInTheDocument();
  });

  it('shows requirement state badges, a practical example, and page links in Requirements', async () => {
    const user = userEvent.setup();
    renderTutorial();

    await user.click(screen.getByRole('button', { name: /Explore Requirements/i }));

    expect(screen.getByText(/Requirement states/i)).toBeInTheDocument();
    expect(screen.getByText('Confirmed')).toBeInTheDocument();
    expect(screen.getByText('Unclear')).toBeInTheDocument();
    expect(screen.getByText('Missing')).toBeInTheDocument();
    expect(screen.getByText('Conflict')).toBeInTheDocument();
    expect(screen.getByText(/REQ-02 "Simple checkout process"/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Open Requirements/i })).toHaveAttribute(
      'href',
      '/analysis'
    );
    expect(screen.getByRole('link', { name: /Open Intake/i })).toHaveAttribute(
      'href',
      '/intake'
    );
  });

  it('links Changes & Diff to Client Reply, Conflicts, and Scope Diff with correct app routes', async () => {
    const user = userEvent.setup();
    renderTutorial();

    await user.click(screen.getByRole('button', { name: /Explore Changes & Diff/i }));

    expect(screen.getByRole('link', { name: /Open Scope Diff/i })).toHaveAttribute(
      'href',
      '/diff'
    );
    expect(screen.getByRole('link', { name: /Open Client Reply/i })).toHaveAttribute(
      'href',
      '/updates'
    );
    expect(screen.getByRole('link', { name: /Open Conflict Cards/i })).toHaveAttribute(
      'href',
      '/conflicts'
    );
    expect(screen.getByText(/Client asks for order history/i)).toBeInTheDocument();

    const expectedPrimaryRoutes: Record<string, string> = {
      dashboard: '/',
      requirements: '/analysis',
      'two-readings': '/readings',
      'changes-diff': '/diff',
      'decision-replay': '/replay',
      'approved-brief': '/brief',
    };
    for (const page of TUTORIAL_PAGES) {
      expect(page.links[0]?.to).toBe(expectedPrimaryRoutes[page.id]);
      expect(page.example.body.length).toBeGreaterThan(0);
    }
  });
});
