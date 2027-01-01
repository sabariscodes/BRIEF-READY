import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Loader2, MessageSquarePlus, ShieldAlert } from 'lucide-react';
import { extractApiError, reconcileReply } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { EmptyProjectBanner, ErrorAlert } from '../components/StatusBadges';
import type { ConflictCard } from '../types/briefready';

const SAMPLE_REPLY =
  'Actually, customers should track their previous orders in their accounts, and we also want automated email order receipts after checkout.';

export const UpdatesPage: React.FC = () => {
  const { activeProject, health, upsertProject, loadSeedDemo } = useProjectStore();
  const providerLabel =
    health?.llm_provider === 'groq'
      ? 'Groq'
      : health?.llm_provider === 'gemini'
        ? 'Gemini'
        : 'AI';
  const [replyText, setReplyText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [createdConflicts, setCreatedConflicts] = useState<ConflictCard[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [changesCount, setChangesCount] = useState<number | null>(null);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const handleReconcile = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setCreatedConflicts([]);
    setWarnings([]);
    setChangesCount(null);

    if (!replyText.trim()) {
      setError({
        code: 'EMPTY_REPLY',
        message: 'Enter a client reply or follow-up message to reconcile.',
      });
      return;
    }
    setLoading(true);
    try {
      const res = await reconcileReply({
        project_context: activeProject,
        reply_text: replyText,
      });
      upsertProject(res.project_context);
      setCreatedConflicts(res.conflicts_created);
      setWarnings(res.reply_quote_warnings);
      setChangesCount(res.proposed_changes_count);
      setReplyText('');
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Follow-Up Client Reply</h1>
        <p className="text-sm text-slate-600">
          Paste new client replies. Approved scope stays locked.
        </p>
      </div>

      <ErrorAlert error={error} />

      {changesCount !== null && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <div className="text-sm font-semibold text-slate-900">
            {changesCount} change(s) found for review
          </div>
          {createdConflicts.length > 0 && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-red-700 shrink-0" />
                <span>
                  <strong>{createdConflicts.length} Conflict Card(s)</strong> held to protect
                  prior approved scope.
                </span>
              </div>
              <Link
                to="/conflicts"
                className="inline-flex items-center gap-1 text-xs font-bold text-red-800 hover:underline shrink-0"
              >
                Review Conflicts <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          )}
          {warnings.length > 0 && (
            <ul className="list-disc pl-5 text-xs text-amber-800 space-y-1">
              {warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap gap-3 pt-1">
            {createdConflicts.length > 0 && (
              <Link
                to="/conflicts"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-red-700 text-white text-xs font-semibold hover:bg-red-800"
              >
                Review {createdConflicts.length} Conflict Card(s) <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            )}
            <Link
              to="/diff"
              className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold ${
                createdConflicts.length > 0
                  ? 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50'
                  : 'bg-blue-700 text-white hover:bg-blue-800'
              }`}
            >
              Next: Review Scope Diff <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      )}

      <form
        onSubmit={handleReconcile}
        className="bg-white border border-slate-200 rounded-xl p-6 space-y-4"
      >
        <div className="flex items-center justify-between">
          <label htmlFor="reply-text" className="text-xs font-semibold text-slate-700">
            Follow-Up Client Reply
          </label>
          <button
            type="button"
            onClick={() => setReplyText(SAMPLE_REPLY)}
            className="text-xs font-medium text-blue-700 hover:underline"
          >
            Insert Sample Reply
          </button>
        </div>
        <textarea
          id="reply-text"
          rows={5}
          value={replyText}
          onChange={(e) => setReplyText(e.target.value)}
          placeholder="Paste new client message, change request, or clarification reply..."
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
        />
        <div className="space-y-2">
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800 disabled:opacity-60"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <MessageSquarePlus className="w-4 h-4" />}
              <span>{loading ? 'Checking Reply...' : 'Check Reply for Changes'}</span>
            </button>
          </div>
          <p className="text-[11px] text-slate-500 text-right">
            Processed via {providerLabel}. Omit passwords or sensitive data.
          </p>
        </div>
      </form>

      <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">
          Client Message History ({activeProject.raw_inputs.length})
        </h3>
        <div className="space-y-2">
          {activeProject.raw_inputs.map((inp) => (
            <div key={inp.input_id} className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-sm">
              <div className="flex items-center justify-between text-xs text-slate-500 mb-1">
                <span className="font-mono font-bold text-slate-700">
                  {inp.input_id} ({inp.kind})
                </span>
                <span>{new Date(inp.created_at).toLocaleString()}</span>
              </div>
              <p className="text-slate-800">{inp.text}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
