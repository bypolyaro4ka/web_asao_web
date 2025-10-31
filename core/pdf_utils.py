import os
from collections import Counter
from decimal import Decimal
from typing import Dict
from xml.sax.saxutils import escape

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from core.models import Receipt


def _register_fonts() -> None:
    fonts_dir = os.path.join(settings.BASE_DIR, 'static', 'fonts')
    font_files = {
        'Roboto': os.path.join(fonts_dir, 'Roboto-Regular.ttf'),
        'Roboto-Bold': os.path.join(fonts_dir, 'Roboto-Bold.ttf'),
    }

    for font_name, font_path in font_files.items():
        if not os.path.exists(font_path):
            continue
        try:
            pdfmetrics.getFont(font_name)
        except KeyError:
            pdfmetrics.registerFont(TTFont(font_name, font_path))

    if font_files.get('Roboto') and font_files.get('Roboto-Bold'):
        try:
            pdfmetrics.registerFontFamily(
                'Roboto',
                normal='Roboto',
                bold='Roboto-Bold',
                italic='Roboto',
                boldItalic='Roboto-Bold',
            )
        except KeyError:
            pass


def _build_styles() -> Dict[str, ParagraphStyle]:
    base_body = ParagraphStyle(
        name='Body',
        fontName='Roboto',
        fontSize=11,
        leading=14,
        textColor=colors.HexColor('#2C3E50'),
    )

    styles = {
        'title': ParagraphStyle(
            name='Title',
            fontName='Roboto-Bold',
            fontSize=18,
            leading=22,
            textColor=colors.HexColor('#0285cd'),
        ),
        'subtitle': ParagraphStyle(
            name='Subtitle',
            fontName='Roboto-Bold',
            fontSize=13,
            leading=16,
            textColor=colors.HexColor('#0285cd'),
        ),
        'body': base_body,
        'muted': ParagraphStyle(
            name='Muted',
            parent=base_body,
            fontSize=10,
            leading=13,
            textColor=colors.HexColor('#7F8C8D'),
        ),
        'label': ParagraphStyle(
            name='Label',
            fontName='Roboto-Bold',
            fontSize=10,
            leading=12,
            textColor=colors.HexColor('#4B6587'),
        ),
        'value': ParagraphStyle(
            name='Value',
            parent=base_body,
            fontSize=11,
            leading=14,
        ),
        'company_block': ParagraphStyle(
            name='CompanyBlock',
            fontName='Roboto',
            fontSize=12,
            leading=15,
            textColor=colors.HexColor('#2F4861'),
        ),
        'table_header': ParagraphStyle(
            name='TableHeader',
            fontName='Roboto-Bold',
            fontSize=10,
            leading=12,
            textColor=colors.white,
            alignment=TA_CENTER,
        ),
        'table_cell': ParagraphStyle(
            name='TableCell',
            parent=base_body,
            fontSize=9.5,
            leading=12,
            alignment=TA_LEFT,
        ),
        'table_cell_center': ParagraphStyle(
            name='TableCellCenter',
            parent=base_body,
            fontSize=9.5,
            leading=12,
            alignment=TA_CENTER,
        ),
        'table_cell_right': ParagraphStyle(
            name='TableCellRight',
            parent=base_body,
            fontSize=9.5,
            leading=12,
            alignment=TA_RIGHT,
        ),
        'small': ParagraphStyle(
            name='Small',
            parent=base_body,
            fontSize=9,
            leading=11,
        ),
    }
    return styles


def _format_currency(amount: Decimal) -> str:
    quantized = (amount or Decimal('0')).quantize(Decimal('0.01'))
    return (
        f'{quantized:,.2f}'.replace(',', ' ')
        .replace('.', ',')
    )


