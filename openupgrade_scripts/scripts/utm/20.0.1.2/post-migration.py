# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade
from psycopg2 import sql

_deleted_xmlids = [
    "utm.utm_medium_banner",
    "utm.utm_medium_facebook",
    "utm.utm_medium_google_adwords",
    "utm.utm_medium_linkedin",
    "utm.utm_medium_television",
    "utm.utm_medium_twitter",
    "utm.utm_source_search_engine",
]


def load_noupdate_changes(env):
    """
    The noupdate changes rename the mass mailing source to "Mass Mailing". Source
    names are unique: when another source has this name already, keep the old one
    """
    source = env.ref("utm.utm_source_mailing", raise_if_not_found=False)
    env.cr.execute(
        "SELECT 1 FROM utm_source WHERE name=%s AND id NOT IN %s",
        ("Mass Mailing", (source.id if source else 0,)),
    )
    if env.cr.fetchone():
        openupgrade.message(
            env.cr,
            "utm",
            "utm_source",
            "name",
            "Not renaming utm.utm_source_mailing to 'Mass Mailing', the name is taken",
        )
        return
    openupgrade.load_data(env, "utm", "20.0.1.2/noupdate_changes.xml")


def _is_used(env, table, res_id):
    """Whether a foreign key column of any table points to the record"""
    env.cr.execute(
        """
        SELECT cls.relname, att.attname
        FROM pg_constraint con
        JOIN pg_class cls ON cls.oid=con.conrelid
        JOIN pg_attribute att
            ON att.attrelid=con.conrelid AND att.attnum=ANY(con.conkey)
        WHERE con.contype='f' AND con.confrelid=%s::regclass
        """,
        (table,),
    )
    for referencing_table, column in env.cr.fetchall():
        env.cr.execute(
            sql.SQL("SELECT 1 FROM {} WHERE {}=%s LIMIT 1").format(
                sql.Identifier(referencing_table), sql.Identifier(column)
            ),
            (res_id,),
        )
        if env.cr.fetchone():
            return True
    return False


def delete_unused_records(env, xml_ids):
    """
    Delete the media and sources v20 no longer ships, unless a record uses them:
    many2one fields to them (utm.mixin of leads, orders, mailings, link trackers,
    ...) are emptied on deletion, which would lose the attribution of those records
    """
    for xml_id in xml_ids:
        record = env.ref(xml_id, raise_if_not_found=False)
        if not record:
            continue
        if _is_used(env, record._table, record.id):
            openupgrade.message(
                env.cr, "utm", record._table, False, "Keeping %s, it is used", xml_id
            )
            continue
        openupgrade.delete_records_safely_by_xml_id(env, [xml_id])


@openupgrade.migrate()
def migrate(env, version):
    load_noupdate_changes(env)
    delete_unused_records(env, _deleted_xmlids)
