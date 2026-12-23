import 'package:flutter/material.dart';
import '../state/app_state.dart';

class MerchantStaffScreen extends StatefulWidget {
  final AppState appState;

  const MerchantStaffScreen({super.key, required this.appState});

  @override
  State<MerchantStaffScreen> createState() => _MerchantStaffScreenState();
}

class _MerchantStaffScreenState extends State<MerchantStaffScreen> {
  final _emailCtrl = TextEditingController();
  final _deviceIdCtrl = TextEditingController();
  final _deviceLabelCtrl = TextEditingController();
  String _role = 'REDEEM_ONLY';

  List<Map<String, dynamic>> _members = [];
  String? _message;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _emailCtrl.dispose();
    _deviceIdCtrl.dispose();
    _deviceLabelCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    try {
      final list = await widget.appState.api.request('/api/v1/merchants/$mid/members') as List<dynamic>;
      if (mounted) {
        setState(() => _members = list.map((e) => Map<String, dynamic>.from(e as Map)).toList());
      }
    } catch (e) {
      if (mounted) setState(() => _message = e.toString());
    }
  }

  Future<void> _saveMember() async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await widget.appState.api.request(
        '/api/v1/merchants/$mid/members',
        method: 'POST',
        body: {
          'email': _emailCtrl.text.trim(),
          'role': _role,
          'status': 'ACTIVE',
          'device_id': _deviceIdCtrl.text.trim().isEmpty ? null : _deviceIdCtrl.text.trim(),
          'device_label': _deviceLabelCtrl.text.trim().isEmpty ? null : _deviceLabelCtrl.text.trim(),
        },
      );
      _emailCtrl.clear();
      _deviceIdCtrl.clear();
      _deviceLabelCtrl.clear();
      await _load();
    } catch (e) {
      setState(() => _message = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _revoke(String memberId) async {
    final mid = widget.appState.activeMerchantId;
    if (mid == null) return;
    try {
      await widget.appState.api.request(
        '/api/v1/merchants/$mid/members/$memberId/revoke',
        method: 'POST',
      );
      await _load();
    } catch (e) {
      setState(() => _message = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final myId = widget.appState.user?['id'];
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Çalışan & Cihaz Yetkilendir', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 10),
                TextField(
                  controller: _emailCtrl,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Çalışan E-posta'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: _role,
                  decoration: const InputDecoration(labelText: 'Yetki Rolü'),
                  items: const [
                    DropdownMenuItem(value: 'REDEEM_ONLY', child: Text('REDEEM_ONLY (Sadece QR Düşüm)')),
                    DropdownMenuItem(value: 'FULL_STAFF', child: Text('FULL_STAFF (Tam İşlem + Log)')),
                    DropdownMenuItem(value: 'OWNER', child: Text('OWNER (Yönetici)')),
                  ],
                  onChanged: (v) => setState(() => _role = v ?? 'REDEEM_ONLY'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _deviceIdCtrl,
                  decoration: const InputDecoration(labelText: 'Cihaz ID (opsiyonel kilitleme)'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _deviceLabelCtrl,
                  decoration: const InputDecoration(labelText: 'Cihaz Etiketi'),
                ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: _busy ? null : _saveMember,
                  child: const Text('Kaydet / Güncelle'),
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
        const SizedBox(height: 10),
        ..._members.map(
          (m) => Card(
            child: ListTile(
              title: Text('${m['full_name']} (${m['role']})'),
              subtitle: Text(
                '${m['email']}\nDurum: ${m['status']} • Cihaz: ${m['device_label'] ?? m['device_id'] ?? 'Serbest'}',
              ),
              isThreeLine: true,
              trailing: (m['user_id'] != myId && m['status'] != 'REVOKED')
                  ? TextButton(
                      style: TextButton.styleFrom(foregroundColor: Theme.of(context).colorScheme.error),
                      onPressed: () => _revoke(m['id'] as String),
                      child: const Text('İptal Et'),
                    )
                  : null,
            ),
          ),
        ),
      ],
    );
  }
}
