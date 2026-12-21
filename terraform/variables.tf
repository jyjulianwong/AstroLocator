variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "eu-west-2"
}

variable "aws_account_id" {
  description = "AWS account ID to deploy into. Terraform refuses to apply if the active credentials resolve to a different account."
  type        = string
}

variable "project" {
  description = "Short project identifier used to namespace resource names"
  type        = string
  default     = "jyjulianwong-astro"
}

variable "cors_allowed_origins" {
  description = "Comma-separated exact origins allowed to call the API (the GitHub Pages site and, for local development, the Vite dev server). Empty disables cross-origin access."
  type        = string
  default     = "https://astrolocator.jyjwong.com"
}

variable "alert_email" {
  description = "Email subscribed to the SNS topic for Lambda error alarms and budget alerts. Required and deliberately without a default: this repository is public, so the address comes from the ALERT_EMAIL GitHub secret."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Monthly AWS cost budget; an email alert fires at 80% forecast and 100% actual"
  type        = number
  default     = 10
}

# Lambda sizing: the calc Lambda does numpy work on ~40 lines x ~300 cities per request.
variable "calc_lambda_memory_mb" {
  type    = number
  default = 1024
}

# API Gateway HTTP APIs cut integrations off at 30 s; stay just under it.
variable "calc_lambda_timeout_seconds" {
  type    = number
  default = 29
}

variable "api_throttle_rate" {
  description = "Steady-state requests per second allowed across the whole API"
  type        = number
  default     = 10
}

variable "api_throttle_burst" {
  description = "Burst requests allowed across the whole API"
  type        = number
  default     = 20
}
