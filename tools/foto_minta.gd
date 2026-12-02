extends SceneTree
## Stílusminta a valódi fotókhoz (ablak nélkül fut): ugyanaz a kép háromféleképpen egymás mellett.
##   A eredeti; B enyhe (színhangolás, finom szemcse); C festett-pixeles (3 képpont = 1 játékpixel,
##   kevés színszint, rendezett pontozás, mint a Földön és a záróképeken).
##   D finomabb festett-pixeles (2 képpont = 1 játékpixel, több színszint): megmaradnak az apró részletek.
## A fotók fájljai nem változnak. Használat:
##   godot --headless --path . -s tools/foto_minta.gd -- KI.png foto1.jpg [foto2.jpg ...]

const W := 640
const H := 400
const GAP := 12
const BAYER := [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]


func _fit(im: Image) -> Image:
	im.convert(Image.FORMAT_RGB8)
	var k := maxf(float(W) / im.get_width(), float(H) / im.get_height())
	im.resize(int(ceil(im.get_width() * k)), int(ceil(im.get_height() * k)), Image.INTERPOLATE_LANCZOS)
	return im.get_region(Rect2i((im.get_width() - W) / 2, (im.get_height() - H) / 2, W, H))


func _grade(c: Color, amt: float) -> Color:
	# a játék színvilága: az árnyék a sötétkék háttér felé hűl, a fény enyhén melegszik
	var r := c.r + amt * (-10.0 + 22.0 * c.r) / 255.0
	var g := c.g + amt * (-4.0 + 10.0 * c.g) / 255.0
	var b := c.b + amt * (16.0 - 30.0 * c.b) / 255.0
	var l := (r + g + b) / 3.0
	var s := 1.0 + 0.12 * amt
	return Color(clampf(l + (r - l) * s, 0, 1), clampf(l + (g - l) * s, 0, 1), clampf(l + (b - l) * s, 0, 1))


func _soft(src: Image) -> Image:
	var out := Image.create(W, H, false, Image.FORMAT_RGB8)
	for y in H:
		for x in W:
			var d: float = (float(BAYER[(y % 4) * 4 + x % 4]) / 16.0 - 0.47) * 10.0 / 255.0
			var c := _grade(src.get_pixel(x, y), 0.7)
			out.set_pixel(x, y, Color(c.r + d, c.g + d, c.b + d))
	return out


func _pixel(src: Image, px: int, levels: float) -> Image:
	var sw := W / px
	var sh := H / px
	var small := src.duplicate() as Image
	small.resize(sw, sh, Image.INTERPOLATE_LANCZOS)
	var out := Image.create(W, H, false, Image.FORMAT_RGB8)
	for y in sh:
		for x in sw:
			var c := _grade(small.get_pixel(x, y), 1.0)
			var d: float = float(BAYER[(y % 4) * 4 + x % 4]) / 16.0 + 1.0 / 32.0
			d = lerpf(d, 0.5, smoothstep(0.5, 0.85, (c.r + c.g + c.b) / 3.0) * 0.8)      # világos felületen gyengébb pontozás
			var q := Color(floor(c.r * levels + d) / levels, floor(c.g * levels + d) / levels, floor(c.b * levels + d) / levels)
			out.fill_rect(Rect2i(x * px, y * px, px, px), q)
	return out


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 2:
		print("Használat: -- KI.png foto1.jpg [foto2.jpg ...]")
		quit(1)
		return
	var n := args.size() - 1
	var sheet := Image.create(4 * W + 5 * GAP, n * (H + GAP) + GAP, false, Image.FORMAT_RGB8)
	sheet.fill(Color("#0a0e1c"))
	for i in n:
		var im := Image.load_from_file(args[i + 1])
		if im == null:
			print("Nem olvasható: ", args[i + 1])
			continue
		var a := _fit(im)
		var parts := [a, _soft(a), _pixel(a, 3, 15.0), _pixel(a, 2, 24.0)]
		for j in 4:
			sheet.blit_rect(parts[j], Rect2i(0, 0, W, H), Vector2i(GAP + j * (W + GAP), GAP + i * (H + GAP)))
	sheet.save_png(args[0])
	print("kész ", args[0])
	quit()
