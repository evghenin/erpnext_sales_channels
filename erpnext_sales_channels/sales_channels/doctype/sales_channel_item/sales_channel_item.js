frappe.ui.form.on("Sales Channel Item", {
	refresh(frm) {
		set_barcode_options(frm);
		set_channel_item_weight(frm, true);
		set_channel_prices(frm);
		erpnext_sales_channels.content_tabs.set_item_image_options(frm, "content_images", frm.doc.item_code);
		erpnext_sales_channels.content_tabs.render_channel_item(frm);
	},

	item_code(frm) {
		frm.set_value("barcode", "");

		set_index_key(frm);
		set_barcode_options(frm);
		set_channel_item_weight(frm);
		set_channel_prices(frm);
		erpnext_sales_channels.content_tabs.set_item_image_options(frm, "content_images", frm.doc.item_code);
	},

	sales_channel(frm) {
		set_index_key(frm);
		set_channel_item_weight(frm);
		set_channel_prices(frm);
		erpnext_sales_channels.content_tabs.render_channel_item(frm);
	},

	validate(frm) {
		set_index_key(frm);

		if (!frm.doc.index_key) {
			frappe.throw(__("Sales Channel and Item Code are required."));
		}

		if (frm._content_tab_sync) {
			frm._content_tab_sync();
		}
	},

	async use_default_images(frm) {
		if (frm.doc.use_default_images) {
			frm.clear_table("content_images");
			frm.refresh_field("content_images");
			return;
		}

		if ((frm.doc.content_images || []).length) {
			return;
		}

		const defaults = frm._default_content || (await get_default_images(frm.doc.item_code));
		(defaults.images || []).forEach((row) => {
			frm.add_child("content_images", {
				image: row.image,
				is_cover: row.is_cover ? 1 : 0,
			});
		});
		frm.refresh_field("content_images");
		erpnext_sales_channels.content_tabs.set_item_image_options(frm, "content_images", frm.doc.item_code);
	},

	content_images_add(frm) {
		const rows = frm.doc.content_images || [];
		if (rows.length === 1) {
			rows[0].is_cover = 1;
			frm.refresh_field("content_images");
		}
	},
});

frappe.ui.form.on("Sales Channel Item Image", {
	is_cover(frm, cdt, cdn) {
		erpnext_sales_channels.content_tabs.keep_single_cover(frm, "content_images", cdn);
	},
});

async function get_default_images(item_code) {
	if (!item_code || !(await frappe.db.exists("Item Content", item_code))) {
		return { images: [] };
	}

	const doc = await frappe.db.get_doc("Item Content", item_code);
	return { images: doc.images || [] };
}

function set_index_key(frm) {
	if (frm.doc.sales_channel && frm.doc.item_code) {
		frm.doc.index_key = `${frm.doc.sales_channel}::${frm.doc.item_code}`;
	} else {
		frm.doc.index_key = "";
	}

	frm.refresh_field("index_key");
}

function set_barcode_options(frm) {
	if (!frm.doc.item_code) {
		frm.set_df_property("barcode", "options", [""]);
		frm.refresh_field("barcode");
		return;
	}

	frappe.db.get_doc("Item", frm.doc.item_code).then((item) => {
		const options = [""];

		(item.barcodes || []).forEach((row) => {
			if (row.barcode) {
				options.push(row.barcode);
			}
		});

		frm.set_df_property("barcode", "options", options);
		frm.refresh_field("barcode");

		if (frm.doc.barcode && !options.includes(frm.doc.barcode)) {
			frm.set_value("barcode", "");
		}
	});
}

async function set_channel_item_weight(frm, silent = false) {
	if (!frm.doc.item_code || !frm.doc.sales_channel) {
		await set_computed_value(frm, "weight_uom", "", silent);
		await set_computed_value(frm, "weight_per_unit", 0, silent);
		return;
	}

	const item_res = await frappe.db.get_value("Item", frm.doc.item_code, [
		"weight_uom",
		"weight_per_unit",
	]);
	const channel_res = await frappe.db.get_value("Sales Channel", frm.doc.sales_channel, ["weight_uom"]);

	const item = item_res.message || {};
	const channel = channel_res.message || {};
	const src_uom = item.weight_uom;
	const src_weight = flt(item.weight_per_unit);
	const dst_uom = channel.weight_uom;

	await set_computed_value(frm, "weight_uom", dst_uom || "", silent);

	if (!src_uom || !dst_uom || !src_weight) {
		await set_computed_value(frm, "weight_per_unit", 0, silent);
		return;
	}

	if (src_uom === dst_uom) {
		await set_computed_value(frm, "weight_per_unit", src_weight, silent);
		return;
	}

	frappe.call({
		method: "erpnext.stock.doctype.item.item.get_uom_conv_factor",
		args: {
			uom: src_uom,
			stock_uom: dst_uom,
		},
		callback: async function (r) {
			const conversion_factor = flt(r.message);

			if (!conversion_factor) {
				frappe.msgprint({
					title: __("UOM Conversion Missing"),
					message: __("No UOM Conversion Factor found from {0} to {1}", [src_uom, dst_uom]),
					indicator: "orange",
				});
				await set_computed_value(frm, "weight_per_unit", 0, silent);
				return;
			}

			await set_computed_value(frm, "weight_per_unit", flt(src_weight * conversion_factor, 6), silent);
		},
	});
}

function set_computed_value(frm, fieldname, value, silent) {
	if (same_computed_value(frm.doc[fieldname], value)) {
		return Promise.resolve();
	}

	return frm.set_value(fieldname, value, false, !!silent);
}

