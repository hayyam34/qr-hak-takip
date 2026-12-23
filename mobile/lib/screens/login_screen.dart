import 'package:flutter/material.dart';
import '../state/app_state.dart';
import '../theme/app_theme.dart';

class LoginScreen extends StatefulWidget {
  final AppState appState;

  const LoginScreen({super.key, required this.appState});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _nameCtrl = TextEditingController();
  final _otpCtrl = TextEditingController();

  String _tab = 'login';
  bool _busy = false;
  String? _message;
  bool _isError = false;

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passwordCtrl.dispose();
    _nameCtrl.dispose();
    _otpCtrl.dispose();
    super.dispose();
  }

  Future<void> _showApiDialog() async {
    final ctrl = TextEditingController(text: widget.appState.apiUrl);
    final saved = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('API Sunucu Adresi'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(
            labelText: 'HTTPS API URL (Cloudflare Tunnel)',
            hintText: 'https://api.ornekdomain.com',
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Vazgeç')),
          FilledButton(onPressed: () => Navigator.pop(ctx, ctrl.text), child: const Text('Kaydet')),
        ],
      ),
    );
    if (saved != null) {
      try {
        await widget.appState.setApiUrl(saved);
        if (mounted) {
          setState(() {
            _message = 'API adresi kaydedildi.';
            _isError = false;
          });
        }
      } catch (e) {
        if (mounted) {
          setState(() {
            _message = e.toString();
            _isError = true;
          });
        }
      }
    }
  }

  Future<void> _resendOtp() async {
    final mail = _emailCtrl.text.trim();
    if (mail.isEmpty) {
      setState(() {
        _message = 'Lütfen önce e-posta adresinizi girin.';
        _isError = true;
      });
      return;
    }
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final res = await widget.appState.api.request(
        '/api/v1/auth/resend-otp',
        method: 'POST',
        body: {'email': mail},
      ) as Map<String, dynamic>;
      setState(() {
        _message = res['message']?.toString() ?? 'Yeni doğrulama kodu gönderildi.';
        _isError = false;
      });
    } catch (e) {
      setState(() {
        _message = e.toString();
        _isError = true;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submitLogin() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await widget.appState.login(_emailCtrl.text, _passwordCtrl.text);
    } catch (e) {
      setState(() {
        _message = e.toString();
        _isError = true;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submitRegister() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final res = await widget.appState.api.request(
        '/api/v1/auth/register',
        method: 'POST',
        body: {
          'email': _emailCtrl.text.trim(),
          'full_name': _nameCtrl.text.trim(),
          'password': _passwordCtrl.text,
        },
      ) as Map<String, dynamic>;
      setState(() {
        _tab = 'verify';
        _message = res['message']?.toString() ?? 'Doğrulama kodu gönderildi.';
        _isError = false;
      });
    } catch (e) {
      setState(() {
        _message = e.toString();
        _isError = true;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submitVerify() async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final res = await widget.appState.api.request(
        '/api/v1/auth/verify-email',
        method: 'POST',
        body: {
          'email': _emailCtrl.text.trim(),
          'otp_code': _otpCtrl.text.trim(),
        },
      ) as Map<String, dynamic>;
      setState(() {
        _tab = 'login';
        _message = res['message']?.toString() ?? 'E-posta doğrulandı.';
        _isError = false;
      });
    } catch (e) {
      setState(() {
        _message = e.toString();
        _isError = true;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('QR Hak Takip'),
        actions: [
          IconButton(
            tooltip: 'Tema: ${AppTheme.themeModeLabel(widget.appState.themeMode)}',
            icon: Icon(
              widget.appState.themeMode == ThemeMode.dark
                  ? Icons.dark_mode
                  : widget.appState.themeMode == ThemeMode.light
                      ? Icons.light_mode
                      : Icons.brightness_auto,
            ),
            onPressed: widget.appState.cycleThemeMode,
          ),
          IconButton(
            tooltip: 'API Ayarları',
            icon: const Icon(Icons.settings),
            onPressed: _showApiDialog,
          ),
        ],
      ),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Center(
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(16),
                        child: Image.asset('assets/images/cafe_logo.png', width: 72, height: 72),
                      ),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      'Esnaf & Müşteri Hak Takibi',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 16),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(value: 'login', label: Text('Giriş')),
                        ButtonSegment(value: 'register', label: Text('Üye Ol')),
                        ButtonSegment(value: 'verify', label: Text('Doğrula')),
                      ],
                      selected: {_tab},
                      onSelectionChanged: (s) => setState(() => _tab = s.first),
                    ),
                    const SizedBox(height: 16),
                    if (_message != null) ...[
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: _isError ? scheme.errorContainer : scheme.primaryContainer,
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          _message!,
                          style: TextStyle(
                            color: _isError ? scheme.onErrorContainer : scheme.onPrimaryContainer,
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),
                    ],
                    if (_tab == 'register') ...[
                      TextField(
                        controller: _nameCtrl,
                        decoration: const InputDecoration(labelText: 'Ad Soyad'),
                      ),
                      const SizedBox(height: 10),
                    ],
                    TextField(
                      controller: _emailCtrl,
                      keyboardType: TextInputType.emailAddress,
                      decoration: const InputDecoration(labelText: 'E-posta'),
                    ),
                    const SizedBox(height: 10),
                    if (_tab != 'verify') ...[
                      TextField(
                        controller: _passwordCtrl,
                        obscureText: true,
                        decoration: const InputDecoration(labelText: 'Parola'),
                      ),
                      const SizedBox(height: 14),
                    ],
                    if (_tab == 'verify') ...[
                      TextField(
                        controller: _otpCtrl,
                        maxLength: 6,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(labelText: '6 Haneli Doğrulama Kodu'),
                      ),
                      const SizedBox(height: 6),
                      Align(
                        alignment: Alignment.centerRight,
                        child: TextButton(
                          onPressed: _busy ? null : _resendOtp,
                          child: const Text('Kodu Tekrar Gönder'),
                        ),
                      ),
                      const SizedBox(height: 4),
                    ],
                    FilledButton(
                      onPressed: _busy
                          ? null
                          : _tab == 'login'
                              ? _submitLogin
                              : _tab == 'register'
                                  ? _submitRegister
                                  : _submitVerify,
                      child: _busy
                          ? const SizedBox(
                              height: 18,
                              width: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : Text(
                              _tab == 'login'
                                  ? 'Giriş Yap'
                                  : _tab == 'register'
                                      ? 'Kayıt Ol'
                                      : 'E-postayı Doğrula',
                            ),
                    ),
                    if (widget.appState.apiUrl.isEmpty) ...[
                      const SizedBox(height: 12),
                      TextButton.icon(
                        onPressed: _showApiDialog,
                        icon: const Icon(Icons.link),
                        label: const Text('Cloudflare Tunnel API URL Gir'),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
