// Prints a JSON map of CGWindowNumber -> [x, y, width, height] for the window
// ids passed as arguments. AeroSpace's window-id is the same as the window
// server's CGWindowNumber, so sketchybar's workspace-order helper can match
// AeroSpace metadata against real window frames.
// Usage: osascript -l JavaScript window_frames.js 135 203 2757
ObjC.import("AppKit");
ObjC.bindFunction("CGWindowListCopyWindowInfo", ["id", ["unsigned int", "unsigned int"]]);

function run(argv) {
	var wanted = {};
	for (var i = 0; i < argv.length; i++) wanted[argv[i]] = true;
	var raw = $.CGWindowListCopyWindowInfo(0, 0);
	var windows = ObjC.deepUnwrap(raw) || [];
	var result = {};
	for (var j = 0; j < windows.length; j++) {
		var w = windows[j];
		var id = String(w.kCGWindowNumber);
		if (!wanted[id]) continue;
		var b = w.kCGWindowBounds || {};
		result[id] = [b.X, b.Y, b.Width, b.Height];
	}
	return JSON.stringify(result);
}
