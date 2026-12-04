import React from 'react';
import { Globe } from 'lucide-react';
import { SUPPORTED_LANGUAGES } from '../i18n';
import { useApp } from '../context/AppContext';

export default function DocLanguagePicker() {
  const { documentLanguage, setDocumentLanguage, t } = useApp();

  return (
    <div className="inline-flex items-center gap-1.5 rounded-xl border border-beige dark:border-white/15 bg-white dark:bg-[#141C2F] px-2.5 py-1.5 text-xs">
      <Globe className="h-3.5 w-3.5 text-gold shrink-0" />
      <span className="opacity-70 hidden sm:inline">{t('common.docLang')}:</span>
      <select
        aria-label={t('common.docLang')}
        value={documentLanguage}
        onChange={(e) => setDocumentLanguage(e.target.value)}
        className="bg-transparent font-semibold text-navy dark:text-gold outline-none cursor-pointer"
      >
        {SUPPORTED_LANGUAGES.map((l) => (
          <option key={l.code} value={l.code} className="bg-white dark:bg-[#141C2F] text-charcoal dark:text-ivory">
            {l.native}
          </option>
        ))}
      </select>
    </div>
  );
}
