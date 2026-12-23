import 'package:flutter/material.dart';
import '../state/app_state.dart';

/// Main customer screen: displays ONLY current remaining entitlements ("Mevcut Haklarım").
/// Loaded/used totals and transaction history live under the "Geçmiş" tab.
class CustomerWalletScreen extends StatefulWidget {
  final AppState appState;

  const CustomerWalletScreen({super.key, required this.appState});

  @override
  State<CustomerWalletScreen> createState() => _CustomerWalletScreenState();
}

class _CustomerWalletScreenState extends State<CustomerWalletScreen> {
  List<Map<String, dynamic>> _balances = [];
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await widget.appState.api.request('/api/v1/me/entitlements') as List<dynamic>;
      if (mounted) {
        setState(() {
          _balances = data.map((e) => Map<String, dynamic>.from(e as Map)).toList();
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading && _balances.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_error != null)
            Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text(_error!),
              ),
            ),
          Row(
            children: [
              Expanded(
                child: Text(
                  'Mevcut Haklarım',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              IconButton(
                tooltip: 'Yenile',
                icon: const Icon(Icons.refresh),
                onPressed: _loading ? null : _load,
              ),
            ],
          ),
          const SizedBox(height: 8),
          if (_balances.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(18),
                child: Text('Henüz tanımlanmış ürün hakkınız bulunmuyor.'),
              ),
            )
          else
            ..._balances.map(
              (b) => Card(
                child: ListTile(
                  leading: const Icon(Icons.local_cafe_outlined),
                  title: Text(
                    '${b['product_name']}',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  subtitle: Text('${b['merchant_name']}'),
                  trailing: Text(
                    '${b['balance_qty']} ${b['unit']}',
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
