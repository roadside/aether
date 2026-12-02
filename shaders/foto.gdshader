shader_type canvas_item;
// A valódi fotók megjelenítése a játék festett-pixeles stílusában (a fájl maga nem változik):
// közös pixelrács, kevés színszint, rendezett pontozás (a világos felületeken gyengébb), enyhe színhangolás.

uniform float px = 2.0;          // ennyi vászon-képpont egy „játékpixel”
uniform float levels = 24.0;     // színszintek csatornánként
uniform float amount = 1.0;      // 0 = eredeti fotó, 1 = teljes hatás

varying vec4 vcol;

void vertex() {
	vcol = COLOR;      // a fragmentben a COLOR már a textúrát is tartalmazza
}

float bayer(vec2 p) {
	int x = int(mod(p.x, 4.0));
	int y = int(mod(p.y, 4.0));
	const float m[16] = float[16](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0, 3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);
	return m[y * 4 + x] / 16.0 + 1.0 / 32.0;
}

void fragment() {
	vec2 size = 1.0 / TEXTURE_PIXEL_SIZE;
	vec2 scr = FRAGCOORD.xy;
	// a játék 1600×900-as vásznához mért nagyítás (4K-n is ugyanakkora legyen egy játékpixel)
	float k = px * max(1.0, min(1.0 / SCREEN_PIXEL_SIZE.x / 1600.0, 1.0 / SCREEN_PIXEL_SIZE.y / 900.0));
	vec2 cell = floor(scr / k);
	// a cella közepének UV-je: a képernyő rácsához igazítva, hogy a pixelek ne csússzanak a képpel
	vec2 duv = vec2(dFdx(UV.x), dFdy(UV.y));
	vec2 uv = UV + ((cell + 0.5) * k - scr) * duv;
	vec3 orig = texture(TEXTURE, UV).rgb;
	vec3 c = textureLod(TEXTURE, uv, max(0.0, log2(max(abs(duv.x) * size.x, abs(duv.y) * size.y) * k))).rgb;
	// színhangolás: az árnyék a sötétkék háttér felé hűl; a fény semleges marad (a jég ne sárguljon)
	c += vec3(-10.0 + 12.0 * c.r, -4.0 + 5.0 * c.g, 16.0 - 18.0 * c.b) / 255.0;
	float l = dot(c, vec3(0.333));
	c = clamp(vec3(l) + (c - vec3(l)) * 1.10, 0.0, 1.0);
	float d = mix(bayer(cell), 0.5, smoothstep(0.5, 0.85, l) * 0.8);
	c = floor(c * levels + d) / levels;
	COLOR = vec4(mix(orig, c, amount), texture(TEXTURE, UV).a) * vcol;
}
