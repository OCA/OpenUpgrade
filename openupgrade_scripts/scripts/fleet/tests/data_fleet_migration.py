env = locals().get("env")
model = env["fleet.vehicle.model"].create(
    {
        "name": "OU20 model",
        "brand_id": env["fleet.vehicle.model.brand"].create({"name": "OU20 brand"}).id,
    }
)
vehicles = env["fleet.vehicle"].create(
    [
        {"model_id": model.id, "license_plate": "OU20-1", "plan_to_change_bike": True},
        {"model_id": model.id, "license_plate": "OU20-2", "plan_to_change_car": True},
        {"model_id": model.id, "license_plate": "OU20-3"},
    ]
)
env["fleet.vehicle.log.services"].create(
    {
        "vehicle_id": vehicles[0].id,
        "date": "2025-03-04",
        "description": "OU20 service",
        "service_type_id": env["fleet.service.type"]
        .create({"name": "OU20 service type", "category": "service"})
        .id,
    }
)
# a group added by hand to a menu whose v19 group is dropped stays
hand_added_group = env["res.groups"].create(
    {"name": "OU20 hand-added fleet menu group"}
)
env.ref("fleet.fleet_vehicle_tag_menu").group_ids = [(4, hand_added_group.id)]
env.cr.commit()
