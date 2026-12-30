# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe


def execute():
	if not frappe.db.has_column("Sales Channel Export", "overwrite_existing_file"):
		return

	frappe.db.sql(
		"""
		UPDATE `tabSales Channel Export`
		SET overwrite_existing_file = 1
		"""
	)
