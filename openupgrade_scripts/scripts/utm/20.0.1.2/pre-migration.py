# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade
from psycopg2 import sql

# new noupdate records of v20 (addons/utm/data/utm_source_data.xml,
# addons/utm/data/utm_medium_data.xml @20.0): XML-ID, model, table, name
_new_records = [
    ("utm_medium_messaging", "utm.medium", "utm_medium", "Messaging"),
    ("utm_medium_social_media", "utm.medium", "utm_medium", "Social Media"),
    ("utm_source_google", "utm.source", "utm_source", "Google"),
    ("utm_source_instagram", "utm.source", "utm_source", "Instagram"),
    ("utm_source_livechat", "utm.source", "utm_source", "Livechat"),
    ("utm_source_survey", "utm.source", "utm_source", "Survey"),
    ("utm_source_youtube", "utm.source", "utm_source", "YouTube"),
]


def utm_existing_names(env):
    """
    Names of sources and media are unique, and create() renames duplicates
    (addons/utm/models/utm_source.py:20, addons/utm/models/utm_medium.py:24 @20.0).
    Databases often have records with the names of the new v20 records already (made
    from tracking URLs, for example): the update would create "<name> [2]" and bind
    the XML-ID to the copy. Bind the XML-ID to the existing record instead
    """
    for xml_id, model, table, name in _new_records:
        openupgrade.logged_query(
            env.cr,
            sql.SQL(
                """
                INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
                SELECT 'utm', %s, %s, id, TRUE FROM {table} WHERE name = %s
                ORDER BY id LIMIT 1
                ON CONFLICT DO NOTHING
                """
            ).format(table=sql.Identifier(table)),
            (xml_id, model, name),
        )


@openupgrade.migrate()
def migrate(env, version):
    # the livechat source moved from crm_livechat to utm
    openupgrade.rename_xmlids(
        env.cr, [("crm_livechat.utm_source_livechat", "utm.utm_source_livechat")]
    )
    utm_existing_names(env)
