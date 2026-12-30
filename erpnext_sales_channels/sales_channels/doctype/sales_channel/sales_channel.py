# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SalesChannel(Document):
	def validate(self):
		self.validate_price_lists()
		self.validate_warehouses()
		self.validate_cost_center()
		self.validate_languages()

	def validate_price_lists(self):
		for fieldname in ("selling_price_list", "recommended_price_list"):
			price_list = self.get(fieldname)
			if not price_list:
				continue
			if not frappe.db.get_value("Price List", price_list, "selling"):
				frappe.throw(
					_("Price List {0} must be a selling price list.").format(frappe.bold(price_list))
				)

	def validate_warehouses(self):
		seen = set()
		enabled = 0

		for row in self.stock_warehouses:
			if not row.warehouse:
				continue
			if row.warehouse in seen:
				frappe.throw(_("Warehouse {0} is added more than once.").format(frappe.bold(row.warehouse)))
			seen.add(row.warehouse)

			warehouse_company = frappe.db.get_value("Warehouse", row.warehouse, "company")
			if warehouse_company and warehouse_company != self.company:
				frappe.throw(
					_("Warehouse {0} belongs to {1}, not {2}.").format(
						frappe.bold(row.warehouse),
						frappe.bold(warehouse_company),
						frappe.bold(self.company),
					)
				)

			if not row.disabled:
				enabled += 1

		if not enabled:
			frappe.throw(_("Add at least one enabled warehouse."))

	def validate_languages(self):
		from erpnext_sales_channels.sales_channels.languages import get_global_languages

		allowed = set(get_global_languages())
		seen = set()
		for row in self.get("languages") or []:
			if not row.language:
				continue
			if row.language in seen:
				frappe.throw(_("Language {0} is added more than once.").format(frappe.bold(row.language)))
			seen.add(row.language)
			if row.language not in allowed:
				frappe.throw(
					_("Language {0} is not an active catalog language.").format(frappe.bold(row.language))
				)

	def validate_cost_center(self):
		if not self.cost_center:
			return

		cost_center_company = frappe.db.get_value("Cost Center", self.cost_center, "company")
		if cost_center_company and cost_center_company != self.company:
			frappe.throw(
				_("Cost Center {0} belongs to {1}, not {2}.").format(
					frappe.bold(self.cost_center),
					frappe.bold(cost_center_company),
					frappe.bold(self.company),
				)
			)
