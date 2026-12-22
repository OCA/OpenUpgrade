# Copyright 2026 Tecnativa - Adasat Torres
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

RENAME_FIELDS_LIST = [
    ("sale.order", "sale_order", "force_invoiced", "invoicing_closed")
]


def _rename_fields(env):
    openupgrade.rename_fields(env, RENAME_FIELDS_LIST)


@openupgrade.migrate()
def migrate(env, version):
    _rename_fields(env)
