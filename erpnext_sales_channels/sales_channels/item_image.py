# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe


def get_item_image(item_code):
	if not item_code:
		return None

	return frappe.db.get_value("Item", item_code, "image")


def set_item_image(doc, item_field):
	doc.image = get_item_image(doc.get(item_field))


def sync_from_item(doc, method=None):
	if not doc.has_value_changed("image"):
		return

	sync_item_image(doc.name, doc.image)


def sync_item_image(item_code, image=None):
	if not item_code:
		return

	if image is None:
		image = get_item_image(item_code)

	if frappe.db.has_column("Item Content", "image") and frappe.db.exists("Item Content", item_code):
		frappe.db.set_value("Item Content", item_code, "image", image, update_modified=False)

	if frappe.db.has_column("Sales Channel Item", "image"):
		frappe.db.set_value(
			"Sales Channel Item",
			{"item_code": item_code},
			"image",
			image,
			update_modified=False,
		)


def sync_from_sales_channel(doc, method=None):
	if not doc.has_value_changed("channel_name"):
		return

	if frappe.db.has_column("Sales Channel Item", "sales_channel_name"):
		frappe.db.set_value(
			"Sales Channel Item",
			{"sales_channel": doc.name},
			"sales_channel_name",
			doc.channel_name,
			update_modified=False,
		)


def backfill_item_images():
	if frappe.db.has_column("Item Content", "image"):
		frappe.db.sql(
			"""
			UPDATE `tabItem Content` AS content
			INNER JOIN `tabItem` AS item ON item.name = content.item
			SET content.image = item.image
			"""
		)

	if frappe.db.has_column("Sales Channel Item", "image"):
		frappe.db.sql(
			"""
			UPDATE `tabSales Channel Item` AS channel_item
			INNER JOIN `tabItem` AS item ON item.name = channel_item.item_code
			SET channel_item.image = item.image
			"""
		)

	if frappe.db.has_column("Sales Channel Item", "sales_channel_name"):
		frappe.db.sql(
			"""
			UPDATE `tabSales Channel Item` AS channel_item
			INNER JOIN `tabSales Channel` AS channel ON channel.name = channel_item.sales_channel
			SET channel_item.sales_channel_name = channel.channel_name
			"""
		)
