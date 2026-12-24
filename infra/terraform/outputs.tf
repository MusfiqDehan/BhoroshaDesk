output "apex_hostname" {
  value       = cloudflare_record.apex.hostname
  description = "Production apex hostname"
}

output "wildcard_hostname" {
  value       = cloudflare_record.wildcard.hostname
  description = "Wildcard brand subdomain hostname"
}

output "r2_bucket_name" {
  value       = cloudflare_r2_bucket.media.name
  description = "Cloudflare R2 private bucket name"
}

output "r2_s3_endpoint" {
  value       = "https://${var.cloudflare_account_id}.r2.cloudflarestorage.com"
  description = "S3-compatible endpoint for Cloudflare R2"
}
