import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import QRCode from 'qrcode';
import {
  CheckCircle2,
  LogOut,
  Mail,
  Monitor,
  Moon,
  PlusCircle,
  QrCode,
  RefreshCw,
  Settings,
  ShieldAlert,
  Store,
  Sun,
  User as UserIcon,
  Wallet,
} from 'lucide-react';
import { apiRequest, pingHealth } from './lib/api';
import { playFeedback } from './lib/audio';
import {
  formatKurus,
  getOrCreateDeviceId,
  getSavedTheme,
  getSavedToken,
  loadRuntimeConfig,
  saveApiUrl,
  saveTheme,
  saveToken,
} from './lib/config';
import type {
  CustomerLookupItem,
  CustomerSummary,
  LedgerEntry,
  Member,
  Membership,
  MerchantReport,
  Product,
  QrInspect,
  RedeemIntent,
  Role,
  ThemePref,
  User,
} from './types';

function todayIsoLocal(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function daysAgoIsoLocal(daysAgo: number): string {
  const d = new Date();
  d.setDate(d.getDate() - daysAgo);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export default function App() {
  const [themePref, setThemePref] = useState<ThemePref>(() => getSavedTheme());
  const [apiUrl, setApiUrl] = useState<string>('');
  const [draftApiUrl, setDraftApiUrl] = useState<string>('');
  const [showSettings, setShowSettings] = useState<boolean>(false);
  const [healthText, setHealthText] = useState<string>('');

  const deviceId = useMemo(() => getOrCreateDeviceId(), []);
  const [token, setToken] = useState<string | null>(() => getSavedToken());
  const [user, setUser] = useState<User | null>(null);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [activeMerchantId, setActiveMerchantId] = useState<string>('');

  const [mode, setMode] = useState<'customer' | 'merchant'>('customer');
  const [customerTab, setCustomerTab] = useState<'rights' | 'history'>('rights');
  const [merchantTab, setMerchantTab] = useState<'qr' | 'load' | 'products' | 'staff' | 'audit'>('qr');
  const [merchantReportView, setMerchantReportView] = useState<'earnings' | 'balances' | 'entries'>('earnings');
  const [authTab, setAuthTab] = useState<'login' | 'register' | 'verify'>('login');

  const [notice, setNotice] = useState<{ kind: 'error' | 'success' | 'warning'; text: string } | null>(null);
  const [busy, setBusy] = useState<boolean>(false);

  // Auth forms
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [otpCode, setOtpCode] = useState('');

  // Customer data
  const [summary, setSummary] = useState<CustomerSummary | null>(null);
  const [custStartDate, setCustStartDate] = useState<string>(daysAgoIsoLocal(29));
  const [custEndDate, setCustEndDate] = useState<string>(todayIsoLocal());
  const [qrInput, setQrInput] = useState('');
  const [inspectedQr, setInspectedQr] = useState<QrInspect | null>(null);

  // Merchant data
  const [newMerchantName, setNewMerchantName] = useState('');
  const [products, setProducts] = useState<Product[]>([]);
  const [customers, setCustomers] = useState<CustomerLookupItem[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [merchantReport, setMerchantReport] = useState<MerchantReport | null>(null);
  const [auditStartDate, setAuditStartDate] = useState<string>(daysAgoIsoLocal(29));
  const [auditEndDate, setAuditEndDate] = useState<string>(todayIsoLocal());

  // Merchant forms
  const [prodName, setProdName] = useState('');
  const [prodUnit, setProdUnit] = useState('adet');
  const [prodPriceTL, setProdPriceTL] = useState('15');
  const [loadEmail, setLoadEmail] = useState('');
  const [loadProductId, setLoadProductId] = useState('');
  const [loadQty, setLoadQty] = useState('1');
  const [loadNote, setLoadNote] = useState('');

  const [qrEmail, setQrEmail] = useState('');
  const [qrProductId, setQrProductId] = useState('');
  const [qrQty, setQrQty] = useState('1');
  const [activeIntent, setActiveIntent] = useState<RedeemIntent | null>(null);
  const [qrDataUrl, setQrDataUrl] = useState<string>('');
  const [qrCountdown, setQrCountdown] = useState<number>(0);

  const [staffEmail, setStaffEmail] = useState('');
  const [staffRole, setStaffRole] = useState<Role>('REDEEM_ONLY');
  const [staffDeviceId, setStaffDeviceId] = useState('');
  const [staffDeviceLabel, setStaffDeviceLabel] = useState('');

  const [refundEntry, setRefundEntry] = useState<LedgerEntry | null>(null);
  const [refundReason, setRefundReason] = useState('');

  const pollTimerRef = useRef<number | null>(null);

  const activeMembership = useMemo(
    () => memberships.find((m) => m.merchant_id === activeMerchantId) || null,
    [memberships, activeMerchantId],
  );

  // Theme application
  useEffect(() => {
    saveTheme(themePref);
    const apply = () => {
      const dark =
        themePref === 'dark' ||
        (themePref === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
      document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    };
    apply();
    if (themePref === 'system') {
      const mq = window.matchMedia('(prefers-color-scheme: dark)');
      mq.addEventListener('change', apply);
      return () => mq.removeEventListener('change', apply);
    }
  }, [themePref]);

  // Initial config load
  useEffect(() => {
    loadRuntimeConfig().then((loaded) => {
      setApiUrl(loaded);
      setDraftApiUrl(loaded);
      if (!loaded) setShowSettings(true);
    });
  }, []);

  const callApi = useCallback(
    <T,>(path: string, init: { method?: string; body?: unknown; idempotent?: boolean } = {}) =>
      apiRequest<T>({ baseUrl: apiUrl, token, deviceId }, path, init),
    [apiUrl, token, deviceId],
  );

  const loadMe = useCallback(async () => {
    if (!token || !apiUrl) return;
    try {
      const data = await callApi<{ user: User; memberships: Membership[] }>('/api/v1/auth/me');
      setUser(data.user);
      setMemberships(data.memberships);
      if (data.memberships.length > 0) {
        setActiveMerchantId((prev) =>
          prev && data.memberships.some((m) => m.merchant_id === prev) ? prev : data.memberships[0].merchant_id,
        );
      }
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
      if ((err as { status?: number }).status === 401) {
        saveToken(null);
        setToken(null);
        setUser(null);
      }
    }
  }, [token, apiUrl, callApi]);

  const loadCustomerSummary = useCallback(async () => {
    if (!token || !apiUrl) return;
    try {
      const tzOffset = -new Date().getTimezoneOffset();
      const qs = `start_date=${encodeURIComponent(custStartDate)}&end_date=${encodeURIComponent(custEndDate)}&tz_offset_minutes=${tzOffset}`;
      const data = await callApi<CustomerSummary>(`/api/v1/reports/customer/summary?${qs}`);
      setSummary(data);
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    }
  }, [token, apiUrl, custStartDate, custEndDate, callApi]);

  const loadMerchantData = useCallback(async () => {
    if (!token || !apiUrl || !activeMerchantId || !activeMembership) return;
    try {
      const [prods, custs] = await Promise.all([
        callApi<Product[]>(`/api/v1/merchants/${activeMerchantId}/products?include_inactive=true`),
        callApi<CustomerLookupItem[]>(`/api/v1/merchants/${activeMerchantId}/customers`),
      ]);
      setProducts(prods);
      setCustomers(custs);
      if (prods.length > 0) {
        setLoadProductId((p) => p || prods[0].id);
        setQrProductId((p) => p || prods[0].id);
      }
      if (activeMembership.role === 'OWNER' || activeMembership.role === 'FULL_STAFF') {
        const tzOffset = -new Date().getTimezoneOffset();
        const qs = `start_date=${encodeURIComponent(auditStartDate)}&end_date=${encodeURIComponent(auditEndDate)}&tz_offset_minutes=${tzOffset}`;
        const [memList, rptData] = await Promise.all([
          callApi<Member[]>(`/api/v1/merchants/${activeMerchantId}/members`),
          callApi<MerchantReport>(`/api/v1/merchants/${activeMerchantId}/reports/overview?${qs}`),
        ]);
        setMembers(memList);
        setMerchantReport(rptData);
      }
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    }
  }, [token, apiUrl, activeMerchantId, activeMembership, auditStartDate, auditEndDate, callApi]);

  useEffect(() => {
    loadMe();
  }, [loadMe]);

  useEffect(() => {
    if (user && mode === 'customer') loadCustomerSummary();
    if (user && mode === 'merchant' && activeMerchantId) loadMerchantData();
  }, [user, mode, activeMerchantId, loadCustomerSummary, loadMerchantData]);

  // Poll active QR intent
  useEffect(() => {
    if (pollTimerRef.current) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (!activeIntent || activeIntent.status !== 'PENDING' || !activeMerchantId) return;

    const tick = () => {
      const left = Math.max(0, Math.floor((new Date(activeIntent.expires_at).getTime() - Date.now()) / 1000));
      setQrCountdown(left);
    };
    tick();
    const countdownTimer = window.setInterval(tick, 1000);

    pollTimerRef.current = window.setInterval(async () => {
      try {
        const updated = await callApi<RedeemIntent>(
          `/api/v1/merchants/${activeMerchantId}/redeem-intents/${activeIntent.id}`,
        );
        setActiveIntent((prev) => (prev ? { ...updated, qr_token: prev.qr_token } : updated));
        if (updated.status === 'REDEEMED') {
          setNotice({ kind: 'success', text: 'Müşteri karekodu onayladı! Hak düşümü tamamlandı.' });
          await playFeedback('approved');
          loadMerchantData();
        }
      } catch {
        // Ignore transient poll errors
      }
    }, 2500);

    return () => {
      window.clearInterval(countdownTimer);
      if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
    };
  }, [activeIntent?.id, activeIntent?.status, activeMerchantId, callApi, loadMerchantData]);

  async function handleSaveSettings() {
    let saved: string;
    try {
      const prev = apiUrl;
      saved = saveApiUrl(draftApiUrl);
      if (prev && prev !== saved) {
        setToken(null);
        setUser(null);
        setMemberships([]);
        setActiveMerchantId('');
        setSummary(null);
      }
      setApiUrl(saved);
    } catch (err) {
      setHealthText(`Hata: ${(err as Error).message}`);
      setNotice({ kind: 'error', text: (err as Error).message });
      return;
    }
    setHealthText('Kontrol ediliyor...');
    try {
      const res = await pingHealth(saved);
      setHealthText(`Bağlantı başarılı (durum: ${res.status})`);
      setNotice({ kind: 'success', text: 'API adresi kaydedildi ve doğrulandı.' });
    } catch (err) {
      setHealthText(`Hata: ${(err as Error).message}`);
    }
  }

  async function handleResendOtp() {
    if (!email.trim()) {
      setNotice({ kind: 'error', text: 'Lütfen önce e-posta adresinizi girin.' });
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      const res = await apiRequest<{ message: string }>(
        { baseUrl: apiUrl, deviceId },
        '/api/v1/auth/resend-otp',
        { method: 'POST', body: { email: email.trim() } },
      );
      setNotice({ kind: 'success', text: res.message });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const res = await apiRequest<{ access_token: string; user: User; memberships: Membership[] }>(
        { baseUrl: apiUrl, deviceId },
        '/api/v1/auth/login',
        { method: 'POST', body: { email, password } },
      );
      saveToken(res.access_token);
      setToken(res.access_token);
      setUser(res.user);
      setMemberships(res.memberships);
      if (res.memberships.length > 0) setActiveMerchantId(res.memberships[0].merchant_id);
      setNotice({ kind: 'success', text: `Hoş geldiniz, ${res.user.full_name}` });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const res = await apiRequest<{ message: string; dev_otp_hint?: string | null }>(
        { baseUrl: apiUrl, deviceId },
        '/api/v1/auth/register',
        { method: 'POST', body: { email, full_name: fullName, password } },
      );
      setAuthTab('verify');
      setNotice({
        kind: 'success',
        text: res.dev_otp_hint ? `${res.message} (Geliştirici kodu: ${res.dev_otp_hint})` : res.message,
      });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const res = await apiRequest<{ message: string }>(
        { baseUrl: apiUrl, deviceId },
        '/api/v1/auth/verify-email',
        { method: 'POST', body: { email, otp_code: otpCode } },
      );
      setAuthTab('login');
      setNotice({ kind: 'success', text: res.message });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  function handleLogout() {
    saveToken(null);
    setToken(null);
    setUser(null);
    setMemberships([]);
    setActiveMerchantId('');
    setSummary(null);
    setActiveIntent(null);
    setQrDataUrl('');
    setInspectedQr(null);
  }

  async function handleInspectQr(e: React.FormEvent) {
    e.preventDefault();
    setNotice(null);
    setInspectedQr(null);
    try {
      const res = await callApi<QrInspect>('/api/v1/qr/inspect', {
        method: 'POST',
        body: { qr_token: qrInput.trim() },
      });
      setInspectedQr(res);
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
      await playFeedback('invalid');
    }
  }

  async function handleConfirmQr() {
    if (!qrInput.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      const entry = await callApi<LedgerEntry>('/api/v1/qr/confirm', {
        method: 'POST',
        body: { qr_token: qrInput.trim() },
        idempotent: true,
      });
      setInspectedQr(null);
      setQrInput('');
      setNotice({
        kind: 'success',
        text: `Onaylandı: ${Math.abs(entry.quantity_delta)} ${entry.unit} ${entry.product_name} düşüldü. Kalan bakiye: ${entry.balance_after}`,
      });
      await playFeedback('approved');
      loadCustomerSummary();
    } catch (err) {
      setNotice({ kind: 'error', text: `İşlem geçersiz: ${(err as Error).message}` });
      await playFeedback('invalid');
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateMerchant(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await callApi('/api/v1/merchants', {
        method: 'POST',
        body: { name: newMerchantName.trim() },
      });
      setNewMerchantName('');
      await loadMe();
      setNotice({ kind: 'success', text: 'Dükkan oluşturuldu.' });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateProduct(e: React.FormEvent) {
    e.preventDefault();
    if (!activeMerchantId) return;
    setBusy(true);
    try {
      const priceKurus = Math.round(Number(prodPriceTL.replace(',', '.')) * 100) || 0;
      await callApi(`/api/v1/merchants/${activeMerchantId}/products`, {
        method: 'POST',
        body: { name: prodName.trim(), unit: prodUnit.trim(), unit_price_kurus: priceKurus },
      });
      setProdName('');
      await loadMerchantData();
      setNotice({ kind: 'success', text: 'Ürün eklendi.' });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleLoadEntitlement(e: React.FormEvent) {
    e.preventDefault();
    if (!activeMerchantId) return;
    setBusy(true);
    try {
      const entry = await callApi<LedgerEntry>(`/api/v1/merchants/${activeMerchantId}/entitlements/load`, {
        method: 'POST',
        body: {
          customer_email: loadEmail.trim(),
          product_id: loadProductId,
          quantity: Number(loadQty),
          note: loadNote.trim() || undefined,
        },
        idempotent: true,
      });
      setLoadNote('');
      await loadMerchantData();
      setNotice({
        kind: 'success',
        text: `${entry.customer_name} için ${entry.quantity_delta} ${entry.unit} ${entry.product_name} tanımlandı. Yeni bakiye: ${entry.balance_after}`,
      });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateQr(e: React.FormEvent) {
    e.preventDefault();
    if (!activeMerchantId) return;
    setBusy(true);
    try {
      const intent = await callApi<RedeemIntent>(`/api/v1/merchants/${activeMerchantId}/redeem-intents`, {
        method: 'POST',
        body: {
          customer_email: qrEmail.trim(),
          product_id: qrProductId,
          quantity: Number(qrQty),
        },
      });
      setActiveIntent(intent);
      if (intent.qr_token) {
        const dataUrl = await QRCode.toDataURL(intent.qr_token, { width: 260, margin: 2 });
        setQrDataUrl(dataUrl);
      }
      setNotice({ kind: 'success', text: 'Tek kullanımlık imzalı QR kodu oluşturuldu. Müşteri tarayıp onaylayabilir.' });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleUpsertStaff(e: React.FormEvent) {
    e.preventDefault();
    if (!activeMerchantId) return;
    setBusy(true);
    try {
      await callApi(`/api/v1/merchants/${activeMerchantId}/members`, {
        method: 'POST',
        body: {
          email: staffEmail.trim(),
          role: staffRole,
          status: 'ACTIVE',
          device_id: staffDeviceId.trim() || null,
          device_label: staffDeviceLabel.trim() || null,
        },
      });
      setStaffEmail('');
      setStaffDeviceId('');
      setStaffDeviceLabel('');
      await loadMerchantData();
      setNotice({ kind: 'success', text: 'Çalışan ve cihaz yetkisi kaydedildi.' });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeStaff(memberId: string) {
    if (!activeMerchantId) return;
    setBusy(true);
    try {
      await callApi(`/api/v1/merchants/${activeMerchantId}/members/${memberId}/revoke`, { method: 'POST' });
      await loadMerchantData();
      setNotice({ kind: 'warning', text: 'Çalışan yetkisi anında iptal edildi (REVOKED).' });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleRefund(e: React.FormEvent) {
    e.preventDefault();
    if (!activeMerchantId || !refundEntry) return;
    setBusy(true);
    try {
      await callApi(`/api/v1/merchants/${activeMerchantId}/refunds`, {
        method: 'POST',
        body: { ref_entry_id: refundEntry.id, reason: refundReason.trim() },
        idempotent: true,
      });
      setRefundEntry(null);
      setRefundReason('');
      await loadMerchantData();
      setNotice({ kind: 'success', text: 'İade ters kayıt olarak işlendi ve bakiye geri yüklendi.' });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleSendCustomerReportEmail() {
    setBusy(true);
    setNotice(null);
    try {
      const tzOffset = -new Date().getTimezoneOffset();
      const res = await callApi<{ message: string }>('/api/v1/reports/customer/email', {
        method: 'POST',
        body: { start_date: custStartDate, end_date: custEndDate, tz_offset_minutes: tzOffset },
      });
      setNotice({ kind: 'success', text: res.message });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function handleSendMerchantReportEmail() {
    if (!activeMerchantId) return;
    setBusy(true);
    setNotice(null);
    try {
      const tzOffset = -new Date().getTimezoneOffset();
      const res = await callApi<{ message: string }>(`/api/v1/merchants/${activeMerchantId}/reports/email`, {
        method: 'POST',
        body: { start_date: auditStartDate, end_date: auditEndDate, tz_offset_minutes: tzOffset },
      });
      setNotice({ kind: 'success', text: res.message });
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <img
            src="./favicon.svg"
            alt="QR Hak Takip Logo"
            width={36}
            height={36}
            style={{ borderRadius: 10 }}
          />
          <span>QR Hak Takip</span>
        </div>

        <div className="toolbar">
          <button
            type="button"
            className="btn-sm"
            onClick={() =>
              setThemePref((prev) => (prev === 'system' ? 'light' : prev === 'light' ? 'dark' : 'system'))
            }
            title="Tema değiştir"
          >
            {themePref === 'light' ? <Sun size={15} /> : themePref === 'dark' ? <Moon size={15} /> : <Monitor size={15} />}
            {themePref === 'light' ? 'Açık' : themePref === 'dark' ? 'Koyu' : 'Sistem'}
          </button>
          <button type="button" className="btn-sm" onClick={() => setShowSettings((s) => !s)}>
            <Settings size={15} />
            API Ayarları
          </button>
          {user && (
            <button type="button" className="btn-sm" onClick={handleLogout}>
              <LogOut size={15} />
              Çıkış
            </button>
          )}
        </div>
      </header>

      {showSettings && (
        <section className="card">
          <h3>API Bağlantısı (Cloudflare Tunnel HTTPS) & Cihaz Kimliği</h3>
          <p className="muted">
            Bu statik web sitesinde hiçbir gizli anahtar veya veritabanı şifresi tutulmaz. Tüm işlemler aşağıdaki HTTPS API adresine gönderilir.
          </p>
          <div className="grid-2">
            <div>
              <label htmlFor="apiUrlInput">API URL</label>
              <input
                id="apiUrlInput"
                placeholder="https://api.ornekdomain.com"
                value={draftApiUrl}
                onChange={(e) => setDraftApiUrl(e.target.value)}
              />
              <button type="button" className="btn-primary btn-sm" onClick={handleSaveSettings}>
                Kaydet ve Test Et
              </button>
              {healthText && <p className="muted">{healthText}</p>}
            </div>
            <div>
              <label>Bu Tarayıcının Cihaz Kimliği (device_id)</label>
              <div className="stat-box mono">{deviceId}</div>
              <p className="muted">Dükkan yöneticisi çalışan yetkilendirirken bu kodu girebilir.</p>
            </div>
          </div>
        </section>
      )}

      {notice && <div className={`alert alert-${notice.kind}`}>{notice.text}</div>}

      {!user ? (
        <section className="card" style={{ maxWidth: 460, margin: '28px auto' }}>
          <div className="tabs">
            <button className={authTab === 'login' ? 'tab-active' : ''} onClick={() => setAuthTab('login')}>
              Giriş Yap
            </button>
            <button className={authTab === 'register' ? 'tab-active' : ''} onClick={() => setAuthTab('register')}>
              Üye Ol
            </button>
            <button className={authTab === 'verify' ? 'tab-active' : ''} onClick={() => setAuthTab('verify')}>
              E-posta Doğrula
            </button>
          </div>

          {authTab === 'login' && (
            <form onSubmit={handleLogin}>
              <label htmlFor="loginEmail">E-posta</label>
              <input id="loginEmail" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              <label htmlFor="loginPass">Parola</label>
              <input
                id="loginPass"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button className="btn-primary" type="submit" disabled={busy} style={{ width: '100%' }}>
                Giriş Yap
              </button>
            </form>
          )}

          {authTab === 'register' && (
            <form onSubmit={handleRegister}>
              <label htmlFor="regName">Ad Soyad</label>
              <input id="regName" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
              <label htmlFor="regEmail">E-posta</label>
              <input id="regEmail" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              <label htmlFor="regPass">Parola (en az 8 karakter)</label>
              <input
                id="regPass"
                type="password"
                minLength={8}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button className="btn-primary" type="submit" disabled={busy} style={{ width: '100%' }}>
                Kayıt Ol ve Doğrulama Kodu Al
              </button>
            </form>
          )}

          {authTab === 'verify' && (
            <form onSubmit={handleVerify}>
              <label htmlFor="verEmail">E-posta</label>
              <input id="verEmail" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              <label htmlFor="verOtp">6 Haneli Doğrulama Kodu</label>
              <input
                id="verOtp"
                required
                maxLength={6}
                minLength={6}
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
              />
              <button className="btn-primary" type="submit" disabled={busy} style={{ width: '100%' }}>
                E-postayı Doğrula
              </button>
              <button
                type="button"
                className="btn-sm"
                disabled={busy}
                onClick={handleResendOtp}
                style={{ width: '100%', marginTop: 8 }}
              >
                Kodu Tekrar Gönder
              </button>
            </form>
          )}
        </section>
      ) : (
        <>
          <section className="card">
            <div className="row-inline" style={{ justifyContent: 'space-between' }}>
              <div className="row-inline">
                <UserIcon size={18} />
                <strong>{user.full_name}</strong>
                <span className="muted">({user.email})</span>
              </div>
              <div className="tabs" style={{ marginBottom: 0 }}>
                <button
                  className={mode === 'customer' ? 'tab-active' : ''}
                  onClick={() => setMode('customer')}
                >
                  <Wallet size={15} /> Müşteri
                </button>
                <button
                  className={mode === 'merchant' ? 'tab-active' : ''}
                  onClick={() => setMode('merchant')}
                >
                  <Store size={15} /> Dükkan Yönetimi
                </button>
              </div>
            </div>
          </section>

          {mode === 'customer' && (
            <>
              <div className="tabs">
                <button
                  className={customerTab === 'rights' ? 'tab-active' : ''}
                  onClick={() => setCustomerTab('rights')}
                >
                  Mevcut Haklarım
                </button>
                <button
                  className={customerTab === 'history' ? 'tab-active' : ''}
                  onClick={() => setCustomerTab('history')}
                >
                  Geçmiş & Harcama Raporu
                </button>
              </div>

              {customerTab === 'rights' && (
                <div className="grid-2">
                  <section className="card">
                    <div className="row-inline" style={{ justifyContent: 'space-between' }}>
                      <h3>Mevcut Haklarım</h3>
                      <button className="btn-sm" onClick={loadCustomerSummary}>
                        <RefreshCw size={14} /> Yenile
                      </button>
                    </div>
                    {!summary || summary.balances.length === 0 ? (
                      <p className="muted">Henüz tanımlı bir ürün hakkınız yok.</p>
                    ) : (
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Dükkan</th>
                              <th>Ürün</th>
                              <th>Kalan</th>
                            </tr>
                          </thead>
                          <tbody>
                            {summary.balances.map((b) => (
                              <tr key={b.id}>
                                <td>{b.merchant_name}</td>
                                <td>{b.product_name}</td>
                                <td>
                                  <strong>
                                    {b.balance_qty} {b.unit}
                                  </strong>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>

                  <section className="card">
                    <h3>Ters Yönlü QR Onayla</h3>
                    <form onSubmit={handleInspectQr}>
                      <label htmlFor="qrPaste">Dükkanın Ürettiği QR Kodu</label>
                      <textarea
                        id="qrPaste"
                        rows={3}
                        placeholder="QHT1...."
                        value={qrInput}
                        onChange={(e) => setQrInput(e.target.value)}
                      />
                      <button type="submit" className="btn-primary btn-sm">
                        <QrCode size={15} /> QR Kontrol Et
                      </button>
                    </form>
                    {inspectedQr && (
                      <div className="stat-box" style={{ marginTop: 12 }}>
                        <p>
                          <strong>{inspectedQr.merchant_name}</strong> — {inspectedQr.quantity} {inspectedQr.unit}{' '}
                          {inspectedQr.product_name}
                        </p>
                        <p className="muted">
                          Mevcut: {inspectedQr.current_balance_qty} → İşlem sonrası: {inspectedQr.balance_after_qty}
                        </p>
                        <button className="btn-primary" disabled={busy} onClick={handleConfirmQr}>
                          <CheckCircle2 size={16} /> Onayla ve Düş
                        </button>
                      </div>
                    )}
                  </section>
                </div>
              )}

              {customerTab === 'history' && (
                <>
                  <section className="card">
                    <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
                      <h3 style={{ margin: 0 }}>Tarih Aralığı & Rapor</h3>
                      <div className="row-inline">
                        <input
                          type="date"
                          value={custStartDate}
                          onChange={(e) => setCustStartDate(e.target.value)}
                          style={{ width: 'auto', marginBottom: 0 }}
                        />
                        <span>–</span>
                        <input
                          type="date"
                          value={custEndDate}
                          onChange={(e) => setCustEndDate(e.target.value)}
                          style={{ width: 'auto', marginBottom: 0 }}
                        />
                        <button className="btn-sm" onClick={loadCustomerSummary}>
                          <RefreshCw size={14} /> Getir
                        </button>
                        <button
                          className="btn-primary btn-sm"
                          disabled={busy}
                          onClick={handleSendCustomerReportEmail}
                        >
                          <Mail size={14} /> E-postama Gönder
                        </button>
                      </div>
                    </div>

                    <div className="grid-3">
                      <div className="stat-box">
                        <div className="stat-label">Yüklenen</div>
                        <div className="stat-value">
                          {summary?.total_loaded_qty ?? 0} ({formatKurus(summary?.total_loaded_kurus ?? 0)})
                        </div>
                      </div>
                      <div className="stat-box">
                        <div className="stat-label">Kullanılan</div>
                        <div className="stat-value">
                          {summary?.total_redeemed_qty ?? 0} ({formatKurus(summary?.total_redeemed_kurus ?? 0)})
                        </div>
                      </div>
                      <div className="stat-box">
                        <div className="stat-label">Net Harcama</div>
                        <div className="stat-value">{formatKurus(summary?.net_spent_kurus ?? 0)}</div>
                      </div>
                    </div>
                  </section>

                  {summary && summary.spending_by_item.length > 0 && (
                    <section className="card">
                      <h3>Ürün Bazlı Harcama Özeti</h3>
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Dükkan</th>
                              <th>Ürün</th>
                              <th>Yüklenen</th>
                              <th>Kullanılan</th>
                              <th>İade</th>
                              <th>Net Tutar</th>
                            </tr>
                          </thead>
                          <tbody>
                            {summary.spending_by_item.map((it) => (
                              <tr key={`${it.merchant_name}-${it.product_name}`}>
                                <td>{it.merchant_name}</td>
                                <td>{it.product_name}</td>
                                <td>
                                  {it.loaded_qty} ({formatKurus(it.loaded_kurus)})
                                </td>
                                <td>
                                  {it.redeemed_qty} ({formatKurus(it.redeemed_kurus)})
                                </td>
                                <td>{it.refunded_qty}</td>
                                <td>
                                  <strong>{formatKurus(it.net_spent_kurus)}</strong>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  )}

                  <section className="card">
                    <h3>Detaylı İşlem Geçmişim</h3>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Tarih</th>
                            <th>Dükkan</th>
                            <th>Tür</th>
                            <th>Ürün</th>
                            <th>Adet</th>
                            <th>Tutar</th>
                            <th>Kalan</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(summary?.history || []).map((e) => (
                            <tr key={e.id}>
                              <td>{new Date(e.created_at).toLocaleString('tr-TR')}</td>
                              <td>{e.merchant_name}</td>
                              <td>
                                <span className={`badge badge-${e.entry_type}`}>{e.entry_type}</span>
                              </td>
                              <td>{e.product_name}</td>
                              <td>{e.quantity_delta > 0 ? `+${e.quantity_delta}` : e.quantity_delta}</td>
                              <td>{formatKurus(Math.abs(e.quantity_delta) * e.unit_price_kurus)}</td>
                              <td>{e.balance_after}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>
                </>
              )}
            </>
          )}

          {mode === 'merchant' && (
            <>
              <section className="card">
                <div className="grid-2">
                  <div>
                    <label htmlFor="merchantSel">Aktif Dükkan</label>
                    <select
                      id="merchantSel"
                      value={activeMerchantId}
                      onChange={(e) => setActiveMerchantId(e.target.value)}
                    >
                      {memberships.length === 0 && <option value="">Kayıtlı dükkan yok</option>}
                      {memberships.map((m) => (
                        <option key={m.merchant_id} value={m.merchant_id}>
                          {m.merchant_name} ({m.role} / {m.status})
                        </option>
                      ))}
                    </select>
                  </div>
                  <form onSubmit={handleCreateMerchant}>
                    <label htmlFor="newMerchant">Yeni Dükkan Oluştur</label>
                    <div className="row-inline">
                      <input
                        id="newMerchant"
                        style={{ flex: 1, marginBottom: 0 }}
                        placeholder="Örn: Bereket Fırını"
                        value={newMerchantName}
                        onChange={(e) => setNewMerchantName(e.target.value)}
                        required
                      />
                      <button type="submit" className="btn-primary" disabled={busy}>
                        <PlusCircle size={16} /> Oluştur
                      </button>
                    </div>
                  </form>
                </div>
              </section>

              {activeMembership && activeMembership.status === 'REVOKED' && (
                <div className="alert alert-error">
                  <ShieldAlert size={16} /> Bu dükkandaki yetkiniz iptal edilmiştir (REVOKED).
                </div>
              )}

              {activeMembership && activeMembership.status === 'ACTIVE' && (
                <>
                  <div className="tabs">
                    <button className={merchantTab === 'qr' ? 'tab-active' : ''} onClick={() => setMerchantTab('qr')}>
                      QR Üret
                    </button>
                    {(activeMembership.role === 'OWNER' || activeMembership.role === 'FULL_STAFF') && (
                      <>
                        <button
                          className={merchantTab === 'load' ? 'tab-active' : ''}
                          onClick={() => setMerchantTab('load')}
                        >
                          Hak Tanımla
                        </button>
                        <button
                          className={merchantTab === 'audit' ? 'tab-active' : ''}
                          onClick={() => setMerchantTab('audit')}
                        >
                          Geçmiş & Gelir Raporu
                        </button>
                      </>
                    )}
                    {activeMembership.role === 'OWNER' && (
                      <>
                        <button
                          className={merchantTab === 'products' ? 'tab-active' : ''}
                          onClick={() => setMerchantTab('products')}
                        >
                          Ürünler
                        </button>
                        <button
                          className={merchantTab === 'staff' ? 'tab-active' : ''}
                          onClick={() => setMerchantTab('staff')}
                        >
                          Çalışan & Cihaz Yetkileri
                        </button>
                      </>
                    )}
                  </div>

                  {merchantTab === 'qr' && (
                    <section className="card grid-2">
                      <form onSubmit={handleGenerateQr}>
                        <h3>Ödeme / Hak Düşüm QR Üret</h3>
                        <label htmlFor="qrEmail">Müşteri E-posta</label>
                        <input
                          id="qrEmail"
                          list="merchantCustomers"
                          required
                          value={qrEmail}
                          onChange={(e) => setQrEmail(e.target.value)}
                        />
                        <datalist id="merchantCustomers">
                          {customers.map((c) => (
                            <option key={c.user_id} value={c.email}>
                              {c.full_name}
                            </option>
                          ))}
                        </datalist>
                        <label htmlFor="qrProd">Ürün</label>
                        <select id="qrProd" value={qrProductId} onChange={(e) => setQrProductId(e.target.value)}>
                          {products.filter((p) => p.is_active).map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} ({p.unit})
                            </option>
                          ))}
                        </select>
                        <label htmlFor="qrQty">Adet</label>
                        <input
                          id="qrQty"
                          type="number"
                          min={1}
                          required
                          value={qrQty}
                          onChange={(e) => setQrQty(e.target.value)}
                        />
                        <button type="submit" className="btn-primary" disabled={busy}>
                          <QrCode size={16} /> Dinamik QR Üret
                        </button>
                      </form>

                      <div className="qr-box">
                        {qrDataUrl && activeIntent ? (
                          <>
                            <img src={qrDataUrl} alt="Ters yönlü QR kodu" width={240} height={240} />
                            <div>
                              <strong>
                                {activeIntent.quantity} {activeIntent.unit} {activeIntent.product_name}
                              </strong>{' '}
                              — {activeIntent.customer_name}
                            </div>
                            <span className={`badge badge-${activeIntent.status}`}>
                              {activeIntent.status}
                              {activeIntent.status === 'PENDING' ? ` (${qrCountdown}s)` : ''}
                            </span>
                            {activeIntent.qr_token && <div className="mono">{activeIntent.qr_token}</div>}
                          </>
                        ) : (
                          <p className="muted">Ürün ve adet seçip QR oluşturduğunuzda burada görünecektir.</p>
                        )}
                      </div>
                    </section>
                  )}

                  {merchantTab === 'load' && (
                    <section className="card">
                      <h3>Müşteriye Hak Yükle</h3>
                      <form onSubmit={handleLoadEntitlement} style={{ maxWidth: 460 }}>
                        <label htmlFor="loadEmail">Müşteri E-posta</label>
                        <input
                          id="loadEmail"
                          list="merchantCustomers"
                          required
                          value={loadEmail}
                          onChange={(e) => setLoadEmail(e.target.value)}
                        />
                        <label htmlFor="loadProd">Ürün</label>
                        <select id="loadProd" value={loadProductId} onChange={(e) => setLoadProductId(e.target.value)}>
                          {products.filter((p) => p.is_active).map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} ({p.unit})
                            </option>
                          ))}
                        </select>
                        <label htmlFor="loadQty">Adet</label>
                        <input
                          id="loadQty"
                          type="number"
                          min={1}
                          required
                          value={loadQty}
                          onChange={(e) => setLoadQty(e.target.value)}
                        />
                        <label htmlFor="loadNote">Not (opsiyonel)</label>
                        <input id="loadNote" value={loadNote} onChange={(e) => setLoadNote(e.target.value)} />
                        <button type="submit" className="btn-primary" disabled={busy}>
                          Hak Tanımla
                        </button>
                      </form>
                    </section>
                  )}

                  {merchantTab === 'products' && activeMembership.role === 'OWNER' && (
                    <section className="card grid-2">
                      <form onSubmit={handleCreateProduct}>
                        <h3>Yeni Ürün Ekle</h3>
                        <label htmlFor="pName">Ürün Adı</label>
                        <input id="pName" required value={prodName} onChange={(e) => setProdName(e.target.value)} />
                        <label htmlFor="pUnit">Birim</label>
                        <input id="pUnit" required value={prodUnit} onChange={(e) => setProdUnit(e.target.value)} />
                        <label htmlFor="pPrice">Birim Fiyat (TL)</label>
                        <input
                          id="pPrice"
                          required
                          value={prodPriceTL}
                          onChange={(e) => setProdPriceTL(e.target.value)}
                        />
                        <button type="submit" className="btn-primary" disabled={busy}>
                          Ürün Ekle
                        </button>
                      </form>
                      <div className="table-wrap">
                        <h3>Ürün Kataloğu</h3>
                        <table>
                          <thead>
                            <tr>
                              <th>Ad</th>
                              <th>Birim</th>
                              <th>Fiyat</th>
                            </tr>
                          </thead>
                          <tbody>
                            {products.map((p) => (
                              <tr key={p.id}>
                                <td>{p.name}</td>
                                <td>{p.unit}</td>
                                <td>{formatKurus(p.unit_price_kurus)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  )}

                  {merchantTab === 'staff' && activeMembership.role === 'OWNER' && (
                    <section className="card">
                      <h3>Çalışan & Cihaz Yetkilendirme</h3>
                      <form onSubmit={handleUpsertStaff} className="grid-2">
                        <div>
                          <label htmlFor="sEmail">Çalışan E-posta</label>
                          <input
                            id="sEmail"
                            type="email"
                            required
                            value={staffEmail}
                            onChange={(e) => setStaffEmail(e.target.value)}
                          />
                          <label htmlFor="sRole">Rol</label>
                          <select
                            id="sRole"
                            value={staffRole}
                            onChange={(e) => setStaffRole(e.target.value as Role)}
                          >
                            <option value="REDEEM_ONLY">REDEEM_ONLY (Sadece QR Düşüm)</option>
                            <option value="FULL_STAFF">FULL_STAFF (Yükleme + QR + İade + Log)</option>
                            <option value="OWNER">OWNER (Tam Yetki)</option>
                          </select>
                        </div>
                        <div>
                          <label htmlFor="sDev">Cihaz ID (opsiyonel kilit)</label>
                          <input
                            id="sDev"
                            value={staffDeviceId}
                            onChange={(e) => setStaffDeviceId(e.target.value)}
                            placeholder="mobile-... veya web-..."
                          />
                          <label htmlFor="sDevLbl">Cihaz Etiketi</label>
                          <input
                            id="sDevLbl"
                            value={staffDeviceLabel}
                            onChange={(e) => setStaffDeviceLabel(e.target.value)}
                            placeholder="Tezgah Telefonu"
                          />
                        </div>
                        <div>
                          <button type="submit" className="btn-primary" disabled={busy}>
                            Yetki Kaydet / Güncelle
                          </button>
                        </div>
                      </form>

                      <div className="table-wrap" style={{ marginTop: 14 }}>
                        <table>
                          <thead>
                            <tr>
                              <th>Ad</th>
                              <th>Rol</th>
                              <th>Durum</th>
                              <th>Cihaz</th>
                              <th>İşlem</th>
                            </tr>
                          </thead>
                          <tbody>
                            {members.map((m) => (
                              <tr key={m.id}>
                                <td>
                                  {m.full_name} <span className="muted">({m.email})</span>
                                </td>
                                <td>{m.role}</td>
                                <td>
                                  <span className={`badge badge-${m.status}`}>{m.status}</span>
                                </td>
                                <td className="mono">{m.device_label || m.device_id || 'Serbest'}</td>
                                <td>
                                  {m.user_id !== user.id && m.status !== 'REVOKED' && (
                                    <button
                                      type="button"
                                      className="btn-danger btn-sm"
                                      onClick={() => handleRevokeStaff(m.id)}
                                    >
                                      Yetkiyi İptal Et
                                    </button>
                                  )}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  )}

                  {merchantTab === 'audit' && (
                    <section className="card">
                      <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
                        <h3 style={{ margin: 0 }}>Dükkan Geçmişi & Gelir Raporu</h3>
                        <div className="row-inline">
                          <input
                            type="date"
                            value={auditStartDate}
                            onChange={(e) => setAuditStartDate(e.target.value)}
                            style={{ width: 'auto', marginBottom: 0 }}
                          />
                          <span>–</span>
                          <input
                            type="date"
                            value={auditEndDate}
                            onChange={(e) => setAuditEndDate(e.target.value)}
                            style={{ width: 'auto', marginBottom: 0 }}
                          />
                          <button className="btn-sm" onClick={loadMerchantData}>
                            <RefreshCw size={14} /> Getir
                          </button>
                          <button
                            className="btn-primary btn-sm"
                            disabled={busy}
                            onClick={handleSendMerchantReportEmail}
                          >
                            <Mail size={14} /> E-postama Gönder
                          </button>
                        </div>
                      </div>

                      {merchantReport && (
                        <div className="grid-3" style={{ marginBottom: 12 }}>
                          <div className="stat-box">
                            <div className="stat-label">Yüklenen Satış</div>
                            <div className="stat-value">
                              {formatKurus(merchantReport.total_loaded_kurus)}
                            </div>
                            <div className="muted">{merchantReport.total_loaded_qty} adet</div>
                          </div>
                          <div className="stat-box">
                            <div className="stat-label">Net Kullanılan</div>
                            <div className="stat-value">
                              {formatKurus(merchantReport.net_redeemed_kurus)}
                            </div>
                            <div className="muted">{merchantReport.total_redeemed_qty} adet</div>
                          </div>
                          <div className="stat-box">
                            <div className="stat-label">İade</div>
                            <div className="stat-value">
                              {formatKurus(merchantReport.total_refunded_kurus)}
                            </div>
                            <div className="muted">{merchantReport.total_refunded_qty} adet</div>
                          </div>
                        </div>
                      )}

                      <div className="tabs">
                        <button
                          className={merchantReportView === 'earnings' ? 'tab-active' : ''}
                          onClick={() => setMerchantReportView('earnings')}
                        >
                          Kimden Ne Kadar Kazanıldı
                        </button>
                        <button
                          className={merchantReportView === 'balances' ? 'tab-active' : ''}
                          onClick={() => setMerchantReportView('balances')}
                        >
                          Kimin Ne Kadar Hakkı Kaldı
                        </button>
                        <button
                          className={merchantReportView === 'entries' ? 'tab-active' : ''}
                          onClick={() => setMerchantReportView('entries')}
                        >
                          Yetkili İşlem Logu & İade
                        </button>
                      </div>

                      {merchantReportView === 'earnings' && merchantReport && (
                        <>
                          <div className="table-wrap" style={{ marginBottom: 16 }}>
                            <table>
                              <thead>
                                <tr>
                                  <th>Müşteri</th>
                                  <th>Yüklenen (Kazanç)</th>
                                  <th>Kullanılan</th>
                                  <th>İade</th>
                                  <th>Kalan Haklar</th>
                                </tr>
                              </thead>
                              <tbody>
                                {merchantReport.customer_earnings.map((c) => (
                                  <tr key={c.customer_user_id}>
                                    <td>
                                      <strong>{c.customer_name}</strong>{' '}
                                      <span className="muted">({c.customer_email})</span>
                                    </td>
                                    <td>
                                      <strong>{formatKurus(c.loaded_kurus)}</strong> ({c.loaded_qty})
                                    </td>
                                    <td>
                                      {formatKurus(c.net_redeemed_kurus)} ({c.redeemed_qty})
                                    </td>
                                    <td>{c.refunded_qty}</td>
                                    <td>
                                      {c.remaining_balances.length === 0
                                        ? '0'
                                        : c.remaining_balances
                                            .map((rb) => `${rb.balance_qty} ${rb.unit} ${rb.product_name}`)
                                            .join(', ')}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>

                          <h4>Yetkili İşlem Özeti</h4>
                          <div className="table-wrap">
                            <table>
                              <thead>
                                <tr>
                                  <th>Yetkili</th>
                                  <th>Rol</th>
                                  <th>Yükleme</th>
                                  <th>QR Düşüm</th>
                                  <th>İade</th>
                                  <th>Toplam İşlem</th>
                                </tr>
                              </thead>
                              <tbody>
                                {merchantReport.actor_summary.map((a) => (
                                  <tr key={`${a.actor_user_id}-${a.actor_role}`}>
                                    <td>{a.actor_name}</td>
                                    <td>{a.actor_role}</td>
                                    <td>
                                      {a.load_count} ({formatKurus(a.total_loaded_kurus)})
                                    </td>
                                    <td>
                                      {a.redeem_count} ({formatKurus(a.total_redeemed_kurus)})
                                    </td>
                                    <td>{a.refund_count}</td>
                                    <td>{a.total_actions}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </>
                      )}

                      {merchantReportView === 'balances' && merchantReport && (
                        <div className="table-wrap">
                          <table>
                            <thead>
                              <tr>
                                <th>Müşteri</th>
                                <th>Ürün</th>
                                <th>Kalan Hak</th>
                              </tr>
                            </thead>
                            <tbody>
                              {merchantReport.remaining_entitlements.map((b) => (
                                <tr key={b.id}>
                                  <td>
                                    {b.customer_name} <span className="muted">({b.customer_email})</span>
                                  </td>
                                  <td>{b.product_name}</td>
                                  <td>
                                    <strong>
                                      {b.balance_qty} {b.unit}
                                    </strong>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}

                      {merchantReportView === 'entries' && (
                        <>
                          {refundEntry && (
                            <form onSubmit={handleRefund} className="stat-box" style={{ marginBottom: 12 }}>
                              <strong>
                                İade Ters Kaydı: {Math.abs(refundEntry.quantity_delta)} {refundEntry.unit}{' '}
                                {refundEntry.product_name} ({refundEntry.customer_name})
                              </strong>
                              <label htmlFor="refReason">İade Nedeni (zorunlu)</label>
                              <input
                                id="refReason"
                                required
                                minLength={3}
                                value={refundReason}
                                onChange={(e) => setRefundReason(e.target.value)}
                              />
                              <div className="row-inline">
                                <button type="submit" className="btn-danger btn-sm" disabled={busy}>
                                  İadeyi Kaydet
                                </button>
                                <button type="button" className="btn-sm" onClick={() => setRefundEntry(null)}>
                                  Vazgeç
                                </button>
                              </div>
                            </form>
                          )}

                          <div className="table-wrap">
                            <table>
                              <thead>
                                <tr>
                                  <th>Tarih</th>
                                  <th>Tür</th>
                                  <th>Müşteri</th>
                                  <th>Ürün</th>
                                  <th>Adet</th>
                                  <th>Tutar</th>
                                  <th>İşlemi Yapan</th>
                                  <th>Rol / Cihaz</th>
                                  <th>İade</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(merchantReport?.entries || []).map((e) => (
                                  <tr key={e.id}>
                                    <td>{new Date(e.created_at).toLocaleString('tr-TR')}</td>
                                    <td>
                                      <span className={`badge badge-${e.entry_type}`}>{e.entry_type}</span>
                                    </td>
                                    <td>{e.customer_name}</td>
                                    <td>{e.product_name}</td>
                                    <td>{e.quantity_delta > 0 ? `+${e.quantity_delta}` : e.quantity_delta}</td>
                                    <td>{formatKurus(Math.abs(e.quantity_delta) * e.unit_price_kurus)}</td>
                                    <td>{e.actor_name}</td>
                                    <td className="mono">
                                      {e.actor_role} / {e.device_id || '-'}
                                    </td>
                                    <td>
                                      {e.entry_type === 'REDEEM' && !e.refunded && (
                                        <button
                                          type="button"
                                          className="btn-sm"
                                          onClick={() => {
                                            setRefundEntry(e);
                                            setRefundReason('');
                                          }}
                                        >
                                          İade Et
                                        </button>
                                      )}
                                      {e.refunded && <span className="muted">İade edildi</span>}
                                      {e.entry_type === 'REFUND' && <span className="muted">{e.reason}</span>}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </>
                      )}
                    </section>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
