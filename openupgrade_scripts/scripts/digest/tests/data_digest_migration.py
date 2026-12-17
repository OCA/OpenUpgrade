env = locals().get("env")
# a translation of a template that v20 changes, written directly as the language
# doesn't need to be installed
view = env.ref("digest.digest_mail_main")
env.cr.execute(
    """
    UPDATE ir_ui_view
    SET arch_db=arch_db || jsonb_build_object('fr_FR', '<div>OU20 translation</div>')
    WHERE id=%s
    """,
    (view.id,),
)
env.cr.commit()
