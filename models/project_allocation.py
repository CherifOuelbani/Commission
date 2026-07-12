from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProjectAllocation(models.Model):
    _name = 'veganet.project.allocation'
    _description = 'Affectation Consultant Projet'
    _rec_name = 'consultant_id'

    project_id = fields.Many2one(
        'project.project',
        required=True,
        ondelete='cascade',
    )

    consultant_id = fields.Many2one(
        'hr.employee',
        string='Consultant',
        domain=[('is_consultant', '=', True)],
        required=True,
    )

   
    
    DEFAULT_HOURS_PER_JH = 8.0

    jh_delivered = fields.Float(
        string='JH Réalisés',
        compute='_compute_jh_delivered',
        store=False, 
        digits=(16, 2),
        help="Nombre de JH réalisés, calculé automatiquement depuis les feuilles de temps validées.",
    )

    @api.depends('project_id', 'consultant_id')
    def _compute_jh_delivered(self):
        hours_per_jh = float(self.env['ir.config_parameter'].sudo().get_param('veganet_commission.hours_per_jh', default=self.DEFAULT_HOURS_PER_JH))
        if hours_per_jh <= 0:
            hours_per_jh = self.DEFAULT_HOURS_PER_JH

        Timesheet = self.env['account.analytic.line']
        has_validated_field = 'validated' in Timesheet._fields

        for rec in self:
            if not rec.project_id or not rec.consultant_id:
                rec.jh_delivered = 0.0
                continue
            
            domain = [
                ('project_id', '=', rec.project_id.id),
                ('employee_id', '=', rec.consultant_id.id),
            ]
            if has_validated_field:
                domain.append(('validated', '=', True))
            
            timesheets = Timesheet.search(domain)
            total_hours = sum(timesheets.mapped('unit_amount'))
            
            rec.jh_delivered = total_hours / hours_per_jh

    percentage_share = fields.Float(
        string='Pourcentage (%)',
        compute='_compute_percentage_share',
        store=False,
        digits=(16, 2),
    )

   

    @api.depends('jh_delivered', 'project_id', 'project_id.allocation_ids')
    def _compute_percentage_share(self):
        for rec in self:
            if not rec.project_id:
                rec.percentage_share = 0.0
                continue

            total_jh = sum(rec.project_id.allocation_ids.mapped('jh_delivered'))
            rec.percentage_share = (
                (rec.jh_delivered / total_jh) * 100 if total_jh > 0 else 0.0
            )

 

    @api.constrains('consultant_id')
    def _check_is_consultant(self):
        for rec in self:
            if rec.consultant_id and not rec.consultant_id.is_consultant:
                raise ValidationError(
                    "L'employé « %s » n'est pas un consultant." % rec.consultant_id.name
                )

    @api.constrains('project_id', 'consultant_id')
    def _check_duplicate_consultant(self):
        for rec in self:
            if not rec.project_id or not rec.consultant_id:
                continue
            duplicate = self.search([
                ('id', '!=', rec.id),
                ('project_id', '=', rec.project_id.id),
                ('consultant_id', '=', rec.consultant_id.id),
            ])
            if duplicate:
                raise ValidationError(
                    "Le consultant « %s » est déjà affecté à ce projet." % rec.consultant_id.name
                )