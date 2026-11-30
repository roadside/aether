extends Control
## Záróanimáció a játék végén (2100 után, az eredmény ablaka előtt). Két változat: sikerült (+2 °C alatt) és nem sikerült.
## A történet (ház, fa, gyerek) KITALÁLT, illusztráció: a játék eredményét meséli el, nem jóslat.
## Valódi benne: az elején a játékos saját hőmérsékleti vonala (world.history).
## A festett képek 320×180-as vászonra készülnek, mint a nyitány képei. Kattintásra vagy Esc-re átugorható.

signal finished

const UI := preload("res://scripts/ui.gd")
const L := preload("res://scripts/i18n.gd")

const U := 5.0                 # a festett kép egy „pixele”
const OPEN_LEN := 5.0          # évszámláló a játékos vonalával
const SCENE_LEN := 4.0         # egy festett kép
const SCENES := 5
const YEARS := [2026, 2041, 2058, 2074, 2100]
const GOOD_END := 6.0          # a záró földgömb hossza, ha sikerült
const BAD_TEXT := 5.0          # „Oly sokat vesztettünk...”
const BAD_REWIND := 3.0        # a számláló visszapörög 2026-ra
const BAD_HOLD := 4.5          # „Még 2026 van. Még megpróbálhatod...”

var good := true
var history: Array = []        # [[év, T], ...] a játékos útja
var shots_dir := ""            # ha nem üres: képernyőképek az ellenőrzéshez (nem ugorható át)
var _t := 0.0
var _done := false
var _ga := 1.0                 # a rajzolás átlátszósága (mint a vásznon a globalAlpha)
var _shots_left: Array = []


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	z_index = 30
	if shots_dir != "":
		var tail := OPEN_LEN + SCENES * SCENE_LEN
		_shots_left = [[2.5, "0_szamlalo"], [4.8, "0_szamlalo_vege"]]
		for k in SCENES:
			_shots_left.append([OPEN_LEN + k * SCENE_LEN + SCENE_LEN * (0.72 if k == 1 else 0.62), "%d_%d" % [k + 1, YEARS[k]]])
		_shots_left.append([tail + 3.5, "6_fold"])
		if not good:
			_shots_left.append([tail + BAD_TEXT + 1.5, "7_visszaporog"])
			_shots_left.append([tail + BAD_TEXT + BAD_REWIND + 2.5, "8_meg_2026"])


func total() -> float:
	return OPEN_LEN + SCENES * SCENE_LEN + (GOOD_END if good else BAD_TEXT + BAD_REWIND + BAD_HOLD)


func _process(delta: float) -> void:
	if _done:
		return
	_t += delta
	queue_redraw()
	if not _shots_left.is_empty() and _t >= float(_shots_left[0][0]):
		var s: Array = _shots_left.pop_front()
		_shot(str(s[1]))
	if _t >= total():
		_finish()


func _shot(shot_name: String) -> void:
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	img.save_png(shots_dir.path_join("zaro_%s_%s.png" % ["jo" if good else "rossz", shot_name]))


func _finish() -> void:
	if _done:
		return
	_done = true
	finished.emit()
	queue_free()


func _unhandled_input(event: InputEvent) -> void:
	if _done or shots_dir != "":
		return
	var skip := false
	if event is InputEventKey and event.pressed and not event.echo and event.keycode in [KEY_ESCAPE, KEY_SPACE, KEY_ENTER]:
		skip = true
	if skip:
		get_viewport().set_input_as_handled()
		_finish()


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed and not _done:
		accept_event()
		if shots_dir == "":
			_finish()


# --- rajzoló segédek (320×180-as vászon) -------------------------------------------
func _r(x: float, y: float, w: float, h: float, col: Color) -> void:
	var c := col
	c.a *= _ga
	draw_rect(Rect2(roundf(x) * U, roundf(y) * U, maxf(1.0, roundf(w)) * U, maxf(1.0, roundf(h)) * U), c)


