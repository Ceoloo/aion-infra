output "instance_name" {
  description = "Cloud SQL instance name."
  value       = google_sql_database_instance.postgres.name
}

output "connection_name" {
  description = "Instance connection name (project:region:instance) for the connector."
  value       = google_sql_database_instance.postgres.connection_name
}

output "private_ip_address" {
  description = "Private IP of the instance (VPC-internal only)."
  value       = google_sql_database_instance.postgres.private_ip_address
}

# Public certificates, not secrets. Sorted so the order never causes a new revision.
output "server_ca_pem" {
  description = "PEM bundle of the instance's own server CAs. Clients verify the database against it."
  value       = join("\n", sort([for c in data.google_sql_ca_certs.postgres.certs : trimspace(c.cert)]))
}

# In the default per-instance CA mode the server certificate carries this as its
# common name. It holds no hostname or IP address to compare against.
output "server_certificate_name" {
  description = "Name in the database server certificate (project:instance)."
  value       = "${var.project_id}:${google_sql_database_instance.postgres.name}"
}

output "database_name" {
  description = "Application database name."
  value       = google_sql_database.aion.name
}

output "app_user" {
  description = "Application (DML) role name."
  value       = google_sql_user.app.name
}

output "migrator_user" {
  description = "Migration (DDL) role name."
  value       = google_sql_user.migrator.name
}
