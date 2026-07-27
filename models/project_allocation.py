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

    jh_delivered = fields.Float(
        string='JH Réalisés',
        digits=(16, 2),
        default=0.0,
        help="Nombre de Jours-Homme réalisés par le consultant sur ce projet (saisie manuelle).",
    )

    percentage_share = fields.Float(
        string='Pourcentage (%)',
        compute='_compute_percentage_share',
        store=False,
        digits=(16, 2),
    )

    @api.depends('jh_delivered', 'project_id', 'project_id.allocation_ids',
                 'project_id.allocation_ids.jh_delivered')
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