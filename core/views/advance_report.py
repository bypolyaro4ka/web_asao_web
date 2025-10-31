from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from core.jira.add_attachment import add_attachment
from core.jira.update_data.update_issue_status import update_issue_status
from core.models import AdvanceReportIssue, JiraIssue, Receipt, ReportPdf
from core.pdf_utils import generate_advance_report_pdf
from core.receipts.build_db_receipts import build_db_receipts
from core.receipts.ofd_validation.ofd_receipt_validation_manual import (
    check_ofd_manual,
)
from core.receipts.process_receipt import process_receipt
from core.receipts.save_receipts_to_report import save_receipts_to_report
from core.receipts.update_report import update_report
from core.receipts.ofd_utils import build_ofd_signature, extract_ofd_metadata

ReceiptData = Dict[str, Any]
ReceiptList = List[ReceiptData]


@dataclass
class ReceiptState:
    existing: ReceiptList = field(default_factory=list)
    session: ReceiptList = field(default_factory=list)
    session_amount: Decimal = Decimal('0')

    def __post_init__(self) -> None:
        self.existing = list(self.existing or [])
        self.session = list(self.session or [])
        self.session_amount = self._to_decimal(self.session_amount)
        for receipt in self.existing:
            receipt['amount'] = self._to_decimal(receipt.get('amount'))
            receipt.setdefault('comment', '')
        for idx, receipt in enumerate(self.session):
            receipt['idx'] = idx
            receipt['amount'] = self._to_decimal(receipt.get('amount'))
            receipt.setdefault('comment', '')

    @property
    def combined(self) -> ReceiptList:

        return self.existing + self.session

    @property
    def total(self) -> Decimal:

        base_sum = sum(
            self._to_decimal(receipt.get('amount')) for receipt in self.existing
        )
        return base_sum + self.session_amount

    def add_session_receipt(self, receipt: ReceiptData, amount: Any) -> None:

        decimal_amount = self._to_decimal(amount)
        receipt['idx'] = len(self.session)
        receipt['amount'] = self._to_decimal(receipt.get('amount', decimal_amount))
        receipt.setdefault('comment', '')
        self.session.append(receipt)
        self.session_amount += decimal_amount

    def remove_session_receipt(self, index: int) -> ReceiptData:

        receipt = self.session.pop(index)
        self.session_amount -= self._to_decimal(receipt.get('amount'))
        for idx, item in enumerate(self.session):
            item['idx'] = idx
        return receipt

    def update_session_amount(self, index: int, amount: Any) -> None:

        old_amount = self._to_decimal(self.session[index].get('amount'))
        new_amount = self._to_decimal(amount)
        self.session_amount = self.session_amount - old_amount + new_amount
        self.session[index]['amount'] = new_amount

    @staticmethod
    def _to_decimal(value: Any) -> Decimal:

        if isinstance(value, Decimal):
            return value
        if value is None:
            return Decimal('0')
        if isinstance(value, bool):
            return Decimal(int(value))
        try:
            if isinstance(value, str):
                normalized = value.strip().replace(" ", "").replace(",", ".")
            else:
                normalized = str(value)
            return Decimal(normalized)
        except (InvalidOperation, TypeError, ValueError):
            return Decimal('0')


