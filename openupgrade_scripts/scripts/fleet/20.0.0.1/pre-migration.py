# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

_renamed_fields = [
    # the date of a service is its start in v20
    (
        "fleet.vehicle.log.services",
        "fleet_vehicle_log_services",
        "date",
        "date_from",
    ),
]

_added_columns = [
    ("fleet.vehicle", "plan_to_change_vehicle", "boolean", False, "fleet_vehicle"),
    # shared service types stay shared, the default would be the current company
    ("fleet.service.type", "company_id", "many2one", None, "fleet_service_type"),
]


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.rename_fields(env, _renamed_fields)
    openupgrade.add_columns(env, _added_columns)
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE fleet_vehicle SET plan_to_change_vehicle=TRUE
        WHERE plan_to_change_car OR plan_to_change_bike
        """,
    )
