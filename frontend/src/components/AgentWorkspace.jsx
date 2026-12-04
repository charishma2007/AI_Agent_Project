import React, { useEffect, useRef, useState } from 'react';
import {
  Bot,
  Check,
  CheckCircle2,
  Clock,
  FileDown,
  FileText,
  ImagePlus,
  Loader2,
  Mic,
  MessageSquarePlus,
  Pause,
  Paperclip,
  Play,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Volume2,
  X,
  XCircle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { formatDateTime, formatINR, openAuthenticatedFile, uploadAttachment } from '../api';
import ProductPhoto from './ProductPhoto';
import AgentMessageContent, { StructuredAgentCards } from './AgentMessageContent';

function getSpeechLanguage(text, fallbackLanguage) {
  const teluguCount = (text.match(/[\u0C00-\u0C7F]/g) || []).length;
  const hindiCount = (text.match(/[\u0900-\u097F]/g) || []).length;
  if (teluguCount > hindiCount && teluguCount > 0) return 'te-IN';
  if (hindiCount > 0) return 'hi-IN';
  if (fallbackLanguage === 'te') return 'te-IN';
  if (fallbackLanguage === 'hi') return 'hi-IN';
  return 'en-IN';
}

function getDetectedTranscriptLanguage(text) {
  const hasLatin = /[A-Za-z]/.test(text);
  if (/[\u0C00-\u0C7F]/.test(text)) return hasLatin ? 'detectedTeluguEnglish' : 'detectedTelugu';
  if (/[\u0900-\u097F]/.test(text)) return hasLatin ? 'detectedHindiEnglish' : 'detectedHindi';
  return null;
}

function getSpeechVoice(voices, language) {
  const prefix = language.split('-')[0].toLowerCase();
  return voices.find((voice) => voice.lang.toLowerCase().startsWith(`${prefix}-`));
}

function PendingActionCard({ action }) {
  const { confirmAction, cancelAction, t, tStatus } = useApp();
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
          {tStatus(action.status.replace('_', ' '))}
        </span>
      </div>

      <p className="mt-2.5 text-xs text-charcoal/80 dark:text-beige/80 leading-relaxed">{action.summary}</p>

      {preview.type === 'stock_update' && preview.rows && (
        <div className="mt-3 overflow-x-auto rounded-xl border border-beige dark:border-white/10">
          <table className="w-full text-xs">
            <thead className="bg-beige/50 dark:bg-white/5 text-left text-navy dark:text-ivory">
              <tr>
                <th className="px-3 py-2">{t('agent.colProduct')}</th>
                <th className="px-3 py-2">{t('agent.colVariant')}</th>
                <th className="px-3 py-2">{t('agent.colCurrent')}</th>
                <th className="px-3 py-2">{t('agent.colChange')}</th>
                <th className="px-3 py-2">{t('agent.colUpdated')}</th>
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

      {(preview.type === 'create_order' || preview.type === 'generate_quotation' || preview.type === 'convert_quotation') && (
        <div className="mt-3 space-y-2 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs">
          <div className="flex justify-between">
            <span className="text-charcoal/60 dark:text-beige/60">{t('agent.customer')}</span>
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
            <span>{t('agent.finalTotal')} {preview.discount_percent ? `(${preview.discount_percent}% ${t('agent.off')})` : ''}</span>
            <span>{formatINR(preview.final_amount)}</span>
          </div>
          {preview.stock_warnings && preview.stock_warnings.length > 0 && (
            <div className="rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-700/40 p-2 text-amber-800 dark:text-amber-200">
              {preview.stock_warnings.join(' ')}
            </div>
          )}
        </div>
      )}

      {preview.type === 'create_product' && (
        <div className="mt-3 flex items-center gap-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs">
          {preview.image_url && (
            <ProductPhoto
              src={preview.image_url}
              alt={preview.product_name}
              className="h-16 w-16 rounded-lg object-cover border border-beige"
              fallbackClassName="flex h-16 w-16 items-center justify-center rounded-lg border border-beige bg-softBlue text-slate-400 dark:bg-[#0D1321] dark:text-beige/50"
              iconClassName="h-5 w-5"
            />
          )}
          <div className="space-y-0.5">
            <div className="font-semibold text-sm">{preview.product_name}</div>
            <div className="text-charcoal/70 dark:text-beige/70">
              {preview.category} • {t('products.retail')} {formatINR(preview.retail_price)} • {t('products.wholesale')} {formatINR(preview.wholesale_price)}
            </div>
            <div>
              {preview.variants?.length} {t('agent.variants')} • {t('agent.totalStock')}: <strong>{preview.total_units} {t('agent.units')}</strong>
            </div>
          </div>
        </div>
      )}

      {preview.type === 'create_purchase_order' && (
        <div className="mt-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs space-y-1">
          <div className="flex justify-between font-medium">
            <span>{t('agent.supplier')}</span>
            <span>{preview.supplier_name}</span>
          </div>
          <div className="flex justify-between font-semibold text-navy dark:text-gold">
            <span>{t('agent.estimatedTotal')}</span>
            <span>{formatINR(preview.total_amount)}</span>
          </div>
        </div>
      )}

      {preview.type === 'record_payment' && (
        <div className="mt-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs space-y-1">
          <div className="flex justify-between">
            <span>{t('agent.order')}</span>
            <span className="font-semibold">{preview.order_number} ({preview.customer_name})</span>
          </div>
          <div className="flex justify-between">
            <span>{t('agent.paymentAmount')}</span>
            <span className="font-semibold text-emerald-700 dark:text-emerald-400">{formatINR(preview.amount)}</span>
          </div>
          <div className="flex justify-between">
            <span>{t('agent.remainingBalance')}</span>
            <span>{formatINR(preview.remaining_balance)}</span>
          </div>
        </div>
      )}

      {preview.type === 'process_exchange' && (
        <div className="mt-3 rounded-xl bg-white dark:bg-[#0D1321]/60 p-3 border border-beige dark:border-white/10 text-xs space-y-1">
          <div><strong>{t('agent.returning')}:</strong> {preview.original_variant} ({preview.returned_condition})</div>
          <div><strong>{t('agent.replacement')}:</strong> {preview.replacement_variant} ({t('agent.avail')}: {preview.replacement_available_stock})</div>
          <div><strong>{t('agent.priceDifference')}:</strong> {formatINR(preview.price_difference)}</div>
        </div>
      )}

      {isPending && (
        <div className="mt-3.5 flex items-center gap-2.5">
          <button
            onClick={handleConfirm}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-xl bg-accentBlue hover:bg-blue-700 dark:bg-gold dark:text-navy px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
            {t('agent.confirmExecute')}
          </button>
          <button
            onClick={handleCancel}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-transparent hover:bg-beige/40 px-4 py-2 text-xs font-medium transition disabled:opacity-50"
          >
            <X className="h-3.5 w-3.5" />
            {t('agent.cancel')}
          </button>
        </div>
      )}
    </div>
  );
}

export default function AgentWorkspace({ compact = false }) {
  const {
    t,
    tStatus,
    showToast,
    language,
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
  const [voiceLanguage, setVoiceLanguage] = useState('auto');
  const [isListening, setIsListening] = useState(false);
  const [incompleteRecognition, setIncompleteRecognition] = useState(false);
  const [recognitionMessage, setRecognitionMessage] = useState('');
  const [speechMessage, setSpeechMessage] = useState('');
  const [autoSpeak, setAutoSpeak] = useState(() => {
    try {
      return localStorage.getItem('rk_voice_responses') === 'true';
    } catch {
      return false;
    }
  });
  const [activeSpeech, setActiveSpeech] = useState({ id: null, status: 'idle' });
  const fileInputRef = useRef(null);
  const docInputRef = useRef(null);
  const endRef = useRef(null);
  const recognitionRef = useRef(null);
  const recognitionInputRef = useRef('');
  const recognitionTranscriptRef = useRef('');
  const recognitionInterimRef = useRef('');
  const recognitionErrorRef = useRef('');
  const utteranceRef = useRef(null);
  const lastMessageIdRef = useRef(messages[messages.length - 1]?.id);
  const SpeechRecognition =
    typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition);
  const supportsSpeechSynthesis =
    typeof window !== 'undefined' && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;

  useEffect(() => {
    if (prefillPrompt) {
      setInput(prefillPrompt);
      setPrefillPrompt('');
    }
  }, [prefillPrompt, setPrefillPrompt]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, liveStages]);

  const stopSpeech = () => {
    if (supportsSpeechSynthesis) window.speechSynthesis.cancel();
    utteranceRef.current = null;
    setActiveSpeech({ id: null, status: 'idle' });
  };

  const speakMessage = (message) => {
    if (!supportsSpeechSynthesis) {
      setSpeechMessage(t('agent.speechUnsupported'));
      return;
    }
    stopSpeech();
    const speechLanguage = getSpeechLanguage(message.content, language);
    const voice = getSpeechVoice(window.speechSynthesis.getVoices(), speechLanguage);
    if (!voice) {
      setSpeechMessage(t('agent.voiceUnavailable', { language: speechLanguage.split('-')[0] }));
      return;
    }

    setSpeechMessage('');
    const utterance = new window.SpeechSynthesisUtterance(message.content);
    utterance.lang = speechLanguage;
    utterance.voice = voice;
    utterance.onend = () => {
      utteranceRef.current = null;
      setActiveSpeech({ id: null, status: 'idle' });
    };
    utterance.onerror = () => {
      utteranceRef.current = null;
      setActiveSpeech({ id: null, status: 'idle' });
      setSpeechMessage(t('agent.speechFailed'));
    };
    utteranceRef.current = utterance;
    setActiveSpeech({ id: message.id, status: 'playing' });
    window.speechSynthesis.speak(utterance);
  };

  useEffect(() => {
    try {
      localStorage.setItem('rk_voice_responses', String(autoSpeak));
    } catch {
      setSpeechMessage(t('agent.preferenceUnavailable'));
    }
  }, [autoSpeak, t]);

  useEffect(() => {
    const latestMessage = messages[messages.length - 1];
    if (!latestMessage || latestMessage.id === lastMessageIdRef.current) return;
    lastMessageIdRef.current = latestMessage.id;

    const markdownTableRows = (latestMessage.content.match(/^\s*\|.*\|\s*$/gm) || []).length;
    const isShortReply =
      latestMessage.role === 'assistant' &&
      !latestMessage.isError &&
      latestMessage.content.length <= 500 &&
      markdownTableRows < 3 &&
      !latestMessage.cards?.product_cards?.length &&
      !latestMessage.cards?.summary_cards?.length &&
      !latestMessage.cards?.alerts?.length &&
      !latestMessage.cards?.recommendations?.length &&
      !latestMessage.cards?.tables?.length &&
      !latestMessage.cards?.documents?.length &&
      !latestMessage.cards?.pending_actions?.length;
    if (autoSpeak && isShortReply) speakMessage(latestMessage);
  }, [messages, autoSpeak]);

  useEffect(
    () => () => {
      if (recognitionRef.current) {
        recognitionRef.current.cancelled = true;
        recognitionRef.current.recognition.abort();
      }
      if (supportsSpeechSynthesis) window.speechSynthesis.cancel();
    },
    [supportsSpeechSynthesis]
  );

  const startRecognition = () => {
    if (!SpeechRecognition) {
      setRecognitionMessage(t('agent.speechInputUnsupported'));
      return;
    }

    const recognition = new SpeechRecognition();
    const session = { recognition, cancelled: false };
    const selectedLocale = {
      en: 'en-IN',
      te: 'te-IN',
      hi: 'hi-IN',
      te_en: 'te-IN',
      hi_en: 'hi-IN',
    }[voiceLanguage];
    recognition.lang = selectedLocale || (navigator.language || 'en-IN');
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognitionInputRef.current = input;
    recognitionTranscriptRef.current = '';
    recognitionInterimRef.current = '';
    recognitionErrorRef.current = '';
    setIncompleteRecognition(false);
    setRecognitionMessage('');

    recognition.onresult = (event) => {
      let finalTranscript = '';
      let interimTranscript = '';
      for (let index = 0; index < event.results.length; index += 1) {
        const result = event.results[index];
        if (result.isFinal) finalTranscript += result[0].transcript;
        else interimTranscript += result[0].transcript;
      }
      recognitionTranscriptRef.current = finalTranscript.trim();
      recognitionInterimRef.current = interimTranscript.trim();
      const transcript = [finalTranscript, interimTranscript].filter(Boolean).join(' ').trim();
      if (transcript) setInput(transcript);
    };
    recognition.onerror = (event) => {
      const errorKeys = {
        'not-allowed': 'microphoneDenied',
        'service-not-allowed': 'microphoneDenied',
        'audio-capture': 'microphoneUnavailable',
        'no-speech': 'noSpeech',
        network: 'recognitionNetworkError',
        'language-not-supported': 'recognitionLanguageUnsupported',
        aborted: 'recognitionCancelled',
      };
      recognitionErrorRef.current = t(`agent.${errorKeys[event.error] || 'recognitionFailed'}`);
      setRecognitionMessage(recognitionErrorRef.current);
    };
    recognition.onend = () => {
      if (recognitionRef.current === session) recognitionRef.current = null;
      if (session.cancelled) return;
      setIsListening(false);
      if (!recognitionTranscriptRef.current) {
        setIncompleteRecognition(Boolean(recognitionInterimRef.current));
        setRecognitionMessage(recognitionErrorRef.current || (recognitionInterimRef.current
          ? t('agent.incompleteSpeech')
          : t('agent.noSpeech')));
        if (recognitionInterimRef.current) {
          setInput(recognitionInterimRef.current);
        } else if (!recognitionErrorRef.current) {
          setInput(recognitionInputRef.current);
        }
      } else {
        setIncompleteRecognition(false);
        setInput(recognitionTranscriptRef.current);
        const detectedLanguageKey = getDetectedTranscriptLanguage(recognitionTranscriptRef.current);
        const detectedLanguage = detectedLanguageKey ? t(`agent.${detectedLanguageKey}`) : '';
        setRecognitionMessage(
          detectedLanguage
            ? t('agent.transcriptReadyLanguage', { language: detectedLanguage })
            : t('agent.transcriptReady')
        );
      }
    };

    recognitionRef.current = session;
    setIsListening(true);
    try {
      recognition.start();
    } catch {
      recognitionRef.current = null;
      setIsListening(false);
      setRecognitionMessage(t('agent.recognitionFailed'));
    }
  };

  const stopRecognition = () => {
    recognitionRef.current?.recognition.stop();
  };

  const cancelRecognition = () => {
    const session = recognitionRef.current;
    if (session) {
      session.cancelled = true;
      recognitionRef.current = null;
      session.recognition.abort();
    }
    setIsListening(false);
    setIncompleteRecognition(false);
    setInput(recognitionInputRef.current);
    setRecognitionMessage(t('agent.recognitionCancelled'));
  };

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
    if (!input.trim() || isExecuting || isListening || incompleteRecognition) return;
    const text = input;
    const atts = attachments;
    const res = await sendCommand(text, atts);
    if (res?.ok) {
      setInput((current) => (current === text ? '' : current));
      setAttachments((current) => (current === atts ? [] : current));
    }
  };

  return (
    <div className={`agent-workspace flex flex-col rounded-2xl border border-beige dark:border-white/10 bg-white dark:bg-[#141C2F] shadow-luxury ${compact ? 'h-full' : 'min-h-[540px]'}`}>
      {/* Workspace Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-beige dark:border-white/10 px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-softBlue text-accentBlue dark:bg-navy dark:text-gold">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-serif text-base font-semibold text-navy dark:text-ivory">{t('agent.title')}</h2>
              <span className="rounded-full bg-softBlue px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-navy dark:bg-gold/15 dark:text-gold">
                {tStatus(settings.mode)} {t('agent.modeSuffix')}
              </span>
            </div>
            <p className="text-[11px] text-charcoal/60 dark:text-beige/60">
              {agentStatus.available
                ? t('agent.connectedHint', { model: agentStatus.model })
                : t('agent.keyNeededHint')}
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
            title={t('agent.newSession')}
            className="inline-flex items-center gap-1 rounded-xl border border-beige dark:border-white/15 px-2.5 py-1.5 text-xs font-medium hover:bg-beige/40 dark:hover:bg-white/10 transition"
          >
            <MessageSquarePlus className="h-3.5 w-3.5 text-gold" />
            {t('agent.newSession')}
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
              {t('agent.welcomeTitle')}
            </h3>
            <p className="mt-1.5 text-xs text-charcoal/65 dark:text-beige/65 leading-relaxed">
              {t('agent.welcomeDesc')}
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

              {m.attachments && m.attachments.length > 0 && (
                <div className="mb-2 flex flex-wrap gap-2">
                  {m.attachments.map((att, idx) =>
                    att.content_type?.startsWith('image/') || /\.(png|jpe?g|webp|svg)$/i.test(att.filename) ? (
                      <ProductPhoto
                        key={idx}
                        src={att.url}
                        alt={att.filename}
                        className="h-20 w-20 rounded-xl object-cover border border-gold/40"
                        fallbackClassName="flex h-20 w-20 items-center justify-center rounded-xl border border-gold/40 bg-softBlue text-slate-400 dark:bg-[#0D1321] dark:text-beige/50"
                      />
                    ) : (
                      <span key={idx} className="inline-flex items-center gap-1 rounded-lg bg-white/15 px-2.5 py-1 text-xs">
                        <FileText className="h-3.5 w-3.5" />
                        {att.filename}
                      </span>
                    )
                  )}
                </div>
              )}

              {m.role === 'assistant' ? (
                <AgentMessageContent content={m.content} />
              ) : (
                <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
              )}

              {m.role === 'assistant' && !m.isError && m.content && supportsSpeechSynthesis && (
                <div className="mt-2 flex items-center gap-1 border-t border-beige/60 pt-1.5 dark:border-white/10">
                  {activeSpeech.id === m.id && activeSpeech.status === 'playing' ? (
                    <button
                      type="button"
                      onClick={() => {
                        window.speechSynthesis.pause();
                        setActiveSpeech({ id: m.id, status: 'paused' });
                      }}
                      aria-label={t('agent.pauseSpeech')}
                      title={t('agent.pauseSpeech')}
                      className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] text-charcoal/70 hover:bg-beige/50 dark:text-beige/70 dark:hover:bg-white/10"
                    >
                      <Pause className="h-3.5 w-3.5" /> {t('agent.pauseSpeech')}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        if (activeSpeech.id === m.id && activeSpeech.status === 'paused') {
                          window.speechSynthesis.resume();
                          setActiveSpeech({ id: m.id, status: 'playing' });
                        } else {
                          speakMessage(m);
                        }
                      }}
                      aria-label={activeSpeech.id === m.id && activeSpeech.status === 'paused' ? t('agent.resumeSpeech') : t('agent.playSpeech')}
                      title={activeSpeech.id === m.id && activeSpeech.status === 'paused' ? t('agent.resumeSpeech') : t('agent.playSpeech')}
                      className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] text-charcoal/70 hover:bg-beige/50 dark:text-beige/70 dark:hover:bg-white/10"
                    >
                      {activeSpeech.id === m.id && activeSpeech.status === 'paused' ? (
                        <><Play className="h-3.5 w-3.5" /> {t('agent.resumeSpeech')}</>
                      ) : (
                        <><Volume2 className="h-3.5 w-3.5" /> {t('agent.playSpeech')}</>
                      )}
                    </button>
                  )}
                  {activeSpeech.id === m.id && (
                    <button
                      type="button"
                      onClick={stopSpeech}
                      aria-label={t('agent.stopSpeech')}
                      title={t('agent.stopSpeech')}
                      className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] text-charcoal/70 hover:bg-beige/50 dark:text-beige/70 dark:hover:bg-white/10"
                    >
                      <Square className="h-3 w-3" /> {t('agent.stopSpeech')}
                    </button>
                  )}
                </div>
              )}

              {m.role === 'assistant' && <StructuredAgentCards cards={m.cards} />}

              {m.cards?.pending_actions?.map((pa) => (
                <PendingActionCard key={pa.action_token} action={pa} />
              ))}

              {m.cards?.verifications?.map((ver, idx) => (
                <div key={idx} className="mt-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-700/40 p-2.5 text-xs text-emerald-900 dark:text-emerald-200">
                  <div className="font-semibold flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5" /> {t('agent.verifiedTitle')}
                  </div>
                  {ver.verification?.checks?.map((c, ci) => (
                    <div key={ci} className="mt-0.5 pl-5">• {c}</div>
                  ))}
                </div>
              ))}

              {m.cards?.documents && m.cards.documents.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {m.cards.documents.map((doc, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => openAuthenticatedFile(doc.url).catch((err) => showToast(err.message, 'error'))}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-navy text-ivory dark:bg-gold dark:text-navy px-3 py-1.5 text-xs font-semibold hover:opacity-90 transition"
                    >
                      <FileDown className="h-3.5 w-3.5" />
                      {doc.label}
                    </button>
                  ))}
                </div>
              )}

              <div className="mt-1.5 text-[10px] opacity-55">{formatDateTime(m.created_at)}</div>
            </div>
          </div>
        ))}

        {isExecuting && (
          <div className="flex justify-start">
            <div className="rounded-2xl border border-gold/40 bg-ivory dark:bg-[#1B2540] px-4 py-3 text-xs space-y-1.5 max-w-md">
              <div className="flex items-center gap-2 font-semibold text-navy dark:text-gold">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                {t('agent.executingPipeline')}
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

      <form onSubmit={handleSubmit} aria-busy={isExecuting} className="border-t border-beige dark:border-white/10 p-3.5">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="voice-language" className="sr-only">{t('agent.voiceLanguage')}</label>
            <select
              id="voice-language"
              value={voiceLanguage}
              onChange={(event) => setVoiceLanguage(event.target.value)}
              disabled={isListening}
              className="max-w-full rounded-lg border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] px-2 py-1.5 text-xs"
            >
              <option value="auto">{t('agent.voiceAuto')}</option>
              <option value="en">{t('agent.voiceEnglish')}</option>
              <option value="te">{t('agent.voiceTelugu')}</option>
              <option value="hi">{t('agent.voiceHindi')}</option>
              <option value="te_en">{t('agent.voiceTeluguEnglish')}</option>
              <option value="hi_en">{t('agent.voiceHindiEnglish')}</option>
            </select>
            {isListening && (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-red-600 dark:text-red-400" role="status">
                <span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />
                {t('agent.listening')}
              </span>
            )}
            {recognitionMessage && (
              <span className="text-xs text-charcoal/70 dark:text-beige/70" role="status">{recognitionMessage}</span>
            )}
            {SpeechRecognition && !isListening && recognitionMessage && (
              <button
                type="button"
                onClick={startRecognition}
                className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-navy hover:bg-beige/50 dark:text-gold dark:hover:bg-white/10"
              >
                <RotateCcw className="h-3 w-3" /> {t('agent.retry')}
              </button>
            )}
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={autoSpeak}
            aria-label={t('agent.autoSpeak')}
            disabled={!supportsSpeechSynthesis}
            onClick={() => {
              const nextValue = !autoSpeak;
              setAutoSpeak(nextValue);
              if (!nextValue) stopSpeech();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-charcoal/75 hover:bg-beige/50 disabled:opacity-40 dark:text-beige/75 dark:hover:bg-white/10"
          >
            <Volume2 className="h-3.5 w-3.5 text-gold" />
            <span>{t('agent.autoSpeak')}</span>
            <span className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${autoSpeak ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300' : 'bg-beige/70 dark:bg-white/10'}`}>
              {autoSpeak ? t('agent.enabled') : t('agent.disabled')}
            </span>
          </button>
        </div>
        {!SpeechRecognition && (
          <p className="mb-2 text-xs text-amber-700 dark:text-amber-300" role="status">{t('agent.speechInputUnsupported')}</p>
        )}
        {!supportsSpeechSynthesis && (
          <p className="mb-2 text-xs text-amber-700 dark:text-amber-300" role="status">{t('agent.speechUnsupported')}</p>
        )}
        {speechMessage && (
          <p className="mb-2 text-xs text-amber-700 dark:text-amber-300" role="status">{speechMessage}</p>
        )}
        <div className="flex items-end gap-2 rounded-2xl border border-beige dark:border-white/15 bg-ivory dark:bg-[#0D1321] p-2 focus-within:border-gold transition">
          <input ref={fileInputRef} type="file" accept="image/*" multiple className="hidden" onChange={handleFileChange} />
          <input ref={docInputRef} type="file" accept=".pdf,.csv,.txt,.xlsx,.docx" className="hidden" onChange={handleFileChange} />

          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            title={t('agent.attachImage')}
            className="rounded-xl p-2 text-charcoal/70 dark:text-beige/70 hover:bg-beige/50 dark:hover:bg-white/10 transition"
          >
            <ImagePlus className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => docInputRef.current?.click()}
            disabled={uploading}
            title={t('agent.attachDoc')}
            className="rounded-xl p-2 text-charcoal/70 dark:text-beige/70 hover:bg-beige/50 dark:hover:bg-white/10 transition"
          >
            <Paperclip className="h-4 w-4" />
          </button>

          <textarea
            rows={1}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              setIncompleteRecognition(false);
              setRecognitionMessage('');
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
            placeholder={t('agent.placeholder')}
            className="flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-charcoal/45 dark:placeholder:text-beige/40"
          />

          {isListening ? (
            <>
              <button
                type="button"
                onClick={stopRecognition}
                title={t('agent.stopListening')}
                aria-label={t('agent.stopListening')}
                className="rounded-xl p-2 text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/30"
              >
                <Square className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={cancelRecognition}
                title={t('agent.cancelListening')}
                aria-label={t('agent.cancelListening')}
                className="rounded-xl p-2 text-charcoal/70 hover:bg-beige/50 dark:text-beige/70 dark:hover:bg-white/10"
              >
                <X className="h-4 w-4" />
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={startRecognition}
              disabled={!SpeechRecognition || isExecuting || uploading}
              title={t('agent.startListening')}
              aria-label={t('agent.startListening')}
              className="rounded-xl p-2 text-charcoal/70 hover:bg-beige/50 disabled:opacity-40 dark:text-beige/70 dark:hover:bg-white/10"
            >
              <Mic className="h-4 w-4" />
            </button>
          )}

          <button
            type="submit"
            disabled={isExecuting || uploading || isListening || incompleteRecognition || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-accentBlue hover:bg-blue-700 dark:bg-gold dark:text-navy px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-40"
          >
            {isExecuting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
            {t('agent.execute')}
          </button>
        </div>
        <p className="mt-1.5 px-1 text-[10px] text-charcoal/50 dark:text-beige/50">
          {t('agent.voiceBrowserNote')}
        </p>
      </form>
    </div>
  );
}
