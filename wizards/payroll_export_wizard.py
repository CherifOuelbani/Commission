import base64
import csv
import io
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import _, fields, models
from odoo.exceptions import UserError


class VeganetPayrollExportWizard(models.TransientModel):
    _name = 'veganet.payroll.export.wizard'
    _description = 'Export Paie Commissions et Primes'

    period_month = fields.Date(
        string='Période',
        required=True,
        default=lambda self: date.today().replace(day=1),
    )

    state_filter = fields.Selection(
        [
            ('approved', 'Approuvées uniquement'),
            ('approved_paid', 'Approuvées et payées'),
        ],
        default='approved_paid',
        required=True,
    )

    file_data = fields.Binary(string='Fichier', readonly=True)
    file_name = fields.Char(string='Nom du fichier', readonly=True)

    def _get_period_bounds(self):
        self.ensure_one()
        start = self.period_month.replace(day=1)
        end = start + relativedelta(months=1, days=-1)
        return start, end

    def _get_commission_domain(self):
        self.ensure_one()
        start, end = self._get_period_bounds()
        states = ['approved', 'paid'] if self.state_filter == 'approved_paid' else ['approved']
        return [
            ('state', 'in', states),
            ('payroll_period', '>=', start),
            ('payroll_period', '<=', end),
        ]

    def _get_commission_lines(self):
        return self.env['veganet.project.commission'].search(
            self._get_commission_domain(),
            order='commission_type, employee_id, project_id',
        )

    def action_export_excel(self):
        self.ensure_one()
        lines = self._get_commission_lines()
        if not lines:
            raise UserError(_('Aucune commission validée pour cette période.'))

        output = io.StringIO()
        writer = csv.writer(output, delimiter=';')
        writer.writerow([
            'Bénéficiaire',
            'Projet',
            'Type',
            'Montant théorique',
            'Coef. éligibilité',
            'Pénalité',
            'Montant final',
            'État',
            'Période paie',
        ])
        for line in lines:
            writer.writerow([
                line.employee_id.name,
                line.project_id.name,
                dict(line._fields['commission_type'].selection).get(line.commission_type),
                line.amount_theoretical,
                line.eligibility_rate,
                line.penalty_rate,
                line.amount_final,
                dict(line._fields['state'].selection).get(line.state),
                line.payroll_period,
            ])

        content = output.getvalue().encode('utf-8-sig')
        filename = 'commissions_paie_%s.csv' % self.period_month.strftime('%Y_%m')

        self.write({
            'file_data': base64.b64encode(content),
            'file_name': filename,
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_export_pdf(self):
        self.ensure_one()
        lines = self._get_commission_lines()
        if not lines:
            raise UserError(_('Aucune commission validée pour cette période.'))

        return self.env.ref(
            'veganet_commission.action_report_payroll_commission'
        ).report_action(lines, data={
            'period_month': self.period_month.strftime('%B %Y'),
            'doc_ids': lines.ids,
        })
