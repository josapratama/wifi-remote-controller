// frontend/src/api/client.js

export const getAuthTokens = () => ({
  ssoToken: localStorage.getItem('sso_token') || '',
  stepupToken: sessionStorage.getItem('stepup_token') || ''
});

export const setSsoToken = (token) => {
  if (token) localStorage.setItem('sso_token', token);
  else localStorage.removeItem('sso_token');
};

export const setStepupToken = (token) => {
  if (token) sessionStorage.setItem('stepup_token', token);
  else sessionStorage.removeItem('stepup_token');
};

export async function apiClient(endpoint, options = {}) {
  const { ssoToken, stepupToken } = getAuthTokens();
  const headers = {
    'Content-Type': 'application/json',
    ...(ssoToken ? {
      'X-Session-Token': ssoToken,
      'Authorization': `Bearer ${ssoToken}`
    } : {}),
    ...(stepupToken ? { 'X-StepUp-Token': stepupToken } : {}),
    ...(options.headers || {})
  };

  const response = await fetch(endpoint, {
    ...options,
    headers,
    credentials: 'include'
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    if (response.status === 401 && !endpoint.includes('/api/auth/stepup')) {
      window.dispatchEvent(new CustomEvent('auth_unauthorized'));
    }
    if (response.status === 403 && (data.detail?.code === 'stepup_required' || data.code === 'stepup_required')) {
      window.dispatchEvent(new CustomEvent('stepup_required'));
    }
    const error = new Error(
      typeof data.detail === 'string'
        ? data.detail
        : data.detail?.message || data.message || `Request failed (${response.status})`
    );
    error.status = response.status;
    error.data = data;
    throw error;
  }

  return data;
}

export const authApi = {
  checkMe: async () => {
    const { ssoToken } = getAuthTokens();
    const url = ssoToken ? `/api/auth/sso/me?token=${encodeURIComponent(ssoToken)}` : '/api/auth/sso/me';
    return apiClient(url);
  },

  directLogin: async (identifier, password, totpCode = '') => {
    return apiClient('/api/auth/sso/direct-login', {
      method: 'POST',
      body: JSON.stringify({ identifier, password, totpCode })
    });
  },

  verifyStepUp: async (password, totpCode = '') => {
    return apiClient('/api/auth/stepup', {
      method: 'POST',
      body: JSON.stringify({ password, totpCode })
    });
  },

  getStepUpStatus: async () => {
    return apiClient('/api/auth/stepup/status');
  },

  getSsoUrl: async () => {
    return apiClient('/api/auth/sso/url');
  },

  getSessions: async () => {
    return apiClient('/api/auth/sessions');
  },

  revokeOtherSessions: async () => {
    return apiClient('/api/auth/sessions/revoke-others', {
      method: 'POST',
      body: JSON.stringify({})
    });
  },

  logout: async () => {
    try {
      await apiClient('/api/auth/sso/logout', { method: 'POST' });
    } finally {
      setSsoToken('');
      localStorage.removeItem('sso_user');
      sessionStorage.clear();
    }
  }
};
