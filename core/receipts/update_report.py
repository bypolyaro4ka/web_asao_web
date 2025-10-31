from core.jira.update_data.update_issue_description import update_issue_description


def update_report(report, total, user=None, update_payment_task=False):
    report.expense = total
    report.save(update_fields=['expense'])
    if update_payment_task:
        report.update_payment_task(user)
    else:
        update_issue_description(report.key, f'Сумма чеков: {total} ₽')
