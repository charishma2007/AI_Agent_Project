import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiFetch, getStoredToken, setStoredToken, streamAgentCommand } from '../api';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [owner, setOwner] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [settings, setSettings] = useState({
    business_name: 'RK Fashion World',
    tagline: 'You Command. AI Executes.',
    mode: 'retail',
    theme: 'light',
    language: 'en',
    notifications_enabled: true,
  });
  const [agentStatus, setAgentStatus] = useState({ available: true, model: '', message: 'Checking...' });
  const [notifications, setNotifications] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [isExecuting, setIsExecuting] = useState(false);
  const [liveStages, setLiveStages] = useState([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [prefillPrompt, setPrefillPrompt] = useState('');
  const [syncVersion, setSyncVersion] = useState(0);
  const [toast, setToast] = useState(null);

  const showToast = useCallback((message, type = 'success') => {
    setToast({ id: Date.now(), message, type });
    setTimeout(() => setToast(null), 4500);
  }, []);

  const triggerSync = useCallback(() => {
    setSyncVersion((v) => v + 1);
  }, []);

  // Apply light/dark theme on documentElement
  useEffect(() => {
    const root = document.documentElement;
    if (settings.theme === 'dark') root.classList.add('dark');
    else root.classList.remove('dark');
  }, [settings.theme]);

  const loadBootstrap = useCallback(async () => {
    const token = getStoredToken();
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
      setSettings(bizSettings);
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
      apiFetch('/api/settings').then(setSettings).catch(() => {});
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

  const logout = () => {
    setStoredToken('');
    setOwner(null);
    setMessages([]);
    setConversations([]);
    setActiveConversationId(null);
  };

  const updatePreferences = async (patch) => {
    const updated = await apiFetch('/api/settings/preferences', {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
    setSettings((prev) => ({ ...prev, ...updated }));
    if (patch.mode) {
      showToast(`Switched to ${patch.mode.toUpperCase()} business mode`, 'info');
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
    if (!trimmed || isExecuting) return null;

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
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: 'assistant',
          content: err.message,
          isError: true,
          created_at: new Date().toISOString(),
        },
      ]);
      showToast(err.message, 'error');
      return null;
    } finally {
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
      showToast(res.already_executed ? res.message : `Executed & verified: ${res.title}`, 'success');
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
      showToast('Pending operation cancelled.', 'info');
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
