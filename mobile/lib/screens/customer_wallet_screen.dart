import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../state/app_state.dart';

class CustomerWalletScreen extends StatefulWidget {
  final AppState appState;

  const CustomerWalletScreen({super.key, required this.appState});

  @override
  State<CustomerWalletScreen> createState() => _CustomerWalletScreenState();
}

class _CustomerWalletScreenState extends State<CustomerWalletScreen> {
  Map<String, dynamic>? _summary;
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
      final data = await widget.appState.api.request('/api/v1/reports/customer/summary');
      if (mounted) setState(() => _summary = Map<String, dynamic>.from(data as Map));
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _formatTry(int kurus) {
    return NumberFormat.currency(locale: 'tr_TR', symbol: '₺').format(kurus / 100);
  }

  @override
  Widget build(BuildContext context) {
    if (_loading && _summary == null) {
      return const Center(child: CircularProgressIndicator());
    }

    final balances = (_summary?['balances'] as List<dynamic>? ?? [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    final history = (_summary?['history'] as List<dynamic>? ?? [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();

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
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      children: [
                        const Text('Yüklenen'),
                        Text(
                          '${_summary?['total_loaded_qty'] ?? 0}',
                          style: Theme.of(context).textTheme.headlineSmall,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              Expanded(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      children: [
                        const Text('Kullanılan'),
                        Text(
                          '${_summary?['total_redeemed_qty'] ?? 0}',
                          style: Theme.of(context).textTheme.headlineSmall,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              Expanded(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      children: [
                        const Text('Net Tutar'),
                        Text(
                          _formatTry((_summary?['net_spent_kurus'] as int?) ?? 0),
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text('Hak Bakiyelerim', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          if (balances.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('Henüz tanımlanmış ürün hakkınız bulunmuyor.'),
              ),
            )
          else
            ...balances.map(
              (b) => Card(
                child: ListTile(
                  leading: const Icon(Icons.inventory_2_outlined),
                  title: Text('${b['product_name']}'),
                  subtitle: Text('${b['merchant_name']}'),
                  trailing: Text(
                    '${b['balance_qty']} ${b['unit']}',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ),
              ),
            ),
          const SizedBox(height: 16),
          Text('İşlem Geçmişi', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          ...history.map((e) {
            final delta = e['quantity_delta'] as int? ?? 0;
            final dt = DateTime.tryParse('${e['created_at']}')?.toLocal();
            return Card(
              child: ListTile(
                title: Text('${e['merchant_name']} • ${e['product_name']}'),
                subtitle: Text(
                  '${e['entry_type']} • ${dt != null ? DateFormat('dd.MM.yyyy HH:mm').format(dt) : ''}',
                ),
                trailing: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      delta > 0 ? '+$delta' : '$delta',
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: delta > 0 ? Colors.green : Colors.orange,
                      ),
                    ),
                    Text('Kalan: ${e['balance_after']}', style: const TextStyle(fontSize: 12)),
                  ],
                ),
              ),
            );
          }),
        ],
      ),
    );
  }
}
