frappe.ui.form.on("Sales Channel", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		frm.clear_custom_buttons();
		frappe.db
			.get_list("Sales Channel Export", {
				filters: { sales_channel: frm.doc.name, disabled: 0 },
				fields: ["name", "export_method", "export_format"],
			})
			.then((exports) => {
				(exports || []).forEach((row) => {
					frm.add_custom_button(
						__("Export Now: {0} {1}", [
							__(row.export_method, null, "Sales Channel Export"),
							__(row.export_format, null, "Sales Channel Export"),
						]),
						() => erpnext_sales_channels.run_export(row.name),
						__("Actions")
					);
				});
			});
	},

	setup(frm) {
		frm.set_query("selling_price_list", () => ({
			filters: { selling: 1, enabled: 1 },
		}));
		frm.set_query("recommended_price_list", () => ({
			filters: { selling: 1, enabled: 1 },
		}));
		frm.set_query("cost_center", () => ({
			filters: {
				company: frm.doc.company || "",
				is_group: 0,
			},
		}));
		frm.set_query("warehouse", "stock_warehouses", () => ({
			filters: {
				company: frm.doc.company || "",
				is_group: 0,
			},
		}));
		frm.set_query("language", "languages", () => ({
			query: "erpnext_sales_channels.sales_channels.languages.channel_language_query",
		}));
	},
});
