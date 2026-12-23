import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../state/app_state.dart';

class CustomerHistoryScreen extends StatefulWidget {
  final AppState appState;

  const CustomerHistoryScreen({super.key, required this.appState});

  @override
  State<CustomerHistoryScreen> createState() => _CustomerHistoryScreenState();
}

class _CustomerHistoryScreenState extends State<CustomerHistoryScreen> {
  DateTimeRange _range = DateTimeRange(
    start: DateTime.now().subtract(const Duration(days: 29)),
    end: DateTime.now(),
  );
  Map<String, dynamic>? _summary;
  bool _loading = false;
  bool _sendingEmail = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  String _isoDate(DateTime d) => DateFormat('yyyy-MM-dd').format(d);

  String _fmtTry(int kurus) =>
      NumberFormat.currency(locale: 'tr_TR', symbol: '₺').format(kurus / 100);

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final tzMin = DateTime.now().timeZoneOffset.inMinutes;
      final data = await widget.appState.api.request(
        '/api/v1/reports/customer/summary?start_date=${_isoDate(_range.start)}&end_date=${_isoDate(_range.end)}&tz_offset_minutes=$tzMin',
      ) as Map<String, dynamic>;
      if (mounted) setState(() => _summary = data);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _pickRange() async {
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2024),
      lastDate: DateTime.now().add(const Duration(days: 1)),
      initialDateRange: _range,
    );
    if (picked != null) {
      setState(() => _range = picked);
      await _load();
    }
  }

  void _setQuickDays(int days) {
    final now = DateTime.now();
    setState(() {
      _range = DateTimeRange(
        start: now.subtract(Duration(days: days - 1)),
        end: now,
      );
    });
    _load();
  }

  Future<void> _sendEmailReport() async {
    setState(() => _sendingEmail = true);
    try {
      final tzMin = DateTime.now().timeZoneOffset.inMinutes;
      final res = await widget.appState.api.request(
        '/api/v1/reports/customer/email',
        method: 'POST',
        body: {
          'start_date': _isoDate(_range.start),
          'end_date': _isoDate(_range.end),
          'tz_offset_minutes': tzMin,
        },
      ) as Map<String, dynamic>;
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('${res['message'] ?? 'Rapor e-postanıza gönderildi.'}')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Rapor gönderilemedi: $e')),
      );
    } finally {
      if (mounted) setState(() => _sendingEmail = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = (_summary?['spending_by_item'] as List<dynamic>? ?? [])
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
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              ActionChip(label: const Text('Bugün'), onPressed: () => _setQuickDays(1)),
              ActionChip(label: const Text('Son 7 Gün'), onPressed: () => _setQuickDays(7)),
              ActionChip(label: const Text('Son 30 Gün'), onPressed: () => _setQuickDays(30)),
              ActionChip(
                avatar: const Icon(Icons.date_range, size: 16),
                label: Text(
                  '${DateFormat('dd.MM').format(_range.start)} - ${DateFormat('dd.MM.yyyy').format(_range.end)}',
                ),
                onPressed: _pickRange,
              ),
            ],
          ),
          const SizedBox(height: 10),
          FilledButton.icon(
            onPressed: _sendingEmail ? null : _sendEmailReport,
            icon: _sendingEmail
                ? const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.email_outlined),
            label: Text(_sendingEmail ? 'Gönderiliyor...' : 'Raporu E-postama Gönder'),
          ),
          if (_loading) const Padding(padding: EdgeInsets.only(top: 8), child: LinearProgressIndicator()),
          if (_error != null)
            Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: Padding(padding: const EdgeInsets.all(12), child: Text(_error!)),
            ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(10),
                    child: Column(
                      children: [
                        const Text('Yüklenen', style: TextStyle(fontSize: 12)),
                        Text(
                          '${_summary?['total_loaded_qty'] ?? 0}',
                          style: Theme.of(context).textTheme.titleLarge,
                        ),
                        Text(
                          _fmtTry((_summary?['total_loaded_kurus'] as int?) ?? 0),
                          style: const TextStyle(fontSize: 11),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              Expanded(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(10),
                    child: Column(
                      children: [
                        const Text('Kullanılan', style: TextStyle(fontSize: 12)),
                        Text(
                          '${_summary?['total_redeemed_qty'] ?? 0}',
                          style: Theme.of(context).textTheme.titleLarge,
                        ),
                        Text(
                          _fmtTry((_summary?['total_redeemed_kurus'] as int?) ?? 0),
                          style: const TextStyle(fontSize: 11),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              Expanded(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(10),
                    child: Column(
                      children: [
                        const Text('Net Harcama', style: TextStyle(fontSize: 12)),
                        Text(
                          _fmtTry((_summary?['net_spent_kurus'] as int?) ?? 0),
                          style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        Text(
                          'İade: ${_summary?['total_refunded_qty'] ?? 0}',
                          style: const TextStyle(fontSize: 11),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
          if (items.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text('Ürün Bazlı Harcama Özeti', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            ...items.map(
              (item) => Card(
                child: ListTile(
                  title: Text('${item['merchant_name']} • ${item['product_name']}'),
                  subtitle: Text(
                    'Yüklenen: ${item['loaded_qty']} (${_fmtTry((item['loaded_kurus'] as int?) ?? 0)})\n'
                    'Kullanılan: ${item['redeemed_qty']} • İade: ${item['refunded_qty']}',
                  ),
                  isThreeLine: true,
                  trailing: Text(
                    _fmtTry((item['net_spent_kurus'] as int?) ?? 0),
                    style: const TextStyle(fontWeight: FontWeight.bold),
                  ),
                ),
              ),
            ),
          ],
          const SizedBox(height: 12),
          Text('Detaylı İşlem Geçmişi', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          if (history.isEmpty && !_loading)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('Seçili tarih aralığında işlem bulunamadı.'),
              ),
            )
          else
            ...history.map((e) {
              final delta = e['quantity_delta'] as int? ?? 0;
              final amount = delta.abs() * (e['unit_price_kurus'] as int? ?? 0);
              final dt = DateTime.tryParse('${e['created_at']}')?.toLocal();
              return Card(
                child: ListTile(
                  title: Text('${e['merchant_name']} • ${e['product_name']}'),
                  subtitle: Text(
                    '${e['entry_type']} • ${dt != null ? DateFormat('dd.MM.yyyy HH:mm').format(dt) : ''} • ${_fmtTry(amount)}',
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
