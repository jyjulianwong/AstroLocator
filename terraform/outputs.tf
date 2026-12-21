output "api_url" {
  description = "Public API URL (set as the client's VITE_API_BASE_URL)"
  value       = aws_apigatewayv2_api.api.api_endpoint
}

output "calc_lambda_function_name" {
  description = "Calc Lambda function name, for CI update-function-code"
  value       = aws_lambda_function.calc.function_name
}

output "artifacts_bucket_name" {
  description = "Bucket CI uploads the calc Lambda zip to"
  value       = aws_s3_bucket.artifacts.bucket
}

output "agent_lambda_function_name" {
  description = "Assistant Lambda function name, for CI update-function-code"
  value       = aws_lambda_function.agent.function_name
}

output "agent_ecr_repository_url" {
  description = "ECR repository the assistant image is pushed to"
  value       = aws_ecr_repository.agent.repository_url
}
