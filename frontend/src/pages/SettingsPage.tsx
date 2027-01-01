import React, { useEffect, useState } from 'react';
import { RefreshCw, Settings, Trash2 } from 'lucide-react';
import { useProjectStore } from '../context/ProjectContext';
import { isAiProviderConfigured, isServerOnline } from '../utils/healthStatus';

export const SettingsPage: React.FC = () => {
  const {
    activeProject,
    health,
    upsertProject,
    deleteProject,
    loadSeedDemo,
    refreshHealth,
  } = useProjectStore();
  const [nameDraft, setNameDraft] = useState(activeProject?.name || '');
  const [clientDraft, setClientDraft] = useState(activeProject?.client_name || '');
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    setNameDraft(activeProject?.name || '');
    setClientDraft(activeProject?.client_name || '');
    setSavedMsg(null);
  }, [activeProject?.project_id, activeProject?.name, activeProject?.client_name]);

  const handleSaveMeta = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    upsertProject({
      ...activeProject,
      name: nameDraft.trim() || activeProject.name,
      client_name: clientDraft.trim() || activeProject.client_name,
      updated_at: new Date().toISOString(),
    });
    setSavedMsg('Project details saved.');
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <Settings className="w-6 h-6 text-slate-700" />
          <span>Project Settings</span>
        </h1>
        <p className="text-sm text-slate-600">
          Project details, demo data, and connection status.
        </p>
      </div>

      {/* Connection & AI Provider Status */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Connection Status</h3>
          <button
            type="button"
            onClick={() => void refreshHealth()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
            <div className="text-slate-500">Server</div>
            <div className="font-bold text-slate-900 mt-0.5">
              {isServerOnline(health) ? 'Online' : 'Offline'}
            </div>
          </div>
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
            <div className="text-slate-500">AI Provider</div>
            <div className="font-bold text-slate-900 mt-0.5">
              {isAiProviderConfigured(health)
                ? health?.llm_provider === 'groq'
                  ? 'Groq Connected'
                  : 'Gemini Connected'
                : 'Not Configured'}
            </div>
          </div>
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
            <div className="text-slate-500">Model</div>
            <div className="font-mono font-bold text-slate-900 mt-0.5">
              {health?.llm_model || health?.gemini_model || 'openai/gpt-oss-120b'}
            </div>
          </div>
        </div>
        <p className="text-xs text-slate-500">API keys stay on the server.</p>
      </div>

      {/* Active Project Settings */}
      {activeProject && (
        <form onSubmit={handleSaveMeta} className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-semibold text-slate-900">Active Project Metadata</h3>
          {savedMsg && <div className="text-xs text-emerald-700 font-medium">{savedMsg}</div>}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Project Name</label>
              <input
                type="text"
                value={nameDraft}
                onChange={(e) => setNameDraft(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Client Name</label>
              <input
                type="text"
                value={clientDraft}
                onChange={(e) => setClientDraft(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <button
              type="button"
              onClick={() => deleteProject(activeProject.project_id)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-red-200 bg-red-50 text-red-800 text-xs font-semibold hover:bg-red-100"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete Project
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800"
            >
              Save Project Settings
            </button>
          </div>
        </form>
      )}

      <div className="bg-white border border-slate-200 rounded-xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Demo Project</h3>
          <p className="text-xs text-slate-600">Sample checkout project for quick testing.</p>
        </div>
        <button
          type="button"
          onClick={() => loadSeedDemo()}
          className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-800 hover:bg-slate-50"
        >
          Load Seed Demo Project
        </button>
      </div>
    </div>
  );
};
