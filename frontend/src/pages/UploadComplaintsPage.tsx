import React, { useState } from 'react';
import { AlertCircle, CheckCircle2, Download, FileSpreadsheet, UploadCloud } from 'lucide-react';
import { useAppState } from '../context/AppStateContext';
import type { BackendUploadBatch } from '../api/client';

const NCRP_TARGET_FIELDS = [
  { key: 'ncrp_ack_no', label: 'Acknowledgement No. *', defaultCol: 'Ack_Number' },
  { key: 'complaint_date', label: 'Complaint Date', defaultCol: 'Incident_Date' },
  { key: 'state_district', label: 'District / State', defaultCol: 'District' },
  { key: 'reported_category', label: 'Reported Category', defaultCol: 'Category' },
  { key: 'amount_lost_inr', label: 'Amount Lost (INR)', defaultCol: 'Amount_INR' },
  { key: 'narrative_text', label: 'Complaint Details *', defaultCol: 'Complaint_Details' },
  { key: 'crime_additional_info', label: 'Crime Additional Info', defaultCol: 'Crime_Additional_Info' },
  { key: 'suspect_details', label: 'Suspect Details', defaultCol: 'Suspect_Details' },
];

export const UploadComplaintsPage: React.FC = () => {
  const { uploadBatches, uploadFile } = useAppState();
  const [dragActive, setDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<BackendUploadBatch | null>(null);
  const [showProcessingDetails, setShowProcessingDetails] = useState(false);
  const [useCustomMapping, setUseCustomMapping] = useState(false);
  const [columnMap, setColumnMap] = useState<Record<string, string>>(
    Object.fromEntries(NCRP_TARGET_FIELDS.map((f) => [f.key, f.defaultCol]))
  );

  const handleFileSelect = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setSelectedFile(files[0]);
    setUploadError(null);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    handleFileSelect(e.dataTransfer.files);
  };

  const handleUploadSubmit = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setUploadError(null);
    try {
      const batch = await uploadFile(
        selectedFile,
        useCustomMapping ? columnMap : undefined
      );
      setLastResult(batch);
      setSelectedFile(null);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleLoadSampleCsv = () => {
    const csvContent = [
      'Ack_Number,Incident_Date,District,Category,Amount_INR,Complaint_Details,Crime_Additional_Info,Suspect_Details',
      'NCRP-2026-TN-048291,2026-12-24,Tamil Nadu / Chennai South,Online Financial Fraud,148500,"Complainant received SMS for traffic e-Challan and visited https://parivahan-echallan-verify.in/pay. Paid via UPI echallan.desk@ybl and https://pay.swift-settle.top/tx/9921.","Telegram @ParivahanHelpDesk sent APK","WhatsApp +91-98401-22319, email support@parivahan-echallan-verify.in"',
      'NCRP-2026-TN-048110,2026-12-23,Tamil Nadu / Madurai City,Investment Scam,620000,"Added to Telegram @AlphaQuant_VIP and asked to invest on https://alphaquant-pro.vip via IFSC HDFC0001204 and TRC20 TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE.","Server IP 185.214.12.44 noted in header","Instagram https://instagram.com/alphaquant_official"',
      'NCRP-2026-TN-047805,2026-12-21,Tamil Nadu / Coimbatore,UPI Fraud,18500,"Fake electricity disconnection threat asking payment to UPI echallan.desk@ybl on https://portal.parivahan-echallan-verify.in/bill.","Same VPA as Chennai case","Phone +91 98401 22319"',
    ].join('\n');
    const file = new File([csvContent], 'ncrp_sample_batch.csv', {
      type: 'text/csv',
    });
    setSelectedFile(file);
    setUploadError(null);
  };

  const downloadErrors = (batch: BackendUploadBatch) => {
    const blob = new Blob([JSON.stringify(batch.error_details, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${batch.original_filename}_errors.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-zinc-900">
          Upload NCRP Complaints
        </h1>
        <p className="text-sm text-zinc-500">
          Import NCRP CSV or XLSX exports, validate headers and rows, detect duplicates, and extract digital indicators.
        </p>
      </div>

      {uploadError && (
        <div className="flex items-start gap-2.5 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-700" />
          <span>{uploadError}</span>
        </div>
      )}

      {lastResult && (
        <div className="space-y-3 rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 text-sm text-emerald-950">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-medium">
              <CheckCircle2 className="h-4 w-4 text-emerald-700" />
              <span>
                Upload Processed: <span className="font-mono">{lastResult.original_filename}</span>
              </span>
            </div>
            <span className="rounded border border-emerald-300 bg-white px-2 py-0.5 font-mono text-xs uppercase">
              {lastResult.processing_status}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div>Total Rows: <strong className="font-mono">{lastResult.total_rows}</strong></div>
            <div>Imported: <strong className="font-mono">{lastResult.imported_count}</strong></div>
            <div>Invalid Rows: <strong className="font-mono">{lastResult.invalid_count}</strong></div>
            <div>Duplicate Rows: <strong className="font-mono">{lastResult.duplicate_count}</strong></div>
          </div>

          {lastResult.error_details.length > 0 && (
            <div className="rounded border border-amber-200 bg-white p-3 text-xs text-zinc-800">
              <div className="flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setShowProcessingDetails((prev) => !prev)}
                  className="font-semibold text-amber-900 hover:underline"
                >
                  {showProcessingDetails
                    ? `Hide processing details (${lastResult.error_details.length})`
                    : `View processing details (${lastResult.error_details.length})`}
                </button>
                <button
                  type="button"
                  onClick={() => downloadErrors(lastResult)}
                  className="inline-flex items-center gap-1 rounded border border-zinc-300 px-2 py-1 text-[11px] font-medium hover:bg-zinc-50"
                >
                  <Download className="h-3 w-3" /> Download Errors JSON
                </button>
              </div>
              {showProcessingDetails && (
                <ul className="mt-2 max-h-36 space-y-1 overflow-y-auto font-mono text-[11px]">
                  {lastResult.error_details.map((err, i) => (
                    <li key={i}>
                      Row {err.row} [{err.type}] {err.ack_no ? `(${err.ack_no})` : ''}: {err.message}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      {/* Drag & Drop Area */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
        className={`rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
          dragActive ? 'border-zinc-900 bg-zinc-100' : 'border-zinc-300 bg-white'
        }`}
      >
        <UploadCloud className="mx-auto h-9 w-9 text-zinc-500" />
        <h2 className="mt-3 text-sm font-semibold text-zinc-900">
          Drag and drop NCRP CSV or XLSX file here
        </h2>
        <p className="mt-1 text-xs text-zinc-500">
          Supported formats: .csv, .xlsx (Max 10 MB • Auto-detects standard NCRP headers)
        </p>
        <div className="mt-4 flex flex-wrap justify-center gap-3">
          <label className="cursor-pointer rounded-md bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800">
            Select File
            <input
              type="file"
              accept=".csv,.xlsx"
              className="hidden"
              onChange={(e) => handleFileSelect(e.target.files)}
            />
          </label>
          <button
            type="button"
            onClick={handleLoadSampleCsv}
            className="rounded-md border border-zinc-300 bg-white px-4 py-2 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
          >
            Load Sample NCRP CSV
          </button>
        </div>
      </div>

      {/* Selected File Confirmation & Optional Column Mapping */}
      {selectedFile && (
        <div className="space-y-4 rounded-lg border border-zinc-200 bg-white p-6">
          <div className="flex flex-col justify-between gap-2 border-b border-zinc-100 pb-4 sm:flex-row sm:items-center">
            <div>
              <h3 className="text-sm font-semibold text-zinc-900">
                Ready to Import
              </h3>
              <p className="font-mono text-xs text-zinc-500">
                {selectedFile.name} • {(selectedFile.size / 1024).toFixed(1)} KB
              </p>
            </div>
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-1.5 text-xs text-zinc-700">
                <input
                  type="checkbox"
                  checked={useCustomMapping}
                  onChange={(e) => setUseCustomMapping(e.target.checked)}
                />
                Override column names
              </label>
              <button
                type="button"
                disabled={uploading}
                onClick={handleUploadSubmit}
                className="rounded-md bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-400"
              >
                {uploading ? 'Uploading & Extracting...' : 'Upload & Process Batch'}
              </button>
            </div>
          </div>

          {useCustomMapping && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {NCRP_TARGET_FIELDS.map((field) => (
                <div
                  key={field.key}
                  className="rounded border border-zinc-200 bg-zinc-50 p-3"
                >
                  <div className="text-xs font-medium text-zinc-700">
                    {field.label}
                  </div>
                  <input
                    type="text"
                    value={columnMap[field.key]}
                    onChange={(e) =>
                      setColumnMap((prev) => ({
                        ...prev,
                        [field.key]: e.target.value,
                      }))
                    }
                    className="mt-1.5 w-full rounded border border-zinc-300 bg-white px-2.5 py-1 font-mono text-xs text-zinc-900"
                  />
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Upload History */}
      <section className="rounded-lg border border-zinc-200 bg-white">
        <div className="border-b border-zinc-200 px-5 py-4">
          <h2 className="text-sm font-semibold text-zinc-900">
            Upload Batch History
          </h2>
        </div>
        {uploadBatches.length === 0 ? (
          <div className="p-6 text-xs text-zinc-500">
            No upload batches recorded yet.
          </div>
        ) : (
          <div className="divide-y divide-zinc-100">
            {uploadBatches.map((batch) => (
              <div
                key={batch.id}
                className="flex flex-col justify-between gap-2 px-5 py-3.5 sm:flex-row sm:items-center"
              >
                <div className="flex items-center gap-3">
                  <FileSpreadsheet className="h-4 w-4 text-zinc-500" />
                  <div>
                    <div className="font-mono text-xs font-medium text-zinc-900">
                      {batch.original_filename}
                    </div>
                    <div className="text-xs text-zinc-500">
                      {new Date(batch.created_at).toLocaleString()} • {batch.total_rows} total rows
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <span className="font-mono text-zinc-700">
                    {batch.imported_count} imported • {batch.invalid_count} invalid • {batch.duplicate_count} dup
                  </span>
                  {batch.error_details.length > 0 && (
                    <button
                      type="button"
                      onClick={() => downloadErrors(batch)}
                      className="rounded border border-zinc-300 px-2 py-0.5 text-[11px] font-medium text-zinc-700 hover:bg-zinc-50"
                    >
                      Errors ({batch.error_details.length})
                    </button>
                  )}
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
  );
};
