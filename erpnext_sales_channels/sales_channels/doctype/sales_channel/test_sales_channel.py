# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from datetime import datetime
from io import BytesIO
from unittest.mock import patch

import frappe
from openpyxl import load_workbook
from PIL import Image
from frappe.tests.utils import FrappeTestCase
test_ignore = [
	"Item",
	"Customer",
	"Company",
	"Warehouse",
	"Price List",
	"Cost Center",
	"Sales Partner",
	"Payment Terms Template",
	"UOM",
	"Language",
	"Sales Channel",
]

from erpnext_sales_channels.sales_channels.content import resolve_content
from erpnext_sales_channels.sales_channels.export.builder import build_catalog, is_due
from erpnext_sales_channels.sales_channels.export.renderers import catalog_generated_at, render_catalog
from erpnext_sales_channels.sales_channels.html_text import clean_description_html, html_to_plain_text
from erpnext_sales_channels.sales_channels.languages import get_channel_languages, get_global_languages


class TestSalesChannelCatalog(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.ensure_languages()
		self.company = self.get_company()
		self.warehouse = self.get_warehouse()
		self.selling_price_list = self.get_price_list("Catalog Selling")
		self.recommended_price_list = self.get_price_list("Catalog Recommended")
		self.set_global_languages(["en", "ru", "ro"])

	def test_html_to_plain_text_keeps_structure(self):
		html = (
			"<div class='ql-editor read-mode'>"
			"<h2>Title</h2>"
			"<p>Hello <strong>bold</strong> <a href='https://example.com'>link</a></p>"
			"<ul><li>One</li><li>Two</li></ul>"
			"<ol><li>First</li><li>Second</li></ol>"
			"<blockquote>Cited</blockquote>"
			"</div>"
		)
		text = html_to_plain_text(html)
		self.assertEqual(
			clean_description_html(html),
			'<h2>Title</h2><p>Hello <strong>bold</strong> <a href="https://example.com">link</a></p><ul><li>One</li><li>Two</li></ul><ol><li>First</li><li>Second</li></ol><blockquote>Cited</blockquote>',
		)
		self.assertIn("Title", text)
		self.assertIn("Hello bold link (https://example.com)", text)
		self.assertIn("• One", text)
		self.assertIn("• Two", text)
		self.assertIn("1. First", text)
		self.assertIn("2. Second", text)
		self.assertIn("| Cited", text)
		self.assertIn("Title\nHello bold link (https://example.com)", text)
		self.assertIn("• Two\n1. First", text)
		self.assertEqual(html_to_plain_text("<p>line 1<br>line 2</p><p>next</p>"), "line 1\nline 2\nnext")
		self.assertEqual(html_to_plain_text("<p>a</p><p><br></p><p>b</p>"), "a\n\nb")
		self.assertNotIn("**", text)
		self.assertNotIn("##", text)
		self.assertNotIn("[link]", text)

		quill_html = (
			"<p>Подушка <strong>стеганная </strong>50х70</p>"
			"<p>Список 1</p>"
			'<ol><li data-list="ordered"><span class="ql-ui" contenteditable="false"></span>пункт 1</li>'
			'<li data-list="ordered"><span class="ql-ui" contenteditable="false"></span>пункт 2</li></ol>'
			"<p>Список 2</p>"
			'<ol><li data-list="bullet"><span class="ql-ui" contenteditable="false"></span>пункт 1</li>'
			'<li data-list="bullet"><span class="ql-ui" contenteditable="false"></span>пункт 2</li></ol>'
			"<p>Список 3</p>"
			'<ol><li data-list="unchecked"><span class="ql-ui" contenteditable="false"></span>пункт 1</li>'
			'<li data-list="checked"><span class="ql-ui" contenteditable="false"></span>пункт 2</li></ol>'
		)
		quill_text = html_to_plain_text(quill_html)
		self.assertIn("1. пункт 1", quill_text)
		self.assertIn("2. пункт 2", quill_text)
		self.assertIn("• пункт 1", quill_text)
		self.assertIn("• пункт 2", quill_text)
		self.assertIn("◦ пункт 1", quill_text)
		self.assertIn("✓ пункт 2", quill_text)
		self.assertIn("Подушка стеганная 50х70\nСписок 1", quill_text)
		self.assertIn("2. пункт 2\nСписок 2", quill_text)
		self.assertNotIn("1. пункт 1\n2. пункт 2\nСписок 2\n1. пункт 1", quill_text)

	def test_language_delete_requires_confirmation(self):
		item = self.make_catalog_item()
		self.make_item_content(item.name)
		settings = frappe.get_single("Sales Channels Settings")
		settings.languages = [row for row in settings.languages if row.language != "ro"]
		settings.confirm_language_deletion = 0
		self.assertRaises(frappe.ValidationError, settings.save)

		settings = frappe.get_single("Sales Channels Settings")
		settings.languages = [row for row in settings.languages if row.language != "ro"]
		settings.confirm_language_deletion = 1
		settings.save()
		self.assertNotIn("ro", get_global_languages(include_disabled=True))
		self.assertFalse(
			frappe.db.exists("Item Content Translation", {"parent": item.name, "language": "ro"})
		)

	def test_disabled_language_keeps_content(self):
		item = self.make_catalog_item()
		self.make_item_content(item.name)
		settings = frappe.get_single("Sales Channels Settings")
		for row in settings.languages:
			if row.language == "ro":
				row.disabled = 1
		settings.save()

		self.assertNotIn("ro", get_global_languages())
		self.assertTrue(
			frappe.db.exists("Item Content Translation", {"parent": item.name, "language": "ro"})
		)

		content = frappe.get_doc("Item Content", item.name)
		content.save()
		self.assertTrue(
			frappe.db.exists("Item Content Translation", {"parent": item.name, "language": "ro"})
		)

		settings = frappe.get_single("Sales Channels Settings")
		for row in settings.languages:
			if row.language == "ro":
				row.disabled = 0
		settings.save()
		content = frappe.get_doc("Item Content", item.name)
		ro = next(row for row in content.translations if row.language == "ro")
		self.assertEqual(ro.item_name, "Name ro")

	def test_channel_inheritance_and_hidden_language(self):
		item = self.make_catalog_item()
		self.make_item_content(item.name)
		channel = self.make_channel(languages=["en", "ru"])
		channel_item = self.make_channel_item(channel.name, item.name)

		self.assertEqual(channel_item.name, f"{channel.name}-{item.name}")
		self.assertEqual(channel_item.use_default_images, 1)
		for row in channel_item.content_translations:
			self.assertEqual(row.use_default_item_name, 1)
			self.assertFalse(row.item_name)
			self.assertFalse(row.description)

		resolved = resolve_content(channel_item, ["en", "ru"])
		self.assertEqual(resolved["translations"]["en"]["item_name"], "Name en")
		self.assertTrue(resolved["images"])
		self.assertTrue(resolved["images"][0].startswith("/files/"))

		en = next(row for row in channel_item.content_translations if row.language == "en")
		en.use_default_item_name = 0
		en.item_name = "Channel EN"
		channel_item.save()
		channel_item.reload()
		en = next(row for row in channel_item.content_translations if row.language == "en")
		self.assertEqual(en.item_name, "Channel EN")

		channel.languages = [row for row in channel.languages if row.language != "ru"]
		channel.append("languages", {"language": "ru", "disabled": 1})
		channel.save()
		self.assertEqual(get_channel_languages(channel.name), ["en"])

		channel_item.reload()
		channel_item.save()
		self.assertTrue(
			frappe.db.exists(
				"Sales Channel Item Translation",
				{"parent": channel_item.name, "language": "ru"},
			)
		)

	def test_item_content_is_unique(self):
		item = self.make_catalog_item()
		self.make_item_content(item.name)
		duplicate = frappe.get_doc({"doctype": "Item Content", "item": item.name})
		self.assertRaises(frappe.DuplicateEntryError, duplicate.insert)

	def test_catalog_skip_and_export_fields(self):
		item = self.make_catalog_item()
		self.make_item_content(item.name)
		self.make_price(item.name, self.selling_price_list, 10)
		self.make_price(item.name, self.recommended_price_list, 15)
		channel = self.make_channel(languages=["en", "ru", "ro"], description_format="Plain Text")
		self.make_channel_item(channel.name, item.name)

		catalog = build_catalog(channel.name)
		self.assertEqual(len(catalog["items"]), 1)
		row = catalog["items"][0]
		self.assertEqual(row["selling_rate"], 10)
		self.assertEqual(row["recommended_rate"], 15)
		self.assertEqual(row["qty"], 0)
		self.assertEqual(row["translations"]["en"]["description"], row["translations"]["en"]["description_text"])
		self.assertNotIn("description_html", row["translations"]["en"])
		self.assertNotIn("<p>", row["translations"]["en"]["description"])

		missing = self.make_catalog_item()
		self.make_channel_item(channel.name, missing.name)
		catalog = build_catalog(channel.name)
		self.assertTrue(any(skip["item_code"] == missing.name for skip in catalog["skipped"]))

	def test_renderers_and_image_path_rewrite(self):
		catalog = {
			"items": [
				{
					"item_code": "ITEM-1",
					"barcode": "123",
					"brand": "",
					"stock_uom": "Nos",
					"category_name": "Cat",
					"product_color": "Red",
					"selling_rate": 10,
					"selling_currency": "MDL",
					"recommended_rate": 12,
					"recommended_currency": "MDL",
					"qty": 0,
					"weight_per_unit": 1,
					"weight_uom": "Kg",
					"images": ["https://example.com/files/a.jpg"],
					"translations": {
						"en": {
							"item_name": "Name",
							"description": "Desc",
							"description_text": "Desc",
						}
					},
				}
			]
		}
		generated_at = catalog_generated_at(datetime(2026, 12, 30, 12, 6, 0))
		self.assertRegex(generated_at, r"^2026-12-30T12:06:00[+-]\d{2}:\d{2}$")
		catalog["generated_at"] = generated_at
		json_file = render_catalog(catalog, "JSON")
		self.assertEqual(json_file["extension"], "json")
		self.assertIn(b"ITEM-1", json_file["content"])
		self.assertIn(f'"generated_at": "{generated_at}"'.encode(), json_file["content"])

		xml_file = render_catalog(catalog, "XML")
		self.assertIn(b"<catalog>", xml_file["content"])
		self.assertIn(f"<generated_at>{generated_at}</generated_at>".encode(), xml_file["content"])

		excel_file = render_catalog(catalog, "Excel")
		self.assertEqual(excel_file["extension"], "xlsx")
		self.assertTrue(excel_file["content"])
		workbook = load_workbook(BytesIO(excel_file["content"]))
		self.assertEqual(workbook.active["A1"].value, "generated_at")
		self.assertEqual(workbook.active["A2"].value, generated_at)

		rewritten = render_catalog(catalog, "JSON", [["images/item-1-1.jpg"]])
		self.assertIn(b"images/item-1-1.jpg", rewritten["content"])
		self.assertNotIn(b"https://example.com/files/a.jpg", rewritten["content"])

	def test_schedule_does_not_rerun_same_hour(self):
		now = datetime(2026, 12, 30, 8, 15, 0)
		export_doc = frappe._dict(
			{
				"disabled": 0,
				"schedule": "Daily",
				"schedule_time": "08:00:00",
				"schedule_weekday": None,
				"last_run_on": None,
			}
		)
		self.assertTrue(is_due(export_doc, now))
		export_doc.last_run_on = now
		self.assertFalse(is_due(export_doc, now))

		export_doc.schedule = "Weekly"
		export_doc.schedule_weekday = "Wednesday"
		export_doc.last_run_on = None
		self.assertTrue(is_due(export_doc, now))
		export_doc.schedule_weekday = "Monday"
		self.assertFalse(is_due(export_doc, now))

	def test_email_export_uses_sendmail_and_does_not_store_file(self):
		item = self.make_catalog_item()
		self.make_item_content(item.name)
		self.make_price(item.name, self.selling_price_list, 10)
		self.make_price(item.name, self.recommended_price_list, 15)
		channel = self.make_channel(languages=["en"])
		self.make_channel_item(channel.name, item.name)
		export_doc = frappe.get_doc(
			{
				"doctype": "Sales Channel Export",
				"sales_channel": channel.name,
				"export_method": "Email",
				"export_format": "JSON",
				"schedule": "Manual",
				"email_recipients": "partner@example.com",
				"email_subject": "Catalog",
			}
		).insert()

		with patch("frappe.sendmail") as sendmail:
			from erpnext_sales_channels.sales_channels.export.runner import run_export

			run_export(export_doc.name)
			sendmail.assert_called_once()
			kwargs = sendmail.call_args.kwargs
			self.assertEqual(kwargs["reference_doctype"], "Sales Channel Export")
			self.assertEqual(kwargs["reference_name"], export_doc.name)
			self.assertTrue(kwargs["attachments"][0]["fcontent"])

		export_doc.reload()
		self.assertEqual(export_doc.last_run_status, "Success")
		self.assertEqual(export_doc.last_exported_count, 1)
		self.assertFalse(
			frappe.db.exists(
				"File",
				{"attached_to_doctype": "Sales Channel Export", "attached_to_name": export_doc.name},
			)
		)

	def test_empty_catalog_is_not_sent(self):
		channel = self.make_channel(languages=["en"])
		export_doc = frappe.get_doc(
			{
				"doctype": "Sales Channel Export",
				"sales_channel": channel.name,
				"export_method": "Email",
				"export_format": "JSON",
				"schedule": "Manual",
				"email_recipients": "partner@example.com",
				"email_subject": "Catalog",
			}
		).insert()

		with patch("frappe.sendmail") as sendmail:
			from erpnext_sales_channels.sales_channels.export.runner import run_export

			run_export(export_doc.name)
			sendmail.assert_not_called()

		export_doc.reload()
		self.assertEqual(export_doc.last_run_status, "Failed")
		self.assertEqual(export_doc.last_exported_count, 0)
		self.assertIn("No items to export", export_doc.last_error)

	def test_skipped_report_has_summary_and_item_list(self):
		from erpnext_sales_channels.sales_channels.export.runner import skipped_report

		text = skipped_report(
			[
				{"item_code": "SKU1", "reason": "Item Content is missing"},
				{"item_code": "SKU2", "reason": "Item Content is missing"},
				{"item_code": "SKU3", "reason": "No export images"},
			]
		)
		self.assertEqual(
			text,
			"Item Content is missing: 2\n"
			"No export images: 1\n"
			"\n"
			"SKU1: Item Content is missing\n"
			"SKU2: Item Content is missing\n"
			"SKU3: No export images",
		)

	def test_skipped_items_are_saved_one_per_line(self):
		first = self.make_catalog_item()
		second = self.make_catalog_item()
		channel = self.make_channel(languages=["en"])
		self.make_channel_item(channel.name, first.name)
		self.make_channel_item(channel.name, second.name)
		export_doc = frappe.get_doc(
			{
				"doctype": "Sales Channel Export",
				"sales_channel": channel.name,
				"export_method": "Email",
				"export_format": "JSON",
				"schedule": "Manual",
				"email_recipients": "partner@example.com",
				"email_subject": "Catalog",
			}
		).insert()

		with patch("frappe.sendmail") as sendmail:
			from erpnext_sales_channels.sales_channels.export.runner import run_export

			run_export(export_doc.name)
			sendmail.assert_not_called()

		export_doc.reload()
		self.assertEqual(export_doc.last_run_status, "Failed")
		self.assertEqual(export_doc.last_skipped_count, 2)
		self.assertIn("No items to export", export_doc.last_error)
		self.assertIn("Item Content is missing: 2", export_doc.last_error)
		self.assertIn(f"{first.name}: Item Content is missing", export_doc.last_error)
		self.assertIn(f"{second.name}: Item Content is missing", export_doc.last_error)
		self.assertIn("\n\n", export_doc.last_error)

	def test_export_job_reports_error_as_result(self):
		item = self.make_catalog_item()
		self.make_item_content(item.name)
		self.make_price(item.name, self.selling_price_list, 10)
		self.make_price(item.name, self.recommended_price_list, 15)
		channel = self.make_channel(languages=["en"])
		self.make_channel_item(channel.name, item.name)
		export_doc = frappe.get_doc(
			{
				"doctype": "Sales Channel Export",
				"sales_channel": channel.name,
				"export_method": "Email",
				"export_format": "JSON",
				"schedule": "Manual",
				"email_recipients": "partner@example.com",
				"email_subject": "Catalog",
			}
		).insert()

		def fail_sendmail(**kwargs):
			frappe.throw("Please setup default outgoing Email Account from Tools > Email Account")

		from erpnext_sales_channels.sales_channels.export.progress import get_state
		from erpnext_sales_channels.sales_channels.export.runner import run_export_job

		with patch("frappe.sendmail", side_effect=fail_sendmail):
			run_export_job(export_doc.name, "run-1")

		state = get_state(export_doc.name)
		self.assertTrue(state["finished"])
		self.assertEqual((state["items_processed"], state["items_total"]), (1, 1))
		self.assertEqual(
			state["result"],
			{
				"last_run_status": "Failed",
				"details": "Please setup default outgoing Email Account from Tools > Email Account",
			},
		)
		self.assertEqual(
			frappe.db.get_value("Sales Channel Export", export_doc.name, "last_run_status"), "Failed"
		)

	def test_item_content_rejects_non_image_attachments(self):
		item = self.make_catalog_item()
		text_file = self.make_item_attachment(item.name, f"{item.name}.txt")
		content = frappe.get_doc({"doctype": "Item Content", "item": item.name})
		content.append("translations", {"language": "en", "item_name": "Name", "description": "<p>Desc</p>"})
		content.append("images", {"image": text_file.file_url})
		self.assertRaises(frappe.ValidationError, content.insert)

		image_file = self.make_item_attachment(item.name, f"{item.name}.jpg", image=True)
		from erpnext_sales_channels.sales_channels.content import get_item_image_files

		self.assertEqual([row.name for row in get_item_image_files(item.name)], [image_file.name])

	def test_only_one_cover_image_is_allowed(self):
		item = self.make_catalog_item()
		first = self.make_item_attachment(item.name, f"{item.name}-1.jpg", image=True)
		second = self.make_item_attachment(item.name, f"{item.name}-2.jpg", image=True)
		content = frappe.get_doc({"doctype": "Item Content", "item": item.name})
		content.append("translations", {"language": "en", "item_name": "Name", "description": "<p>Desc</p>"})
		content.append("images", {"image": first.file_url, "is_cover": 1})
		content.append("images", {"image": second.file_url, "is_cover": 1})
		self.assertRaises(frappe.ValidationError, content.insert)

		content.images[1].is_cover = 0
		content.insert()
		self.assertEqual(content.images[0].is_cover, 1)
		self.assertEqual(content.images[1].is_cover, 0)

		third = self.make_item_attachment(item.name, f"{item.name}-3.jpg", image=True)
		content.append("images", {"image": third.file_url, "is_cover": 0})
		content.images[0].is_cover = 0
		content.images[1].is_cover = 1
		content.save()
		channel = self.make_channel(languages=["en"])
		channel_item = self.make_channel_item(channel.name, item.name)
		resolved = resolve_content(channel_item, ["en"])
		self.assertEqual(resolved["images"], [second.file_url, first.file_url, third.file_url])

		channel_item.use_default_images = 0
		channel_item.append("content_images", {"image": first.file_url, "is_cover": 1})
		channel_item.append("content_images", {"image": second.file_url, "is_cover": 1})
		self.assertRaises(frappe.ValidationError, channel_item.save)

		channel_item.reload()
		channel_item.use_default_images = 0
		channel_item.append("content_images", {"image": first.file_url, "is_cover": 0})
		channel_item.append("content_images", {"image": second.file_url, "is_cover": 0})
		channel_item.append("content_images", {"image": third.file_url, "is_cover": 0})
		channel_item.content_images[1].is_cover = 1
		channel_item.save()
		self.assertEqual(channel_item.content_images[0].is_cover, 0)
		self.assertEqual(channel_item.content_images[1].is_cover, 1)
		resolved = resolve_content(channel_item, ["en"])
		self.assertEqual(resolved["images"], [second.file_url, first.file_url, third.file_url])

	def test_roles(self):
		self.assertTrue(frappe.db.exists("Role", "Sales Channels User"))
		self.assertTrue(frappe.db.exists("Role", "Sales Channels Manager"))
		self.assertFalse(frappe.db.exists("Role", "Sales Channels Master Manager"))

		user_perms = frappe.get_all(
			"DocPerm",
			filters={"parent": "Sales Channels Settings", "role": "Sales Channels User"},
		)
		self.assertFalse(user_perms)

		user_row = frappe.db.get_value(
			"DocPerm",
			{"parent": "Sales Channel Export", "role": "Sales Channels User"},
			["read", "write"],
			as_dict=True,
		)
		self.assertEqual(user_row.read, 1)
		self.assertFalse(user_row.write)

	def ensure_languages(self):
		for language in ("en", "ru", "ro"):
			if not frappe.db.exists("Language", language):
				frappe.get_doc({"doctype": "Language", "language_code": language, "language_name": language}).insert()

	def set_global_languages(self, languages):
		settings = frappe.get_single("Sales Channels Settings")
		settings.languages = []
		for language in languages:
			settings.append("languages", {"language": language, "disabled": 0})
		settings.confirm_language_deletion = 1
		settings.save()

	def get_company(self):
		company = frappe.db.get_value("Company", {"name": "_Test Company"}) or frappe.db.get_value("Company", {}, "name")
		if company:
			return company
		frappe.throw("Company is required for sales channel tests")

	def get_warehouse(self):
		warehouse = frappe.db.get_value("Warehouse", {"company": self.company, "is_group": 0}, "name")
		if warehouse:
			return warehouse
		doc = frappe.get_doc(
			{
				"doctype": "Warehouse",
				"warehouse_name": "Catalog Warehouse",
				"company": self.company,
			}
		).insert()
		return doc.name

	def get_price_list(self, name):
		if frappe.db.exists("Price List", name):
			return name
		currency = frappe.db.get_value("Company", self.company, "default_currency") or "USD"
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": name,
				"selling": 1,
				"enabled": 1,
				"currency": currency,
			}
		).insert()
		return name

	def make_catalog_item(self):
		item_code = frappe.generate_hash(length=10)
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": item_code,
				"item_name": item_code,
				"item_group": self.get_item_group(),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert()

	def get_item_group(self):
		return frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Products"

	def make_item_content(self, item_code, languages=None):
		file_doc = self.make_item_attachment(item_code, f"{item_code}.jpg", image=True)
		content = frappe.get_doc({"doctype": "Item Content", "item": item_code})
		for language in languages or ["en", "ru", "ro"]:
			content.append(
				"translations",
				{
					"language": language,
					"item_name": f"Name {language}",
					"description": f"<p>Description {language}</p>",
				},
			)
		content.append("images", {"image": file_doc.file_url, "is_cover": 1})
		content.insert()
		return content

	def make_item_attachment(self, item_code, file_name, image=False):
		content = "not-an-image"
		if image:
			buffer = BytesIO()
			Image.new("RGB", (8, 8), "red").save(buffer, format="JPEG")
			content = buffer.getvalue()

		return frappe.get_doc(
			{
				"doctype": "File",
				"file_name": file_name,
				"attached_to_doctype": "Item",
				"attached_to_name": item_code,
				"is_private": 0,
				"content": content,
			}
		).insert()

	def make_channel(self, languages, description_format="HTML"):
		channel = frappe.get_doc(
			{
				"doctype": "Sales Channel",
				"channel_name": frappe.generate_hash(length=8),
				"company": self.company,
				"selling_price_list": self.selling_price_list,
				"recommended_price_list": self.recommended_price_list,
				"description_format": description_format,
				"stock_warehouses": [{"warehouse": self.warehouse}],
			}
		)
		for language in languages:
			channel.append("languages", {"language": language, "disabled": 0})
		channel.insert()
		return channel

	def make_channel_item(self, sales_channel, item_code):
		return frappe.get_doc(
			{
				"doctype": "Sales Channel Item",
				"sales_channel": sales_channel,
				"item_code": item_code,
			}
		).insert()

	def make_price(self, item_code, price_list, rate):
		frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": item_code,
				"price_list": price_list,
				"price_list_rate": rate,
				"selling": 1,
			}
		).insert()
