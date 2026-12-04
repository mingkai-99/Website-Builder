# Admin edit client

The admin portal needs a dedicated Edit client sidebar view. An admin selects a restaurant and can change its account name, owner email, and owner password. The password field is optional: leaving it blank preserves the existing password. The form shows the site address, template, and plan as read-only context because changing those can affect published URLs or enabled site features.

The API accepts an authenticated admin `PATCH /api/admin/clients/{site_id}` request with `name`, `email`, and optional `password`. It validates input, returns 404 for an unknown restaurant, returns 409 for a duplicate owner email, and updates the site name and client user in one database transaction. It does not touch the site's content, publication, domain, or sessions. The admin list refreshes after a successful save.
