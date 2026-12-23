import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import '../state/app_state.dart';

class CustomerQrScanScreen extends StatefulWidget {
  final AppState appState;

  const CustomerQrScanScreen({super.key, required this.appState});

  @override
  State<CustomerQrScanScreen> createState() => _CustomerQrScanScreenState();
}

class _CustomerQrScanScreenState extends State<CustomerQrScanScreen> {
  final _manualCtrl = TextEditingController();
  bool _processing = false;
  bool _cameraEnabled = true;
  String? _statusText;
  bool _statusOk = true;

  @override
  void dispose() {
    _manualCtrl.dispose();
    super.dispose();
  }

  Future<void> _handleQrToken(String token) async {
    final clean = token.trim();
    if (clean.isEmpty || _processing) return;

    setState(() {
      _processing = true;
      _statusText = null;
    });

    try {
      final preview = await widget.appState.api.request(
        '/api/v1/qr/inspect',
        method: 'POST',
        body: {'qr_token': clean},
      ) as Map<String, dynamic>;

      if (!mounted) return;
      final confirmed = await showDialog<bool>(
        context: context,
        barrierDismissible: false,
        builder: (ctx) => AlertDialog(
          title: const Text('İşlem Onayı'),
          content: Text(
            '${preview['merchant_name']}\n\n'
            'Ürün: ${preview['quantity']} ${preview['unit']} ${preview['product_name']}\n'
            'Mevcut bakiye: ${preview['current_balance_qty']}\n'
            'Onay sonrası: ${preview['balance_after_qty']}',
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('İptal')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Onayla')),
          ],
        ),
      );

      if (confirmed != true) {
        await widget.appState.audioService.playInvalid();
        setState(() {
          _statusText = 'İşlem geçersiz (iptal edildi)';
          _statusOk = false;
        });
        return;
      }

      final entry = await widget.appState.api.request(
        '/api/v1/qr/confirm',
        method: 'POST',
        body: {'qr_token': clean},
        idempotent: true,
      ) as Map<String, dynamic>;

      await widget.appState.audioService.playApproved();
      if (mounted) {
        setState(() {
          _manualCtrl.clear();
          _statusOk = true;
          _statusText =
              'Onaylandı! ${entry['product_name']} kalan bakiye: ${entry['balance_after']}';
        });
      }
    } catch (e) {
      await widget.appState.audioService.playInvalid();
      if (mounted) {
        setState(() {
          _statusOk = false;
          _statusText = 'İşlem geçersiz: $e';
        });
      }
    } finally {
      if (mounted) setState(() => _processing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          clipBehavior: Clip.antiAlias,
          child: SizedBox(
            height: 290,
            child: _cameraEnabled
                ? MobileScanner(
                    onDetect: (capture) {
                      for (final barcode in capture.barcodes) {
                        final raw = barcode.rawValue;
                        if (raw != null && raw.startsWith('QHT1.')) {
                          _handleQrToken(raw);
                          break;
                        }
                      }
                    },
                  )
                : const Center(child: Text('Kamera kapalı')),
          ),
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            TextButton.icon(
              onPressed: () => setState(() => _cameraEnabled = !_cameraEnabled),
              icon: Icon(_cameraEnabled ? Icons.videocam_off : Icons.videocam),
              label: Text(_cameraEnabled ? 'Kamerayı Durdur' : 'Kamerayı Aç'),
            ),
            const Spacer(),
            TextButton.icon(
              onPressed: () => widget.appState.audioService.playApproved(),
              icon: const Icon(Icons.volume_up),
              label: const Text('Sesi Test Et'),
            ),
          ],
        ),
        if (_statusText != null)
          Card(
            color: _statusOk ? scheme.primaryContainer : scheme.errorContainer,
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Text(
                _statusText!,
                style: TextStyle(
                  fontWeight: FontWeight.w600,
                  color: _statusOk ? scheme.onPrimaryContainer : scheme.onErrorContainer,
                ),
              ),
            ),
          ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Manuel QR Kodu Yapıştır (Yedek Yöntem)'),
                const SizedBox(height: 8),
                TextField(
                  controller: _manualCtrl,
                  decoration: const InputDecoration(hintText: 'QHT1....'),
                  maxLines: 2,
                ),
                const SizedBox(height: 8),
                FilledButton.icon(
                  onPressed: _processing ? null : () => _handleQrToken(_manualCtrl.text),
                  icon: const Icon(Icons.check_circle_outline),
                  label: const Text('Kodu Doğrula ve Onayla'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
