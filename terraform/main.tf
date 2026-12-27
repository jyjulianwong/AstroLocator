terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

provider "aws" {
  region              = var.aws_region
  allowed_account_ids = [var.aws_account_id]
}

locals {
  global_prefix = "${var.aws_account_id}-${var.project}" # S3 bucket (globally scoped)
  scoped_prefix = var.project
}

# ------------------------------------------------------------------------------
# S3: deployment artifacts. The calc zip (ephemeris kernel + numpy) is over Lambda's
# 50 MB direct-upload limit, so CI uploads it here and points the function at it.
# ------------------------------------------------------------------------------

resource "aws_s3_bucket" "artifacts" {
  bucket = "${local.global_prefix}-artifacts"
}

resource "aws_s3_bucket_versioning" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket                  = aws_s3_bucket.artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    id     = "expire-old-artifacts"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 14
    }
  }
}

# ------------------------------------------------------------------------------
# IAM: calc Lambda. No data stores and no secrets: it computes from the request.
# ------------------------------------------------------------------------------

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "calc_lambda" {
  name               = "${local.scoped_prefix}-calc-lambda-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "calc_lambda_basic" {
  role       = aws_iam_role.calc_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# ------------------------------------------------------------------------------
# Lambda: calc (zip). The real, dependency-inclusive zip is built by
# scripts/package_lambda.sh and pushed by CI via update-function-code; Terraform
# only creates the function with a stub so the first apply succeeds.
# ------------------------------------------------------------------------------

data "archive_file" "placeholder" {
  type        = "zip"
  output_path = "${path.module}/.placeholder-calc-lambda.zip"
  source {
    filename = "placeholder.py"
    content  = "def handler(event, context):\n    return {'statusCode': 503, 'body': 'not deployed yet'}\n"
  }
}

resource "aws_lambda_function" "calc" {
  function_name    = "${local.scoped_prefix}-astro-server"
  role             = aws_iam_role.calc_lambda.arn
  runtime          = "python3.12"
  architectures    = ["x86_64"]
  handler          = "astrolocator.servers.astrocartography.main.handler"
  filename         = data.archive_file.placeholder.output_path
  source_code_hash = data.archive_file.placeholder.output_base64sha256
  timeout          = var.calc_lambda_timeout_seconds
  memory_size      = var.calc_lambda_memory_mb

  environment {
    variables = {
      ASTRO_AWS_REGION           = var.aws_region
      ASTRO_CORS_ALLOWED_ORIGINS = var.cors_allowed_origins
      ASTRO_LOG_LEVEL            = "INFO"
    }
  }

  lifecycle {
    # CI updates the code; Terraform must not revert it to the stub.
    ignore_changes = [filename, source_code_hash]
  }
}

resource "aws_cloudwatch_log_group" "calc" {
  name              = "/aws/lambda/${aws_lambda_function.calc.function_name}"
  retention_in_days = 30
}

# ------------------------------------------------------------------------------
# Assistant: container Lambda (ADK and LiteLLM are far over the zip limit), model keys in SSM.
# The image must exist in ECR before the function can be created, so the deploy workflow
# applies the repository first, pushes the image, then applies everything.
# ------------------------------------------------------------------------------

resource "aws_ecr_repository" "agent" {
  name                 = "${local.scoped_prefix}-lambda-agent"
  image_tag_mutability = "MUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "agent" {
  repository = aws_ecr_repository.agent.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep only the latest few images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 3 }
      action       = { type = "expire" }
    }]
  })
}

# SecureString parameters cannot be empty, so an unused provider holds a placeholder.
resource "aws_ssm_parameter" "gemini_api_key" {
  name        = "/${local.scoped_prefix}/gemini_api_key"
  type        = "SecureString"
  value       = var.gemini_api_key == "" ? "unset" : var.gemini_api_key
  description = "Gemini API key for the assistant"
}

