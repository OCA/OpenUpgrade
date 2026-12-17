# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from openupgradelib import openupgrade

from odoo import fields

_logger = logging.getLogger(__name__)


def account_move_line_stock_move_id(env):
    """
    v20 links each line of a valuation entry to its stock move and corrects an
    entry by the balance of these lines when the value of the move changes.
    Without the link, a revaluation of a v19 move would book its full value
    again. v19 linked the entry only (stock.move#account_move_id, one entry for
    the moves of a company and partner validated together); its lines carry the
    product and the value of the move as it was booked.

    Lines are linked by product where the entry has one move of that product.
    Where it has several, they are linked by amount, if that is unambiguous:
    each move matches exactly one debit and one credit line of its value, and
    each line exactly one move. Moves of equal value, or whose value changed
    after the entry was booked, can't be told apart: their lines stay unlinked
    and the entries are logged. A later revaluation of such a move books its
    full value again.
    """
    openupgrade.logged_query(
        env.cr,
        """
        WITH single AS (
            SELECT MIN(id) AS id, account_move_id, product_id
            FROM stock_move
            WHERE account_move_id IS NOT NULL
            GROUP BY account_move_id, product_id
            HAVING COUNT(*) = 1
        )
        UPDATE account_move_line aml
        SET stock_move_id = single.id
        FROM single
        WHERE aml.move_id = single.account_move_id
        AND aml.product_id = single.product_id
        AND aml.stock_move_id IS NULL
        """,
    )
    openupgrade.logged_query(
        env.cr,
        """
        WITH several AS (
            SELECT account_move_id, product_id
            FROM stock_move
            WHERE account_move_id IS NOT NULL
            GROUP BY account_move_id, product_id
            HAVING COUNT(*) > 1
        ), moves AS (
            SELECT sm.id, sm.account_move_id, sm.product_id, sm.value,
                cur.rounding
            FROM stock_move sm
            JOIN several s ON s.account_move_id = sm.account_move_id
                AND s.product_id = sm.product_id
            JOIN res_company rc ON rc.id = sm.company_id
            JOIN res_currency cur ON cur.id = rc.currency_id
        ), lines AS (
            SELECT aml.id, aml.move_id, aml.product_id, aml.balance
            FROM account_move_line aml
            JOIN several s ON s.account_move_id = aml.move_id
                AND s.product_id = aml.product_id
            WHERE aml.stock_move_id IS NULL
        ), pairs AS (
            SELECT l.id AS line_id, m.id AS stock_move_id, l.move_id,
                l.product_id, l.balance
            FROM lines l
            JOIN moves m ON m.account_move_id = l.move_id
                AND m.product_id = l.product_id
                AND ABS(ABS(l.balance) - ABS(m.value)) < m.rounding / 2
        ), unclear AS (
            SELECT l.move_id, l.product_id
            FROM lines l
            LEFT JOIN pairs p ON p.line_id = l.id
            GROUP BY l.id, l.move_id, l.product_id
            HAVING COUNT(p.stock_move_id) != 1
            UNION
            SELECT m.account_move_id, m.product_id
            FROM moves m
            LEFT JOIN pairs p ON p.stock_move_id = m.id
            GROUP BY m.id, m.account_move_id, m.product_id
            HAVING COUNT(*) FILTER (WHERE p.balance > 0) != 1
            OR COUNT(*) FILTER (WHERE p.balance < 0) != 1
        )
        UPDATE account_move_line aml
        SET stock_move_id = p.stock_move_id
        FROM pairs p
        WHERE aml.id = p.line_id
        AND (p.move_id, p.product_id) NOT IN (
            SELECT move_id, product_id FROM unclear
        )
        """,
    )
    env.cr.execute(
        """
        SELECT COUNT(DISTINCT aml.move_id)
        FROM account_move_line aml
        JOIN stock_move sm ON sm.account_move_id = aml.move_id
            AND sm.product_id = aml.product_id
        WHERE aml.stock_move_id IS NULL
        """
    )
    unlinked = env.cr.fetchone()[0]
    if unlinked:
        _logger.warning(
            "%s valuation entries have several stock moves of the same product "
            "that can't be told apart by amount: these lines are not linked to "
            "a stock move, a revaluation of these moves books their full value",
            unlinked,
        )


