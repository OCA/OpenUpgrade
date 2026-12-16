from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestSaleMigration(TransactionCase):
    def _delivery_company(self):
        stored = self.env["ir.config_parameter"].get_str(
            "openupgrade_test_sale.delivery_company"
        )
        self.assertTrue(stored, "test data of the invoicing policy missing")
        return self.env["res.company"].browse(int(stored))

    def test_action_model_changed(self):
        """
        Test that the former window action was replaced by the server action
        """
        action = self.env.ref("sale.action_accrued_revenue_entry_sale_order_line")
        self.assertEqual(action._name, "ir.actions.server")
        self.assertEqual(
            self.env["ir.model.data"].search_count(
                [
                    ("module", "=", "sale"),
                    ("name", "=", "action_accrued_revenue_entry_sale_order_line"),
                ]
            ),
            1,
        )

    def test_sale_delay_company_dependent(self):
        """
        Test that sale_delay keeps its v19 value in every company that can use
        the product, including branches of the product's company, and that a
        value equal to the company's fallback is not stored
        """
        templates = self.env["product.template"].search(
            [("name", "=like", "OU20 sale_delay %")]
        )
        if not templates and not self.env["ir.module.module"].search_count(
            [("name", "=", "stock"), ("state", "in", ("installed", "to upgrade"))]
        ):
            self.skipTest("stock is not installed")
        self.assertEqual(len(templates), 3, "test data of sale_delay missing")
        companies = self.env["res.company"].with_context(active_test=False).search([])
        branch = companies.filtered(lambda c: c.name == "OU20 sale_delay branch")
        shared = templates.filtered(lambda t: t.name.endswith("shared"))
        zero = templates.filtered(lambda t: t.name.endswith("zero"))
        own = templates.filtered(lambda t: t.name.endswith("company"))
        own_companies = companies.filtered(
            lambda c: c.parent_path.startswith(own.company_id.parent_path)
        )
        for company in companies:
            self.assertEqual(shared.with_company(company).sale_delay, 7)
            self.assertEqual(zero.with_company(company).sale_delay, 0)
        for company in own_companies:
            self.assertEqual(own.with_company(company).sale_delay, 3)
        self.env.cr.execute(
            "SELECT id, sale_delay FROM product_template WHERE id IN %s",
            (tuple(templates.ids),),
        )
        raw = dict(self.env.cr.fetchall())
        # 0 is only stored where the fallback differs (default of the branch)
        self.assertEqual(raw[zero.id] or {}, {str(c.id): 0 for c in branch})
        self.assertEqual(raw[own.id], {str(c.id): 3 for c in own_companies})
        self.assertEqual(raw[shared.id], {str(c.id): 7 for c in companies})

    def test_reinvoice_policy(self):
        """Test that expense_policy is kept as reinvoice_policy"""
        product = self.env["product.template"].search(
            [("name", "=", "OU20 reinvoice at cost")]
        )
        self.assertTrue(product, "test data of the reinvoice policy missing")
        self.assertEqual(product.reinvoice_policy, "cost")

    def test_invoice_policy_empty(self):
        """
        Test that an empty invoicing policy gets the v19 default of the
        product's company
        """
        product = self.env["product.template"].search(
            [("name", "=", "OU20 invoice policy empty")]
        )
        self.assertTrue(product, "test data of the empty invoicing policy missing")
        self.assertEqual(product.invoice_policy, "delivery")

    def test_prepayment_without_online_payment(self):
        """
        Test that orders without online payment in v19 do not ask for a
        prepayment in v20, and that the others keep it
        """
        orders = self.env["sale.order"].search(
            [
                (
                    "client_order_ref",
                    "in",
                    ("OU20 no online payment", "OU20 online payment"),
                )
            ]
        )
        self.assertEqual(len(orders), 2, "test data of the prepayment missing")
        percent = {o.client_order_ref: o.prepayment_percent for o in orders}
        self.assertEqual(
            percent, {"OU20 no online payment": 0.0, "OU20 online payment": 0.5}
        )
        no_payment = orders.filtered(
            lambda o: o.client_order_ref == "OU20 no online payment"
        )
        self.assertFalse(no_payment._has_to_be_paid())

    def test_section_fields(self):
        """Test that the section lines have quantity 1 in units"""
        line = self.env["sale.order.line"].search([("name", "=", "OU20 section")])
        self.assertTrue(line, "test data of the section line missing")
        self.assertEqual(line.section_qty, 1.0)
        self.assertEqual(line.section_uom_id, self.env.ref("uom.product_uom_unit"))

    def test_document_tax_mode(self):
        """Test that orders get the tax mode of their company"""
        self.assertFalse(
            self.env["sale.order"].search_count([("document_tax_mode", "=", False)])
        )
        order = self.env["sale.order"].search(
            [("client_order_ref", "=", "OU20 tax included")]
        )
        self.assertTrue(order, "test data of the tax mode missing")
        self.assertEqual(order.document_tax_mode, "tax_included")

    def test_company_settings(self):
        """
        Test that the default invoicing policy and the automatic invoicing
        became company settings, and that the v19 defaults and parameter are
        gone
        """
        delivery_company = self._delivery_company()
        companies = self.env["res.company"].with_context(active_test=False).search([])
        for company in companies:
            self.assertEqual(
                company.sale_invoice_policy,
                "delivery" if company == delivery_company else "order",
                company.name,
            )
            self.assertTrue(company.sale_automatic_invoice, company.name)
        self.assertFalse(
            self.env["ir.default"].search_count(
                [
                    ("field_id.model", "=", "product.template"),
                    ("field_id.name", "=", "invoice_policy"),
                    ("user_id", "=", False),
                    ("condition", "=", False),
                ]
            )
        )
        self.assertFalse(
            self.env["ir.config_parameter"]
            .sudo()
            .search_count([("key", "=", "sale.automatic_invoice")])
        )
        self.assertTrue(self.env.ref("sale.send_invoice_cron").active)
        # new products follow the company setting
        product = (
            self.env["product.template"]
            .with_company(delivery_company)
            .create({"name": "OU20 new product", "type": "service"})
        )
        self.assertEqual(product.invoice_policy, "delivery")

    def test_noupdate_mail_templates(self):
        """Test that the changed v20 mail templates are loaded"""
        template = self.env.ref("sale.email_template_edi_sale")
        self.assertIn("client_order_ref", template.subject)