def _build_header(styles: Dict[str, ParagraphStyle], available_width: float) -> Table:
    company_name = getattr(settings, 'COMPANY_NAME', 'Компания «Инфодев»')
    company_tagline = getattr(
        settings,
        'COMPANY_TAGLINE',
        'Автоматизированная система авансовых отчётов',
    )
    logo_path = os.path.join(settings.BASE_DIR, 'static', 'img', 'logo.png')

    header_text = Paragraph(
        (
            f"'<font name='Roboto-Bold'>{escape(company_name)}</font>'"
            f"'<br/><font size='9' color='#5F6C7B'>{escape(company_tagline)}</font>'"
        ),
        styles['company_block'],
    )

    if os.path.exists(logo_path):
        logo = Image(logo_path)
        logo.hAlign = 'RIGHT'
        logo._restrictSize(42 * mm, 20 * mm)
        logo_width = logo.drawWidth
        data = [[header_text, logo]]
        col_widths = [max(available_width - logo_width, 0), logo_width]
    else:
        data = [[header_text]]
        col_widths = [available_width]

    header_table = Table(data, colWidths=col_widths, hAlign='LEFT')
    header_table.setStyle(
        TableStyle(
            [
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('ALIGN', (-1, 0), (-1, -1), 'RIGHT'),
                ('LEFTPADDING', (0, 0), (-1, -1), 0),
                ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                ('TOPPADDING', (0, 0), (-1, -1), 0),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
            ]
        )
    )
    return header_table


def _build_metadata_table(report, user, styles: Dict[str, ParagraphStyle], doc_width: float) -> Table:
    metadata_rows = [
        [
            Paragraph('Сотрудник', styles['label']),
            Paragraph(escape(user.get_full_name() or user.username or '—'), styles['value']),
        ],
        [
            Paragraph('Имя пользователя', styles['label']),
            Paragraph(escape(user.email or '—'), styles['value']),
        ],
        [
            Paragraph('Задача', styles['label']),
            Paragraph(
                f"'<b>{escape(report.key)}</b> — {escape(report.summary or 'Без описания')}'",
                styles['value'],
            ),
        ],
        [
            Paragraph('Статус задачи', styles['label']),
            Paragraph(escape(report.status or '—'), styles['value']),
        ],
        [
            Paragraph('Исполнитель в Jira', styles['label']),
            Paragraph(escape(report.assignee or '—'), styles['value']),
        ],
        [
            Paragraph('Дата формирования', styles['label']),
            Paragraph(
                timezone.localtime(timezone.now()).strftime('%d.%m.%Y %H:%M'),
                styles['value'],
            ),
        ],
    ]

    label_width = 55 * mm
    value_width = max(doc_width - label_width, 0)
    metadata_table = Table(
        metadata_rows,
        colWidths=[label_width, value_width],
        hAlign='LEFT',
    )
    metadata_table.setStyle(
        TableStyle(
            [
                ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#EEF3FB')),
                ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#1F3A93')),
                ('LINEAFTER', (0, 0), (0, -1), 0.5, colors.HexColor('#C9D6E3')),
                ('INNERGRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#E1EAF5')),
                ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#C9D6E3')),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]
        )
    )
    return metadata_table


def _build_receipts_table(receipts, styles: Dict[str, ParagraphStyle], doc_width: float) -> Table:
    table_data = [
        [
            Paragraph('№', styles['table_header']),
            Paragraph('Файл', styles['table_header']),
            Paragraph('Статус', styles['table_header']),
            Paragraph('Сумма', styles['table_header']),
            Paragraph('Загружено', styles['table_header']),
            Paragraph('Комментарий', styles['table_header']),
        ]
    ]

    for index, receipt in enumerate(receipts, start=1):
        uploaded_at = receipt.uploaded_at
        uploaded_display = (
            timezone.localtime(uploaded_at).strftime('%d.%m.%Y %H:%M')
            if uploaded_at
            else '—'
        )
        raw_comment = receipt.comment or ''
        if raw_comment:
            comment_text = '<br/>'.join(escape(part) for part in raw_comment.splitlines()) or '—'
        else:
            comment_text = '—'
        table_data.append(
            [
                Paragraph(str(index), styles['table_cell_center']),
                Paragraph(escape(os.path.basename(receipt.file)), styles['table_cell']),
                Paragraph(escape(receipt.get_status_display()), styles['table_cell_center']),
                Paragraph(f'{_format_currency(receipt.amount)} ₽', styles['table_cell_right']),
                Paragraph(uploaded_display, styles['table_cell_center']),
                Paragraph(comment_text, styles['table_cell']),
            ]
        )

    base_widths_mm = [12, 48, 26, 24, 26]
    used_width = sum(base_widths_mm)
    comment_width_mm = max(doc_width / mm - used_width, 30)
    col_widths = [value * mm for value in base_widths_mm] + [comment_width_mm * mm]

    receipts_table = Table(
        table_data,
        colWidths=col_widths,
        hAlign='LEFT',
    )
    receipts_table.setStyle(
        TableStyle(
            [
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0285cd')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F7F9FC')]),
                ('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#C9D6E3')),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]
        )
    )
    return receipts_table


