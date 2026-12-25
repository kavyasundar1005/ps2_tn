import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Search } from 'lucide-react';
import { useAppState } from '../context/AppStateContext';
import { FRAUD_CATEGORIES } from '../data/mockData';
import {
  InvestigationStatusBadge,
  ProvenanceBadge,
} from '../components/ui/Badges';
import type { InvestigationStatus } from '../types/investigation';

export const ReviewFindingsPage: React.FC = () => {
  const { complaints, loading } = useAppState();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');

  const filtered = useMemo(() => {
    return complaints.filter((cmp) => {
      const q = search.trim().toLowerCase();
      const matchesSearch =
        !q ||
        cmp.ncrp_ack_no.toLowerCase().includes(q) ||
        (cmp.state_district || '').toLowerCase().includes(q) ||
        cmp.narrative_text.toLowerCase().includes(q);
      const matchesStatus =
        statusFilter === 'all' || cmp.processing_status === statusFilter;
      const activeCat = cmp.latest_verification?.final_category || '';
      const matchesCat =
        categoryFilter === 'all' || activeCat === categoryFilter;
      return matchesSearch && matchesStatus && matchesCat;
    });
  }, [complaints, search, statusFilter, categoryFilter]);

  const getCategoryLabel = (code: string) =>
    FRAUD_CATEGORIES.find((c) => c.code === code)?.label ?? code;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-zinc-900">Review Findings</h1>
        <p className="text-sm text-zinc-500">
          Inspect extracted digital indicators, review shared-indicator leads, and record binding officer verification.
        </p>
      </div>

      {/* Search & Filters */}
      <div className="grid grid-cols-1 gap-3 rounded-lg border border-zinc-200 bg-white p-4 md:grid-cols-3">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search Ack No., district, keyword..."
            className="w-full rounded-md border border-zinc-300 py-1.5 pl-9 pr-3 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-sm text-zinc-800"
        >
          <option value="all">All Statuses</option>
          <option value="ready_for_review">Awaiting Officer Review</option>
          <option value="processing">In Progress</option>
          <option value="verified">Officer Verified</option>
          <option value="closed">Closed</option>
        </select>

        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-sm text-zinc-800"
        >
          <option value="all">All Verified Categories</option>
          {FRAUD_CATEGORIES.map((cat) => (
            <option key={cat.code} value={cat.code}>
              {cat.label}
            </option>
          ))}
        </select>
      </div>

      {/* Findings Table */}
      <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-zinc-200 bg-zinc-50 text-xs uppercase tracking-wider text-zinc-500">
              <tr>
                <th className="px-5 py-3 font-medium">Complaint</th>
                <th className="px-5 py-3 font-medium">Classification</th>
                <th className="px-5 py-3 font-medium">Indicators &amp; Leads</th>
                <th className="px-5 py-3 font-medium">Website Inspection</th>
                <th className="px-5 py-3 font-medium">Verification Status</th>
                <th className="px-5 py-3 font-medium text-right">Investigation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-sm text-zinc-500">
                    Loading complaints from database...
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-sm text-zinc-500">
                    No complaints found. Upload a CSV/XLSX batch or adjust your filters.
                  </td>
                </tr>
              ) : (
                filtered.map((cmp) => (
                  <tr key={cmp.id} className="hover:bg-zinc-50">
                    <td className="px-5 py-4">
                      <div className="font-mono text-xs font-semibold text-zinc-900">
                        {cmp.ncrp_ack_no}
                      </div>
                      <div className="mt-0.5 text-xs text-zinc-500">
                        {cmp.state_district || 'District N/A'}
                        {cmp.amount_lost_inr !== null
                          ? ` • ₹${cmp.amount_lost_inr.toLocaleString('en-IN')}`
                          : ''}
                      </div>
                    </td>
                    <td className="px-5 py-4">
                      {cmp.latest_verification ? (
                        <>
                          <div className="text-xs font-medium text-zinc-900">
                            {getCategoryLabel(cmp.latest_verification.final_category)}
                          </div>
                          <div className="mt-1">
                            <ProvenanceBadge kind="officer_verified" />
                          </div>
                        </>
                      ) : (
                        <div className="text-xs text-zinc-500">
                          {cmp.reported_category || 'Pending Classification'}
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-4 font-mono text-xs text-zinc-700">
                      {cmp.indicator_count} indicators • {cmp.correlation_count} links
                    </td>
                    <td className="px-5 py-4">
                      <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-xs text-zinc-600">
                        Pending Phase 3
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <InvestigationStatusBadge
                        status={(cmp.processing_status as InvestigationStatus) || 'ready_for_review'}
                      />
                    </td>
                    <td className="px-5 py-4 text-right">
                      <Link
                        to={`/complaints/${cmp.id}`}
                        className="inline-flex items-center gap-1.5 rounded-md bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800"
                      >
                        Open Case <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
