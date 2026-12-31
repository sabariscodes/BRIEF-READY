import type {
  DecisionRecord,
  InterpretationRecord,
  ReadingOption,
  RequirementNode,
} from '../types/briefready';

const APPROVED_REVIEW_STATUSES: readonly string[] = [
  'SelectedA',
  'SelectedB',
  'SelectedBoth',
  'Custom',
];

const DURATION_PATTERN = /\b(\d+)\s*[-– ]?\s*(days?|weeks?|months?)\b/gi;

export interface InterpretationDeadlineContext {
  requirement_id: string;
  description: string;
}

export interface InterpretationContextStatus {
  stale: boolean;
  originalVersion: number | null;
  currentVersion: number;
  message: string;
  earlierDeadlineMentions: string[];
  currentDeadlineContext: InterpretationDeadlineContext[];
}

function durationTokens(text: string): Set<string> {
  const tokens = new Set<string>();
  for (const match of text.matchAll(new RegExp(DURATION_PATTERN))) {
    const unit = match[2].toLowerCase().replace(/s$/, '');
    tokens.add(`${Number(match[1])}|${unit}`);
  }
  return tokens;
}

export function extractDurationMentions(text: string): string[] {
  const mentions: string[] = [];
  for (const match of text.matchAll(new RegExp(DURATION_PATTERN))) {
    const phrase = match[0].replace(/\s+/g, ' ').trim();
    if (!mentions.some((existing) => existing.toLowerCase() === phrase.toLowerCase())) {
      mentions.push(phrase);
    }
  }
  return mentions;
}

function interpretationWording(interpretation: InterpretationRecord): string {
  const readings: ReadingOption[] = [];
  if (['SelectedA', 'SelectedBoth', 'Custom'].includes(interpretation.review_status)) {
    readings.push(interpretation.reading_a);
  }
  if (['SelectedB', 'SelectedBoth', 'Custom'].includes(interpretation.review_status)) {
    readings.push(interpretation.reading_b);
  }
  if (readings.length === 0) {
    readings.push(interpretation.reading_a, interpretation.reading_b);
  }
  return readings
    .flatMap((reading) => [
      reading.interpretation_title,
      reading.summary,
      ...reading.implied_functionality,
      ...reading.scope_inclusions,
      ...reading.scope_exclusions,
      ...reading.assumptions,
    ])
    .filter(Boolean)
    .join(' ');
}

export function evaluateInterpretationContext(
  interpretation: InterpretationRecord | null | undefined,
  requirements: RequirementNode[],
  currentVersion: number,
  decisions: DecisionRecord[] = []
): InterpretationContextStatus {
  const currentDeadlines = requirements
    .filter(
      (r) =>
        (r.category === 'deadline' || r.category === 'deliverable') &&
        r.approval_status === 'Approved' &&
        r.state !== 'Conflict'
    )
    .map((r) => ({ requirement_id: r.requirement_id, description: r.description }));

  const emptyStatus = (
    originalVersion: number | null
  ): InterpretationContextStatus => ({
    stale: false,
    originalVersion,
    currentVersion,
    message: '',
    earlierDeadlineMentions: [],
    currentDeadlineContext: currentDeadlines,
  });

  if (!interpretation) {
    return emptyStatus(null);
  }
  const originalVersion = interpretation.source_context_version ?? null;
  if (!APPROVED_REVIEW_STATUSES.includes(interpretation.review_status)) {
    return emptyStatus(originalVersion);
  }

  let stale = false;
  const wording = interpretationWording(interpretation);
  const interpTokens = durationTokens(wording);
  const currentDeadlineTokens = durationTokens(
    currentDeadlines.map((d) => d.description).join(' ')
  );
  if (
    interpTokens.size > 0 &&
    currentDeadlineTokens.size > 0 &&
    [...interpTokens].every((token) => !currentDeadlineTokens.has(token))
  ) {
    stale = true;
  }
  if (
    !stale &&
    interpretation.decision_context_version != null &&
    interpretation.decision_context_version !== currentVersion
  ) {
    stale = true;
  }

  const sourceVersions = interpretation.source_requirement_versions ?? {};
  const sourceEntries = Object.entries(sourceVersions);
  if (!stale && sourceEntries.length > 0) {
    const targetId = interpretation.requirement_id;
    const currentById = new Map(requirements.map((r) => [r.requirement_id, r]));
    const sourceOtherIds = sourceEntries
      .map(([id]) => id)
      .filter((id) => id !== targetId)
      .sort();
    const currentOtherIds = requirements
      .map((r) => r.requirement_id)
      .filter((id) => id !== targetId)
      .sort();
    if (sourceOtherIds.join('|') !== currentOtherIds.join('|')) {
      stale = true;
    } else {
      stale = sourceEntries.some(([id, version]) => {
        if (id === targetId) return false;
        return currentById.get(id)?.version !== version;
      });
    }
  }

  if (!stale && sourceEntries.length === 0) {
    const deadlineHistoryChanged = requirements.some(
      (r) =>
        (r.category === 'deadline' || r.category === 'deliverable') &&
        r.approval_status === 'Approved' &&
        r.state !== 'Conflict' &&
        (r.version > 1 || (r.history?.length ?? 0) > 1)
    );
    if (
      deadlineHistoryChanged &&
      (interpTokens.size === 0 ||
        [...interpTokens].every((token) => !currentDeadlineTokens.has(token)))
    ) {
      stale = true;
    }

    if (!stale) {
      const latestDecision = [...decisions]
        .reverse()
        .find(
          (d) =>
            d.requirement_id === interpretation.requirement_id &&
            d.selected_option.startsWith('Reading')
        );
      const referenceTime = interpretation.selected_at || latestDecision?.timestamp;
      if (referenceTime) {
        const refMs = Date.parse(referenceTime);
        if (!Number.isNaN(refMs)) {
          stale = requirements.some((r) =>
            (r.history ?? []).some((rev) => {
              const changedMs = Date.parse(rev.changed_at);
              return !Number.isNaN(changedMs) && changedMs > refMs;
            })
          );
        }
      }
    }
  }

  if (!stale) {
    return emptyStatus(originalVersion);
  }

  const contextLabel = originalVersion !== null ? `v${originalVersion}` : 'an earlier version';
  const earlierDeadlineMentions = extractDurationMentions(
    interpretationWording(interpretation)
  );
  const earlierNote =
    earlierDeadlineMentions.length > 0
      ? ` Earlier decision context (preserved): original approved interpretation references ${earlierDeadlineMentions.join(', ')} timing.`
      : '';
  const deadlineNote =
    currentDeadlines.length > 0
      ? ` Current approved deadline context: ${currentDeadlines
          .map((d) => `${d.requirement_id} — ${d.description}`)
          .join('; ')}.`
      : '';
  const message =
    `Approved interpretation was generated under an earlier project context (${contextLabel}); ` +
    `current project is v${currentVersion}.${earlierNote}${deadlineNote} The original decision, ` +
    'wording, and source quote are preserved, but requirements may have changed since this ' +
    'interpretation was created. Review current requirements or record a new human decision if ' +
    'scope changed.';
  return {
    stale: true,
    originalVersion,
    currentVersion,
    message,
    earlierDeadlineMentions,
    currentDeadlineContext: currentDeadlines,
  };
}
