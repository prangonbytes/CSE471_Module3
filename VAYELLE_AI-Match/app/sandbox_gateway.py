"""SSLCommerz hosted sandbox integration."""
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
import os
from urllib.parse import urlsplit
import requests

HOST = 'sandbox.sslcommerz.com'
SESSION_API_URL = f'https://{HOST}/gwprocess/v4/api.php'
VALIDATION_API_URL = f'https://{HOST}/validator/api/validationserverAPI.php'
ALLOWED_GATEWAY_HOSTS = (HOST, 'sandbox-gw.sslcommerz.com')


class SessionError(ValueError):
    pass


class VerifiedPayment(str):
    """String-compatible verified payment label carrying SSLCommerz metadata."""

    def __new__(cls, card_type, details=None):
        instance = super().__new__(cls, card_type or 'Hosted payment')
        instance.details = dict(details or {})
        return instance


def get_credentials():
    """Load SSLCommerz sandbox credentials dynamically from environment variables."""
    return {
        'store_id': os.getenv('SSLCOMMERZ_STORE_ID', '').strip(),
        'store_passwd': os.getenv('SSLCOMMERZ_STORE_PASS', '').strip(),
    }


def start_session(payload):
    """Initiate an SSLCommerz Sandbox session and return gateway_url + sessionkey."""
    try:
        response = requests.post(
            SESSION_API_URL,
            data=payload,
            timeout=15,
            allow_redirects=False,
        )
    except requests.exceptions.SSLError:
        raise SessionError('TLS: could not verify the secure sandbox connection.')
    except requests.Timeout:
        raise SessionError('TIMEOUT: the sandbox did not respond in time.')
    except requests.ConnectionError:
        raise SessionError('NETWORK: this computer could not connect to the sandbox.')

    try:
        data = response.json()
    except ValueError:
        raise SessionError(f'HTTP {response.status_code}: the sandbox returned a non-JSON response.')

    if not isinstance(data, dict):
        raise SessionError('RESPONSE: unexpected sandbox response format.')

    if not response.ok or data.get('status') != 'SUCCESS':
        reason = str(data.get('failedreason') or data.get('error') or 'Session rejected without a reason')
        for key in ('store_passwd', 'store_id', 'cus_email', 'cus_phone', 'cus_add1'):
            value = payload.get(key)
            if value:
                reason = reason.replace(str(value), '[redacted]')
        raise SessionError(f'SANDBOX HTTP {response.status_code}: {reason[:220]}')

    url = data.get('GatewayPageURL')
    if not isinstance(url, str):
        raise SessionError('REDIRECT: sandbox response omitted the payment link.')

    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.netloc not in ALLOWED_GATEWAY_HOSTS:
        raise SessionError('REDIRECT: sandbox returned an unrecognized payment destination.')

    return {
        'gateway_url': url,
        'sessionkey': str(data.get('sessionkey') or '').strip(),
    }


def start(payload):
    """Initiate an SSLCommerz Sandbox session and return the hosted GatewayPageURL."""
    return start_session(payload)['gateway_url']


def verified_method(order, validation_id, credentials):
    """Validate a transaction server-side via SSLCommerz Sandbox Order Validation API."""
    val_id = str(validation_id or '').strip()
    if not val_id:
        raise ValueError('Missing validation ID')

    if not isinstance(order, dict) or not order.get('tran_id') or order.get('amount') is None:
        raise ValueError('Invalid order record')

    store_id = str((credentials or {}).get('store_id') or '').strip()
    store_passwd = str((credentials or {}).get('store_passwd') or '').strip()
    if not store_id or not store_passwd:
        raise ValueError('Missing sandbox credentials')

    response = requests.get(
        VALIDATION_API_URL,
        params={
            'store_id': store_id,
            'store_passwd': store_passwd,
            'val_id': val_id,
            'format': 'json',
        },
        timeout=15,
        allow_redirects=False,
    )
    response.raise_for_status()

    try:
        data = response.json()
    except ValueError as exc:
        raise ValueError('Invalid validation response') from exc

    if not isinstance(data, dict):
        raise ValueError('Invalid validation response')

    expected_currency = str(order.get('currency') or 'BDT').strip().upper()
    try:
        api_connect_ok = data.get('APIConnect') in (None, 'DONE')
        status_ok = data.get('status') in ('VALID', 'VALIDATED')
        tran_ok = str(data.get('tran_id') or '').strip() == str(order['tran_id']).strip()
        val_ok = str(data.get('val_id') or '').strip() == val_id
        currency_ok = str(data.get('currency') or '').strip().upper() == expected_currency
        currency_type = data.get('currency_type')
        currency_type_ok = (currency_type is None) or (str(currency_type).strip().upper() == expected_currency)
        resp_amount = Decimal(str(data['amount']))
        order_amount = Decimal(str(order['amount']))
        amount_ok = resp_amount > Decimal('0') and resp_amount == order_amount
        risk_ok = str(data.get('risk_level', '0')).strip() == '0'
        valid = (
            api_connect_ok
            and status_ok
            and tran_ok
            and val_ok
            and currency_ok
            and currency_type_ok
            and amount_ok
            and risk_ok
        )
    except (InvalidOperation, KeyError, TypeError):
        valid = False

    if not valid:
        raise ValueError('Payment details do not match')

    details = {
        'bank_tran_id': str(data.get('bank_tran_id') or '').strip(),
        'card_type': str(data.get('card_type') or '').strip(),
        'card_issuer': str(data.get('card_issuer') or '').strip(),
        'card_brand': str(data.get('card_brand') or '').strip(),
        'store_amount': str(data.get('store_amount') or '').strip(),
        'tran_date': str(data.get('tran_date') or '').strip(),
        'validated_on': str(data.get('validated_on') or '').strip(),
        'gateway_status': str(data.get('status') or '').strip(),
        'amount': str(data.get('amount') or '').strip(),
        'currency': expected_currency,
    }
    return VerifiedPayment(details['card_type'] or 'Hosted payment', details=details)


def verify_ipn_hash(post_data, store_passwd):
    """Verify SSLCommerz IPN verify_sign / verify_key MD5 signature."""
    if not post_data or not store_passwd:
        return False
    received_sign = str(post_data.get('verify_sign') or '').strip()
    verify_key_raw = str(post_data.get('verify_key') or '').strip()
    if not received_sign or not verify_key_raw:
        return False

    keys = [key.strip() for key in verify_key_raw.split(',') if key.strip()]
    if not keys:
        return False

    payload = {}
    for key in keys:
        payload[key] = str(post_data.get(key, '')).strip()
    payload['store_passwd'] = hashlib.md5(str(store_passwd).encode('utf-8')).hexdigest()

    hash_string = '&'.join(f'{key}={payload[key]}' for key in sorted(payload))
    calculated = hashlib.md5(hash_string.encode('utf-8')).hexdigest()
    return hmac.compare_digest(calculated.lower(), received_sign.lower())
