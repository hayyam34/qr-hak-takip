import { generateIdempotencyKey, normalizeBaseUrl } from './config';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export interface ApiClientOptions {
  baseUrl: string;
  token?: string | null;
  deviceId: string;
  fetchImpl?: typeof fetch;
}

export async function apiRequest<T>(
  opts: ApiClientOptions,
  path: string,
  init: {
    method?: string;
    body?: unknown;
    idempotent?: boolean;
    idempotencyKey?: string;
  } = {},
): Promise<T> {
  const base = normalizeBaseUrl(opts.baseUrl);
  if (!base) {
    throw new ApiError(0, 'NO_API_URL', 'Lütfen önce Ayarlar bölümünden Cloudflare Tunnel HTTPS API adresini girin.');
  }

  const headers: Record<string, string> = {
    'X-Device-Id': opts.deviceId,
  };
  if (opts.token) {
    headers['Authorization'] = `Bearer ${opts.token}`;
  }
  if (init.body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (init.idempotent || init.idempotencyKey) {
    headers['Idempotency-Key'] = init.idempotencyKey || generateIdempotencyKey();
  }

  const f = opts.fetchImpl || fetch;
  const res = await f(`${base}${path}`, {
    method: init.method || 'GET',
    headers,
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
  });

  if (!res.ok) {
    let code = 'HTTP_ERROR';
    let detail = `İstek başarısız (${res.status})`;
    try {
      const errJson = (await res.json()) as { detail?: string | { code?: string; detail?: string } };
      if (typeof errJson.detail === 'string') {
        detail = errJson.detail;
      } else if (errJson.detail && typeof errJson.detail === 'object') {
        code = errJson.detail.code || code;
        detail = errJson.detail.detail || detail;
      }
    } catch {
      // Keep default error message
    }
    throw new ApiError(res.status, code, detail);
  }

  return (await res.json()) as T;
}

export async function pingHealth(baseUrl: string, fetchImpl?: typeof fetch): Promise<{ status: string; smtp_mode?: string }> {
  const base = normalizeBaseUrl(baseUrl);
  if (!base) throw new ApiError(0, 'NO_API_URL', 'API adresi boş.');
  const f = fetchImpl || fetch;
  const res = await f(`${base}/health`, { method: 'GET' });
  if (!res.ok) throw new ApiError(res.status, 'HEALTH_FAILED', `Sunucu yanıt vermedi (${res.status})`);
  return (await res.json()) as { status: string; smtp_mode?: string };
}
