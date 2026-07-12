from odoo import api, models, fields

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    is_consultant = fields.Boolean(
        string='Est un consultant',
        default=False,
        compute='_compute_is_consultant',
        store=True,
        readonly=False,
        help="Cochez cette case si l'employé est un consultant.",
    )

    @api.depends('job_id', 'job_id.name', 'job_title')
    def _compute_is_consultant(self):
        for rec in self:
            is_consultant_val = False
            if rec.job_id and 'consultant' in (rec.job_id.name or '').lower():
                is_consultant_val = True
            elif rec.job_title and 'consultant' in rec.job_title.lower():
                is_consultant_val = True
            
            rec.is_consultant = is_consultant_val or rec.is_consultant or False
