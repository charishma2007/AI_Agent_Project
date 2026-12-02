import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Bot,
  Check,
  CheckCircle2,
  Clock,
  FileDown,
  FileText,
  ImagePlus,
  Loader2,
  MessageSquarePlus,
  Paperclip,
  Send,
  ShieldCheck,
  Sparkles,
  X,
  XCircle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { formatDateTime, formatINR, uploadAttachment } from '../api';

function PendingActionCard({ action }) {
  const { confirmAction, cancelAction } = useApp();
  const [busy, setBusy] = useState(false);

  const isPending = action.status === 'AWAITING_APPROVAL';
  const isDone = action.status === 'COMPLETED';
  const isCancelled = action.status === 'CANCELLED';
  const preview = action.preview || {};

  const handleConfirm = async () => {
    setBusy(true);
    try {
      await confirmAction(action.action_token);
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async () => {
    setBusy(true);
    try {
      await cancelAction(action.action_token);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-3 rounded-2xl border border-gold/40 bg-ivory/90 dark:bg-[#162038] p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige dark:border-white/10 pb-2.5">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-gold" />
          <span className="font-semibold text-sm text-navy dark:text-ivory">{action.title}</span>
        </div>
        <span
          className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${
            isDone
              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
              : isCancelled
              ? 'bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-300'
              : 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300'
          }`}
        >
          {action.status.replace('_', ' ')}
        </span>
      </div>

      <p className="mt-2.5 text-xs text-charcoal/80 dark:text-beige/80 leading-relaxed">{action.summary}</p>

      {/* Stock update preview */}
      {preview.type === 'stock_update' && preview.rows && (
        <div className="mt-3 overflow-x-auto rounded-xl border border-beige dark:border-white/10">
          <table className="w-full text-xs">
            <thead className="bg-beige/50 dark:bg-white/5 text-left text-navy dark:text-ivory">
              <tr>
                <th className="px-3 py-2">Product</th>
                <th className="px-3 py-2">Variant</th>
                <th className="px-3 py-2">Current</th>
                <th className="px-3 py-2">Change</th>
                <th className="px-3 py-2">Updated</th>
              </tr>
            </thead>
            <tbody>
              {preview.rows.map((r, idx) => (
                <tr key={idx} className="border-t border-beige/60 dark:border-white/5">
                  <td className="px-3 py-2 font-medium">{r.product}</td>
                  <td className="px-3 py-2">{r.variant}</td>
                  <td className="px-3 py-2">{r.current_stock}</td>
                  <td className="px-3 py-2 font-semibold text-gold">{r.change}</td>
                  <td className="px-3 py-2 font-bold text-emerald-700 dark:text-emerald-400">{r.updated_stock}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Order / Quotation preview */}
      {(preview.type === 'create_order' || preview.type === 'generate_quotation' || preview.type === 'convert_quotation') && (
        <div className="mt-3 space-y-2 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs">
          <div className="flex justify-between">
            <span className="text-charcoal/60 dark:text-beige/60">Customer</span>
            <span className="font-semibold">{preview.business_name || preview.customer_name}</span>
          </div>
          {preview.items && (
            <div className="border-t border-beige/60 dark:border-white/10 pt-2 space-y-1">
              {preview.items.map((it, i) => (
                <div key={i} className="flex justify-between">
                  <span>
                    {it.quantity} × {it.product_name} ({it.size}, {it.color})
                  </span>
                  <span className="font-medium">{formatINR(it.line_total)}</span>
                </div>
              ))}
            </div>
          )}
          <div className="border-t border-beige/60 dark:border-white/10 pt-2 flex justify-between font-semibold text-sm text-navy dark:text-gold">
            <span>Final Total {preview.discount_percent ? `(${preview.discount_percent}% off)` : ''}</span>
            <span>{formatINR(preview.final_amount)}</span>
          </div>
          {preview.stock_warnings && preview.stock_warnings.length > 0 && (
            <div className="rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-700/40 p-2 text-amber-800 dark:text-amber-200">
              {preview.stock_warnings.join(' ')}
            </div>
          )}
        </div>
      )}

      {/* Product Creation Preview */}
      {preview.type === 'create_product' && (
        <div className="mt-3 flex items-center gap-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs">
          {preview.image_url && (
            <img src={preview.image_url} alt={preview.product_name} className="h-16 w-16 rounded-lg object-cover border border-beige" />
          )}
          <div className="space-y-0.5">
            <div className="font-semibold text-sm">{preview.product_name}</div>
            <div className="text-charcoal/70 dark:text-beige/70">
              {preview.category} • Retail {formatINR(preview.retail_price)} • Wholesale {formatINR(preview.wholesale_price)}
            </div>
            <div>
              {preview.variants?.length} variants • Total Stock: <strong>{preview.total_units} units</strong>
            </div>
          </div>
        </div>
      )}

      {/* Purchase Order / Bulk Price / Payment / Exchange */}
      {preview.type === 'create_purchase_order' && (
        <div className="mt-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs space-y-1">
          <div className="flex justify-between font-medium">
            <span>Supplier</span>
            <span>{preview.supplier_name}</span>
          </div>
          <div className="flex justify-between font-semibold text-navy dark:text-gold">
            <span>Estimated Total</span>
            <span>{formatINR(preview.total_amount)}</span>
          </div>
        </div>
      )}

      {preview.type === 'record_payment' && (
        <div className="mt-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs space-y-1">
          <div className="flex justify-between">
            <span>Order</span>
            <span className="font-semibold">{preview.order_number} ({preview.customer_name})</span>
          </div>
          <div className="flex justify-between">
            <span>Payment Amount</span>
            <span className="font-semibold text-emerald-700 dark:text-emerald-400">{formatINR(preview.amount)}</span>
          </div>
          <div className="flex justify-between">
            <span>Remaining Balance</span>
            <span>{formatINR(preview.remaining_balance)}</span>
          </div>
        </div>
      )}

      {preview.type === 'process_exchange' && (
        <div className="mt-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs space-y-1">
          <div><strong>Returning:</strong> {preview.original_variant} ({preview.returned_condition})</div>
          <div><strong>Replacement:</strong> {preview.replacement_variant} (Avail: {preview.replacement_available_stock})</div>
          <div><strong>Price Difference:</strong> {formatINR(preview.price_difference)}</div>
        </div>
      )}

      {isPending && (
        <div className="mt-3.5 flex items-center gap-2.5">
          <button
            onClick={handleConfirm}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-xl bg-navy hover:bg-navy/90 dark:bg-gold dark:text-navy px-4 py-2 text-xs font-semibold text-ivory transition disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
            Confirm & Execute
          </button>
          <button
            onClick={handleCancel}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-transparent hover:bg-beige/40 px-4 py-2 text-xs font-medium transition disabled:opacity-50"
          >
            <X className="h-3.5 w-3.5" />
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}

export default function AgentWorkspace({ compact = false }) {
  const {
    settings,
    agentStatus,
    conversations,
    activeConversationId,
    messages,
    isExecuting,
    liveStages,
    prefillPrompt,
    setPrefillPrompt,
    selectConversation,
    startNewConversation,
    sendCommand,
  } = useApp();

  const [input, setInput] = useState('');
  const [attachments, setAttachments] = useState([]);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);
  const docInputRef = useRef(null);
  const endRef = useRef(null);

  useEffect(() => {
    if (prefillPrompt) {
      setInput(prefillPrompt);
      setPrefillPrompt('');
    }
  }, [prefillPrompt, setPrefillPrompt]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, liveStages]);

  const handleFileChange = async (e) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    setUploading(true);
    try {
      const uploaded = await Promise.all(files.map((f) => uploadAttachment(f)));
      setAttachments((prev) => [...prev, ...uploaded]);
    } catch (err) {
      alert(err.message);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!input.trim() || isExecuting) return;
    const text = input;
    const atts = attachments;
    setInput('');
    setAttachments([]);
    const res = await sendCommand(text, atts);
    if (!res || !res.ok) {
      setInput(text);
      if (atts.length > 0) setAttachments(atts);
    }
  };

  return (
    <div className={`flex flex-col rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury ${compact ? 'h-full' : 'min-h-[540px]'}`}>
      {/* Workspace Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-beige dark:border-white/10 px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy text-gold">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-serif text-base font-semibold text-navy dark:text-ivory">Central AI Agent</h2>
              <span className="rounded-full bg-gold/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-navy dark:text-gold">
                {settings.mode} Mode
              </span>
            </div>
            <p className="text-[11px] text-charcoal/60 dark:text-beige/60">
              {agentStatus.available
                ? `Connected • ${agentStatus.model} • English / తెలుగు / Tenglish`
                : 'AI API Key Needed — Configure GROQ_API_KEY in .env'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {!compact && conversations.length > 0 && (
            <select
              value={activeConversationId || ''}
              onChange={(e) => selectConversation(Number(e.target.value))}
              className="max-w-[190px] truncate rounded-xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-2.5 py-1.5 text-xs"
            >
              {conversations.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
          )}
          <button
            onClick={startNewConversation}
            title="New Command Session"
            className="inline-flex items-center gap-1 rounded-xl border border-beige dark:border-white/15 px-2.5 py-1.5 text-xs font-medium hover:bg-beige/40 dark:hover:bg-white/10 transition"
          >
            <MessageSquarePlus className="h-3.5 w-3.5 text-gold" />
            New Session
          </button>
        </div>
      </div>

      {/* Messages Feed */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4 max-h-[460px]">
        {messages.length === 0 && (
          <div className="py-10 text-center max-w-lg mx-auto">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-beige/60 dark:bg-white/10 text-navy dark:text-gold">
              <Bot className="h-6 w-6" />
            </div>
            <h3 className="font-serif text-lg font-semibold text-navy dark:text-ivory">
              Welcome back! Your AI Business Agent is ready to manage RK Fashion World.
            </h3>
            <p className="mt-1.5 text-xs text-charcoal/65 dark:text-beige/65 leading-relaxed">
              Issue natural language commands in English, Telugu, or Tenglish. Attach clothing photos or invoices, and approve important changes with one click.
            </p>
          </div>
        )}

        {messages.map((m) => (
          <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm ${
                m.role === 'user'
                  ? 'bg-navy text-ivory rounded-br-sm'
                  : m.isError
                  ? 'bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-700/50 text-red-800 dark:text-red-200 rounded-bl-sm'
                  : 'bg-ivory dark:bg-[#1B2540] border border-beige dark:border-white/10 text-charcoal dark:text-ivory rounded-bl-sm'
              }`}
            >
              {/* Execution Stages Pill Bar */}
              {m.role === 'assistant' && m.stages && m.stages.length > 0 && (
                <div className="mb-2.5 flex flex-wrap gap-1.5 border-b border-beige/70 dark:border-white/10 pb-2">
                  {m.stages.map((st, idx) => (
                    <span
                      key={idx}
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        st.status === 'failed'
                          ? 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300'
                          : 'bg-emerald-50 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300'
                      }`}
                    >
                      {st.status === 'failed' ? <XCircle className="h-3 w-3" /> : <CheckCircle2 className="h-3 w-3" />}
                      {st.label}
                    </span>
                  ))}
                </div>
              )}

              {/* User Attachments */}
              {m.attachments && m.attachments.length > 0 && (
                <div className="mb-2 flex flex-wrap gap-2">
                  {m.attachments.map((att, idx) =>
                    att.content_type?.startsWith('image/') || /\.(png|jpe?g|webp|svg)$/i.test(att.filename) ? (
                      <img key={idx} src={att.url} alt={att.filename} className="h-20 w-20 rounded-xl object-cover border border-gold/40" />
                    ) : (
                      <span key={idx} className="inline-flex items-center gap-1 rounded-lg bg-white/15 px-2.5 py-1 text-xs">
                        <FileText className="h-3.5 w-3.5" />
                        {att.filename}
                      </span>
                    )
                  )}
                </div>
              )}

              <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>

              {/* Structured Tables */}
              {m.cards?.tables?.map((tbl, idx) => (
                <div key={idx} className="mt-3 overflow-x-auto rounded-xl border border-beige dark:border-white/10 bg-white dark:bg-[#0D1321]/60">
                  <div className="px-3 py-1.5 text-xs font-semibold bg-beige/40 dark:bg-white/5">{tbl.title}</div>
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-beige/70 dark:border-white/10 text-left">
                        {Object.keys(tbl.rows[0] || {}).slice(0, 6).map((col) => (
                          <th key={col} className="px-2.5 py-1.5 capitalize">{col.replace(/_/g, ' ')}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {tbl.rows.slice(0, 8).map((row, rIdx) => (
                        <tr key={rIdx} className="border-t border-beige/40 dark:border-white/5">
                          {Object.keys(tbl.rows[0] || {}).slice(0, 6).map((col) => (
                            <td key={col} className="px-2.5 py-1.5">{String(row[col] ?? '—')}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}

              {/* Pending Approval Confirmation Cards */}
              {m.cards?.pending_actions?.map((pa) => (
                <PendingActionCard key={pa.action_token} action={pa} />
              ))}

              {/* Verification Checks */}
              {m.cards?.verifications?.map((ver, idx) => (
                <div key={idx} className="mt-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-700/40 p-2.5 text-xs text-emerald-900 dark:text-emerald-200">
                  <div className="font-semibold flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Verified Database Operation
                  </div>
                  {ver.verification?.checks?.map((c, ci) => (
                    <div key={ci} className="mt-0.5 pl-5">• {c}</div>
                  ))}
                </div>
              ))}

              {/* Downloadable PDF / CSV Documents */}
              {m.cards?.documents && m.cards.documents.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {m.cards.documents.map((doc, idx) => (
                    <a
                      key={idx}
                      href={doc.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-xl bg-navy text-ivory dark:bg-gold dark:text-navy px-3 py-1.5 text-xs font-semibold hover:opacity-90 transition"
                    >
                      <FileDown className="h-3.5 w-3.5" />
                      {doc.label}
                    </a>
                  ))}
                </div>
              )}

              <div className="mt-1.5 text-[10px] opacity-55">{formatDateTime(m.created_at)}</div>
            </div>
          </div>
        ))}

        {/* Live Real-Time Execution Progress */}
        {isExecuting && (
          <div className="flex justify-start">
            <div className="rounded-2xl border border-gold/40 bg-ivory dark:bg-[#1B2540] px-4 py-3 text-xs space-y-1.5 max-w-md">
              <div className="flex items-center gap-2 font-semibold text-navy dark:text-gold">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Executing Backend Agent Pipeline...
              </div>
              {liveStages.map((st, idx) => (
                <div key={idx} className="flex items-center gap-2 text-charcoal/80 dark:text-beige/80">
                  {st.status === 'completed' ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  ) : (
                    <Clock className="h-3.5 w-3.5 text-amber-600 animate-pulse" />
                  )}
                  <span>{st.label}</span>
                </div>
              ))}
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {/* Attachment Preview Bar */}
      {attachments.length > 0 && (
        <div className="flex flex-wrap gap-2 border-t border-beige dark:border-white/10 bg-ivory/60 dark:bg-[#0D1321]/40 px-4 py-2">
          {attachments.map((att, idx) => (
            <div key={idx} className="inline-flex items-center gap-1.5 rounded-lg border border-gold/40 bg-white dark:bg-[#141C2F] px-2.5 py-1 text-xs">
              <Paperclip className="h-3 w-3 text-gold" />
              <span className="max-w-[140px] truncate">{att.filename}</span>
              <button
                onClick={() => setAttachments((prev) => prev.filter((_, i) => i !== idx))}
                className="text-charcoal/50 hover:text-red-500"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Command Input */}
      <form onSubmit={handleSubmit} className="border-t border-beige dark:border-white/10 p-3.5">
        <div className="flex items-end gap-2 rounded-2xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] p-2 focus-within:border-gold transition">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            multiple
            className="hidden"
            onChange={handleFileChange}
          />
          <input
            ref={docInputRef}
            type="file"
            accept=".pdf,.csv,.txt,.xlsx,.docx"
            className="hidden"
            onChange={handleFileChange}
          />

          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            title="Attach Product Image"
            className="rounded-xl p-2 text-charcoal/70 dark:text-beige/70 hover:bg-beige/50 dark:hover:bg-white/10 transition"
          >
            <ImagePlus className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => docInputRef.current?.click()}
            disabled={uploading}
            title="Attach Supporting Document"
            className="rounded-xl p-2 text-charcoal/70 dark:text-beige/70 hover:bg-beige/50 dark:hover:bg-white/10 transition"
          >
            <Paperclip className="h-4 w-4" />
          </button>

          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSubmit(e);
              }
            }}
            placeholder="Tell your AI Agent what to handle today..."
            className="flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-charcoal/45 dark:placeholder:text-beige/40"
          />

          <button
            type="submit"
            disabled={isExecuting || uploading || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-navy hover:bg-navy/90 dark:bg-gold dark:text-navy px-4 py-2 text-xs font-semibold text-ivory transition disabled:opacity-40"
          >
            {isExecuting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
            Execute
          </button>
        </div>
      </form>
    </div>
  );
}
