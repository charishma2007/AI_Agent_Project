"""Generates crisp local luxury fashion product SVG illustrations for demonstration products."""

from pathlib import Path


GARMENT_PATHS = {
    "shirt": """
        <path d="M90 55 L125 42 L150 58 L175 42 L210 55 L245 100 L220 120 L200 95 L200 245 L100 245 L100 95 L80 120 L55 100 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <path d="M125 42 L150 75 L175 42" fill="none" stroke="{stroke}" stroke-width="3"/>
        <line x1="150" y1="75" x2="150" y2="245" stroke="{stroke}" stroke-width="2" stroke-dasharray="4 4"/>
        <rect x="165" y="108" width="24" height="28" rx="3" fill="{accent}" fill-opacity="0.35" stroke="{stroke}" stroke-width="2"/>
    """,
    "tshirt": """
        <path d="M95 55 L125 45 Q150 65 175 45 L205 55 L242 95 L218 118 L198 98 L198 242 L102 242 L102 98 L82 118 L58 95 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <path d="M125 45 Q150 68 175 45" fill="none" stroke="{stroke}" stroke-width="3"/>
    """,
    "pants": """
        <path d="M105 45 L195 45 L208 245 L164 245 L150 128 L136 245 L92 245 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <line x1="103" y1="62" x2="197" y2="62" stroke="{accent}" stroke-width="4"/>
        <line x1="150" y1="62" x2="150" y2="110" stroke="{stroke}" stroke-width="2"/>
    """,
    "tunic": """
        <path d="M105 50 L128 42 Q150 60 172 42 L195 50 L230 130 L206 142 L192 98 L208 245 L92 245 L108 98 L94 142 L70 130 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <path d="M135 52 L150 85 L165 52" fill="none" stroke="{accent}" stroke-width="3"/>
        <circle cx="150" cy="145" r="14" fill="none" stroke="{accent}" stroke-width="2" stroke-dasharray="3 3"/>
    """,
    "anarkali": """
        <path d="M115 44 L134 38 Q150 56 166 38 L185 44 L218 110 L195 122 L185 95 L230 250 L70 250 L115 95 L105 122 L82 110 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <path d="M115 95 L185 95" stroke="{accent}" stroke-width="4"/>
        <path d="M84 222 Q150 236 216 222" fill="none" stroke="{accent}" stroke-width="3"/>
    """,
    "belt": """
        <ellipse cx="150" cy="150" rx="76" ry="52" fill="none" stroke="{fill}" stroke-width="24"/>
        <ellipse cx="150" cy="150" rx="76" ry="52" fill="none" stroke="{stroke}" stroke-width="2"/>
        <rect x="195" y="130" width="38" height="40" rx="5" fill="{accent}" stroke="{stroke}" stroke-width="3"/>
        <line x1="212" y1="130" x2="212" y2="170" stroke="{stroke}" stroke-width="3"/>
    """,
    "wallet": """
        <rect x="68" y="88" width="164" height="114" rx="14" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
        <rect x="78" y="98" width="144" height="94" rx="8" fill="none" stroke="{accent}" stroke-width="2" stroke-dasharray="5 4"/>
        <path d="M180 130 L236 130 L236 160 L180 160 A15 15 0 0 1 180 130 Z" fill="{accent}" stroke="{stroke}" stroke-width="2.5"/>
        <circle cx="185" cy="145" r="4" fill="{stroke}"/>
    """,
    "socks": """
        <path d="M105 45 L155 45 L155 165 L205 198 Q222 212 212 232 Q198 248 175 236 L108 192 Q95 182 95 165 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <line x1="105" y1="68" x2="155" y2="68" stroke="{accent}" stroke-width="6"/>
        <line x1="105" y1="82" x2="155" y2="82" stroke="{accent}" stroke-width="3"/>
    """,
    "shoes": """
        <path d="M62 175 L105 125 L145 135 L182 162 L238 174 Q252 182 246 202 L58 202 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <rect x="58" y="198" width="188" height="14" rx="4" fill="{accent}" stroke="{stroke}" stroke-width="2.5"/>
    """,
    "bag": """
        <path d="M115 95 C115 55, 185 55, 185 95" fill="none" stroke="{stroke}" stroke-width="5"/>
        <path d="M75 95 L225 95 L238 238 L62 238 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <rect x="132" y="122" width="36" height="24" rx="4" fill="{accent}" stroke="{stroke}" stroke-width="2"/>
    """,
}


def create_garment_svg(filepath: Path, garment_type: str, fill_hex: str, title: str, subtitle: str) -> str:
    """Create a clean fashion SVG image file if it does not already exist."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    body = GARMENT_PATHS.get(garment_type, GARMENT_PATHS["shirt"]).format(
        fill=fill_hex,
        stroke="#14213D",
        accent="#C9A66B",
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300" width="300" height="300">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FAF9F6"/>
      <stop offset="100%" stop-color="#E8DFD3"/>
    </linearGradient>
  </defs>
  <rect width="300" height="300" rx="18" fill="url(#bg)"/>
  <rect x="10" y="10" width="280" height="280" rx="14" fill="none" stroke="#C9A66B" stroke-opacity="0.45" stroke-width="1.5"/>
  {body}
  <text x="150" y="274" text-anchor="middle" font-family="Georgia, serif" font-size="11" fill="#14213D" font-weight="bold">{title[:28]}</text>
  <text x="150" y="288" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#5C6470">{subtitle[:34]}</text>
</svg>
"""
    filepath.write_text(svg, encoding="utf-8")
    return f"/uploads/products/{filepath.name}"
