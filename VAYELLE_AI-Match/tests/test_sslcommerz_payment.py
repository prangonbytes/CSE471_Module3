"""
VAYELLE — Locally Mocked Unit Tests for SSLCommerz Sandbox Payment Integration.

NOTE: Every test in this module uses `mongomock` and `unittest.mock.patch` to
isolate backend validation, IPN, callback, and initiation logic without calling
the live SSLCommerz network API. Live SSLCommerz Sandbox tests are executed
separately against `sandbox.sslcommerz.com`.
"""

import hashlib
import os
import unittest
from unittest.mock import MagicMock, patch

import mongomock
from bson import ObjectId

from app import create_app, sandbox_gateway
import app.db as app_db


def _mock_response(status_code=200, json_data=None, json_error=False):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.raise_for_status = MagicMock()
    if status_code >= 400:
        resp.raise_for_status.side_effect = sandbox_gateway.requests.HTTPError(f'HTTP {status_code}')
    if json_error:
        resp.json.side_effect = ValueError('Not JSON')
    else:
        resp.json.return_value = json_data
    return resp


def _sign_ipn(fields, store_passwd):
    payload = {k: str(v).strip() for k, v in fields.items()}
    verify_key = ','.join(payload.keys())
    payload['store_passwd'] = hashlib.md5(store_passwd.encode('utf-8')).hexdigest()
    hash_string = '&'.join(f'{k}={payload[k]}' for k in sorted(payload))
    return hashlib.md5(hash_string.encode('utf-8')).hexdigest(), verify_key


