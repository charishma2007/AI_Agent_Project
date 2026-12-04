export const TOKEN_KEY = 'rk_owner_token';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

function apiUrl(path) {
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;
}

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || '';
}

export function setStoredToken(token, rememberMe = true) {
  localStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(TOKEN_KEY);
  if (token) {
    (rememberMe ? localStorage : sessionStorage).setItem(TOKEN_KEY, token);
  }
}

function messageFromPayload(payload) {
  if (typeof payload === 'string') return payload.trim();
  if (Array.isArray(payload)) {
    return payload.map(messageFromPayload).filter(Boolean).join('\n');
  }
  if (payload && typeof payload === 'object') {
    for (const key of ['detail', 'message', 'error', 'msg']) {
      const message = messageFromPayload(payload[key]);
      if (message) return message;
    }
  }
  return '';
}

export function getApiErrorMessage(error, fallback = 'Something went wrong. Please try again.') {
  const responseData = error && typeof error === 'object' ? error.response?.data : null;
  const apiMessage = messageFromPayload(responseData) || messageFromPayload(error?.data);
  if (apiMessage) return apiMessage;

  const code = error && typeof error === 'object' ? error.code : '';
  const message = messageFromPayload(error);
  if (
    error instanceof TypeError
    || code === 'ERR_NETWORK'
    || code === 'ECONNABORTED'
    || message === 'Network Error'
    || message === 'Failed to fetch'
  ) {
    return 'Unable to reach the server. Check your connection and try again.';
  }
  return message && message !== '[object Object]' ? message : fallback;
}

export async function apiFetch(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const resp = await fetch(apiUrl(path), { ...options, headers });
  if (resp.status === 401) {
    setStoredToken('');
    if (!window.location.pathname.includes('/login')) {
      window.location.href = '/login';
    }
    throw new Error('Authentication required.');
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(getApiErrorMessage(data, `Request failed (${resp.status})`));
  }
  return data;
}

export async function fetchFileBlob(path) {
  const token = getStoredToken();
  const protectedPath = path.startsWith('/pdfs/')
    ? `/api/legacy-business-files/${encodeURIComponent(path.split('/').pop())}`
    : path;
  const resp = await fetch(apiUrl(protectedPath), {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (resp.status === 401) {
    setStoredToken('');
    if (!window.location.pathname.includes('/login')) window.location.href = '/login';
    throw new Error('Authentication required.');
  }
  if (!resp.ok) {
    const data = await resp.json().catch(() => ({}));
    throw new Error(data.detail || `File request failed (${resp.status})`);
  }
  return resp.blob();
}

export async function openAuthenticatedFile(path) {
  const blob = await fetchFileBlob(path);
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
}

export async function uploadAttachment(file) {
  const form = new FormData();
  form.append('file', file);
  return apiFetch('/api/agent/upload', { method: 'POST', body: form });
}

export async function streamAgentCommand({ conversationId, message, attachments = [], onStage }) {
  const token = getStoredToken();
  const resp = await fetch(apiUrl('/api/agent/stream'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      conversation_id: conversationId,
      message,
      attachments,
    }),
  });

  if (resp.status === 401) {
    setStoredToken('');
    window.location.href = '/login';
    throw new Error('Authentication required.');
  }
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to stream AI command.');
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let finalResult = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() || '';

    for (const chunk of chunks) {
      const lines = chunk.split('\n');
      let eventType = 'message';
      let dataStr = '';
      for (const line of lines) {
        if (line.startsWith('event:')) eventType = line.slice(6).trim();
        else if (line.startsWith('data:')) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      const parsed = JSON.parse(dataStr);
      if (eventType === 'stage' && onStage) {
        onStage(parsed);
      } else if (eventType === 'done') {
        finalResult = parsed;
      }
    }
  }
  return finalResult;
}

export function formatINR(amount) {
  const num = Number(amount || 0);
  return `₹${num.toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
}

export function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}
