# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _


class EmailConnector:
	def send(self, export_doc, package):
		recipients = [row.strip() for row in (export_doc.email_recipients or "").split(",") if row.strip()]
		if not recipients:
			frappe.throw(_("Email recipients are required."))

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
