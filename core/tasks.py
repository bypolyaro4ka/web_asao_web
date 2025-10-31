from celery import shared_task


@shared_task(name='core.check_ai')
def check_ai_task(ofd_payload: dict):
    from core.receipts.ai_validation.ai_receipt_validation import check_ai
    return check_ai(ofd_payload)


@shared_task(name='core.check_ofd_qr')
def check_ofd_qr_task(path: str):
    from core.receipts.ofd_validation.ofd_receipt_validation_qr import check_ofd_qr
    return check_ofd_qr(path)
