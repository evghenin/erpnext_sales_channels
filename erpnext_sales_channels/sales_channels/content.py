# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import get_url, is_image, strip_html

from erpnext_sales_channels.sales_channels.html_text import clean_description_html


def validate_item_images(item_code, rows):
	for row in rows or []:
		if not row.image:
			continue
		file_doc = get_item_image_file(item_code, row.image)
		if not file_doc:
			frappe.throw(
				_("Image {0} must be a public image attachment of Item {1}.").format(
					frappe.bold(row.image), frappe.bold(item_code)
				)
			)
	validate_cover_image(rows)


def validate_cover_image(rows):
	image_rows = sorted_image_rows(rows)
	covers = [row for row in image_rows if row.is_cover]
	if len(covers) > 1:
		frappe.throw(_("Only one cover image is allowed."))
	if image_rows and not covers:
		image_rows[0].is_cover = 1


def sorted_image_rows(rows):
	return sorted(
		[row for row in rows or [] if row.image],
		key=lambda row: row.idx or 0,
	)


def ordered_image_rows(rows):
	image_rows = sorted_image_rows(rows)
	covers = [row for row in image_rows if row.is_cover]
	others = [row for row in image_rows if not row.is_cover]
	return covers + others


def get_item_image_file(item_code, value):
	if not item_code or not value:
		return None

	fields = ["name", "file_name", "file_url", "is_private", "is_folder"]
	filters = {"attached_to_doctype": "Item", "attached_to_name": item_code}
	file_doc = frappe.db.get_value("File", {**filters, "name": value}, fields, as_dict=True)
	if not file_doc:
		file_doc = frappe.db.get_value("File", {**filters, "file_url": value}, fields, as_dict=True)
	if not file_doc or file_doc.is_folder or file_doc.is_private:
		return None
	if not is_image(file_doc.file_name or file_doc.file_url or ""):
		return None
	return file_doc


def get_item_image_files(item_code):
	if not item_code:
		return []

	files = frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": "Item",
			"attached_to_name": item_code,
			"is_folder": 0,
			"is_private": 0,
		},
		fields=["name", "file_name", "file_url"],
		order_by="creation asc",
	)
	return [row for row in files if is_image(row.file_name or row.file_url or "")]


def image_file_url(item_code, value):
	file_doc = get_item_image_file(item_code, value)
	if file_doc:
		return file_doc.file_url
	return value or ""


@frappe.whitelist()
def get_item_image_options(item_code):
	return [
		{"file_name": row.file_name, "file_url": row.file_url}
		for row in get_item_image_files(item_code)
		if row.file_url
	]


def description_is_empty(value):
	return not strip_html(value or "").strip()


def clean_translation_descriptions(rows):
	for row in rows or []:
		if row.description:
			row.description = clean_description_html(row.description)


def get_item_content(item_code):
	if not item_code or not frappe.db.exists("Item Content", item_code):
		return None
	return frappe.get_doc("Item Content", item_code)


def resolve_content(channel_item, languages):
	default_content = get_item_content(channel_item.item_code)
	default_translations = {}
	default_images = []
	if default_content:
		for row in default_content.translations:
			default_translations[row.language] = row
		default_images = [
			image_file_url(channel_item.item_code, row.image) for row in ordered_image_rows(default_content.images)
		]

	channel_translations = {row.language: row for row in channel_item.get("content_translations") or []}
	translations = {}
	missing = []

	for language in languages:
		channel_row = channel_translations.get(language)
		default_row = default_translations.get(language)
		item_name = None
		description = None

		if channel_row and not channel_row.use_default_item_name:
			item_name = channel_row.item_name
		elif default_row:
			item_name = default_row.item_name

		if channel_row and not channel_row.use_default_description:
			description = channel_row.description
		elif default_row:
			description = default_row.description

		description = clean_description_html(description)
		if not item_name or description_is_empty(description):
			missing.append(language)

		translations[language] = {
			"item_name": item_name or "",
			"description": description or "",
		}

	if channel_item.get("use_default_images"):
		images = default_images
	else:
		images = [
			image_file_url(channel_item.item_code, row.image)
			for row in ordered_image_rows(channel_item.get("content_images"))
		]

	return {
		"has_default": bool(default_content),
		"translations": translations,
		"images": images,
		"missing_languages": missing,
	}


def absolute_image_url(file_url):
	if not file_url:
		return ""
	if file_url.startswith("http://") or file_url.startswith("https://"):
		return file_url
	return get_url(file_url)
