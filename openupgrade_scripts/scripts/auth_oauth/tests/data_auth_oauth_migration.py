env = locals().get("env")
Provider = env["auth.oauth.provider"]
if not Provider.search_count([("name", "=like", "OU20 %")]):
    values = {
        "auth_endpoint": "https://ou20.example.com/authorize",
        "validation_endpoint": "https://ou20.example.com/userinfo",
        "body": "OU20 login",
    }
    # one with the default CSS class of v19, one with an own class
    Provider.create(
        [
            dict(values, name="OU20 default provider"),
            dict(values, name="OU20 custom provider", css_class="ou20_custom"),
        ]
    )
env.cr.commit()
