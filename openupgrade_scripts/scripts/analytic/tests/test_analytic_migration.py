from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestAnalyticMigration(TransactionCase):
    def test_distribution_model_without_distribution(self):
        """
        Test that distribution models without distribution are removed and the
        others stay
        """
        partners = self.env["res.partner"].search(
            [("name", "=like", "OU20 analytic partner %")]
        )
        self.assertEqual(len(partners), 2, "test data of the distribution missing")
        models = self.env["account.analytic.distribution.model"].search(
            [("partner_id", "in", partners.ids)]
        )
        self.assertEqual(
            models.partner_id.mapped("name"), ["OU20 analytic partner distribution"]
        )
        account = self.env["account.analytic.account"].search(
            [("name", "=", "OU20 analytic account")]
        )
        self.assertEqual(models.analytic_distribution, {str(account.id): 100})

    def test_project_plan_name(self):
        """Test that the project plan has its v20 name"""
        plan = self.env.ref("analytic.analytic_plan_projects")
        self.assertEqual(plan.with_context(lang="en_US").name, "Project Plan")
