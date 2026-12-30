# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
import logging

from openupgradelib import openupgrade
from psycopg2 import sql

_logger = logging.getLogger(__name__)

_deleted_xmlids = [
    # v19 stock_picking_batch (merged into stock): waves have no own sequence anymore
    "stock.seq_picking_wave",
]


def stock_scrap_done_moves(env):
    """
    A v20 scrap is a stock.move with is_scrap. The move of a done v19 scrap
    already exists (scrap_id); flag it and take over the replenish option.
    Its reference is the scrap name already (v19 compute).
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE stock_move sm
        SET is_scrap = TRUE,
            should_replenish_scrapped = ss.should_replenish,
            reference = COALESCE(sm.reference, ss.name)
        FROM stock_scrap ss
        WHERE sm.scrap_id = ss.id
        AND (sm.is_scrap IS NOT TRUE
            OR sm.should_replenish_scrapped IS DISTINCT FROM ss.should_replenish)
        """,
    )


def stock_scrap_draft_moves(env):
    """
    A draft v19 scrap has no move yet. Create a draft scrap move with the scrap
    quantity as demand. No move line: in v20 a move line with a quantity
    reserves stock (and makes the move assigned), which a draft v19 scrap never
    did. The scrap views show the quantity, not the demand, so these drafts show
    0: the quantity is entered again when the scrap is confirmed, lot, package
    and owner of the draft are chosen then as well (they stay in stock_scrap).
    The move gets no picking: a picking computes its state from all its moves,
    scrap moves included, and a lasting draft move would turn it into a draft
    (v20 confirms a scrap of a picking right away). The picking name goes to
    origin, like v19 did for the scrap move. The old scrap id is kept in
    scrap_id, which makes this idempotent.
    """
    env.cr.execute("SELECT digits FROM decimal_precision WHERE name = 'Product Unit'")
    row = env.cr.fetchone()
    digits = row[0] if row else 2
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO stock_move (
            scrap_id, is_scrap, state, company_id, product_id, uom_id,
            product_uom_qty, product_qty, quantity, quantity_product_uom,
            location_id, location_dest_id, origin, priority, date,
            should_replenish_scrapped, procure_method, sequence,
            propagate_cancel, picked, additional, is_inventory,
            create_uid, create_date, write_uid, write_date
        )
        SELECT
            ss.id, TRUE, 'draft', ss.company_id, ss.product_id, ss.product_uom_id,
            ss.scrap_qty,
            ROUND(
                CASE
                    WHEN ss.product_uom_id = pt.uom_id THEN ss.scrap_qty
                    ELSE ss.scrap_qty * scrap_uom.factor / product_uom.factor
                END,
                %(digits)s
            ),
            0, 0,
            ss.location_id, ss.scrap_location_id, COALESCE(ss.origin, sp.name), '0',
            COALESCE(ss.date_done, ss.create_date, NOW() AT TIME ZONE 'UTC'),
            ss.should_replenish, 'make_to_stock', 10,
            TRUE, FALSE, FALSE, FALSE,
            ss.create_uid, ss.create_date, ss.write_uid, ss.write_date
        FROM stock_scrap ss
        JOIN product_product pp ON pp.id = ss.product_id
        JOIN product_template pt ON pt.id = pp.product_tmpl_id
        JOIN uom_uom scrap_uom ON scrap_uom.id = ss.product_uom_id
        JOIN uom_uom product_uom ON product_uom.id = pt.uom_id
        LEFT JOIN stock_picking sp ON sp.id = ss.picking_id
        WHERE ss.state = 'draft'
        AND NOT EXISTS (SELECT 1 FROM stock_move sm WHERE sm.scrap_id = ss.id)
        """,
        {"digits": digits},
    )
    env.cr.execute(
        """
        SELECT ss.state, ARRAY_AGG(ss.id ORDER BY ss.id) FROM stock_scrap ss
        WHERE NOT EXISTS (SELECT 1 FROM stock_move sm WHERE sm.scrap_id = ss.id)
        GROUP BY ss.state
        """
    )
    for state, ids in env.cr.fetchall():
        _logger.warning(
            "stock.scrap in state %s without a move, not migrated: %s", state, ids
        )


def stock_scrap_reason_tags(env):
    """The reason tags of a scrap go to its move(s)"""
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO stock_move_stock_scrap_reason_tag_rel
            (stock_move_id, stock_scrap_reason_tag_id)
        SELECT DISTINCT sm.id, rel.stock_scrap_reason_tag_id
        FROM stock_scrap_stock_scrap_reason_tag_rel rel
        JOIN stock_move sm ON sm.scrap_id = rel.stock_scrap_id
        ON CONFLICT DO NOTHING
        """,
    )


def stock_scrap_references(env):
    """
    Messages, followers, activities, attachments and xmlids of a scrap move to
    its move. Without this, deleting the obsolete model at the end of the
    update would delete the chatter of all scraps. Only while the old model
    is still known (merge_models needs its ir.model record).
    """
    env.cr.execute("SELECT 1 FROM ir_model WHERE model = 'stock.scrap'")
    if not env.cr.fetchone():
        return
    # openupgradelib (3.14) gives None instead of '' for references without a
    # model id column on v20, which merge_models can't format (fixed by a pending
    # openupgradelib change; drop this once it is released)
    original = openupgrade.get_many2one_references

    def get_many2one_references(cr):
        return [(m, r, n, i or "") for m, r, n, i in original(cr)]

    openupgrade.get_many2one_references = get_many2one_references
    try:
        openupgrade.merge_models(env.cr, "stock.scrap", "stock.move", "scrap_id")
    finally:
        openupgrade.get_many2one_references = original


