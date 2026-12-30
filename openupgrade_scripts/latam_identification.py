# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""
v20 drops l10n_latam.identification.type. In v19 a partner had an
identification type and its number in vat; in v20 vat only holds tax ids and
every other identification lives in res.partner.additional_identifiers.
"""

from openupgradelib import openupgrade

# The generic types of l10n_latam_base (merged into account). it_vat is a tax
# id and stays in vat.
GENERIC_TYPES = {
    "it_pass": "PASSPORT",
    # foreign identity card, no own key in v20: the localizations report the
    # generic key with the code they used for this type in v19
    "it_fid": "OTHER",
}

_PARTNER_KEYS = """
    SELECT p.id, map.key
    FROM res_partner p
    JOIN ir_model_data imd
        ON imd.model = 'l10n_latam.identification.type'
        AND imd.res_id = p.l10n_latam_identification_type_id
    JOIN unnest(%(modules)s::varchar[], %(names)s::varchar[], %(keys)s::varchar[])
        AS map(module, name, key)
        ON map.module = imd.module AND map.name = imd.name
    WHERE NULLIF(TRIM(p.vat), '') IS NOT NULL
"""

# the key holds a value already (base fills OTHER from company_registry)
_KEY_TAKEN = "NULLIF(TRIM(p.additional_identifiers->>m.key), '') IS NOT NULL"


def move_identification_types(env, module, types, generic=True):
    """
    Move the number of partners with one of ``types`` (xmlid name in
    ``module`` -> key in additional_identifiers) from vat to
    additional_identifiers. Run in the pre-migration of the localization, so
    the stored computes of v20 see the identifiers when their columns are
    created. Partners whose key already has a value keep their number in vat.
    """
    cr = env.cr
    if not openupgrade.column_exists(
        cr, "res_partner", "l10n_latam_identification_type_id"
    ) or not openupgrade.column_exists(cr, "res_partner", "additional_identifiers"):
        return
    triples = [(module, name, key) for name, key in types.items()]
    if generic:
        # l10n_latam_base is merged into account before the localizations run
        triples += [
            (generic_module, name, key)
            for name, key in GENERIC_TYPES.items()
            for generic_module in ("l10n_latam_base", "account")
        ]
    params = {
        "modules": [t[0] for t in triples],
        "names": [t[1] for t in triples],
        "keys": [t[2] for t in triples],
    }
    cr.execute(
        "SELECT array_agg(p.id ORDER BY p.id) FROM ("
        + _PARTNER_KEYS
        + ") m JOIN res_partner p ON p.id = m.id WHERE "
        + _KEY_TAKEN,
        params,
    )
    kept = cr.fetchone()[0]
    if kept:
        openupgrade.logger.warning(
            "%s: the additional identifier of the identification type of partners "
            "%s has a value already, their number stays in vat",
            module,
            kept,
        )
    openupgrade.logged_query(
        cr,
        """
        UPDATE res_partner p
        SET additional_identifiers = COALESCE(p.additional_identifiers, '{}'::jsonb)
                || jsonb_build_object(m.key, TRIM(p.vat)),
            vat = NULL
        FROM ("""
        + _PARTNER_KEYS
        + ") m WHERE p.id = m.id AND NOT ("
        + _KEY_TAKEN
        + ")",
        params,
    )
    _log_unmapped_types(env, module)


def _log_unmapped_types(env, module):
    """
    Report partners whose type is no tax id and has no known key (types made by
    users or other modules): their number stays in vat
    """
    if not openupgrade.table_exists(env.cr, "l10n_latam_identification_type"):
        return
    env.cr.execute(
        """
        SELECT array_agg(p.id ORDER BY p.id)
        FROM res_partner p
        JOIN l10n_latam_identification_type it
            ON it.id = p.l10n_latam_identification_type_id
        LEFT JOIN ir_model_data imd
            ON imd.model = 'l10n_latam.identification.type' AND imd.res_id = it.id
        WHERE NOT COALESCE(it.is_vat, FALSE)
            AND NULLIF(TRIM(p.vat), '') IS NOT NULL
            AND (imd.id IS NULL OR imd.module NOT IN %s)
        """,
        (
            (
                "l10n_latam_base",
                "account",
                "l10n_ar",
                "l10n_br",
                "l10n_cl",
                "l10n_co",
                "l10n_ec",
                "l10n_pe",
                "l10n_uy",
            ),
        ),
    )
    partners = env.cr.fetchone()[0]
    if partners:
        openupgrade.logger.warning(
            "%s: partners %s have an identification type without a known v20 key, "
            "their number stays in vat",
            module,
            partners,
        )


def log_invalid_identifiers(env, types, generic=True):
    """
    Run in the post-migration of the localization, when the v20 validators of
    its keys are known: report partners whose moved number does not pass the
    v20 check. v20 raises on the next write of their additional identifiers,
    other changes of the partner are not affected.
    """
    keys = set(types.values()) | (set(GENERIC_TYPES.values()) if generic else set())
    partner_model = env["res.partner"]
    env.cr.execute(
        """
        SELECT id, additional_identifiers FROM res_partner
        WHERE additional_identifiers ?| %s
        """,
        (list(keys),),
    )
    invalid = []
    for partner_id, identifiers in env.cr.fetchall():
        for key in keys & set(identifiers or {}):
            if not partner_model._validate_identifier(key, identifiers[key])["valid"]:
                invalid.append((partner_id, key))
    if invalid:
        openupgrade.logger.warning(
            "Identification numbers that do not pass the v20 check (partner, key): "
            "%s; v20 asks for a valid number when they are edited",
            invalid,
        )
