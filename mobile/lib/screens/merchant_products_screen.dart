import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../state/app_state.dart';

class MerchantProductsScreen extends StatefulWidget {
  final AppState appState;

  const MerchantProductsScreen({super.key, required this.appState});

  @override
  State<MerchantProductsScreen> createState() => _MerchantProductsScreenState();
}

class _MerchantProductsScreenState extends State<MerchantProductsScreen> {
  final _nameCtrl = TextEditingController();
  final _unitCtrl = TextEditingController(text: 'adet');
  final _priceCtrl = TextEditingController(text: '15');

  List<Map<String, dynamic>> _products = [];
  String? _message;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _unitCtrl.dispose();
    _priceCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    try {
      final list = await widget.appState.api
          .request('/api/v1/merchants/$mid/products?include_inactive=true') as List<dynamic>;
      if (mounted) {
        setState(() => _products = list.map((e) => Map<String, dynamic>.from(e as Map)).toList());
      }
    } catch (e) {
      if (mounted) setState(() => _message = e.toString());
    }
  }

  Future<void> _add() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final priceKurus = ((double.tryParse(_priceCtrl.text.replaceAll(',', '.')) ?? 0) * 100).round();
      await widget.appState.api.request(
        '/api/v1/merchants/$mid/products',
        method: 'POST',
        body: {
          'name': _nameCtrl.text.trim(),
          'unit': _unitCtrl.text.trim(),
          'unit_price_kurus': priceKurus,
        },
      );
      _nameCtrl.clear();
      await _load();
    } catch (e) {
      setState(() => _message = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final fmt = NumberFormat.currency(locale: 'tr_TR', symbol: '₺');
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Yeni Ürün Ekle', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 10),
                TextField(controller: _nameCtrl, decoration: const InputDecoration(labelText: 'Ürün Adı')),
                const SizedBox(height: 10),
                TextField(controller: _unitCtrl, decoration: const InputDecoration(labelText: 'Birim')),
                const SizedBox(height: 10),
                TextField(
                  controller: _priceCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(labelText: 'Birim Fiyat (TL)'),
                ),
                const SizedBox(height: 12),
                FilledButton(onPressed: _busy ? null : _add, child: const Text('Ürün Ekle')),
              ],
            ),
          ),
        ),
        if (_message != null)
          Card(
            color: Theme.of(context).colorScheme.errorContainer,
            child: Padding(padding: const EdgeInsets.all(12), child: Text(_message!)),
          ),
        const SizedBox(height: 10),
        ..._products.map(
          (p) => Card(
            child: ListTile(
              title: Text('${p['name']}'),
              subtitle: Text('Birim: ${p['unit']}'),
              trailing: Text(fmt.format(((p['unit_price_kurus'] as int?) ?? 0) / 100)),
            ),
          ),
        ),
      ],
    );
  }
}
