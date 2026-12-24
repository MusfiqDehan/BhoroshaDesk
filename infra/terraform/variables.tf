variable "cloudflare_api_token" {
  type        = string
  sensitive   = true
  description = "Cloudflare API token with DNS Edit and R2 Edit permissions"
}

variable "cloudflare_account_id" {
  type        = string
  description = "Cloudflare Account ID"
}

variable "cloudflare_zone_id" {
  type        = string
  description = "Cloudflare Zone ID for musfiqdehan.com"
}

variable "subdomain" {
  type        = string
  default     = "bhoroshadesk"
  description = "Apex subdomain label under musfiqdehan.com"
}

variable "vps_ip" {
  type        = string
  description = "Public IPv4 address of the production VPS running Traefik"
}

variable "proxied" {
  type        = bool
  default     = true
  description = "Enable Cloudflare proxy on apex record"
}

variable "r2_bucket_name" {
  type        = string
  default     = "bhoroshadesk-media"
  description = "Private Cloudflare R2 bucket name"
}

variable "r2_location" {
  type        = string
  default     = "APAC"
  description = "Preferred R2 storage location hint (APAC closest to Dhaka)"
}
