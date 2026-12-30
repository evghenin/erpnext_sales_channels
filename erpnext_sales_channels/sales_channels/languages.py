# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def get_global_languages(include_disabled=False):
	if not frappe.db.exists("DocType", "Sales Channels Settings"):
		return []

	settings = frappe.get_cached_doc("Sales Channels Settings")
	languages = []
	for row in settings.languages:
		if not row.language:
			continue
		if row.disabled and not include_disabled:
			continue
		languages.append(row.language)
	return languages


def get_channel_languages(sales_channel, include_disabled=False):
	if not sales_channel:
		return []

	global_languages = set(get_global_languages())
	channel = frappe.get_cached_doc("Sales Channel", sales_channel)
	languages = []
	for row in channel.get("languages") or []:
		if not row.language or row.language not in global_languages:
			continue
		if row.disabled and not include_disabled:
			continue
		languages.append(row.language)
	return languages


def merge_language_rows(doc, table_field, active_languages, value_fields):
	"""Keep rows for inactive languages and update only active ones."""
	existing = {}
	if not doc.is_new():
		for row in frappe.get_all(
			doc.meta.get_field(table_field).options,
			filters={"parent": doc.name, "parenttype": doc.doctype, "parentfield": table_field},
			fields=["*"],
		):
			existing[row.language] = row

	submitted = {}
	for row in doc.get(table_field) or []:
		if row.language:
			submitted[row.language] = row

	merged = []
	seen = set()

	for language in active_languages:
		source = submitted.get(language) or existing.get(language)
		if not source:
			merged.append({"language": language})
			seen.add(language)
			continue
		merged.append(_row_values(source, value_fields))
		seen.add(language)

	for language, source in existing.items():
		if language in seen:
			continue
		merged.append(_row_values(source, value_fields))
		seen.add(language)

	for language, source in submitted.items():
		if language in seen:
			continue
		merged.append(_row_values(source, value_fields))

	doc.set(table_field, [])
	for values in merged:
		doc.append(table_field, values)


def language_has_content(language):
	if frappe.db.exists("DocType", "Item Content Translation"):
		if frappe.db.exists(
			"Item Content Translation",
			{"language": language, "item_name": ["!=", ""]},
		) or frappe.db.exists(
			"Item Content Translation",
			{"language": language, "description": ["!=", ""]},
		):
			return True

	if frappe.db.exists("DocType", "Sales Channel Item Translation"):
		if frappe.db.exists(
			"Sales Channel Item Translation",
			{"language": language, "item_name": ["!=", ""]},
		) or frappe.db.exists(
			"Sales Channel Item Translation",
			{"language": language, "description": ["!=", ""]},
		):
			return True

	return False


def language_used_on_channel(language):
	if not frappe.db.exists("DocType", "Sales Channel Language"):
		return False
	return bool(frappe.db.exists("Sales Channel Language", {"language": language}))


def delete_language_content(language):
	for doctype in ("Item Content Translation", "Sales Channel Item Translation"):
		if not frappe.db.exists("DocType", doctype):
			continue
		for name in frappe.get_all(doctype, filters={"language": language}, pluck="name"):
			frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)

	if frappe.db.exists("DocType", "Sales Channel Language"):
		for name in frappe.get_all("Sales Channel Language", filters={"language": language}, pluck="name"):
			frappe.delete_doc("Sales Channel Language", name, ignore_permissions=True, force=True)


@frappe.whitelist()
def get_active_languages(sales_channel=None):
	if sales_channel:
		languages = get_channel_languages(sales_channel)
	else:
		languages = get_global_languages()
	return get_language_options(languages)


def get_language_options(languages):
	if not languages:
		return []

	names = {
		row.name: row.language_name
		for row in frappe.get_all(
			"Language",
			filters={"name": ["in", languages]},
			fields=["name", "language_name"],
		)
	}
	return [
		{
			"language": language,
			"language_name": names.get(language) or language,
		}
		for language in languages
	]


@frappe.whitelist()
def check_removed_languages(languages):
	if isinstance(languages, str):
		languages = frappe.parse_json(languages)

	current = set(get_global_languages(include_disabled=True))
	submitted = {row.get("language") for row in languages or [] if row.get("language")}
	removed = sorted(current - submitted)
	blocked = []

	for language in removed:
		reasons = []
		if language_used_on_channel(language):
			reasons.append(_("used on a Sales Channel"))
		if language_has_content(language):
			reasons.append(_("has saved content"))
		if reasons:
			blocked.append({"language": language, "reasons": reasons})

	return {"removed": removed, "blocked": blocked}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def channel_language_query(doctype, txt, searchfield, start, page_len, filters):
	languages = get_global_languages()
	if txt:
		languages = [language for language in languages if txt.lower() in language.lower()]

	return [(language,) for language in languages[start : start + page_len]]


def _row_values(source, value_fields):
	values = {"language": source.get("language") if isinstance(source, dict) else source.language}
	for fieldname in value_fields:
		if isinstance(source, dict):
			values[fieldname] = source.get(fieldname)
		else:
			values[fieldname] = source.get(fieldname)
	return values
