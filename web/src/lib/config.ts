const API_URL_KEY = 'qht_api_base_url';
const TOKEN_KEY = 'qht_access_token';
const DEVICE_KEY = 'qht_device_id';
const THEME_KEY = 'qht_theme_pref';

export function normalizeBaseUrl(raw: string): string {
  return raw.trim().replace(/\/+$/, '');
}

export function getSavedApiUrl(): string {
  const params = new URLSearchParams(window.location.search);
  const queryApi = params.get('api');
  if (queryApi) {
    const clean = normalizeBaseUrl(queryApi);
    localStorage.setItem(API_URL_KEY, clean);
    return clean;
  }
  return normalizeBaseUrl(localStorage.getItem(API_URL_KEY) || '');
}

export function saveApiUrl(url: string): string {
  const clean = normalizeBaseUrl(url);
  localStorage.setItem(API_URL_KEY, clean);
  return clean;
}

export async function loadRuntimeConfig(): Promise<string> {
  const saved = getSavedApiUrl();
  if (saved) return saved;
  try {
    const res = await fetch('./config.json', { cache: 'no-store' });
    if (res.ok) {
      const json = (await res.json()) as { apiBaseUrl?: string };
      if (json.apiBaseUrl) {
        return saveApiUrl(json.apiBaseUrl);
      }
    }
  } catch {
    // Offline or missing config.json — user can enter URL in settings
  }
  return '';
}

export function getOrCreateDeviceId(): string {
  let id = localStorage.getItem(DEVICE_KEY);
  if (!id) {
    const random =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID().slice(0, 12)
        : Math.random().toString(36).slice(2, 14);
    id = `web-${random}`;
    localStorage.setItem(DEVICE_KEY, id);
  }
  return id;
}

export function getSavedToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function saveToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export function getSavedTheme(): 'system' | 'light' | 'dark' {
  const val = localStorage.getItem(THEME_KEY);
  if (val === 'light' || val === 'dark' || val === 'system') return val;
  return 'system';
}

export function saveTheme(theme: 'system' | 'light' | 'dark'): void {
  localStorage.setItem(THEME_KEY, theme);
}

export function generateIdempotencyKey(prefix = 'web'): string {
  const part =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  return `${prefix}-${part}`;
}

export function formatKurus(kurus: number): string {
  return new Intl.NumberFormat('tr-TR', {
    style: 'currency',
    currency: 'TRY',
  }).format(kurus / 100);
}
