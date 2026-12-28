import React, { useState } from 'react';
import { Download, FileText, Loader2, UploadCloud, Volume2, X } from 'lucide-react';
import { api } from '../lib/api';
import type { DocumentSummaryResult, GeneratedReport } from '../types/arise';

interface DocumentsModalProps {
  open: boolean;
  onClose: () => void;
  onReadAloud: (text: string) => void;
}

export const DocumentsModal: React.FC<DocumentsModalProps> = ({ open, onClose, onReadAloud }) => {
  const [busyDoc, setBusyDoc] = useState(false);
  const [summaryRes, setSummaryRes] = useState<DocumentSummaryResult | null>(null);
  const [repTitle, setRepTitle] = useState('');
  const [repTopic, setRepTopic] = useState('');
  const [busyRep, setBusyRep] = useState(false);
  const [reportRes, setReportRes] = useState<GeneratedReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleFile = async (file: File) => {
    setError(null);
    setBusyDoc(true);
    try {
      const res = await api.summarizeDocument(file);
      setSummaryRes(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to summarize document');
    } finally {
      setBusyDoc(false);
    }
  };

  const handleReport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!repTitle.trim() || !repTopic.trim()) return;
    setError(null);
    setBusyRep(true);
    try {
      const res = await api.generateReport({ title: repTitle, topic: repTopic });
      setReportRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate report');
    } finally {
      setBusyRep(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-3">
      <div className="hud-panel hud-corner-brackets w-full max-w-4xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-cyan-500/20">
          <div className="flex items-center gap-2.5">
            <FileText className="w-5 h-5 text-cyan-400" />
            <h2 className="font-display text-sm sm:text-base tracking-[0.2em] uppercase text-white">
              Documents & PDF Report Studio
            </h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5 p-5 overflow-y-auto flex-1">
          {error && (
            <div className="md:col-span-2 p-2.5 rounded border border-rose-500/60 bg-rose-950/50 text-xs text-rose-200 font-mono">
              {error}
            </div>
          )}

          {/* Document Summarizer */}
          <div className="space-y-3 bg-slate-950/55 border border-cyan-500/20 rounded-lg p-4">
            <h3 className="font-display text-xs tracking-wider uppercase text-cyan-300">Summarize PDF / DOCX / TXT</h3>
            <label className="flex flex-col items-center justify-center gap-2 p-6 border-2 border-dashed border-cyan-500/35 hover:border-cyan-300 rounded-lg cursor-pointer bg-slate-900/40 transition">
              {busyDoc ? (
                <Loader2 className="w-7 h-7 text-cyan-400 animate-spin" />
              ) : (
                <UploadCloud className="w-7 h-7 text-cyan-400" />
              )}
              <span className="text-sm text-cyan-100 font-medium">
                {busyDoc ? 'Extracting & analyzing…' : 'Click to upload document'}
              </span>
              <span className="font-mono text-[10px] text-slate-400">PDF, DOCX, TXT, MD, CSV, Code</span>
              <input
                type="file"
                accept=".pdf,.docx,.txt,.md,.csv,.json,.py,.ts,.tsx,.js"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleFile(f);
                  e.target.value = '';
                }}
              />
            </label>

            {summaryRes && (
              <div className="p-3 rounded-lg bg-slate-900/80 border border-cyan-500/25 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-cyan-200 truncate">{summaryRes.filename}</span>
                  <button
                    onClick={() => onReadAloud(summaryRes.summary)}
                    className="inline-flex items-center gap-1 px-2 py-1 rounded bg-cyan-500/20 border border-cyan-400/40 text-[10px] font-mono text-cyan-100 hover:bg-cyan-500/35"
                  >
                    <Volume2 className="w-3 h-3" /> Read Aloud
                  </button>
                </div>
                <p className="text-xs text-slate-200 whitespace-pre-wrap leading-relaxed max-h-60 overflow-y-auto">
                  {summaryRes.summary}
                </p>
              </div>
            )}
          </div>

          {/* Report Generator */}
          <form onSubmit={handleReport} className="space-y-3 bg-slate-950/55 border border-cyan-500/20 rounded-lg p-4">
            <h3 className="font-display text-xs tracking-wider uppercase text-amber-300">Generate Executive Report (PDF)</h3>
            <div>
              <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Report Title</label>
              <input
                value={repTitle}
                onChange={(e) => setRepTitle(e.target.value)}
                placeholder="e.g., Q1 Automation Roadmap"
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
              />
            </div>
            <div>
              <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Topic / Objectives</label>
              <textarea
                rows={4}
                value={repTopic}
                onChange={(e) => setRepTopic(e.target.value)}
                placeholder="Describe the key goals, findings, or scope for ARISE to synthesize…"
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
              />
            </div>
            <button
              type="submit"
              disabled={busyRep || !repTitle.trim() || !repTopic.trim()}
              className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded border border-amber-400/60 bg-amber-500/20 hover:bg-amber-500/35 text-xs font-display tracking-wider uppercase text-amber-100 disabled:opacity-45"
            >
              {busyRep ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileText className="w-4 h-4" />}
              Generate PDF Report
            </button>

            {reportRes && (
              <div className="p-3 rounded-lg bg-slate-900/80 border border-amber-400/35 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-display text-xs text-amber-200 truncate">{reportRes.title}</span>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => onReadAloud(reportRes.markdown)}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded bg-cyan-500/20 border border-cyan-400/40 text-[10px] font-mono text-cyan-100"
                    >
                      <Volume2 className="w-3 h-3" /> Read
                    </button>
                    <a
                      href={reportRes.download_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-amber-500/25 border border-amber-400/60 text-[10px] font-mono text-amber-100"
                    >
                      <Download className="w-3 h-3" /> PDF
                    </a>
                  </div>
                </div>
                <pre className="text-[11px] font-mono text-slate-300 whitespace-pre-wrap max-h-48 overflow-y-auto">
                  {reportRes.markdown}
                </pre>
              </div>
            )}
          </form>
        </div>
      </div>
    </div>
  );
};
