extends Control
## Záróanimáció a játék végén (2100 után, az eredmény ablaka előtt). Két változat: sikerült (+2 °C alatt) és nem sikerült.
## A történet (ház, fa, gyerek) KITALÁLT, illusztráció: a játék eredményét meséli el, nem jóslat.
## Valódi benne: az elején a játékos saját hőmérsékleti vonala (world.history), a végén a játék saját földgömbje.
## A festett rétegeket a tools/zaro_festo.py készíti (assets/zaro). Kattintásra vagy Esc-re átugorható.

signal finished

const UI := preload("res://scripts/ui.gd")
const L := preload("res://scripts/i18n.gd")
const Globe := preload("res://scripts/globe.gd")
const SH := preload("res://shaders/zaro.gdshader")

const U := 4.0                 # egy logikai egység (a 400×225-ös vászon) képernyőpontban
const A := 2.0                 # egy festett képpont
const OPEN_LEN := 5.0          # évszámláló a játékos vonalával
const SCENE_LEN := 6.5         # egy festett kép
const DIS := 1.8               # ennyi idő alatt festődik rá az új kép a régire
const SCENES := 5
const YEARS := [2026, 2041, 2058, 2074, 2100]
const RISE := 11.0             # emelkedés a mezőről a felhők fölé, a bolygóig
const GOOD_END := 6.5
const BAD_TEXT := 5.0          # „Oly sokat vesztettünk...”
const BAD_REWIND := 3.0        # a számláló visszapörög 2026-ra
const BAD_HOLD := 4.5          # „Még 2026 van. Még megpróbálhatod...”
const NAMES_GOOD := ["a2026", "j2041", "j2058", "j2074", "j2100"]
const NAMES_BAD := ["a2026", "r2041", "r2058", "r2074", "r2100"]
const LAYERS := ["eg", "felho", "tav", "tenger", "taj", "ar", "elol", "lomb"]
const MODES := {"felho": 3, "tenger": 1, "ar": 1, "lomb": 2}
const HUBS := [Vector2(337, 87.4), Vector2(318, 97.8), Vector2(357, 96.0)]
const SKIN := Color("#e6b38c")
const RED := Color("#c2493c")
const YEL := Color("#e3b23a")
const TEAL := Color("#46a898")
const BLUE := Color("#4a6cc0")
const NAVY := Color("#2c3550")
const HAIR := Color("#3a2a22")
const GREY := Color("#e6e2da")

var good := true
var history: Array = []        # [[év, T], ...] a játékos útja
var look: Dictionary = {}      # a 2100-as földgömb: heat, sea_rise, smog, clean, regrow
var shots_dir := ""            # ha nem üres: képernyőképek az ellenőrzéshez (nem ugorható át)
var _t := 0.0
var _done := false
var _shots_left: Array = []
var _views: Dictionary = {}    # jelenet sorszáma -> {"root", "mats", "nodes"}
var _stars: Control
var _globe: Control
var _fog: ColorRect
var _fog_mat: ShaderMaterial
var _teto: TextureRect
var _felul: TextureRect
var _top: Control
var _star_a := 0.0
var _year_a := 0.0
var _year := 2026
var _look_k := 1.0


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	z_index = 30
	clip_contents = true
	var bg := ColorRect.new()
	bg.color = Color("#05070f")
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bg)
	_stars = _layer_ctl(_draw_stars)
	_globe = Globe.new()
	_globe.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_globe.fixed_sun = true
	_globe.alive = false
	_globe.spin = 0.05
	_globe.spin_speed = 0.008
	_globe.visible = false
	_globe.size = Vector2(760, 760)
	_set_look(1.0)
	add_child(_globe)
	_teto = TextureRect.new()
	_teto.texture = load("res://assets/zaro/emel_%s_teto.png" % ("j" if good else "r"))
	_teto.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_teto.stretch_mode = TextureRect.STRETCH_SCALE
	_teto.size = Vector2(1600, 900)
	_teto.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_teto.visible = false
	add_child(_teto)
	var stage := Control.new()
	stage.name = "Stage"
	stage.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	stage.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(stage)
	_felul = TextureRect.new()
	_felul.texture = load("res://assets/zaro/emel_%s_felul.png" % ("j" if good else "r"))
	_felul.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_felul.stretch_mode = TextureRect.STRETCH_SCALE
	_felul.size = Vector2(1600, 900)
	_felul.pivot_offset = Vector2(800, 450)
	_felul.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_felul.visible = false
	add_child(_felul)
	_fog = ColorRect.new()
	_fog.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_fog.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fog_mat = ShaderMaterial.new()
	_fog_mat.shader = SH
	_fog_mat.set_shader_parameter("mode", 4)
	_fog_mat.set_shader_parameter("reveal", 0.0)
	_fog_mat.set_shader_parameter("col_a", Color("#a8587a") if good else Color("#5e5652"))
	_fog_mat.set_shader_parameter("col_b", Color("#ffcf8e") if good else Color("#b89678"))
	_fog.material = _fog_mat
	_fog.visible = false
	add_child(_fog)
	_top = _layer_ctl(_draw_top)
	if shots_dir != "":
		var s0 := OPEN_LEN
		_shots_left = [[2.5, "00_szamlalo"]]
		for k in SCENES:
			_shots_left.append([s0 + k * SCENE_LEN + 0.9, "%d_%d_atmenet" % [k + 1, YEARS[k]]])
			_shots_left.append([s0 + k * SCENE_LEN + SCENE_LEN * 0.7, "%d_%d" % [k + 1, YEARS[k]]])
		var r0 := s0 + SCENES * SCENE_LEN
		for x in [[1.4, "6a_emel"], [2.6, "6b_emel"], [3.8, "6c_emel"], [4.9, "6d_felhoben"], [6.3, "6e_felho_folott"], [8.2, "6f_bolygo"], [10.6, "6g_bolygo"]]:
			_shots_left.append([r0 + float(x[0]), str(x[1])])
		_shots_left.append([r0 + RISE + 3.0, "7_szoveg"])
		if not good:
			_shots_left.append([r0 + RISE + BAD_TEXT + 1.5, "8_visszaporog"])
			_shots_left.append([r0 + RISE + BAD_TEXT + BAD_REWIND + 2.5, "9_meg_2026"])


