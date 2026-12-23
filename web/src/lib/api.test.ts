import { describe, expect, it, vi } from 'vitest';
import { ApiError, apiRequest } from './api';
import { playFeedback } from './audio';
import { formatKurus, normalizeBaseUrl } from './config';

describe('web api & config helpers', () => {
  it('normalizes trailing slashes on API base URL', () => {
    expect(normalizeBaseUrl('https://api.example.com///')).toBe('https://api.example.com');
  });

  it('formats kurus as TRY currency', () => {
    const out = formatKurus(1550);
    expect(out).toMatch(/15,50/);
  });

  it('attaches Authorization, X-Device-Id, and Idempotency-Key headers', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'ok' }),
    });

    const data = await apiRequest<{ status: string }>(
      {
        baseUrl: 'https://api.example.com/',
        token: 'jwt-123',
        deviceId: 'web-device-1',
        fetchImpl: mockFetch as unknown as typeof fetch,
      },
      '/api/v1/qr/confirm',
      { method: 'POST', body: { qr_token: 'QHT1.abc.def' }, idempotent: true },
    );

    expect(data.status).toBe('ok');
    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe('https://api.example.com/api/v1/qr/confirm');
    expect(init.headers['Authorization']).toBe('Bearer jwt-123');
    expect(init.headers['X-Device-Id']).toBe('web-device-1');
    expect(init.headers['Idempotency-Key']).toBeTruthy();
  });

  it('throws structured ApiError when server rejects', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({ detail: { code: 'MEMBER_REVOKED', detail: 'Yetkiniz iptal edildi' } }),
    });

    await expect(
      apiRequest(
        {
          baseUrl: 'https://api.example.com',
          deviceId: 'web-dev',
          fetchImpl: mockFetch as unknown as typeof fetch,
        },
        '/api/v1/test',
      ),
    ).rejects.toMatchObject<Partial<ApiError>>({
      status: 403,
      code: 'MEMBER_REVOKED',
    });
  });

  it('plays local audio asset first, then falls back to Turkish TTS', async () => {
    const tryPlayOk = vi.fn().mockResolvedValue(undefined);
    const speak = vi.fn().mockResolvedValue(undefined);

    const resAsset = await playFeedback('approved', { tryPlayFile: tryPlayOk, speakTurkish: speak });
    expect(resAsset).toBe('asset');
    expect(tryPlayOk).toHaveBeenCalledWith('./audio/onaylandi.mp3');
    expect(speak).not.toHaveBeenCalled();

    const tryPlayFail = vi.fn().mockRejectedValue(new Error('missing'));
    const resTts = await playFeedback('invalid', { tryPlayFile: tryPlayFail, speakTurkish: speak });
    expect(resTts).toBe('tts');
    expect(speak).toHaveBeenCalledWith('İşlem geçersiz');
  });
});
