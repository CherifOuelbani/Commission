from odoo import api, models


class PayrollCommissionReport(models.AbstractModel):
    _name = 'report.veganet_commission.report_payroll_commission'
    _description = 'Rapport paie commissions'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}

        commission_ids = docids or data.get('doc_ids', [])

        docs = self.env['veganet.project.commission'].browse(commission_ids)

        return {
            'doc_ids': docs.ids,
            'doc_model': 'veganet.project.commission',
            'docs': docs,
            'period_label': data.get('period_month', ''),
            'total_amount': sum(docs.mapped('amount_final')),
        }