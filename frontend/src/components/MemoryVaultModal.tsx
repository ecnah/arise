import React, { useEffect, useState } from 'react';
import { BrainCircuit, Edit3, Plus, Search, Trash2, X } from 'lucide-react';
import { api } from '../lib/api';
import type { MemoryCategory, MemoryItem } from '../types/arise';

interface MemoryVaultModalProps {
  open: boolean;
  onClose: () => void;
  userId?: string | null;
  onPreferredNameChanged?: (name: string) => void;
}

const CATEGORIES: MemoryCategory[] = ['name', 'preference', 'project', 'note', 'instruction', 'fact'];

export const MemoryVaultModal: React.FC<MemoryVaultModalProps> = ({
  open,
  onClose,
  userId,
  onPreferredNameChanged,
}) => {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [filterCat, setFilterCat] = useState<string>('');
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<MemoryItem | null>(null);
  const [category, setCategory] = useState<MemoryCategory>('note');
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');

  const load = async () => {
    const items = await api.listMemories({ category: filterCat || undefined, q: query || undefined, userId });
    setMemories(items);
  };

  useEffect(() => {
    if (open) load().catch(() => {});
  }, [open, filterCat, query]);

  if (!open) return null;

  const resetForm = () => {
    setEditing(null);
    setCategory('note');
    setTitle('');
    setContent('');
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;
    if (editing) {
      await api.updateMemory(editing.id, { category, title, content }, userId);
    } else {
      await api.createMemory({ category, title, content, tags: [category] }, userId);
    }
    if (category === 'name') onPreferredNameChanged?.(content.trim());
    resetForm();
    await load();
  };

  const handleDelete = async (id: string) => {
    await api.deleteMemory(id, userId);
    await load();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-3">
      <div className="hud-panel hud-corner-brackets w-full max-w-4xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-cyan-500/20">
          <div className="flex items-center gap-2.5">
            <BrainCircuit className="w-5 h-5 text-cyan-400" />
            <h2 className="font-display text-sm sm:text-base tracking-[0.2em] uppercase text-white">
              AI Memory Vault
            </h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-4 p-5 overflow-y-auto flex-1">
          {/* Add / Edit Form */}
          <form onSubmit={handleSave} className="md:col-span-2 space-y-3 bg-slate-950/55 border border-cyan-500/20 rounded-lg p-4 h-fit">
            <h3 className="font-display text-xs tracking-wider uppercase text-amber-300">
              {editing ? 'Edit Memory' : 'Add New Memory'}
            </h3>
            <div>
              <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value as MemoryCategory)}
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.toUpperCase()}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Preferred Name / Workspace Rule"
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white focus:border-cyan-300 focus:outline-none"
              />
            </div>
            <div>
              <label className="block font-mono text-[10px] text-cyan-300 uppercase mb-1">Content</label>
              <textarea
                rows={4}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="What should ARISE remember?"
                className="w-full px-3 py-2 rounded bg-slate-900 border border-cyan-500/30 text-sm text-white focus:border-cyan-300 focus:outline-none"
              />
            </div>
            <div className="flex gap-2">
              <button
                type="submit"
                className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded border border-cyan-400/60 bg-cyan-500/20 hover:bg-cyan-500/35 text-xs font-display tracking-wider uppercase text-white"
              >
                <Plus className="w-3.5 h-3.5" /> {editing ? 'Save Changes' : 'Store Memory'}
              </button>
              {editing && (
                <button
                  type="button"
                  onClick={resetForm}
                  className="px-3 py-2 rounded border border-slate-600 text-xs text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
              )}
            </div>
          </form>

          {/* List & Filter */}
          <div className="md:col-span-3 flex flex-col gap-3 min-h-0">
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[160px]">
                <Search className="w-4 h-4 text-cyan-400/70 absolute left-2.5 top-2.5" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search memories…"
                  className="w-full pl-8 pr-3 py-2 rounded bg-slate-950/70 border border-cyan-500/25 text-sm text-white focus:border-cyan-300 focus:outline-none"
                />
              </div>
              <select
                value={filterCat}
                onChange={(e) => setFilterCat(e.target.value)}
                className="px-3 py-2 rounded bg-slate-950/70 border border-cyan-500/25 text-xs font-mono text-cyan-200"
              >
                <option value="">All categories</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.toUpperCase()}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2 overflow-y-auto max-h-[420px] pr-1">
              {memories.length === 0 ? (
                <p className="text-sm text-slate-400 font-mono p-4 text-center border border-dashed border-cyan-500/20 rounded-lg">
                  No memories stored yet. Tell ARISE "Remember that…" or add one on the left.
                </p>
              ) : (
                memories.map((m) => (
                  <div
                    key={m.id}
                    className="p-3 rounded-lg bg-slate-950/60 border border-cyan-500/20 hover:border-cyan-400/45 transition"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-cyan-950 border border-cyan-500/30 text-cyan-300 uppercase">
                          {m.category}
                        </span>
                        <h4 className="mt-1 font-hud text-base font-semibold text-white">{m.title}</h4>
                      </div>
                      <div className="flex gap-1">
                        <button
                          onClick={() => {
                            setEditing(m);
                            setCategory(m.category);
                            setTitle(m.title);
                            setContent(m.content);
                          }}
                          className="p-1.5 rounded hover:bg-cyan-900/50 text-cyan-300"
                          title="Edit"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => handleDelete(m.id)}
                          className="p-1.5 rounded hover:bg-rose-900/50 text-rose-300"
                          title="Delete"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                    <p className="mt-1 text-sm text-slate-200/90 whitespace-pre-wrap">{m.content}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
