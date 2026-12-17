from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestStockAccountMigration(TransactionCase):
    def _entry(self, ref):
        return self.env["account.move"].search([("ref", "=", ref)])

    def _product(self, name):
        return self.env["product.product"].search([("name", "=", name)])

    def test_valuation_lines_by_product(self):
        """The lines of a valuation entry point to the move of their product"""
        entry = self._entry("OU20 valuation single")
        for line in entry.line_ids:
            self.assertEqual(line.stock_move_id.product_id, line.product_id)
            self.assertEqual(line.stock_move_id.account_move_id, entry)
        move = entry.line_ids.stock_move_id.filtered(
            lambda m: m.product_id.name == "OU20 valued A"
        )
        self.assertEqual(len(move.invoice_line_ids), 2)

    def test_valuation_lines_by_amount(self):
        """Lines of an entry with several moves of the product are linked by
        amount where the moves differ in value"""
        entry = self._entry("OU20 valuation by amount")
        self.assertEqual(len(entry.line_ids.stock_move_id), 2)
        for line in entry.line_ids:
            self.assertAlmostEqual(line.stock_move_id.value, abs(line.balance))
        for move in entry.line_ids.stock_move_id:
            self.assertEqual(
                sorted(move.invoice_line_ids.mapped("balance")),
                [-move.value, move.value],
            )

    def test_valuation_lines_equal_value(self):
        """Lines of an entry with several moves of the product and equal value
        stay unlinked"""
        entry = self._entry("OU20 valuation equal")
        self.assertFalse(entry.line_ids.stock_move_id)

    def test_product_value_history(self):
        """Cost changes have the old and the new cost"""
        product = self._product("OU20 costed")
        values = self.env["product.value"].search(
            [("product_id", "=", product.id), ("move_id", "=", False)],
            order="date, id",
        )
        # the product was created with cost 8, then changed to 10 and 12
        self.assertEqual(values.mapped("new_cost"), [8, 10, 12])
        self.assertEqual(values.mapped("old_cost"), [0, 8, 10])

    def test_product_value_lots(self):
        """Cost changes of a lot have the cost before of the same lot"""
        product = self._product("OU20 lot valued")
        for lot_name, costs in (("OU20 lot 1", [5, 6]), ("OU20 lot 2", [7, 8])):
            values = self.env["product.value"].search(
                [("product_id", "=", product.id), ("lot_id.name", "=", lot_name)],
                order="date, id",
            )
            self.assertEqual(values.mapped("new_cost"), costs)
            self.assertEqual(values.mapped("old_cost"), [0, costs[0]])

    def test_inventory_closing_posted_on_its_date(self):
        """A closing posted on its date closes at the instant it was posted, and
        is the last closing of v20"""
        closing = self._entry("OU20 closing")
        self.assertTrue(closing.inventory_closing)
        # when the entry was posted, as v19 read it from the state tracking
        self.env.cr.execute(
            """
            SELECT tv.create_date
            FROM mail_tracking_value tv
            JOIN mail_message mm ON mm.id = tv.mail_message_id
            JOIN ir_model_fields imf ON imf.id = tv.field_id
            WHERE mm.model = 'account.move' AND mm.res_id = %s
            AND imf.model = 'account.move' AND imf.name = 'state'
            ORDER BY tv.id DESC LIMIT 1
            """,
            (closing.id,),
        )
        row = self.env.cr.fetchone()
        self.assertTrue(row, "state change of the closing not tracked")
        self.assertEqual(closing.closing_datetime, row[0].replace(microsecond=0))
        self.assertEqual(closing.company_id._get_last_closing_move(), closing)

    def test_inventory_closing_dated_before(self):
        """A closing posted after its date closes at the end of its date"""
        closing = self._entry("OU20 closing past")
        self.assertTrue(closing.inventory_closing)
        self.assertEqual(
            closing.closing_datetime,
            closing.company_id._to_datetime_upper_bound(closing.date).replace(
                microsecond=0
            ),
        )


@openupgrade_test
class TestStockAccountMigrationEnd(TransactionCase):
    """Steps of the end-migration, checked once all modules are loaded"""

    test_tags = {"openupgrade", "post_install"}

    def _product(self, name):
        return self.env["product.product"].search([("name", "=", name)])

    def test_product_value_move(self):
        """Value changes of a move in dozens have the product of the move, the
        value before, the quantity in the unit of the product and unit costs in
        the unit of the move"""
        move = self.env["stock.move"].search([("origin", "=", "OU20 valuation dozen")])
        values = self.env["product.value"].search(
            [("move_id", "=", move.id)], order="date, id"
        )
        self.assertEqual(values.product_id, self._product("OU20 valued B"))
        self.assertEqual(values.mapped("new_value"), [120, 144])
        # before the first change: the computed value, 12 units at cost 9
        self.assertEqual(values.mapped("old_value"), [108, 120])
        self.assertEqual(values.mapped("quantity"), [12, 12])
        self.assertEqual(values.mapped("new_cost"), [120, 144])
        self.assertEqual(values.mapped("old_cost"), [108, 120])