class TestSSLCommerzPaymentMocked(unittest.TestCase):
    """Locally mocked unit tests for SSLCommerz Sandbox checkout, callbacks, and IPN."""

    def setUp(self):
        self.app = create_app()
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client['vayelle_db']
        self.orig_client = app_db._client
        self.orig_db = app_db._db
        self.orig_check = app_db.check_db_connection

        app_db._client = self.mock_client
        app_db._db = self.mock_db
        app_db.check_db_connection = lambda: (True, 'Mock DB connected')

        self.shoe_id = str(ObjectId())
        self.mock_db['shoes'].insert_one({
            '_id': ObjectId(self.shoe_id),
            'shoe_name': 'Urban Runner',
            'category': 'Sneakers',
            'gender': 'Unisex',
            'base_price': 2500.0,
            'is_customizable': True,
        })
        self.mock_db['materials'].insert_one({
            'slug': 'mesh',
            'name': 'Breathable Mesh',
            'extra_cost': 100.0,
            'is_active': True,
            'available': True,
        })
        self.mock_db['soles'].insert_one({
            'slug': 'flat',
            'name': 'Flat Classic Sole',
            'extra_cost': 0.0,
            'is_active': True,
            'available': True,
        })

    def tearDown(self):
        app_db._client = self.orig_client
        app_db._db = self.orig_db
        app_db.check_db_connection = self.orig_check

    def _seed_pending_order(self, tran_id='VAYELLE-TEST000001', amount=2650.0, size_eu=42, token='tok123'):
        self.mock_db['orders'].insert_one({
            '_id': tran_id,
            'order_id': tran_id,
            'tran_id': tran_id,
            'user_id': 'guest',
            'customer_id': 'guest',
            'name': 'Test Buyer',
            'email': 'buyer@example.com',
            'phone': '01700000000',
            'address': 'House 10, Road 5, Dhanmondi',
            'ship_postcode': '1207',
            'city': 'Dhaka',
            'shoe_name': 'Urban Runner',
            'delivery': 'Express',
            'amount': amount,
            'currency': 'BDT',
            'size_eu': size_eu,
            'quantity': 1,
            'payment_method': 'SSLCommerz Sandbox',
            'payment_environment': 'sandbox',
            'status': 'PENDING',
            'payment_status': 'PENDING',
            'order_status': 'PENDING',
            'callback_token': token,
        })
        return tran_id, token

    def test_01_invalid_transaction_id_rejected(self):
        """Unknown tran_id on /payment/success and /payment/ipn returns 400 and inserts nothing."""
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}):
            res_succ = self.client.post('/payment/success', data={'tran_id': 'VAYELLE-UNKNOWN', 'val_id': 'VAL123'})
            res_ipn = self.client.post('/payment/ipn', data={'tran_id': 'VAYELLE-UNKNOWN', 'val_id': 'VAL123', 'status': 'VALID'})
        self.assertEqual(res_succ.status_code, 400)
        self.assertEqual(res_ipn.status_code, 400)
        self.assertEqual(self.mock_db['orders'].count_documents({}), 0)

    def test_02_incorrect_amount_rejected(self):
        """Validation API returning mismatched amount is rejected; order stays PENDING."""
        tran_id, _ = self._seed_pending_order(amount=2650.0)
        bad_val = {
            'APIConnect': 'DONE',
            'status': 'VALIDATED',
            'tran_id': tran_id,
            'val_id': 'VAL_AMT_BAD',
            'amount': '100.00',
            'currency': 'BDT',
            'currency_type': 'BDT',
            'risk_level': '0',
        }
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}), \
             patch('app.sandbox_gateway.requests.get', return_value=_mock_response(200, bad_val)):
            res = self.client.post('/payment/success', data={'tran_id': tran_id, 'val_id': 'VAL_AMT_BAD'})
        self.assertEqual(res.status_code, 400)
        order = self.mock_db['orders'].find_one({'_id': tran_id})
        self.assertEqual(order['status'], 'PENDING')
        self.assertEqual(order['order_status'], 'PENDING')

    def test_03_incorrect_currency_rejected(self):
        """Validation API returning non-BDT currency is rejected; order stays PENDING."""
        tran_id, _ = self._seed_pending_order(amount=2650.0)
        bad_curr = {
            'APIConnect': 'DONE',
            'status': 'VALIDATED',
            'tran_id': tran_id,
            'val_id': 'VAL_CURR_BAD',
            'amount': '2650.00',
            'currency': 'USD',
            'currency_type': 'USD',
            'risk_level': '0',
        }
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}), \
             patch('app.sandbox_gateway.requests.get', return_value=_mock_response(200, bad_curr)):
            res = self.client.post('/payment/success', data={'tran_id': tran_id, 'val_id': 'VAL_CURR_BAD'})
        self.assertEqual(res.status_code, 400)
        order = self.mock_db['orders'].find_one({'_id': tran_id})
        self.assertEqual(order['status'], 'PENDING')

    def test_04_missing_validation_info_rejected(self):
        """Missing val_id or manually forged status query param is rejected."""
        tran_id, _ = self._seed_pending_order()
        res_no_val = self.client.get(f'/payment/success?tran_id={tran_id}&status=VALID')
        self.assertEqual(res_no_val.status_code, 400)
        res_ipn_no_val = self.client.post('/payment/ipn', data={'tran_id': tran_id, 'status': 'VALID'})
        self.assertEqual(res_ipn_no_val.status_code, 400)
        self.assertEqual(self.mock_db['orders'].find_one({'_id': tran_id})['status'], 'PENDING')

    def test_05_invalid_validation_responses_rejected(self):
        """Invalid gateway status, non-JSON, APIConnect!=DONE, mismatched tran_id/val_id, or risk_level=1 fail."""
        tran_id, _ = self._seed_pending_order(amount=2500.0)
        cases = [
            _mock_response(200, {'APIConnect': 'DONE', 'status': 'FAILED', 'tran_id': tran_id, 'val_id': 'V1', 'amount': '2500.00', 'currency': 'BDT'}),
            _mock_response(200, {'APIConnect': 'INVALID_REQUEST', 'status': 'VALID', 'tran_id': tran_id, 'val_id': 'V1', 'amount': '2500.00', 'currency': 'BDT'}),
            _mock_response(200, {'APIConnect': 'DONE', 'status': 'VALID', 'tran_id': 'OTHER-ID', 'val_id': 'V1', 'amount': '2500.00', 'currency': 'BDT'}),
            _mock_response(200, {'APIConnect': 'DONE', 'status': 'VALID', 'tran_id': tran_id, 'val_id': 'OTHER-VAL', 'amount': '2500.00', 'currency': 'BDT'}),
            _mock_response(200, {'APIConnect': 'DONE', 'status': 'VALID', 'tran_id': tran_id, 'val_id': 'V1', 'amount': '2500.00', 'currency': 'BDT', 'risk_level': '1'}),
            _mock_response(200, json_error=True),
        ]
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}):
            for mock_resp in cases:
                with patch('app.sandbox_gateway.requests.get', return_value=mock_resp):
                    res = self.client.post('/payment/success', data={'tran_id': tran_id, 'val_id': 'V1'})
                self.assertEqual(res.status_code, 400)
                self.assertEqual(self.mock_db['orders'].find_one({'_id': tran_id})['status'], 'PENDING')

    def test_06_duplicate_success_callback_idempotent(self):
        """Duplicate POST /payment/success callbacks confirm once and redirect via PRG cleanly."""
        tran_id, token = self._seed_pending_order(amount=2650.0)
        valid_payload = {
            'APIConnect': 'DONE',
            'status': 'VALIDATED',
            'tran_id': tran_id,
            'val_id': 'VAL_OK_1',
            'amount': '2650.00',
            'currency': 'BDT',
            'currency_type': 'BDT',
            'card_type': 'BKASH-BKash',
            'bank_tran_id': 'BANK123',
            'risk_level': '0',
        }
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}), \
             patch('app.sandbox_gateway.requests.get', return_value=_mock_response(200, valid_payload)):
            res1 = self.client.post('/payment/success', data={'tran_id': tran_id, 'val_id': 'VAL_OK_1'})
            res2 = self.client.post('/payment/success', data={'tran_id': tran_id, 'val_id': 'VAL_OK_1'})

        self.assertEqual(res1.status_code, 303)
        self.assertIn(f'tran_id={tran_id}', res1.headers['Location'])
        self.assertIn(f'token={token}', res1.headers['Location'])
        self.assertEqual(res2.status_code, 303)
        self.assertEqual(self.mock_db['orders'].count_documents({'tran_id': tran_id}), 1)
        order = self.mock_db['orders'].find_one({'_id': tran_id})
        self.assertEqual(order['status'], 'PAID')
        self.assertEqual(order['payment_status'], 'PAID')
        self.assertEqual(order['order_status'], 'CONFIRMED')
        self.assertEqual(order['bank_tran_id'], 'BANK123')

        receipt_res = self.client.get(res1.headers['Location'])
        self.assertEqual(receipt_res.status_code, 200)
        self.assertIn(b'Payment Successful', receipt_res.data)
        self.assertIn(b'CONFIRMED', receipt_res.data)

    def test_07_duplicate_ipn_notification_idempotent(self):
        """IPN updates PENDING order even without browser return and ignores duplicate IPNs."""
        tran_id, _ = self._seed_pending_order(amount=2650.0)
        valid_payload = {
            'APIConnect': 'DONE',
            'status': 'VALID',
            'tran_id': tran_id,
            'val_id': 'VAL_IPN_1',
            'amount': '2650.00',
            'currency': 'BDT',
            'currency_type': 'BDT',
            'card_type': 'VISA-Dutch Bangla',
            'bank_tran_id': 'BANK_IPN_1',
            'risk_level': '0',
        }
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}), \
             patch('app.sandbox_gateway.requests.get', return_value=_mock_response(200, valid_payload)):
            r1 = self.client.post('/payment/ipn', data={'tran_id': tran_id, 'val_id': 'VAL_IPN_1', 'status': 'VALID'})
            first_validated_at = self.mock_db['orders'].find_one({'_id': tran_id})['validated_at']
            r2 = self.client.post('/payment/ipn', data={'tran_id': tran_id, 'val_id': 'VAL_IPN_1', 'status': 'VALID'})
            second_validated_at = self.mock_db['orders'].find_one({'_id': tran_id})['validated_at']

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r1.get_json()['order_status'], 'CONFIRMED')
        self.assertEqual(self.mock_db['orders'].count_documents({'tran_id': tran_id}), 1)
        self.assertEqual(first_validated_at, second_validated_at)

    def test_08_fail_or_cancel_after_paid_never_overwrites(self):
        """A fail/cancel callback or IPN arriving after verified PAID never downgrades the order."""
        tran_id, token = self._seed_pending_order(amount=2650.0)
        self.mock_db['orders'].update_one(
            {'_id': tran_id},
            {'$set': {'status': 'PAID', 'payment_status': 'PAID', 'order_status': 'CONFIRMED', 'val_id': 'VAL_PAID'}}
        )
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}):
            res_fail = self.client.post(f'/payment/fail?token={token}', data={'tran_id': tran_id, 'error': 'Late fail'})
            res_cancel = self.client.post(f'/payment/cancel?token={token}', data={'tran_id': tran_id})
            res_ipn_fail = self.client.post('/payment/ipn', data={'tran_id': tran_id, 'status': 'FAILED'})

        self.assertEqual(res_fail.status_code, 303)
        self.assertIn('/payment/success', res_fail.headers['Location'])
        self.assertEqual(res_cancel.status_code, 303)
        self.assertIn('/payment/success', res_cancel.headers['Location'])
        self.assertEqual(res_ipn_fail.status_code, 200)
        self.assertEqual(res_ipn_fail.get_json()['status'], 'ALREADY_PAID')

        order = self.mock_db['orders'].find_one({'_id': tran_id})
        self.assertEqual(order['status'], 'PAID')
        self.assertEqual(order['payment_status'], 'PAID')
        self.assertEqual(order['order_status'], 'CONFIRMED')

    def test_09_initiation_api_failure_marks_init_failed(self):
        """Gateway rejection or non-sandbox GatewayPageURL returns 502 and marks order UNCONFIRMED."""
        rejected = _mock_response(200, {'status': 'FAILED', 'failedreason': 'Store disabled'})
        prod_redirect = _mock_response(200, {
            'status': 'SUCCESS',
            'GatewayPageURL': 'https://securepay.sslcommerz.com/gwprocess/fake',
        })
        form = {
            'cus_name': 'Buyer',
            'cus_email': 'buyer@example.com',
            'cus_phone': '01700000000',
            'cus_address': 'House 1 Road 2',
            'ship_postcode': '1207',
            'shoe_name': 'Urban Runner',
            'size_eu': '42',
            'delivery_type': 'Standard',
        }
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}):
            with patch('app.sandbox_gateway.requests.post', return_value=rejected):
                r1 = self.client.post('/payment/initiate', data=form)
            with patch('app.sandbox_gateway.requests.post', return_value=prod_redirect):
                r2 = self.client.post('/payment/initiate', data=form)

        self.assertEqual(r1.status_code, 502)
        self.assertEqual(r2.status_code, 502)
        orders = list(self.mock_db['orders'].find())
        self.assertEqual(len(orders), 2)
        for doc in orders:
            self.assertEqual(doc['status'], 'INIT_FAILED')
            self.assertEqual(doc['payment_status'], 'INIT_FAILED')
            self.assertEqual(doc['order_status'], 'UNCONFIRMED')

    def test_10_missing_env_credentials_returns_503_without_leaking(self):
        """Missing SSLCommerz env credentials fail gracefully with 503 and expose no secrets."""
        form = {
            'cus_name': 'Buyer',
            'cus_email': 'buyer@example.com',
            'cus_phone': '01700000000',
            'cus_address': 'House 1 Road 2',
            'ship_postcode': '1207',
            'shoe_name': 'Urban Runner',
            'size_eu': '42',
        }
        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'secret_id_never_leak', 'SSLCOMMERZ_STORE_PASS': ''}):
            res = self.client.post('/payment/initiate', data=form)
        self.assertEqual(res.status_code, 503)
        self.assertIn(b'Sandbox setup required', res.data)
        self.assertNotIn(b'secret_id_never_leak', res.data)

    def test_11_authoritative_pricing_ignores_tampered_amount_and_stores_sandbox_fields(self):
        """Server recomputes authoritative total from catalog + delivery, ignoring tampered form amount."""
        captured_payload = {}

        def fake_post(url, data=None, timeout=15, allow_redirects=False):
            captured_payload.update(data or {})
            return _mock_response(200, {
                'status': 'SUCCESS',
                'sessionkey': 'SESSKEY_ABC',
                'GatewayPageURL': 'https://sandbox.sslcommerz.com/EasyCheckOut/test123',
            })

        with self.client.session_transaction() as sess:
            sess['user_id'] = 'cust-101'
            sess['vayelle_cart_item'] = {
                'shoe_id': self.shoe_id,
                'shoe_name': 'Urban Runner',
                'base_price': 1.0,  # tampered session price must be overridden
                'material': 'mesh',
                'sole': 'flat',
                'deco_count': 1,
                'quantity': 1,
                'shoe_size_eu': 43,
            }

        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}), \
             patch('app.sandbox_gateway.requests.post', side_effect=fake_post):
            res = self.client.post('/payment/initiate', data={
                'cus_name': 'Buyer',
                'cus_email': 'buyer@example.com',
                'cus_phone': '01700000000',
                'cus_address': 'House 1 Road 2',
                'ship_postcode': '1207',
                'shoe_name': 'Urban Runner',
                'size_eu': '43',
                'delivery_type': 'Express',
                'total_amount': '1.00',  # tampered JS price
            })

        self.assertEqual(res.status_code, 303)
        self.assertEqual(res.headers['Location'], 'https://sandbox.sslcommerz.com/EasyCheckOut/test123')
        # Urban Runner (2500) + mesh (100) + flat (0) + 1 deco (150) + Express (150) = 2900.00
        self.assertEqual(captured_payload['total_amount'], '2900.00')
        self.assertEqual(captured_payload['currency'], 'BDT')

        order = self.mock_db['orders'].find_one({'tran_id': captured_payload['tran_id']})
        self.assertEqual(order['amount'], 2900.0)
        self.assertEqual(order['size_eu'], 43)
        self.assertEqual(order['currency'], 'BDT')
        self.assertEqual(order['customer_id'], 'cust-101')
        self.assertEqual(order['payment_environment'], 'sandbox')
        self.assertEqual(order['sessionkey'], 'SESSKEY_ABC')
        self.assertEqual(order['status'], 'PENDING')
        self.assertEqual(order['order_status'], 'PENDING')

    def test_12_fail_cancel_callbacks_and_signed_ipn(self):
        """Fail/cancel callbacks and signed failed/cancelled IPNs keep orders UNCONFIRMED."""
        t1, tok1 = self._seed_pending_order(tran_id='VAYELLE-FAIL001', token='tok_fail')
        t2, tok2 = self._seed_pending_order(tran_id='VAYELLE-CANC001', token='tok_canc')
        t3, _ = self._seed_pending_order(tran_id='VAYELLE-IPNFAIL', token='tok_ipn')

        with patch.dict('os.environ', {'SSLCOMMERZ_STORE_ID': 'mock_store', 'SSLCOMMERZ_STORE_PASS': 'mock_pass'}):
            r_fail = self.client.post(f'/payment/fail?token={tok1}', data={'tran_id': t1, 'error': 'Insufficient balance'})
            self.assertEqual(r_fail.status_code, 303)
            r_fail_get = self.client.get(r_fail.headers['Location'])
            self.assertEqual(r_fail_get.status_code, 200)
            self.assertIn(b'Payment Failed', r_fail_get.data)
            self.assertIn(b'Insufficient balance', r_fail_get.data)

            r_canc = self.client.post(f'/payment/cancel?token={tok2}', data={'tran_id': t2})
            self.assertEqual(r_canc.status_code, 303)
            r_canc_get = self.client.get(r_canc.headers['Location'])
            self.assertEqual(r_canc_get.status_code, 200)
            self.assertIn(b'Payment Cancelled', r_canc_get.data)

            # Unsigned FAILED IPN must be rejected
            r_bad_ipn = self.client.post('/payment/ipn', data={'tran_id': t3, 'status': 'FAILED'})
            self.assertEqual(r_bad_ipn.status_code, 400)
            self.assertEqual(self.mock_db['orders'].find_one({'_id': t3})['status'], 'PENDING')

            # Properly signed FAILED IPN updates order to FAILED / UNCONFIRMED
            fields = {'tran_id': t3, 'status': 'FAILED', 'amount': '2650.00', 'currency': 'BDT'}
            verify_sign, verify_key = _sign_ipn(fields, 'mock_pass')
            r_good_ipn = self.client.post('/payment/ipn', data=dict(fields, verify_sign=verify_sign, verify_key=verify_key))
            self.assertEqual(r_good_ipn.status_code, 200)

        o1 = self.mock_db['orders'].find_one({'_id': t1})
        o2 = self.mock_db['orders'].find_one({'_id': t2})
        o3 = self.mock_db['orders'].find_one({'_id': t3})
        self.assertEqual((o1['status'], o1['order_status']), ('FAILED', 'UNCONFIRMED'))
        self.assertEqual((o2['status'], o2['order_status']), ('CANCELLED', 'UNCONFIRMED'))
        self.assertEqual((o3['status'], o3['order_status']), ('FAILED', 'UNCONFIRMED'))


if __name__ == '__main__':
    unittest.main()
