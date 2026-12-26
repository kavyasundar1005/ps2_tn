import React from 'react';
import type { BackendSection79Notice } from '../api/client';

const BOLD_PREFIXES = [
  'Ref. No.:',
  'Date:',
  'Mode:',
  'To,',
  'Subject:',
  '1. Authority & Jurisdiction:',
  '2. Identified Content:',
  '3. Statutory Grounds:',
  '4. Direction:',
  '5. Confirmation:',
];

function renderWithHighlights(text: string): React.ReactNode {
  const parts = text.split(/(\[Requires manual completion:[^\]]+\]|\[To be provided[^\]]*\]|\[Signature\])/g);
  return parts.map((part, idx) => {
    if (part.startsWith('[Requires manual completion:') || part.startsWith('[To be provided')) {
      return (
        <span
          key={idx}
          className="inline-block px-1.5 py-0.5 mx-0.5 rounded bg-amber-100 text-amber-900 border border-amber-300 font-medium text-[11px]"
        >
          {part}
        </span>
      );
    }
    if (part === '[Signature]') {
      return (
        <span key={idx} className="italic text-[#5c6370]">
          {part}
        </span>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export const NoticePreviewCard: React.FC<{ notice: BackendSection79Notice }> = ({ notice }) => {
  const isApproved = notice.status === 'officer_approved';
  const lines = notice.draft_text.split('\n');

  return (
    <div className="bg-white border border-[#e5dec9] rounded p-6 sm:p-8 space-y-4 text-[#111827]">
      <div className="text-center border-b border-[#e5dec9] pb-3 space-y-1">
        <div className="text-xs font-bold uppercase tracking-widest text-[#0d1424]">
          Cyber Crime Wing
        </div>
        <div className="text-xs font-semibold uppercase tracking-wide text-[#111827]">
          Intimation Under Section 79(3)(b) of the Information Technology Act, 2000
        </div>
        <div
          className={`inline-block mt-1 px-3 py-0.5 rounded text-[11px] font-semibold uppercase tracking-wider border ${
            isApproved
              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
              : 'bg-amber-50 text-amber-900 border-amber-200'
          }`}
        >
          {isApproved
            ? 'APPROVED FOR AUTHORISED ISSUANCE'
            : 'DRAFT – SUBJECT TO AUTHORISED REVIEW'}
        </div>
      </div>

      <div className="space-y-2 text-xs leading-relaxed">
        {lines.map((raw, idx) => {
          const line = raw.trimEnd();
          if (!line) {
            return <div key={idx} className="h-1.5" />;
          }
          const stripped = line.trimStart();
          if (stripped.startsWith('- ')) {
            const content = stripped.slice(2);
            const colonIdx = content.indexOf(':');
            if (colonIdx !== -1) {
              const lbl = content.slice(0, colonIdx + 1);
              const rest = content.slice(colonIdx + 1);
              return (
                <div key={idx} className="pl-5 flex items-start gap-2">
                  <span className="text-[#5c6370]">•</span>
                  <div>
                    <strong className="font-semibold">{lbl}</strong>
                    {renderWithHighlights(rest)}
                  </div>
                </div>
              );
            }
            return (
              <div key={idx} className="pl-5 flex items-start gap-2">
                <span className="text-[#5c6370]">•</span>
                <div>{renderWithHighlights(content)}</div>
              </div>
            );
          }

          const matched = BOLD_PREFIXES.find((p) => line.startsWith(p));
          if (matched) {
            const rest = line.slice(matched.length);
            return (
              <p key={idx}>
                <strong className="font-semibold">{matched}</strong>
                {renderWithHighlights(rest)}
              </p>
            );
          }

          return <p key={idx}>{renderWithHighlights(line)}</p>;
        })}
      </div>
    </div>
  );
};
