import os

from django.conf import settings

from core.receipts.ofd_utils import build_ofd_signature

def build_db_receipts(report, s='id'):
    items = []
    if not report:
        return items
    for rec in report.receipts.order_by('uploaded_at', '%s' % s):
        status_text, text = settings.STATUS_MESSAGES.get(
            rec.status, ('Статус неизвестен', '')
        )
        if getattr(rec, 'qr_error', False):
            text = 'Не удалось распознать QR-код'
        stored_name = os.path.basename(rec.file)
        items.append({
            'name': stored_name,
            'stored_name': stored_name,
            'path': os.path.join(settings.MEDIA_ROOT, rec.file),
            'hash': rec.file_hash,
            'status': rec.status,
            'status_text': status_text,
            'text': text,
            'url': settings.MEDIA_URL + rec.file,
            'amount': float(rec.amount),
            'qr_error': getattr(rec, 'qr_error', False),
            'comment': rec.comment or '',
            'fiscal_drive_number': getattr(rec, 'fiscal_drive_number', '') or '',
            'fiscal_document_number': getattr(rec, 'fiscal_document_number', '') or '',
            'fiscal_sign': getattr(rec, 'fiscal_sign', '') or '',
            'ofd_datetime': getattr(rec, 'ofd_datetime', '') or '',
            'ofd_signature': build_ofd_signature(
                getattr(rec, 'fiscal_drive_number', ''),
                getattr(rec, 'fiscal_document_number', ''),
                getattr(rec, 'fiscal_sign', ''),
            ),
        })
    return items
