import os
import re
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, router
from django.db.models import CharField, F
from django.db.models.functions import Cast
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from core.jira.create_data.create_payment_issue import create_payment_issue
from core.jira.update_data.update_issue_description import update_issue_description
from core.jira.update_data.update_payment_issue import update_payment_issue
from core.receipts.ai_validation.defaults import (
    DEFAULT_RECEIPT_VALIDATION_PROMPT,
    default_grey_keywords,
)
from core.utils import extract_test_tag

STATUS_CHOICES = (
    ('К исполнению', 'К исполнению'),
    ('В работе', 'В работе'),
    ('Не завершено', 'Не завершено'),
    ('Заблокировано', 'Заблокировано'),
    ('Выполнено', 'Выполнено'),
    ('Отменено', 'Отменено'),
)


class User(AbstractUser):
    email = models.EmailField('Корпоративная почта', unique=True)

    def save(self, *args, **kwargs):
        if self.email:
            normalized_email = self.email.strip().lower()
            self.email = normalized_email
            if not self.username:
                self.username = normalized_email
        super().save(*args, **kwargs)

    class Meta(AbstractUser.Meta):
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'
        swappable = 'AUTH_USER_MODEL'


class ReceiptValidationSettings(models.Model):
    prompt = models.TextField(
        'Промпт',
        default=DEFAULT_RECEIPT_VALIDATION_PROMPT,
        help_text='Текст запроса, передаваемый в модель ИИ для проверки чеков.',
    )
    prohibited_items = models.JSONField(
        'Список товаров',
        default=default_grey_keywords,
        help_text='Перечень запрещённых товаров. Каждый элемент должен быть строкой.',
    )

    class Meta:
        verbose_name = 'Редактировать данные для проверки чеков'
        verbose_name_plural = 'Настройки'

    def __str__(self):
        return 'Настройки проверки чеков'

    def clean(self):
        super().clean()
        if self.prohibited_items is None:
            self.prohibited_items = []
        if not isinstance(self.prohibited_items, list):
            raise ValidationError({'prohibited_items': 'Укажите список строк.'})
        cleaned_items = []
        for item in self.prohibited_items:
            if item is None:
                continue
            if not isinstance(item, str):
                item = str(item)
            normalized = item.strip().lower()
            if normalized:
                cleaned_items.append(normalized)
        self.prohibited_items = cleaned_items

    def save(self, *args, **kwargs):
        self.full_clean()
        if self.pk is None and self.__class__.objects.exists():
            raise ValidationError('Можно создать только одну запись настроек.')
        super().save(*args, **kwargs)

    def get_prohibited_items(self):
        return tuple(self.prohibited_items or [])


class Receipt(models.Model):
    STATUS_CHOICES = (
        ('pending', 'На проверке'),
        ('accepted', 'Принят'),
        ('ai_error', 'Ошибка ИИ'),
        ('ofd_error', 'Ошибка ОФД'),
    )

    report = models.ForeignKey(
        'AdvanceReportIssue',
        on_delete=models.CASCADE,
        verbose_name='Авансовый отчет',
        related_name='receipts'
    )
    file = models.CharField('Имя файла', max_length=256)
    file_hash = models.CharField('Хеш файла', max_length=64)
    status = models.CharField('Статус', max_length=32, choices=STATUS_CHOICES, default='pending')
    amount = models.DecimalField('Сумма', max_digits=10, decimal_places=2, default=0)
    qr_error = models.BooleanField('Ошибка QR', default=False)
    comment = models.TextField('Комментарий', blank=True)
    uploaded_at = models.DateTimeField('Дата загрузки', auto_now_add=True)
    fiscal_drive_number = models.CharField('Номер ФН', max_length=32, blank=True, default='')
    fiscal_document_number = models.CharField('Номер ФД', max_length=32, blank=True, default='')
    fiscal_sign = models.CharField('Фискальный признак', max_length=32, blank=True, default='')
    ofd_datetime = models.CharField('Дата и время чека (ОФД)', max_length=32, blank=True, default='')

    def __str__(self):
        return f'{self.file} ({self.get_status_display()})'

    class Meta:
        verbose_name = 'Чек'
        verbose_name_plural = 'Чеки'
        unique_together = ('report', 'file_hash')