def product_value_history(env):
    """
    product.value got the old and new cost or value of each change, as v20
    writes them (product.value#create, product.product#_change_standard_price).

    A change of the cost (no move) keeps the cost in value: new cost = value,
    old cost = the previous cost of the same product, lot and company (none for
    the first change). The quantity in stock at the change, and the old and new
    value derived from it, are not recomputed.

    A change of the value of a move gets the product of the move (v19 left it
    empty), new value = value, old value = the previous value of the same move.
    The value before the first change isn't stored in v19: it stays empty here
    and is approximated in the end-migration. Unit costs are per unit of the
    move, as v20 computes them. v20 stores the quantity still in stock at the
    change, which is unknown: the quantity of the move (in the unit of the
    product) is used, the quantity in stock before any of it left. Rows written
    by v20 are not touched.
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_value pv
        SET product_id = sm.product_id
        FROM stock_move sm
        WHERE sm.id = pv.move_id
        AND pv.product_id IS NULL
        """,
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_value pv
        SET new_cost = history.value, old_cost = history.old_cost
        FROM (
            SELECT id, value, LAG(value) OVER (
                PARTITION BY product_id, lot_id, company_id ORDER BY date, id
            ) AS old_cost
            FROM product_value
            WHERE move_id IS NULL
        ) history
        WHERE pv.id = history.id
        AND pv.move_id IS NULL
        AND pv.new_cost IS NULL AND pv.old_cost IS NULL AND pv.quantity IS NULL
        """,
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_value pv
        SET new_value = history.value,
            old_value = history.old_value,
            quantity = sm.quantity_product_uom,
            new_cost = history.value / NULLIF(sm.quantity, 0),
            old_cost = history.old_value / NULLIF(sm.quantity, 0)
        FROM (
            SELECT id, value, LAG(value) OVER (
                PARTITION BY move_id ORDER BY date, id
            ) AS old_value
            FROM product_value
            WHERE move_id IS NOT NULL
        ) history, stock_move sm
        WHERE pv.id = history.id
        AND sm.id = pv.move_id
        AND pv.new_cost IS NULL AND pv.old_cost IS NULL AND pv.quantity IS NULL
        """,
    )


def account_move_inventory_closing(env):
    """
    v19 kept the last closing entries of the inventory valuation per company in
    the system parameter '<company id>.stock_valuation_closing_ids'. v20 marks
    them with inventory_closing and the exact closing instant closing_datetime,
    and takes the last posted one as the start of the next closing. The instant
    is computed like v19 did: the time the entry was posted if that was on its
    date (company timezone), else the end of its date.
    """
    env.cr.execute(
        """
        SELECT key, value FROM ir_config_parameter
        WHERE key LIKE '%.stock_valuation_closing_ids'
        """
    )
    for key, value in env.cr.fetchall():
        company_id = key.split(".", 1)[0]
        if not company_id.isdigit():
            continue
        company = env["res.company"].browse(int(company_id)).exists()
        move_ids = [int(i) for i in (value or "").split(",") if i.strip().isdigit()]
        if not company or not move_ids:
            continue
        company_tz = company.with_context(tz=company._get_company_tz())
        env.cr.execute(
            """
            SELECT am.id, am.date, (
                SELECT tv.create_date
                FROM mail_tracking_value tv
                JOIN mail_message mm ON mm.id = tv.mail_message_id
                JOIN ir_model_fields imf ON imf.id = tv.field_id
                WHERE mm.model = 'account.move' AND mm.res_id = am.id
                AND imf.model = 'account.move' AND imf.name = 'state'
                ORDER BY tv.id DESC LIMIT 1
            )
            FROM account_move am
            WHERE am.id IN %s AND am.company_id = %s AND am.closing_datetime IS NULL
            """,
            (tuple(move_ids), company.id),
        )
        for move_id, date, posted in env.cr.fetchall():
            closing = company._to_datetime_upper_bound(date)
            if (
                posted
                and fields.Datetime.context_timestamp(company_tz, posted).date() == date
            ):
                closing = posted
            openupgrade.logged_query(
                env.cr,
                """
                UPDATE account_move
                SET inventory_closing = TRUE, closing_datetime = %s
                WHERE id = %s
                """,
                (fields.Datetime.to_string(closing), move_id),
            )


@openupgrade.migrate()
def migrate(env, version):
    account_move_line_stock_move_id(env)
    product_value_history(env)
    account_move_inventory_closing(env)