func _layer_ctl(fn: Callable) -> Control:
	var c := Control.new()
	c.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
	c.draw.connect(fn.bind(c))
	add_child(c)
	return c


func _set_look(k: float) -> void:
	# k = 1: a történet végi (2100-as) Föld; k = 0: a mai Föld.
	# Itt a kép szemléltetés, felerősítve: a rossz jövőben kiszáradt, barna Föld, kevesebb jég, barnás levegő;
	# a jóban üde zöld, tiszta Föld. (A mért adatból színezett Föld az eredmény ablakában látható.)
	var heat := minf(float(look.get("heat", 0.0)), 0.3)
	var sea := minf(float(look.get("sea_rise", 0.0)), 0.3)
	var smog := 0.0
	var clean := 1.0
	var regrow := 0.8
	if not good:
		heat = 1.0      # a jég a játék saját, +2 °C körüli képe szerint fogy; a nagy jégtakarók megmaradnak
		sea = 1.0
		smog = 1.0
		clean = 0.0
		regrow = 0.0
	_globe.heat = heat * k
	_globe.sea_rise = sea * k
	_globe.smog = lerpf(1.0, smog, k)
	_globe.clean = clean * k
	_globe.regrow = regrow * k
	_globe.dry = 0.0 if good else k
	_look_k = k


func _apply_air() -> void:
	var mat: ShaderMaterial = _globe.get("_mat")
	if mat == null:
		return
	var air := Color(0.50, 0.74, 1.0).lerp(Color(0.50, 0.74, 1.0) if good else Color(0.86, 0.60, 0.40), _look_k)
	mat.set_shader_parameter("atmosphere", Vector3(air.r, air.g, air.b))
	var tint := Color.WHITE.lerp(Color.WHITE if good else Color(1.0, 0.88, 0.74), _look_k)
	_globe.self_modulate = tint
	(_globe.get("_rect") as CanvasItem).modulate = tint


func total() -> float:
	return OPEN_LEN + SCENES * SCENE_LEN + RISE + (GOOD_END if good else BAD_TEXT + BAD_REWIND + BAD_HOLD)


func _process(delta: float) -> void:
	if _done:
		return
	_t += delta
	_update()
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
	if event is InputEventKey and event.pressed and not event.echo and event.keycode in [KEY_ESCAPE, KEY_SPACE, KEY_ENTER]:
		get_viewport().set_input_as_handled()
		_finish()


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed and not _done:
		accept_event()
		if shots_dir == "":
			_finish()


static func _ss(x: float) -> float:
	var k := clampf(x, 0.0, 1.0)
	return k * k * (3.0 - 2.0 * k)