class ReportPdf(models.Model):
    report = models.ForeignKey(
        'AdvanceReportIssue',
        on_delete=models.CASCADE,
        verbose_name='Авансовый отчет',
        related_name='pdf_reports'
    )
    file = models.CharField('Файл отчета', max_length=256)
    created_at = models.DateTimeField('Дата создания', auto_now_add=True)

    def __str__(self):
        return os.path.basename(self.file)

    class Meta:
        verbose_name = 'PDF отчёт'
        verbose_name_plural = 'PDF отчёты'


class JiraIssue(models.Model):
    key = models.CharField('Ключ', max_length=32, unique=True)
    summary = models.CharField('Описание', max_length=256)
    status = models.CharField('Статус', max_length=64, choices=STATUS_CHOICES, default='К исполнению')
    assignee = models.CharField('Исполнитель', max_length=128, blank=True, null=True)
    ISSUE_TYPE_CHOICES = (
        ('request', 'Выдать в подотчет аванс'),
        ('report', 'Подготовить Авансовый отчет на'),
    )
    issue_type = models.CharField('Тип задачи', max_length=16, choices=ISSUE_TYPE_CHOICES, blank=True, null=True)
    request_amount = models.DecimalField('Сумма', max_digits=10, decimal_places=2, blank=True, null=True)
    expense = models.DecimalField('Затраты', max_digits=10, decimal_places=2, blank=True, null=True)
    related_key = models.CharField('Связанная задача', max_length=32, blank=True, null=True)
    end_date = models.DateField('Дедлайн', blank=True, null=True)

    STATUS_COLORS = {
        'К исполнению': '#6C757D',
        'В работе': '#0285CD',
        'Не завершено': '#6C757D',
        'Заблокировано': '#6C757D',
    }

    def __str__(self):
        return f'{self.key}: {self.summary}'

    def save(self, *args, **kwargs):
        if self.issue_type == 'request' and self.summary:
            match = re.search(r'Выдача\s+аванса:\s*([\d\s]+[\.,]?\d*)', self.summary, re.IGNORECASE)
            if match:
                number = match.group(1).replace(' ', '').replace(',', '.')
                try:
                    self.request_amount = Decimal(number)
                except (InvalidOperation, ValueError):
                    pass
        super().save(*args, **kwargs)

    def update_payment_task(self, user=None):

        request_amount = self.request_amount or Decimal('0')
        if self.issue_type == 'report':
            request_issue = None
            if self.related_key:
                request_issue = self.__class__.objects.filter(key=self.related_key).first()
            if not request_issue and self.assignee:
                request_issue = (
                    self.__class__.objects.filter(
                        issue_type='request', assignee=self.assignee
                    )
                    .order_by('-id')
                    .first()
                )
            if request_issue and request_issue.request_amount:
                request_amount = request_issue.request_amount

        expense = self.expense or Decimal('0')
        diff = request_amount - expense

        description = f'Сумма чеков: {expense} ₽'
        task = PaymentTask.objects.filter(issue=self).first()

        if diff > 0:
            if not task:
                task = PaymentTask(
                    issue=self,
                    amount=diff,
                    task_type='refund',
                    assignee=user,
                )
                key = create_payment_issue(task)
                if key:
                    task.jira_key = key
                    task.save()
            else:
                task.amount = diff
                task.task_type = 'refund'
                task.assignee = user
                task.save(update_fields=['amount', 'task_type', 'assignee'])

                if task.jira_key:
                    update_payment_issue(task)
                else:
                    key = create_payment_issue(task)
                    if key:
                        PaymentTask.objects.filter(pk=task.pk).update(jira_key=key)

        elif diff < 0:
            payout_amount = abs(diff)
            if not task:
                task = PaymentTask(
                    issue=self,
                    amount=payout_amount,
                    task_type='payout',
                    assignee=user,
                )
                key = create_payment_issue(task)
                if key:
                    task.jira_key = key
                    task.save()
            else:
                task.amount = payout_amount
                task.task_type = 'payout'
                task.assignee = user
                task.save(update_fields=['amount', 'task_type', 'assignee'])
                if task.jira_key:
                    update_payment_issue(task)
                else:
                    key = create_payment_issue(task)
                    if key:
                        PaymentTask.objects.filter(pk=task.pk).update(jira_key=key)
        else:
            if task:
                task.delete()

        update_issue_description(self.key, description)

    @property
    def status_color(self):
        return self.STATUS_COLORS.get(self.status, '#0285CD')

    class Meta:
        verbose_name = 'Задача Jira'
        verbose_name_plural = 'Задачи Jira'