class AdvanceReportService:

    def __init__(self, request: HttpRequest, report: AdvanceReportIssue) -> None:
        self.request = request
        self.report = report
        self.user = request.user
        self.session_key = f'receipts_{self.user.id}_{report.key}'
        self.sum_key = f'receipts_sum_{self.user.id}_{report.key}'
        self.temp_dir = os.path.join(
            settings.MEDIA_ROOT, 'temp', f'{self.user.id}_{report.key}'
        )
        os.makedirs(self.temp_dir, exist_ok=True)
        self.state = ReceiptState(
            existing=build_db_receipts(report),
            session=request.session.get(self.session_key, []),
            session_amount=request.session.get(self.sum_key, 0.0),
        )

        self.advance_amount = self._get_advance_amount()

    def _get_related_request_issue(self) -> Optional[JiraIssue]:

        if self.report.related_key:
            issue = JiraIssue.objects.filter(key=self.report.related_key).first()
            if issue and issue.issue_type == 'request':
                return issue
        return (
            JiraIssue.objects.filter(issue_type='request', related_key=self.report.key)
            .order_by('-id')
            .first()
        )

    def _get_advance_amount(self) -> Decimal:

        candidate_values = [self.report.request_amount]
        related_issue = self._get_related_request_issue()
        if related_issue:
            candidate_values.append(related_issue.request_amount)
        for value in candidate_values:
            decimal_value = ReceiptState._to_decimal(value)
            if decimal_value > Decimal('0'):
                return decimal_value
        return Decimal('0')

    @staticmethod
    def _remove_file(path: Optional[str]) -> None:
        if path:
            try:
                os.remove(path)
            except FileNotFoundError:
                pass

    def _remove_temp_dir(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def drop_session_state(self) -> None:

        self.request.session.pop(self.session_key, None)
        self.request.session.pop(self.sum_key, None)
        self.state.session = []
        self.state.session_amount = Decimal('0')
        self._remove_temp_dir()

    def reset_session_state(self) -> None:

        self.request.session[self.session_key] = []
        self.request.session[self.sum_key] = '0'
        self.state.session = []
        self.state.session_amount = Decimal('0')
        self._remove_temp_dir()

    def store_session_state(self) -> None:

        serialized_receipts = []
        for receipt in self.state.session:
            serialized = dict(receipt)
            amount = serialized.get('amount')
            if isinstance(amount, Decimal):
                serialized['amount'] = format(amount, 'f')
            if serialized.get('comment') is None:
                serialized['comment'] = ''
            serialized_receipts.append(serialized)
        self.request.session[self.session_key] = serialized_receipts
        self.request.session[self.sum_key] = format(self.state.session_amount, 'f')

    def update_comments_from_request(self) -> None:

        comment_prefix = 'comment_'
        submitted_keys = [key for key in self.request.POST.keys() if key.startswith(comment_prefix)]
        if not submitted_keys:
            return

        existing_receipts = list(self.report.receipts.order_by('uploaded_at', 'id'))
        total_existing = len(existing_receipts)

        for idx, db_receipt in enumerate(existing_receipts):
            field_name = f'{comment_prefix}{idx}'
            if field_name not in self.request.POST:
                continue
            comment_value = (self.request.POST.get(field_name) or '').strip()
            if idx < len(self.state.existing):
                self.state.existing[idx]['comment'] = comment_value
            if db_receipt.comment != comment_value:
                db_receipt.comment = comment_value
                db_receipt.save(update_fields=['comment'])

        for idx in range(len(self.state.session)):
            absolute_index = idx + total_existing
            field_name = f'{comment_prefix}{absolute_index}'
            if field_name not in self.request.POST:
                continue
            comment_value = (self.request.POST.get(field_name) or '').strip()
            self.state.session[idx]['comment'] = comment_value

    def render(self) -> HttpResponse:

        receipts_for_view: ReceiptList = []
        for receipt in self.state.combined:
            serialized = dict(receipt)
            amount = serialized.get('amount')
            if isinstance(amount, Decimal):
                serialized['amount'] = format(amount, 'f')
            if serialized.get('comment') is None:
                serialized['comment'] = ''
            receipts_for_view.append(serialized)

        advance_balance = self.advance_amount - self.state.total
        context = {
            'title': 'АСАО - Авансовый отчет',
            'receipts': receipts_for_view,
            'receipt_sum': format(self.state.total, 'f'),
            'report': self.report,
            'advance_amount': self.advance_amount,
            'advance_balance': advance_balance,
            'advance_balance_abs': abs(advance_balance),
            'advance_balance_negative': advance_balance < Decimal('0'),
        }
        return render(self.request, 'core/advance_report.html', context)

    def set_report_status(self, *statuses: str) -> None:

        for status in statuses:
            update_issue_status(self.report.key, status)
            self.report.status = status
            self.report.save(update_fields=['status'])

    def attach_existing_receipts(self, receipts: ReceiptList) -> None:

        for receipt in receipts:
            add_attachment(self.report.key, receipt['path'])

    @staticmethod
    def parse_receipt_sum(request: HttpRequest) -> Decimal:
        return ReceiptState._to_decimal(request.POST.get('receipt_sum'))

    def handle_initial_get(self) -> HttpResponse:

        if self.session_key in self.request.session or self.sum_key in self.request.session:
            self.drop_session_state()
        self.state = ReceiptState(existing=build_db_receipts(self.report))
        self.request.session[self.sum_key] = '0'
        if self.report.status not in {'Отменено', 'Заблокировано'} and self.report.status != 'В работе':
            self.set_report_status('В работе')
        return self.render()

    def handle_upload(self) -> Optional[HttpResponse]:

        existing_hashes = {receipt['hash'] for receipt in self.state.existing}
        session_hashes = {receipt['hash'] for receipt in self.state.session}
        existing_signatures = {
            receipt.get('ofd_signature')
            for receipt in self.state.existing
            if receipt.get('ofd_signature')
        }
        session_signatures = {
            receipt.get('ofd_signature')
            for receipt in self.state.session
            if receipt.get('ofd_signature')
        }
        for uploaded_file in self.request.FILES.getlist('receipts'):
            receipt, amount_value, error_message = process_receipt(
                uploaded_file,
                self.temp_dir,
                self.user,
                self.report.key,
                self.report.id,
                existing_hashes,
                session_hashes,
                existing_signatures,
                session_signatures,
            )
            if not receipt:
                messages.warning(
                    self.request,
                    error_message
                    or f'Файл {uploaded_file.name} уже был загружен',
                )
                continue
            self.state.add_session_receipt(receipt, amount_value)
            session_hashes.add(receipt['hash'])
            if receipt.get('ofd_signature'):
                session_signatures.add(receipt['ofd_signature'])
        self.set_report_status('В работе')
        return None

    def handle_manual(self) -> Optional[HttpResponse]:

        try:
            index = int(self.request.POST.get('index', -1))
        except (TypeError, ValueError):
            return None
        if not (0 <= index < len(self.state.session)):
            return None
        manual = {
            'fn': self.request.POST.get('fn'),
            'fd': self.request.POST.get('fd'),
            'fp': self.request.POST.get('fp'),
            't': self.request.POST.get('t'),
            'n': self.request.POST.get('n'),
            's': self.request.POST.get('s'),
            'token': self.request.POST.get('token', ''),
        }
        ofd_ok, ofd_text, ofd_payload = check_ofd_manual(manual)
        status = 'accepted'
        status_text, default_text = settings.STATUS_MESSAGES.get(
            status, ('Статус неизвестен', '')
        )
        if ofd_ok:
            text = ofd_text or default_text
        else:
            text = 'Данные чека подтверждены вручную'
        metadata = (
            extract_ofd_metadata(ofd_payload)
            if ofd_payload
            else {
                'fiscal_drive_number': '',
                'fiscal_document_number': '',
                'fiscal_sign': '',
                'ofd_datetime': '',
                'signature': '',
            }
        )
        manual_values = {
            'fiscal_drive_number': (manual.get('fn') or '').strip(),
            'fiscal_document_number': (manual.get('fd') or '').strip(),
            'fiscal_sign': (manual.get('fp') or '').strip(),
            'ofd_datetime': (manual.get('t') or '').strip(),
        }
        for key, value in manual_values.items():
            if not metadata.get(key) and value:
                metadata[key] = value
        if not metadata.get('ofd_datetime'):
            metadata['ofd_datetime'] = manual_values['ofd_datetime']
        if not metadata.get('signature'):
            metadata['signature'] = build_ofd_signature(
                metadata.get('fiscal_drive_number'),
                metadata.get('fiscal_document_number'),
                metadata.get('fiscal_sign'),
            )
        signature = metadata.get('signature') or ''
        if signature:
            existing_signatures = {
                receipt.get('ofd_signature')
                for receipt in self.state.existing
                if receipt.get('ofd_signature')
            }
            session_signatures = {
                receipt.get('ofd_signature')
                for idx, receipt in enumerate(self.state.session)
                if idx != index and receipt.get('ofd_signature')
            }
            if signature in existing_signatures or signature in session_signatures:
                messages.error(
                    self.request,
                    'Чек с такими данными уже добавлен в отчёт',
                )
                return None
            duplicates_qs = Receipt.objects.filter(
                fiscal_drive_number=metadata.get('fiscal_drive_number', ''),
                fiscal_document_number=metadata.get('fiscal_document_number', ''),
                fiscal_sign=metadata.get('fiscal_sign', ''),
            ).exclude(report_id=self.report.id)
            duplicates_qs = duplicates_qs.exclude(fiscal_drive_number='')
            duplicates_qs = duplicates_qs.exclude(fiscal_document_number='')
            duplicates_qs = duplicates_qs.exclude(fiscal_sign='')
            if duplicates_qs.exists():
                messages.error(
                    self.request,
                    'Чек с такими данными уже загружен в другой отчёт',
                )
                return None
        try:
            amount_value = ReceiptState._to_decimal(
                manual.get('s', self.state.session[index].get('amount'))
            )
        except Exception:
            amount_value = ReceiptState._to_decimal(
                self.state.session[index].get('amount')
            )
        self.state.update_session_amount(index, amount_value)
        self.state.session[index].update(
            {
                'status': status,
                'status_text': status_text,
                'text': text,
                'amount': amount_value,
                'qr_error': status != 'accepted',
                'fiscal_drive_number': metadata.get('fiscal_drive_number', ''),
                'fiscal_document_number': metadata.get('fiscal_document_number', ''),
                'fiscal_sign': metadata.get('fiscal_sign', ''),
                'ofd_datetime': metadata.get('ofd_datetime', ''),
                'ofd_signature': signature,
            }
        )
        return None

    def handle_delete(self) -> Optional[HttpResponse]:

        try:
            index = int(self.request.POST.get('index', -1))
        except (TypeError, ValueError):
            return None
        if index < 0:
            return None
        if index < len(self.state.existing):
            db_receipt = self.report.receipts.order_by('uploaded_at', 'id')[index]
            file_path = os.path.join(settings.MEDIA_ROOT, db_receipt.file)
            self._remove_file(file_path)
            db_receipt.delete()
            self.state.existing = build_db_receipts(self.report)
        else:
            session_index = index - len(self.state.existing)
            if 0 <= session_index < len(self.state.session):
                receipt = self.state.remove_session_receipt(session_index)
                self._remove_file(receipt.get('path'))
        return None

    def handle_save(self) -> Optional[HttpResponse]:

        if self.state.session:
            save_receipts_to_report(self.report, self.state.session, self.user)
        self.attach_existing_receipts(self.state.existing)
        user_total = self.parse_receipt_sum(self.request)
        update_report(self.report, user_total, user=self.user)
        self.set_report_status('В работе', 'Не завершено')
        self.reset_session_state()
        messages.success(self.request, 'Авансовый отчёт сохранён')
        return redirect('profile')

    def handle_finalize(self) -> Optional[HttpResponse]:

        if not (self.state.session or self.state.existing):
            messages.error(
                self.request,
                'Добавьте хотя бы один чек перед формированием авансового отчёта.',
            )
            return None
        if self.state.session:
            save_receipts_to_report(self.report, self.state.session, self.user)
        self.attach_existing_receipts(self.state.existing)
        self.reset_session_state()
        user_total = self.parse_receipt_sum(self.request)
        update_report(
            self.report,
            user_total,
            user=self.user,
            update_payment_task=True,
        )
        self.set_report_status('В работе', 'Выполнено')
        pdf_path = generate_advance_report_pdf(self.report, self.user)
        add_attachment(self.report.key, pdf_path)
        rel_pdf_path = os.path.relpath(pdf_path, settings.MEDIA_ROOT)
        existing_pdf = ReportPdf.objects.filter(report=self.report).first()
        if existing_pdf:
            old_path = os.path.join(settings.MEDIA_ROOT, existing_pdf.file)
            if os.path.exists(old_path) and old_path != pdf_path:
                self._remove_file(old_path)
            existing_pdf.file = rel_pdf_path
            existing_pdf.save(update_fields=['file'])
        else:
            ReportPdf.objects.create(report=self.report, file=rel_pdf_path)
        messages.success(self.request, 'Авансовый отчёт сформирован')
        return redirect('profile')

    def handle_restart(self) -> Optional[HttpResponse]:

        if self.report:
            self.report.receipts.all().delete()
            self.state.existing = []
        self.reset_session_state()
        return redirect('advance_report', issue_key=self.report.key)

    def dispatch(self, action: str) -> Optional[HttpResponse]:

        handlers = {
            'upload': self.handle_upload,
            'manual': self.handle_manual,
            'delete': self.handle_delete,
            'save': self.handle_save,
            'finalize': self.handle_finalize,
            'restart': self.handle_restart,
        }
        handler = handlers.get(action)
        if handler is None:
            return None
        return handler()


@login_required
def advance_report(request: HttpRequest, issue_key: str) -> HttpResponse:
    user = request.user
    assignee_name = user.get_full_name()
    report = get_object_or_404(
        AdvanceReportIssue,
        key=issue_key,
        assignee=assignee_name,
    )
    service = AdvanceReportService(request, report)

    if request.method == 'GET':
        return service.handle_initial_get()

    service.update_comments_from_request()
    response = service.dispatch((request.POST.get('action') or '').strip().lower())
    if response:
        return response

    service.store_session_state()
    return service.render()
