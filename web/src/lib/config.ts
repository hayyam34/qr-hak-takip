const API_URL_KEY = 'qht_api_base_url';
const TOKEN_KEY = 'qht_access_token';
const DEVICE_KEY = 'qht_device_id';
const THEME_KEY = 'qht_theme_pref';

export function normalizeBaseUrl(raw: string): string {
  return raw.trim().replace(/\/+$/, '');
}

export function validateApiUrl(raw: string): string {
  const clean = normalizeBaseUrl(raw);
  if (!clean) {
    throw new Error('API adresi boş olamaz.');
  }
  let parsed: URL;
  try {
    parsed = new URL(clean);
  } catch {
    throw new Error('Geçerli bir URL girin (örn. https://api.alanadiniz.com).');
  }
  const isLocal =
    parsed.hostname === 'localhost' ||
    parsed.hostname === '127.0.0.1' ||
    parsed.hostname === '::1';
  if (parsed.protocol === 'https:' || (parsed.protocol === 'http:' && isLocal)) {
    return clean;
  }
  throw new Error('Güvenlik için yalnızca HTTPS API adreslerine izin verilir.');
}

export function getSavedApiUrl(): string {
  // Note: `?api=` query parameter override was intentionally removed to prevent API hijacking links.
  const raw = localStorage.getItem(API_URL_KEY) || '';
  if (!raw) return '';
  try {
    return validateApiUrl(raw);
  } catch {
    localStorage.removeItem(API_URL_KEY);
    return '';
  }
}

export function saveApiUrl(url: string): string {
  const clean = validateApiUrl(url);
  const previous = normalizeBaseUrl(localStorage.getItem(API_URL_KEY) || '');
  if (previous && previous !== clean) {
    // Clear auth token when switching API hosts so JWTs never leak to another server
    localStorage.removeItem(TOKEN_KEY);
  }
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