class AdvanceRequestIssue(JiraIssue):
    class Meta:
        proxy = True
        verbose_name = 'задачу'
        verbose_name_plural = 'Задачи: Выдать в подотчет аванс'


class AdvanceReportIssue(JiraIssue):
    class Meta:
        proxy = True
        verbose_name = 'задачу'
        verbose_name_plural = 'Задачи: Подготовить авансовый отчет'


class PaymentTask(models.Model):
    TASK_CHOICES = (
        ('payout', 'Выплата'),
        ('refund', 'Возврат'),
    )

    issue = models.OneToOneField(
        JiraIssue,
        on_delete=models.CASCADE,
        verbose_name='Задача',
        related_name='payment_task',
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='Исполнитель',
        on_delete=models.DO_NOTHING,
        db_column='assignee',
        blank=True,
        null=True,
    )

    amount = models.DecimalField('Сумма', max_digits=10, decimal_places=2)
    task_type = models.CharField('Тип', max_length=16, choices=TASK_CHOICES, editable=False)
    created_at = models.DateTimeField('Дата создания', auto_now_add=True)
    status = models.CharField('Статус', max_length=32, choices=STATUS_CHOICES, default='К исполнению')
    jira_key = models.CharField('Ключ Jira', max_length=32, blank=True, null=True)

    def summary(self):
        action = 'Выплата' if self.task_type == 'payout' else 'Возврат'
        issue_key = self.issue.key if self.issue else ''
        test_tag = extract_test_tag(getattr(self.issue, 'summary', ''))

        parts = [action, str(self.amount)]
        if issue_key:
            parts.append(f'по задаче {issue_key}')

        assignee_name = ''
        if self.assignee:
            assignee_name = (
                    self.assignee.get_full_name()
                    or getattr(self.assignee, 'email', '')
                    or getattr(self.assignee, 'username', '')
            )
            assignee_name = assignee_name.strip()
        if assignee_name:
            parts.append(assignee_name)

        if test_tag:
            if assignee_name:
                parts.append(f'на {test_tag}')
            else:
                parts.append(test_tag)

        return " ".join(parts).strip()

    summary.short_description = 'Описание'

    def __str__(self):
        if self.jira_key:
            return f'{self.jira_key}: {self.summary()}'
        return self.summary()

    class Meta:
        verbose_name = 'задачу'
        verbose_name_plural = 'Задачи: Выплаты и Возвраты'


@receiver(pre_delete, sender=User)
def clear_payment_task_assignee(sender, instance, using, **kwargs):
    if using is None:
        using = router.db_for_write(sender)
    assignee_field = PaymentTask._meta.get_field('assignee').get_attname()
    queryset = PaymentTask.objects.using(using).annotate(
        assignee_as_text=Cast(F(assignee_field), output_field=CharField(max_length=255)),
    )
    queryset.filter(assignee_as_text=str(instance.pk)).update(**{assignee_field: None})
