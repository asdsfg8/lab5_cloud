variable "api_name" { type = string }
variable "lambda_invoke_arn" { type = string }
variable "lambda_function_name" { type = string }

# 1. Create HTTP API (v2)
resource "aws_apigatewayv2_api" "http_api" {
  name          = var.api_name
  protocol_type = "HTTP"
}

# 2. Create $default stage
resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.http_api.id
  name        = "$default"
  auto_deploy = true
}

# 3. Setup Proxy Integration
resource "aws_apigatewayv2_integration" "lambda_integration" {
  api_id           = aws_apigatewayv2_api.http_api.id
  integration_type = "AWS_PROXY"
  integration_uri  = var.lambda_invoke_arn
  # integration_method is not required for AWS_PROXY in HTTP APIs, 
  # but keeping it POST is correct for the underlying Lambda trigger.
  payload_format_version = "2.0"
}

# 4. Routing configuration
resource "aws_apigatewayv2_route" "any_route" {
  api_id    = aws_apigatewayv2_api.http_api.id
  route_key = "ANY /{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.lambda_integration.id}"
}

# 5. Fixed Permission (Matched to $default stage and ANY route)
resource "aws_lambda_permission" "api_gw" {
  statement_id  = "AllowExecutionFromAPIGateway"
  action        = "lambda:InvokeFunction"
  function_name = var.lambda_function_name
  principal     = "apigateway.amazonaws.com"

  # We use /*/* to allow any stage and any path to trigger the lambda
  source_arn = "${aws_apigatewayv2_api.http_api.execution_arn}/*/*"
}

output "api_endpoint" {
  value = aws_apigatewayv2_api.http_api.api_endpoint
}

resource "aws_apigatewayv2_route" "ai_route" {
  api_id    = aws_apigatewayv2_api.http_api.id
  route_key = "GET /archive/{id}/analysis"
  target    = "integrations/${aws_apigatewayv2_integration.lambda_integration.id}"
}