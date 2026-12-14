# Copyright 2026 Tecnativa - Eduardo Ezerouali
# Copyright 2026 Tecnativa - Pedro M. Baeza
# License AGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from openupgradelib import openupgrade

_account_xmlids_renamings = {
    "account.account": [
        ("pgc_572_child", "account_common_572"),
    ],
    "account.fiscal.position": [
        ("fp_nacional", "l10n_es_domestic_fiscal_position"),
    ],
}
_account_codes_to_rename_mainland = [
    ("100", "100"),
    ("1030", "1030"),
    ("1034", "1034"),
    ("1040", "1040"),
    ("1044", "1044"),
    ("112", "112"),
    ("113", "113"),
    ("120", "120"),
    ("121", "121"),
    ("130", "130"),
    ("132", "132"),
    ("150", "150"),
    ("171", "171"),
    ("2403", "2403"),
    ("2404", "2404"),
    ("2493", "2493"),
    ("2494", "2494"),
    ("255", "255"),
    ("2935", "2935"),
    ("490", "490"),
    ("502", "502"),
    ("521", "521"),
    ("526", "526"),
    ("551", "551"),
    ("5585", "5585"),
    ("6510", "6510"),
    ("6511", "6511"),
    ("663", "663"),
    ("671", "671"),
    ("691", "691"),
    ("694", "694"),
    ("763", "763"),
    ("791", "791"),
    ("794", "794"),
]
_account_codes_to_rename = [("115", "115"), ("178", "178"), ("189", "189")]
_xmlids_to_delete = [
    "l10n_es.account_tag_mod390_m104",
    "l10n_es.account_tag_mod390_m230",
    "l10n_es.account_tag_mod390_m232",
    "l10n_es.account_tag_mod390_m773",
    "l10n_es.account_tag_mod390_m774",
    "l10n_es.account_tag_mod390_m775",
    "l10n_es.account_tag_mod390_m776",
]


def _xml_id_renamings(env):
    """In 19.0, some records have changed their XML-ID. We need to look for all the
    posible occurrences across companies and rename them.
    """
    for model, mappings in _account_xmlids_renamings.items():
        for src, dest in mappings:
            imds = env["ir.model.data"].search(
                [
                    ("module", "=", "account"),
                    ("model", "=", model),
                    ("name", "=like", f"%_{src}"),
                ]
            )
            for imd in imds:
                imd.name = imd.name.replace(src, dest)


def _account_reunification(env):
    """Odoo has joined in the same common CoA some of the accounts that were previously
    split across childen CoAs - losing specific names by the way -, so we need to do the
    corresponding renamings for not having duplicated entries.
    """
    for root, codes in [
        ("common_mainland", _account_codes_to_rename_mainland),
        ("common", _account_codes_to_rename),
    ]:
        for code_src, code_dest in codes:
            plans = ["assoc", "coop", "full", "pymes"]
            if root == "common_mainland":
                # some account have passed from common to mainland
                plans.append("common")
            for plan in plans:
                src = f"account_{plan}_{code_src}"
                dest = f"account_{root}_{code_dest}"
                imds = env["ir.model.data"].search(
                    [
                        ("module", "=", "account"),
                        ("model", "=", "account.account"),
                        ("name", "=like", f"%_{src}"),
                    ]
                )
                for imd in imds:
                    imd.name = imd.name.replace(src, dest)


@openupgrade.migrate()
def migrate(env, version):
    _xml_id_renamings(env)
    _account_reunification(env)
    openupgrade.delete_records_safely_by_xml_id(env, _xmlids_to_delete)
