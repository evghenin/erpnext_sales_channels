# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SalesChannelExport(Document):
	def validate(self):
		if self.schedule in {"Daily", "Weekly"} and not self.schedule_time:
			frappe.throw(_("Time is required for a scheduled export."))
		if self.schedule == "Weekly" and not self.schedule_weekday:
			frappe.throw(_("Weekday is required for a weekly export."))
		if self.export_method == "Google Drive" and not frappe.db.get_single_value("Google Settings", "enable"):
			frappe.throw(_("Enable Google Settings before using Google Drive."))