resource "aws_ssm_parameter" "openrouter_api_key" {
  name        = "/${local.scoped_prefix}/openrouter_api_key"
  type        = "SecureString"
  value       = var.openrouter_api_key == "" ? "unset" : var.openrouter_api_key
  description = "OpenRouter API key for the assistant"
}

resource "aws_ssm_parameter" "tavily_api_key" {
  name        = "/${local.scoped_prefix}/tavily_api_key"
  type        = "SecureString"
  value       = var.tavily_api_key == "" ? "unset" : var.tavily_api_key
  description = "Tavily API key for the specialist agents' web search"
}

resource "aws_iam_role" "agent_lambda" {
  name               = "${local.scoped_prefix}-agent-lambda-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "agent_lambda_basic" {
  role       = aws_iam_role.agent_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

data "aws_iam_policy_document" "agent_lambda_permissions" {
  statement {
    sid       = "ReadModelKeys"
    effect    = "Allow"
    actions   = ["ssm:GetParameter"]
    resources = [aws_ssm_parameter.gemini_api_key.arn, aws_ssm_parameter.openrouter_api_key.arn]
  }

  statement {
    sid       = "DecryptModelKeys"
    effect    = "Allow"
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.aws_region}.amazonaws.com"]
    }
  }

  # The only way to reach a specialist: it has no API Gateway route and no Function URL.
  statement {
    sid       = "InvokeSpecialists"
    effect    = "Allow"
    actions   = ["lambda:InvokeFunction"]
    resources = [for f in aws_lambda_function.specialist : f.arn]
  }
}

resource "aws_iam_role_policy" "agent_lambda_permissions" {
  name   = "${local.scoped_prefix}-agent-lambda-permissions"
  role   = aws_iam_role.agent_lambda.id
  policy = data.aws_iam_policy_document.agent_lambda_permissions.json
}

resource "aws_lambda_function" "agent" {
  function_name                  = "${local.scoped_prefix}-astro-guide-agent"
  role                           = aws_iam_role.agent_lambda.arn
  package_type                   = "Image"
  image_uri                      = "${aws_ecr_repository.agent.repository_url}:latest"
  architectures                  = ["x86_64"]
  timeout                        = var.calc_lambda_timeout_seconds
  memory_size                    = var.agent_lambda_memory_mb
  reserved_concurrent_executions = var.agent_reserved_concurrency

  environment {
    variables = {
      ASTRO_AWS_REGION           = var.aws_region
      ASTRO_CORS_ALLOWED_ORIGINS = var.cors_allowed_origins
      ASTRO_LOG_LEVEL            = "INFO"
      ASTRO_AGENT_MODEL          = var.agent_model
      ASTRO_SSM_GEMINI_PARAM     = aws_ssm_parameter.gemini_api_key.name
      ASTRO_SSM_OPENROUTER_PARAM = aws_ssm_parameter.openrouter_api_key.name
      ASTRO_TURNSTILE_SECRET     = var.turnstile_secret
      # Specialists by Lambda function name. A `<function-name>.lambda` host is not a web
      # address: the assistant invokes the function directly with lambda:Invoke
      # (astrolocator.lambda_httpx) instead of making an HTTP request.
      ASTRO_A2A_SERVER_URLS = join(",", [
        for name, f in aws_lambda_function.specialist : "${name}=https://${f.function_name}.lambda"
      ])
      ASTRO_DELEGATION_TIMEOUT_SECONDS = tostring(var.delegation_timeout_seconds)
    }
  }

  lifecycle {
    # CI updates the image with update-function-code.
    ignore_changes = [image_uri]
  }
}

resource "aws_cloudwatch_log_group" "agent" {
  name              = "/aws/lambda/${aws_lambda_function.agent.function_name}"
  retention_in_days = 30
}

# ------------------------------------------------------------------------------
# Specialist agents: one Lambda per specialist, all from the assistant's container image
# (the same ECR repository and tag), each started with its own handler command and
# ASTRO_SPECIALIST_NAME. They are private: no API Gateway route, no Function URL, no
# resource policy for any principal. The assistant's role is the only caller
# (lambda:InvokeFunction above).
# ------------------------------------------------------------------------------

