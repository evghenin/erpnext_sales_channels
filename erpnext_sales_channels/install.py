# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe

MODULE_NAME = "Sales Channels"
APP_NAME = "erpnext_sales_channels"
DOCTYPES = ("Sales Channel Warehouse", "Sales Channel Item", "Sales Channel")
ROLES = ("Sales Channels User", "Sales Channels Manager")


def before_install():
	adopt_existing_sales_channels_schema()


def after_install():
	ensure_roles()


def after_migrate():
	ensure_roles()
	from erpnext_sales_channels.sales_channels.item_image import backfill_item_images

	backfill_item_images()


def adopt_existing_sales_channels_schema():
	"""Take ownership of the custom module and DocTypes created earlier in Desk."""
	adopt_existing_module()
	adopt_existing_doctypes()


def adopt_existing_module():
	if not frappe.db.exists("Module Def", MODULE_NAME):
		return

	frappe.db.set_value(
		"Module Def",
		MODULE_NAME,
		{"app_name": APP_NAME, "custom": 0, "package": ""},
		update_modified=False,
	)


def adopt_existing_doctypes():
	for doctype in DOCTYPES:
		if not frappe.db.exists("DocType", doctype):
			continue

		frappe.db.set_value(
			"DocType",
			doctype,
			{"custom": 0, "module": MODULE_NAME},
			update_modified=False,
		)


def ensure_roles():
	for role_name in ROLES:
		if frappe.db.exists("Role", role_name):
			continue

		frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": role_name,
				"desk_access": 1,
			}
		).insert(ignore_permissions=True)