# --- a jelenetek felépítése ----------------------------------------------------------
func _scene_name(k: int) -> String:
	return (NAMES_GOOD if good else NAMES_BAD)[k]


func _make_view(k: int) -> void:
	var nm := _scene_name(k)
	var root := Control.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var mats: Array = []
	var nodes := {}
	for key in LAYERS:
		var path := "res://assets/zaro/%s_%s.png" % [nm, key]
		if ResourceLoader.exists(path):
			var tr := TextureRect.new()
			tr.texture = load(path)
			tr.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
			tr.stretch_mode = TextureRect.STRETCH_SCALE
			tr.size = Vector2(1600, 900)
			tr.mouse_filter = Control.MOUSE_FILTER_IGNORE
			var m := ShaderMaterial.new()
			m.shader = SH
			m.set_shader_parameter("mode", int(MODES.get(key, 0)))
			m.set_shader_parameter("reveal", 0.0)
			tr.material = m
			mats.append(m)
			nodes[key] = tr
			root.add_child(tr)
		if key == "tav" or key == "lomb":       # a távoli (szélkerék, madár), illetve az előtéri (alakok, eső) rajz
			var ov := Control.new()
			ov.size = Vector2(1600, 900)
			ov.mouse_filter = Control.MOUSE_FILTER_IGNORE
			var m2 := ShaderMaterial.new()
			m2.shader = SH
			m2.set_shader_parameter("reveal", 0.0)
			ov.material = m2
			mats.append(m2)
			ov.draw.connect((_draw_far if key == "tav" else _draw_front).bind(ov, k))
			nodes["ov_" + key] = ov
			root.add_child(ov)
	get_node("Stage").add_child(root)
	_views[k] = {"root": root, "mats": mats, "nodes": nodes}


func _storm(k: int) -> float:       # 0 nyugodt, 1 vihar
	var nm := _scene_name(k)
	return 1.0 if nm in ["j2041", "r2041"] else (0.6 if nm in ["j2074", "r2074"] else 0.0)


func _flash(k: int, lt: float) -> float:
	if not _scene_name(k) in ["j2041", "r2041", "r2074"]:
		return 0.0
	var f := 0.0
	for t0 in [2.3, 2.55, 4.9]:
		if lt >= t0:
			f = maxf(f, 1.0 - (lt - float(t0)) / 0.22)
	return clampf(f, 0.0, 1.0)


func _update() -> void:
	var ts := _t - OPEN_LEN
	var tail := SCENES * SCENE_LEN
	_year_a = 0.0
	if ts >= 0.0:
		var k := mini(SCENES - 1, int(ts / SCENE_LEN))
		var lt := ts - k * SCENE_LEN
		if not _views.has(k) and ts < tail + 5.2:
			_make_view(k)
		for old in _views.keys():
			if int(old) < k - 1 or (int(old) == k - 1 and lt > DIS + 0.2):
				(_views[old]["root"] as Control).queue_free()
				_views.erase(old)
		for vk in _views.keys():
			var v: Dictionary = _views[vk]
			var vlt := ts - int(vk) * SCENE_LEN
			var st := _storm(int(vk))
			var fl := _flash(int(vk), vlt)
			for m in v["mats"]:
				var sm := m as ShaderMaterial
				sm.set_shader_parameter("reveal", clampf(vlt / DIS, 0.0, 1.0))
				sm.set_shader_parameter("t", _t)
				sm.set_shader_parameter("amp", 1.0 + st * 2.2)
				sm.set_shader_parameter("flash", fl)
			var nodes: Dictionary = v["nodes"]
			if nodes.has("ar") and _scene_name(int(vk)) == "r2074":      # az ár lassan emelkedik
				(nodes["ar"] as Control).position.y = roundf((1.0 - _ss(vlt / 5.0)) * 9.0) * U
			for key in ["ov_tav", "ov_lomb"]:
				(nodes[key] as Control).queue_redraw()
		_year = YEARS[k] if lt > DIS * 0.5 or k == 0 else YEARS[k - 1]
		_year_a = clampf(ts / 0.8, 0.0, 1.0) * (1.0 - clampf((ts - tail) / 1.2, 0.0, 1.0))
	if ts >= tail:
		_rise(ts - tail)
	_stars.queue_redraw()
	_top.queue_redraw()


