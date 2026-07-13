from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ProjectProject(models.Model):
    _inherit = 'project.project'

    user_commercial_id = fields.Many2one(
        'hr.employee',
        string='Commercial Responsable',
        domain=[('is_consultant', '=', False)],
        required=True,
    )

    project_type = fields.Selection(
        [
            ('nouveau', 'Nouveau'),
            ('reprise', 'Reprise de projet'),
        ],
        default='nouveau',
        string='Type Projet',
    )

    project_category = fields.Selection(
        [
            ('implementation', 'Implémentation'),
            ('regie', 'Régie'),
            ('maintenance', 'Maintenance'),
        ],
        default='implementation',
        string='Catégorie',
    )

    eligible_budget = fields.Float(string='Budget Éligible HT')

    date_start_planned = fields.Date()
    date_end_planned = fields.Date()
    date_end_real = fields.Date()

    advance_received = fields.Boolean(string='Acompte Reçu')
    final_recovery_done = fields.Boolean(string='Recouvrement Final')
    timesheet_validated = fields.Boolean(string='Timesheets Validées')

    bonus_envelope = fields.Float(
        string='Enveloppe Primes Consultants',
        compute='_compute_bonus_envelope',
        store=True
    )

    allocation_mode = fields.Selection(
        [
            ('jh', 'Prorata JH'),
            ('manual', 'Pourcentage Manuel'),
        ],
        default='jh',
        required=True,
    )

    allocation_ids = fields.One2many(
        'veganet.project.allocation',
        'project_id',
    )

    commission_ids = fields.One2many(
        'veganet.project.commission',
        'project_id',
    )

  

    @api.depends('eligible_budget')
    def _compute_bonus_envelope(self):
        for rec in self:
            scale = self.env['veganet.commission.scale']._get_scale_for_budget(
                rec.eligible_budget
            )
            rec.bonus_envelope = scale.amount if scale else 0.0

    

    def _validate_manual_allocations(self):
        for project in self.filtered(lambda p: p.allocation_mode == 'manual'):
            if not project.allocation_ids:
                continue

            total = sum(project.allocation_ids.mapped('percentage_share'))

            if round(total, 2) != 100.0:
                raise UserError(_(
                    'Le projet « %s » : la somme des pourcentages doit être '
                    'égale à 100%% (actuel : %.2f%%).'
                ) % (project.name, total))



  

    def action_generate_commissions(self):
        Commission = self.env['veganet.project.commission']

        self._validate_manual_allocations()

        for project in self:

            if not project.user_commercial_id:
                raise UserError(_('Veuillez renseigner le commercial responsable.'))

            project.commission_ids.filtered(
                lambda l: l.state == 'draft'
            ).unlink()

            # COMMERCIAL
            Commission.create(project._prepare_commercial_commission_vals())

            # CONSULTANTS
            for allocation in project.allocation_ids:
                vals = project._prepare_consultant_bonus_vals(allocation)
                if vals:
                    Commission.create(vals)

        return True

    

    def _prepare_commercial_commission_vals(self):
        self.ensure_one()

        scale = self.env['veganet.commission.scale']._get_scale_for_budget(
            self.eligible_budget
        )

        amount = scale.amount if scale else 0.0

        if self.project_type == 'reprise':
            amount *= 0.5

        eligibility = self._get_commercial_eligibility_rate()

        return {
            'project_id': self.id,
            'employee_id': self.user_commercial_id.id,
            'commission_type': 'commercial',
            'amount_theoretical': amount,
            'eligibility_rate': eligibility,
            'penalty_rate': 0.0,
            'calculation_note': self._get_commercial_calculation_note(
                scale, eligibility
            ),
        }

    def _get_commercial_eligibility_rate(self):
        self.ensure_one()
        if self.final_recovery_done:
            return 1.0
        if self.advance_received:
            return 0.5
        return 0.0

    def _get_commercial_calculation_note(self, scale, eligibility):
        self.ensure_one()
        parts = ["Commission"]
        if scale:
            parts.append(f"Barème: {scale.amount}")
        if self.project_type == 'reprise':
            parts.append("Reprise (50%)")
        parts.append(f"Éligibilité: {eligibility * 100}%")
        return " | ".join(parts)

  

    def _prepare_consultant_bonus_vals(self, allocation):
        self.ensure_one()

        if not self.bonus_envelope:
            return False

        if not self.timesheet_validated:
            return False

        share = self._get_allocation_share_rate(allocation)

        penalty = self._get_delay_penalty_rate()

        amount = (self.bonus_envelope or 0.0) * share

        return {
            'project_id': self.id,
            'employee_id': allocation.consultant_id.id,
            'allocation_id': allocation.id,
            'commission_type': 'consultant',
            'amount_theoretical': amount,
            'eligibility_rate': 1.0,
            'penalty_rate': penalty,
            'calculation_note': _(
                "Prime consultant | %.2f%% | pénalité %.2f%%"
            ) % (
                share * 100,
                penalty * 100,
            ),
        }

    

    def _get_allocation_share_rate(self, allocation):
        self.ensure_one()

        if self.allocation_mode == 'manual':
            return allocation.percentage_share / 100.0 if allocation.percentage_share else 0.0

        total = sum(self.allocation_ids.mapped('jh_delivered'))

        if total <= 0:
            return 0.0

        return allocation.jh_delivered / total

   

    def _get_delay_penalty_rate(self):
        self.ensure_one()

        if (
            not self.date_end_planned
            or not self.date_end_real
            or self.date_end_real <= self.date_end_planned
        ):
            return 0.0

        days = (self.date_end_real - self.date_end_planned).days
        weeks = (days + 6) // 7

        return min(weeks * 0.05, 0.70)