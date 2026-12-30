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

		if (!frm.is_new()) {
			frm.add_custom_button(__("Export Now"), () => {
				frappe.call({
					method: "erpnext_sales_channels.sales_channels.export.runner.export_now",
					args: { sales_channel_export: frm.doc.name },
					freeze: true,
					callback(r) {
						frm.reload_doc();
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
