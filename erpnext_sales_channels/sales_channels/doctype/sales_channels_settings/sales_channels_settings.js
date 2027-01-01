frappe.ui.form.on("Sales Channels Settings", {
	refresh(frm) {
		frm.set_df_property(
			"authorize_shared_drive",
			"label",
			frm.doc.shared_drive_refresh_token
				? __("Reauthorize Google Drive Access")
				: __("Authorize Google Drive Access")
		);
	},

	async authorize_shared_drive(frm) {
		// Google returns to this page, so unsaved changes would be lost.
		if (frm.is_dirty()) {
			await frm.save();
			if (frm.is_dirty()) {
				return;
			}
		}
		const result = await frappe.xcall(
			"erpnext_sales_channels.sales_channels.export.connectors.google_drive.authorize_shared_drive"
		);
		if (result && result.url) {
			window.location.href = result.url;
		}
	},

	before_save(frm) {
		if (frm._language_deletion_confirmed) {
			frm._language_deletion_confirmed = false;
			return;
		}

		return frappe
			.call({
				method: "erpnext_sales_channels.sales_channels.languages.check_removed_languages",
				args: {
					languages: (frm.doc.languages || []).map((row) => ({ language: row.language })),
				},
			})
			.then((r) => {
				const blocked = (r.message && r.message.blocked) || [];
				if (!blocked.length) {
					frm.doc.confirm_language_deletion = 0;
					return;
				}

				const details = blocked
					.map((row) => `${row.language}: ${(row.reasons || []).join(", ")}`)
					.join("<br>");

				return new Promise((resolve, reject) => {
					frappe.confirm(
						__(
							"These languages will be removed and their saved content will be deleted:<br>{0}",
							[details]
						),
						() => {
							frm.doc.confirm_language_deletion = 1;
							frm._language_deletion_confirmed = true;
							resolve();
						},
						() => reject()
					);
				});
			});
	},
});
