-- App name (as AeroSpace reports it) -> sketchybar-app-font ligature.
-- helpers/icon_map.lua is the font's own map, copied as-is from the same release as
-- ~/Library/Fonts/sketchybar-app-font.ttf (v3.0.45, see scripts/brew.sh). Update the two
-- together: ligature names change between releases (Comet's :comet: became :comet_browser:).
-- Below are apps on this Mac the font has no icon for, mapped to the closest icon it has.
local icons = require("helpers.icon_map")

local extra = {
	["AgentSpaces Desktop"] = ":terminal:",
	["Amazon Quick"] = ":messages:",
	["AmazonConnections"] = ":feedback_assistant:",
	["Company Portal"] = ":app_store:",
	["DisplayLink Manager"] = ":desktop:",
	["Flux"] = ":session:",
	["FortiDLP Agent"] = ":gear:",
	["iMovie"] = ":final_cut_pro:",
	["Keynote Creator Studio"] = ":keynote:",
	["kitty-quick-access"] = ":kitty:",
	["MidwayClientSuiteDesktop"] = ":passwords:",
	["Numbers Creator Studio"] = ":numbers:",
	["Pages Creator Studio"] = ":pages:",
	["Personal Print Manager"] = ":print_center:",
	["Self Service"] = ":app_store:",
	["Wisp"] = ":voice_memos:",
}
for name, icon in pairs(extra) do
	icons[name] = icon
end

return icons
