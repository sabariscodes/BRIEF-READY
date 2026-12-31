import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { BqsPanelCard } from '../components/MetricPanels';
import type { BQSBreakdown } from '../types/briefready';

describe('BQS Display Consistency', () => {
  it('displays the backend BQS total and component breakdown without recalculation', () => {
    const bqs: BQSBreakdown = {
      total_score: 73.75,
      components: [
        {
          name: 'Requirement Coverage',
          weight: 0.25,
          raw_score: 75,
          weighted_points: 18.75,
          detail: '3/4 non-missing requirements',
        },
        {
          name: 'Evidence Traceability',
          weight: 0.25,
          raw_score: 100,
          weighted_points: 25,
          detail: '3/3 verbatim quotes verified',
        },
        {
          name: 'Decision Completeness',
          weight: 0.2,
          raw_score: 75,
          weighted_points: 15,
          detail: '3/4 requirements human-approved',
        },
        {
          name: 'Ambiguity Resolution',
          weight: 0.15,
          raw_score: 25,
          weighted_points: 3.75,
          detail: '1/4 ambiguities resolved',
        },
        {
          name: 'Contradiction Detection',
          weight: 0.15,
          raw_score: 75,
          weighted_points: 11.25,
          detail: '1 open conflict(s) remaining',
        },
      ],
      guardrail_note:
        'High BQS measures brief completeness and evidence traceability—NOT client approval or guaranteed project success.',
    };

    render(<BqsPanelCard bqs={bqs} />);

    expect(screen.getByText('73.75 / 100')).toBeInTheDocument();
    expect(screen.getByText('Ambiguity Resolution (15%)')).toBeInTheDocument();
    expect(screen.getByText(/1\/4 ambiguities resolved/)).toBeInTheDocument();
    expect(screen.getByText(/3\/4 non-missing requirements/)).toBeInTheDocument();
    expect(screen.getByText(/3\/3 verbatim quotes verified/)).toBeInTheDocument();
    expect(screen.getByText(/1 open conflict\(s\) remaining/)).toBeInTheDocument();
  });
});
