import React from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type { ApprovalStatus, RequirementState } from '../types/briefready';

export const RequirementStateBadge: React.FC<{ state: RequirementState }> = ({ state }) => {
  const styles: Record<RequirementState, { cls: string; icon: React.ReactNode }> = {
    Confirmed: {
      cls: 'bg-emerald-50 text-emerald-800 border-emerald-200',
      icon: <CheckCircle2 className="w-3.5 h-3.5" />,
    },
    Unclear: {
      cls: 'bg-amber-50 text-amber-800 border-amber-200',
      icon: <HelpCircle className="w-3.5 h-3.5" />,
    },
    Missing: {
      cls: 'bg-slate-100 text-slate-700 border-slate-300',
      icon: <AlertTriangle className="w-3.5 h-3.5" />,
    },
    Conflict: {
      cls: 'bg-red-50 text-red-800 border-red-200',
      icon: <ShieldAlert className="w-3.5 h-3.5" />,
    },
  };
  const cfg = styles[state];
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs font-semibold rounded border ${cfg.cls}`}
    >
      {cfg.icon}
      <span>{state}</span>
    </span>
  );
};

export const ApprovalStatusBadge: React.FC<{ status: ApprovalStatus }> = ({ status }) => {
  const styles: Record<ApprovalStatus, { cls: string; icon: React.ReactNode; label: string }> = {
    Approved: {
      cls: 'bg-blue-50 text-blue-800 border-blue-200',
      icon: <ShieldCheck className="w-3.5 h-3.5" />,
      label: 'Approved',
    },
    Pending: {
      cls: 'bg-slate-100 text-slate-700 border-slate-200',
      icon: <Clock className="w-3.5 h-3.5" />,
      label: 'Pending Approval',
    },
    Rejected: {
      cls: 'bg-red-50 text-red-800 border-red-200',
      icon: <XCircle className="w-3.5 h-3.5" />,
      label: 'Rejected',
    },
    NeedsClarification: {
      cls: 'bg-teal-50 text-teal-800 border-teal-200',
      icon: <HelpCircle className="w-3.5 h-3.5" />,
      label: 'Needs Clarification',
    },
  };
  const cfg = styles[status];
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded border ${cfg.cls}`}
    >
      {cfg.icon}
      <span>{cfg.label}</span>
    </span>
  );
};

export const QuoteVerifiedBadge: React.FC<{ verified: boolean; state: RequirementState }> = ({
  verified,
  state,
}) => {
  if (state === 'Missing' && !verified) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded bg-slate-100 text-slate-600 border border-slate-200">
        Omitted in source
      </span>
    );
  }
  return verified ? (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded bg-teal-50 text-teal-800 border border-teal-200">
      <CheckCircle2 className="w-3.5 h-3.5" />
      <span>Quote Verified</span>
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-semibold rounded bg-red-50 text-red-800 border border-red-200">
      <AlertTriangle className="w-3.5 h-3.5" />
      <span>Unverified Quote (Flagged)</span>
    </span>
  );
};

export const ErrorAlert: React.FC<{ error: { code: string; message: string } | null }> = ({
  error,
}) => {
  if (!error) return null;
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900 flex items-start gap-3"
    >
      <AlertTriangle className="w-5 h-5 text-red-700 shrink-0 mt-0.5" />
      <div className="space-y-1">
        <div className="font-semibold">
          [{error.code}] {error.message}
        </div>
        {error.code === 'GEMINI_API_KEY_MISSING' && (
          <p className="text-xs text-red-800">
            Configure <code className="px-1 py-0.5 bg-red-100 rounded">GEMINI_API_KEY</code> in{' '}
            <code className="px-1 py-0.5 bg-red-100 rounded">backend/.env</code> and restart the
            FastAPI server, or load the Seed Demo Project from the Dashboard to test the deterministic
            decision loop.
          </p>
        )}
      </div>
    </div>
  );
};

export const EmptyProjectBanner: React.FC<{ onLoadDemo: () => void }> = ({ onLoadDemo }) => (
  <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-4">
    <h2 className="text-lg font-semibold text-slate-900">No Active Project Selected</h2>
    <p className="text-sm text-slate-600 max-w-xl mx-auto">
      Start by pasting raw client messages in New Project Intake (live Gemini analysis) or load the
      explicitly labeled Seed Demo Walkthrough to explore Two Readings, Conflict Cards, Scope Diff,
      and Decision Replay.
    </p>
    <div className="flex flex-wrap justify-center gap-3">
      <Link
        to="/intake"
        className="px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-medium hover:bg-blue-800"
      >
        New Project Intake
      </Link>
      <button
        type="button"
        onClick={onLoadDemo}
        className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-800 text-sm font-medium hover:bg-slate-50"
      >
        Load Seed Demo Project (Demo Data)
      </button>
    </div>
  </div>
);
