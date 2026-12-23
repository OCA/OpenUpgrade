from odoo.tests import TransactionCase, tagged

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
@tagged("post_install", "-at_install")
class TestPointOfSaleMigration(TransactionCase):
    def test_product_category_pos_is_kept(self):
        """
        The "PoS" product category is not part of the data of 19.0 anymore, but
        it is still used by products and by a category of the user: it must be
        kept (as a plain category, without external identifier) with its
        products and its children.
        """
        self.assertFalse(
            self.env.ref("point_of_sale.product_category_pos", raise_if_not_found=False)
        )
        product = self.env["product.template"].search(
            [("name", "=", "Test product in PoS category")]
        )
        self.assertEqual(len(product), 1)
        pos_category = product.categ_id
        self.assertEqual(pos_category.name, "PoS")
        user_category = self.env["product.category"].search(
            [("name", "=", "Test user PoS subcategory")]
        )
        self.assertEqual(user_category.parent_id, pos_category)
        user_product = self.env["product.template"].search(
            [("name", "=", "Test product in user PoS subcategory")]
        )
        self.assertEqual(user_product.categ_id, user_category)
