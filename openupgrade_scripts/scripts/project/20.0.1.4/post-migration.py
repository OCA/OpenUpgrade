# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

from odoo.addons.project import _check_exists_collaborators_for_project_sharing

_menu_groups_dropped = [
    # (menu module, menu name, group module, group name)
    ("project", "menu_project_config_project_stage", "project", "group_project_stages"),
]


def project_project_allowed_internal_users(env):
    """
    In v19 internal users had access to projects visible to invited users only by
    following them. v20 grants this access to the team members instead
    (allowed_internal_user_ids), whose compute only adds the project manager: the
    internal followers of these projects become team members, restricted to the
    users of the project's company like the compute does
    """
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO project_allowed_internal_users_rel
            (project_project_id, res_users_id)
        SELECT DISTINCT project.id, users.id
        FROM project_project project
        JOIN mail_followers follower
            ON follower.res_model='project.project'
            AND follower.res_id=project.id
        JOIN res_users users
            ON users.partner_id=follower.partner_id
            AND users.share IS NOT TRUE
        WHERE project.privacy_visibility IN ('followers', 'invited_users')
        AND (
            project.company_id IS NULL
            OR EXISTS (
                SELECT 1 FROM res_company_users_rel company_user
                WHERE company_user.user_id=users.id
                AND company_user.cid=project.company_id
            )
        )
        ON CONFLICT DO NOTHING
        """,
    )
    env["project.project"].invalidate_model(["allowed_internal_user_ids"])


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
    openupgrade.load_data(env, "project", "20.0.1.4/noupdate_changes.xml")
    # load_data only writes en_US: drop the outdated translations of the changed
    # assignment message, so that the v20 translations are loaded
    openupgrade.delete_record_translations(
        env.cr, "project", ["project_message_user_assigned"], ["arch_db"]
    )
    # the portal rules of project sharing are new ir.access records, created inactive
    # by the data; a new install activates them when there are collaborators
    _check_exists_collaborators_for_project_sharing(env)
    project_project_allowed_internal_users(env)
    ir_ui_menu_dropped_groups(env)
