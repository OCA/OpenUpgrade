env = locals().get("env")
# a lead that uses a medium which v20 no longer ships
if "crm.lead" in env and not env["crm.lead"].search_count(
    [("name", "=", "OU20 lead from LinkedIn")]
):
    env["crm.lead"].create(
        {
            "name": "OU20 lead from LinkedIn",
            "medium_id": env.ref("utm.utm_medium_linkedin").id,
        }
    )
# the livechat source moves from crm_livechat to utm and keeps its record
livechat_source = env.ref("crm_livechat.utm_source_livechat", raise_if_not_found=False)
if livechat_source:
    env["ir.config_parameter"].set_param(
        "openupgrade_test_utm.livechat_source_id", livechat_source.id
    )
env.cr.commit()
