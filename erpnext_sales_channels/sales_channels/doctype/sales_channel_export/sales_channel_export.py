# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_sales_channels.sales_channels.export.images import (
	images_storage,
	resolve_catalog_folder,
	resolve_images_folder,
)


class SalesChannelExport(Document):
	def validate(self):
		if self.schedule in {"Daily", "Weekly"} and not self.schedule_time:
			frappe.throw(_("Time is required for a scheduled export."))
		if self.schedule == "Weekly" and not self.schedule_weekday:
			frappe.throw(_("Weekday is required for a weekly export."))
		uses_drive = self.export_method == "Google Drive" or images_storage(self) == "Google Drive"
		if uses_drive and not frappe.db.get_single_value("Google Settings", "enable"):
			link = f"<a href='/app/google-settings'>{_('Google Settings')}</a>"
			frappe.throw(_("Enable {0} before using Google Drive.").format(link))
		resolve_catalog_folder(self)
		resolve_images_folder(self)