locals {
  # Agent name (also the key in ASTRO_A2A_SERVER_URLS) => function name suffix.
  specialists = {
    immigration_agent = "immigration-agent"
    careers_agent     = "careers-agent"
  }
}

resource "aws_iam_role" "specialist" {
  for_each           = local.specialists
  name               = "${local.scoped_prefix}-${each.value}-lambda-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "specialist_basic" {
  for_each   = local.specialists
  role       = aws_iam_role.specialist[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

data "aws_iam_policy_document" "specialist_permissions" {
  statement {
    sid     = "ReadKeys"
    effect  = "Allow"
    actions = ["ssm:GetParameter"]
    resources = [
      aws_ssm_parameter.gemini_api_key.arn,
      aws_ssm_parameter.openrouter_api_key.arn,
      aws_ssm_parameter.tavily_api_key.arn,
    ]
  }

  statement {
    sid       = "DecryptKeys"
    effect    = "Allow"
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.aws_region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "specialist_permissions" {
  for_each = local.specialists
  name     = "${local.scoped_prefix}-${each.value}-lambda-permissions"
  role     = aws_iam_role.specialist[each.key].id
  policy   = data.aws_iam_policy_document.specialist_permissions.json
}

resource "aws_lambda_function" "specialist" {
  for_each                       = local.specialists
  function_name                  = "${local.scoped_prefix}-${each.value}"
  role                           = aws_iam_role.specialist[each.key].arn
  package_type                   = "Image"
  image_uri                      = "${aws_ecr_repository.agent.repository_url}:latest"
  architectures                  = ["x86_64"]
  timeout                        = var.specialist_lambda_timeout_seconds
  memory_size                    = var.specialist_lambda_memory_mb
  reserved_concurrent_executions = var.specialist_reserved_concurrency

  image_config {
    command = ["astrolocator.servers.specialists.main.handler"]
  }

  environment {
    variables = {
      ASTRO_SPECIALIST_NAME         = each.key
      ASTRO_AWS_REGION              = var.aws_region
      ASTRO_LOG_LEVEL               = "INFO"
      ASTRO_AGENT_MODEL             = var.agent_model
      ASTRO_SSM_GEMINI_PARAM        = aws_ssm_parameter.gemini_api_key.name
      ASTRO_SSM_OPENROUTER_PARAM    = aws_ssm_parameter.openrouter_api_key.name
      ASTRO_SSM_TAVILY_PARAM        = aws_ssm_parameter.tavily_api_key.name
      ASTRO_SPECIALIST_MAX_SEARCHES = tostring(var.specialist_max_searches)
    }
  }

  lifecycle {
    # CI updates the image with update-function-code.
    ignore_changes = [image_uri]
  }
}

resource "aws_cloudwatch_log_group" "specialist" {
  for_each          = local.specialists
  name              = "/aws/lambda/${aws_lambda_function.specialist[each.key].function_name}"
  retention_in_days = 30
}

# ------------------------------------------------------------------------------
# API Gateway: public HTTP API. Not a Lambda Function URL, because the AWS
# Organization's SCP denies anonymous lambda:InvokeFunctionUrl (found in
# Market-Regime-Detector). Throttling here is the first line of cost protection.
# ------------------------------------------------------------------------------

resource "aws_apigatewayv2_api" "api" {
  name          = "${local.scoped_prefix}-api"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "calc" {
  api_id                 = aws_apigatewayv2_api.api.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.calc.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_integration" "agent" {
  api_id                 = aws_apigatewayv2_api.api.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.agent.invoke_arn
  payload_format_version = "2.0"
}

# The only route that spends money, so it gets its own, much tighter throttle below.
resource "aws_apigatewayv2_route" "chat" {
  api_id             = aws_apigatewayv2_api.api.id
  route_key          = "POST /agent/v1/chat"
  target             = "integrations/${aws_apigatewayv2_integration.agent.id}"
  authorization_type = "NONE"
}

# One route per service, by path prefix. ANY includes the browser's CORS preflight (OPTIONS).
resource "aws_apigatewayv2_route" "agent" {
  api_id             = aws_apigatewayv2_api.api.id
  route_key          = "ANY /agent/{proxy+}"
  target             = "integrations/${aws_apigatewayv2_integration.agent.id}"
  authorization_type = "NONE"
}

resource "aws_apigatewayv2_route" "astrocartography" {
  api_id             = aws_apigatewayv2_api.api.id
  route_key          = "ANY /astrocartography/{proxy+}"
  target             = "integrations/${aws_apigatewayv2_integration.calc.id}"
  authorization_type = "NONE"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.api.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = var.api_throttle_rate
    throttling_burst_limit = var.api_throttle_burst
  }

  route_settings {
    route_key              = aws_apigatewayv2_route.chat.route_key
    throttling_rate_limit  = var.chat_throttle_rate
    throttling_burst_limit = var.chat_throttle_burst
  }
}

resource "aws_lambda_permission" "apigateway_agent" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.agent.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.api.execution_arn}/*/*"
}

resource "aws_lambda_permission" "apigateway_calc" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.calc.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.api.execution_arn}/*/*"
}

# ------------------------------------------------------------------------------
# Warm-up: a scheduled ping keeps one container of each Lambda warm. The assistant's image
# takes longer to start than API Gateway's 30 s allows for a cold first request.
# ------------------------------------------------------------------------------

locals {
  warm_targets = var.warm_ping_minutes > 0 ? merge(
    {
      calc  = aws_lambda_function.calc
      agent = aws_lambda_function.agent
    },
    { for name, f in aws_lambda_function.specialist : local.specialists[name] => f },
  ) : {}
}

resource "aws_cloudwatch_event_rule" "warm" {
  count               = var.warm_ping_minutes > 0 ? 1 : 0
  name                = "${local.scoped_prefix}-warm"
  description         = "Keeps the calc, agent and specialist Lambdas warm"
  schedule_expression = "rate(${var.warm_ping_minutes} minutes)"
}

resource "aws_cloudwatch_event_target" "warm" {
  for_each = local.warm_targets
  rule     = aws_cloudwatch_event_rule.warm[0].name
  arn      = each.value.arn
}

resource "aws_lambda_permission" "warm" {
  for_each      = local.warm_targets
  statement_id  = "AllowEventBridgeWarm"
  action        = "lambda:InvokeFunction"
  function_name = each.value.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.warm[0].arn
}

# ------------------------------------------------------------------------------
# Alerts: Lambda errors, to one SNS email topic.
# ------------------------------------------------------------------------------

resource "aws_sns_topic" "alerts" {
  name = "${local.scoped_prefix}-alerts"
}

resource "aws_sns_topic_subscription" "alerts_email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_metric_alarm" "calc_errors" {
  alarm_name          = "${local.scoped_prefix}-calc-errors"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 5
  treat_missing_data  = "notBreaching"
  alarm_description   = "Five or more calc Lambda errors in 5 minutes"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]

  dimensions = {
    FunctionName = aws_lambda_function.calc.function_name
  }
}

resource "aws_cloudwatch_metric_alarm" "agent_errors" {
  alarm_name          = "${local.scoped_prefix}-agent-errors"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 5
  treat_missing_data  = "notBreaching"
  alarm_description   = "Five or more assistant Lambda errors in 5 minutes"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]

  dimensions = {
    FunctionName = aws_lambda_function.agent.function_name
  }
}

resource "aws_cloudwatch_metric_alarm" "specialist_errors" {
  for_each            = local.specialists
  alarm_name          = "${local.scoped_prefix}-${each.value}-errors"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 5
  treat_missing_data  = "notBreaching"
  alarm_description   = "Five or more ${each.key} Lambda errors in 5 minutes"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]

  dimensions = {
    FunctionName = aws_lambda_function.specialist[each.key].function_name
  }
}
