# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from openupgradelib import openupgrade
from psycopg2 import sql
from psycopg2.extras import execute_values

_installed = ("installed", "to upgrade")


def payment_provider_state(env):
    """
    state (disabled/test/enabled) is gone. v20 offers every active provider
    of an installed module, so a disabled provider is archived; is_live
    tells test from production. Providers of modules that are not installed
    stay active as in a new database, so they can still be installed from
    the list. Providers new in v20 (e.g. pay on invoice) have no v19 state and
    miss the setup a new installation gives them (the install hook of the
    provider module activates the default methods and copies the provider for
    every company, payment.provider#_setup_provider), so those of installed
    modules are archived as well; unarchiving them activates their default
    methods (payment.provider#write).
    """
    if not openupgrade.column_exists(env.cr, "payment_provider", "state"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE payment_provider pp
        SET is_live = COALESCE(pp.state = 'enabled', pp2.is_live, FALSE),
            active = NOT (
                COALESCE(pp.state, 'disabled') = 'disabled'
                AND (pp.module_id IS NULL OR im.state IN %s)
            )
        FROM payment_provider pp2
        LEFT JOIN ir_module_module im ON im.id = pp2.module_id
        WHERE pp2.id = pp.id
        """,
        (_installed,),
    )


def _restricting_references(cr, table):
    """Columns whose foreign key forbids deleting a row of ``table``."""
    cr.execute(
        """
        SELECT c.conrelid::regclass::text, a.attname
        FROM pg_constraint c
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
        WHERE c.confrelid = %s::regclass
            AND c.contype = 'f'
            AND c.confdeltype IN ('r', 'a')
        """,
        (table,),
    )
    return cr.fetchall()


def payment_method_provider_id(env):
    """
    A payment method served several providers in v19 (provider_ids), in v20
    it belongs to one provider (provider_id, unique per provider and code).
    Every primary method gets one record per provider it served, with its
    brands: the existing records go to the provider whose module owns the
    method's xmlid, else to a provider with an xmlid (the one the module data
    refers to), and the others get copies; the noupdate changes of the
    provider modules then find their method on their provider. Links to providers of
    modules that are not installed are dropped, as a new database has no
    methods for them; the provider module creates them on install.
    Transactions and tokens move to the record of their provider. Methods
    without any provider afterwards are deleted, then provider_id becomes
    NOT NULL.
    """
    cr = env.cr
    if not openupgrade.table_exists(cr, "payment_method_payment_provider_rel"):
        return
    # (method, provider) pairs to serve; brands count for their primary method
    cr.execute(
        """
        WITH links AS (
            SELECT rel.payment_method_id AS method_id,
                rel.payment_provider_id AS provider_id
            FROM payment_method_payment_provider_rel rel
            JOIN payment_provider pp ON pp.id = rel.payment_provider_id
            LEFT JOIN ir_module_module im ON im.id = pp.module_id
            WHERE pp.module_id IS NULL OR im.state IN %(installed)s
            UNION
            SELECT payment_method_id, provider_id FROM payment_transaction
            WHERE payment_method_id IS NOT NULL
            UNION
            SELECT payment_method_id, provider_id FROM payment_token
            WHERE payment_method_id IS NOT NULL
        )
        SELECT DISTINCT
            COALESCE(pm.primary_payment_method_id, pm.id),
            links.provider_id,
            EXISTS (
                SELECT 1 FROM ir_model_data imd
                WHERE imd.model = 'payment.provider'
                    AND imd.res_id = links.provider_id
                    AND imd.module NOT IN ('__export__', '__import__')
            ) AS has_xmlid,
            EXISTS (
                SELECT 1 FROM ir_model_data imd
                JOIN ir_module_module im ON im.name = imd.module
                JOIN payment_provider pp ON pp.module_id = im.id
                WHERE imd.model = 'payment.method'
                    AND imd.res_id = COALESCE(pm.primary_payment_method_id, pm.id)
                    AND pp.id = links.provider_id
            ) AS module_match
        FROM links
        JOIN payment_method pm ON pm.id = links.method_id
        """,
        {"installed": _installed},
    )
    providers_by_primary = defaultdict(set)
    for primary_id, provider_id, has_xmlid, module_match in cr.fetchall():
        providers_by_primary[primary_id].add(
            (not module_match, not has_xmlid, provider_id)
        )
    Method = env["payment.method"].with_context(active_test=False)
    cr.execute(
        "SELECT provider_id, code, id FROM payment_method WHERE provider_id IS NOT NULL"
    )
    by_provider_code = {(p, c): i for p, c, i in cr.fetchall()}
    mapping = []  # (old method, provider, new method)
    for primary_id, providers in providers_by_primary.items():
        primary = Method.browse(primary_id)
        if primary.provider_id:
            continue  # done in an earlier run
        brands = Method.search([("primary_payment_method_id", "=", primary_id)])
        for *_sort, provider_id in sorted(providers):
            new_primary = by_provider_code.get((provider_id, primary.code))
            if not new_primary and not primary.provider_id:
                primary.provider_id = provider_id
                new_primary = primary.id
            elif not new_primary:
                new_primary = primary.copy({"provider_id": provider_id}).id
            by_provider_code[(provider_id, primary.code)] = new_primary
            mapping.append((primary.id, provider_id, new_primary))
            for brand in brands:
                new_brand = by_provider_code.get((provider_id, brand.code))
                if not new_brand and not brand.provider_id:
                    brand.write(
                        {
                            "provider_id": provider_id,
                            "primary_payment_method_id": new_primary,
                        }
                    )
                    new_brand = brand.id
                elif not new_brand:
                    new_brand = brand.copy(
                        {
                            "provider_id": provider_id,
                            "primary_payment_method_id": new_primary,
                        }
                    ).id
                by_provider_code[(provider_id, brand.code)] = new_brand
                mapping.append((brand.id, provider_id, new_brand))
    env.flush_all()
    if mapping:
        cr.execute(
            "CREATE TEMP TABLE ou_payment_method_map"
            " (old_id int, provider_id int, new_id int) ON COMMIT DROP"
        )
        execute_values(cr, "INSERT INTO ou_payment_method_map VALUES %s", mapping)
        for table in ("payment_transaction", "payment_token"):
            openupgrade.logged_query(
                cr,
                sql.SQL(
                    """
                    UPDATE {table} t
                    SET payment_method_id = m.new_id
                    FROM ou_payment_method_map m
                    WHERE t.payment_method_id = m.old_id
                        AND t.provider_id = m.provider_id
                        AND m.new_id != m.old_id
                    """
                ).format(table=sql.Identifier(table)),
            )
        # xmlids the provider modules use for their methods
        openupgrade.logged_query(
            cr,
            """
            INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
            SELECT DISTINCT ON (im.name, imd.name)
                im.name, imd.name, 'payment.method', m.new_id, TRUE
            FROM ou_payment_method_map m
            JOIN ir_model_data imd
                ON imd.model = 'payment.method'
                AND imd.res_id = m.old_id
                AND imd.module NOT IN ('__export__', '__import__')
            JOIN payment_provider pp ON pp.id = m.provider_id
            JOIN ir_module_module im ON im.id = pp.module_id
            WHERE NOT EXISTS (
                SELECT 1 FROM ir_model_data x
                WHERE x.module = im.name AND x.name = imd.name
            )
            ORDER BY im.name, imd.name, (m.new_id = m.old_id) DESC, m.new_id
            """,
        )
        cr.execute("DROP TABLE ou_payment_method_map")
    # the payment module has no methods of its own in v20
    openupgrade.logged_query(
        cr,
        """
        DELETE FROM ir_model_data
        WHERE module = 'payment' AND model = 'payment.method'
        """,
    )
    # methods of no provider: not referenced, the v20 data does not know them
    conditions = [
        sql.SQL("NOT EXISTS (SELECT 1 FROM {} r WHERE r.{} = pm.id)").format(
            sql.Identifier(ref_table), sql.Identifier(ref_column)
        )
        for ref_table, ref_column in _restricting_references(cr, "payment_method")
        if (ref_table, ref_column) != ("payment_method", "primary_payment_method_id")
    ]
    cr.execute(
        sql.SQL(
            "SELECT pm.id FROM payment_method pm WHERE pm.provider_id IS NULL{}"
        ).format(
            sql.SQL("").join(sql.SQL(" AND ") + condition for condition in conditions)
        )
    )
    orphan_ids = tuple(row[0] for row in cr.fetchall())
    if orphan_ids:
        openupgrade.logged_query(
            cr,
            """
            DELETE FROM ir_attachment
            WHERE res_model = 'payment.method' AND res_id IN %s
            """,
            (orphan_ids,),
        )
        openupgrade.logged_query(
            cr,
            "DELETE FROM ir_model_data WHERE model = 'payment.method' AND res_id IN %s",
            (orphan_ids,),
        )
        openupgrade.logged_query(
            cr, "DELETE FROM payment_method WHERE id IN %s", (orphan_ids,)
        )
    env.invalidate_all()
    cr.execute("SELECT 1 FROM payment_method WHERE provider_id IS NULL LIMIT 1")
    if not cr.fetchone():
        openupgrade.logged_query(
            cr, "ALTER TABLE payment_method ALTER COLUMN provider_id SET NOT NULL"
        )
    # an archived provider archives its methods in v20
    openupgrade.logged_query(
        cr,
        """
        UPDATE payment_method pm
        SET active = FALSE
        FROM payment_provider pp
        WHERE pp.id = pm.provider_id AND NOT pp.active AND pm.active
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(
        env,
        "payment",
        "20.0.2.0/noupdate_changes.xml",
        xml_transformation_filename="20.0.2.0/noupdate_changes-transformation.xml",
    )
    payment_provider_state(env)
    payment_method_provider_id(env)
