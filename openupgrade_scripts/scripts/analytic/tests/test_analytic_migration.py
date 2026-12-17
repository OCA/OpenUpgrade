from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestAnalyticMigration(TransactionCase):
    def test_distribution_model_without_distribution(self):
        """
        Test that distribution models without distribution stay, with an empty
        distribution, and the others keep theirs
        """
        partners = self.env["res.partner"].search(
            [("name", "=like", "OU20 analytic partner %")]
        )
        self.assertEqual(len(partners), 2, "test data of the distribution missing")
        Model = self.env["account.analytic.distribution.model"]
        empty = Model.search([("partner_id.name", "=", "OU20 analytic partner empty")])
        self.assertEqual(len(empty), 1)
        self.assertFalse(empty.analytic_distribution)
        model = Model.search(
            [("partner_id.name", "=", "OU20 analytic partner distribution")]
        )
        account = self.env["account.analytic.account"].search(
            [("name", "=", "OU20 analytic account")]
        )
        self.assertEqual(model.analytic_distribution, {str(account.id): 100})
        self.env.cr.execute(
            "SELECT count(*) FROM account_analytic_distribution_model "
            "WHERE analytic_distribution IS NULL"
        )
        self.assertFalse(self.env.cr.fetchone()[0])

    def test_project_plan_name(self):
        """Test that the project plan renamed by the users keeps its name"""
        plan = self.env.ref("analytic.analytic_plan_projects")
        self.assertEqual(plan.with_context(lang="en_US").name, "OU20 projects")
