# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

_menu_groups_dropped = [
    # (menu module, menu name, group module, group name)
    ("fleet", "fleet_services_configuration", "base", "group_no_one"),
    ("fleet", "fleet_vehicle_service_types_menu", "base", "group_no_one"),
    ("fleet", "fleet_vehicles_configuration", "base", "group_no_one"),
    ("fleet", "fleet_vehicle_state_menu", "base", "group_no_one"),
    ("fleet", "fleet_vehicle_tag_menu", "base", "group_no_one"),
    ("fleet", "fleet_menu_config_activity_type", "base", "group_no_one"),
]


def ir_ui_menu_dropped_groups(env):
    """
    Loading a menuitem only links its groups: remove the groups the v19 data put
    on menus of this module and the v20 data doesn't, on menus loaded again
    """
    openupgrade.logged_query(
        env.cr,
        """
        DELETE FROM ir_ui_menu_group_rel rel
        USING ir_model_data menu, ir_model_data grp
        WHERE menu.model='ir.ui.menu' AND menu.res_id=rel.menu_id
        AND NOT COALESCE(menu.noupdate, FALSE)
        AND grp.model='res.groups' AND grp.res_id=rel.gid
        AND (menu.module, menu.name, grp.module, grp.name) IN %s
        """,
        (tuple(_menu_groups_dropped),),
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "fleet", "20.0.0.1/noupdate_changes.xml")
    ir_ui_menu_dropped_groups(env)
