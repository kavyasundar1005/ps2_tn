import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Clock, FileSpreadsheet, ShieldAlert } from 'lucide-react';
import { useAppState } from '../context/AppStateContext';
import { FRAUD_CATEGORIES } from '../data/mockData';
import {
  InvestigationStatusBadge,
  ProvenanceBadge,
} from '../components/ui/Badges';
import type { InvestigationStatus } from '../types/investigation';

export const HomePage: React.FC = () => {
  const { complaints, uploadBatches, loading, backendError } = useAppState();

  const totalComplaints = complaints.length;
  const inProgress = complaints.filter(
    (c) => c.processing_status === 'processing' || c.processing_status === 'new'
  ).length;
  const awaitingReview = complaints.filter(
    (c) => c.processing_status === 'ready_for_review'
  ).length;
  const verifiedCount = complaints.filter(
    (c) => c.processing_status === 'verified' || c.processing_status === 'closed'
  ).length;

  const totalIndicators = complaints.reduce((acc, c) => acc + c.indicator_count, 0);
  const totalCorrelations = complaints.reduce((acc, c) => acc + c.correlation_count, 0);

  const getCategoryName = (code: string) =>
    FRAUD_CATEGORIES.find((f) => f.code === code)?.label ?? code;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold text-zinc-900">
            Operations Overview
          </h1>
          <p className="text-sm text-zinc-500">
            NCRP complaint intake, deterministic indicator extraction, and officer verification queue.
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            to="/upload"
            className="rounded-md border border-zinc-300 bg-white px-3.5 py-2 text-sm font-medium text-zinc-800 hover:bg-zinc-50"
          >
            Upload NCRP Batch
          </Link>
          <Link
            to="/review"
            className="rounded-md bg-zinc-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-zinc-800"
          >
            Review Findings ({awaitingReview})
          </Link>
        </div>
      </div>

      {backendError && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          Backend connection error: {backendError}
        </div>
      )}

      {/* Summary Metrics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-zinc-200 bg-white p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">
            Total Complaints Received
          </div>
          <div className="mt-2 text-2xl font-semibold text-zinc-900">
            {loading ? '—' : totalComplaints}
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            Across {uploadBatches.length} NCRP upload batches
          </div>
        </div>

        <div className="rounded-lg border border-zinc-200 bg-white p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">
            Investigations in Progress
          </div>
          <div className="mt-2 text-2xl font-semibold text-zinc-900">
            {loading ? '—' : inProgress}
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            {totalIndicators} indicators • {totalCorrelations} lead links
          </div>
        </div>

        <div className="rounded-lg border border-zinc-200 bg-white p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">
            Awaiting Officer Review
          </div>
          <div className="mt-2 text-2xl font-semibold text-amber-700">
            {loading ? '—' : awaitingReview}
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            Mandatory human verification pending
          </div>
        </div>

        <div className="rounded-lg border border-zinc-200 bg-white p-5">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">
            Officer Verified / Closed
          </div>
          <div className="mt-2 text-2xl font-semibold text-emerald-700">
            {loading ? '—' : verifiedCount}
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            Final classification recorded
          </div>
        </div>
      </div>

      {/* Risk Distribution (Pending Phase 4) + Recent Uploads */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="rounded-lg border border-zinc-200 bg-white p-5">
          <div className="flex items-center justify-between border-b border-zinc-100 pb-3">
            <h2 className="text-sm font-semibold text-zinc-900">
              Risk Distribution
            </h2>
            <ShieldAlert className="h-4 w-4 text-zinc-400" />
          </div>
          <div className="mt-4 rounded border border-zinc-200 bg-zinc-50 p-4 text-xs text-zinc-600">
            <div className="font-semibold text-zinc-800">
              Pending Phase 4 (Risk Scoring Engine)
            </div>
            <p className="mt-1 leading-relaxed">
              Deterministic risk scoring requires Website Inspection and Domain/Payment
              Intelligence (Phase 3–4). Currently showing live intake counts:{' '}
              <span className="font-mono font-semibold">{totalComplaints}</span>{' '}
              complaints,{' '}
              <span className="font-mono font-semibold">{totalIndicators}</span>{' '}
              extracted indicators.
            </p>
          </div>
        </section>

        <section className="rounded-lg border border-zinc-200 bg-white p-5 lg:col-span-2">
          <div className="flex items-center justify-between border-b border-zinc-100 pb-3">
            <h2 className="text-sm font-semibold text-zinc-900">
              Recent NCRP Uploads
            </h2>
            <Link
              to="/upload"
              className="text-xs font-medium text-zinc-700 hover:text-zinc-900"
            >
              Manage uploads →
            </Link>
          </div>
          {uploadBatches.length === 0 ? (
            <p className="mt-4 text-xs text-zinc-500">
              No NCRP batches uploaded yet. Upload a CSV or XLSX file to begin.
            </p>
          ) : (
            <div className="mt-3 divide-y divide-zinc-100">
              {uploadBatches.slice(0, 5).map((batch) => (
                <div
                  key={batch.id}
                  className="flex flex-col justify-between gap-2 py-3 sm:flex-row sm:items-center"
                >
                  <div className="flex items-start gap-3">
                    <FileSpreadsheet className="mt-0.5 h-4 w-4 text-zinc-500" />
                    <div>
                      <div className="font-mono text-xs font-medium text-zinc-900">
                        {batch.original_filename}
                      </div>
                      <div className="text-xs text-zinc-500">
                        {new Date(batch.created_at).toLocaleString()} • {batch.total_rows} rows
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 text-xs">
                    <span className="font-mono text-zinc-700">
                      {batch.imported_count} imported / {batch.invalid_count} invalid / {batch.duplicate_count} dup
                    </span>
                    <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-medium uppercase text-emerald-800">
                      {batch.processing_status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Recent Investigation Activity */}
      <section className="rounded-lg border border-zinc-200 bg-white">
        <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-zinc-500" />
            <h2 className="text-sm font-semibold text-zinc-900">
              Recent Investigation Activity
            </h2>
          </div>
          <Link
            to="/review"
            className="text-xs font-medium text-zinc-700 hover:text-zinc-900"
          >
            View all complaints →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-zinc-200 bg-zinc-50 text-xs uppercase tracking-wider text-zinc-500">
              <tr>
                <th className="px-5 py-3 font-medium">NCRP Ack No.</th>
                <th className="px-5 py-3 font-medium">District</th>
                <th className="px-5 py-3 font-medium">Classification</th>
                <th className="px-5 py-3 font-medium">Indicators / Leads</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {complaints.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-xs text-zinc-500">
                    No complaints in database yet. Use Upload Complaints to import NCRP CSV/XLSX data.
                  </td>
                </tr>
              ) : (
                complaints.slice(0, 10).map((cmp) => (
                  <tr key={cmp.id} className="hover:bg-zinc-50">
                    <td className="px-5 py-3.5 font-mono text-xs font-semibold text-zinc-900">
                      {cmp.ncrp_ack_no}
                    </td>
                    <td className="px-5 py-3.5 text-xs text-zinc-600">
                      {cmp.state_district || '—'}
                    </td>
                    <td className="px-5 py-3.5">
                      {cmp.latest_verification ? (
                        <>
                          <div className="text-xs font-medium text-zinc-900">
                            {getCategoryName(cmp.latest_verification.final_category)}
                          </div>
                          <div className="mt-1">
                            <ProvenanceBadge kind="officer_verified" />
                          </div>
                        </>
                      ) : (
                        <div className="text-xs text-zinc-500">
                          {cmp.reported_category || 'Pending Verification'}
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-zinc-700">
                      {cmp.indicator_count} ind / {cmp.correlation_count} links
                    </td>
                    <td className="px-5 py-3.5">
                      <InvestigationStatusBadge
                        status={(cmp.processing_status as InvestigationStatus) || 'ready_for_review'}
                      />
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <Link
                        to={`/complaints/${cmp.id}`}
                        className="inline-flex items-center gap-1 rounded border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-100"
                      >
                        Inspect <ArrowRight className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
