# Customer DNS guidance design

## Intent
Help a Premium customer connect a domain by showing the DNS record to create in the existing URL / DNS record panel. Let the owner check the guidance locally before staging deployment.

## Approaches
Hardcoding the staging IP is simple but becomes wrong after a server move. A configurable public IPv4 keeps each deployment's instructions accurate. The latter is selected.

## Design
The panel reads `SITEGENIE_PUBLIC_IPV4` from the backend and displays an A record for the entered custom domain, including the full name, destination IPv4, and 300-second TTL. It provides a copy button and short host-label guidance and explains that the owner must save and publish, then contact the SiteGenie admin for HTTPS setup and activation. When the address is unset, show a clear unavailable message rather than a guessed destination. The staging environment example contains its current IP, which must be confirmed before deployment. No DNS changes or staging deployment are part of this work.
