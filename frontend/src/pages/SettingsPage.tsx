import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  RefreshCw,
  Save,
  ShieldCheck,
  Trash2,
  Zap,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { ProviderModel, ProviderStatus } from '../types';
import { StatusBadge } from '../components/StatusBadge';

interface CardDraft {
  enabled: boolean;
  api_key: string;
  showKey: boolean;
  account_id: string;
  selected_model: string;
  manual_model_id: string;
  allow_unverified_models: boolean;
  models: ProviderModel[];
  saving: boolean;
  testing: boolean;
}

export const SettingsPage: React.FC = () => {
  const { refreshUser } = useAuth();
  const { showToast } = useToast();

  const [loading, setLoading] = useState(true);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [routingMode, setRoutingMode] = useState<'automatic' | 'manual' | 'fallback'>('automatic');
  const [primaryProvider, setPrimaryProvider] = useState<string>('');
  const [freeOnlyMode, setFreeOnlyMode] = useState<boolean>(true);
  const [savingRouting, setSavingRouting] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, CardDraft>>({});

  const initDrafts = (list: ProviderStatus[]) => {
    const next: Record<string, CardDraft> = {};
    list.forEach((p) => {
      next[p.provider_name] = {
        enabled: p.enabled,
        api_key: '',
        showKey: false,
        account_id: p.account_id || '',
        selected_model: p.selected_model || p.default_models[0]?.id || '',
        manual_model_id: p.manual_model_id || '',
        allow_unverified_models: p.allow_unverified_models,
        models: p.default_models,
        saving: false,
        testing: false,
      };
    });
    setDrafts(next);
  };

  const loadSettings = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getProviders();
      setProviders(res.providers);
      setRoutingMode(res.routing_mode);
      setPrimaryProvider(res.primary_provider || '');
      setFreeOnlyMode(res.free_only_mode);
      initDrafts(res.providers);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load settings', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const updateDraft = (name: string, patch: Partial<CardDraft>) => {
    setDrafts((prev) => ({
      ...prev,
      [name]: { ...prev[name], ...patch },
    }));
  };

  const handleSaveRouting = async () => {
    setSavingRouting(true);
    try {
      await api.updateRouting({
        routing_mode: routingMode,
        primary_provider: primaryProvider || null,
        free_only_mode: freeOnlyMode,
      });
      await refreshUser();
      showToast('AI routing preferences updated.', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save routing settings', 'error');
    } finally {
      setSavingRouting(false);
    }
  };

  const handleSaveProvider = async (name: string) => {
    const d = drafts[name];
    if (!d) return;
    updateDraft(name, { saving: true });
    try {
      const updated = await api.saveProvider({
        provider_name: name,
        enabled: d.enabled,
        api_key: d.api_key.trim() ? d.api_key.trim() : undefined,
        account_id: d.account_id,
        selected_model: d.selected_model,
        manual_model_id: d.manual_model_id,
        allow_unverified_models: d.allow_unverified_models,
      });
      setProviders((prev) => prev.map((p) => (p.provider_name === name ? updated : p)));
      updateDraft(name, { api_key: '', showKey: false, saving: false });
      showToast(`${updated.display_name} configuration saved and encrypted.`, 'success');
    } catch (err) {
      updateDraft(name, { saving: false });
      showToast(err instanceof Error ? err.message : 'Save failed', 'error');
    }
  };

  const handleTestProvider = async (name: string) => {
    const d = drafts[name];
    if (!d) return;
    updateDraft(name, { testing: true });
    try {
      // Save unsaved draft key/model first if user typed one before clicking Test
      if (d.api_key.trim() || d.account_id) {
        await api.saveProvider({
          provider_name: name,
          enabled: true,
          api_key: d.api_key.trim() || undefined,
          account_id: d.account_id || undefined,
          selected_model: d.selected_model,
          manual_model_id: d.manual_model_id,
          allow_unverified_models: d.allow_unverified_models,
        });
      }
      const res = await api.testProvider(name);
      setProviders((prev) => prev.map((p) => (p.provider_name === name ? res.provider : p)));
      updateDraft(name, {
        api_key: '',
        enabled: res.provider.enabled,
        models: res.models.length ? res.models : d.models,
        selected_model: res.provider.selected_model || d.selected_model,
        testing: false,
      });
      showToast(res.message, res.connected ? 'success' : 'error');
    } catch (err) {
      updateDraft(name, { testing: false });
      showToast(err instanceof Error ? err.message : 'Connection test failed', 'error');
    }
  };

  const handleDeleteCredentials = async (name: string, displayName: string) => {
    try {
      const updated = await api.deleteProviderCredentials(name);
      setProviders((prev) => prev.map((p) => (p.provider_name === name ? updated : p)));
      updateDraft(name, { enabled: false, api_key: '', account_id: '' });
      showToast(`Removed stored credentials for ${displayName}.`, 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to remove credentials', 'error');
    }
  };

  if (loading) {
    return <div className="text-sm text-slate-500 py-10">Loading AI Provider Settings...</div>;
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">AI Provider Settings</h1>
        <p className="text-sm text-slate-500 dark:text-zinc-400 mt-1">
          Configure your free-tier cloud LLM keys securely. Keys are encrypted at rest on the backend and never stored in browser storage.
        </p>
      </div>

      {/* Mode & Free-Only Policy Card */}
      <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold flex items-center gap-2">
              <Zap className="h-4 w-4 text-indigo-600" />
              Intelligent AI Provider Router
            </h2>
            <p className="text-xs text-slate-500 dark:text-zinc-400 mt-0.5">
              Choose how requests select and fail over between configured free-tier providers.
            </p>
          </div>
          <button
            onClick={handleSaveRouting}
            disabled={savingRouting}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-xs font-semibold cursor-pointer"
          >
            <Save className="h-3.5 w-3.5" />
            {savingRouting ? 'Saving...' : 'Save Routing Mode'}
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {[
            {
              id: 'automatic' as const,
              title: 'Mode A — Automatic',
              desc: 'Automatically selects the fastest healthy free-tier provider and retries alternatives on rate limits.',
            },
            {
              id: 'manual' as const,
              title: 'Mode B — Manual',
              desc: 'Strictly uses only your chosen primary provider and model without automatic switching.',
            },
            {
              id: 'fallback' as const,
              title: 'Mode C — Fallback',
              desc: 'Starts with your chosen primary provider, then automatically falls back to other eligible providers.',
            },
          ].map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setRoutingMode(m.id)}
              className={`text-left p-4 rounded-xl border transition-all cursor-pointer ${
                routingMode === m.id
                  ? 'border-indigo-600 bg-indigo-50/70 dark:bg-indigo-950/40 dark:border-indigo-500'
                  : 'border-slate-200 dark:border-zinc-800 hover:border-slate-300 dark:hover:border-zinc-700'
              }`}
            >
              <div className="text-sm font-semibold">{m.title}</div>
              <p className="text-xs text-slate-500 dark:text-zinc-400 mt-1">{m.desc}</p>
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-100 dark:border-zinc-800">
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
              Primary Provider {(routingMode === 'manual' || routingMode === 'fallback') && '(Required)'}
            </label>
            <select
              value={primaryProvider}
              onChange={(e) => setPrimaryProvider(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
            >
              <option value="">Auto-select best configured provider</option>
              {providers.map((p) => (
                <option key={p.provider_name} value={p.provider_name}>
                  {p.display_name} ({p.status.replace(/_/g, ' ')})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center justify-between p-3.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-900">
            <div className="pr-3">
              <div className="text-xs font-semibold text-emerald-900 dark:text-emerald-200 flex items-center gap-1.5">
                <ShieldCheck className="h-4 w-4" />
                Zero-Cost Free-Only Enforcement
              </div>
              <p className="text-[11px] text-emerald-800/80 dark:text-emerald-300/80 mt-0.5">
                Blocks paid models and unverified endpoints unless explicitly approved per provider.
              </p>
            </div>
            <input
              type="checkbox"
              checked={freeOnlyMode}
              onChange={(e) => setFreeOnlyMode(e.target.checked)}
              className="h-4 w-4 accent-emerald-600 cursor-pointer"
            />
          </div>
        </div>
      </div>

      {/* Provider Selection Summary Table */}
      <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 dark:border-zinc-800 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Provider Matrix</h2>
          <button
            onClick={loadSettings}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-zinc-300 hover:text-indigo-600 cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 dark:bg-zinc-800/60 text-slate-500 dark:text-zinc-400">
              <tr>
                <th className="px-6 py-3 font-medium">Provider</th>
                <th className="px-6 py-3 font-medium">Active Model</th>
                <th className="px-6 py-3 font-medium">Free-Tier Availability</th>
                <th className="px-6 py-3 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-zinc-800">
              {providers.map((p) => {
                const activeModel = p.manual_model_id || p.selected_model || 'None selected';
                const freeAvail = p.free_tier_info?.free_tier_available === false ? 'Limited / Unverified Credits' : 'Free Tier Eligible';
                return (
                  <tr key={p.provider_name}>
                    <td className="px-6 py-3 font-medium">{p.display_name}</td>
                    <td className="px-6 py-3 font-mono text-[11px]">{activeModel}</td>
                    <td className="px-6 py-3 text-slate-600 dark:text-zinc-300">{freeAvail}</td>
                    <td className="px-6 py-3">
                      <StatusBadge status={p.status} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Individual Provider Configuration Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {providers.map((p) => {
          const d = drafts[p.provider_name];
          if (!d) return null;
          const freeNote = String(p.free_tier_info?.notes || '');
          const isLimitedHF = p.provider_name === 'huggingface';

          return (
            <div
              key={p.provider_name}
              className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6 flex flex-col justify-between gap-4"
            >
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-base font-semibold">{p.display_name}</h3>
                      <a
                        href={p.website_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-slate-400 hover:text-indigo-600"
                        title="Open provider console"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    </div>
                    <div className="mt-1.5 flex items-center gap-2 flex-wrap">
                      <StatusBadge status={p.status} />
                      {p.last_connected_at && (
                        <span className="text-[11px] text-slate-400">
                          Last connected: {new Date(p.last_connected_at).toLocaleString()}
                        </span>
                      )}
                    </div>
                  </div>

                  <label className="inline-flex items-center gap-2 cursor-pointer text-xs font-medium">
                    <input
                      type="checkbox"
                      checked={d.enabled}
                      onChange={(e) => updateDraft(p.provider_name, { enabled: e.target.checked })}
                      className="h-4 w-4 accent-indigo-600"
                    />
                    Enabled
                  </label>
                </div>

                {/* Free Tier Availability Banner */}
                {freeNote && (
                  <div
                    className={`rounded-xl p-3 text-xs flex items-start gap-2 ${
                      isLimitedHF
                        ? 'bg-amber-50 text-amber-900 border border-amber-200 dark:bg-amber-950/30 dark:text-amber-200 dark:border-amber-900'
                        : 'bg-slate-50 text-slate-600 border border-slate-200/80 dark:bg-zinc-800/60 dark:text-zinc-300 dark:border-zinc-700'
                    }`}
                  >
                    {isLimitedHF ? (
                      <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                    )}
                    <span>{freeNote}</span>
                  </div>
                )}

                {/* API Key Input */}
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-xs font-medium text-slate-700 dark:text-zinc-300 flex items-center gap-1.5">
                      <KeyRound className="h-3.5 w-3.5 text-slate-400" />
                      API Key / Token
                    </label>
                    {p.has_api_key && (
                      <span className="text-[11px] font-mono text-emerald-600 dark:text-emerald-400">
                        Saved: {p.masked_api_key}
                      </span>
                    )}
                  </div>
                  <div className="relative">
                    <input
                      type={d.showKey ? 'text' : 'password'}
                      value={d.api_key}
                      onChange={(e) => updateDraft(p.provider_name, { api_key: e.target.value })}
                      placeholder={p.has_api_key ? 'Enter new key to rotate / replace...' : 'Paste your API key...'}
                      autoComplete="off"
                      className="w-full pr-10 pl-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 font-mono"
                    />
                    <button
                      type="button"
                      onClick={() => updateDraft(p.provider_name, { showKey: !d.showKey })}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                      aria-label={d.showKey ? 'Hide key' : 'Show key'}
                    >
                      {d.showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>

                {/* Cloudflare Account ID */}
                {p.requires_account_id && (
                  <div>
                    <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
                      Cloudflare Account ID
                    </label>
                    <input
                      type="text"
                      value={d.account_id}
                      onChange={(e) => updateDraft(p.provider_name, { account_id: e.target.value })}
                      placeholder="32-character Cloudflare Account ID"
                      className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 font-mono"
                    />
                  </div>
                )}

                {/* Model Select + Manual Model ID */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
                      Available Model
                    </label>
                    <select
                      value={d.selected_model}
                      onChange={(e) => updateDraft(p.provider_name, { selected_model: e.target.value })}
                      className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
                    >
                      {d.models.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.is_free_verified ? '✓ [Free] ' : '⚠ [Unverified] '}
                          {m.id}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
                      Manual Model ID (Optional)
                    </label>
                    <input
                      type="text"
                      value={d.manual_model_id}
                      onChange={(e) => updateDraft(p.provider_name, { manual_model_id: e.target.value })}
                      placeholder="Override model ID..."
                      className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 font-mono"
                    />
                  </div>
                </div>

                {/* Unverified Model Approval */}
                <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-zinc-400 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={d.allow_unverified_models}
                    onChange={(e) =>
                      updateDraft(p.provider_name, { allow_unverified_models: e.target.checked })
                    }
                    className="h-3.5 w-3.5 accent-amber-600"
                  />
                  <span>Allow unverified-pricing models for this provider (requires my explicit approval)</span>
                </label>

                {p.last_error && (
                  <div className="rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 p-2.5 text-xs text-rose-700 dark:text-rose-300">
                    {p.last_error}
                  </div>
                )}
              </div>

              {/* Action Buttons */}
              <div className="pt-3 border-t border-slate-100 dark:border-zinc-800 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleTestProvider(p.provider_name)}
                    disabled={d.testing}
                    className="px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 hover:bg-slate-50 dark:hover:bg-zinc-800 text-xs font-semibold cursor-pointer disabled:opacity-50"
                  >
                    {d.testing ? 'Testing...' : 'Test Connection'}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSaveProvider(p.provider_name)}
                    disabled={d.saving}
                    className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
                  >
                    {d.saving ? 'Saving...' : 'Save Configuration'}
                  </button>
                </div>

                {p.has_api_key && (
                  <button
                    type="button"
                    onClick={() => handleDeleteCredentials(p.provider_name, p.display_name)}
                    className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 cursor-pointer"
                    title="Delete stored credentials"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
