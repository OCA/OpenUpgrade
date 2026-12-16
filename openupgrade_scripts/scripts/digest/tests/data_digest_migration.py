env = locals().get("env")
# nothing to prepare: the migration test checks standard data of the module
env.cr.commit()
