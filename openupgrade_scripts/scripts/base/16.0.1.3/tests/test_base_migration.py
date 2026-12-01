from odoo.tests import TransactionCase


class TestBaseMigration(TransactionCase):
    def test_company_registry(self):
        """Make sure we copy res.company#company_registry to res.partner#company_registry"""
        self.assertEqual(self.env.ref("base.main_company").company_registry, "424242")

    def test_translations(self):
        """
        We have a DB with French translations as v15 test db,
        check its translations have been converted correctly
        """
        title_mister = self.env.ref("base.res_partner_title_mister")
        self.assertEqual(title_mister.name, "Mister")
        self.assertEqual(title_mister.with_context(lang="fr_FR").name, "Monsieur")

    def test_ir_actions_translations(self):
        """The name and help of ir.actions.* records keep their translations.

        Their columns become jsonb keeping only en_US, and the pre-migration
        excludes them from the generic translation migration.
        """
        action = self.env["ir.actions.server"].search(
            [("name", "=", "OpenUpgrade Test Action")], limit=1
        )
        self.assertTrue(action, "The test server action is missing")
        action_fr = action.with_context(lang="fr_FR")
        self.assertEqual(action_fr.name, "Action de test OpenUpgrade")
        self.assertIn("Aide OpenUpgrade", action_fr.help)
        cron = self.env["ir.cron"].search(
            [("ir_actions_server_id", "=", action.id)], limit=1
        )
        self.assertTrue(cron, "The test scheduled action is missing")
        self.assertEqual(
            cron.with_context(lang="fr_FR").name, "Action de test OpenUpgrade"
        )

    def test_partner_bank_unique_number(self):
        """The same account for a partner in two companies is deduplicated."""
        bank_accounts = (
            self.env["res.partner.bank"]
            .with_context(active_test=False)
            .search([("partner_id.name", "=", "OpenUpgrade Test Partner")])
        )
        self.assertEqual(len(bank_accounts), 1)
        # the active account is kept and takes over the xmlid of the removed one
        self.assertTrue(bank_accounts.active)
        self.assertEqual(
            self.env.ref("__openupgrade_test__.openupgrade_test_bank_account"),
            bank_accounts,
        )
        # company_id is the partner company in v16, and this partner has none
        self.assertFalse(bank_accounts.company_id)
        # the accounts of two partners of a company keep their shared number
        shared = self.env["res.partner.bank"].search(
            [("sanitized_acc_number", "=", "OPENUPGRADESHAREDACCOUNT")]
        )
        self.assertEqual(len(shared), 2)
        self.assertEqual(shared.company_id, self.env.ref("base.main_company"))
