import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../state/app_state.dart';
import '../theme/app_theme.dart';
import 'customer_history_screen.dart';
import 'customer_qr_scan_screen.dart';
import 'customer_wallet_screen.dart';
import 'merchant_audit_screen.dart';
import 'merchant_load_screen.dart';
import 'merchant_products_screen.dart';
import 'merchant_redeem_qr_screen.dart';
import 'merchant_staff_screen.dart';

class HomeScreen extends StatefulWidget {
  final AppState appState;

  const HomeScreen({super.key, required this.appState});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _newMerchantCtrl = TextEditingController();
  late String _mode; // 'merchant' | 'customer'
  int _customerIndex = 0;
  int _merchantIndex = 0;
  bool _creatingMerchant = false;
  String? _merchantError;

  bool _hasActiveMembership() {
    final active = widget.appState.activeMembership;
    return active != null && active['status'] == 'ACTIVE';
  }

  @override
  void initState() {
    super.initState();
    _mode = _hasActiveMembership() ? 'merchant' : 'customer';
  }

  @override
  void dispose() {
    _newMerchantCtrl.dispose();
    super.dispose();
  }

  Future<void> _refreshMemberships() async {
    try {
      await widget.appState.refreshMe();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Yetkiler ve dükkan listesi güncellendi.')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Yenileme başarısız: $e')),
      );
    }
  }

  Future<void> _createMerchant(String rawName) async {
    final name = rawName.trim();
    if (name.length < 2) {
      setState(() => _merchantError = 'Dükkan adı en az 2 karakter olmalıdır.');
      return;
    }
    setState(() {
      _creatingMerchant = true;
      _merchantError = null;
    });
    try {
      final created = await widget.appState.api.request(
        '/api/v1/merchants',
        method: 'POST',
        // Do NOT bind OWNER to a single device_id so owner can use Web + Android seamlessly
        body: {'name': name},
      ) as Map<String, dynamic>;
      _newMerchantCtrl.clear();
      await widget.appState.refreshMe();
      final createdId = created['id'] as String?;
      if (createdId != null) {
        widget.appState.setActiveMerchant(createdId);
      }
      if (mounted) {
        setState(() {
          _mode = 'merchant';
          _merchantIndex = 0;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _merchantError = e.toString());
    } finally {
      if (mounted) setState(() => _creatingMerchant = false);
    }
  }

  Future<void> _showMerchantSwitcherDialog() async {
    final ctrl = TextEditingController();
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Dükkanlarım'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              ...widget.appState.memberships.map((m) {
                final mid = m['merchant_id'] as String;
                final selected = mid == widget.appState.activeMerchantId;
                return ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(selected ? Icons.check_circle : Icons.store_outlined),
                  title: Text('${m['merchant_name']}'),
                  subtitle: Text('${m['role']} • ${m['status']}'),
                  onTap: () {
                    widget.appState.setActiveMerchant(mid);
                    setState(() => _merchantIndex = 0);
                    Navigator.pop(ctx);
                  },
                );
              }),
              const Divider(),
              TextField(
                controller: ctrl,
                decoration: const InputDecoration(labelText: 'Yeni Dükkan Adı'),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Kapat')),
          FilledButton(
            onPressed: () async {
              final name = ctrl.text;
              Navigator.pop(ctx);
              await _createMerchant(name);
            },
            child: const Text('Oluştur'),
          ),
        ],
      ),
    );
    ctrl.dispose();
  }

  void _showDeviceInfo() {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Cihaz & Hesap Bilgisi'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Kullanıcı: ${widget.appState.user?['full_name'] ?? ''}'),
            Text('E-posta: ${widget.appState.user?['email'] ?? ''}'),
            const SizedBox(height: 10),
            const Text('Cihaz Kimliği (device_id):', style: TextStyle(fontWeight: FontWeight.bold)),
            SelectableText(widget.appState.deviceId),
          ],
        ),
        actions: [
          TextButton.icon(
            onPressed: () {
              Clipboard.setData(ClipboardData(text: widget.appState.deviceId));
              Navigator.pop(ctx);
            },
            icon: const Icon(Icons.copy),
            label: const Text('Kopyala'),
          ),
          FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('Tamam')),
        ],
      ),
    );
  }

  Widget _buildNoMerchantView() {
    final active = widget.appState.activeMembership;
    final scheme = Theme.of(context).colorScheme;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (active != null && active['status'] != 'ACTIVE')
          Card(
            color: scheme.errorContainer,
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Text(
                '${active['merchant_name']} dükkanındaki yetkiniz şu anda ${active['status']} durumunda.',
                style: TextStyle(color: scheme.onErrorContainer),
              ),
            ),
          ),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Yeni Dükkan Oluştur', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 8),
                const Text(
                  'Kendi dükkanınızı açıp ürün tanımlayabilir, müşterilere hak yükleyebilir ve çalışan yetkilendirebilirsiniz.',
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _newMerchantCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Dükkan Adı',
                    hintText: 'Örn: Bereket Fırını',
                  ),
                ),
                if (_merchantError != null) ...[
                  const SizedBox(height: 8),
                  Text(_merchantError!, style: TextStyle(color: scheme.error)),
                ],
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: _creatingMerchant ? null : () => _createMerchant(_newMerchantCtrl.text),
                  icon: const Icon(Icons.storefront),
                  label: Text(_creatingMerchant ? 'Oluşturuluyor...' : 'Dükkan Oluştur'),
                ),
                const SizedBox(height: 6),
                TextButton.icon(
                  onPressed: _refreshMemberships,
                  icon: const Icon(Icons.refresh),
                  label: const Text('Yetkileri Yenile'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final active = widget.appState.activeMembership;
    final activeId = widget.appState.activeMerchantId ?? 'none';
    final isActiveStaff = active != null && active['status'] == 'ACTIVE';
    final role = isActiveStaff ? (active['role'] as String?) : null;

    final isMerchantMode = _mode == 'merchant';
    Widget body;
    NavigationBar? bottomNav;

    if (!isMerchantMode) {
      final pages = <Widget>[
        CustomerWalletScreen(appState: widget.appState),
        CustomerQrScanScreen(appState: widget.appState),
        CustomerHistoryScreen(appState: widget.appState),
      ];
      final safeIdx = _customerIndex >= pages.length ? 0 : _customerIndex;
      body = pages[safeIdx];
      bottomNav = NavigationBar(
        selectedIndex: safeIdx,
        onDestinationSelected: (idx) => setState(() => _customerIndex = idx),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.account_balance_wallet_outlined),
            label: 'Haklarım',
          ),
          NavigationDestination(
            icon: Icon(Icons.qr_code_scanner),
            label: 'QR Oku',
          ),
          NavigationDestination(
            icon: Icon(Icons.history),
            label: 'Geçmiş',
          ),
        ],
      );
    } else if (!isActiveStaff) {
      body = _buildNoMerchantView();
      bottomNav = null;
    } else {
      final pages = <Widget>[
        MerchantRedeemQrScreen(
          key: ValueKey('qr-$activeId'),
          appState: widget.appState,
        ),
      ];
      final destinations = <NavigationDestination>[
        const NavigationDestination(
          icon: Icon(Icons.qr_code_2),
          label: 'QR Üret',
        ),
      ];

      if (role == 'OWNER' || role == 'FULL_STAFF') {
        pages.add(MerchantLoadScreen(
          key: ValueKey('load-$activeId'),
          appState: widget.appState,
        ));
        destinations.add(const NavigationDestination(
          icon: Icon(Icons.add_box_outlined),
          label: 'Yükle',
        ));
      }
      if (role == 'OWNER') {
        pages.add(MerchantProductsScreen(
          key: ValueKey('products-$activeId'),
          appState: widget.appState,
        ));
        destinations.add(const NavigationDestination(
          icon: Icon(Icons.inventory_outlined),
          label: 'Ürünler',
        ));
        pages.add(MerchantStaffScreen(
          key: ValueKey('staff-$activeId'),
          appState: widget.appState,
        ));
        destinations.add(const NavigationDestination(
          icon: Icon(Icons.admin_panel_settings_outlined),
          label: 'Yetkiler',
        ));
      }
      if (role == 'OWNER' || role == 'FULL_STAFF') {
        pages.add(MerchantAuditScreen(
          key: ValueKey('audit-$activeId'),
          appState: widget.appState,
        ));
        destinations.add(const NavigationDestination(
          icon: Icon(Icons.history),
          label: 'Geçmiş',
        ));
      }

      final safeIdx = _merchantIndex >= pages.length ? 0 : _merchantIndex;
      body = pages[safeIdx];
      bottomNav = destinations.length >= 2
          ? NavigationBar(
              selectedIndex: safeIdx,
              onDestinationSelected: (idx) => setState(() => _merchantIndex = idx),
              destinations: destinations,
            )
          : null;
    }

    final titleText = isMerchantMode && active != null
        ? '${active['merchant_name']}'
        : 'QR Hak Takip';

    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Image.asset('assets/images/cafe_logo.png', width: 28, height: 28),
            ),
            const SizedBox(width: 8),
            Flexible(
              child: Text(titleText, overflow: TextOverflow.ellipsis),
            ),
          ],
        ),
        actions: [
          if (isMerchantMode) ...[
            IconButton(
              tooltip: 'Dükkan Seç / Oluştur',
              icon: const Icon(Icons.storefront),
              onPressed: _showMerchantSwitcherDialog,
            ),
            IconButton(
              tooltip: 'Yetkileri Yenile',
              icon: const Icon(Icons.refresh),
              onPressed: _refreshMemberships,
            ),
          ],
          IconButton(
            tooltip: 'Cihaz Kimliği',
            icon: const Icon(Icons.smartphone),
            onPressed: _showDeviceInfo,
          ),
          IconButton(
            tooltip: 'Tema: ${AppTheme.themeModeLabel(widget.appState.themeMode)}',
            icon: Icon(
              widget.appState.themeMode == ThemeMode.dark
                  ? Icons.dark_mode
                  : widget.appState.themeMode == ThemeMode.light
                      ? Icons.light_mode
                      : Icons.brightness_auto,
            ),
            onPressed: widget.appState.cycleThemeMode,
          ),
          IconButton(
            tooltip: 'Çıkış',
            icon: const Icon(Icons.logout),
            onPressed: widget.appState.logout,
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 6, 16, 6),
            child: SizedBox(
              width: double.infinity,
              child: SegmentedButton<String>(
                segments: const [
                  ButtonSegment(
                    value: 'customer',
                    icon: Icon(Icons.person_outline, size: 18),
                    label: Text('Müşteri'),
                  ),
                  ButtonSegment(
                    value: 'merchant',
                    icon: Icon(Icons.store_outlined, size: 18),
                    label: Text('Dükkan'),
                  ),
                ],
                selected: {_mode},
                onSelectionChanged: (s) => setState(() => _mode = s.first),
              ),
            ),
          ),
          Expanded(child: body),
        ],
      ),
      bottomNavigationBar: bottomNav,
    );
  }
}
