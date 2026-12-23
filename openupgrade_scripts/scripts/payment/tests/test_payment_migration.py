from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestPaymentMigration(TransactionCase):
    def setUp(self):
        super().setUp()
        Provider = self.env["payment.provider"].with_context(active_test=False)
        self.live = Provider.search([("name", "=", "OU20 provider live")])
        self.test = Provider.search([("name", "=", "OU20 provider test")])
        self.assertTrue(self.live and self.test, "test data of the providers missing")
        self.Method = self.env["payment.method"].with_context(active_test=False)

    def test_provider_state(self):
        """
        Test that enabled and test providers stay active, in live or test
        mode, and that disabled providers of installed modules are archived
        while those of other modules stay listed
        """
        self.assertEqual((self.live.active, self.live.is_live), (True, True))
        self.assertEqual((self.test.active, self.test.is_live), (True, False))
        # new in v20, no v19 state: nobody enabled it, archived if its module is
        # installed, else it stays listed
        pay_on_invoice = self.env.ref("payment.payment_provider_pay_on_invoice")
        self.assertEqual(
            pay_on_invoice.active, pay_on_invoice.module_id.state == "uninstalled"
        )
        # disabled provider of an installed module (here without module)
        disabled = (
            self.env["payment.provider"]
            .with_context(active_test=False)
            .search([("name", "=", "OU20 provider disabled")])
        )
        self.assertFalse(disabled.active)
        method = self.Method.search([("code", "=", "ou20off")])
        self.assertEqual(method.provider_id, disabled)
        self.assertFalse(method.active)
        uninstalled = (
            self.env["payment.provider"]
            .with_context(active_test=False)
            .search([("module_id.state", "=", "uninstalled")])
        )
        self.assertTrue(uninstalled)
        self.assertTrue(all(uninstalled.mapped("active")))

    def test_method_per_provider(self):
        """
        Test that a method of several providers is split per provider, with
        its brands, and that the transaction uses the record of its provider
        """
        cards = self.Method.search([("code", "=", "ou20card")])
        brands = self.Method.search([("code", "=", "ou20brand")])
        self.assertEqual(cards.provider_id, self.live | self.test)
        # active in v19, the providers are enabled: the records stay active
        self.assertTrue(all((cards | brands).mapped("active")))
        self.assertEqual(len(cards), 2)
        self.assertEqual(len(brands), 2)
        for brand in brands:
            self.assertEqual(brand.primary_payment_method_id.code, "ou20card")
            self.assertEqual(
                brand.primary_payment_method_id.provider_id, brand.provider_id
            )
        transaction = self.env["payment.transaction"].search(
            [("reference", "=", "OU20-TX-1")]
        )
        self.assertEqual(transaction.payment_method_id.code, "ou20card")
        self.assertEqual(transaction.payment_method_id.provider_id, self.test)
        brands_off = self.Method.search([("code", "=", "ou20brandoff")])
        # a brand switched off in v19 stays off for every provider
        self.assertEqual(len(brands_off), 2)
        self.assertFalse(any(brands_off.mapped("active")))
        self.assertEqual(
            self.live.payment_method_ids,
            (cards | brands | brands_off).filtered(
                lambda m: m.provider_id == self.live
            ),
        )

    def test_no_method_without_provider(self):
        """
        Test that methods of uninstalled providers are gone, that provider_id
        is NOT NULL and that the payment module keeps no method xmlids
        """
        self.env.cr.execute(
            """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = 'payment_method' AND column_name = 'provider_id'
            """
        )
        self.assertEqual(self.env.cr.fetchone()[0], "NO")
        self.assertFalse(
            self.env["ir.model.data"].search_count(
                [("module", "=", "payment"), ("model", "=", "payment.method")]
            )
        )


@openupgrade_test
class TestPaymentMigrationCrons(TransactionCase):
    """The state after the end-migration (post_install)"""

    test_tags = {"openupgrade", "post_install"}

    def test_crons(self):
        """
        Test that the crons that post-process transactions and confirm paid
        wire transfers are active when there are providers for them, archived or not
        """
        Provider = self.env["payment.provider"].with_context(active_test=False)
        # the providers of the test data have no module
        self.assertTrue(Provider.search_count([("module_id", "=", False)]))
        self.assertTrue(self.env.ref("payment.post_processing_cron").active)
        cron = self.env.ref(
            "account_payment_custom.cron_auto_confirm_paid_wire_transfer_txs", False
        )
        if not cron:
            self.skipTest("account_payment_custom is not installed")
        self.assertEqual(
            cron.active,
            bool(
                # an archived provider counts, unarchiving does not enable the cron
                Provider.search_count([("custom_mode", "=", "wire_transfer")])
            ),
        )
