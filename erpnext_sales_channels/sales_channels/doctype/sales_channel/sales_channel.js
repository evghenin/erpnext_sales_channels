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
						__("Export Now: {0} {1}", [row.export_method, row.export_format]),
						() => {
							frappe.call({
								method: "erpnext_sales_channels.sales_channels.export.runner.export_now",
								args: { sales_channel_export: row.name },
								freeze: true,
								callback(r) {
									if (r.message) {
										frappe.msgprint(
											__("Exported Items: {0}. Skipped Items: {1}. {2}", [
												r.message.last_exported_count,
												r.message.last_skipped_count,
												r.message.last_error || "",
											])
										);
									}
								},
							});
						},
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
