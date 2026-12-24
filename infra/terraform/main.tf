terraform {
  required_version = ">= 1.7.0"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 4.45"
    }
  }
}

provider "cloudflare" {
  api_token = var.cloudflare_api_token
}

# Apex DNS record: bhoroshadesk.musfiqdehan.com
resource "cloudflare_record" "apex" {
  zone_id = var.cloudflare_zone_id
  name    = var.subdomain
  content = var.vps_ip
  type    = "A"
  proxied = var.proxied
  ttl     = var.proxied ? 1 : 300
  comment = "BhoroshaDesk production apex (managed by Terraform)"
}

# Wildcard DNS record: *.bhoroshadesk.musfiqdehan.com (per-brand tenant subdomains)
resource "cloudflare_record" "wildcard" {
  zone_id = var.cloudflare_zone_id
  name    = "*.${var.subdomain}"
  content = var.vps_ip
  type    = "A"
  proxied = false
  ttl     = 300
  comment = "BhoroshaDesk wildcard brand subdomains (DNS-01 via Traefik)"
}

# Private Cloudflare R2 bucket for customer voice notes, damage photos, and static assets
resource "cloudflare_r2_bucket" "media" {
  account_id = var.cloudflare_account_id
  name       = var.r2_bucket_name
  location   = var.r2_location
}
