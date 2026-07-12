from datetime import date

from odoo.exceptions import ValidationError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVeganetCommission(TransactionCase):
    def setUp(self):
        super().setUp()
        self.commercial = self.env['hr.employee'].create({'name': 'Commercial Test'})
        self.consultant_a = self.env['hr.employee'].create({
            'name': 'Consultant A',
            'is_consultant': True,
        })
        self.consultant_b = self.env['hr.employee'].create({
            'name': 'Consultant B',
            'is_consultant': True,
        })

    
    def _create_timesheet(self, project, employee, hours):
        vals = {
            'name': 'Timesheet %s' % employee.name,
            'project_id': project.id,
            'employee_id': employee.id,
            'unit_amount': hours,
        }
        if 'validated' in self.env['account.analytic.line']._fields:
            vals['validated'] = True
        return self.env['account.analytic.line'].create(vals)

    def test_standard_project_commission(self):
        project = self.env['project.project'].create({
            'name': 'Projet Standard',
            'user_commercial_id': self.commercial.id,
            'project_type': 'nouveau',
            'project_category': 'implementation',
            'eligible_budget': 20000,
            'advance_received': True,
            'final_recovery_done': True,
        })
        project.action_generate_commissions()

        commission = project.commission_ids.filtered(
            lambda l: l.commission_type == 'commercial'
        )
        self.assertEqual(len(commission), 1)
        self.assertEqual(commission.amount_theoretical, 750)
        self.assertEqual(commission.amount_final, 750)

    def test_reprise_project_commission(self):
        project = self.env['project.project'].create({
            'name': 'Projet Reprise',
            'user_commercial_id': self.commercial.id,
            'project_type': 'reprise',
            'project_category': 'implementation',
            'eligible_budget': 20000,
            'final_recovery_done': True,
        })
        project.action_generate_commissions()

        commission = project.commission_ids.filtered(
            lambda l: l.commission_type == 'commercial'
        )
        self.assertEqual(commission.amount_theoretical, 375)
        self.assertEqual(commission.amount_final, 375)

    def test_consultant_bonus_with_delay_penalty(self):
        """JH calculés depuis les timesheets : A=32h (4 JH), B=48h (6 JH) → ratio 40/60"""
        project = self.env['project.project'].create({
            'name': 'Projet Avec Retard',
            'user_commercial_id': self.commercial.id,
            'eligible_budget': 10000,
            'bonus_envelope': 1000,
            'timesheet_validated': True,
            'date_end_planned': date(2026, 6, 1),
            'date_end_real': date(2026, 6, 9),
        })

        
        self._create_timesheet(project, self.consultant_a, 32.0)  # 32h → 4 JH
        self._create_timesheet(project, self.consultant_b, 48.0)  # 48h → 6 JH

        alloc_a = self.env['veganet.project.allocation'].create({
            'project_id': project.id,
            'consultant_id': self.consultant_a.id,
        })
        alloc_b = self.env['veganet.project.allocation'].create({
            'project_id': project.id,
            'consultant_id': self.consultant_b.id,
        })

       
        self.assertAlmostEqual(alloc_a.jh_delivered, 4.0, places=1)
        self.assertAlmostEqual(alloc_b.jh_delivered, 6.0, places=1)

        project.action_generate_commissions()

        bonuses = project.commission_ids.filtered(
            lambda l: l.commission_type == 'consultant'
        )
        self.assertEqual(len(bonuses), 2)
        self.assertEqual(sum(bonuses.mapped('amount_theoretical')), 1000)
        self.assertEqual(sum(bonuses.mapped('amount_final')), 900)

    def test_manual_percentage_mode_validates_100(self):
        """En mode pourcentage manuel, action_generate_commissions refuse si total ≠ 100%"""
        project = self.env['project.project'].create({
            'name': 'Projet Manuel',
            'user_commercial_id': self.commercial.id,
            'allocation_mode': 'manual',
            'bonus_envelope': 500,
            'timesheet_validated': True,
        })
        
        self.env['veganet.project.allocation'].create({
            'project_id': project.id,
            'consultant_id': self.consultant_a.id,
        })
        self.env['veganet.project.allocation'].create({
            'project_id': project.id,
            'consultant_id': self.consultant_b.id,
        })

       
        with self.assertRaises(UserError):
            project.action_generate_commissions()

    def test_paid_commission_is_frozen(self):
        project = self.env['project.project'].create({
            'name': 'Projet Figé',
            'user_commercial_id': self.commercial.id,
            'eligible_budget': 10000,
            'advance_received': True,
            'final_recovery_done': True,
        })
        project.action_generate_commissions()
        commission = project.commission_ids[0]
        commission.write({'state': 'verified'})
        commission.action_approve()
        commission.action_mark_paid()

        with self.assertRaises(Exception):
            commission.write({'amount_theoretical': 999})

        with self.assertRaises(Exception):
            commission.unlink()

    def test_workflow_approval_sets_payroll_period(self):
        project = self.env['project.project'].create({
            'name': 'Projet Workflow',
            'user_commercial_id': self.commercial.id,
            'eligible_budget': 10000,
            'advance_received': True,
            'final_recovery_done': True,
        })
        project.action_generate_commissions()
        commission = project.commission_ids[0]
        commission.action_verify()
        commission.action_approve()

        self.assertEqual(commission.state, 'approved')
        self.assertTrue(commission.payroll_period)

    def test_consultant_constraint(self):
        """Un non-consultant ne peut pas être affecté à un projet."""
        non_consultant = self.env['hr.employee'].create({
            'name': 'Non Consultant',
            'is_consultant': False,
        })
        project = self.env['project.project'].create({
            'name': 'Projet Constraint',
            'user_commercial_id': self.commercial.id,
        })
        with self.assertRaises(ValidationError):
            self.env['veganet.project.allocation'].create({
                'project_id': project.id,
                'consultant_id': non_consultant.id,
            })

    def test_duplicate_consultant_constraint(self):
        """Un même consultant ne peut pas être affecté deux fois au même projet."""
        project = self.env['project.project'].create({
            'name': 'Projet Double',
            'user_commercial_id': self.commercial.id,
        })
        self.env['veganet.project.allocation'].create({
            'project_id': project.id,
            'consultant_id': self.consultant_a.id,
        })
        with self.assertRaises(ValidationError):
            self.env['veganet.project.allocation'].create({
                'project_id': project.id,
                'consultant_id': self.consultant_a.id,
            })

    def test_auto_is_consultant(self):
        """Un employé dont le poste contient 'consultant' est automatiquement marqué consultant."""
        job = self.env['hr.job'].create({'name': 'Consultant Technique'})
        emp_job = self.env['hr.employee'].create({
            'name': 'Employé par Poste',
            'job_id': job.id,
        })
        self.assertTrue(emp_job.is_consultant)

        emp_title = self.env['hr.employee'].create({
            'name': 'Employé par Titre',
            'job_title': 'Senior Consultant',
        })
        self.assertTrue(emp_title.is_consultant)

    def test_jh_computed_from_timesheets(self):
        """Vérifie que jh_delivered est bien calculé depuis les heures réelles des timesheets."""
        project = self.env['project.project'].create({
            'name': 'Projet JH Auto',
            'user_commercial_id': self.commercial.id,
        })
        self._create_timesheet(project, self.consultant_a, 16.0)  # 16h → 2 JH (à 8h/j)
        
        alloc = self.env['veganet.project.allocation'].create({
            'project_id': project.id,
            'consultant_id': self.consultant_a.id,
        })
        self.assertAlmostEqual(alloc.jh_delivered, 2.0, places=1)

       
        self._create_timesheet(project, self.consultant_a, 8.0)  # +8h → total 3 JH
        alloc._compute_jh_delivered()
        self.assertAlmostEqual(alloc.jh_delivered, 3.0, places=1)
