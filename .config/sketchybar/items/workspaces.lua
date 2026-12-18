local colors = require("colors")
local settings = require("settings")
local app_icons = require("helpers.app_icons")

local query_workspaces =
	"aerospace list-workspaces --all --format '%{workspace}%{monitor-appkit-nsscreen-screens-id}%{monitor-id}' --json"

-- Root is used to handle event subscriptions
local root = sbar.add("item", {
	drawing = false,
})
sbar.add("event", "aerospace_windows_change")
local workspaces = {}

local windows_request_id = 0

local function withWindows(f)
	windows_request_id = windows_request_id + 1
	local request_id = windows_request_id
	local open_windows = {}
	-- list-windows is sorted alphabetically by app name; workspace_order.py
	-- returns windows in the AeroSpace workspace-tree (DFS) order instead.
	local get_windows = "[ -x /opt/homebrew/bin/python3 ] && /opt/homebrew/bin/python3 helpers/workspace_order.py || python3 helpers/workspace_order.py"
	-- appkit screen id doesn't match sketchybar screen id ... using screen id works at work ..
	local query_visible_workspaces =
		"aerospace list-workspaces --visible --monitor all --format '%{workspace}%{monitor-appkit-nsscreen-screens-id}%{monitor-id}' --json"
	local get_focus_workspaces = "aerospace list-workspaces --focused"
	sbar.exec(get_windows, function(workspace_and_windows)
		if request_id ~= windows_request_id then
			return
		end
		for _, entry in ipairs(workspace_and_windows) do
			local workspace_index = entry.workspace
			local app = entry["app-name"]
			if open_windows[workspace_index] == nil then
				open_windows[workspace_index] = {}
			end
			table.insert(open_windows[workspace_index], app)
		end
		sbar.exec(get_focus_workspaces, function(focused_workspaces)
			sbar.exec(query_visible_workspaces, function(visible_workspaces)
				if request_id ~= windows_request_id then
					return
				end
				local args = {
					open_windows = open_windows,
					focused_workspaces = focused_workspaces,
					visible_workspaces = visible_workspaces,
				}
				f(args)
			end)
		end)
	end)
end

-- AppKit NSScreen IDs: 1=MacBook, 2=T27h-30(1) left, 3=T27h-30(2) middle
-- Map to sketchybar display order (left=1, middle=2, MacBook=3)
local function swapMonitorId(monitor_id)
	if monitor_id == 2 then
		return 1 -- left external
	elseif monitor_id == 3 then
		return 2 -- middle external
	elseif monitor_id == 1 then
		return 3 -- built-in MacBook
	end
end

-- Sketchybar display arrangement-ids don't follow physical position and get
-- reshuffled whenever macOS re-enumerates displays, so a static table keeps
-- going stale. AeroSpace numbers monitors left-to-right, and display_order.js
-- lists sketchybar's arrangement-ids in that same order, so each workspace's
-- AeroSpace monitor maps straight onto its sketchybar display. AeroSpace already
-- applies workspace-to-monitor-force-assignment (including the laptop-only
-- fallback), so this simply follows .aerospace.toml.
local workspace_display = {}

local function refreshDisplays(callback)
	sbar.exec("osascript -l JavaScript helpers/display_order.js", function(display_order)
		sbar.exec("aerospace list-workspaces --all --format '%{workspace}%{monitor-id}' --json", function(entries)
			for _, entry in ipairs(entries) do
				workspace_display[entry.workspace] = display_order[entry["monitor-id"]] or 1
			end
			if callback then
				callback()
			end
		end)
	end)
end

local function displayFor(workspace_index)
	return workspace_display[workspace_index]
end