function same_computed_value(current, value) {
	if ((current == null || current === "") && (value == null || value === "")) {
		return true;
	}

	if (typeof value === "number" || typeof current === "number") {
		return flt(current) === flt(value);
	}

	return current === value;
}

async function set_channel_prices(frm) {
	remove_price_action_buttons(frm);

	if (!frm.doc.sales_channel || !frm.doc.item_code) {
		clear_price_fields(frm);
		return;
	}

	const channel_res = await frappe.db.get_value("Sales Channel", frm.doc.sales_channel, [
		"selling_price_list",
		"recommended_price_list",
	]);
	const channel = channel_res.message || {};
	const selling_price_list = channel.selling_price_list;
	const recommended_price_list = channel.recommended_price_list;
	const [selling_rate, recommended_rate] = await Promise.all([
		get_item_price(frm.doc.item_code, selling_price_list),
		get_item_price(frm.doc.item_code, recommended_price_list),
	]);

	frm._sales_channel_price_data = {
		selling: {
			price_list: selling_price_list,
			price: selling_rate,
		},
		recommended: {
			price_list: recommended_price_list,
			price: recommended_rate,
		},
	};

	set_currency_field_display_only(frm, "selling_rate", selling_rate);
	set_currency_field_display_only(frm, "recommended_rate", recommended_rate);
	add_price_action_buttons(frm);
}

async function get_item_price(item_code, price_list) {
	if (!item_code || !price_list) {
		return null;
	}

	const today = frappe.datetime.get_today();
	const prices = await frappe.db.get_list("Item Price", {
		filters: {
			item_code: item_code,
			price_list: price_list,
			selling: 1,
		},
		fields: ["name", "price_list_rate", "currency", "uom", "valid_from", "valid_upto", "modified"],
		order_by: "valid_from desc, modified desc",
		limit: 20,
	});
	const valid_prices = prices.filter((row) => {
		const valid_from_ok = !row.valid_from || row.valid_from <= today;
		const valid_upto_ok = !row.valid_upto || row.valid_upto >= today;
		return valid_from_ok && valid_upto_ok;
	});

	if (valid_prices.length) {
		return valid_prices[0];
	}

	const price_list_res = await frappe.db.get_value("Price List", price_list, "currency");
	const price_list_doc = price_list_res.message || {};

	return {
		name: null,
		price_list_rate: 0,
		currency: price_list_doc.currency || "",
		uom: null,
	};
}

function set_currency_field_display_only(frm, fieldname, price_data) {
	const field = frm.fields_dict[fieldname];
	if (!field) {
		return;
	}

	field.df.options = price_data ? price_data.currency : "";
	field.refresh();
	field.set_input(price_data ? flt(price_data.price_list_rate) : 0);
}

function clear_price_fields(frm) {
	frm._sales_channel_price_data = null;

	["selling_rate", "recommended_rate"].forEach((fieldname) => {
		const field = frm.fields_dict[fieldname];
		if (!field) {
			return;
		}

		field.df.options = "";
		field.refresh();
		field.set_input(0);
	});
}

function add_price_action_buttons(frm) {
	if (!frm.doc.item_code || !frm.doc.sales_channel) {
		return;
	}

	const price_data = frm._sales_channel_price_data || {};
	const selling = price_data.selling || {};
	const recommended = price_data.recommended || {};

	if (selling.price_list) {
		const selling_label = has_existing_item_price(selling)
			? __("Edit Selling Price")
			: __("Add Selling Price");

		frm.add_custom_button(selling_label, () => open_item_price(frm, "selling"), __("Actions"));
	}

	if (recommended.price_list) {
		const recommended_label = has_existing_item_price(recommended)
			? __("Edit Recommended Price")
			: __("Add Recommended Price");

		frm.add_custom_button(
			recommended_label,
			() => open_item_price(frm, "recommended"),
			__("Actions")
		);
	}
}

function remove_price_action_buttons(frm) {
	if (!frm.remove_custom_button) {
		return;
	}

	[
		__("Add Selling Price"),
		__("Edit Selling Price"),
		__("Add Recommended Price"),
		__("Edit Recommended Price"),
	].forEach((label) => {
		frm.remove_custom_button(label, __("Actions"));
	});
}

function has_existing_item_price(price_context) {
	return !!(price_context && price_context.price && price_context.price.name);
}

async function open_item_price(frm, price_type) {
	if (!frm.doc.item_code || !frm.doc.sales_channel) {
		frappe.msgprint(__("Please select Sales Channel and Item Code first."));
		return;
	}

	const price_data = frm._sales_channel_price_data || {};
	const price_list = price_data[price_type] && price_data[price_type].price_list;

	if (!price_list) {
		frappe.msgprint(__("Price List is not set in Sales Channel."));
		return;
	}

	const price = await get_item_price(frm.doc.item_code, price_list);

	if (price && price.name) {
		frappe.set_route("Form", "Item Price", price.name);
		return;
	}

	const price_list_res = await frappe.db.get_value("Price List", price_list, "currency");
	const price_list_doc = price_list_res.message || {};
	const item_res = await frappe.db.get_value("Item", frm.doc.item_code, ["item_name", "stock_uom"]);
	const item = item_res.message || {};

	frappe.new_doc("Item Price", {
		item_code: frm.doc.item_code,
		item_name: item.item_name || "",
		price_list: price_list,
		price_list_rate: 0,
		currency: price_list_doc.currency || "",
		uom: item.stock_uom || "",
		selling: 1,
		buying: 0,
	});
}
