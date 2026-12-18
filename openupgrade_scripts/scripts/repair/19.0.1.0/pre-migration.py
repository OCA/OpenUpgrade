# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

_renamed_field_references = [
    (
        "repair.order",
        "procurement_group_id",
        "reference_ids",
    ),
]


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.rename_field_references(env, _renamed_field_references)
