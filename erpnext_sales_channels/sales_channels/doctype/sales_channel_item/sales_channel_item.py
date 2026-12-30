# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

import frappe
from erpnext.stock.doctype.item.item import get_uom_conv_factor
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from erpnext_sales_channels.sales_channels.item_image import set_item_image


class SalesChannelItem(Document):
	def autoname(self):
		if not self.sales_channel or not self.item_code:
			frappe.throw(_("Sales Channel and Item Code are required."))
		self.name = f"{self.sales_channel}-{self.item_code}"

	def validate(self):
		self.set_index_key()
		self.set_sales_channel_name()
		set_item_image(self, "item_code")
		self.validate_channel()
		self.validate_barcode()
		self.set_weight_per_unit()
		self.validate_content()

	def set_index_key(self):
		if self.sales_channel and self.item_code:
			self.index_key = f"{self.sales_channel}::{self.item_code}"

	def set_sales_channel_name(self):
		if not self.sales_channel:
			self.sales_channel_name = None
			return

		self.sales_channel_name = frappe.db.get_value("Sales Channel", self.sales_channel, "channel_name")

	def validate_channel(self):
		if not self.sales_channel:
			return

		if self.is_new() and frappe.db.get_value("Sales Channel", self.sales_channel, "disabled"):
			frappe.throw(_("Sales Channel {0} is disabled.").format(frappe.bold(self.sales_channel)))

	def validate_barcode(self):
		barcodes = get_item_barcodes(self.item_code)
		if self.barcode and self.barcode not in barcodes:
			frappe.throw(
				_("Barcode {0} does not belong to Item {1}.").format(
					frappe.bold(self.barcode),
					frappe.bold(self.item_code),
				)
			)

		if self.requires_barcode and not self.barcode:
			frappe.throw(
				_("Barcode is required for Sales Channel {0}.").format(frappe.bold(self.sales_channel))
			)

	def set_weight_per_unit(self):
		if not self.item_code or not self.sales_channel:
			self.weight_uom = None
			self.weight_per_unit = 0
			return

		item_weight, item_weight_uom = frappe.db.get_value(
			"Item", self.item_code, ["weight_per_unit", "weight_uom"]
		) or (0, None)
		channel_uom = frappe.db.get_value("Sales Channel", self.sales_channel, "weight_uom")
		self.weight_uom = channel_uom
		item_weight = flt(item_weight)

		if not item_weight_uom or not channel_uom or not item_weight:
			self.weight_per_unit = 0
			return

		if item_weight_uom == channel_uom:
			self.weight_per_unit = item_weight
			return

		conversion = flt(get_uom_conv_factor(item_weight_uom, channel_uom))
		self.weight_per_unit = flt(item_weight * conversion, 6) if conversion else 0

	def validate_content(self):
		from erpnext_sales_channels.sales_channels.content import validate_item_images
		from erpnext_sales_channels.sales_channels.languages import get_channel_languages, merge_language_rows

		if self.is_new() and not self.get("content_translations"):
			self.use_default_images = 1

		merge_language_rows(
			self,
			"content_translations",
			get_channel_languages(self.sales_channel),
			[
				"use_default_item_name",
				"item_name",
				"use_default_description",
				"description",
			],
		)

		for row in self.content_translations:
			if row.use_default_item_name is None:
				row.use_default_item_name = 1
			if row.use_default_description is None:
				row.use_default_description = 1
			if row.use_default_item_name:
				row.item_name = None
			if row.use_default_description:
				row.description = None

		from erpnext_sales_channels.sales_channels.content import clean_translation_descriptions

		clean_translation_descriptions(self.content_translations)

		if self.use_default_images:
			self.content_images = []
		else:
			validate_item_images(self.item_code, self.content_images)

	@property
	def selling_rate(self):
		return get_channel_item_rate(self, "selling_price_list")

	@property
	def recommended_rate(self):
		return get_channel_item_rate(self, "recommended_price_list")


def get_channel_item_rate(doc, price_list_field):
	if not doc.item_code or not doc.sales_channel:
		return 0

	price_list = frappe.db.get_value("Sales Channel", doc.sales_channel, price_list_field)
	if not price_list:
		return 0

	today = getdate()
	prices = frappe.get_all(
		"Item Price",
		filters={
			"item_code": doc.item_code,
			"price_list": price_list,
			"selling": 1,
		},
		fields=["price_list_rate", "valid_from", "valid_upto"],
		order_by="valid_from desc, modified desc",
		limit=20,
	)
	for row in prices:
		valid_from_ok = not row.valid_from or getdate(row.valid_from) <= today
		valid_upto_ok = not row.valid_upto or getdate(row.valid_upto) >= today
		if valid_from_ok and valid_upto_ok:
			return flt(row.price_list_rate)

	return 0


def get_item_barcodes(item_code):
	if not item_code:
		return []

	return frappe.get_all(
		"Item Barcode",
		filters={"parent": item_code},
		pluck="barcode",
		order_by="idx asc",
	)