func _d(x: float, y: float, r: int, col: Color) -> void:
	for j in range(-r, r + 1):
		var w := sqrt(float(r * r - j * j))
		_r(x - w, y + j, 2.0 * w, 1, col)


func _h(i: float) -> float:
	var v := sin(i * 127.1 + 31.7) * 43758.5453
	return v - floorf(v)


## A part vonala: bal oldalt domb, középen a ház telke, jobbra a tenger felé lejt.
func _gy(x: float) -> float:
	if x < 60.0:
		return 84.0 + x / 60.0 * 32.0
	if x < 170.0:
		return 116.0 + (x - 60.0) / 110.0 * 4.0
	if x < 240.0:
		return 120.0 + (x - 170.0) / 70.0 * 24.0
	return 150.0


func _man(x: float, y: float, col: Color, s: float = 1.0, bag: bool = false) -> void:
	_r(x, y - 9 * s, 4 * s, 6 * s, col)
	_r(x, y - 3 * s, 1.5 * s, 3 * s, Color("#22283a"))
	_r(x + 2.5 * s, y - 3 * s, 1.5 * s, 3 * s, Color("#22283a"))
	_d(x + 2 * s, y - 11 * s, int(round(2 * s)), Color("#e0b48c"))
	if bag:
		_r(x + 5 * s, y - 6 * s, 5 * s, 4 * s, Color("#6d4630"))


func _text(txt: String, y: float, fsize: int, col: Color, a: float, font: Font = null) -> void:
	var f: Font = font if font != null else UI.font_bold
	var w := f.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fsize).x
	var pos := Vector2((1600.0 - w) / 2.0, y)
	draw_string(f, pos + Vector2(3, 3), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fsize, Color(0, 0, 0, 0.8 * a))
	draw_string(f, pos, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fsize, Color(col, a))


func _draw() -> void:
	_ga = 1.0
	var tail := OPEN_LEN + SCENES * SCENE_LEN
	if _t < OPEN_LEN:
		_draw_open(_t)
	elif _t < tail:
		var ts := _t - OPEN_LEN
		var k := mini(SCENES - 1, int(ts / SCENE_LEN))
		_draw_scene(k, (ts - k * SCENE_LEN) / SCENE_LEN, ts)
	else:
		_draw_end(_t - tail)


# --- nyitás: évszámláló a játékos saját hőmérsékleti vonalával -----------------------
func _draw_open(t: float) -> void:
	draw_rect(Rect2(0, 0, 1600, 900), Color("#05070f"))
	var p := clampf(t / 4.0, 0.0, 1.0)
	var year := int(round(2026.0 + p * 74.0))
	var settle := clampf((t - 4.0) / 0.8, 0.0, 1.0)
	var col: Color = Color(UI.GOLD).lerp(Color("#9fd88a") if good else Color("#e8865a"), settle)
	var fade := clampf(t / 0.6, 0.0, 1.0) * (1.0 - clampf((t - (OPEN_LEN - 0.4)) / 0.4, 0.0, 1.0))
	_text(str(year), 330.0, 150, UI.TEXT, fade)
	if history.size() < 2:
		return
	var tmin := 1.0
	var tmax := 3.0
	for h in history:
		tmax = maxf(tmax, float(h[1]) + 0.2)
		tmin = minf(tmin, float(h[1]) - 0.1)
	var x0 := 300.0
	var x1 := 1300.0
	var y0 := 780.0
	var y1 := 470.0
	# a +2 °C vonala (a siker határa a játékban)
	var y2 := y0 + (y1 - y0) * (2.0 - tmin) / (tmax - tmin)
	var dx := x0
	while dx < x1:
		draw_line(Vector2(dx, y2), Vector2(minf(dx + 14.0, x1), y2), Color(UI.SOFT, 0.45 * fade), 2.0)
		dx += 26.0
	draw_string(UI.font_body, Vector2(x1 + 14.0, y2 + 8.0), "+2 °C", HORIZONTAL_ALIGNMENT_LEFT, -1, 24, Color(UI.SOFT, 0.8 * fade))
	var pts := PackedVector2Array()
	for h in history:
		var fy := (float(h[0]) - 2026.0) / 74.0
		if fy > p:
			break
		pts.append(Vector2(x0 + (x1 - x0) * fy, y0 + (y1 - y0) * (float(h[1]) - tmin) / (tmax - tmin)))
	if pts.size() >= 2:
		draw_polyline(pts, Color(col, fade), 6.0, true)
	if pts.size() >= 1:
		draw_circle(pts[pts.size() - 1], 9.0, Color(col, fade))
	if settle > 0.0:
		var last: Array = history[history.size() - 1]
		var lbl := ("+" + L.num_short(float(last[1]), 2) + " °C")
		draw_string(UI.font_bold, pts[pts.size() - 1] + Vector2(-150.0, -22.0), lbl, HORIZONTAL_ALIGNMENT_LEFT, -1, 34, Color(col, settle * fade))


