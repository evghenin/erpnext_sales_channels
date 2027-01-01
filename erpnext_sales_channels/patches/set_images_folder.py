# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe

from erpnext_sales_channels.sales_channels.export.images import normalize_ftp_path


def execute():
	"""Keep exports that already upload images on their own folder instead of the shared one."""
	exports = frappe.get_all(
		"Sales Channel Export",
		filters={"include_images": 1, "export_method": ["in", ["FTP", "Google Drive"]]},
		fields=["name", "export_method", "ftp_path"],
	)
	for row in exports:
		values = {"use_shared_images_folder": 0}
		if row.export_method == "FTP":
			values["images_ftp_path"] = normalize_ftp_path(f"{row.ftp_path or ''}/images")
		# The ID of the Google Drive images folder was never saved, so it has to be set by hand.
		frappe.db.set_value("Sales Channel Export", row.name, values, update_modified=False)
