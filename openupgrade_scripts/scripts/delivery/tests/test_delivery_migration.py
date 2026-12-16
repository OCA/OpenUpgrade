from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestDeliveryMigration(TransactionCase):
    def test_cash_on_delivery(self):
        """The cash on delivery method belongs to its provider, which redirects
        with the generic form of v20"""
        provider = self.env.ref("delivery.payment_provider_cod")
        method = self.env.ref("delivery.payment_method_cash_on_delivery")
        self.assertEqual(method.provider_id, provider)
        self.assertIn(method, provider.payment_method_ids)
        self.assertEqual(
            provider.redirect_form_view_id,
            self.env.ref("payment.generic_redirect_form"),
        )

    def test_cash_on_delivery_state_kept(self):
        """The noupdate changes don't override the v19 state of the provider:
        in test mode it isn't live, and it stays published"""
        provider = self.env.ref("delivery.payment_provider_cod")
        self.assertTrue(provider.active)
        self.assertFalse(provider.is_live)
        self.assertTrue(provider.is_published)
