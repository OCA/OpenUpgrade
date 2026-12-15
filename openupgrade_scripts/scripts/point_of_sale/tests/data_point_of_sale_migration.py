env = locals().get("env")
config = env.ref("point_of_sale.pos_config_main")
config.write(
    {
        "is_header_or_footer": True,
        "is_order_printer": True,
        "printer_ids": [
            (
                0,
                0,
                {
                    "name": "OpenUpgrade v20 preparation printer",
                    "printer_type": "epson_epos",
                    "epson_printer_ip": "192.168.1.60",
                },
            )
        ],
        "other_devices": True,
        "epson_printer_ip": "192.168.1.50",
        "iface_cashdrawer": True,
    }
)
env.ref("point_of_sale.cash_payment_method_furniture").image = (
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGNkaPjPwMDAxMDAwMDAAAARHwG"
    "DXcgNqQAAAABJRU5ErkJggg=="
)
env["pos.bill"].create({"value": 7.25})
order_line = env.ref("point_of_sale.pos_closed_session_1").order_ids.lines[:1]
env["pos.pack.operation.lot"].create(
    {"pos_order_line_id": order_line.id, "lot_name": "OpenUpgrade v20 lot"}
)
env.cr.commit()
