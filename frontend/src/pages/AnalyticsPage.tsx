import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, ArrowRightLeft, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import type { AnalyticsOverview } from '../types';
import { StatusBadge } from '../components/StatusBadge';

export const AnalyticsPage: React.FC = () => {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .getAnalyticsOverview()
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  if (loading || !data) {
    return <div className="text-sm text-slate-500 py-8">Loading AI usage analytics...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">AI Usage &amp; Analytics</h1>
          <p className="text-sm text-slate-500 dark:text-zinc-400 mt-1">
            Live telemetry from recorded provider API calls, reported token usage, failures, and automatic fallback events.
          </p>
        </div>
        <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 text-xs font-semibold">
          <ShieldCheck className="h-4 w-4" />
          Mode: {data.routing_mode} • {data.free_only_mode ? 'Free-Only Enforced' : 'Custom'}
        </div>
      </div>

      {/* Provider Requests Chart */}
      <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6">
        <h2 className="text-sm font-semibold mb-4 flex items-center gap-2">
          <Activity className="h-4 w-4 text-indigo-500" /> Requests by Provider &amp; Model
        </h2>
        {data.provider_usage.length === 0 ? (
          <p className="text-xs text-slate-500 py-10 text-center">
            No AI requests recorded yet. Generate a lecture summary, quiz, or study material to see usage metrics.
          </p>
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.provider_usage}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="provider_name" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="successful_requests" fill="#10B981" name="Successful" radius={[4, 4, 0, 0]} />
                <Bar dataKey="failed_requests" fill="#F43F5E" name="Failed" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Provider Usage Table */}
      <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 dark:border-zinc-800 text-sm font-semibold">
          Model Usage Breakdown
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 dark:bg-zinc-800/60 text-slate-500">
              <tr>
                <th className="px-6 py-3 font-medium">Provider</th>
                <th className="px-6 py-3 font-medium">Model</th>
                <th className="px-6 py-3 font-medium">Requests</th>
                <th className="px-6 py-3 font-medium">Tokens Consumed</th>
                <th className="px-6 py-3 font-medium">Failed</th>
                <th className="px-6 py-3 font-medium">Fallbacks</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-zinc-800">
              {data.provider_usage.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-8 text-center text-slate-400">
                    No usage recorded yet.
                  </td>
                </tr>
              ) : (
                data.provider_usage.map((row, idx) => (
                  <tr key={idx}>
                    <td className="px-6 py-3 font-semibold capitalize">{row.provider_name}</td>
                    <td className="px-6 py-3 font-mono text-[11px]">{row.model_name}</td>
                    <td className="px-6 py-3">{row.requests_made}</td>
                    <td className="px-6 py-3">
                      {row.tokens_consumed !== null ? row.tokens_consumed.toLocaleString() : 'Not reported by provider'}
                    </td>
                    <td className="px-6 py-3 text-rose-600">{row.failed_requests}</td>
                    <td className="px-6 py-3 text-amber-600">{row.fallback_requests}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Fallback Events & Provider Health */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 space-y-3">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <ArrowRightLeft className="h-4 w-4 text-amber-500" /> Fallback Events
          </h2>
          {data.fallback_events.length === 0 ? (
            <p className="text-xs text-slate-500 py-6 text-center">No provider fallback events triggered.</p>
          ) : (
            <div className="space-y-2">
              {data.fallback_events.map((ev) => (
                <div key={ev.id} className="p-3 rounded-xl bg-slate-50 dark:bg-zinc-800/60 text-xs flex justify-between gap-2">
                  <div>
                    <span className="font-semibold">{ev.from_provider || 'primary'}</span> →{' '}
                    <span className="font-semibold text-indigo-600">{ev.to_provider}</span> ({ev.operation})
                    <div className="text-[11px] text-slate-400 mt-0.5">{new Date(ev.timestamp).toLocaleString()}</div>
                  </div>
                  <StatusBadge status={ev.success ? 'completed' : 'failed'} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 space-y-3">
          <h2 className="text-sm font-semibold">Provider Health &amp; Free Quota Notes</h2>
          <div className="space-y-2.5">
            {data.provider_health.map((ph) => (
              <div key={ph.provider_name} className="p-3 rounded-xl border border-slate-100 dark:border-zinc-800 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{ph.display_name}</span>
                  <StatusBadge status={ph.status} />
                </div>
                {ph.free_tier_info?.daily_free_neurons ? (
                  <div className="text-[11px] text-slate-500 mt-1">
                    Free allowance: {String(ph.free_tier_info.daily_free_neurons)} Neurons/day
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
