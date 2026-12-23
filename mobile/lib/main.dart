import 'package:flutter/material.dart';
import 'screens/home_screen.dart';
import 'screens/login_screen.dart';
import 'state/app_state.dart';
import 'theme/app_theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final appState = AppState();
  runApp(QrHakTakipApp(appState: appState));
}

class QrHakTakipApp extends StatefulWidget {
  final AppState appState;

  const QrHakTakipApp({super.key, required this.appState});

  @override
  State<QrHakTakipApp> createState() => _QrHakTakipAppState();
}

class _QrHakTakipAppState extends State<QrHakTakipApp> {
  @override
  void initState() {
    super.initState();
    if (!widget.appState.initialized) {
      widget.appState.init();
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.appState,
      builder: (context, _) {
        return MaterialApp(
          title: 'QR Hak Takip',
          debugShowCheckedModeBanner: false,
          theme: AppTheme.light(),
          darkTheme: AppTheme.dark(),
          themeMode: widget.appState.themeMode,
          home: !widget.appState.initialized
              ? const Scaffold(body: Center(child: CircularProgressIndicator()))
              : widget.appState.isLoggedIn
                  ? HomeScreen(appState: widget.appState)
                  : LoginScreen(appState: widget.appState),
        );
      },
    );
  }
}
