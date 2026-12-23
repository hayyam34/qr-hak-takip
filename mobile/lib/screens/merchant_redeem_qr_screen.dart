import 'dart:async';
import 'package:flutter/material.dart';
import 'package:qr_flutter/qr_flutter.dart';
import '../state/app_state.dart';

class MerchantRedeemQrScreen extends StatefulWidget {
  final AppState appState;

  const MerchantRedeemQrScreen({super.key, required this.appState});

  @override
  State<MerchantRedeemQrScreen> createState() => _MerchantRedeemQrScreenState();
}

class _MerchantRedeemQrScreenState extends State<MerchantRedeemQrScreen> {
  final _emailCtrl = TextEditingController();
  final _qtyCtrl = TextEditingController(text: '1');

  List<Map<String, dynamic>> _products = [];
  String? _selectedProductId;
  Map<String, dynamic>? _intent;
  Timer? _pollTimer;
  String? _message;
  bool _busy = false;
  bool _loadingProducts = false;

  @override
  void initState() {
    super.initState();
    _loadProducts();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _emailCtrl.dispose();
    _qtyCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadProducts() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    setState(() => _loadingProducts = true);
    try {
      final list = await widget.appState.api.request('/api/v1/merchants/$mid/products') as List<dynamic>;
      if (!mounted) return;
      setState(() {
        _products = list.map((e) => Map<String, dynamic>.from(e as Map)).toList();
        if (_products.isNotEmpty) {
          if (_selectedProductId == null ||
              !_products.any((p) => p['id'] == _selectedProductId)) {
            _selectedProductId = _products.first['id'] as String;
          }
        } else {
          _selectedProductId = null;
        }
      });
    } catch (e) {
      if (mounted) setState(() => _message = e.toString());
    } finally {
      if (mounted) setState(() => _loadingProducts = false);
    }
  }

  void _startPolling(String merchantId, String intentId) {
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(const Duration(seconds: 3), (_) async {
      try {
        final updated = await widget.appState.api
            .request('/api/v1/merchants/$merchantId/redeem-intents/$intentId') as Map<String, dynamic>;
        if (!mounted) return;
        setState(() {
          _intent = {...?_intent, ...updated};
        });
        if (updated['status'] == 'REDEEMED') {
          _pollTimer?.cancel();
          await widget.appState.audioService.playApproved();
        } else if (updated['status'] == 'EXPIRED' || updated['status'] == 'CANCELLED') {
          _pollTimer?.cancel();
        }
      } catch (_) {}
    });
  }

  Future<void> _generate() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null || _selectedProductId == null) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final intent = await widget.appState.api.request(
        '/api/v1/merchants/$mid/redeem-intents',
        method: 'POST',
        body: {
          'customer_email': _emailCtrl.text.trim(),
          'product_id': _selectedProductId,
          'quantity': int.tryParse(_qtyCtrl.text) ?? 1,
        },
      ) as Map<String, dynamic>;
      setState(() => _intent = intent);
      _startPolling(mid, intent['id'] as String);
    } catch (e) {
      setState(() => _message = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final token = _intent?['qr_token'] as String?;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text('Hak Düşüm QR Üret', style: Theme.of(context).textTheme.titleMedium),
                    ),
                    IconButton(
                      tooltip: 'Ürünleri Yenile',
                      icon: const Icon(Icons.refresh),
                      onPressed: _loadingProducts ? null : _loadProducts,
                    ),
                  ],
                ),
                if (!_loadingProducts && _products.isEmpty)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Text(
                      'Henüz ürün yok. Önce Ürünler sekmesinden ürün ekleyin.',
                      style: TextStyle(color: Theme.of(context).colorScheme.error),
                    ),
                  ),
                const SizedBox(height: 10),
                TextField(
                  controller: _emailCtrl,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Müşteri E-posta'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: _selectedProductId,
                  decoration: const InputDecoration(labelText: 'Ürün'),
                  items: _products
                      .map((p) => DropdownMenuItem(
                            value: p['id'] as String,
                            child: Text('${p['name']} (${p['unit']})'),
                          ))
                      .toList(),
                  onChanged: (v) => setState(() => _selectedProductId = v),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _qtyCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Adet'),
                ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: _busy ? null : _generate,
                  icon: const Icon(Icons.qr_code),
                  label: const Text('Dinamik QR Üret'),
                ),
              ],
            ),
          ),
        ),
        if (_message != null)
          Card(
            color: Theme.of(context).colorScheme.errorContainer,
            child: Padding(padding: const EdgeInsets.all(12), child: Text(_message!)),
          ),
        if (_intent != null && token != null) ...[
          const SizedBox(height: 12),
          Card(
            color: Colors.white,
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Column(
                children: [
                  QrImageView(data: token, version: QrVersions.auto, size: 220),
                  const SizedBox(height: 8),
                  Text(
                    '${_intent!['quantity']} ${_intent!['unit']} ${_intent!['product_name']}',
                    style: const TextStyle(color: Colors.black87, fontWeight: FontWeight.bold, fontSize: 16),
                  ),
                  Text(
                    'Durum: ${_intent!['status']}',
                    style: TextStyle(
                      color: _intent!['status'] == 'REDEEMED' ? Colors.green : Colors.orange.shade800,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ],
    );
  }
}
