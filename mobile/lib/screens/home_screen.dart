import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../state/app_state.dart';
import '../theme/app_theme.dart';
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
  int _index = 0;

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

  @override
  Widget build(BuildContext context) {
    final active = widget.appState.activeMembership;
    final isActiveStaff = active != null && active['status'] == 'ACTIVE';
    final role = isActiveStaff ? (active['role'] as String?) : null;

    final pages = <Widget>[
      CustomerWalletScreen(appState: widget.appState),
      CustomerQrScanScreen(appState: widget.appState),
    ];
    final destinations = <NavigationDestination>[
      const NavigationDestination(icon: Icon(Icons.account_balance_wallet_outlined), label: 'Haklarım'),
      const NavigationDestination(icon: Icon(Icons.qr_code_scanner), label: 'QR Oku'),
    ];

    if (isActiveStaff) {
      pages.add(MerchantRedeemQrScreen(appState: widget.appState));
      destinations.add(const NavigationDestination(icon: Icon(Icons.qr_code_2), label: 'QR Üret'));

      if (role == 'OWNER' || role == 'FULL_STAFF') {
        pages.add(MerchantLoadScreen(appState: widget.appState));
        destinations.add(const NavigationDestination(icon: Icon(Icons.add_box_outlined), label: 'Yükle'));

        pages.add(MerchantAuditScreen(appState: widget.appState));
        destinations.add(const NavigationDestination(icon: Icon(Icons.receipt_long_outlined), label: 'Günlük'));
      }
      if (role == 'OWNER') {
        pages.add(MerchantProductsScreen(appState: widget.appState));
        destinations.add(const NavigationDestination(icon: Icon(Icons.inventory_outlined), label: 'Ürünler'));

        pages.add(MerchantStaffScreen(appState: widget.appState));
        destinations.add(const NavigationDestination(icon: Icon(Icons.admin_panel_settings_outlined), label: 'Yetkiler'));
      }
    }

    final safeIndex = _index >= pages.length ? 0 : _index;

    return Scaffold(
      appBar: AppBar(
        title: Text(active != null ? '${active['merchant_name']}' : 'QR Hak Takip'),
        actions: [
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
      body: pages[safeIndex],
      bottomNavigationBar: NavigationBar(
        selectedIndex: safeIndex,
        onDestinationSelected: (idx) => setState(() => _index = idx),
        destinations: destinations,
      ),
    );
  }
}