# --- emelkedés a mezőről a felhők fölé, a bolygóig -------------------------------------
func _rise(tr: float) -> void:
	# a kamera emelkedik és lefelé fordul: a parti kép felfelé kiúszik, alulról beúszik a táj felülnézetben
	var tiltk := _ss(tr / 2.8)
	if _views.has(SCENES - 1):
		var v: Dictionary = _views[SCENES - 1]
		(v["root"] as Control).position.y = -roundf(tiltk * 960.0 / A) * A
		((v["nodes"] as Dictionary)["ov_lomb"] as Control).modulate.a = 1.0 - _ss(tr / 0.7)      # az emberek már nem látszanak
		if tr > 5.2:
			(v["root"] as Control).queue_free()
			_views.erase(SCENES - 1)
	_felul.visible = tr < 5.3
	if _felul.visible:
		var zoom := lerpf(1.55, 1.0, _ss((tr - 1.0) / 4.0))
		_felul.scale = Vector2(zoom, zoom)
		_felul.position.y = roundf((1.0 - tiltk) * (900.0 + 250.0) / A) * A
	# a felhőréteg: belemegyünk, kifehéredik, majd fölé érünk
	var fg := _ss((tr - 3.2) / 1.5) * (1.0 - _ss((tr - 5.1) / 1.5))
	_fog.visible = fg > 0.0
	_fog_mat.set_shader_parameter("reveal", fg)
	_fog_mat.set_shader_parameter("t", _t)
	_teto.visible = tr > 4.9 and tr < 10.6
	if _teto.visible:
		var sink := _ss((tr - 5.0) / 5.4)
		_teto.position.y = roundf((60.0 + sink * sink * 900.0) / A) * A
		_teto.modulate = Color(1, 1, 1, 1.0 - _ss((tr - 8.6) / 1.8))
	_star_a = _ss((tr - 5.0) / 2.5)
	# a bolygó alulról emelkedik be, és ahogy távolodunk, középre húzódik
	if tr > 6.2 and not _globe.visible:
		_globe.spin = -0.25
	_globe.visible = tr > 6.2
	if _globe.visible:
		_apply_air()
		var g := _ss((tr - 6.2) / 4.8)
		var sz := lerpf(2500.0, 760.0, g)
		var cy := lerpf(900.0 + 2500.0 * 0.43, 385.0, g)
		_globe.size = Vector2(sz, sz)
		_globe.position = Vector2(800.0 - sz / 2.0, cy - sz / 2.0)
		_globe.modulate.a = _ss((tr - 6.2) / 1.4)
	if not good and tr > RISE + BAD_TEXT:        # a visszapörgés alatt a Föld visszakékül
		var back := _ss((tr - RISE - BAD_TEXT) / BAD_REWIND)
		_set_look(1.0 - back)
		_globe.spin_speed = lerpf(0.008, -0.12, sin(back * PI))


# --- rajzoló segédek ---------------------------------------------------------------------
func _gy(x: float) -> float:
	var plat := 143.0 + 3.0 * sin(x / 37.0) + (x - 80.0) * 0.035
	if x < 95.0:
		var k := clampf(x / 95.0, 0.0, 1.0)
		return 92.0 + (plat - 92.0) * (k * k * (3.0 - 2.0 * k)) - 5.0 * exp(-pow((x - 30.0) / 30.0, 2.0))
	if x < 262.0:
		return plat
	return plat + pow(clampf((x - 262.0) / 62.0, 0.0, 2.0), 1.25) * 32.0


func _h(i: float) -> float:
	var v := sin(i * 127.1 + 31.7) * 43758.5453
	return v - floorf(v)


## Festett képpontokból rakott téglalap: (x, y) logikai egység, (dx, dy, w, h) festett képpont.
func _q(ci: CanvasItem, x: float, y: float, dx: float, dy: float, w: float, h: float, col: Color, dir: float = 1.0) -> void:
	var px := roundf(x * U / A) * A + (dx if dir > 0.0 else -(dx + w)) * A
	ci.draw_rect(Rect2(px, roundf(y * U / A) * A + dy * A, w * A, h * A), col)


