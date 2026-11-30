"""Цвета команд (те же, что в мини-приложении) и выбор цвета текста на плашке."""
import colorsys

TEAM_COLORS = {
    "red_bull": "#3671c6", "ferrari": "#e8002d", "mercedes": "#27f4d2", "mclaren": "#ff8000",
    "aston_martin": "#229971", "alpine": "#0093cc", "williams": "#64c4ff", "rb": "#6692ff",
    "haas": "#b6babd", "sauber": "#52e252", "audi": "#f50537", "cadillac": "#a6a8aa",
}


def team_color(team_id):
    hex_color = TEAM_COLORS.get(team_id)
    if hex_color:
        return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    hue = 0
    for ch in str(team_id or "x"):
        hue = (hue * 31 + ord(ch)) % 360
    r, g, b = colorsys.hls_to_rgb(hue / 360, 0.55, 0.55)
    return int(r * 255), int(g * 255), int(b * 255)


def on_color(rgb):
    """Тёмный текст на светлой плашке, белый на тёмной."""
    luminance = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return (16, 19, 26) if luminance > 150 else (255, 255, 255)
