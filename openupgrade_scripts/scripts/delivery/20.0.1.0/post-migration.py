# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    # noupdate_changes.xml without is_published, is_live and payment_method_ids
    # of the cash on delivery provider (noupdate_changes-transformation.xml):
    # the post-migration of payment sets is_live (and active) from the v19
    # state, is_published keeps its v19 value, and the methods are linked by
    # their provider_id in v20
    openupgrade.load_data(
        env,
        "delivery",
        "20.0.1.0/noupdate_changes.xml",
        xml_transformation_filename="20.0.1.0/noupdate_changes-transformation.xml",
    )
