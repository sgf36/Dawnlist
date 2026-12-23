import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:in_app_purchase/in_app_purchase.dart';

/// Play Billing product. Created in Play Console after the app exists.
const kSubscriptionId = 'dawnlist_monthly';

class Billing extends ChangeNotifier {
  Billing();

  final InAppPurchase _iap = InAppPurchase.instance;
  StreamSubscription<List<PurchaseDetails>>? _sub;
  bool available = false;
  bool entitled = kDebugMode;
  ProductDetails? product;
  String error = '';

  Future<void> start() async {
    available = await _iap.isAvailable();
    if (!available) {
      // Emulator / sideload: keep sample mode usable.
      if (kDebugMode) entitled = true;
      notifyListeners();
      return;
    }
    _sub = _iap.purchaseStream.listen(_onPurchases, onDone: () => _sub?.cancel());
    final response = await _iap.queryProductDetails({kSubscriptionId});
    if (response.productDetails.isNotEmpty) {
      product = response.productDetails.first;
    }
    await _iap.restorePurchases();
    notifyListeners();
  }

  Future<void> buy() async {
    final p = product;
    if (p == null) {
      error = 'The subscription is not yet available on this tablet.';
      notifyListeners();
      return;
    }
    error = '';
    final param = PurchaseParam(productDetails: p);
    await _iap.buyNonConsumable(purchaseParam: param);
  }

  Future<void> restore() async {
    if (!available) return;
    await _iap.restorePurchases();
  }

  void _onPurchases(List<PurchaseDetails> purchases) {
    for (final p in purchases) {
      if (p.status == PurchaseStatus.purchased ||
          p.status == PurchaseStatus.restored) {
        entitled = true;
        if (p.pendingCompletePurchase) {
          _iap.completePurchase(p);
        }
      } else if (p.status == PurchaseStatus.error) {
        error = p.error?.message ?? 'Purchase failed.';
      }
    }
    notifyListeners();
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }
}
