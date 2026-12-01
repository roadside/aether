shader_type canvas_item;
// A záróanimáció festett rétegei: hullámzó víz, mozgó lomb, úszó felhők,
// és az új kép „ráfestődése” a régire (ecsetvonás-szerű zajküszöb a képernyő terében).

uniform int mode = 0;            // 0 sima, 1 víz, 2 lomb, 3 felhő, 4 felhőben (köd)
uniform vec3 col_a : source_color = vec3(0.8, 0.6, 0.55);
uniform vec3 col_b : source_color = vec3(1.0, 0.85, 0.65);
uniform float reveal = 1.0;      // 0..1: mennyire festődött már rá ez a kép
uniform float t = 0.0;
uniform float amp = 1.0;
uniform float horizon = 0.569;   // a láthatár a kép magasságához mérve
uniform float base_y = 0.65;     // a fa töve
uniform float flash = 0.0;       // villámfény
const vec2 PXS = vec2(800.0, 450.0);
varying vec4 vcol;

void vertex() {
	vcol = COLOR;
}

float hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	vec2 uv = UV;
	vec2 px = floor(uv * PXS);
	if (mode == 1) {
		float d = clamp((uv.y - horizon) / (1.0 - horizon), 0.0, 1.0);
		float sh = sin(px.y * 0.55 + t * 1.7) * (0.5 + d * 2.2) * amp + sin(px.y * 0.21 - t * 1.1) * d * 2.0 * amp;
		uv.x += floor(sh + 0.5) / PXS.x;
	} else if (mode == 2) {
		float k = clamp((base_y - uv.y) * 2.6, 0.0, 1.0);
		float sh = (sin(t * 1.3 + px.y * 0.05) * 1.6 + sin(t * 2.3 + px.x * 0.07) * 0.8) * k * amp;
		uv.x += floor(sh + 0.5) / PXS.x;
		uv.y += floor(sin(t * 1.7 + px.x * 0.06) * 0.7 * k * amp + 0.5) / PXS.y;
	} else if (mode == 3) {
		uv.x = fract(uv.x + t * 0.0035 * amp);
	}
	vec4 c = texture(TEXTURE, uv);
	if (mode == 1) {
		float tw = hash(px + floor(t * 6.0));
		float lum = dot(c.rgb, vec3(0.333));
		c.rgb += vec3(0.25, 0.22, 0.15) * step(0.93, tw) * smoothstep(0.45, 0.8, lum);
	}
	c.rgb += flash * vec3(0.30, 0.33, 0.40);
	if (mode == 4) {     // gomolygó köd, lefelé áramlik, ahogy emelkedünk
		vec2 q = uv * PXS * vec2(0.010, 0.016) + vec2(0.0, -t * 0.9);
		float f = vnoise(q) * 0.5 + vnoise(q * 2.3 + 3.1) * 0.3 + vnoise(q * 5.1 + 7.7) * 0.2;
		f = floor(f * 14.0 + hash(px) * 0.9) / 14.0;     // festett, lépcsős árnyalatok
		c = vec4(mix(col_a, col_b, smoothstep(0.25, 0.8, f)), 1.0);
		COLOR = vec4(c.rgb, reveal * smoothstep(-0.2, 0.5, f + reveal * 1.4 - 0.7));
	} else {
	vec2 sp = floor(SCREEN_UV * PXS);
	float n = vnoise(vec2(sp.x * 0.03 + sp.y * 0.025, sp.y * 0.10)) * 0.62 + vnoise(sp * 0.35) * 0.23 + SCREEN_UV.y * 0.15;
	float a = smoothstep(n - 0.30, n + 0.05, reveal * 1.7 - 0.35);
	COLOR = vec4(c.rgb, c.a * a) * vcol;
	}
}
