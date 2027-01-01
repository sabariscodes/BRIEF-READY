import type { HealthResponse } from '../types/briefready';

export const HEALTH_POLL_INTERVAL_MS = 5000;

export function isServerOnline(health: HealthResponse | null | undefined): boolean {
  return health?.status === 'ok';
}

export function isAiProviderConfigured(health: HealthResponse | null | undefined): boolean {
  if (!health) return false;
  return Boolean(health.llm_configured ?? health.gemini_configured);
}

export function getAiProviderLabel(
  health: HealthResponse | null | undefined
): 'Groq' | 'Gemini' | 'Not Set' {
  if (!isAiProviderConfigured(health)) return 'Not Set';
  return health?.llm_provider === 'groq' ? 'Groq' : 'Gemini';
}