## Egy alak. s: 1 felnőtt, 0,65 gyerek. pose: "all", "megy", "ul". ph: a lépés fázisa.
func _person(ci: CanvasItem, x: float, y: float, s: float, coat: Color, hair: Color, pose: String, ph: float, dir: float, extra: String = "", legs: Color = NAVY) -> void:
	var lh := roundf(10.0 * s)
	var th := roundf(9.0 * s)
	var tw := maxf(3.0, roundf(6.0 * s))
	var hd := maxf(3.0, roundf(5.0 * s))
	var lw := maxf(1.0, roundf(2.0 * s))
	var dark := coat.darkened(0.28)
	var hip := -lh
	if pose == "ul":
		hip = -roundf(5.0 * s) - 1.0
		_q(ci, x, y, 0, hip - lw, tw * 0.5 + 4.0 * s, lw, legs, dir)                    # comb
		_q(ci, x, y, tw * 0.5 + 4.0 * s - lw, hip - lw, lw, -hip + lw, legs, dir)       # lábszár
		_q(ci, x, y, tw * 0.5 + 4.0 * s - lw, -1, lw + 1, 1, Color("#221c22"), dir)
	else:
		var sw := roundf(sin(ph) * 2.0 * s) if pose == "megy" else 0.0
		var lift := 1.0 if pose == "megy" and cos(ph) > 0.3 else 0.0
		_q(ci, x, y, -tw * 0.5 + sw, hip, lw, lh - lift, legs, dir)
		_q(ci, x, y, tw * 0.5 - lw - sw, hip, lw, lh - (1.0 - lift if pose == "megy" else 0.0), legs.darkened(0.15), dir)
		_q(ci, x, y, -tw * 0.5 + sw, -1 - lift, lw + 1, 1, Color("#221c22"), dir)
		_q(ci, x, y, tw * 0.5 - lw - sw, -1 - (1.0 - lift if pose == "megy" else 0.0), lw + 1, 1, Color("#221c22"), dir)
	_q(ci, x, y, -tw * 0.5, hip - th, tw, th, coat, dir)                               # törzs
	_q(ci, x, y, -tw * 0.5, hip - th, maxf(1.0, roundf(tw * 0.3)), th, dark, dir)      # árnyékos oldal
	var asw := roundf(sin(ph) * 1.5 * s) if pose == "megy" else 0.0
	_q(ci, x, y, tw * 0.5 - 1.0 + asw, hip - th + 1, lw, th - 2, dark, dir)            # elülső kar
	_q(ci, x, y, tw * 0.5 - 1.0 + asw, hip - 2, lw, 1, SKIN, dir)
	var hx := -hd * 0.5 + 0.5
	_q(ci, x, y, hx, hip - th - hd, hd, hd, SKIN, dir)                                 # fej
	_q(ci, x, y, hx - 1, hip - th - hd - 1, hd + 1, maxf(1.0, roundf(2.0 * s)), hair, dir)
	_q(ci, x, y, hx - 1, hip - th - hd, maxf(1.0, roundf(2.0 * s)), hd - 1, hair, dir)
	match extra:
		"aso":
			_q(ci, x, y, tw * 0.5 + 2, hip - th + 1, 1, th + lh - 2, Color("#6a4a30"), dir)
			_q(ci, x, y, tw * 0.5 + 1, -4, 3, 4, Color("#9aa2ac"), dir)
		"bot":
			_q(ci, x, y, tw * 0.5 + 5.0 * s + 2, hip - th + 2, 1, -(hip - th + 2), Color("#5a3b25"), dir)
		"csomag":
			_q(ci, x, y, -tw * 0.5 - 4, hip - th + 1, 4, 6, Color("#6d4a34"), dir)
			_q(ci, x, y, -tw * 0.5 - 4, hip - th + 1, 4, 1, Color("#8a6348"), dir)
		"borond":
			_q(ci, x, y, tw * 0.5 + 1, hip - 1, 5, 6, Color("#7a5236"), dir)
			_q(ci, x, y, tw * 0.5 + 1, hip - 1, 5, 1, Color("#9a7250"), dir)
		"csuklya":
			_q(ci, x, y, hx - 1, hip - th - hd - 1, hd + 2, 2, coat, dir)
			_q(ci, x, y, hx - 1, hip - th - hd, 2, hd, coat, dir)
		"copf":
			_q(ci, x, y, hx - 2, hip - th - hd + 1, 1, hd, hair, dir)


func _bird(ci: CanvasItem, x: float, y: float, ph: float, col: Color, s: float = 1.0) -> void:
	var w := sin(ph)
	for d in range(1, int(4 * s) + 1):
		var dy := roundf(-w * d * 0.7 + (0.5 * d if w < 0.0 else 0.0))
		_q(ci, x, y, d, dy, 1, 1, col)
		_q(ci, x, y, -d, dy, 1, 1, col)
	_q(ci, x, y, 0, 0, 1, 1, col)


