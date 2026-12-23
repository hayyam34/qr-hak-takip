import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

class DeviceService {
  static const _deviceKey = 'qht_device_id';
  static const _uuid = Uuid();

  Future<String> getOrCreateDeviceId() async {
    final prefs = await SharedPreferences.getInstance();
    var id = prefs.getString(_deviceKey);
    if (id == null || id.isEmpty) {
      id = 'android-${_uuid.v4().substring(0, 12)}';
      await prefs.setString(_deviceKey, id);
    }
    return id;
  }
}
