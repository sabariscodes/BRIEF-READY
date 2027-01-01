import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { FilePlus2, Loader2 } from 'lucide-react';
import { analyzeRequest, extractApiError } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { ErrorAlert } from '../components/StatusBadges';

const SAMPLE_PROMPT =
  'Build a modern e-commerce website with a simple checkout process, secure payments, and fast delivery. Customers should browse products by category, add items to a cart, and get order confirmations. Launch target is 6 weeks.';

export const IntakePage: React.FC = () => {
  const navigate = useNavigate();
  const { activeProject, health, upsertProject, loadSeedDemo } = useProjectStore();
  const providerLabel =
    health?.llm_provider === 'groq'
      ? 'Groq'
      : health?.llm_provider === 'gemini'
        ? 'Gemini'
        : 'AI';

  const [projectName, setProjectName] = useState('E-Commerce Storefront MVP');
  const [clientName, setClientName] = useState('Acme Retail');
  const [rawText, setRawText] = useState('');
  const [appendToCurrent, setAppendToCurrent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setWarnings([]);

    if (!rawText.trim()) {
      setError({
        code: 'EMPTY_INPUT',
        message: 'Paste unstructured client requirements before running extraction.',
      });
      return;
    }

    setLoading(true);
    try {
      const targetExisting = appendToCurrent && activeProject ? activeProject : null;
      const projectId =
        targetExisting?.project_id || `proj-${Date.now().toString(36)}`;
      const res = await analyzeRequest({
        project_id: projectId,
        project_name: targetExisting ? targetExisting.name : projectName.trim() || 'Untitled Project',
        client_name: targetExisting ? targetExisting.client_name : clientName.trim() || 'Client',
        raw_text: rawText,
        existing_context: targetExisting,
      });
      upsertProject(res.project_context);
      setWarnings(res.warnings);
      navigate('/analysis');
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">New Project Intake</h1>
        <p className="text-sm text-slate-600">
          Paste client notes to extract requirements and verify quotes.
        </p>
      </div>

      <ErrorAlert error={error} />

      {warnings.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 space-y-1">
          <div className="font-semibold">Extraction Warnings</div>
          <ul className="list-disc pl-5 text-xs space-y-1">
            {warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="bg-white border border-slate-200 rounded-xl p-6 space-y-5"
      >
        {activeProject && (
          <label className="flex items-center gap-2 text-sm text-slate-700 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
            <input
              type="checkbox"
              checked={appendToCurrent}
              onChange={(e) => setAppendToCurrent(e.target.checked)}
              className="rounded border-slate-300 text-blue-700"
            />
            <span>
              Add to <strong>{activeProject.name}</strong>
            </span>
          </label>
        )}

        {!appendToCurrent && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="project-name" className="block text-xs font-semibold text-slate-700 mb-1">
                Project Name
              </label>
              <input
                id="project-name"
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label htmlFor="client-name" className="block text-xs font-semibold text-slate-700 mb-1">
                Client / Stakeholder Name
              </label>
              <input
                id="client-name"
                type="text"
                value={clientName}
                onChange={(e) => setClientName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
          </div>
        )}

        <div>
          <div className="flex items-center justify-between mb-1">
            <label htmlFor="raw-client-text" className="block text-xs font-semibold text-slate-700">
              Unstructured Client Text
            </label>
            <button
              type="button"
              onClick={() => setRawText(SAMPLE_PROMPT)}
              className="text-xs font-medium text-blue-700 hover:underline"
            >
              Insert Sample Client Text
            </button>
          </div>
          <textarea
            id="raw-client-text"
            rows={7}
            value={rawText}
            onChange={(e) => setRawText(e.target.value)}
            placeholder="Paste emails, chats, or meeting notes..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600 font-sans"
          />
        </div>

        <div className="space-y-2 pt-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => {
                loadSeedDemo();
                navigate('/analysis');
              }}
              className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Load Demo Project
            </button>

            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800 disabled:opacity-60"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FilePlus2 className="w-4 h-4" />}
              <span>{loading ? `Extracting with ${providerLabel}...` : 'Extract Requirements'}</span>
            </button>
          </div>
          <p className="text-[11px] text-slate-500 text-right">
            Processed via {providerLabel}. Omit passwords or sensitive data.
          </p>
        </div>
      </form>
    </div>
  );
};