# --- a festett képek: ugyanaz a part, 2026-tól 2100-ig -----------------------------
func _draw_scene(k: int, u: float, t: float) -> void:
	var sky: Array = [
		["#7db7e0", "#93c5e6", "#aad3ea", "#c5e1ee"],
		["#2c3448", "#374056", "#434d64", "#525d73"],
		["#8fc3e2", "#b2d4e2", "#d6e0d2", "#f0e2b4"] if good else ["#c9743c", "#d98d4e", "#e5a763", "#efc07d"],
		["#4c5a6e", "#5d6b7e", "#6f7d8f", "#828f9f"],
		["#3f4f86", "#7a6a9a", "#d08a78", "#f5c27a"] if good else ["#8b8f94", "#9b9c9b", "#aba8a0", "#bab3a5"]][k]
	for i in sky.size():
		_r(0, i * 134.0 / sky.size(), 320, 134.0 / sky.size() + 1, Color(sky[i]))
	if k == 0:
		_d(262, 30, 11, Color("#fff0b0"))
	if k == 2:
		_d(250, 32, 13 if good else 20, Color("#ffe9a0") if good else Color("#fff3c4"))
	if k == 4 and good:
		_d(236, 118, 17, Color("#ffdf8e"))
	# gyár a távolban
	_r(292, 104, 20, 22, Color("#59606e"))
	_r(296, 82, 5, 24, Color("#59606e"))
	_r(305, 88, 4, 18, Color("#59606e"))
	var smoke := k < 1 or (not good and k < 4) or (good and k == 1)
	if smoke:
		for i in 9:
			var p := fmod(t * 0.5 + i / 9.0, 1.0)
			_ga = 0.55 * (1.0 - p)
			_d(298 - p * 34, 80 - p * 34, 3 + int(round(p * 6)), Color("#3c4049"))
		_ga = 1.0
	# szélkerekek
	if good and k >= 1:
		var mills := [[210, 40], [238, 48], [266, 40]]
		for n in mills.size():
			if k == 1 and n > 0:
				continue
			var w: Array = mills[n]
			var ty := 134.0 - float(w[1])
			_r(w[0], ty, 2, w[1], Color("#eef2f6"))
			for b in 3:
				var a := t * (7.0 if k == 1 else 2.4) + b * 2.094 + n
				for dd in 14:
					_r(w[0] + cos(a) * dd, ty + sin(a) * dd, 1, 1, Color.WHITE)
	# tenger
	var sea := 134.0
	if k == 3:
		sea = 134.0 - u * 14.0 if good else 134.0 - u * 23.0
	if k == 4 and not good:
		sea = 118.0
	if k == 1:
		sea = 130.0 + sin(t * 4.0) * 2.0
	var sea_col := Color("#2f4a60") if (k == 1 or k == 3) else (Color("#5b6f9c") if (k == 4 and good) else (Color("#2f7ba0") if (good or k == 0) else Color("#4a6a72")))
	_r(0, sea, 320, 180 - sea, sea_col)
	for i in 40:
		_r(fmod(_h(i) * 340 + t * (6 + _h(i + 9) * 8), 340.0) - 10, sea + 2 + _h(i + 50) * 40, 5 + _h(i + 3) * 8, 1, Color(0.86, 0.94, 1.0, 0.35))
	# föld
	var dry := not good and k >= 2
	var gr := Color("#a0824c") if dry else (Color("#4c7a48") if (good and k == 4) else Color("#5a9a50"))
	var so := Color("#7a6038") if dry else Color("#4f5f38")
	for x in 320:
		var y := _gy(x)
		if y < sea or (good and k == 3 and x < 203):
			_r(x, y, 1, 180 - y, so)
			_r(x, y, 1, 4, gr)
	if dry and k == 2:
		for i in 16:
			var cx := 64.0 + i * 7.0
			_r(cx, _gy(cx) + 3, 1, 5 + _h(i) * 6, Color("#54402a"))
			_r(cx, _gy(cx) + 6, 5, 1, Color("#54402a"))
	# gát
	if good and k >= 2:
		_r(198, 108, 10, 44, Color("#8d949c"))
		_r(196, 106, 14, 4, Color("#aab0b7"))
	if k == 1 and good:
		_r(198, 118, 10, 32, Color("#8d949c"))
	# ház
	var hx := 132.0
	var hb := _gy(149)
	var lost := not good and (k > 1 or (k == 1 and u > 0.5))
	_r(hx, hb - 24, 34, 24, Color("#8b8378") if (lost and k >= 4) else Color("#e6dcc6"))
	var win := Color("#ffd77a") if (good and (k == 1 or k == 4)) else (Color("#2b2a2c") if lost else Color("#6fa3bf"))
	_r(hx + 6, hb - 17, 7, 7, win)
	_r(hx + 21, hb - 14, 8, 14, Color("#6b4a33"))
	if not lost:
		_roof(hx, hb, 0, 0, k)
	if not good and k == 1 and u > 0.5:
		_roof(hx, hb, (u - 0.5) * -190.0, (u - 0.5) * -110.0, k)
	if not good and k >= 3:
		_r(hx - 6, sea, 46, maxf(0.0, hb - sea), Color(0.235, 0.353, 0.408, 0.8))
	# fa
	var size: float = [0, 10, 24, 32, 46][k]
	var tx := 94.0
	var tb := _gy(94)
	var bend := sin(t * 5.0) * 3.0 - 6.0 if k == 1 else 0.0
	if k == 0:
		if u > 0.4:
			_r(tx, tb - 9, 1, 9, Color("#6b4a33"))
			_r(tx - 2, tb - 12, 5, 4, Color("#6fbf5a"))
	elif good:
		_r(tx - size / 16.0, tb - size * 0.6, size / 7.0 + 1, size * 0.6, Color("#6b4a33"))
		_d(tx + bend, tb - size * 0.85, int(round(size * 0.42)) + 1, Color("#4f9a4a"))
		_d(tx + bend - size * 0.28, tb - size * 0.68, int(round(size * 0.28)) + 1, Color("#5caa52"))
		_d(tx + bend + size * 0.3, tb - size * 0.7, int(round(size * 0.28)) + 1, Color("#458c42"))
	else:
		var s := minf(size, 20.0)
		_r(tx, tb - s, 2, s, Color("#5d4a3a"))
		if k == 1:
			_d(tx + bend, tb - s, 4, Color("#5a8a48"))
		else:
			for dd in 7:
				_r(tx - dd, tb - s + 4 - dd * 0.8, 1, 1, Color("#5d4a3a"))
				_r(tx + 2 + dd, tb - s + 8 - dd * 0.7, 1, 1, Color("#5d4a3a"))
	# emberek
	var red := Color("#d8503f")
	var blue := Color("#3f6fd8")
	var yel := Color("#e0b040")
	if k == 0:
		_man(tx - 12 + minf(u * 2.0, 1.0) * 2.0, _gy(82), red, 0.8)
	if k == 2 and good:
		_man(84, _gy(84), red)
		_man(104, _gy(104), blue)
		_man(112, _gy(112), yel, 0.7)
	if k == 2 and not good:
		_man(124, _gy(124), red)
	if k == 3 and good:
		_man(176, _gy(176), red)
		_man(186, _gy(186), blue)
	if k == 3 and not good:
		for i in 3:
			var mx := 122.0 - u * 74.0 - i * 11.0
			_man(mx, _gy(clampf(mx, 0.0, 319.0)), [red, blue, yel][i], 0.7 if i == 2 else 1.0, i < 2)
	if k == 4 and good:
		_r(76, _gy(80) - 6, 22, 2, Color("#6b4a33"))
		_r(78, _gy(80) - 4, 2, 4, Color("#6b4a33"))
		_r(94, _gy(80) - 4, 2, 4, Color("#6b4a33"))
		_man(84, _gy(84) - 3, red)
		_man(112, _gy(112) - absf(sin(t * 4.0)) * 4.0, yel, 0.75)
		_man(121, _gy(121) - absf(sin(t * 4.0 + 1.5)) * 4.0, Color("#58b0a0"), 0.75)
	if k == 4 and not good:
		for w in [[2, 20], [16, 15], [40, 14]]:
			var vy := _gy(w[0] + 6)
			_r(w[0], vy - 11, 11, 11, Color("#c9b894"))
			_r(w[0] - 1, vy - 14, 13, 3, Color("#7d4a38"))
			_r(w[0] + 4, vy - 8, 3, 3, Color("#ffd77a"))
		_man(56, _gy(58), red)
		_r(66, _gy(66) - 8, 1, 8, Color("#6b4a33"))
		_r(64, _gy(66) - 11, 5, 4, Color("#6fbf5a"))
	# eső, villám
	if k == 1 or k == 3:
		for i in (110 if k == 1 else 60):
			var rx := fmod(_h(i) * 360 - t * (150.0 if k == 1 else 60.0) * (0.6 + _h(i + 4)) + 7200.0, 360.0) - 20.0
			var ry := fmod(_h(i + 30) * 190 + t * 190.0, 190.0)
			_r(rx, ry, 1, 4, Color(0.8, 0.86, 0.94, 0.55))
	if k == 1 and fmod(t * 1.3, 1.0) < 0.06:
		_ga = 0.5
		_r(0, 0, 320, 180, Color.WHITE)
		_ga = 1.0
	var fade := 1.0 - u / 0.1 if u < 0.1 else ((u - 0.92) / 0.08 if u > 0.92 else 0.0)
	if fade > 0.0:
		draw_rect(Rect2(0, 0, 1600, 900), Color(0.02, 0.027, 0.059, fade))
	# évszám a bal felső sarokban
	draw_rect(Rect2(40, 40, 230, 96), Color(0.02, 0.027, 0.059, 0.6))
	draw_string(UI.font_bold, Vector2(62, 112), str(YEARS[k]), HORIZONTAL_ALIGNMENT_LEFT, -1, 64, Color(UI.GOLD))


