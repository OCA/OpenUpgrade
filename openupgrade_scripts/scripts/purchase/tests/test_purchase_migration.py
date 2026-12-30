from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestPurchaseMigration(TransactionCase):
    def _order(self, reference):
        return self.env["purchase.order"].search([("partner_ref", "=", reference)])

    def _line(self, order, name):
        return order.order_line.filtered(lambda line: line.name == name)

    def test_line_unit(self):
        """The unit of a line stays (product_uom_id renamed to uom_id)"""
        order = self._order("OU20 confirmed")
        self.assertEqual(
            self._line(order, "OU20 bolts in dozens").uom_id,
            self.env.ref("uom.product_uom_dozen"),
        )
        self.assertEqual(
            self._line(order, "OU20 bolts in units").uom_id,
            self.env.ref("uom.product_uom_unit"),
        )
        self.assertFalse(self._line(order, "OU20 section").uom_id)

    def test_price_unit_product_uom(self):
        """The unit price per unit of the product is stored, like the compute"""
        order = self._order("OU20 confirmed")
        dozens = self._line(order, "OU20 bolts in dozens")
        self.assertAlmostEqual(dozens.price_unit_product_uom, 10.0)
        self.assertAlmostEqual(
            self._line(order, "OU20 bolts in units").price_unit_product_uom, 11.0
        )
        self.assertEqual(self._line(order, "OU20 section").price_unit_product_uom, 0)
        # same value as the v20 compute
        stored = dozens.price_unit_product_uom
        dozens._compute_price_unit_product_uom()
        self.assertAlmostEqual(dozens.price_unit_product_uom, stored)

    def test_qty_to_invoice_raw(self):
        order = self._order("OU20 confirmed")
        self.assertEqual(
            self._line(order, "OU20 bolts in dozens").qty_to_invoice_raw, 2
        )
        self.assertEqual(self._line(order, "OU20 bolts in units").qty_to_invoice_raw, 5)

    def test_document_tax_mode(self):
        for reference in ("OU20 confirmed", "OU20 draft"):
            order = self._order(reference)
            self.assertEqual(
                order.document_tax_mode,
                order.company_id.account_price_include or "tax_excluded",
            )

    def test_non_deductible_tax(self):
        """Lines with a non deductible tax have its amount, the others 0"""
        order = self._order("OU20 confirmed")
        self.assertAlmostEqual(
            self._line(order, "OU20 bolts in dozens").non_deductible_tax, 12.0
        )
        self.assertAlmostEqual(
            self._line(order, "OU20 bolts in units").non_deductible_tax, 2.75
        )
        self.assertAlmostEqual(order.amount_untaxed, 295.0)
        self.assertAlmostEqual(order.amount_total, 324.5)
        draft = self._order("OU20 draft")
        self.assertTrue(draft.order_line.filtered("product_id"))
        for line in draft.order_line:
            self.assertEqual(line.non_deductible_tax, 0)

    def test_noupdate_changes(self):
        """
        Test that the noupdate changes of the templates are loaded and the
        outdated translation of the changed subject is gone (the module's v20
        translations are loaded after the migration script)
        """
        template = self.env.ref("purchase.email_template_edi_purchase")
        self.assertIn("Request for Quotation", template.subject)
        for xml_id in (
            "purchase.email_template_edi_purchase",
            "purchase.email_template_edi_purchase_done",
            "purchase.email_template_edi_purchase_reminder",
        ):
            self.assertEqual(
                self.env.ref(xml_id).email_layout_xmlid,
                "mail.mail_notification_layout_with_responsible_signature",
            )
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT subject->>'fr_FR' FROM mail_template WHERE id=%s",
            (template.id,),
        )
        self.assertNotIn("OU20 translation", self.env.cr.fetchone()[0] or "")

    def test_report_filter(self):
        """A saved filter of the report uses the new name of the unit"""
        saved = self.env["ir.filters"].search([("name", "=", "OU20 purchase report")])
        dozen = self.env.ref("uom.product_uom_dozen")
        self.assertEqual(saved.domain, f"[('uom_id', '=', {dozen.id})]")
        self.assertEqual(
            saved.context, "{'group_by': ['uom_id'], 'pivot_measures': ['__count']}"
        )
