# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import json
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from frappe.utils import get_system_timezone, now_datetime
from frappe.utils.xlsxutils import make_xlsx


def catalog_generated_at(value=None):
	dt = value or now_datetime()
	if dt.tzinfo is None:
		dt = dt.replace(tzinfo=ZoneInfo(get_system_timezone()))
	return dt.isoformat(timespec="seconds")


def render_catalog(catalog, export_format, image_paths=None):
	items = []
	for index, item in enumerate(catalog["items"]):
		rendered = dict(item)
		if image_paths and index < len(image_paths):
			rendered["images"] = image_paths[index]
		items.append(rendered)

	generated_at = catalog.get("generated_at") or catalog_generated_at()

	if export_format == "XML":
		content = render_xml(items, generated_at).encode()
		extension = "xml"
	elif export_format == "Excel":
		content = render_excel(items, generated_at).getvalue()
		extension = "xlsx"
	else:
		content = json.dumps({"generated_at": generated_at, "items": items}, ensure_ascii=False, indent=2).encode()
		extension = "json"

	return {"content": content, "extension": extension, "items": items, "generated_at": generated_at}


def render_xml(items, generated_at):
	parts = ["<?xml version='1.0' encoding='UTF-8'?>", "<catalog>", f"<generated_at>{escape(generated_at)}</generated_at>"]
	for item in items:
		parts.append("<item>")
		for field in (
			"item_code",
			"barcode",
			"brand",
			"stock_uom",
			"category_name",
			"product_color",
			"selling_rate",
			"selling_currency",
			"recommended_rate",
			"recommended_currency",
			"qty",
			"weight_per_unit",
			"weight_uom",
		):
			parts.append(f"<{field}>{escape(str(item.get(field) or ''))}</{field}>")
		parts.append("<images>")
		for image in item.get("images") or []:
			parts.append(f"<image>{escape(image)}</image>")
		parts.append("</images>")
		parts.append("<translations>")
		for language, values in (item.get("translations") or {}).items():
			parts.append(f"<translation language='{escape(language)}'>")
			for field in ("item_name", "description", "description_text"):
				parts.append(f"<{field}>{escape(str(values.get(field) or ''))}</{field}>")
			parts.append("</translation>")
		parts.append("</translations>")
		parts.append("</item>")
	parts.append("</catalog>")
	return "\n".join(parts)


def render_excel(items, generated_at):
	languages = []
	image_count = 0
	for item in items:
		for language in item.get("translations") or {}:
			if language not in languages:
				languages.append(language)
		image_count = max(image_count, len(item.get("images") or []))

	headers = [
		"generated_at",
		"item_code",
		"barcode",
		"brand",
		"stock_uom",
		"category_name",
		"product_color",
		"selling_rate",
		"selling_currency",
		"recommended_rate",
		"recommended_currency",
		"qty",
		"weight_per_unit",
		"weight_uom",
	]
	for language in languages:
		headers.extend(
			[
				f"name_{language}",
				f"description_{language}",
				f"description_text_{language}",
			]
		)
	for index in range(image_count):
		headers.append(f"image_{index + 1}")

	rows = [headers]
	for item in items:
		row = [generated_at] + [item.get(field) for field in headers[1:14]]
		translations = item.get("translations") or {}
		for language in languages:
			values = translations.get(language) or {}
			row.extend(
				[
					values.get("item_name"),
					values.get("description"),
					values.get("description_text"),
				]
			)
		images = item.get("images") or []
		for index in range(image_count):
			row.append(images[index] if index < len(images) else "")
		rows.append(row)

	return make_xlsx(rows, "Catalog")
