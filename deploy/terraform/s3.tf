resource "aws_s3_bucket" "assets" {
  bucket        = "${local.name_prefix}-assets-bucket"
  force_destroy = false # Prevent accidental deletion of user assets in prod

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-assets-bucket"
  })
}

# Block public access
resource "aws_s3_bucket_public_access_block" "assets_privacy" {
  bucket = aws_s3_bucket.assets.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Configure CORS rules (so frontend can do direct upload/viewing of assets via presigned URLs)
resource "aws_s3_bucket_cors_configuration" "assets" {
  bucket = aws_s3_bucket.assets.id

  cors_rule {
    allowed_headers = ["*"]
    allowed_methods = ["GET", "PUT", "POST", "DELETE"]
    allowed_origins = ["*"] # Adjust to specific domain (e.g. https://app.roomai.com) in production
    expose_headers  = ["ETag"]
    max_age_seconds = 3000
  }
}

# Lifecycle rules (to clean up temporary masks / cache files automatically to save storage costs)
resource "aws_s3_bucket_lifecycle_configuration" "assets" {
  bucket = aws_s3_bucket.assets.id

  rule {
    id     = "cleanup-temp-cache"
    status = "Enabled"

    filter {
      prefix = "system/cache/"
    }

    expiration {
      days = 7 # Delete temporary latents / previews after 7 days
    }
  }

  rule {
    id     = "cleanup-deleted-marks"
    status = "Enabled"

    filter {
      prefix = "masks/temp_"
    }

    expiration {
      days = 3
    }
  }
}
