import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { apiFetch, getStoredToken, openAuthenticatedFile, setStoredToken, streamAgentCommand } from '../api';
import {
  SUPPORTED_LANGUAGES,
  getSavedLanguage,
  normalizeLanguage,
  saveLanguage,
  translate,
  translateStatus,
} from '../i18n';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [owner, setOwner] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [language, setLanguageState] = useState(() => getSavedLanguage());
  const [documentLanguage, setDocumentLanguage] = useState(() => getSavedLanguage());
  const [settings, setSettings] = useState({
    business_name: 'RK Fashion World',
    tagline: 'You Command. AI Executes.',
    mode: 'retail',
    theme: 'light',
    language: getSavedLanguage(),
    notifications_enabled: true,
  });
  const [agentStatus, setAgentStatus] = useState({ available: true, model: '', message: 'Checking...' });
  const [notifications, setNotifications] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [isExecuting, setIsExecuting] = useState(false);
  const [liveStages, setLiveStages] = useState([]);
  const commandInFlightRef = useRef(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [prefillPrompt, setPrefillPrompt] = useState('');
  const [syncVersion, setSyncVersion] = useState(0);
  const [toast, setToast] = useState(null);

  const t = useCallback((key, vars = {}) => translate(language, key, vars), [language]);
  const tStatus = useCallback((status) => translateStatus(language, status), [language]);

  const showToast = useCallback((message, type = 'success') => {
    setToast({ id: Date.now(), message, type });
    setTimeout(() => setToast(null), 4500);
  }, []);

  const triggerSync = useCallback(() => {
    setSyncVersion((v) => v + 1);
  }, []);

  // Apply light/dark theme and html lang
  useEffect(() => {
    const root = document.documentElement;
    if (settings.theme === 'dark') root.classList.add('dark');
    else root.classList.remove('dark');
    root.lang = language;
  }, [settings.theme, language]);

  const setLanguage = useCallback(
    async (nextLang) => {
      const code = saveLanguage(nextLang);
      setLanguageState(code);
      setDocumentLanguage(code);
      setSettings((prev) => ({ ...prev, language: code }));
      const langObj = SUPPORTED_LANGUAGES.find((l) => l.code === code);
      showToast(translate(code, 'common.langToast', { lang: langObj ? langObj.native : code }), 'info');

      if (getStoredToken()) {
        try {
          await apiFetch('/api/settings/preferences', {
            method: 'PATCH',
            body: JSON.stringify({ language: code }),
          });
        } catch {
          // UI preference already saved locally
        }
      }
    },
    [showToast]
  );

  const loadBootstrap = useCallback(async () => {
    const token = getStoredToken();
    const localLang = getSavedLanguage();
    if (!token) {
      setOwner(null);
      setAuthLoading(false);
      return;
    }
    try {
      const [me, bizSettings, status, notifs, convs] = await Promise.all([
        apiFetch('/api/auth/me'),
        apiFetch('/api/settings'),
        apiFetch('/api/agent/status'),
        apiFetch('/api/notifications'),
        apiFetch('/api/agent/conversations'),
      ]);
      setOwner(me);

      // Preserve localStorage choice if present; otherwise adopt backend setting
      const hasStored = Boolean(localStorage.getItem('rk_ui_language'));
      const effectiveLang = hasStored ? localLang : saveLanguage(bizSettings.language || 'en');
      setLanguageState(effectiveLang);
      setDocumentLanguage(effectiveLang);
      setSettings({ ...bizSettings, language: effectiveLang });

      if (hasStored && normalizeLanguage(bizSettings.language) !== effectiveLang) {
        apiFetch('/api/settings/preferences', {
          method: 'PATCH',
          body: JSON.stringify({ language: effectiveLang }),
        }).catch(() => {});
      }

      setAgentStatus(status);
      setNotifications(notifs.notifications || []);
      setConversations(convs || []);
      if (convs && convs.length > 0) {
        setActiveConversationId(convs[0].id);
        const detail = await apiFetch(`/api/agent/conversations/${convs[0].id}`);
        setMessages(detail.messages || []);
      }
    } catch {
      setOwner(null);
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBootstrap();
  }, [loadBootstrap]);

  const refreshNotifications = useCallback(async () => {
    if (!getStoredToken()) return;
    try {
      const res = await apiFetch('/api/notifications');
      setNotifications(res.notifications || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (syncVersion > 0) {
      refreshNotifications();
      apiFetch('/api/settings')
        .then((s) => setSettings((prev) => ({ ...s, language: prev.language || getSavedLanguage() })))
        .catch(() => {});
    }
  }, [syncVersion, refreshNotifications]);

  const login = async (identifier, password, rememberMe) => {
    const data = await apiFetch('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ identifier, password, remember_me: rememberMe }),
    });
    setStoredToken(data.access_token, rememberMe);
    setOwner(data.owner);
    await loadBootstrap();
    return data.owner;
  };

  const logout = async ({ sessionAlreadyRevoked = false } = {}) => {
    let logoutError = null;
    try {
      if (!sessionAlreadyRevoked && getStoredToken()) {
        await apiFetch('/api/auth/logout', { method: 'POST' });
      }
    } catch (err) {
      logoutError = err;
    } finally {
      setStoredToken('');
      setOwner(null);
      setMessages([]);
      setConversations([]);
      setActiveConversationId(null);
      // Keep localStorage language preference intact across logout/login!
    }
    if (logoutError) showToast('Signed out locally, but the server could not confirm session revocation.', 'error');
  };

  const setOwnerProfile = (profile) => setOwner(profile);

  const updatePreferences = async (patch) => {
    if (patch.language) {
      await setLanguage(patch.language);
      return;
    }
    const updated = await apiFetch('/api/settings/preferences', {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
    setSettings((prev) => ({ ...prev, ...updated }));
    if (patch.mode) {
      showToast(t('common.modeToast', { mode: tStatus(patch.mode) }), 'info');
    }
  };

  const openDocumentPdf = async (docType, docNumber, langOverride = null) => {
    const targetLang = normalizeLanguage(langOverride || documentLanguage || language);
    try {
      const res = await apiFetch(`/api/documents/${docType}/${encodeURIComponent(docNumber)}/render?lang=${targetLang}`, {
        method: 'POST',
      });
      if (res.pdf_url) {
        await openAuthenticatedFile(res.pdf_url);
      }
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const selectConversation = async (convId) => {
    setActiveConversationId(convId);
    const detail = await apiFetch(`/api/agent/conversations/${convId}`);
    setMessages(detail.messages || []);
  };

  const startNewConversation = async () => {
    const created = await apiFetch('/api/agent/conversations', { method: 'POST' });
    setActiveConversationId(created.id);
    setMessages([]);
    setConversations((prev) => [created, ...prev]);
    return created.id;
  };

  const sendCommand = async (text, attachments = []) => {
    const trimmed = (text || '').trim();
    if (!trimmed || isExecuting || commandInFlightRef.current) return null;

    commandInFlightRef.current = true;
    setIsExecuting(true);
    setLiveStages([{ label: 'Understanding instruction', status: 'in_progress' }]);

    const tempUserMsg = {
      id: `temp-${Date.now()}`,
      role: 'user',
      content: trimmed,
      attachments,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    try {
      const result = await streamAgentCommand({
        conversationId: activeConversationId,
        message: trimmed,
        attachments,
        onStage: (st) => {
          setLiveStages((prev) => {
            const donePrev = prev.map((p) => ({ ...p, status: 'completed' }));
            if (donePrev.some((p) => p.label === st.label)) return donePrev;
            return [...donePrev, st];
          });
        },
      });

      if (!result || !result.ok) {
        const errText = result?.error || 'AI Agent failed to execute instruction.';
        setMessages((prev) => [
          ...prev,
          {
            id: `err-${Date.now()}`,
            role: 'assistant',
            content: errText,
            isError: true,
            stages: result?.stages || [{ label: 'Execution Failed', status: 'failed' }],
            created_at: new Date().toISOString(),
          },
        ]);
        showToast(errText, 'error');
        return result;
      }

      if (result.conversation_id && result.conversation_id !== activeConversationId) {
        setActiveConversationId(result.conversation_id);
      }

      const convId = result.conversation_id || activeConversationId;
      const [detail, convList] = await Promise.all([
        apiFetch(`/api/agent/conversations/${convId}`),
        apiFetch('/api/agent/conversations'),
      ]);
      setMessages(detail.messages || []);
      setConversations(convList || []);
      if (result.mutated_database) {
        triggerSync();
      }
      return result;
    } catch (err) {
      const errorMessage =
        err instanceof TypeError && /fetch|network/i.test(err.message)
          ? t('agent.commandNetworkError')
          : err.message || t('agent.executionFailed');
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: 'assistant',
          content: errorMessage,
          isError: true,
          created_at: new Date().toISOString(),
        },
      ]);
      showToast(errorMessage, 'error');
      return null;
    } finally {
      commandInFlightRef.current = false;
      setIsExecuting(false);
      setLiveStages([]);
    }
  };

  const confirmAction = async (actionToken) => {
    try {
      const res = await apiFetch(`/api/agent/actions/${actionToken}/confirm`, { method: 'POST' });
      if (activeConversationId) {
        const detail = await apiFetch(`/api/agent/conversations/${activeConversationId}`);
        setMessages(detail.messages || []);
      }
      triggerSync();
      showToast(res.already_executed ? res.message : t('common.executedToast', { title: res.title }), 'success');
      return res;
    } catch (err) {
      showToast(err.message, 'error');
      throw err;
    }
  };

  const cancelAction = async (actionToken) => {
    try {
      const res = await apiFetch(`/api/agent/actions/${actionToken}/cancel`, { method: 'POST' });
      if (activeConversationId) {
        const detail = await apiFetch(`/api/agent/conversations/${activeConversationId}`);
        setMessages(detail.messages || []);
      }
      showToast(t('common.cancelledToast'), 'info');
      return res;
    } catch (err) {
      showToast(err.message, 'error');
      throw err;
    }
  };

  const openAgentWithPrompt = (promptText = '', autoSend = false) => {
    setDrawerOpen(true);
    if (autoSend && promptText) {
      sendCommand(promptText);
    } else {
      setPrefillPrompt(promptText);
    }
  };

  const markNotificationRead = async (id) => {
    await apiFetch(`/api/notifications/${id}/read`, { method: 'POST' });
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
  };

  return (
    <AppContext.Provider
      value={{
        owner,
        authLoading,
        language,
        setLanguage,
        documentLanguage,
        setDocumentLanguage,
        t,
        tStatus,
        openDocumentPdf,
        settings,
        agentStatus,
        notifications,
        conversations,
        activeConversationId,
        messages,
        isExecuting,
        liveStages,
        drawerOpen,
        setDrawerOpen,
        prefillPrompt,
        setPrefillPrompt,
        syncVersion,
        toast,
        showToast,
        triggerSync,
        login,
        logout,
        setOwnerProfile,
        updatePreferences,
        selectConversation,
        startNewConversation,
        sendCommand,
        confirmAction,
        cancelAction,
        openAgentWithPrompt,
        markNotificationRead,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  return useContext(AppContext);
}
