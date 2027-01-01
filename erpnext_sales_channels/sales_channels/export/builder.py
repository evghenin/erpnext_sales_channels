# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import calendar

import frappe
from frappe.utils import flt, get_time, getdate

from erpnext_sales_channels.sales_channels.content import (
	absolute_image_url,
	description_is_empty,
	resolve_content,
)
from erpnext_sales_channels.sales_channels.html_text import clean_description_html, html_to_plain_text
from erpnext_sales_channels.sales_channels.languages import get_channel_languages


def build_catalog(sales_channel, on_progress=None):
	channel = frappe.get_doc("Sales Channel", sales_channel)
	languages = get_channel_languages(channel.name)
	items = []
	skipped = []

	if channel.disabled:
		return {"items": items, "skipped": [{"item_code": "", "reason": "Sales Channel is disabled"}]}
	if not languages:
		return {"items": items, "skipped": [{"item_code": "", "reason": "No active languages"}]}

	rows = frappe.get_all(
		"Sales Channel Item",
		filters={"sales_channel": channel.name, "disabled": 0},
		pluck="name",
	)
	for index, name in enumerate(rows):
		if on_progress:
			on_progress(index, len(rows))
		channel_item = frappe.get_doc("Sales Channel Item", name)
		item = frappe.db.get_value(
			"Item",
			channel_item.item_code,
			["disabled", "brand", "stock_uom"],
			as_dict=True,
		)
		if not item or item.disabled:
			skipped.append({"item_code": channel_item.item_code, "reason": "Item is disabled or missing"})
			continue

		content = resolve_content(channel_item, languages)
		if not content["has_default"]:
			skipped.append({"item_code": channel_item.item_code, "reason": "Item Content is missing"})
			continue
		if content["missing_languages"]:
			skipped.append(
				{
					"item_code": channel_item.item_code,
					"reason": "Missing translation: " + ", ".join(content["missing_languages"]),
				}
			)
			continue
		if not content["images"]:
			skipped.append({"item_code": channel_item.item_code, "reason": "No export images"})
			continue

		selling = get_price(channel_item.item_code, channel.selling_price_list)
		recommended = get_price(channel_item.item_code, channel.recommended_price_list)
		if not selling or not recommended:
			skipped.append({"item_code": channel_item.item_code, "reason": "Selling or recommended price is missing"})
			continue

		translations = {}
		for language, values in content["translations"].items():
			description_html = clean_description_html(values["description"])
			description_text = html_to_plain_text(description_html)
			description = description_html if channel.description_format == "HTML" else description_text
			if not values["item_name"] or description_is_empty(description_html):
				skipped.append({"item_code": channel_item.item_code, "reason": f"Empty content for {language}"})
				break
			translations[language] = {
				"item_name": values["item_name"],
				"description": description,
				"description_text": description_text,
			}
		else:
			items.append(
				{
					"item_code": channel_item.item_code,
					"barcode": channel_item.barcode,
					"brand": item.brand,
					"stock_uom": item.stock_uom,
					"category_name": channel_item.category_name,
					"product_color": channel_item.product_color,
					"selling_rate": selling["rate"],
					"selling_currency": selling["currency"],
					"recommended_rate": recommended["rate"],
					"recommended_currency": recommended["currency"],
					"qty": get_available_qty(channel_item.item_code, channel),
					"weight_per_unit": channel_item.weight_per_unit,
					"weight_uom": channel_item.weight_uom,
					"images": [absolute_image_url(image) for image in content["images"]],
					"translations": translations,
				}
			)

	if on_progress:
		on_progress(len(rows), len(rows))
	return {"items": items, "skipped": skipped}


def get_price(item_code, price_list):
	if not item_code or not price_list:
		return None

	today = getdate()
	currency = frappe.db.get_value("Price List", price_list, "currency")
	prices = frappe.get_all(
		"Item Price",
		filters={"item_code": item_code, "price_list": price_list, "selling": 1},
		fields=["price_list_rate", "valid_from", "valid_upto"],
		order_by="valid_from desc, modified desc",
		limit=20,
	)
	for row in prices:
		valid_from_ok = not row.valid_from or getdate(row.valid_from) <= today
		valid_upto_ok = not row.valid_upto or getdate(row.valid_upto) >= today
		if valid_from_ok and valid_upto_ok:
			return {"rate": flt(row.price_list_rate), "currency": currency}
	return None


def get_available_qty(item_code, channel):
	warehouses = [
		row.warehouse for row in channel.stock_warehouses if row.warehouse and not row.disabled
	]
	if not warehouses:
		return 0

	bins = frappe.get_all(
		"Bin",
		filters={"item_code": item_code, "warehouse": ["in", warehouses]},
		fields=["actual_qty", "reserved_qty"],
	)
	qty = 0
	for row in bins:
		qty += max(flt(row.actual_qty) - flt(row.reserved_qty), 0)
	return qty


def is_due(export_doc, now):
	if export_doc.disabled or export_doc.schedule == "Manual":
		return False
	if not export_doc.schedule_time:
		return False
	if get_time(export_doc.schedule_time).hour != now.hour:
		return False
	if export_doc.schedule == "Weekly":
		weekday = calendar.day_name[now.weekday()]
		if export_doc.schedule_weekday != weekday:
			return False
	if export_doc.last_run_on:
		last_run = frappe.utils.get_datetime(export_doc.last_run_on)
		if last_run.date() == now.date() and last_run.hour == now.hour:
			return False
	return True
