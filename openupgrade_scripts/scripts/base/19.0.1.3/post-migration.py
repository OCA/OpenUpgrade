# Copyright 2025 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

from odoo.fields import Command
from odoo.tools import SQL


def _ir_actions_act_window_target(env):
    """
    selection value 'inline' was removed, map to 'current'
    """
    openupgrade.logged_query(
        env.cr,
        "UPDATE ir_act_window SET target='current' WHERE target='inline'",
    )


def _copy_ir_actions_server(env, action_id, parent_id):
    """
    Duplicate a server action under a new parent, with its many2many relations
    and its children, using SQL only. The ORM copy cannot be used here: the
    registry only holds base at this point, so the fields of later modules would
    be lost and the value of a Reference field to a later model would fail.
    """
    cr = env.cr
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = 'ir_act_server'
            AND column_name NOT IN ('id', 'parent_id', 'path')
        """
    )
    columns = SQL(", ").join(SQL.identifier(name) for (name,) in cr.fetchall())
    cr.execute(
        SQL(
            "INSERT INTO ir_act_server (%(columns)s, parent_id) "
            "SELECT %(columns)s, %(parent_id)s FROM ir_act_server "
            "WHERE id = %(action_id)s RETURNING id",
            columns=columns,
            parent_id=parent_id,
            action_id=action_id,
        )
    )
    new_id = cr.fetchone()[0]
    cr.execute(
        """
        SELECT DISTINCT relation_table, column1, column2 FROM ir_model_fields
        WHERE model = 'ir.actions.server' AND ttype = 'many2many' AND store
            AND to_regclass(relation_table) IS NOT NULL
        """
    )
    for table, column1, column2 in cr.fetchall():
        cr.execute(
            SQL(
                "INSERT INTO %(table)s (%(column1)s, %(column2)s) "
                "SELECT %(new_id)s, %(column2)s FROM %(table)s "
                "WHERE %(column1)s = %(action_id)s",
                table=SQL.identifier(table),
                column1=SQL.identifier(column1),
                column2=SQL.identifier(column2),
                new_id=new_id,
                action_id=action_id,
            )
        )
    cr.execute("SELECT id FROM ir_act_server WHERE parent_id = %s", (action_id,))
    for (child_id,) in cr.fetchall():
        _copy_ir_actions_server(env, child_id, new_id)


def _ir_actions_server_child_ids(env):
    """
    Field was changed from m2m to o2m - set parent_id from m2m table,
    duplicate child actions that had multiple parents
    """
    env.cr.execute(
        """
        SELECT action_id, array_agg(server_id)
        FROM rel_server_actions GROUP BY action_id
        """
    )
    copies = []
    for action_id, parent_ids in env.cr.fetchall():
        env.cr.execute(
            "UPDATE ir_act_server SET parent_id = %s WHERE id = %s",
            (parent_ids[0], action_id),
        )
        copies.extend((action_id, parent_id) for parent_id in parent_ids[1:])
    for action_id, parent_id in copies:
        _copy_ir_actions_server(env, action_id, parent_id)


def _ir_actions_server_html_value(env):
    """
    For evaluation_type 'value' and update_field_id.ttype == 'html',
    new field html_value is used
    """
    for action in env["ir.actions.server"].search(
        [
            ("state", "=", "object_write"),
            ("evaluation_type", "=", "value"),
            ("update_field_id.ttype", "=", "html"),
        ]
    ):
        action.write({"html_value": action.value})


def _ir_filters_user_ids(env):
    """
    m2o user_id has been transformed to m2m user_ids
    """
    openupgrade.m2o_to_x2m(
        env.cr, env["ir.filters"], env["ir.filters"]._table, "user_ids", "user_id"
    )


def _res_lang(env):
    """
    Char fields date_format, grouping and time_format have been dumbed down to
    selection fields. Keep their original value in a legacy column, and map existing
    values not in the selection to the default value
    """
    ResLang = env["res.lang"]
    for field_name in ("date_format", "time_format", "grouping"):
        field = ResLang._fields[field_name]
        openupgrade.copy_columns(env.cr, {"res_lang": [(field_name, None, None)]})
        openupgrade.logged_query(
            env.cr,
            f"UPDATE res_lang SET {field_name}=%(default)s "
            f"WHERE {field_name} NOT IN %(selection)s",
            {
                "default": field.default(ResLang),
                "selection": tuple(
                    value for value, _string in field._description_selection(env)
                ),
            },
        )


def _init_default_user_group(env):
    """
    Assign all groups of default_user to implied_ids of default_user_group
    """
    default_user = env.ref("base.default_user", raise_if_not_found=False)
    if not default_user:
        return
    env.ref("base.default_user_group").write(
        {
            "implied_ids": [Command.set(default_user.group_ids.ids)],
        }
    )


def _migrate_partner_mobile(env):
    openupgrade.copy_columns(env.cr, {"res_partner": [("phone", None, None)]})
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE res_partner
        SET phone = CONCAT(
            COALESCE(phone, ''),
            CASE WHEN COALESCE(phone, '') != '' THEN ' // ' ELSE '' END,
            mobile
        )
        WHERE COALESCE(mobile, '') != ''
        AND COALESCE(phone, '') != COALESCE(mobile, '')
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(
        env,
        "base",
        "19.0.1.3/noupdate_changes.xml",
        xml_transformation_filename="19.0.1.3/noupdate_changes-transformation.xml",
    )
    _init_default_user_group(env)
    openupgrade.delete_records_safely_by_xml_id(
        env,
        ["base.ir_filters_delete_own_rule", "base.default_user"],
    )
    _ir_actions_act_window_target(env)
    _ir_actions_server_child_ids(env)
    _ir_actions_server_html_value(env)
    _ir_filters_user_ids(env)
    _res_lang(env)
    _migrate_partner_mobile(env)
