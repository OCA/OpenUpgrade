# Copyright 2026 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast

from openupgradelib import openupgrade

from odoo.tools.sql import SQL


@openupgrade.migrate()
def migrate(env, version):
    if not openupgrade.column_exists(env.cr, "account_tax", "formula"):
        # don't break if some OU user already created the column, then
        # we assume they took care of the transformation too
        openupgrade.copy_columns(
            env.cr,
            {
                "account_tax": [("python_compute", "formula", None)],
            },
        )
        env.cr.execute(
            """
            SELECT id, formula FROM account_tax
            WHERE formula IS NOT NULL
            AND active
            AND amount_type='code'
            """,
        )
        renamed = {"base_amount": "base"}
        updates = {}
        for record in env.cr.dictfetchall():
            try:
                parsed = ast.parse(record["formula"])
            except SyntaxError:
                parsed = ast.Module()
            if len(parsed.body) != 1 or not isinstance(parsed.body[0], ast.Assign):
                openupgrade.logger.warning(
                    "account.tax(%d) has unsupported python_compute code, " "disabling",
                    record["id"],
                )
                updates[record["id"]] = {"active": False}
                continue

            update = updates[record["id"]] = {}

            for node in ast.walk(parsed.body[0].value):
                if isinstance(node, ast.Name):
                    node.id = renamed.get(node.id, node.id)

            update["formula"] = ast.unparse(parsed.body[0].value)

        for _id, update in updates.items():
            query = SQL(
                "UPDATE account_tax SET %s WHERE id=%s",
                SQL(", ").join(
                    SQL("%s=%s", SQL.identifier(name), value)
                    for name, value in update.items()
                ),
                _id,
            )
            openupgrade.logged_query(env.cr, query.code, query.params)
