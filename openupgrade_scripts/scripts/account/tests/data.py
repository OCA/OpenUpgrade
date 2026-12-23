env = locals().get("env")
# call sending wizard on some moves asynchronously
action = (
    env["account.move"]
    .search(
        [
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("company_id", "=", env.ref("base.main_company").id),
        ]
    )
    .action_send_and_print()
)
env[action["res_model"]].with_context(**action["context"]).create(
    {
        "checkbox_download": False,
    }
).action_send_and_print()
# reports with an opening date filter whose option is renamed in 18.0
for option in ("last_month", "last_quarter", "last_year", "last_tax_period"):
    env["account.report"].create(
        {"name": f"Test report {option}", "default_opening_date_filter": option}
    )
env.cr.commit()