func _roof(hx: float, hb: float, ox: float, oy: float, k: int) -> void:
	for j in 12:
		_r(hx - 4 + j * 1.6 + ox, hb - 25 - j + oy, 42 - j * 3.2, 1, Color("#a8482f"))
	if good and k >= 2:           # napelem
		for j in 4:
			_r(hx + 2 + j * 1.2, hb - 27 - j * 2, 17, 1, Color("#2c4f9a"))


# --- zárás: a Föld és a mondatok -----------------------------------------------------
func _draw_globe(spin: float, blue: bool) -> void:
	if _ga >= 1.0:
		draw_rect(Rect2(0, 0, 1600, 900), Color("#05070f"))
	for i in 90:
		_r(_h(i) * 320, _h(i + 200) * 180, 1, 1, Color("#5d6a8a") if i % 4 else Color("#dfe7ff"))
	var r := 58
	for j in range(-r, r + 1, 2):
		for i in range(-r, r + 1, 2):
			if i * i + j * j > r * r:
				continue
			var a := (i + spin) * 0.055
			var b := j * 0.06
			var n := sin(a * 2.1 + b) + sin(b * 2.6 - a * 1.1) + 0.6 * sin(a * 4.3 + b * 3.1)
			var night := i + j * 0.2 > 14
			var q: Color
			if n > 0.75:
				if blue:
					q = Color("#eef5fb") if absi(j) > 44 else Color("#4f9a58")
				else:
					q = Color("#cfd6da") if absi(j) > 52 else Color("#a5854a")
			else:
				q = Color("#2766a8") if blue else Color("#3a5f7c")
			if absi(j) > 50 and blue:
				q = Color("#eef5fb")
			if night:
				q = Color("#ffd77a") if (n > 0.75 and _h(i * 7 + j) > 0.82) else Color("#0d1730")
			_r(160 + i, 78 + j, 2, 2, q)
	if not blue:
		_ga = 0.16
		_d(160, 78, 60, Color("#d8843c"))
		_ga = 1.0


