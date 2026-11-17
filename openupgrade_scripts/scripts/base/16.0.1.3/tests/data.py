from odoo import fields

env = locals().get("env")
# set company_registry in v15 to be sure we migrate it correctly to v16
env.ref("base.main_company").company_registry = "424242"

# translated name and help of a user-created scheduled action: ir.actions.*
# translations are excluded from the generic pre-migration update; the base
# post-migration rebuilds them from ir_translation
action = env["ir.actions.server"].create(
    {
        "name": "OpenUpgrade Test Action",
        "help": "<p>OpenUpgrade action help</p>",
        "model_id": env.ref("base.model_res_partner").id,
        "state": "code",
        "code": "pass",
    }
)
env["ir.cron"].create(
    {
        "ir_actions_server_id": action.id,
        "cron_name": "OpenUpgrade Test Action",
        "user_id": env.uid,
        "interval_number": 1,
        "interval_type": "months",
        "nextcall": fields.Datetime.now(),
    }
)
action.with_context(lang="fr_FR").write({"name": "Action de test OpenUpgrade"})
# the html help is translated term by term, as in v15 for callable translations
env["ir.translation"].create(
    {
        "type": "model_terms",
        "name": "ir.actions.server,help",
        "res_id": action.id,
        "lang": "fr_FR",
        "src": "OpenUpgrade action help",
        "value": "Aide OpenUpgrade",
        "state": "translated",
    }
)

# the same account for the same partner in two companies: the new
# unique(sanitized_acc_number, partner_id) constraint does not allow it
main_company = env.ref("base.main_company")
# reuse a demo company: creating one triggers projects, IAP and pads
other_company = env["res.company"].search(
    [("id", "!=", main_company.id)], order="id", limit=1
)
assert other_company, "the v15 test database needs a second company"
partner = env["res.partner"].create(
    {"name": "OpenUpgrade Test Partner", "is_company": True}
)
bank = env["res.bank"].create({"name": "OpenUpgrade Test Bank"})
# the archived account is merged into the active one
bank_accounts = env["res.partner.bank"].create(
    [
        {
            "acc_number": "OPENUPGRADE TEST ACCOUNT",
            "partner_id": partner.id,
            "bank_id": bank.id,
            "company_id": other_company.id,
            "active": False,
        },
        {
            "acc_number": "OPENUPGRADE TEST ACCOUNT",
            "partner_id": partner.id,
            "bank_id": bank.id,
            "company_id": main_company.id,
        },
    ]
)
# the xmlid of the removed account has to follow the kept one
env["ir.model.data"].create(
    {
        "module": "__openupgrade_test__",
        "name": "openupgrade_test_bank_account",
        "model": "res.partner.bank",
        "res_id": bank_accounts[0].id,
    }
)
# two partners of the same company sharing a number across two companies:
# their company moves to the partner company without breaking the v15 one
company_partner = env["res.partner"].create(
    {
        "name": "OpenUpgrade Test Company Partner",
        "is_company": True,
        "company_id": main_company.id,
    }
)
other_holder = env["res.partner"].create(
    {
        "name": "OpenUpgrade Test Other Holder",
        "is_company": True,
        "company_id": main_company.id,
    }
)
env["res.partner.bank"].create(
    [
        {
            "acc_number": "OPENUPGRADE SHARED ACCOUNT",
            "partner_id": company_partner.id,
            "bank_id": bank.id,
            "company_id": other_company.id,
        },
        {
            "acc_number": "OPENUPGRADE SHARED ACCOUNT",
            "partner_id": other_holder.id,
            "bank_id": bank.id,
            "company_id": main_company.id,
        },
    ]
)
env.cr.commit()
