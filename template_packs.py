"""Industry configurations for the shared website builder and public site."""

from copy import deepcopy

TEMPLATE_STEPS = ("header", "hero", "about", "promotion", "menu", "location", "booking", "career", "footer", "theme")

FNB_DEFAULTS = {
    "template_progress": {step: step in ("about", "promotion", "booking", "career") for step in TEMPLATE_STEPS},
    "template_complete": False, "info_saved": False,
    "business_name": "", "description": "", "phone": "", "contact_email": "", "logo_url": "", "hero_url": "", "hero_media": "photo", "hero_video_url": "", "menu_style": "list", "menu_hover_effect": "none", "menu_flip_effect": "page",
    "show_photos": True, "grid_columns": 1, "flip_pages": "category", "category_view": "tabs", "menu_source": "items", "menu_source_selected": False, "menu_orientation": "", "menu_pages": [], "menu_has_cover": False,
    "booking_enabled": False, "booking_whatsapp": "", "career_enabled": False, "about_enabled": False, "locations": [], "menu": [], "custom_domain": "",
    "header_style": "left", "navigation_mode": "single", "location_style": "map", "footer_style": "simple",
    "booking_style": "split", "booking_notice_days": 0, "career_style": "cards", "career_poster_url": "", "about_style": "split", "theme": "warm", "hero_layout": "type", "hero_size": "",
    "brand_color": "#965b39", "background_color": "#fffaf3",
    "card_color": "", "card_opacity": 100, "nav_color": "", "nav_opacity": 100,
    "sidebar_color": "", "sidebar_opacity": None, "footer_color": "", "footer_opacity": None, "hero_color": "", "hero_background_mode": "gradient", "accent_matches_hero": False,
    "custom_font": "classic",
    "menu_card_color": "", "menu_card_opacity": None, "location_card_color": "", "location_card_opacity": None,
    "promotion_card_color": "", "promotion_card_opacity": None, "career_card_color": "", "career_card_opacity": None,
    "custom_hero_background": "gradient", "hero_overlay": 60,
    "page_background_mode": "color", "background_image_url": "", "background_overlay": 80,
    "promotion_enabled": False, "promotion_style": "announcement", "promotions": [],
    "promotion": {"title": "", "description": ""}, "about": {"title": "", "description": "", "image_url": "", "media": "photo", "video_url": ""}, "about_count": "one", "about_sections": [], "careers": [],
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
        "catalog_title": "Menu", "catalog_plural": "dishes", "catalog_single": "dish",
        "catalog_eyebrow": "WHAT WE SERVE", "hero_action": "Explore our menu",
        "booking_title": "Reservation enquiry", "booking_plural": "reservation enquiries", "booking_action": "Book a table",
    },
    {
        "key": "products", "name": "Products Website",
        "description": "Product catalog for shops and brands, with photos, prices, categories, promotions and locations.",
        "features": ["Products", "Promotions", "Locations", "Careers", "Custom domain"],
        "builder_template": "builder.html", "site_template": "site.html",
        "defaults": {**deepcopy(FNB_DEFAULTS), "grid_columns": 3, "menu_style": "list"},
        "catalog_title": "Products", "catalog_plural": "products", "catalog_single": "product",
        "catalog_eyebrow": "EXPLORE OUR RANGE", "hero_action": "Explore our products",
        "booking_title": "Enquiry", "booking_plural": "enquiries", "booking_action": "Send an enquiry",
    },
    {
        "key": "services", "name": "Services Website",
        "description": "Service catalog with durations, prices and appointment enquiries.",
        "features": ["Services", "Promotions", "Locations", "Appointments", "Careers", "Custom domain"],
        "builder_template": "builder.html", "site_template": "site.html",
        "defaults": {**deepcopy(FNB_DEFAULTS), "grid_columns": 1, "menu_style": "list"},
        "catalog_title": "Services", "catalog_plural": "services", "catalog_single": "service",
        "catalog_eyebrow": "WHAT WE OFFER", "hero_action": "Explore our services",
        "booking_title": "Appointment enquiry", "booking_plural": "appointment enquiries", "booking_action": "Request an appointment",
    },
]

DEFAULT_TEMPLATE_KEY = "fnb"


def get_template_pack(key):
    return next((pack for pack in TEMPLATE_PACKS if pack["key"] == key), None)


def public_template_list():
    return [{k: pack[k] for k in ("key", "name", "description", "features")} for pack in TEMPLATE_PACKS]
