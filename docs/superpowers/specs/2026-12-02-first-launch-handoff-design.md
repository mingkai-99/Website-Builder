# First launch handoff

The customer publishes a public SiteGenie review URL at `/s/{slug}`. Publishing does not activate a custom domain. The admin reviews that URL, then uses one action to approve and activate the custom domain after DNS and HTTPS checks. Once active, later client publishes update the same domain without repeated admin approval. A changed domain needs activation again. A site without a custom domain is simply live on its SiteGenie URL.

The existing `published`, `published_content`, `custom_domain`, and `domain_active` fields already enforce this boundary. This change clarifies the client and admin labels, review link, and status text. It leaves the backend activation worker and public URL behavior intact. The review link is public and must be described as such.
