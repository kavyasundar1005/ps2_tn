import React, { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { UploadCloud, FileSpreadsheet, CheckCircle2, AlertCircle, ArrowRight } from 'lucide-react';
import { useAppState } from '../context/AppStateContext';
import type { BackendUploadBatch } from '../api/client';

const EXTRACTION_CATEGORIES = [
  { key: 'websites_urls', label: 'Websites and URLs' },
  { key: 'domain_names', label: 'Domain names' },
  { key: 'social_media_links', label: 'Social media profile links' },
  { key: 'instagram_handles', label: 'Instagram handles' },
  { key: 'facebook_profiles', label: 'Facebook profiles/pages' },
  { key: 'telegram_refs', label: 'Telegram usernames/channels/groups' },
  { key: 'whatsapp_refs', label: 'WhatsApp links/numbers' },
  { key: 'email_addresses', label: 'Email addresses' },
  { key: 'phone_numbers', label: 'Phone numbers' },
  { key: 'payment_identifiers', label: 'Payment IDs/links' },
  { key: 'other_identifiers', label: 'Other digital identifiers' },
];

const COLUMN_MAPPING_LABELS = [
  { key: 'ncrp_ack_no', label: 'Complaint ID' },
  { key: 'complaint_date', label: 'Date' },
  { key: 'state_district', label: 'District' },
  { key: 'reported_category', label: 'Category reported' },
  { key: 'amount_lost_inr', label: 'Amount lost' },
  { key: 'narrative_text', label: 'Complaint details' },
  { key: 'crime_additional_info', label: 'Crime Additional Information' },
  { key: 'suspect_details', label: 'Suspect details' },
];

export const UploadComplaintsPage: React.FC = () => {
  const { uploadFile, uploadBatches } = useAppState();
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [dragActive, setDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeBatch, setActiveBatch] = useState<BackendUploadBatch | null>(
    uploadBatches[0] || null
  );

  const handleFilePicked = (file: File | null) => {
    setError(null);
    if (!file) return;
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (!ext || !['csv', 'xlsx'].includes(ext)) {
      setError('Unsupported file format. Please select a .csv or .xlsx NCRP export.');
      return;
    }
    setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setError(null);
    try {
      const batch = await uploadFile(selectedFile);
      setActiveBatch(batch);
      setSelectedFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const displayBatch = activeBatch || uploadBatches[0] || null;

  return (
    <div className="p-6 lg:p-8 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-[#111827] tracking-tight">
          Upload NCRP complaints
        </h1>
        <p className="text-xs text-[#5c6370] mt-1">
          Import daily NCRP CSV or XLSX exports. All original columns are preserved and digital indicators are extracted automatically.
        </p>
      </div>

      {/* A. File Upload Area */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-6">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            handleFilePicked(e.dataTransfer.files?.[0] || null);
          }}
          className={`border-2 border-dashed rounded-md p-8 text-center transition-colors ${
            dragActive
              ? 'border-[#ea580c] bg-orange-50/40'
              : 'border-[#e5dec9] bg-white'
          }`}
        >
          <UploadCloud className="w-8 h-8 text-[#5c6370] mx-auto mb-2" />
          <p className="text-sm font-medium text-[#111827]">
            Drag and drop an NCRP file here, or choose a file from your computer
          </p>
          <p className="text-xs text-[#5c6370] mt-1">
            Accepted formats: <span className="font-mono">.csv</span>, <span className="font-mono">.xlsx</span>
          </p>

          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.xlsx"
            className="hidden"
            onChange={(e) => handleFilePicked(e.target.files?.[0] || null)}
          />

          <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="px-4 py-2 text-xs font-medium bg-[#f5efe6] hover:bg-[#e5dec9]/60 text-[#111827] border border-[#e5dec9] rounded transition-colors"
            >
              Choose file
            </button>
            {selectedFile && (
              <button
                type="button"
                onClick={handleUpload}
                disabled={uploading}
                className="px-4 py-2 text-xs font-medium bg-[#111827] hover:bg-[#1f2937] text-white rounded transition-colors disabled:opacity-50"
              >
                {uploading ? 'Processing file...' : `Upload ${selectedFile.name}`}
              </button>
            )}
          </div>

          {selectedFile && (
            <div className="mt-3 inline-flex items-center gap-2 text-xs text-[#111827] bg-[#f5efe6] px-3 py-1 rounded border border-[#e5dec9]">
              <FileSpreadsheet className="w-3.5 h-3.5 text-[#ea580c]" />
              <span>{selectedFile.name}</span>
              <span className="text-[#5c6370]">
                ({Math.max(1, Math.round(selectedFile.size / 1024))} KB)
              </span>
            </div>
          )}
        </div>

        {error && (
          <div className="mt-4 flex items-start gap-2 px-3.5 py-2.5 text-xs text-red-800 bg-red-50 border border-red-200 rounded">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* B & C: Column Mapping + Extraction Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* B. Column Mapping */}
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-[#111827]">Column mapping</h2>
            {displayBatch && (
              <span className="text-[11px] text-[#5c6370] font-mono">
                {displayBatch.original_filename}
              </span>
            )}
          </div>

          <div className="divide-y divide-[#e5dec9] border border-[#e5dec9] rounded bg-white">
            {COLUMN_MAPPING_LABELS.map((col) => {
              const detected = displayBatch?.mapped_columns?.[col.key];
              return (
                <div
                  key={col.key}
                  className="flex items-center justify-between px-3 py-2 text-xs"
                >
                  <span className="font-medium text-[#111827]">{col.label}</span>
                  {detected ? (
                    <span className="font-mono text-emerald-800 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded">
                      {detected}
                    </span>
                  ) : (
                    <span className="text-[#5c6370]">—</span>
                  )}
                </div>
              );
            })}
          </div>

          {displayBatch?.detected_headers && displayBatch.detected_headers.length > 0 && (
            <div className="mt-3">
              <div className="text-[11px] font-medium text-[#5c6370] mb-1.5">
                All detected headers in file ({displayBatch.detected_headers.length}):
              </div>
              <div className="flex flex-wrap gap-1.5">
                {displayBatch.detected_headers.map((h) => (
                  <span
                    key={h}
                    className="text-[11px] font-mono px-2 py-0.5 bg-white border border-[#e5dec9] rounded text-[#111827]"
                  >
                    {h}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* C. Extraction Summary (11 fixed categories) */}
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5">
          <h2 className="text-sm font-semibold text-[#111827] mb-3">Extraction summary</h2>
          <div className="divide-y divide-[#e5dec9] border border-[#e5dec9] rounded bg-white">
            {EXTRACTION_CATEGORIES.map((cat, idx) => {
              const count = displayBatch?.extraction_counts?.[cat.key] ?? 0;
              return (
                <div
                  key={cat.key}
                  className="flex items-center justify-between px-3 py-1.5 text-xs"
                >
                  <span className="text-[#111827]">
                    <span className="text-[#5c6370] mr-2">{idx + 1}.</span>
                    {cat.label}
                  </span>
                  <span
                    className={`font-semibold px-2 py-0.5 rounded ${
                      count > 0
                        ? 'bg-orange-50 text-[#ea580c] border border-orange-200'
                        : 'text-[#5c6370]'
                    }`}
                  >
                    {count}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* D. Upload Summary */}
      {displayBatch && (
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-5 h-5 text-emerald-700" />
              <div>
                <h2 className="text-sm font-semibold text-[#111827]">Upload summary</h2>
                <p className="text-xs text-[#5c6370]">
                  {displayBatch.original_filename} · {new Date(displayBatch.created_at).toLocaleString()}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => navigate('/')}
              className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium text-white bg-[#111827] hover:bg-[#1f2937] rounded transition-colors self-start"
            >
              <span>Start checking</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="bg-white border border-[#e5dec9] rounded p-3">
              <div className="text-[11px] text-[#5c6370]">Rows added</div>
              <div className="text-xl font-semibold text-emerald-800 mt-0.5">
                {displayBatch.imported_count}
              </div>
            </div>
            <div className="bg-white border border-[#e5dec9] rounded p-3">
              <div className="text-[11px] text-[#5c6370]">Duplicates skipped</div>
              <div className="text-xl font-semibold text-amber-800 mt-0.5">
                {displayBatch.duplicate_count}
              </div>
            </div>
            <div className="bg-white border border-[#e5dec9] rounded p-3">
              <div className="text-[11px] text-[#5c6370]">Rows missing mandatory information</div>
              <div className="text-xl font-semibold text-red-700 mt-0.5">
                {displayBatch.invalid_count}
              </div>
            </div>
          </div>

          {displayBatch.error_details && displayBatch.error_details.length > 0 && (
            <div className="border border-[#e5dec9] rounded bg-white overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                    <th className="py-2 px-3 font-medium">Row</th>
                    <th className="py-2 px-3 font-medium">Ack No</th>
                    <th className="py-2 px-3 font-medium">Reason</th>
                    <th className="py-2 px-3 font-medium">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#e5dec9]">
                  {displayBatch.error_details.slice(0, 15).map((err, i) => (
                    <tr key={i}>
                      <td className="py-1.5 px-3 font-mono">{err.row}</td>
                      <td className="py-1.5 px-3 font-mono">{err.ack_no || '—'}</td>
                      <td className="py-1.5 px-3 capitalize">{err.type}</td>
                      <td className="py-1.5 px-3 text-[#5c6370]">{err.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
