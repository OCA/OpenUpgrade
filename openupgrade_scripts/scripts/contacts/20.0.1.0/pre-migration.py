# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    # the city menu moved from base_address_extended (views/res_city_view.xml:39
    # @19.0) to contacts (views/contact_views.xml:137-141 @20.0): keep the record
    openupgrade.rename_xmlids(
        env.cr, [("base_address_extended.menu_res_city", "contacts.menu_res_city")]
    )
