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
    ...(ssoToken ? { 'X-SSO-Token': ssoToken } : {}),
    ...(stepupToken ? { 'X-StepUp-Token': stepupToken } : {}),
    ...(options.headers || {})
  };

  const response = await fetch(endpoint, {
    ...options,
    headers
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const error = new Error(data.detail || data.message || `Request failed (${response.status})`);
    error.status = response.status;
    error.data = data;
    throw error;
  }

  return data;
}
