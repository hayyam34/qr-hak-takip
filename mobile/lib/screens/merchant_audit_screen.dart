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
  DateTimeRange _range = DateTimeRange(
    start: DateTime.now().subtract(const Duration(days: 29)),
    end: DateTime.now(),
  );
  String _section = 'earnings'; // 'earnings' | 'balances' | 'entries'
  Map<String, dynamic>? _report;
  String? _message;
  bool _loading = false;
  bool _sendingEmail = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  String _isoDate(DateTime d) => DateFormat('yyyy-MM-dd').format(d);

  String _fmtTry(int kurus) =>
      NumberFormat.currency(locale: 'tr_TR', symbol: '₺').format(kurus / 100);

  Future<void> _load() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    setState(() {
      _loading = true;
      _message = null;
    });
    try {
      final tzMin = DateTime.now().timeZoneOffset.inMinutes;
      final data = await widget.appState.api.request(
        '/api/v1/merchants/$mid/reports/overview?start_date=${_isoDate(_range.start)}&end_date=${_isoDate(_range.end)}&tz_offset_minutes=$tzMin',
      ) as Map<String, dynamic>;
      if (mounted) setState(() => _report = data);
    } catch (e) {
      if (mounted) setState(() => _message = e.toString());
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
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    setState(() => _sendingEmail = true);
    try {
      final tzMin = DateTime.now().timeZoneOffset.inMinutes;
      final res = await widget.appState.api.request(
        '/api/v1/merchants/$mid/reports/email',
        method: 'POST',
        body: {
          'start_date': _isoDate(_range.start),
          'end_date': _isoDate(_range.end),
          'tz_offset_minutes': tzMin,
        },
      ) as Map<String, dynamic>;
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('${res['message'] ?? 'Dükkan raporunuz e-postanıza gönderildi.'}')),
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
    reasonCtrl.dispose();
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
    final customerEarnings = (_report?['customer_earnings'] as List<dynamic>? ?? [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    final actorSummary = (_report?['actor_summary'] as List<dynamic>? ?? [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    final remaining = (_report?['remaining_entitlements'] as List<dynamic>? ?? [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    final entries = (_report?['entries'] as List<dynamic>? ?? [])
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
          if (_message != null)
            Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: Padding(padding: const EdgeInsets.all(12), child: Text(_message!)),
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
                        const Text('Yüklenen Satış', style: TextStyle(fontSize: 11)),
                        Text(
                          _fmtTry((_report?['total_loaded_kurus'] as int?) ?? 0),
                          style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        Text('${_report?['total_loaded_qty'] ?? 0} adet', style: const TextStyle(fontSize: 11)),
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
                        const Text('Kullanılan', style: TextStyle(fontSize: 11)),
                        Text(
                          _fmtTry((_report?['net_redeemed_kurus'] as int?) ?? 0),
                          style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        Text('${_report?['total_redeemed_qty'] ?? 0} adet', style: const TextStyle(fontSize: 11)),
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
                        const Text('İade', style: TextStyle(fontSize: 11)),
                        Text(
                          _fmtTry((_report?['total_refunded_kurus'] as int?) ?? 0),
                          style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        Text('${_report?['total_refunded_qty'] ?? 0} adet', style: const TextStyle(fontSize: 11)),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'earnings', label: Text('Kazanç')),
              ButtonSegment(value: 'balances', label: Text('Kalan Haklar')),
              ButtonSegment(value: 'entries', label: Text('İşlemler')),
            ],
            selected: {_section},
            onSelectionChanged: (s) => setState(() => _section = s.first),
          ),
          const SizedBox(height: 10),
          if (_section == 'earnings') ...[
            Text('Kimden Ne Kadar Kazanıldı', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            if (customerEarnings.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('Müşteri kazanç kaydı bulunamadı.'),
                ),
              )
            else
              ...customerEarnings.map((c) {
                final remList = (c['remaining_balances'] as List<dynamic>? ?? [])
                    .map((e) => Map<String, dynamic>.from(e as Map))
                    .map((rb) => '${rb['balance_qty']} ${rb['unit']} ${rb['product_name']}')
                    .join(', ');
                return Card(
                  child: ListTile(
                    title: Text('${c['customer_name']}'),
                    subtitle: Text(
                      '${c['customer_email']}\n'
                      'Yükleme: ${_fmtTry((c['loaded_kurus'] as int?) ?? 0)} • Kullanım: ${_fmtTry((c['net_redeemed_kurus'] as int?) ?? 0)}\n'
                      'Kalan: ${remList.isEmpty ? '0' : remList}',
                    ),
                    isThreeLine: true,
                    trailing: Text(
                      _fmtTry((c['loaded_kurus'] as int?) ?? 0),
                      style: const TextStyle(fontWeight: FontWeight.bold),
                    ),
                  ),
                );
              }),
            const SizedBox(height: 12),
            Text('Yetkili İşlem Özeti', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            ...actorSummary.map(
              (a) => Card(
                child: ListTile(
                  title: Text('${a['actor_name']} (${a['actor_role']})'),
                  subtitle: Text(
                    'Yükleme: ${a['load_count']} • QR Düşüm: ${a['redeem_count']} • İade: ${a['refund_count']}',
                  ),
                  trailing: Text('${a['total_actions']} işlem'),
                ),
              ),
            ),
          ],
          if (_section == 'balances') ...[
            Text('Kimin Ne Kadar Hakkı Kaldı', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            if (remaining.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('Kayıtlı müşteri bakiyesi yok.'),
                ),
              )
            else
              ...remaining.map(
                (b) => Card(
                  child: ListTile(
                    title: Text('${b['customer_name']} • ${b['product_name']}'),
                    subtitle: Text('${b['customer_email']}'),
                    trailing: Text(
                      '${b['balance_qty']} ${b['unit']}',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                    ),
                  ),
                ),
              ),
          ],
          if (_section == 'entries') ...[
            if (entries.isEmpty && !_loading)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('Seçili tarih aralığında işlem bulunamadı.'),
                ),
              )
            else
              ...entries.map((e) {
                final dt = DateTime.tryParse('${e['created_at']}')?.toLocal();
                final amount = (e['quantity_delta'] as int? ?? 0).abs() * (e['unit_price_kurus'] as int? ?? 0);
                final canRefund = e['entry_type'] == 'REDEEM' && e['refunded'] != true;
                return Card(
                  child: ListTile(
                    title: Text('${e['entry_type']} • ${e['product_name']} (${e['quantity_delta']})'),
                    subtitle: Text(
                      'Müşteri: ${e['customer_name']} • ${_fmtTry(amount)}\n'
                      'Yapan: ${e['actor_name']} (${e['actor_role']} / ${e['device_id'] ?? '-'})\n'
                      'Tarih: ${dt != null ? DateFormat('dd.MM.yyyy HH:mm').format(dt) : ''}',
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
        ],
      ),
    );
  }
}