def stock_lot_partner_ids(env):
    """
    stock.lot#partner_ids is a stored many2many in v20, filled with the partner
    of an outgoing picking when a lot leaves in it. Fill it from the done move
    lines of outgoing pickings, without partners of another company (v20 drops
    them as well). v19 computed the field and also followed the lots consumed
    in productions (produce_line_ids); v20 doesn't, neither does this.
    With stock_dropshipping, the partner of a dropship is its dropship address,
    which the post-migration of stock_dropshipping adds: dropships are left out
    here.
    """
    dropship = sql.SQL("")
    if openupgrade.is_module_installed(env.cr, "stock_dropshipping"):
        dropship = sql.SQL(
            """
            AND NOT EXISTS (
                SELECT 1 FROM stock_location src, stock_location dest
                WHERE src.id = sp.location_id AND dest.id = sp.location_dest_id
                AND (src.usage = 'supplier'
                    OR (src.usage = 'transit' AND src.company_id IS NULL))
                AND (dest.usage = 'customer'
                    OR (dest.usage = 'transit' AND dest.company_id IS NULL))
            )"""
        )
    openupgrade.logged_query(
        env.cr,
        sql.SQL(
            """
        INSERT INTO res_partner_stock_lot_rel (stock_lot_id, res_partner_id)
        SELECT DISTINCT sml.lot_id, sp.partner_id
        FROM stock_move_line sml
        JOIN stock_move sm ON sm.id = sml.move_id
        JOIN stock_picking sp ON sp.id = sm.picking_id
        JOIN stock_picking_type spt ON spt.id = sp.picking_type_id
        JOIN stock_lot sl ON sl.id = sml.lot_id
        JOIN res_partner rp ON rp.id = sp.partner_id
        WHERE sml.state = 'done'
        AND spt.code = 'outgoing'
        AND (rp.company_id IS NULL OR sl.company_id IS NULL
            OR rp.company_id = sl.company_id){}
        ON CONFLICT DO NOTHING
        """
        ).format(dropship),
    )


def res_company_picking_policy(env):
    """
    The shipping policy was a default of sale.order#picking_policy (setting of
    sale_stock) and is a company field in v20, which also feeds the default of
    sale orders. Take over the default of each company (or the global one) and
    drop these defaults, else they would keep overriding the company field.
    Defaults of single users or with a condition stay.
    """
    env.cr.execute(
        """
        SELECT d.id, d.company_id, d.json_value
        FROM ir_default d
        JOIN ir_model_fields f ON f.id = d.field_id
        WHERE f.model = 'sale.order' AND f.name = 'picking_policy'
        AND d.user_id IS NULL AND d.condition IS NULL
        """
    )
    rows = env.cr.fetchall()
    if not rows:
        return
    policies = {}
    for _id, company_id, json_value in rows:
        try:
            value = json.loads(json_value)
        except (TypeError, ValueError):
            continue
        if value in ("direct", "one"):
            policies[company_id] = value
    if None in policies:
        openupgrade.logged_query(
            env.cr,
            "UPDATE res_company SET picking_policy = %s",
            (policies.pop(None),),
        )
    for company_id, value in policies.items():
        openupgrade.logged_query(
            env.cr,
            "UPDATE res_company SET picking_policy = %s WHERE id = %s",
            (value, company_id),
        )
    openupgrade.logged_query(
        env.cr,
        "DELETE FROM ir_default WHERE id IN %s",
        (tuple(row[0] for row in rows),),
    )


def stock_picking_batch_group(env):
    """
    Batch transfers were the module stock_picking_batch in v19 (merged into
    stock) and are behind the setting group stock.group_stock_picking_batch in
    v20. Enable the setting where the module was installed: then records that
    only it had in v19 are still there (renamed into stock by the merge, deleted
    at the end of the update).
    """
    env.cr.execute(
        """
        SELECT 1 FROM ir_model_data
        WHERE module IN ('stock', 'stock_picking_batch')
        AND name IN ('stock_picking_wave_menu', 'stock_picking_wave_tree')
        """
    )
    if env.cr.fetchone():
        env.ref("base.group_user")._apply_group(
            env.ref("stock.group_stock_picking_batch")
        )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "stock", "20.0.1.1/noupdate_changes.xml")
    openupgrade.delete_record_translations(
        env.cr, "stock", ["mail_template_data_delivery_confirmation"], ["body_html"]
    )
    stock_scrap_done_moves(env)
    stock_scrap_draft_moves(env)
    stock_scrap_reason_tags(env)
    stock_scrap_references(env)
    stock_lot_partner_ids(env)
    res_company_picking_policy(env)
    stock_picking_batch_group(env)
    openupgrade.delete_records_safely_by_xml_id(env, _deleted_xmlids)
