"""Registry of website templates ("packs") the platform can assign to a client account.

A template pack is the whole client product: builder page, public site page,
starting content, and feature list. Admin assigns one pack when registering a client.

To add a new template (e.g. salon, retail):
  1. Create its builder + site Jinja files in templates/ and any JS/CSS in static/.
  2. Define its starting content dict.
  3. Append one entry to TEMPLATE_PACKS below.
Each client site stores its pack key in sites.template and is routed to that
pack's builder and site files. Existing packs are never touched.
"""

FNB_DEFAULTS = {
    "business_name": "", "description": "", "phone": "", "contact_email": "", "logo_url": "", "hero_url": "", "menu_style": "list", "menu_hover_effect": "none", "menu_flip_effect": "page",
    "show_photos": True, "grid_columns": 3, "flip_pages": "category", "category_view": "tabs", "menu_source": "items", "menu_source_selected": False, "menu_orientation": "", "menu_pages": [],
    "booking_enabled": False, "career_enabled": False, "about_enabled": False, "locations": [], "menu": [], "custom_domain": "",
    "header_style": "left", "navigation_mode": "single", "location_style": "cards", "footer_style": "simple",
    "booking_style": "split", "booking_notice_days": 0, "career_style": "cards", "career_poster_url": "", "about_style": "split", "theme": "warm", "hero_layout": "type",
    "brand_color": "#965b39", "background_color": "#fffaf3",
    "card_color": "", "card_opacity": 100, "nav_color": "", "nav_opacity": 100,
    "sidebar_color": "", "sidebar_opacity": None, "footer_color": "", "footer_opacity": None, "hero_color": "", "hero_background_mode": "gradient", "accent_matches_hero": False,
    "custom_font": "classic",
    "menu_card_color": "", "menu_card_opacity": None, "location_card_color": "", "location_card_opacity": None,
    "promotion_card_color": "", "promotion_card_opacity": None, "career_card_color": "", "career_card_opacity": None,
    "custom_hero_background": "gradient", "hero_overlay": 60,
    "page_background_mode": "color", "background_image_url": "", "background_overlay": 80,
    "promotion_enabled": False, "promotion_style": "announcement", "promotions": [],
    "promotion": {"title": "", "description": ""}, "about": {"title": "", "description": "", "image_url": ""}, "careers": [],
    "social_links": {},
}


TEMPLATE_PACKS = [
    {
        "key": "fnb",
        "name": "F&B Website",
        "description": "Restaurant, cafe and food-business website: menu (list, category, flipbook, uploaded PDF), "
                       "promotions, locations, table booking, careers, custom domain.",
        "features": ["Menu", "Promotions", "Locations", "Table booking", "Careers", "Custom domain"],
        "builder_template": "builder.html",
        "site_template": "site.html",
        "defaults": FNB_DEFAULTS,
    },
]

DEFAULT_TEMPLATE_KEY = "fnb"


def get_template_pack(key):
    return next((pack for pack in TEMPLATE_PACKS if pack["key"] == key), None)


def public_template_list():
    return [{k: pack[k] for k in ("key", "name", "description", "features")} for pack in TEMPLATE_PACKS]
