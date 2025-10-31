import os

from django.conf import settings
from core.models import Receipt
from core.receipts.save_temp_file import save_temp_file
from core.receipts.validate_receipt import validate_receipt


def process_receipt(
        uploaded_file,
        temp_dir,
        user,
        issue_key,
        report_id,
        existing_hashes,
        session_hashes,
        existing_signatures,
        session_signatures,
):
    file_hash, temp_path, stored_name = save_temp_file(uploaded_file, temp_dir)
    if file_hash in existing_hashes or file_hash in session_hashes:
        try:
            os.remove(temp_path)
        except FileNotFoundError:
            pass
        return None, 0.0, f'Файл {uploaded_file.name} уже был загружен'
    (
        status,
        status_text,
        text,
        qr_error,
        amount_value,
        metadata,
    ) = validate_receipt(temp_path)
    signature = metadata.get('signature') or ''
    if signature:
        if signature in existing_signatures or signature in session_signatures:
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
            return None, 0.0, 'Чек с такими данными уже добавлен в отчёт'
        duplicates_qs = Receipt.objects.filter(
            fiscal_drive_number=metadata.get('fiscal_drive_number', ''),
            fiscal_document_number=metadata.get('fiscal_document_number', ''),
            fiscal_sign=metadata.get('fiscal_sign', ''),
        ).exclude(report_id=report_id)
        duplicates_qs = duplicates_qs.exclude(fiscal_drive_number='')
        duplicates_qs = duplicates_qs.exclude(fiscal_document_number='')
        duplicates_qs = duplicates_qs.exclude(fiscal_sign='')
        if duplicates_qs.exists():
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
            return None, 0.0, 'Чек с такими данными уже загружен в другой отчёт'
    display_name = os.path.basename(uploaded_file.name)
    receipt = {
        'name': display_name,
        'stored_name': stored_name,
        'path': temp_path,
        'hash': file_hash,
        'status': status,
        'status_text': status_text,
        'text': text,
        'url': settings.MEDIA_URL + f'temp/{user.id}_{issue_key}/{stored_name}',
        'amount': float(amount_value),
        'qr_error': qr_error,
        'comment': '',
        'fiscal_drive_number': metadata.get('fiscal_drive_number', ''),
        'fiscal_document_number': metadata.get('fiscal_document_number', ''),
        'fiscal_sign': metadata.get('fiscal_sign', ''),
        'ofd_datetime': metadata.get('ofd_datetime', ''),
        'ofd_signature': signature,
    }
    return receipt, amount_value, ''
