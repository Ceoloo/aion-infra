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
  type        = string
  description = "Password for the aion_app role."
  sensitive   = true
}

variable "migrator_password" {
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
