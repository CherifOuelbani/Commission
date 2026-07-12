from odoo import _, fields, models
from odoo.exceptions import UserError


class VeganetCommissionRefuseWizard(models.TransientModel):
    _name = 'veganet.commission.refuse.wizard'
    _description = 'Refus motivé de commission'

    commission_ids = fields.Many2many(
        'veganet.project.commission',
        string='Commissions',
        required=True,
    )

    refusal_reason = fields.Text(
        string='Motif du refus',
        required=True,
    )

    def action_refuse(self):
        self.ensure_one()
        if not self.refusal_reason.strip():
            raise UserError(_('Veuillez saisir un motif de refus.'))

        invalid = self.commission_ids.filtered(lambda r: r.state != 'verified')
        if invalid:
            raise UserError(
                _('Seules les commissions au statut « Vérifié » peuvent être refusées.')
            )

        self.commission_ids.write({
            'state': 'draft',
            'refusal_reason': self.refusal_reason,
        })
        return {'type': 'ir.actions.act_window_close'}
