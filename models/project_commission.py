from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class ProjectCommission(models.Model):
    _name = 'veganet.project.commission'
    _description = 'Commission et Prime'
    _inherit = ['mail.thread']
    _order = 'project_id, commission_type, employee_id'
    _rec_name = 'employee_id'

    project_id = fields.Many2one(
        'project.project',
        required=True,
        ondelete='cascade',
    )

    employee_id = fields.Many2one(
        'hr.employee',
        required=True,
    )

    allocation_id = fields.Many2one(
        'veganet.project.allocation',
        string='Affectation',
        ondelete='cascade',
    )

    commission_type = fields.Selection(
        [
            ('commercial', 'Commission Commercial'),
            ('consultant', 'Prime Consultant'),
        ],
        required=True,
    )

    amount_theoretical = fields.Float(
        string='Montant Théorique',
        digits=(16, 2),
    )

    eligibility_rate = fields.Float(
        string='Coefficient Éligibilité',
        default=1.0,
    )

    penalty_rate = fields.Float(
        string='Pénalité Retard',
        default=0.0,
    )

    amount_final = fields.Float(
        string='Montant Final',
        compute='_compute_amount_final',
        store=True,
        digits=(16, 2),
    )

    calculation_note = fields.Text(
        string='Traçabilité du Calcul',
        readonly=True,
    )

    refusal_reason = fields.Text(
        string='Motif de refus',
        readonly=True,
        tracking=True,
    )

    payroll_period = fields.Date(
        string='Période de paie',
        readonly=True,
        tracking=True,
    )

    state = fields.Selection(
        [
            ('draft', 'Brouillon'),
            ('verified', 'Vérifié'),
            ('approved', 'Approuvé'),
            ('paid', 'Payé'),
        ],
        default='draft',
        tracking=True,
        required=True,
    )

    create_date_display = fields.Datetime(
        string="Date de génération",
        related='create_date',
        store=False,
    )

    currency_id = fields.Many2one(
        'res.currency',
        related='project_id.company_id.currency_id',
        readonly=True,
    )

    employee_department_id = fields.Many2one(
        'hr.department',
        string='Pôle / Département',
        related='employee_id.department_id',
        store=True,
        readonly=True,
    )

    is_frozen = fields.Boolean(
        compute='_compute_is_frozen',
    )

    @api.depends('state')
    def _compute_is_frozen(self):
        for rec in self:
            rec.is_frozen = rec.state == 'paid'

    @api.depends('amount_theoretical', 'eligibility_rate', 'penalty_rate')
    def _compute_amount_final(self):
        for rec in self:
            rec.amount_final = (
                rec.amount_theoretical
                * rec.eligibility_rate
                * (1 - rec.penalty_rate)
            )

    @api.constrains('eligibility_rate', 'penalty_rate')
    def _check_rates(self):
        for rec in self:
            if rec.eligibility_rate < 0 or rec.eligibility_rate > 1:
                raise ValidationError(
                    _("Le coefficient d'éligibilité doit être entre 0 et 1.")
                )

            if rec.penalty_rate < 0 or rec.penalty_rate > 0.30:
                raise ValidationError(
                    _("La pénalité doit être entre 0% et 30%.")
                )

    @api.constrains('amount_theoretical')
    def _check_amount(self):
        for rec in self:
            if rec.amount_theoretical < 0:
                raise ValidationError(
                    _("Le montant théorique ne peut pas être négatif.")
                )

    def write(self, vals):
        frozen = self.filtered(lambda r: r.state == 'paid')
        if frozen and set(vals.keys()) - {'message_follower_ids', 'message_ids'}:
            raise UserError(
                _('Les commissions payées sont figées et ne peuvent plus être modifiées.')
            )
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda r: r.state == 'paid'):
            raise UserError(
                _('Les commissions payées ne peuvent pas être supprimées.')
            )
        return super().unlink()

    def action_verify(self):
        self.filtered(lambda r: r.state == 'draft').write({'state': 'verified'})

    def action_approve(self):
        to_approve = self.filtered(lambda r: r.state == 'verified')
        if not to_approve:
            return
        period = fields.Date.context_today(self).replace(day=1)
        to_approve.write({
            'state': 'approved',
            'payroll_period': period,
            'refusal_reason': False,
        })

    def action_approve_all(self):
        return self.filtered(lambda r: r.state == 'verified').action_approve()

    def action_mark_paid(self):
        self.filtered(lambda r: r.state == 'approved').write({'state': 'paid'})

    def action_reset_to_draft(self):
        not_paid = self.filtered(lambda r: r.state != 'paid')
        not_paid.write({'state': 'draft'})

    def action_open_refuse_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Refuser la commission'),
            'res_model': 'veganet.commission.refuse.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_commission_ids': [(6, 0, self.ids)],
            },
        }

    def action_open_bulk_refuse_wizard(self):
        verified = self.filtered(lambda r: r.state == 'verified')
        if not verified:
            raise UserError(_('Aucune commission vérifiée à refuser.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Refus motivé'),
            'res_model': 'veganet.commission.refuse.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_commission_ids': [(6, 0, verified.ids)],
            },
        }


class VeganetCommissionScale(models.Model):
    _name = 'veganet.commission.scale'
    _description = 'Barème Commission Commerciale'
    _order = 'budget_min'

    name = fields.Char(required=True)

    budget_min = fields.Float(required=True)
    budget_max = fields.Float()

    amount = fields.Float(
        required=True,
        digits=(16, 2),
    )

    active = fields.Boolean(default=True)

    @api.constrains('budget_min', 'budget_max', 'amount')
    def _check_values(self):
        for rec in self:
            if rec.budget_min < 0:
                raise ValidationError(_("Budget minimum invalide."))

            if rec.budget_max and rec.budget_max < rec.budget_min:
                raise ValidationError(_("Budget max doit être > budget min."))

            if rec.amount <= 0:
                raise ValidationError(_("Montant commission invalide."))

    def _get_scale_for_budget(self, budget):
        return self.search([
            ('active', '=', True),
            ('budget_min', '<=', budget),
            '|',
            ('budget_max', '=', 0.0),
            ('budget_max', '>=', budget),
        ], order='budget_min desc', limit=1)
