import os
import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.utils.text import get_valid_filename

from core.jira.add_attachment import add_attachment
from core.models import Receipt


def save_receipts_to_report(report, receipts_list, user):
    if not receipts_list:
        return

    media_root = Path(settings.MEDIA_ROOT)
    user_dir = media_root / f'{user.last_name}_{user.first_name}'
    accepted_dir = user_dir / 'Принятые'
    ai_error_dir = user_dir / 'Ошибка ИИ'
    ofd_error_dir = user_dir / 'Ошибка ОФД'
    for directory in (accepted_dir, ai_error_dir, ofd_error_dir):
        directory.mkdir(parents=True, exist_ok=True)

    for r in receipts_list:
        if r['status'] == 'accepted':
            dest_dir = accepted_dir
            db_status = 'accepted'
        elif r['status'] == 'ai_error':
            dest_dir = ai_error_dir
            db_status = 'ai_error'
        else:
            dest_dir = ofd_error_dir
            db_status = 'ofd_error'

        stored_name = r.get('stored_name')
        raw_path = r.get('path')
        if not stored_name and raw_path:
            stored_name = Path(raw_path).name
        if not stored_name and r.get('name'):
            stored_name = get_valid_filename(os.path.basename(r['name']))
        if not stored_name:
            fallback = r.get('hash') or uuid.uuid4().hex
            stored_name = f"{fallback}.receipt"
        dest_path = dest_dir / stored_name
        try:
            os.replace(r['path'], dest_path)
        except FileNotFoundError:
            continue

        if report:
            add_attachment(report.key, str(dest_path))

        try:
            rel_media_path = dest_path.relative_to(media_root).as_posix()
        except ValueError:
            continue
        if report:
            Receipt.objects.create(
                report=report,
                file=rel_media_path,
                file_hash=r['hash'],
                status=db_status,
                amount=Decimal(str(r.get('amount', 0))),
                qr_error=r.get('qr_error', False),
                comment=r.get('comment', ''),
                fiscal_drive_number=r.get('fiscal_drive_number', '') or '',
                fiscal_document_number=r.get('fiscal_document_number', '') or '',
                fiscal_sign=r.get('fiscal_sign', '') or '',
                ofd_datetime=r.get('ofd_datetime', '') or '',
            )
