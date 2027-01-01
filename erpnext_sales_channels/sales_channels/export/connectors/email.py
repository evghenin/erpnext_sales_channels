# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from erpnext_sales_channels.sales_channels.export.connectors import google_drive


class EmailConnector:
	def upload_images(self, export_doc, folder, images_dir, on_uploaded=None):
		"""Upload to the shared Google Drive folder with the access saved in the settings."""
		settings = frappe.get_single("Sales Channels Settings")
		service = google_drive.get_drive_service(settings, "shared_drive_refresh_token")
		return google_drive.upload_images(service, folder, images_dir, on_uploaded)

	def send(self, export_doc, package):
		recipients = [row.strip() for row in (export_doc.email_recipients or "").split(",") if row.strip()]
		if not recipients:
			frappe.throw(_("Fill in Recipients in the Email section of this export."))

		frappe.sendmail(
			recipients=recipients,
			subject=export_doc.email_subject or _("Sales Channel Catalog"),
			message=export_doc.email_message or _("Catalog export is attached."),
			attachments=[
				{
					"fname": package["filename"],
					"fcontent": package["content"],
				}
			],
			reference_doctype=export_doc.doctype,
			reference_name=export_doc.name,
			now=True,
		)
