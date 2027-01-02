import type { ReviewStatus } from '../types/briefready';

export const REVIEW_STATUS_LABELS: Record<ReviewStatus, string> = {
  Pending: 'Waiting for decision',
  SelectedA: 'Reading A',
  SelectedB: 'Reading B',
  SelectedBoth: 'Both (A + B)',
  Custom: 'Custom scope',
  Unsure: 'Needs clarification',
};

export function formatReviewStatus(status: ReviewStatus): string {
  return REVIEW_STATUS_LABELS[status] ?? status;
}

export function optionKeyToReviewStatus(optionKey: string): ReviewStatus | null {
  if (optionKey === 'Reading A') return 'SelectedA';
  if (optionKey === 'Reading B') return 'SelectedB';
  if (optionKey === 'Select Both') return 'SelectedBoth';
  return null;
}
