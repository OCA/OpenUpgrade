from odoo.tests import TransactionCase, tagged

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestAccountTaxPythonMigration(TransactionCase):
    def test_taxes(self):
        """
        Test that unmigratable taxes are disabled, and migrateable migrated
        """
        AccountTax = self.env["account.tax"].with_context(active_test=False)
        tax_with_deprecated_field = AccountTax.search(
            [("name", "=", "ou18 test tax with deprecated field")]
        )
        self.assertTrue(tax_with_deprecated_field.active)
        tax_with_statement = AccountTax.search(
            [("name", "=", "ou18 test tax with statement")]
        )
        self.assertFalse(tax_with_statement.active)
        tax_migrated = AccountTax.search(
            [("name", "=", "ou18 test tax to be migrated")]
        )
        self.assertTrue(tax_migrated.active)
        self.assertEqual(tax_migrated.formula, "base * 0.42")
        tax_with_syntax_error = AccountTax.search(
            [("name", "=", "ou18 test tax with syntax error")]
        )
        self.assertFalse(tax_with_syntax_error.active)
        tax_with_record_field = AccountTax.search(
            [("name", "=", "ou18 test tax with record field")]
        )
        self.assertTrue(tax_with_record_field.active)
        self.assertEqual(tax_with_record_field.formula, "product.list_price * 0.42")


@tagged("-at_install", "post_install")
@openupgrade_test
class TestAccountTaxPythonEndMigration(TransactionCase):
    def test_taxes(self):
        """
        Test that unmigratable taxes are disabled, and migrateable migrated
        """
        AccountTax = self.env["account.tax"].with_context(active_test=False)
        tax_with_dotted_path = AccountTax.search(
            [("name", "=", "ou18 test tax with dotted path field")]
        )
        self.assertFalse(tax_with_dotted_path.active)
        self.assertEqual(
            tax_with_dotted_path.formula, "product.product_tmpl_id.list_price * 0.42"
        )
