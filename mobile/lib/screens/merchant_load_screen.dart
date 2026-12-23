import 'package:flutter/material.dart';
import '../state/app_state.dart';

class MerchantLoadScreen extends StatefulWidget {
  final AppState appState;

  const MerchantLoadScreen({super.key, required this.appState});

  @override
  State<MerchantLoadScreen> createState() => _MerchantLoadScreenState();
}

class _MerchantLoadScreenState extends State<MerchantLoadScreen> {
  final _emailCtrl = TextEditingController();
  final _qtyCtrl = TextEditingController(text: '1');
  final _noteCtrl = TextEditingController();

  List<Map<String, dynamic>> _products = [];
  String? _selectedProductId;
  String? _message;
  bool _isError = false;
  bool _busy = false;
  bool _loadingProducts = false;

  @override
  void initState() {
    super.initState();
    _loadProducts();
  }

  @override
  void dispose() {
    _emailCtrl.dispose();
    _qtyCtrl.dispose();
    _noteCtrl.dispose();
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
      if (mounted) {
        setState(() {
          _message = e.toString();
          _isError = true;
        });
      }
    } finally {
      if (mounted) setState(() => _loadingProducts = false);
    }
  }

  Future<void> _submit() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null || _selectedProductId == null) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final res = await widget.appState.api.request(
        '/api/v1/merchants/$mid/entitlements/load',
        method: 'POST',
        idempotent: true,
        body: {
          'customer_email': _emailCtrl.text.trim(),
          'product_id': _selectedProductId,
          'quantity': int.tryParse(_qtyCtrl.text) ?? 1,
          'note': _noteCtrl.text.trim().isEmpty ? null : _noteCtrl.text.trim(),
        },
      ) as Map<String, dynamic>;
      setState(() {
        _isError = false;
        _message =
            '${res['customer_name']} için ${res['quantity_delta']} ${res['unit']} ${res['product_name']} yüklendi. Yeni bakiye: ${res['balance_after']}';
        _noteCtrl.clear();
      });
    } catch (e) {
      setState(() {
        _isError = true;
        _message = e.toString();
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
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
                      child: Text('Müşteriye Hak Tanımla', style: Theme.of(context).textTheme.titleMedium),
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
                      style: TextStyle(color: scheme.error),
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
                const SizedBox(height: 10),
                TextField(
                  controller: _noteCtrl,
                  decoration: const InputDecoration(labelText: 'Not (opsiyonel)'),
                ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: _busy ? null : _submit,
                  icon: const Icon(Icons.add_circle_outline),
                  label: const Text('Hak Yükle'),
                ),
              ],
            ),
          ),
        ),
        if (_message != null)
          Card(
            color: _isError ? scheme.errorContainer : scheme.primaryContainer,
            child: Padding(padding: const EdgeInsets.all(12), child: Text(_message!)),
          ),
      ],
    );
  }
}
