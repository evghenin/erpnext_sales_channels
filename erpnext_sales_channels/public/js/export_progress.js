frappe.provide("erpnext_sales_channels");

(() => {
	const METHODS = "erpnext_sales_channels.sales_channels.export.runner.";
	const EVENT = "sales_channel_export_progress";
	// Updates come through frappe.realtime. If it is silent, ask the server.
	const CHECK_AFTER = 5000;
	// Exports followed on this page, so a second click shows the same progress again.
	const active = {};

	erpnext_sales_channels.run_export = function (export_name, on_finish) {
		if (active[export_name]) {
			active[export_name].reopen();
			return;
		}

		frappe.call({
			method: METHODS + "export_now",
			args: { sales_channel_export: export_name },
			freeze: true,
			callback(r) {
				if (r.message && !active[export_name]) {
					follow_export(export_name, r.message, on_finish);
				}
			},
		});
	};

	function follow_export(export_name, state, on_finish) {
		const run_id = state.run_id;
		let finished = false;
		let closed = false;
		let timer = null;

		active[export_name] = {
			reopen() {
				closed = false;
				show();
			},
		};
		frappe.realtime.on(EVENT, on_event);
		update(state);

		function on_event(data) {
			if (data.run_id === run_id) {
				update(data);
			}
		}

		function update(new_state) {
			if (finished) {
				return;
			}
			clearTimeout(timer);
			if (new_state.finished) {
				finish(new_state.result || {});
				return;
			}
			state = new_state;
			show();
			timer = setTimeout(check, CHECK_AFTER);
		}

		function show() {
			// frappe.show_progress opens a new dialog if the user has closed the previous one.
			if (closed) {
				return;
			}
			const percent = Math.floor(get_percent(state));
			const waiting = state.stage === "queued";
			const dialog = frappe.show_progress(
				__("Catalog Export"),
				percent,
				100,
				waiting
					? __("Waiting for a free background worker...")
					: __("Completed: {0}%", [percent])
			);
			render_counters(dialog, waiting ? [] : get_counters(state));
			dialog.onhide = () => {
				if (!finished && !closed) {
					closed = true;
					frappe.show_alert({
						message: __("The export continues in the background. The result will appear here."),
						indicator: "blue",
					});
				}
			};
		}

		function check() {
			// Not frappe.call: a short connection failure must not open error messages.
			const query = new URLSearchParams({ sales_channel_export: export_name, run_id });
			fetch(`/api/method/${METHODS}get_export_progress?${query}`, {
				headers: { Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token },
			})
				.then((response) => (response.ok ? response.json() : Promise.reject()))
				.then(
					(data) => update(data.message),
					() => {
						timer = setTimeout(check, CHECK_AFTER);
					}
				);
		}

		function finish(result) {
			finished = true;
			delete active[export_name];
			frappe.realtime.off(EVENT, on_event);
			if (!closed) {
				frappe.hide_progress();
			}
			show_result(result);
			on_finish && on_finish();
		}
	}

	function show_result(result) {
		const failed = result.last_run_status === "Failed";
		const blocks = (result.details || "").split("\n\n").filter(Boolean);
		if (!failed) {
			blocks.unshift(
				__("Exported Items: {0}. Skipped Items: {1}.", [
					result.last_exported_count || 0,
					result.last_skipped_count || 0,
				])
			);
		}
		frappe.msgprint({
			title: failed ? __("Export Failed") : __("Export Completed"),
			indicator: failed ? "red" : result.details ? "orange" : "green",
			message: `<div class="export-result">${blocks.map(block_html).join("")}</div>`,
		});
	}

	// The server sends plain text: blocks divided by an empty line, list items marked with a bullet.
	function block_html(block) {
		const lines = block.split("\n");
		const text = lines.filter((line) => !line.startsWith("• "));
		const items = lines.filter((line) => line.startsWith("• ")).map((line) => line.slice(2));
		const escape = frappe.utils.escape_html;
		return `<div>
			${items.length ? `<p>${text.map(escape).join("<br>")}</p>` : text.map(escape).join("<br>")}
			${items.length ? list_html(items) : ""}
		</div>`;
	}

	function list_html(items, css_class = "") {
		const rows = items.map((item) => `<li>${frappe.utils.escape_html(item)}</li>`).join("");
		return `<ul class="${css_class}">${rows}</ul>`;
	}

	function render_counters(dialog, counters) {
		dialog.progress.addClass("export-progress").find(".export-progress-list").remove();
		if (counters.length) {
			dialog.progress.append(list_html(counters, "export-progress-list"));
		}
	}

	function get_counters(state) {
		const counters = [
			__("Items processed: {0} of {1}", [state.items_processed || 0, state.items_total || 0]),
			__("Data files exported: {0} of {1}", [
				state.data_files_exported || 0,
				state.data_files_total || 1,
			]),
		];
		if (state.images_total) {
			counters.push(
				__("Image files exported: {0} of {1}", [state.images_exported, state.images_total])
			);
		}
		return counters;
	}

	// Uploading photos takes most of the time, so it gets most of the bar.
	function get_percent(state) {
		if (state.stage === "sent") {
			return 100;
		}
		if (state.stage === "sending") {
			return 95;
		}
		if (state.images_total) {
			return 20 + (75 * state.images_exported) / state.images_total;
		}
		return state.items_total ? (20 * state.items_processed) / state.items_total : 0;
	}
})();
