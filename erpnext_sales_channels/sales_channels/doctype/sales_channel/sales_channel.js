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
									show_export_result(r.message);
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

function show_export_result(result) {
	if (!result) {
		return;
	}

	const exported = result.last_exported_count || 0;
	const skipped = result.last_skipped_count || 0;
	const failed = result.last_run_status === "Failed";
	const lines = [__("Exported Items: {0}. Skipped Items: {1}.", [exported, skipped])];
	const detail = result.skip_summary || (failed ? result.last_error : "");
	if (detail) {
		lines.push("");
		lines.push(...String(detail).split("\n"));
	}

	frappe.msgprint({
		title: failed ? __("Export Failed") : __("Export Completed"),
		indicator: failed ? "red" : skipped ? "orange" : "green",
		message: lines.map((line) => frappe.utils.escape_html(line)).join("<br>"),
	});
}
