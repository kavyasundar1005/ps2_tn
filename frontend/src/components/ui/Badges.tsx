import React from 'react';
import type {
  BlacklistOutcome,
  InspectionOutcome,
  InvestigationStatus,
  LocalIntelStatus,
  RiskLevel,
} from '../../types/investigation';

const RISK_STYLES: Record<RiskLevel, string> = {
  critical: 'bg-rose-50 text-rose-800 border-rose-200',
  high: 'bg-amber-50 text-amber-800 border-amber-200',
  medium: 'bg-stone-100 text-stone-800 border-stone-300',
  low: 'bg-emerald-50 text-emerald-800 border-emerald-200',
};

export const RiskBadge: React.FC<{ level: RiskLevel; score?: number }> = ({
  level,
  score,
}) => (
  <span
    className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-semibold uppercase tracking-wide ${RISK_STYLES[level]}`}
  >
    <span>{level}</span>
    {score !== undefined && <span className="font-mono text-[11px]">({score}/100)</span>}
  </span>
);

const STATUS_LABELS: Record<InvestigationStatus, { label: string; cls: string }> = {
  new: { label: 'New', cls: 'bg-stone-100 text-stone-700 border-stone-200' },
  processing: { label: 'In Progress', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  ready_for_review: {
    label: 'Awaiting Officer Review',
    cls: 'bg-zinc-900 text-white border-zinc-900',
  },
  verified: { label: 'Officer Verified', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200' },
  closed: { label: 'Closed', cls: 'bg-stone-200 text-stone-700 border-stone-300' },
};

export const InvestigationStatusBadge: React.FC<{ status: InvestigationStatus }> = ({
  status,
}) => {
  const cfg = STATUS_LABELS[status];
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${cfg.cls}`}
    >
      {cfg.label}
    </span>
  );
};

const LOCAL_INTEL_MAP: Record<LocalIntelStatus, { label: string; cls: string }> = {
  new: { label: 'New', cls: 'bg-stone-100 text-stone-700 border-stone-200' },
  previously_reported: {
    label: 'Previously Reported',
    cls: 'bg-amber-50 text-amber-800 border-amber-200',
  },
  blacklisted: { label: 'Blacklisted', cls: 'bg-rose-50 text-rose-800 border-rose-200' },
  under_monitoring: {
    label: 'Under Monitoring',
    cls: 'bg-zinc-100 text-zinc-800 border-zinc-300',
  },
  previously_actioned: {
    label: 'Previously Actioned',
    cls: 'bg-stone-200 text-stone-800 border-stone-300',
  },
  whitelisted_benign: {
    label: 'Whitelisted / Benign',
    cls: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  },
};

export const LocalIntelBadge: React.FC<{ status: LocalIntelStatus }> = ({ status }) => {
  const cfg = LOCAL_INTEL_MAP[status];
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 text-xs font-medium ${cfg.cls}`}>
      {cfg.label}
    </span>
  );
};

const BLACKLIST_MAP: Record<BlacklistOutcome, { label: string; cls: string }> = {
  confirmed_blacklisted: {
    label: 'Confirmed Blacklisted',
    cls: 'bg-rose-50 text-rose-800 border-rose-200',
  },
  reported: { label: 'Reported', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  suspected: { label: 'Suspected', cls: 'bg-stone-100 text-stone-800 border-stone-300' },
  not_found: { label: 'Not Found', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200' },
  unknown: { label: 'Unknown', cls: 'bg-stone-100 text-stone-600 border-stone-200' },
};

export const BlacklistOutcomeBadge: React.FC<{ outcome: BlacklistOutcome }> = ({
  outcome,
}) => {
  const cfg = BLACKLIST_MAP[outcome];
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 text-xs font-medium ${cfg.cls}`}>
      {cfg.label}
    </span>
  );
};

export const InspectionOutcomeBadge: React.FC<{ outcome: InspectionOutcome }> = ({
  outcome,
}) => {
  const isOk = outcome === 'success';
  const cls = isOk
    ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
    : outcome === 'blocked_ssrf'
      ? 'bg-rose-50 text-rose-800 border-rose-200'
      : 'bg-amber-50 text-amber-800 border-amber-200';
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 font-mono text-xs font-medium ${cls}`}>
      {outcome}
    </span>
  );
};

export const ProvenanceBadge: React.FC<{
  kind: 'ai_advisory' | 'officer_verified';
}> = ({ kind }) =>
  kind === 'officer_verified' ? (
    <span className="inline-flex items-center gap-1 rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-emerald-900">
      Officer Verified
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-amber-900">
      AI Advisory (Unverified)
    </span>
  );
