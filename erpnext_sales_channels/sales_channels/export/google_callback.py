# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import json

import frappe

from erpnext_sales_channels.sales_channels.export.connectors.google_drive import authorize_access


@frappe.whitelist(methods=["GET"])
def callback(state: str, code: str | None = None, error: str | None = None):
	parsed = json.loads(state)
	if parsed.get("sales_channel_export"):
		redirect = parsed.get("redirect") or "/app"
		if not error and code:
			authorize_access(parsed["sales_channel_export"], reauthorize=0, code=code)
			frappe.db.commit()
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = redirect
		return

	from frappe.integrations.google_oauth import callback as frappe_callback

	return frappe_callback(state, code, error)
