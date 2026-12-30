frappe.listview_settings["Sales Channel Export"] = {
	add_fields: ["last_run_status"],
	formatters: {
		last_run_status(value) {
			if (!value) {
				return "";
			}

			const colors = {
				Success: "green",
				Failed: "red",
			};
			const color = colors[value] || "gray";
			return `<span class="indicator-pill no-indicator-dot ${color}">${frappe.utils.escape_html(__(value))}</span>`;
		},
	},
};