# --- a távoli rajz: szélkerekek, madarak ------------------------------------------------
func _draw_far(ci: Control, k: int) -> void:
	var nm := _scene_name(k)
	var lt := _t - OPEN_LEN - k * SCENE_LEN
	var n := 0
	if nm == "j2041":
		n = 1
	elif nm in ["j2058", "j2074", "j2100"]:
		n = 3
	var blade := Color("#aab4c2") if nm in ["j2041"] else (Color("#d6dde4") if nm == "j2074" else (Color("#fbe6cf") if nm == "j2100" else (Color("#7f95ae") if nm == "j2058" else Color("#f6fafc"))))
	var speed := 5.5 if nm == "j2041" else (3.4 if nm == "j2074" else 1.5)
	for i in n:
		var hub: Vector2 = HUBS[i]
		var len: float = [14.3, 11.5, 11.0][i]
		for b in 3:
			var a := lt * speed + b * TAU / 3.0 + i * 0.7
			var d := 0.0
			while d < len:
				_q(ci, hub.x + cos(a) * d, hub.y + sin(a) * d, 0, 0, 1, 1, blade)
				d += 0.5
	if nm in ["a2026", "j2058", "j2100"]:
		var bc := Color("#2c2444") if nm == "j2100" else Color("#33405a")
		for i in 6:
			var bx := fposmod(60.0 + i * 37.0 + lt * (7.0 + _h(i) * 4.0), 460.0) - 30.0
			var by := 30.0 + _h(i + 5) * 46.0 + sin(lt * 0.7 + i) * 3.0
			_bird(ci, bx, by, lt * (7.0 + _h(i + 9) * 3.0) + i, bc, 0.75 + _h(i + 2) * 0.5)


# --- az előtéri rajz: alakok, eső, villám, por, szentjánosbogarak ---------------------------
func _smoke(ci: CanvasItem, x: float, y: float, lt: float, col: Color, wind: float) -> void:
	for i in 14:
		var p := fposmod(lt * 0.16 + i / 14.0, 1.0)
		var c := col
		c.a = 0.34 * (1.0 - p) * minf(1.0, p * 8.0)
		var pos := Vector2(x + p * p * wind + sin(p * 9.0 + i) * 1.5, y - p * 24.0) * U
		ci.draw_circle((pos / A).round() * A, (1.5 + p * 5.5) * U * 0.5, c)


