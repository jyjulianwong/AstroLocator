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
  default     = "jyjulianwong-astloc"
}

variable "cors_allowed_origins" {
  description = "Comma-separated exact origins allowed to call the API (the GitHub Pages site and, for local development, the Vite dev server). Empty disables cross-origin access."
  type        = string
  default     = "https://astrolocator.jyjwong.com"
}

variable "alert_email" {
  description = "Email subscribed to the SNS topic for Lambda error alarms. Required and deliberately without a default: this repository is public, so the address comes from the ALERT_EMAIL GitHub secret."
  type        = string
}

# Lambda sizing: the calc Lambda does numpy work on ~40 lines x ~300 cities per request.
# 1769 MB is one full vCPU; below that Lambda gives a fraction of one, and the numpy and
# geodesic work (and cold starts) slow down accordingly.
variable "calc_lambda_memory_mb" {
  type    = number
  default = 1769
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

# ------------------------------------------------------------------------------
# Assistant (agent Lambda)
# ------------------------------------------------------------------------------

variable "agent_model" {
  description = "Model for the assistant: <provider>/<model id>, with provider gemini or openrouter"
  type        = string
  default     = "gemini/gemini-2.5-flash"
}

variable "gemini_api_key" {
  description = "Gemini API key (stored as an SSM SecureString). Leave empty if using OpenRouter."
  type        = string
  default     = ""
  sensitive   = true
}

variable "openrouter_api_key" {
  description = "OpenRouter API key (stored as an SSM SecureString). Leave empty if using Gemini."
  type        = string
  default     = ""
  sensitive   = true
}

variable "turnstile_secret" {
  description = "Cloudflare Turnstile secret key for /agent/v1/chat. Empty disables the check."
  type        = string
  default     = ""
  sensitive   = true
}

variable "agent_lambda_memory_mb" {
  type    = number
  default = 1769
}

variable "warm_ping_minutes" {
  description = "How often EventBridge pings both Lambdas to keep one container warm (ADK's cold start is long). 0 turns it off."
  type        = number
  default     = 5
}

variable "agent_reserved_concurrency" {
  description = "Cap on simultaneous assistant invocations, a hard ceiling on LLM spend. -1 leaves it unreserved: a new AWS account's total limit of 10 cannot reserve any."
  type        = number
  default     = -1
}

variable "chat_throttle_rate" {
  description = "Steady-state /agent/v1/chat requests per second across all visitors"
  type        = number
  default     = 2
}

variable "chat_throttle_burst" {
  description = "Burst /agent/v1/chat requests across all visitors"
  type        = number
  default     = 5
}

# ------------------------------------------------------------------------------
# Specialist agents (immigration, careers): private Lambdas the assistant invokes directly
# ------------------------------------------------------------------------------

variable "tavily_api_key" {
  description = "Tavily API key for the specialists' web search (stored as an SSM SecureString). Without it the specialists answer every request with an error."
  type        = string
  default     = ""
  sensitive   = true
}

variable "specialist_lambda_memory_mb" {
  type    = number
  default = 1769
}

# Shorter than the assistant's 29 s: a specialist is one step of a chat turn. A call the
# assistant has given up on (delegation_timeout_seconds) still bills until this ends it.
variable "specialist_lambda_timeout_seconds" {
  type    = number
  default = 20
}

# How long the assistant waits for one specialist. It must leave the assistant time to write
# its own answer inside the chat turn's budget (ASTRO_CHAT_TIMEOUT_SECONDS, 24 s) and the
# specialist's own timeout above must exceed it.
variable "delegation_timeout_seconds" {
  type    = number
  default = 14
}

variable "specialist_max_searches" {
  description = "Search queries a specialist runs per call, a cap on Tavily credits per chat turn"
  type        = number
  default     = 3
}

variable "specialist_reserved_concurrency" {
  description = "Cap on simultaneous invocations of each specialist, a ceiling on search and LLM spend. -1 leaves it unreserved (a new AWS account's total limit of 10 cannot reserve any)."
  type        = number
  default     = -1
}
