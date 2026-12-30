variable "project_id" {
  type        = string
  description = "GCP project ID for PRODUCTION (separate from staging)."
}

variable "region" {
  type        = string
  description = "GCP region."
  default     = "us-central1"
}

variable "database_tier" {
  type        = string
  description = "Cloud SQL tier for production (smallest production-sensible default)."
  default     = "db-custom-2-7680" # 2 vCPU / 7.5 GB
}

variable "app_password" {
  ephemeral   = true
  type        = string
  description = "Password for the aion_app role."
  sensitive   = true
}

variable "migrator_password" {
  ephemeral   = true
  type        = string
  description = "Password for the aion_migrator role."
  sensitive   = true
}

variable "image" {
  type        = string
  description = "Runtime image (…/aion-runtime:<sha>). Placeholder for plan; set by pipeline."
  default     = "ghcr.io/ceoloo/aion-runtime:latest"
}

variable "service_version" {
  type    = string
  default = "0.1.0"
}

variable "git_sha" {
  type    = string
  default = "unknown"
}

variable "build_time" {
  type    = string
  default = "unknown"
}

variable "notification_email" {
  type        = string
  description = "Ops alert email. Empty disables alert wiring."
  default     = ""
}

variable "invoker_members" {
  type        = list(string)
  description = "Authenticated IAM members allowed to invoke the runtime."
  default     = []
}

# Production Runtime authentication contract. Only secret metadata enters Terraform.
variable "auth_mode" {
  type    = string
  default = "required"
  validation {
    condition     = var.auth_mode == "required"
    error_message = "Production Runtime authentication must be required."
  }
}
variable "auth_provider" {
  type    = string
  default = "api-key"
  validation {
    condition     = var.auth_provider == "api-key"
    error_message = "This release supports the approved api-key provider only."
  }
}
variable "gateway_api_keys_secret_id" {
  type        = string
  description = "Existing dedicated gateway credential secret ID; no payload."
  validation {
    condition     = can(regex("^[A-Za-z0-9_-]+$", var.gateway_api_keys_secret_id))
    error_message = "Supply a non-empty Secret Manager secret ID."
  }
}
variable "gateway_api_keys_secret_version" {
  type        = string
  description = "Approved numeric secret version; latest is prohibited."
  validation {
    condition     = can(regex("^[1-9][0-9]*$", var.gateway_api_keys_secret_version))
    error_message = "Supply a positive numeric secret version."
  }
}
variable "crm_provider" {
  type    = string
  default = "ghl"
  validation {
    condition     = contains(["ghl", "twenty"], var.crm_provider)
    error_message = "CRM provider must be explicitly supported."
  }
}
variable "database_ssl" {
  type    = bool
  default = true
  validation {
    condition     = var.database_ssl
    error_message = "Production database TLS cannot be disabled."
  }
}
variable "database_ssl_reject_unauthorized" {
  type    = bool
  default = true
  validation {
    condition     = var.database_ssl_reject_unauthorized
    error_message = "Production database certificate verification cannot be disabled."
  }
}

variable "database_edition" {
  type        = string
  description = "Explicit production Cloud SQL edition."
  default     = "ENTERPRISE"
  nullable    = false
  validation {
    condition     = contains(["ENTERPRISE", "ENTERPRISE_PLUS"], var.database_edition)
    error_message = "Edition must be ENTERPRISE or ENTERPRISE_PLUS."
  }
}

variable "database_availability_type" {
  type        = string
  description = "Cloud SQL availability; existing production default remains REGIONAL."
  default     = "REGIONAL"
  validation {
    condition     = contains(["ZONAL", "REGIONAL"], var.database_availability_type)
    error_message = "Availability must be ZONAL or REGIONAL."
  }
}

variable "database_disk_size_gb" {
  type        = number
  description = "Initial disk size in GB."
  default     = 10
  validation {
    condition     = var.database_disk_size_gb >= 10 && floor(var.database_disk_size_gb) == var.database_disk_size_gb
    error_message = "Disk size must be an integer of at least 10 GB."
  }
}

variable "database_point_in_time_recovery" {
  type        = bool
  description = "Enable point-in-time recovery."
  default     = true
}

variable "database_transaction_log_retention_days" {
  type        = number
  description = "PITR transaction-log retention days."
  default     = 7
  validation {
    condition     = var.database_transaction_log_retention_days >= 1 && var.database_transaction_log_retention_days <= 7 && floor(var.database_transaction_log_retention_days) == var.database_transaction_log_retention_days
    error_message = "Transaction log retention must be an integer from 1 to 7."
  }
}

variable "database_retained_backups" {
  type        = number
  description = "Automated backup count."
  default     = 30
  validation {
    condition     = var.database_retained_backups >= 1 && floor(var.database_retained_backups) == var.database_retained_backups
    error_message = "Retained backups must be a positive integer."
  }
}

variable "credential_version" {
  description = "Nonsecret rotation counter shared by database users and URL secret versions."
  type        = number
  default     = 1
  validation {
    condition     = var.credential_version >= 1 && floor(var.credential_version) == var.credential_version
    error_message = "Credential version must be a positive integer."
  }
}