func _draw_front(ci: Control, k: int) -> void:
	var nm := _scene_name(k)
	var lt := _t - OPEN_LEN - k * SCENE_LEN
	match nm:
		"a2026":      # a facsemetét most ültetik
			_person(ci, 104.0, _gy(104.0) + 1.5, 1.0, RED, HAIR, "all", 0.0, 1.0, "aso")
			var hop := absf(sin(lt * 3.2)) * 2.0
			_person(ci, 121.0, _gy(121.0) + 1.5 - hop, 0.65, YEL, HAIR, "all", 0.0, -1.0, "copf")
		"j2041", "r2041":
			_smoke(ci, 200.5, 104.0, lt, Color("#8c94a4"), -34.0)
		"j2058":
			var wx := 136.0 + lt * 4.2
			_person(ci, wx, _gy(wx) + 1.5, 1.0, YEL, HAIR, "megy", lt * 6.0, 1.0, "copf")
			_person(ci, wx - 9.0, _gy(wx - 9.0) + 1.5, 0.62, TEAL, HAIR, "megy", lt * 8.0 + 1.0, 1.0)
			_person(ci, 128.0, _gy(128.0) + 1.5, 1.0, RED, GREY, "all", 0.0, 1.0)
		"r2058":
			_person(ci, 131.0, _gy(131.0) + 1.5, 1.0, YEL, HAIR, "all", 0.0, -1.0, "copf")
			for i in 26:        # szálló por
				var dx := fposmod(_h(i) * 430.0 + lt * (30.0 + _h(i + 3) * 30.0), 430.0) - 15.0
				_q(ci, dx, 120.0 + _h(i + 7) * 100.0 + sin(lt + i) * 2.0, 0, 0, 3.0 + _h(i + 1) * 8.0, 1, Color(0.93, 0.80, 0.55, 0.30))
		"j2074":
			_smoke(ci, 200.5, 104.0, lt, Color("#a4acb8"), -20.0)
			_person(ci, 252.0, _gy(252.0) + 1.5, 1.0, YEL, GREY, "all", 0.0, 1.0, "csuklya")
			_person(ci, 259.0, _gy(259.0) + 1.5, 1.0, BLUE, HAIR, "all", 0.0, 1.0, "csuklya")
		"r2074":      # elköltöznek a dombon át
			for i in 3:
				var mx := 94.0 - lt * 7.5 - i * 11.0
				if mx > -8.0:
					_person(ci, mx, _gy(maxf(mx, 0.0)) + 1.5, 0.65 if i == 1 else 1.0, [YEL, TEAL, BLUE][i], GREY if i == 0 else HAIR, "megy", lt * 6.0 + i * 2.0, -1.0, ["borond", "", "csomag"][i])
		"j2100":
			_smoke(ci, 200.5, 104.0, lt, Color("#d8a890"), -10.0)
			_person(ci, 149.0, _gy(149.0) + 2.0 - 5.0, 1.0, YEL, GREY, "ul", 0.0, 1.0, "bot")
			for i in 2:       # két gyerek kergetőzik
				var ph := lt * 0.9 + i * 0.45
				var kx := 214.0 + sin(ph) * 38.0 - i * 4.0
				var kd := 1.0 if cos(ph) > 0.0 else -1.0
				_person(ci, kx, _gy(kx) + 4.0 + i * 3.0 - absf(sin(lt * 9.0 + i)) * 1.2, 0.65, [TEAL, RED][i], HAIR, "megy", lt * 11.0 + i, kd, "copf" if i == 1 else "")
			for i in 22:      # szentjánosbogarak
				var a := 0.5 + 0.5 * sin(lt * 2.2 + i * 1.9)
				_q(ci, 30.0 + _h(i) * 250.0 + sin(lt * 0.6 + i) * 5.0, 150.0 + _h(i + 4) * 60.0 + cos(lt * 0.5 + i * 2.0) * 4.0, 0, 0, 1, 1, Color(1.0, 0.93, 0.55, a * 0.9))
		"r2100":      # fent a dombon új otthon, új csemete
			_smoke(ci, 18.0, _gy(18.0) - 14.0, lt, Color("#8c8078"), 16.0)
			_smoke(ci, 55.0, _gy(55.0) - 15.0, lt + 1.7, Color("#8c8078"), 16.0)
			_person(ci, 80.0, _gy(80.0) + 1.5, 1.0, YEL, GREY, "all", 0.0, -1.0, "bot")
			_person(ci, 68.0, _gy(68.0) + 1.5, 0.65, TEAL, HAIR, "all", 0.0, 1.0)
	var st := _storm(k)
	if st > 0.0:
		var cnt := int(260.0 * st)
		var rc := Color(0.78, 0.84, 0.93, 0.5)
		for i in cnt:
			var sp := 0.75 + _h(i + 4) * 0.5
			var ry := fposmod(_h(i + 30) * 240.0 + lt * 300.0 * sp, 240.0) - 10.0
			var rx := fposmod(_h(i) * 470.0 - ry * 0.45 * st, 470.0) - 30.0
			for j in 3:
				_q(ci, rx - j * 0.45 * st, ry + j * 1.0, 0, 0, 1, 2, rc)
		var t0 := 2.3
		if _flash(k, lt) > 0.0 and lt < t0 + 0.45:      # a villám ága
			var p := Vector2(292.0, 0.0)
			for j in 26:
				var nx := p.x + (_h(j * 3.1 + k) - 0.5) * 9.0
				_q(ci, minf(p.x, nx), p.y, 0, 0, absf(nx - p.x) * 2.0 + 2.0, 2, Color(1, 1, 0.92))
				_q(ci, nx, p.y, 0, 0, 2, 9, Color(1, 1, 0.92))
				p = Vector2(nx, p.y + 4.5)


# --- csillagok, szövegek ------------------------------------------------------------------
func _draw_stars(ci: Control) -> void:
	if _star_a <= 0.0:
		return
	for i in 170:
		var tw := 0.55 + 0.45 * sin(_t * (1.0 + _h(i + 7) * 2.5) + i)
		var c := Color("#dfe7ff") if i % 5 == 0 else Color("#8a97bb")
		c.a = _star_a * tw
		ci.draw_rect(Rect2(roundf(_h(i) * 800.0) * A, roundf(_h(i + 200) * 450.0) * A, A, A), c)


func _text(ci: CanvasItem, txt: String, y: float, fsize: int, col: Color, a: float) -> void:
	var f: Font = UI.font_bold
	var w := f.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fsize).x
	var pos := Vector2((1600.0 - w) / 2.0, y)
	ci.draw_string(f, pos + Vector2(3, 3), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fsize, Color(0, 0, 0, 0.8 * a))
	ci.draw_string(f, pos, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fsize, Color(col, a))


