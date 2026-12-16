# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from openupgradelib import openupgrade

_logger = logging.getLogger(__name__)


def product_value_first_old_value(env):
    """
    v20 keeps, on a change of the value of a move, the value the move had before.
    v19 didn't store it for the first change (the post-migration leaves it
    empty). For incoming moves it is approximated with the value the move has
    without manual changes, which v19 and v20 show as its computed value. It is
    computed from the current data (bills, orders, costs), once all modules are
    migrated. Other moves, and moves whose computed value fails, get 0.
    """
    env.cr.execute(
        """
        SELECT pv.id, pv.move_id
        FROM product_value pv
        JOIN stock_move sm ON sm.id = pv.move_id
        WHERE pv.old_value IS NULL AND sm.is_in
        """
    )
    failed = 0
    for value_id, move_id in env.cr.fetchall():
        move = env["stock.move"].browse(move_id)
        move = move.with_company(move.company_id)
        try:
            with env.cr.savepoint():
                old_value = move.company_currency_id.round(
                    move._get_value(ignore_manual_update=True)
                )
        except Exception:
            _logger.debug(
                "Computed value of stock.move %s failed", move_id, exc_info=True
            )
            failed += 1
            continue
        env.cr.execute(
            """
            UPDATE product_value pv
            SET old_value = %s, old_cost = %s / NULLIF(sm.quantity, 0)
            FROM stock_move sm
            WHERE pv.id = %s AND sm.id = pv.move_id
            """,
            (old_value, old_value, value_id),
        )
    if failed:
        _logger.warning(
            "The computed value of %s stock moves failed, the old value of their "
            "first value change is 0",
            failed,
        )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_value
        SET old_value = 0
        WHERE move_id IS NOT NULL AND old_value IS NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    product_value_first_old_value(env)
