variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (e.g. production, staging, development)"
  type        = string
  default     = "production"
}

variable "project_name" {
  description = "Base name for all resources"
  type        = string
  default     = "roomai"
}

variable "db_username" {
  description = "Username for PostgreSQL database"
  type        = string
  default     = "roomai_prod"
}

variable "db_password" {
  description = "Password for PostgreSQL database"
  type        = string
  sensitive   = true
}

variable "db_name" {
  description = "Database name for PostgreSQL"
  type        = string
  default     = "roomai_prod_db"
}

variable "cpu_node_instance_types" {
  description = "EC2 instance types for API CPU nodes"
  type        = list(string)
  default     = ["t3.medium", "t3.large"]
}

variable "gpu_node_instance_types" {
  description = "EC2 instance types for ML GPU nodes"
  type        = list(string)
  default     = ["g4dn.xlarge"] # Standard AWS G4 instances with NVIDIA T4 GPUs
}
