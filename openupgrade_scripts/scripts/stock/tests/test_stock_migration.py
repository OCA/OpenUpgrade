from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestStockMigration(TransactionCase):
    def _scrap(self, origin):
        return self.env["stock.move"].search(
            [("is_scrap", "=", True), ("origin", "=", origin)]
        )

    def _tag(self, name):
        return self.env["stock.scrap.reason.tag"].search([("name", "=", name)])

    def _picking_type(self, name):
        return self.env["stock.picking.type"].search([("name", "=", name)])

    def test_scrap_done(self):
        """The move of a done scrap is a scrap move with the tags of the scrap"""
        move = self._scrap("OU20 scrap done")
        self.assertEqual(len(move), 1)
        self.assertEqual(move.state, "done")
        self.assertEqual(move.quantity, 2)
        self.assertFalse(move.should_replenish_scrapped)
        self.assertEqual(
            move.scrap_reason_tag_ids, self._tag("OU20 red") | self._tag("OU20 short")
        )
        self.assertTrue(move.reference)
        self.assertEqual(move.location_dest_id.usage, "inventory")
        self.assertIn(move, self.env["stock.move"].search([("is_scrap", "=", True)]))

    def test_scrap_draft(self):
        """A draft scrap becomes a draft scrap move with the quantity as demand"""
        move = self._scrap("OU20 scrap draft")
        self.assertEqual(len(move), 1)
        self.assertEqual(move.state, "draft")
        self.assertEqual(move.uom_id, self.env.ref("uom.product_uom_dozen"))
        self.assertEqual(move.product_uom_qty, 3)
        self.assertEqual(move.product_qty, 36)
        self.assertEqual(move.quantity, 0)
        self.assertFalse(move.move_line_ids)
        self.assertTrue(move.should_replenish_scrapped)
        self.assertEqual(move.scrap_reason_tag_ids, self._tag("OU20 invalid"))
        self.assertEqual(move.location_dest_id.usage, "inventory")
        self.assertEqual(move.location_id.usage, "internal")
        # it can be scrapped in v20; replenishing needs a route for the product,
        # which depends on the installed modules (purchase, mrp) and their data,
        # not on the migration
        move.should_replenish_scrapped = False
        move.quantity = 1
        move.action_scrap()
        self.assertEqual(move.state, "done")
        self.assertTrue(move.reference)

    def test_scrap_draft_picking(self):
        """A draft scrap of a picking keeps the picking name as origin, not the
        picking itself, which would turn back into a draft"""
        picking = self.env["stock.picking"].search(
            [("partner_id.name", "=", "OU20 lot customer")]
        )
        move = self.env["stock.move"].search(
            [
                ("is_scrap", "=", True),
                ("state", "=", "draft"),
                ("product_id.name", "=", "OU20 lot"),
            ]
        )
        self.assertEqual(len(move), 1)
        self.assertFalse(move.picking_id)
        self.assertEqual(move.origin, picking.name)
        picking._compute_state()
        self.assertEqual(picking.state, "done")

    def test_scrap_chatter(self):
        """Messages and attachments of a scrap stay with its move"""
        move = self._scrap("OU20 scrap done")
        message = self.env["mail.message"].search(
            [("body", "ilike", "OU20 scrap note")]
        )
        self.assertEqual(len(message), 1)
        self.assertEqual((message.model, message.res_id), ("stock.move", move.id))
        attachment = self.env["ir.attachment"].search(
            [("name", "=", "ou20_scrap_done.txt")]
        )
        self.assertEqual(
            (attachment.res_model, attachment.res_id), ("stock.move", move.id)
        )
        self.assertFalse(
            self.env["mail.message"].search_count([("model", "=", "stock.scrap")])
        )

    def test_scrap_reason_tag_color(self):
        """Hex colors become integers, anything else the v20 default"""
        self.assertEqual(self._tag("OU20 red").color, 0xFF0000)
        self.assertEqual(self._tag("OU20 short").color, 0xAABBCC)
        self.assertEqual(self._tag("OU20 invalid").color, 0x3C3C3C)
        self.assertEqual(self._tag("OU20 default").color, 0x3C3C3C)
        self.assertEqual(self._tag("OU20 empty").color, 0x3C3C3C)

    def test_quantity_product_uom(self):
        """The quantity of a move in the unit of the product is filled"""
        move = self.env["stock.move"].search([("origin", "=", "OU20 dozens")])
        self.assertEqual(move.quantity, 2)
        self.assertEqual(move.quantity_product_uom, 24)
        self.assertEqual(
            move.move_line_ids.uom_id, self.env.ref("uom.product_uom_dozen")
        )

    def test_forecasted_location(self):
        """The final location of a move is its forecasted location"""
        move = self.env["stock.move"].search([("origin", "=", "OU20 final location")])
        self.assertEqual(
            move.forecasted_location_id, self.env.ref("stock.stock_location_customers")
        )

    def test_tracking(self):
        """'none' is no tracking in v20, products that aren't storable have none"""
        templates = self.env["product.template"]
        untracked = templates.search([("name", "=", "OU20 untracked")])
        self.assertFalse(untracked.tracking)
        self.assertEqual(untracked.store_by, "quantity")
        lot_product = templates.search([("name", "=", "OU20 lot")])
        self.assertEqual(lot_product.tracking, "lot")
        consumable = templates.search([("name", "=", "OU20 consumable")])
        self.assertFalse(consumable.tracking)
        self.env.cr.execute(
            "SELECT 1 FROM product_template WHERE tracking = 'none' LIMIT 1"
        )
        self.assertFalse(self.env.cr.fetchone())

    def test_lot_partner_ids(self):
        """The customers of a lot are stored, without partners of another company"""
        lot = self.env["stock.lot"].search([("name", "=", "OU20-LOT-1")])
        self.assertEqual(lot.partner_ids.mapped("name"), ["OU20 lot customer"])

    def test_allocation_report(self):
        """The reception report flag becomes the allocation report flag where a
        user had the reception report group, here by a group implying it"""
        picking_type = self._picking_type("OU20 reception")
        self.assertTrue(picking_type.auto_show_allocation_report)

    def test_product_label_format(self):
        """The v19 product label formats are mapped to the v20 ones"""
        self.assertEqual(
            self._picking_type("OU20 dymo labels").product_label_format,
            "barcode_dymo_price",
        )
        self.assertEqual(
            self._picking_type("OU20 zpl labels").product_label_format,
            "barcode_zpl_normal_price",
        )
        self.assertEqual(
            self._picking_type("OU20 reception").product_label_format,
            "barcode_2x7_price",
        )
        self.env.cr.execute(
            """
            SELECT 1 FROM stock_picking_type
            WHERE product_label_format IN %s LIMIT 1
            """,
            (
                (
                    "dymo",
                    "2x7xprice",
                    "4x7xprice",
                    "4x12",
                    "4x12xprice",
                    "zpl",
                    "zplxprice",
                ),
            ),
        )
        self.assertFalse(self.env.cr.fetchone())

    def test_picking_policy(self):
        """The shipping policy of the sales settings is the company policy"""
        # sale_stock is loaded after stock: look for its field in the database
        if not self.env["ir.model.fields"].search_count(
            [("model", "=", "sale.order"), ("name", "=", "picking_policy")]
        ):
            self.skipTest("sale_stock was not installed")
        other_company = self.env["res.company"].search(
            [("name", "=", "OU20 stock company")]
        )
        self.assertEqual(other_company.picking_policy, "direct")
        for company in self.env["res.company"].search([]) - other_company:
            self.assertEqual(company.picking_policy, "one")
        self.assertFalse(
            self.env["ir.default"].search(
                [
                    ("field_id.model", "=", "sale.order"),
                    ("field_id.name", "=", "picking_policy"),
                ]
            )
        )

    def test_picking_batch_group(self):
        """Batch transfers stay available where they were installed"""
        if not self.env["stock.picking.batch"].search(
            [("description", "=", "OU20 batch")]
        ):
            self.skipTest("stock_picking_batch was not installed")
        self.assertIn(
            self.env.ref("stock.group_stock_picking_batch"),
            self.env.ref("base.group_user").all_implied_ids,
        )

    def test_wave_sequence(self):
        """The wave sequence of stock_picking_batch is gone"""
        self.assertFalse(
            self.env.ref("stock.seq_picking_wave", raise_if_not_found=False)
        )

    def test_noupdate_changes(self):
        """The noupdate changes are loaded"""
        digest = self.env.ref("digest.digest_digest_default")
        self.assertTrue(digest.kpi_stock_delivery_count)
        self.assertTrue(digest.kpi_stock_receipt_count)
        template = self.env.ref("stock.mail_template_data_delivery_confirmation")
        self.assertEqual(template.email_layout_xmlid, "mail.mail_notification_light")
        self.assertIn("in_store", template.body_html)
