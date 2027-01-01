frappe.ui.form.on("Sales Channel Export", {
	refresh(frm) {
		set_translated_title(frm);
		set_email_images_options(frm);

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
				const name = frm.doc.name;
				erpnext_sales_channels.run_export(name, () => {
					// The user may have opened another export or started editing meanwhile.
					if (frm.doc.name === name && !frm.is_dirty()) {
						frm.reload_doc();
					}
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

// Frappe translates the form title without a context, so "Email" gets the site-wide translation.
// Set the title again with the translation used in this form.
function set_translated_title(frm) {
	if (frm.is_new() || !frm.doc.export_method) {
		return;
	}
	const title = __(frm.doc.export_method, null, frm.doctype);
	frm.page.set_title(title, null, true, `${title} - ${frm.docname}`);
}

// Offer the shared Google Drive folder only when it is set up. Keep it if it is already selected.
function set_email_images_options(frm) {
	const erpnext_link = "ERPNext File Link";
	const shared_drive = "Shared Google Drive Folder";
	frappe
		.xcall("erpnext_sales_channels.sales_channels.export.images.is_shared_drive_configured")
		.then((configured) => {
			const show_drive = configured || frm.doc.email_images === shared_drive;
			frm.set_df_property(
				"email_images",
				"options",
				show_drive ? [erpnext_link, shared_drive] : [erpnext_link]
			);
			frm.set_df_property(
				"email_images",
				"description",
				configured
					? __("What the image links in the catalog point to.")
					: __(
							"To use the shared Google Drive folder, set the folder and authorize access in {0}.",
							[
								`<a href="/app/sales-channels-settings">${__("Sales Channels Settings")}</a>`,
							]
					  )
			);
		});
}