local function updateWindow(workspace_index, args)
	local open_windows = args.open_windows[workspace_index]
	local focused_workspaces = args.focused_workspaces
	local visible_workspaces = args.visible_workspaces

	if open_windows == nil then
		open_windows = {}
	end

	local icon_line = ""
	local no_app = true
	for i, open_window in ipairs(open_windows) do
		no_app = false
		local app = open_window
		local lookup = app_icons[app]
		local icon = ((lookup == nil) and app_icons["Default"] or lookup)
		icon_line = icon_line .. " " .. icon
	end

	sbar.animate("tanh", 10, function()
		for i, visible_workspace in ipairs(visible_workspaces) do
			if no_app and workspace_index == visible_workspace["workspace"] then
				icon_line = " —"
				workspaces[workspace_index]:set({
					drawing = true,
					label = { string = icon_line },
					display = displayFor(workspace_index),
				})
				return
			end
		end
		if no_app and workspace_index ~= focused_workspaces then
			workspaces[workspace_index]:set({
				drawing = false,
			})
			return
		end
		if no_app and workspace_index == focused_workspaces then
			icon_line = " —"
			workspaces[workspace_index]:set({
				drawing = true,
				label = {
					string = icon_line,
				},
			})
		end

		workspaces[workspace_index]:set({
			drawing = true,
			label = {
				string = icon_line,
			},
		})
	end)
end

local function updateWindows()
	withWindows(function(args)
		for workspace_index, _ in pairs(workspaces) do
			updateWindow(workspace_index, args)
		end
	end)
end

local function updateWorkspaceMonitor()
	for workspace_index, _ in pairs(workspaces) do
		local display = displayFor(workspace_index)
		if display then
			workspaces[workspace_index]:set({ display = display })
		end
	end
end

sbar.exec(query_workspaces, function(workspaces_and_monitors)
	for _, entry in ipairs(workspaces_and_monitors) do
		local workspace_index = entry.workspace

		local workspace = sbar.add("item", {
			background = {
				color = colors.bg1,
				drawing = true,
			},
			click_script = "aerospace workspace " .. workspace_index,
			drawing = false, -- Hide all items at first
			icon = {
				color = colors.with_alpha(colors.white, 0.3),
				drawing = true,
				font = {
					family = settings.font.numbers,
				},
				highlight_color = colors.white,
				padding_left = 5,
				padding_right = 4,
				string = workspace_index,
			},
			label = {
				color = colors.with_alpha(colors.white, 0.3),
				drawing = true,
				font = "sketchybar-app-font:Regular:16.0",
				highlight_color = colors.white,
				padding_left = 2,
				padding_right = 12,
				y_offset = -1,
			},
		})

		workspaces[workspace_index] = workspace

		workspace:subscribe("aerospace_workspace_change", function(env)
			local focused_workspace = env.FOCUSED_WORKSPACE
			local is_focused = focused_workspace == workspace_index

			sbar.animate("tanh", 10, function()
				workspace:set({
					icon = {
						highlight = is_focused,
					},
					label = {
						highlight = is_focused,
					},
					blur_radius = 30,
				})
			end)
		end)
	end

	-- Initial setup. The display mapping has to land before the first placement.
	refreshDisplays(function()
		updateWindows()
		updateWorkspaceMonitor()
	end)

	-- Subscribe to window creation/destruction events
	root:subscribe("aerospace_workspace_change", function()
		updateWindows()
	end)

	root:subscribe("aerospace_windows_change", function()
		updateWindows()
	end)

	-- Subscribe to front app changes too
	root:subscribe("front_app_switched", function()
		updateWindows()
	end)

	root:subscribe("display_change", function()
		refreshDisplays(function()
			updateWorkspaceMonitor()
			updateWindows()
		end)
	end)

	sbar.exec("aerospace list-workspaces --focused", function(focused_workspace)
		local focused_workspace = focused_workspace:match("^%s*(.-)%s*$")
		if not workspaces[focused_workspace] then
			return -- items not created yet (startup race); workspace_change event will catch up
		end
		workspaces[focused_workspace]:set({
			icon = {
				highlight = true,
			},
			label = {
				highlight = true,
			},
		})
	end)
end)