func _draw_top(ci: Control) -> void:
	if _t < OPEN_LEN + 0.8:
		_draw_open(ci, _t)
	if _year_a > 0.0:
		ci.draw_rect(Rect2(40, 764, 230, 96), Color(0.02, 0.027, 0.059, 0.6 * _year_a))
		ci.draw_string(UI.font_bold, Vector2(62, 836), str(_year), HORIZONTAL_ALIGNMENT_LEFT, -1, 64, Color(UI.GOLD, _year_a))
	var t := _t - OPEN_LEN - SCENES * SCENE_LEN - RISE
	if t < 0.0:
		return
	if good:
		var a := clampf((t - 0.3) / 1.2, 0.0, 1.0) * (1.0 - clampf((t - (GOOD_END - 0.6)) / 0.6, 0.0, 1.0))
		_text(ci, L.t("2100... Sikerült."), 838.0, 64, Color("#9fd88a"), a)
		return
	if t < BAD_TEXT:
		var a := clampf((t - 0.3) / 1.2, 0.0, 1.0) * (1.0 - clampf((t - (BAD_TEXT - 0.6)) / 0.6, 0.0, 1.0))
		_text(ci, L.t("2100... Oly sokat vesztettünk..."), 838.0, 64, UI.GOLD, a)
		return
	var tr := t - BAD_TEXT
	var p := _ss(tr / BAD_REWIND)
	var out := 1.0 - clampf((tr - (BAD_REWIND + BAD_HOLD - 0.6)) / 0.6, 0.0, 1.0)
	_text(ci, str(int(round(2100.0 - p * 74.0))), 800.0, 72, UI.TEXT, clampf(tr / 0.5, 0.0, 1.0) * out)
	if tr > BAD_REWIND:
		_text(ci, L.t("Még 2026 van. Még megpróbálhatod..."), 858.0, 44, Color("#9fd88a"), clampf((tr - BAD_REWIND) / 1.0, 0.0, 1.0) * out)


# --- nyitás: évszámláló a játékos saját hőmérsékleti vonalával -----------------------------
func _draw_open(ci: Control, t: float) -> void:
	var p := clampf(t / 4.0, 0.0, 1.0)
	var year := int(round(2026.0 + p * 74.0))
	var settle := clampf((t - 4.0) / 0.8, 0.0, 1.0)
	var col: Color = Color(UI.GOLD).lerp(Color("#9fd88a") if good else Color("#e8865a"), settle)
	var fade := clampf(t / 0.6, 0.0, 1.0) * (1.0 - clampf((t - (OPEN_LEN - 0.4)) / 0.9, 0.0, 1.0))
	_text(ci, str(year), 330.0, 150, UI.TEXT, fade)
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
	var y2 := y0 + (y1 - y0) * (2.0 - tmin) / (tmax - tmin)        # a +2 °C vonala (a siker határa a játékban)
	var dx := x0
	while dx < x1:
		ci.draw_line(Vector2(dx, y2), Vector2(minf(dx + 14.0, x1), y2), Color(UI.SOFT, 0.45 * fade), 2.0)
		dx += 26.0
	ci.draw_string(UI.font_body, Vector2(x1 + 14.0, y2 + 8.0), "+2 °C", HORIZONTAL_ALIGNMENT_LEFT, -1, 24, Color(UI.SOFT, 0.8 * fade))
	var pts := PackedVector2Array()
	for h in history:
		var fy := (float(h[0]) - 2026.0) / 74.0
		if fy > p:
			break
		pts.append(Vector2(x0 + (x1 - x0) * fy, y0 + (y1 - y0) * (float(h[1]) - tmin) / (tmax - tmin)))
	if pts.size() >= 2:
		ci.draw_polyline(pts, Color(col, fade), 6.0, true)
	if pts.size() >= 1:
		ci.draw_circle(pts[pts.size() - 1], 9.0, Color(col, fade))
	if settle > 0.0 and pts.size() >= 1:
		var last: Array = history[history.size() - 1]
		ci.draw_string(UI.font_bold, pts[pts.size() - 1] + Vector2(-150.0, -22.0), "+" + L.num_short(float(last[1]), 2) + " °C", HORIZONTAL_ALIGNMENT_LEFT, -1, 34, Color(col, settle * fade))