def _build_footer(canvas_obj, doc) -> None:
    canvas_obj.saveState()
    try:
        pdfmetrics.getFont('Roboto')
        font_name = 'Roboto'
    except KeyError:
        font_name = 'Helvetica'

    canvas_obj.setFont(font_name, 8)
    canvas_obj.setFillColor(colors.HexColor('#7F8C8D'))
    footer_text = f'Отчет сформирован системой АСАО • Стр. {doc.page}'
    canvas_obj.drawString(doc.leftMargin, 15 * mm, footer_text)
    canvas_obj.restoreState()


def generate_advance_report_pdf(report, user):
    user_dir = os.path.join(settings.MEDIA_ROOT, f'{user.last_name}_{user.first_name}')
    reports_dir = os.path.join(user_dir, 'Отчеты')
    os.makedirs(reports_dir, exist_ok=True)
    pdf_path = os.path.join(reports_dir, f'{report.key}.pdf')

    _register_fonts()
    styles = _build_styles()

    document = SimpleDocTemplate(
        pdf_path,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=25 * mm,
        bottomMargin=25 * mm,
    )
    document.title = 'Авансовый отчет'
    receipts_qs = report.receipts.order_by('uploaded_at', 'id')
    receipts = list(receipts_qs)
    total_amount = receipts_qs.aggregate(total=Sum('amount'))
    total_amount = total_amount.get('total') or Decimal('0')

    elements = [
        _build_header(styles, document.width),
        Spacer(1, 6 * mm),
        Paragraph('Авансовый отчет', styles['title']),
        Spacer(1, 2 * mm),
        _build_metadata_table(report, user, styles, document.width),
        Spacer(1, 6 * mm),
        Paragraph('Детализация чеков', styles['subtitle']),
        Spacer(1, 2 * mm),
    ]

    if receipts:
        elements.append(_build_receipts_table(receipts, styles, document.width))
        elements.append(Spacer(1, 4 * mm))

        status_counter = Counter(receipt.get_status_display() for receipt in receipts)
        summary_items = [
            ListItem(
                Paragraph(
                    f'<b>Количество чеков:</b> {len(receipts)}',
                    styles['body'],
                ),
                leftIndent=6,
            ),
            ListItem(
                Paragraph(
                    f'<b>Сумма по чекам:</b> {_format_currency(total_amount)} ₽',
                    styles['body'],
                ),
                leftIndent=6,
            ),
        ]

        for status_key, status_label in Receipt.STATUS_CHOICES:
            count = status_counter.get(status_label)
            if count:
                summary_items.append(
                    ListItem(
                        Paragraph(
                            f'<b>{escape(status_label)}:</b> {count}',
                            styles['body'],
                        ),
                        leftIndent=6,
                    )
                )

        elements.append(
            ListFlowable(
                summary_items,
                bulletType='bullet',
                bulletFontName='Roboto',
                bulletFontSize=8,
                bulletColor=colors.HexColor('#0B5394'),
                leftIndent=12,
            )
        )
    else:
        elements.append(
            Paragraph(
                'Чеки к отчету ещё не загружены.',
                styles['muted'],
            )
        )

    document.build(elements, onFirstPage=_build_footer, onLaterPages=_build_footer)
    return pdf_path
