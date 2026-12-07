from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestPointOfSaleMigration(TransactionCase):
    def test_payment_method_type(self):
        """
        Test that payment methods are stored with the type v19 computed
        """
        methods = (
            self.env["pos.payment.method"].with_context(active_test=False).search([])
        )
        self.assertTrue(methods)
        for method in methods:
            journal_type = method.journal_id.type
            self.assertEqual(
                method.type,
                journal_type if journal_type in ("cash", "bank") else "pay_later",
            )

    def test_payment_method_custom_image(self):
        """
        Test that the image uploaded in v19 is the custom image now
        """
        method = self.env.ref("point_of_sale.cash_payment_method_furniture")
        self.assertTrue(method.custom_image)
        self.assertEqual(bytes(method.image), bytes(method.custom_image))

    def test_journals(self):
        """
        Test that configurations use their invoice journal and that POSS is a sale
        journal, so closing a session doesn't try to create another one
        """
        config = self.env.ref("point_of_sale.pos_config_main")
        self.assertEqual(config.journal_id.type, "sale")
        self.assertNotEqual(config.journal_id.code, "POSS")
        journal = self.env["account.journal"].search(
            [("code", "=", "POSS"), ("company_id", "=", config.company_id.id)]
        )
        self.assertEqual(journal.type, "sale")
        self.assertEqual(
            self.env["account.journal"]
            .with_company(config.company_id)
            ._ensure_company_account_journal(),
            journal,
        )

    def test_closed_sessions(self):
        """
        Test that sessions closed in v19 keep their closing entry
        """
        for xmlid in (
            "point_of_sale.pos_closed_session_1",
            "point_of_sale.pos_closed_session_2",
        ):
            session = self.env.ref(xmlid)
            self.assertEqual(session.state, "closed")
            self.assertEqual(len(session.sale_move_ids), 1)
            self.assertEqual(session.sale_move_ids.journal_id.code, "POSS")

    def test_config(self):
        """
        Test renamed fields, printers and closing mode of configurations
        """
        config = self.env.ref("point_of_sale.pos_config_main")
        self.assertTrue(config.use_header_or_footer)
        self.assertTrue(config.use_order_printer)
        self.assertTrue(config.preparation_devices)
        preparation_printer = config.preparation_printer_ids.filtered(
            lambda printer: printer.name == "OpenUpgrade v20 preparation printer"
        )
        self.assertEqual(preparation_printer.printer_ip, "192.168.1.60")
        self.assertEqual(preparation_printer.use_type, "preparation")
        receipt_printer = config.receipt_printer_ids
        self.assertEqual(receipt_printer.printer_ip, "192.168.1.50")
        self.assertEqual(receipt_printer.use_type, "receipt")
        self.assertTrue(receipt_printer.use_cashdrawer)
        self.assertEqual(config.session_closing_mode, "closing")

    def test_default_partner(self):
        """
        Test that configurations use the partner of the data file, and that no other
        one was created
        """
        partner = self.env.ref("point_of_sale.default_session_closing_partner")
        configs = self.env["pos.config"].with_context(active_test=False).search([])
        self.assertEqual(configs.default_partner_id, partner)
        self.assertFalse(partner.company_id)
        self.assertEqual(
            self.env["res.partner"]
            .with_context(active_test=False)
            .search_count([("name", "=", "Odoo POS")]),
            1,
        )

    def test_pos_bill_name(self):
        """
        Test that bills without name get their value as name
        """
        bill = self.env["pos.bill"].search([("value", "=", 7.25)])
        self.assertEqual(bill.name, "7.25")

    def test_payment_currency_rate(self):
        """
        Test that payments are stored with the rate of their order
        """
        payments = self.env["pos.payment"].search([])
        self.assertTrue(payments)
        for payment in payments:
            self.assertEqual(payment.currency_rate, payment.pos_order_id.currency_rate)


@openupgrade_test
class TestPointOfSaleMigrationPosStock(TransactionCase):
    # pos_stock is installed after point_of_sale
    test_tags = {"post_install"}

    def test_pack_lot(self):
        """
        Test that lots of order lines are kept, the model is in pos_stock now
        """
        lot = self.env["pos.pack.operation.lot"].search(
            [("lot_name", "=", "OpenUpgrade v20 lot")]
        )
        self.assertTrue(lot.pos_order_line_id)
