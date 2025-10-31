import os
from urllib.parse import quote

from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html

from core.jira.create_data.create_payment_issue import create_payment_issue
from core.jira.sync_data.sync_issue_statuses import sync_issue_statuses
from core.jira.sync_data.sync_payment_tasks import sync_payment_tasks
from core.jira.sync_data.sync_request_issues import sync_request_issues
from core.jira.update_data.update_issue_status import update_issue_status
from core.models import (
    ReceiptValidationSettings,
    Receipt,
    ReportPdf,
    AdvanceRequestIssue,
    AdvanceReportIssue,
    JiraIssue,
    PaymentTask,
)

User = get_user_model()


class JiraIssueAdminForm(forms.ModelForm):
    STATUS_CHOICES = [
        ('К исполнению', 'К исполнению'),
        ('В работе', 'В работе'),
        ('Не завершено', 'Не завершено'),
        ('Заблокировано', 'Заблокировано'),
        ('Выполнено', 'Выполнено'),
        ('Отменено', 'Отменено'),
    ]
    status = forms.ChoiceField(choices=STATUS_CHOICES)

    class Meta:
        model = JiraIssue
        fields = '__all__'


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_staff')
    search_fields = ('username', 'first_name', 'last_name', 'email')

    def save_model(self, request, obj, form, change):
        if not obj.username:
            obj.username = obj.email
        super().save_model(request, obj, form, change)


class ReportRelatedAssigneeFilter(admin.SimpleListFilter):
    title = 'Исполнитель'
    parameter_name = 'report__assignee'

    def lookups(self, request, model_admin):
        assignees = (
            model_admin.get_queryset(request)
            .exclude(report__assignee__isnull=True)
            .exclude(report__assignee='')
            .order_by('report__assignee')
            .values_list('report__assignee', flat=True)
            .distinct()
        )
        return [(assignee, assignee) for assignee in assignees]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(report__assignee=self.value())
        return queryset


class JiraIssueAssigneeFilter(admin.SimpleListFilter):
    title = 'Исполнитель'
    parameter_name = 'assignee'

    def lookups(self, request, model_admin):
        assignees = (
            model_admin.get_queryset(request)
            .exclude(assignee__isnull=True)
            .exclude(assignee='')
            .order_by('assignee')
            .values_list('assignee', flat=True)
            .distinct()
        )
        return [(assignee, assignee) for assignee in assignees]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(assignee=self.value())
        return queryset


class PaymentTaskAssigneeFilter(admin.SimpleListFilter):
    title = 'Исполнитель'
    parameter_name = 'assignee'

    def lookups(self, request, model_admin):
        assignees = (
            model_admin.get_queryset(request)
            .filter(assignee__isnull=False)
            .values('assignee', 'assignee__first_name', 'assignee__last_name')
            .distinct()
        )

        lookup_items = []
        for assignee in assignees:
            first_name = assignee['assignee__first_name'] or ''
            last_name = assignee['assignee__last_name'] or ''
            full_name = f'{first_name} {last_name}'.strip()
            lookup_items.append((assignee['assignee'], full_name))

        lookup_items.sort(key=lambda item: item[1])
        return lookup_items

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(assignee=self.value())
        return queryset


class UserModelChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        full_name = f'{obj.first_name} {obj.last_name}'.strip()
        return full_name or obj.username


class PaymentTaskAdminForm(forms.ModelForm):
    assignee = UserModelChoiceField(queryset=User.objects.all(), required=False)

    class Meta:
        model = PaymentTask
        fields = '__all__'

class ReceiptValidationSettingsForm(forms.ModelForm):
    prohibited_items = forms.CharField(
        label='Список товаров',
        widget=forms.Textarea,
        help_text='Каждая позиция на новой строке.',
        required=False,
    )

    class Meta:
        model = ReceiptValidationSettings
        fields = ('prompt', 'prohibited_items')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        items = []
        if self.instance and isinstance(self.instance.prohibited_items, list):
            items = self.instance.prohibited_items
        self.initial['prohibited_items'] = '\n'.join(items)

    def clean_prohibited_items(self):
        value = self.cleaned_data.get('prohibited_items', '')
        if not value:
            return []
        items = [item.strip().lower() for item in value.splitlines() if item.strip()]
        return items