func _draw_end(t: float) -> void:
	# a rossz végén a visszapörgő számláló alatt a Föld visszafelé forog és visszakékül
	var back := 0.0
	if not good and t > BAD_TEXT:
		back = clampf((t - BAD_TEXT) / BAD_REWIND, 0.0, 1.0)
		back = back * back * (3.0 - 2.0 * back)
	var spin := t * 6.5 if back <= 0.0 else BAD_TEXT * 6.5 - back * 40.0
	_draw_globe(spin, good)
	if back > 0.0:
		_ga = back
		_draw_globe(spin, true)
		_ga = 1.0
	var fin := clampf(t / 0.8, 0.0, 1.0)
	if fin < 1.0:
		draw_rect(Rect2(0, 0, 1600, 900), Color(0.02, 0.027, 0.059, 1.0 - fin))
	if good:
		var a := clampf((t - 0.8) / 1.2, 0.0, 1.0) * (1.0 - clampf((t - (GOOD_END - 0.6)) / 0.6, 0.0, 1.0))
		_text(L.t("2100... Sikerült."), 800.0, 64, Color("#9fd88a"), a)
		return
	if t < BAD_TEXT:
		var a := clampf((t - 0.8) / 1.2, 0.0, 1.0) * (1.0 - clampf((t - (BAD_TEXT - 0.6)) / 0.6, 0.0, 1.0))
		_text(L.t("2100... Oly sokat vesztettünk..."), 800.0, 64, UI.GOLD, a)
		return
	var tr := t - BAD_TEXT
	draw_rect(Rect2(0, 0, 1600, 900), Color(0.02, 0.027, 0.059, clampf(tr / 0.8, 0.0, 0.45)))
	var p := clampf(tr / BAD_REWIND, 0.0, 1.0)
	p = p * p * (3.0 - 2.0 * p)
	var year := int(round(2100.0 - p * 74.0))
	var out := 1.0 - clampf((tr - (BAD_REWIND + BAD_HOLD - 0.6)) / 0.6, 0.0, 1.0)
	_text(str(year), 790.0, 100, UI.TEXT, clampf(tr / 0.5, 0.0, 1.0) * out)
	if tr > BAD_REWIND:
		_text(L.t("Még 2026 van. Még megpróbálhatod..."), 856.0, 48, Color("#9fd88a"), clampf((tr - BAD_REWIND) / 1.0, 0.0, 1.0) * out)
