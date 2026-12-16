from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestAuthOauthMigration(TransactionCase):
    def _provider(self, name):
        provider = self.env["auth.oauth.provider"].search([("name", "=", name)])
        self.assertTrue(provider, "test data missing")
        return provider

    def test_default_css_class(self):
        """
        Test that a provider with the v19 default CSS class gets the v20 default and
        that an own class stays
        """
        self.assertEqual(
            self._provider("OU20 default provider").css_class,
            "oi oi-fw text-primary",
        )
        self.assertEqual(
            self._provider("OU20 custom provider").css_class, "ou20_custom"
        )

    def test_icon_default(self):
        """
        Test that existing providers get the default icon
        """
        self.assertEqual(self._provider("OU20 default provider").icon, "login")
