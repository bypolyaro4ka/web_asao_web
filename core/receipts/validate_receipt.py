from django.conf import settings

from core.tasks import check_ai_task, check_ofd_qr_task
from core.receipts.ofd_utils import extract_ofd_metadata

def _extract_total_from_ofd(ofd_payload):
    if not isinstance(ofd_payload, dict):
        return 0.0
    data = ofd_payload.get('data')
    if isinstance(data, dict):
        json_data = data.get('json')
        if isinstance(json_data, dict):
            total = json_data.get('totalSum')
            if total is None and isinstance(json_data.get('document'), dict):
                document = json_data['document']
                total = document.get('totalSum')
                if total is None and isinstance(document.get('receipt'), dict):
                    total = document['receipt'].get('totalSum')
            if total is None and isinstance(json_data.get('receipt'), dict):
                total = json_data['receipt'].get('totalSum')
            if total is None and isinstance(json_data.get('ticket'), dict):
                total = json_data['ticket'].get('totalSum')
            if total is None and isinstance(json_data.get('content'), dict):
                total = json_data['content'].get('totalSum')
            if total is not None:
                return _normalize_amount(total)
        if data.get('totalSum') is not None:
            return _normalize_amount(data.get('totalSum'))
    if ofd_payload.get('totalSum') is not None:
        return _normalize_amount(ofd_payload.get('totalSum'))
    return 0.0


def _normalize_amount(value):
    if value is None:
        return 0.0
    if isinstance(value, str):
        try:
            cleaned = value.replace(',', '.').strip()
            amount = float(cleaned)
        except ValueError:
            digits = ''.join(ch for ch in cleaned if ch.isdigit())
            if digits:
                return float(digits) / 100
            return 0.0
        if '.' not in cleaned:
            amount = amount / 100
        return amount
    if isinstance(value, (int, float)):
        amount = float(value)
        if isinstance(value, int):
            amount = amount / 100
        return amount
    return 0.0


def validate_receipt(path):
    ofd_result = check_ofd_qr_task.apply_async(args=(path,))
    ofd_res = ofd_result.get(propagate=False)
    if isinstance(ofd_res, Exception):
        ofd_ok, ofd_msg, ofd_payload = False, '', None
    else:
        ofd_ok, ofd_msg, ofd_payload = ofd_res

    if ofd_ok:
        ai_result = check_ai_task.apply_async(args=(ofd_payload,))
        ai_res = ai_result.get(propagate=False)
        if isinstance(ai_res, Exception):
            ai_ok, _ = False, ''
        else:
            ai_ok, _ = ai_res
    else:
        ai_ok = False

    if not ofd_ok:
        status = 'ofd_error'
        qr_error = ofd_msg == 'Не удалось распознать QR-код'
    elif not ai_ok:
        status = 'ai_error'
        qr_error = False
    else:
        status = 'accepted'
        qr_error = False
    status_text, text = settings.STATUS_MESSAGES.get(
        status, ('Статус неизвестен', '')
    )
    if qr_error:
        text = 'Не удалось распознать QR-код'
    amount_value = _extract_total_from_ofd(ofd_payload) if ofd_ok else 0.0
    metadata = extract_ofd_metadata(ofd_payload) if ofd_ok else {
        'fiscal_drive_number': '',
        'fiscal_document_number': '',
        'fiscal_sign': '',
        'ofd_datetime': '',
        'signature': '',
    }
    return status, status_text, text, qr_error, amount_value, metadata