@admin.register(ReceiptValidationSettings)
class ReceiptValidationSettingsAdmin(admin.ModelAdmin):
    form = ReceiptValidationSettingsForm
    fieldsets = (
        ('Параметры ИИ', {'fields': ('prompt',)}),
        ('Запрещённые товары', {'fields': ('prohibited_items',)}),
    )

    def has_add_permission(self, request):
        return not ReceiptValidationSettings.objects.exists()

    def changelist_view(self, request, extra_context=None):
        settings_obj = ReceiptValidationSettings.objects.first()
        if settings_obj:
            url = reverse('admin:core_receiptvalidationsettings_change', args=[settings_obj.pk])
            return redirect(url)
        return super().changelist_view(request, extra_context)


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ('id', 'report', 'assignee', 'status', 'file_link')
    list_filter = ('status', ReportRelatedAssigneeFilter)
    search_fields = ('file',)
    list_editable = ('status',)
    readonly_fields = ('file_link',)

    def file_link(self, obj):
        if obj.file:
            path = obj.file.replace('\\', '/')
            url = settings.MEDIA_URL + quote(path)
            return format_html('<a href="{0}" target="_blank">{1}</a>', url, os.path.basename(path))
        return 'Нет файла'

    file_link.short_description = 'Фото'

    def assignee(self, obj):
        return obj.report.assignee if obj.report else None

    assignee.short_description = 'Исполнитель'


@admin.register(ReportPdf)
class ReportPdfAdmin(admin.ModelAdmin):
    list_display = ('id', 'report', 'assignee', 'file_link')
    list_filter = (ReportRelatedAssigneeFilter,)
    search_fields = ('file',)
    readonly_fields = ('file_link',)

    def file_link(self, obj):
        if obj.file:
            path = obj.file.replace('\\', '/')
            url = settings.MEDIA_URL + quote(path)
            return format_html('<a href="{0}" target="_blank">{1}</a>', url, os.path.basename(path))
        return 'Нет файла'

    file_link.short_description = 'Файл'

    def assignee(self, obj):
        return obj.report.assignee if obj.report else None

    assignee.short_description = 'Исполнитель'


class BaseJiraIssueAdmin(admin.ModelAdmin):
    list_display = ('key', 'summary', 'status', 'assignee')
    list_filter = ('status', JiraIssueAssigneeFilter)
    search_fields = ('key', 'summary', 'assignee')
    exclude = ('issue_type',)
    list_editable = ('status',)
    form = JiraIssueAdminForm

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        keys = list(qs.values_list('key', flat=True))
        sync_issue_statuses(keys)
        return super().get_queryset(request)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        obj = self.get_object(request, object_id)
        if obj:
            sync_issue_statuses([obj.key])
        return super().change_view(request, object_id, form_url, extra_context)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        update_issue_status(obj.key, obj.status)
        sync_issue_statuses([obj.key])


@admin.register(AdvanceReportIssue)
class AdvanceReportIssueAdmin(BaseJiraIssueAdmin):
    list_display = BaseJiraIssueAdmin.list_display + ('expense',)
    fields = ('key', 'summary', 'assignee', 'status', 'expense')

    def get_queryset(self, request):
        sync_request_issues()
        qs = super().get_queryset(request)
        return qs.filter(issue_type='report')

    def save_model(self, request, obj, form, change):
        obj.issue_type = 'report'
        super().save_model(request, obj, form, change)
        obj.update_payment_task(request.user)


@admin.register(AdvanceRequestIssue)
class AdvanceRequestIssueAdmin(BaseJiraIssueAdmin):
    list_display = BaseJiraIssueAdmin.list_display + ('request_amount',)
    fields = ('key', 'summary', 'assignee', 'status', 'request_amount')

    def get_queryset(self, request):
        sync_request_issues()
        qs = super().get_queryset(request)
        return qs.filter(issue_type='request')

    def save_model(self, request, obj, form, change):
        obj.issue_type = 'request'
        super().save_model(request, obj, form, change)


@admin.register(PaymentTask)
class PaymentTaskAdmin(admin.ModelAdmin):
    list_display = (
        'jira_key',
        'summary',
        'status',
        'assignee_display',
        'task_type',
        'amount',
    )
    list_filter = ('task_type', 'status', PaymentTaskAssigneeFilter)
    search_fields = ('jira_key', 'issue__key', 'issue__summary', 'issue__assignee')
    list_editable = ('status',)
    readonly_fields = ('jira_key',)
    form = PaymentTaskAdminForm

    def get_queryset(self, request):
        sync_payment_tasks()
        return super().get_queryset(request)

    def save_model(self, request, obj, form, change):

        if not obj.jira_key:
            key = create_payment_issue(obj)
            if key:
                obj.jira_key = key
        super().save_model(request, obj, form, change)
        if obj.jira_key:
            update_issue_status(obj.jira_key, obj.status)
            sync_payment_tasks()

    def assignee_display(self, obj):
        if obj.assignee:
            full_name = f'{obj.assignee.first_name} {obj.assignee.last_name}'.strip()
            return full_name or obj.assignee.username
        return '—'

    assignee_display.short_description = 'Исполнитель'
    assignee_display.admin_order_field = 'assignee__first_name'
