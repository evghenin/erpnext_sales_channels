frappe.ui.form.on("Sales Channel Export", {
	refresh(frm) {
		if (frm.doc.export_method === "Google Drive" && !frm.is_new()) {
			frappe.db.get_value("Google Settings", "Google Settings", "enable").then((value) => {
				const enabled = value && value.message && value.message.enable;
				if (!enabled) {
					frm.dashboard.set_headline(
						__("To use Google Drive, enable {0}.", [
							`<a href="/app/google-settings">${__("Google Settings")}</a>`,
						])
					);
				}
			});
		}

		if (frm.fields_dict.last_error) {
			frm.fields_dict.last_error.$wrapper
				.find(".like-disabled-input")
				.css("white-space", "pre-wrap");
		}

		if (!frm.is_new()) {
			frm.add_custom_button(__("Export Now"), () => {
				frappe.call({
					method: "erpnext_sales_channels.sales_channels.export.runner.export_now",
					args: { sales_channel_export: frm.doc.name },
					freeze: true,
					callback(r) {
						frm.reload_doc();
						show_export_result(r.message);
					},
				});
			});
		}
	},

	authorize_google_drive_access(frm) {
		frappe.call({
			method: "erpnext_sales_channels.sales_channels.export.connectors.google_drive.authorize_access",
			args: {
				sales_channel_export: frm.doc.name,
				reauthorize: frm.doc.refresh_token ? 1 : 0,
			},
			callback(r) {
				if (r.message && r.message.url) {
					window.open(r.message.url);
				}
			},
		});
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
