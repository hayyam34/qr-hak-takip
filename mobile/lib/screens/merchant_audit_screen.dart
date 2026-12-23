import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../state/app_state.dart';

class MerchantAuditScreen extends StatefulWidget {
  final AppState appState;

  const MerchantAuditScreen({super.key, required this.appState});

  @override
  State<MerchantAuditScreen> createState() => _MerchantAuditScreenState();
}

class _MerchantAuditScreenState extends State<MerchantAuditScreen> {
  DateTime _selectedDate = DateTime.now();
  Map<String, dynamic>? _audit;
  String? _message;
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    setState(() {
      _loading = true;
      _message = null;
    });
    try {
      final dateStr = DateFormat('yyyy-MM-dd').format(_selectedDate);
      final tzMin = DateTime.now().timeZoneOffset.inMinutes;
      final data = await widget.appState.api.request(
        '/api/v1/merchants/$mid/reports/daily?date=$dateStr&tz_offset_minutes=$tzMin',
      ) as Map<String, dynamic>;
      if (mounted) setState(() => _audit = data);
    } catch (e) {
      if (mounted) setState(() => _message = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _selectedDate,
      firstDate: DateTime(2024),
      lastDate: DateTime.now().add(const Duration(days: 1)),
    );
    if (picked != null) {
      setState(() => _selectedDate = picked);
      await _load();
    }
  }

  Future<void> _showRefundDialog(Map<String, dynamic> entry) async {
    final reasonCtrl = TextEditingController();
    final reason = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('İade Ters Kaydı'),
        content: TextField(
          controller: reasonCtrl,
          decoration: const InputDecoration(labelText: 'İade Nedeni (zorunlu)'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Vazgeç')),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, reasonCtrl.text.trim()),
            child: const Text('İadeyi Onayla'),
          ),
        ],
      ),
    );
    if (reason == null || reason.length < 3) return;
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    try {
      await widget.appState.api.request(
        '/api/v1/merchants/$mid/refunds',
        method: 'POST',
        idempotent: true,
        body: {'ref_entry_id': entry['id'], 'reason': reason},
      );
      await _load();
    } catch (e) {
      if (mounted) setState(() => _message = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final entries = (_audit?['entries'] as List<dynamic>? ?? [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                'Tarih: ${DateFormat('dd.MM.yyyy').format(_selectedDate)}',
                style: Theme.of(context).textTheme.titleMedium,
              ),
            ),
            OutlinedButton.icon(
              onPressed: _pickDate,
              icon: const Icon(Icons.calendar_today, size: 16),
              label: const Text('Gün Seç'),
            ),
            IconButton(onPressed: _load, icon: const Icon(Icons.refresh)),
          ],
        ),
        if (_loading) const LinearProgressIndicator(),
        if (_message != null)
          Card(
            color: Theme.of(context).colorScheme.errorContainer,
            child: Padding(padding: const EdgeInsets.all(12), child: Text(_message!)),
          ),
        const SizedBox(height: 8),
        if (entries.isEmpty && !_loading)
          const Card(
            child: Padding(
              padding: EdgeInsets.all(16),
              child: Text('Seçilen günde kayıtlı işlem bulunamadı.'),
            ),
          ),
        ...entries.map((e) {
          final dt = DateTime.tryParse('${e['created_at']}')?.toLocal();
          final canRefund = e['entry_type'] == 'REDEEM' && e['refunded'] != true;
          return Card(
            child: ListTile(
              title: Text(
                '${e['entry_type']} • ${e['product_name']} (${e['quantity_delta']})',
              ),
              subtitle: Text(
                'Müşteri: ${e['customer_name']}\n'
                'Yapan: ${e['actor_name']} (${e['actor_role']} / ${e['device_id'] ?? '-'})\n'
                'Saat: ${dt != null ? DateFormat('HH:mm:ss').format(dt) : ''}',
              ),
              isThreeLine: true,
              trailing: canRefund
                  ? TextButton(
                      onPressed: () => _showRefundDialog(e),
                      child: const Text('İade Et'),
                    )
                  : null,
            ),
          );
        }),
      ],
    );
  }
}
