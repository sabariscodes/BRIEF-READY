import axios from 'axios';
import type {
  AnalyzeResponse,
  BriefResponse,
  ConflictResolutionAction,
  DecisionWeights,
  DiffResponse,
  GateAction,
  HealthResponse,
  ReadingsResponse,
  ReconcileResponse,
  ReviewStatus,
  SharedProjectContext,
  ValidateResponse,
} from '../types/briefready';

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 35000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export function extractApiError(err: unknown): { code: string; message: string } {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as
      | { error?: { code?: string; message?: string }; detail?: string }
      | undefined;
    if (data?.error?.message) {
      return {
        code: data.error.code || `HTTP_${err.response?.status ?? 500}`,
        message: data.error.message,
      };
    }
    if (typeof data?.detail === 'string') {
      return { code: `HTTP_${err.response?.status ?? 500}`, message: data.detail };
    }
    if (err.code === 'ECONNABORTED') {
      return { code: 'TIMEOUT', message: 'Backend request timed out.' };
    }
    if (!err.response) {
      return {
        code: 'BACKEND_UNREACHABLE',
        message: 'Cannot reach the FastAPI backend. Ensure uvicorn is running on port 8000.',
      };
    }
  }
  return {
    code: 'UNKNOWN_ERROR',
    message: err instanceof Error ? err.message : 'Unexpected error occurred.',
  };
}

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await api.get<HealthResponse>('/health');
  return data;
}

export async function analyzeRequest(payload: {
  project_id: string;
  project_name: string;
  client_name: string;
  raw_text: string;
  existing_context: SharedProjectContext | null;
}): Promise<AnalyzeResponse> {
  const { data } = await api.post<AnalyzeResponse>('/analyze', payload);
  return data;
}

export async function validateContext(
  project_context: SharedProjectContext
): Promise<ValidateResponse> {
  const { data } = await api.post<ValidateResponse>('/validate', { project_context });
  return data;
}

export async function runReadingsEndpoint(payload: {
  project_context: SharedProjectContext;
  requirement_id: string;
  action: 'generate' | 'evaluate' | 'decide';
  weights?: DecisionWeights;
  human_decision?: {
    selected_option: ReviewStatus;
    rationale: string;
    owner: string;
    custom_explanation?: string;
  };
}): Promise<ReadingsResponse> {
  const { data } = await api.post<ReadingsResponse>('/readings', payload);
  return data;
}

export async function reconcileReply(payload: {
  project_context: SharedProjectContext;
  reply_text: string;
}): Promise<ReconcileResponse> {
  const { data } = await api.post<ReconcileResponse>('/reconcile', payload);
  return data;
}

export async function runDiffGate(payload: {
  project_context: SharedProjectContext;
  action: 'compute' | 'apply_gate';
  gate_decision?: {
    action: GateAction;
    conflict_resolutions: Array<{
      conflict_id: string;
      resolution: ConflictResolutionAction;
      custom_merged_text?: string;
      rationale: string;
      owner: string;
    }>;
    approved_req_ids: string[];
    rejected_req_ids: string[];
    reviewer: string;
    note?: string;
  };
}): Promise<DiffResponse> {
  const { data } = await api.post<DiffResponse>('/diff', payload);
  return data;
}

export async function fetchApprovedBrief(payload: {
  project_context: SharedProjectContext;
  snapshot_version?: number | null;
  brief_overrides?: Record<string, string>;
}): Promise<BriefResponse> {
  const { data } = await api.post<BriefResponse>('/brief', payload);
  return data;
}
