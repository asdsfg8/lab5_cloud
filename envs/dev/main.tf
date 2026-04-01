provider "aws" {
  region = "eu-central-1"
}

locals {
  prefix = "shevchuk-maksym-21"
}

# 1. S3 бакет для JSON-архівів
resource "aws_s3_bucket" "archive" {
  bucket = "${local.prefix}-archive"
}

# 2. Модуль DynamoDB
module "database" {
  source     = "../../modules/dynamodb"
  table_name = "${local.prefix}-table"
}

# 3. Модуль обчислень (Lambda)
module "backend" {
  source              = "../../modules/lambda"
  function_name       = "${local.prefix}-handler"
  source_file         = "${path.root}/../../src/app.py"
  dynamodb_table_arn  = module.database.table_arn
  dynamodb_table_name = module.database.table_name
  archive_bucket_name = aws_s3_bucket.archive.id
  archive_bucket_arn  = aws_s3_bucket.archive.arn
}

# 4. Модуль API Gateway
module "api" {
  source               = "../../modules/api_gateway"
  api_name             = "${local.prefix}-http-api"
  lambda_invoke_arn    = module.backend.invoke_arn
  lambda_function_name = module.backend.function_name
}

# 5. Інтеграція Amazon EventBridge
resource "aws_cloudwatch_event_rule" "daily_archive" {
  name                = "${local.prefix}-daily-archive"
  schedule_expression = "cron(45 6 * * ? *)"
}

resource "aws_cloudwatch_event_target" "lambda_target" {
  rule      = aws_cloudwatch_event_rule.daily_archive.name
  target_id = "TriggerLambda"
  arn       = module.backend.function_arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = module.backend.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.daily_archive.arn
}

output "api_url" {
  value = module.api.api_endpoint
}